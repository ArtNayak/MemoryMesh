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
