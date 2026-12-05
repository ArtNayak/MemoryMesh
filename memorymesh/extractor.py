from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

import httpx
import ollama
from pydantic import BaseModel, ValidationError

from memorymesh.models import AnswerCard, DependsOn, EventError, ExtractionError, FactInput
from memorymesh.predicates import PREDICATES, check_predicate, normalize_object

_SYSTEM = f"""Extract infrastructure facts from the note. Use only these predicates:
{", ".join(PREDICATES)}. Use entity names exactly as written.
subject is the server or service the note is about, predicate is exactly one name from the list.
python_version is a Python runtime version, postgres_version a PostgreSQL version, os an operating system.
Example: "server-b moved to Ubuntu 22.04" gives subject server-b, predicate os, object Ubuntu 22.04.
If the note gives a date the fact became true, put it in valid_from (YYYY-MM-DD),
else use the note date. If it says "until <date>", put that in valid_to.
If the note says one fact needs another fact to stay true, set depends_on_hint to {{subject, predicate}} of the fact it needs, else null.
Return {{"facts": []}} if there is nothing to extract."""


class _Hint(BaseModel):
    subject: str
    predicate: str


class _Item(BaseModel):
    subject: str
    predicate: str
    object: str
    context: str = "prod"
    valid_from: str | None = None
    valid_to: str | None = None
    depends_on_hint: _Hint | None = None


class _Reply(BaseModel):
    facts: list[_Item]


class Extractor:
    def __init__(self, model: str | None = None, chat: Callable | None = None,
                 usage_log: Path = Path("logs/llm_usage.jsonl")):
        self.model = model or os.environ.get("MM_MODEL") or "qwen2.5:3b"
        self._chat = chat or ollama.chat
        self._log = Path(usage_log)

    def extract(self, text: str, note_date: date, source_kind: str, event_id: str | None = None
                ) -> tuple[list[FactInput], list[str]]:
        user = f'Note date: {note_date}. Source: {source_kind}.\nNote: "{text}"'
        content = self._call("extract", event_id, [{"role": "system", "content": _SYSTEM},
                                                   {"role": "user", "content": user}],
                             format=_Reply.model_json_schema(), options={"temperature": 0})
        try:
            items = json.loads(content)["facts"]
            if not isinstance(items, list):
                raise TypeError("facts is not a list")
        except (ValueError, KeyError, TypeError):
            return [], ["LLM returned invalid JSON"]
        facts, warnings = [], []
        for raw in items:
            try:
                facts.append(self._fact(raw, note_date))
            except (ValidationError, EventError, TypeError, ValueError) as e:
                warnings.append(f"dropped fact: {e}".splitlines()[0])
        return facts, warnings

    @staticmethod
    def _fact(raw: dict, note_date: date) -> FactInput:
        item = _Item.model_validate(raw)
        pred = check_predicate(item.predicate)
        obj = normalize_object(pred, item.object)
        if not item.subject.strip() or not obj:
            raise ValueError("empty subject or object")
        valid_from = date.fromisoformat(item.valid_from) if item.valid_from else note_date
        valid_to = date.fromisoformat(item.valid_to) if item.valid_to else None
        if valid_to is not None and valid_to <= valid_from:
            raise ValueError(f"valid_to {valid_to} must be after valid_from {valid_from}")
        hint = item.depends_on_hint
        return FactInput(subject=item.subject, predicate=pred, object=obj, context=item.context,
                         valid_from=valid_from, valid_to=valid_to,
                         depends_on=DependsOn(subject=hint.subject, predicate=hint.predicate) if hint else None)

    def phrase(self, card: AnswerCard) -> str:
        prompt = f"Write one sentence answering using ONLY these facts. Facts: {card.text}"
        return self._call("phrase", None, [{"role": "user", "content": prompt}]).strip()

    def _call(self, purpose: str, event_id: str | None, messages: list[dict], **kw) -> str:
        start = time.perf_counter()
        try:
            r = self._chat(model=self.model, messages=messages, **kw)
        except (ConnectionError, ollama.ResponseError, httpx.HTTPError, OSError) as e:
            raise ExtractionError(f"Ollama not reachable or model '{self.model}' missing: {e}. "
                                  f"Run `ollama pull {self.model}`.") from e
        row = {"ts": datetime.now().isoformat(timespec="seconds"), "purpose": purpose, "model": self.model,
               "event_id": event_id, "prompt_eval_count": r.get("prompt_eval_count") or 0,
               "eval_count": r.get("eval_count") or 0, "latency_s": round(time.perf_counter() - start, 3)}
        self._log.parent.mkdir(parents=True, exist_ok=True)
        with self._log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
        return r["message"]["content"]
