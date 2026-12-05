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
