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


def test_rule_3_multi_valued_coexists(store, fx, run):
    fx.add_fact(predicate="uses_library", object="numpy")
    d, *_ = run(predicate="uses_library", object="pandas")
    assert (d.decision, d.rule, d.reason) == (DecisionLabel.COEXIST, 3, "multi-valued predicate")
    assert store.get_fact(d.new_fact).status == Status.current
    assert len(store.facts("server-a", "uses_library")) == 2


def test_rule_3_links_dependency(store, fx, run):
    other = fx.add_fact(subject="db", predicate="postgres_version")
    d, *_ = run(predicate="uses_library", object="numpy", depends_on=other.id)
    assert store.out_ids(d.new_fact, EdgeType.DEPENDS_ON) == [other.id]


def test_rule_4_first_fact_add(store, fx, run):
    other = fx.add_fact(subject="db", predicate="postgres_version")
    d, n, _ = run(trust=1.0, object="3.10", depends_on=other.id)
    f = store.get_fact(d.new_fact)
    assert (d.decision, d.rule, d.reason) == (DecisionLabel.ADD, 4, "first fact")
    assert f.status == Status.current and f.confidence == 0.99 and f.id == "f_0002"
    assert store.out_ids(f.id, EdgeType.DEPENDS_ON) == [other.id]


def test_rule_4_trust_floor_is_inclusive(run):
    d, *_ = run(trust=0.3)
    assert (d.rule, d.decision) == (4, DecisionLabel.ADD)


def test_rule_4_new_context_coexist(store, fx, run):
    fx.add_fact(object="3.10")  # prod
    d, *_ = run(object="3.11", context="staging")
    assert (d.decision, d.rule, d.reason) == (DecisionLabel.COEXIST, 4, "new context")
    assert store.get_fact("f_0001").status == Status.current  # prod untouched


def test_rule_4_expired_fact_is_history_not_duplicate(store, fx, run):
    old = fx.add_fact(predicate="deploy_status", object="frozen", valid_to=D2)  # still "current"
    d, *_ = run(at=D3, predicate="deploy_status", object="frozen")
    assert (d.rule, d.decision) == (4, DecisionLabel.ADD)
    assert store.get_fact(old.id).status == Status.current  # never closed or flagged


def test_multiple_expired_current_facts_coexist(store, fx, run):
    fx.add_fact(predicate="deploy_status", object="frozen", valid_to=D2)
    fx.add_fact(predicate="deploy_status", object="frozen", valid_from=D2, valid_to=D3)
    d, *_ = run(at=D4, predicate="deploy_status", object="frozen")
    assert d.rule == 4
