from __future__ import annotations

from datetime import date

from memorymesh.models import EdgeType, Status
from memorymesh.propagation import propagate

ON = date(2026, 3, 1)


def dep(store, fx, subject, on=None, **kw):
    """Add a fact for `subject`; if `on` is given it depends on that fact."""
    f = fx.add_fact(subject=subject, **kw)
    if on:
        store.add_edge(f.id, on.id, EdgeType.DEPENDS_ON)
    return f


def test_no_dependents(store, fx):
    a = fx.add_fact()
    assert propagate(store, a, ON) == []


def test_single_dependent_flagged(store, fx):
    a = fx.add_fact(subject="db", predicate="postgres_version", object="15")
    b = dep(store, fx, "app", a, confidence=0.8)
    assert propagate(store, a, ON) == [b.id]
    got = store.get_fact(b.id)
    assert got.status == Status.needs_review and got.confidence == 0.4
    assert got.reason == "depends on db postgres_version 15, replaced on 2026-03-01"


def test_two_level_chain(store, fx):
    a = fx.add_fact(subject="db")
    b = dep(store, fx, "app", a, confidence=0.8)
    c = dep(store, fx, "web", b, confidence=0.6)
    assert propagate(store, a, ON) == [b.id, c.id]
    assert store.get_fact(c.id).confidence == 0.3
    assert store.get_fact(c.id).reason == f"depends on app python_version 3.11, which needs review"


def test_depth_cap_three(store, fx):
    prev = fx.add_fact(subject="s0")
    root, ids = prev, []
    for i in range(1, 5):
        prev = dep(store, fx, f"s{i}", prev)
        ids.append(prev.id)
    assert propagate(store, root, ON) == ids[:3]
    assert store.get_fact(ids[3]).status == Status.current


def test_loop_terminates(store, fx):
    a = fx.add_fact(subject="a")
    b = dep(store, fx, "b", a)
    store.add_edge(a.id, b.id, EdgeType.DEPENDS_ON)
    assert propagate(store, a, ON) == [b.id]


def test_no_rehalving(store, fx):
    a = fx.add_fact(subject="db")
    b = dep(store, fx, "app", a, confidence=0.8, status=Status.needs_review)
    c = dep(store, fx, "web", b, confidence=0.6)
    assert propagate(store, a, ON) == [c.id]  # b traversed, not re-reported
    assert store.get_fact(b.id).confidence == 0.8


def test_historical_untouched_and_not_traversed(store, fx):
    a = fx.add_fact(subject="db")
    b = dep(store, fx, "app", a, status=Status.historical, valid_to=date(2026, 2, 1))
    c = dep(store, fx, "web", b)
    assert propagate(store, a, ON) == []
    assert store.get_fact(b.id).status == Status.historical
    assert store.get_fact(c.id).status == Status.current
