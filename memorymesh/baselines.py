from __future__ import annotations

from datetime import date

from pydantic import ValidationError

from memorymesh.entities import normalize_name
from memorymesh.models import Event, EventError
from memorymesh.predicates import normalize_object


class _Baseline:
    def __init__(self):
        self.reset()

    def ingest(self, event: Event | dict) -> None:
        if isinstance(event, dict):
            try:
                event = Event.model_validate(event)
            except ValidationError as e:
                raise EventError(str(e)) from e
        for f in event.facts or []:  # text-only events are ignored
            p = f.predicate.strip().lower()
            self._put(normalize_name(f.subject), p, normalize_object(p, f.object))

    def needs_review(self, subject: str, predicate: str, context: str = "prod") -> bool:
        return False


class NaiveAppend(_Baseline):
    def reset(self) -> None:
        self.rows: list[tuple[str, str, str]] = []

    def _put(self, s, p, o) -> None:
        self.rows.append((s, p, o))

    def query(self, subject: str, predicate: str, context: str = "prod", as_of: date | None = None):
        s = normalize_name(subject)
        return next((o for rs, rp, o in self.rows if (rs, rp) == (s, predicate)), None)


class LastWriteWins(_Baseline):
    def reset(self) -> None:
        self.latest: dict[tuple[str, str], str] = {}

    def _put(self, s, p, o) -> None:
        self.latest[(s, p)] = o

    def query(self, subject: str, predicate: str, context: str = "prod", as_of: date | None = None):
        return self.latest.get((normalize_name(subject), predicate))
