from __future__ import annotations

from datetime import date

import pytest

from memorymesh.models import DecisionLabel, EdgeType, Entity, SourceKind, Status
from memorymesh.resolver import resolve

D1, D2, D3, D4 = date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1), date(2026, 4, 1)


@pytest.fixture(autouse=True)
def _server(store):
    store.add_entity(Entity(id="server-a", name="server-a"))


@pytest.fixture
def run(store, fx):
    """run(trust=…, at=…, depends_on=…, **fact fields) → (Decision, draft)."""
    def _run(trust=0.9, at=D1, depends_on=None, kind=SourceKind.changelog, **kw):
        src = fx.add_source(trust=trust, kind=kind, timestamp=at, event_id="e1")
        n = fx.fact(**{"valid_from": at, **kw})
        return resolve(store, n, src, depends_on), n, src
    return _run


def test_rule_1_below_trust_floor_rejected(store, run):
    d, n, src = run(trust=0.2)
    f = store.get_fact(d.new_fact)
    assert (d.decision, d.rule, d.reason) == (DecisionLabel.REJECT, 1, "below trust floor")
    assert f.status == Status.rejected and f.confidence == 0.2 and f.recorded_at == D1
    assert store.in_ids(f.id, EdgeType.HAS_FACT) == ["server-a"]
    assert store.out_ids(f.id, EdgeType.FROM_SOURCE) == [src.id]
    assert d.at == D1 and d.event_id == "e1" and d.affected == [] and d.flagged == []


def test_rule_1_never_links_dependency(store, fx, run):
    other = fx.add_fact(subject="app")
    d, *_ = run(trust=0.1, depends_on=other.id)
    assert store.out_ids(d.new_fact, EdgeType.DEPENDS_ON) == []


def test_rule_2_duplicate_corroborates(store, fx, run):
    c = fx.add_fact(object="3.11", confidence=0.8)
    d, _, src2 = run(trust=0.7, at=D2, object="3.11")
    c = store.get_fact(c.id)
    assert (d.decision, d.rule, d.new_fact, d.affected) == (DecisionLabel.REJECT, 2, None, [c.id])
    assert d.reason == "duplicate; corroborated by new source"
    assert c.confidence == 0.9 and src2.id in store.out_ids(c.id, EdgeType.FROM_SOURCE)
    assert len(store.facts("server-a", "python_version")) == 1  # nothing stored


def test_rule_2_case_insensitive_and_confidence_cap(store, fx, run):
    c = fx.add_fact(object="Priya", predicate="owner", confidence=0.95)
    d, *_ = run(trust=0.9, at=D2, object="priya", predicate="owner")
    assert d.rule == 2 and store.get_fact(c.id).confidence == 0.99


def test_rule_2_multi_valued_duplicate(store, fx, run):
    c = fx.add_fact(predicate="listens_on", object="80", confidence=0.8)
    c2 = fx.add_fact(predicate="uses_library", object="numpy", confidence=0.8)
    d, *_ = run(predicate="uses_library", object="NumPy")
    assert (d.rule, d.affected) == (2, [c2.id])
    assert store.get_fact(c2.id).confidence == 0.9
