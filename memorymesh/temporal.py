from __future__ import annotations

from datetime import date

from memorymesh.models import Fact, Status


def valid_at(f: Fact, d: date) -> bool:
    return (f.valid_from <= d and (f.valid_to is None or d < f.valid_to)
            and f.status not in (Status.rejected, Status.disputed))


def effective_status(f: Fact, today: date) -> str:
    if f.status == Status.current and f.valid_to is not None and today >= f.valid_to:
        return "expired"
    return f.status.value


def as_of_all(store, subject: str, predicate: str, d: date, context: str = "prod") -> list[Fact]:
    return [f for f in store.facts(subject, predicate, context) if valid_at(f, d)]


def as_of(store, subject, predicate, d, context="prod") -> Fact | None:
    hits = as_of_all(store, subject, predicate, d, context)
    return hits[-1] if hits else None  # store.facts sorts by (valid_from, id)


def history(store, subject, predicate, context="prod") -> list[Fact]:
    return store.facts(subject, predicate, context,
                       status={s for s in Status if s != Status.rejected})


def rechain(group: list[Fact]) -> list[Fact]:
    group = sorted(group, key=lambda f: (f.valid_from, f.id))
    changed = []
    for f, nxt in zip(group, group[1:]):
        new_to = nxt.valid_from if f.valid_to is None else min(f.valid_to, nxt.valid_from)
        if new_to != f.valid_to:
            f.valid_to = new_to
            changed.append(f)
    return changed
