from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import ValidationError

from memorymesh import entities, resolver, retrieval, temporal
from memorymesh.graph_store import GraphStore
from memorymesh.models import (AnswerCard, Decision, DependsOn, EventError, ExtractionError, Event, Fact,
                               FactInput, Source, Status)
from memorymesh.predicates import check_predicate, is_multi, normalize_object, trust_for

if TYPE_CHECKING:
    from memorymesh.extractor import Extractor


class MemoryMesh:
    def __init__(self, data_dir: Path = Path("data/runtime"), extractor: Extractor | None = None):
        self.store = GraphStore(data_dir)
        self.extractor = extractor

    def ingest(self, event: Event | dict) -> list[Decision]:
        if isinstance(event, dict):
            try:
                event = Event.model_validate(event)
            except ValidationError as e:
                raise EventError(str(e)) from e
        if any(s.event_id == event.id for s in self.store.sources()):
            raise EventError(f"duplicate event id: {event.id!r}")
        warnings: list[str] = []
        facts = event.facts
        if not facts:
            if self.extractor is None:
                raise ExtractionError("text-only event needs an extractor")
            facts, warnings = self.extractor.extract(event.text, event.date, event.source.kind.value,
                                                     event.id)
        items = [self._validated(f, event.date) for f in facts]  # all-or-nothing: nothing mutated yet

        src = Source(id=self.store.new_source_id(), kind=event.source.kind, author=event.source.author,
                     trust=trust_for(event.source), timestamp=event.date, event_id=event.id,
                     text=event.text or "; ".join(f"{f.subject} {f.predicate} {f.object}" for f in facts))
        self.store.add_source(src)
        decisions = []
        for f, pred, obj, valid_from in items:
            ent = entities.resolve_or_create(self.store, f.subject, f.subject_kind, f.aliases)
            dep_id, dep_warning = self._dependency(f.depends_on, f.context.value)
            draft = Fact(subject=ent.id, predicate=pred, object=obj, context=f.context,
                         valid_from=valid_from, valid_to=f.valid_to, recorded_at=event.date,
                         confidence=src.trust)
            d = resolver.resolve(self.store, draft, src, dep_id)
            d.warnings = [*warnings, *dep_warning]
            decisions.append(d)
        self.store.save()
        for d in decisions:
            self.store.append_decision(d)
        return decisions

    @staticmethod
    def _validated(f: FactInput, day: date) -> tuple[FactInput, str, str, date]:
        pred = check_predicate(f.predicate)
        obj = normalize_object(pred, f.object)
        if not f.subject.strip() or not obj:
            raise EventError(f"empty subject or object in fact {f.subject!r} {pred}")
        valid_from = f.valid_from or day
        if f.valid_to is not None and f.valid_to <= valid_from:
            raise EventError(f"valid_to {f.valid_to} must be after valid_from {valid_from}")
        return f, pred, obj, valid_from

    def _dependency(self, dep: str | DependsOn | None, context: str) -> tuple[str | None, list[str]]:
        if dep is None:
            return None, []
        if isinstance(dep, str):
            ok = self.store.get_fact(dep) is not None
            return (dep, []) if ok else (None, [f"depends_on {dep} not found"])
        ent = entities.find_entity(self.store, dep.subject)
        found = ent and self.store.facts(ent.id, dep.predicate, dep.context or context, {Status.current})
        return (found[-1].id, []) if found else (None, ["depends_on not resolved"])

    def ask(self, question: str, as_of: date | None = None, context: str | None = None,
            today: date | None = None) -> AnswerCard:
        return retrieval.answer(self.store, question, as_of, context, today)

    def query(self, subject: str, predicate: str, context: str = "prod",
              as_of: date | None = None) -> str | None:
        hit = self._lookup(subject, predicate, context, as_of)
        if hit is None:
            return None
        return ",".join(sorted(f.object for f in hit)) if is_multi(predicate) else hit[0].object

    def confidence(self, subject: str, predicate: str, context: str = "prod",
                   as_of: date | None = None) -> float | None:
        hit = self._lookup(subject, predicate, context, as_of)
        return hit[0].confidence if hit else None

    def _lookup(self, subject, predicate, context, as_of) -> list[Fact] | None:
        ent = entities.find_entity(self.store, subject)
        if ent is None:
            return None
        d = as_of or date.today()
        if is_multi(predicate):
            return temporal.as_of_all(self.store, ent.id, predicate, d, context) or None
        f = temporal.as_of(self.store, ent.id, predicate, d, context)
        return [f] if f else None

    def needs_review(self, subject: str, predicate: str, context: str = "prod") -> bool:
        ent = entities.find_entity(self.store, subject)
        return bool(ent and self.store.facts(ent.id, predicate, context, {Status.needs_review}))

    def reset(self) -> None:
        self.store.reset()
