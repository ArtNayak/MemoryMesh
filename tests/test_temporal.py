from __future__ import annotations

from datetime import date

from memorymesh.graph_store import GraphStore
from memorymesh.models import Status
from memorymesh.temporal import as_of, as_of_all, effective_status, history, rechain, valid_at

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


def _chain(fx):
    a = fx.add_fact(object="3.9", valid_from=D1, valid_to=D2, status=Status.historical)
    b = fx.add_fact(object="3.10", valid_from=D2, valid_to=D3, status=Status.historical)
    c = fx.add_fact(object="3.11", valid_from=D3)
    return a, b, c


def test_as_of_three_dates_and_none_before_first(store, fx):
    a, b, c = _chain(fx)
    assert as_of(store, "server-a", "python_version", date(2025, 12, 1)) is None
    assert as_of(store, "server-a", "python_version", date(2026, 1, 15)).id == a.id
    assert as_of(store, "server-a", "python_version", date(2026, 2, 15)).id == b.id
    assert as_of(store, "server-a", "python_version", date(2026, 6, 1)).id == c.id


def test_as_of_all_multi_valued_and_context(store, fx):
    x = fx.add_fact(predicate="listens_on", object="80")
    y = fx.add_fact(predicate="listens_on", object="443", valid_from=D2)
    fx.add_fact(predicate="listens_on", object="8080", context="staging")
    assert [f.id for f in as_of_all(store, "server-a", "listens_on", D3)] == [x.id, y.id]
    assert [f.id for f in as_of_all(store, "server-a", "listens_on", D1)] == [x.id]


def test_history_excludes_rejected_includes_disputed_sorted(store, fx):
    late = fx.add_fact(object="3.11", valid_from=D3)
    early = fx.add_fact(object="3.9", valid_from=D1, status=Status.historical, valid_to=D3)
    disp = fx.add_fact(object="3.10", valid_from=D2, status=Status.disputed)
    fx.add_fact(object="2.7", valid_from=D1, status=Status.rejected)
    assert [f.id for f in history(store, "server-a", "python_version")] == [early.id, disp.id, late.id]


def test_rechain_out_of_order_backfill(fx):
    # demo e06: an older fact arrives after a newer open-ended one
    new = fx.fact(id="f_2", object="3.11", valid_from=D3)
    old = fx.fact(id="f_1", object="3.9", valid_from=D1)  # open-ended, overlaps
    assert rechain([new, old]) == [old]
    assert old.valid_to == D3 and new.valid_to is None


def test_rechain_idempotent(fx):
    a = fx.fact(id="f_1", valid_from=D1)
    b = fx.fact(id="f_2", valid_from=D2)
    assert rechain([a, b]) == [a]
    assert rechain([a, b]) == []


def test_rechain_keeps_earlier_explicit_valid_to(fx):
    a = fx.fact(id="f_1", valid_from=D1, valid_to=D2)
    b = fx.fact(id="f_2", valid_from=D3)
    assert rechain([a, b]) == []
    assert a.valid_to == D2


def test_rechain_empty_and_single(fx):
    assert rechain([]) == []
    assert rechain([fx.fact(id="f_1")]) == []


def test_reload_gives_same_answers(store, fx):
    _chain(fx)
    store.save()
    again = GraphStore(store.dir)
    for d in (date(2025, 12, 1), date(2026, 1, 15), date(2026, 2, 15), date(2026, 6, 1)):
        assert as_of(again, "server-a", "python_version", d) == as_of(store, "server-a", "python_version", d)
    assert history(again, "server-a", "python_version") == history(store, "server-a", "python_version")
