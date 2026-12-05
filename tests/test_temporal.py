from __future__ import annotations

from datetime import date

from memorymesh.models import Status
from memorymesh.temporal import effective_status, valid_at

D1, D2, D3 = date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)


def test_valid_at_boundaries(fx):
    f = fx.fact(valid_from=D1, valid_to=D2)
    assert not valid_at(f, date(2025, 12, 31))
    assert valid_at(f, D1)  # valid_from inclusive
    assert valid_at(f, date(2026, 1, 31))
    assert not valid_at(f, D2)  # valid_to exclusive


def test_valid_at_open_interval(fx):
    assert valid_at(fx.fact(valid_from=D1), date(2099, 1, 1))


def test_valid_at_status(fx):
    for s in (Status.rejected, Status.disputed):
        assert not valid_at(fx.fact(status=s), D1)
    for s in (Status.needs_review, Status.historical, Status.current):
        assert valid_at(fx.fact(status=s), D1)


def test_effective_status(fx):
    f = fx.fact(valid_from=D1, valid_to=D2)
    assert effective_status(f, date(2026, 1, 31)) == "current"
    assert effective_status(f, D2) == "expired"
    assert effective_status(fx.fact(valid_from=D1), D3) == "current"
    h = fx.fact(valid_from=D1, valid_to=D2, status=Status.historical)
    assert effective_status(h, D3) == "historical"
