from __future__ import annotations

import json
from datetime import date

import pytest

from memorymesh.extractor import Extractor
from memorymesh.models import AnswerCard, ExtractionError

NOTE = date(2023, 11, 15)


def reply(*facts, **extra):
    return {"message": {"content": json.dumps({"facts": list(facts)})}, **extra}


def fact(**kw):
    return {"subject": "server-a", "predicate": "python_version", "object": "3.12", "context": "prod",
            "valid_from": "2023-11-15", "valid_to": None, "depends_on_hint": None, **kw}


def make(tmp_path, response, calls=None):
    def chat(**kw):
        if calls is not None:
            calls.append(kw)
        if isinstance(response, Exception):
            raise response
        return response
    return Extractor(model="m", chat=chat, usage_log=tmp_path / "logs" / "llm_usage.jsonl")


def test_extract_happy_path_and_call_shape(tmp_path):
    calls = []
    facts, warnings = make(tmp_path, reply(fact()), calls).extract(
        "Upgraded server-a from Python 3.10 to 3.12 today.", NOTE, "changelog", "e04")
    assert warnings == []
    assert [(f.subject, f.predicate, f.object, f.valid_from) for f in facts] == [
        ("server-a", "python_version", "3.12", NOTE)]
    c = calls[0]
    assert c["model"] == "m" and c["options"] == {"temperature": 0}
    assert c["format"]["properties"]["facts"]
    system, user = c["messages"]
    assert "python_version" in system["content"] and "depends_on_hint" in system["content"]
    assert user["content"] == ('Note date: 2023-11-15. Source: changelog.\n'
                               'Note: "Upgraded server-a from Python 3.10 to 3.12 today."')


def test_extract_default_model_from_env(monkeypatch):
    monkeypatch.setenv("MM_MODEL", "llama3.2:3b")
    assert Extractor(chat=lambda **kw: None).model == "llama3.2:3b"
    monkeypatch.delenv("MM_MODEL")
    assert Extractor(chat=lambda **kw: None).model == "qwen2.5:3b"


def test_extract_missing_valid_from_uses_note_date_and_normalises_object(tmp_path):
    facts, _ = make(tmp_path, reply(fact(valid_from=None, object="Python 3.12"))).extract("x", NOTE, "doc")
    assert facts[0].valid_from == NOTE and facts[0].object == "3.12"


def test_extract_maps_hint_to_depends_on_selector(tmp_path):
    hint = {"subject": "server-a", "predicate": "python_version"}
    facts, _ = make(tmp_path, reply(fact(subject="deploy-script", predicate="requires_python", object="3.10",
                                         depends_on_hint=hint))).extract("x", NOTE, "doc")
    assert facts[0].depends_on.subject == "server-a" and facts[0].depends_on.predicate == "python_version"


@pytest.mark.parametrize("bad", [dict(predicate="favourite_colour"), dict(valid_from="not-a-date"),
                                 dict(context="qa"), dict(valid_to="2023-11-01"), dict(object="  ")])
def test_extract_drops_invalid_fact_with_warning_and_keeps_the_rest(tmp_path, bad):
    facts, warnings = make(tmp_path, reply(fact(**bad), fact(object="3.11"))).extract("x", NOTE, "doc")
    assert [f.object for f in facts] == ["3.11"]
    assert len(warnings) == 1 and warnings[0].startswith("dropped fact: ")


def test_extract_non_json_or_wrong_shape_gives_warning(tmp_path):
    for content in ("not json", '["a"]', '{"facts": 3}'):
        assert make(tmp_path, {"message": {"content": content}}).extract("x", NOTE, "doc") == (
            [], ["LLM returned invalid JSON"])


def test_extract_empty_facts(tmp_path):
    assert make(tmp_path, reply()).extract("hello", NOTE, "chat") == ([], [])


@pytest.mark.parametrize("err", [ConnectionError("refused"), OSError("down")])
def test_error_maps_to_extraction_error(tmp_path, err):
    with pytest.raises(ExtractionError, match="ollama pull m"):
        make(tmp_path, err).extract("x", NOTE, "doc")


def test_error_ollama_response_and_httpx(tmp_path):
    import httpx
    import ollama
    for err in (ollama.ResponseError("model not found", 404), httpx.ConnectError("no")):
        with pytest.raises(ExtractionError, match="'m' missing"):
            make(tmp_path, err).extract("x", NOTE, "doc")


def test_usage_log_line_written_with_counts(tmp_path):
    ex = make(tmp_path, reply(fact(), prompt_eval_count=120, eval_count=30))
    ex.extract("x", NOTE, "doc", "e04")
    ex2 = make(tmp_path, reply())  # counts absent -> 0, appended to the same log
    ex2.extract("y", NOTE, "doc")
    rows = [json.loads(line) for line in (tmp_path / "logs" / "llm_usage.jsonl").read_text("utf-8").splitlines()]
    assert rows[0]["purpose"] == "extract" and rows[0]["model"] == "m" and rows[0]["event_id"] == "e04"
    assert (rows[0]["prompt_eval_count"], rows[0]["eval_count"]) == (120, 30)
    assert rows[0]["latency_s"] >= 0 and rows[0]["ts"]
    assert (rows[1]["prompt_eval_count"], rows[1]["eval_count"], rows[1]["event_id"]) == (0, 0, None)


def test_phrase_uses_only_card_text_and_logs(tmp_path):
    calls = []
    ex = make(tmp_path, {"message": {"content": "  Server-a runs Python 3.12.  "}, "eval_count": 7}, calls)
    card = AnswerCard(found=True, intent="CURRENT", as_of=NOTE, text="server-a: Python 3.12 (prod)")
    assert ex.phrase(card) == "Server-a runs Python 3.12."
    assert "server-a: Python 3.12 (prod)" in calls[0]["messages"][-1]["content"]
    assert "ONLY these facts" in calls[0]["messages"][-1]["content"]
    row = json.loads((tmp_path / "logs" / "llm_usage.jsonl").read_text("utf-8").splitlines()[0])
    assert row["purpose"] == "phrase" and row["eval_count"] == 7


def test_phrase_error_maps(tmp_path):
    card = AnswerCard(found=False, intent="CURRENT", as_of=NOTE)
    with pytest.raises(ExtractionError):
        make(tmp_path, ConnectionError("x")).phrase(card)


@pytest.fixture(scope="module")
def real(tmp_path_factory):
    return Extractor(usage_log=tmp_path_factory.mktemp("llm") / "llm_usage.jsonl")


@pytest.mark.llm
@pytest.mark.parametrize("event_id, text, day, kind, want", [
    ("e04", "Upgraded server-a to Python 3.12", date(2023, 11, 15), "changelog",
     ("server-a", "python_version", "3.12", date(2023, 11, 15))),
    ("e06", "Backfill: server-a moved to 3.11 on 2023-06-05", date(2023, 11, 20), "changelog",
     ("server-a", "python_version", "3.11", date(2023, 6, 5))),
    ("ubuntu", "server-a moved to Ubuntu 24.04 today", date(2024, 1, 15), "chat",
     ("server-a", "os", "ubuntu-24.04", date(2024, 1, 15))),
])
def test_real_model_extracts_note(real, event_id, text, day, kind, want):
    facts, _ = real.extract(text, day, kind, event_id)
    assert want in [(f.subject, f.predicate, f.object, f.valid_from) for f in facts]
