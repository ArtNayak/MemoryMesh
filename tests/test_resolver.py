from __future__ import annotations

from datetime import date

import pytest

from memorymesh import temporal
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


def test_rule_2_same_source_cannot_corroborate_twice(store, fx, run):
    c = fx.add_fact(object="3.11", confidence=0.7)
    src = fx.add_source(trust=0.7, timestamp=D2, event_id="e2")
    for _ in range(3):
        resolve(store, fx.fact(object="3.11", valid_from=D2), src)
    assert store.get_fact(c.id).confidence == 0.8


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


def _replaced_chain(fx):
    """3.10 (D1→D3, historical) then 3.12 current from D3 — as after demo e04."""
    a = fx.add_fact(object="3.10", valid_from=D1, valid_to=D3, status=Status.historical)
    b = fx.add_fact(object="3.12", valid_from=D3, confidence=0.9)
    return a, b


def test_rule_5_backfill_rechains(store, fx, run):
    a, b = _replaced_chain(fx)
    other = fx.add_fact(subject="db", predicate="postgres_version")
    d, *_ = run(at=D4, object="3.11", valid_from=D2, depends_on=other.id)  # arrives late
    n = store.get_fact(d.new_fact)
    assert (d.decision, d.rule, d.reason) == (DecisionLabel.COEXIST, 5, "history backfill")
    assert n.status == Status.historical and (n.valid_from, n.valid_to) == (D2, D3)
    assert store.get_fact(a.id).valid_to == D2 and d.affected == [a.id]
    assert store.get_fact(b.id).status == Status.current and d.flagged == []
    assert store.out_ids(n.id, EdgeType.DEPENDS_ON) == [other.id]


def test_rule_5_keeps_explicit_valid_to(store, fx, run):
    _replaced_chain(fx)
    d, *_ = run(at=D4, object="3.11", valid_from=D2, valid_to=D2.replace(day=15))
    assert store.get_fact(d.new_fact).valid_to == D2.replace(day=15)


def test_rule_5_chain_is_ordered_afterwards(store, fx, run):
    _replaced_chain(fx)
    run(at=D4, object="3.11", valid_from=D2)
    chain = store.facts("server-a", "python_version")
    assert [(f.object, f.valid_to) for f in chain] == [("3.10", D2), ("3.11", D3), ("3.12", None)]


def test_rule_6_low_trust_conflict_disputed(store, fx, run):
    c = fx.add_fact(object="3.12", confidence=0.9)
    other = fx.add_fact(subject="db", predicate="postgres_version")
    d, *_ = run(trust=0.4, at=D2, object="3.10", depends_on=other.id, kind=SourceKind.rumor)
    n = store.get_fact(d.new_fact)
    assert (d.decision, d.rule) == (DecisionLabel.REJECT, 6)
    assert d.reason == "lower-trust conflict with corroborated current fact"
    assert n.status == Status.disputed and d.affected == [c.id]
    assert store.out_ids(n.id, EdgeType.CONTRADICTS) == [c.id]
    assert store.out_ids(n.id, EdgeType.DEPENDS_ON) == []  # never for rule 6
    after = store.get_fact(c.id)
    assert (after.status, after.confidence, after.valid_to) == (Status.current, 0.9, None)


def test_rule_6_dispute_does_not_enter_history_or_as_of(store, fx, run):
    fx.add_fact(object="3.12", confidence=0.9)
    run(trust=0.4, at=D2, object="3.10")
    assert [f.object for f in store.facts("server-a", "python_version", status={Status.current})] == ["3.12"]


def test_rule_7_refinement_moves_dependents_without_flagging(store, fx, run):
    c = fx.add_fact(object="3.12", valid_from=D1, confidence=0.9)
    dependent = fx.add_fact(subject="app", predicate="requires_python", object="3.12")
    store.add_edge(dependent.id, c.id, EdgeType.DEPENDS_ON)
    other = fx.add_fact(subject="db", predicate="postgres_version")
    d, *_ = run(at=D2, object="3.12.1", depends_on=other.id)
    n = store.get_fact(d.new_fact)
    old = store.get_fact(c.id)
    assert (d.decision, d.rule, d.reason) == (DecisionLabel.MODIFY, 7, "refinement of current value")
    assert (old.status, old.valid_to) == (Status.historical, D2) and d.affected == [c.id]
    assert n.status == Status.current and store.out_ids(n.id, EdgeType.REFINES) == [c.id]
    assert store.out_ids(dependent.id, EdgeType.DEPENDS_ON) == [n.id]
    assert store.in_ids(c.id, EdgeType.DEPENDS_ON) == []
    assert store.get_fact(dependent.id).status == Status.current and d.flagged == []
    assert store.out_ids(n.id, EdgeType.DEPENDS_ON) == [other.id]


def test_rule_7_needs_dot_boundary(store, fx, run):
    fx.add_fact(object="3.1", confidence=0.9)
    d, *_ = run(at=D2, object="3.12")  # "3.12" does not refine "3.1"
    assert d.rule == 8


def test_rule_8_replace_flags_dependents(store, fx, run):
    c = fx.add_fact(object="3.10", valid_from=D1, confidence=0.9)
    dependent = fx.add_fact(subject="app", predicate="requires_python", object="3.10", confidence=0.8)
    store.add_edge(dependent.id, c.id, EdgeType.DEPENDS_ON)
    other = fx.add_fact(subject="db", predicate="postgres_version")
    d, *_ = run(at=D3, object="3.12", depends_on=other.id)
    n, old, dep = store.get_fact(d.new_fact), store.get_fact(c.id), store.get_fact(dependent.id)
    assert (d.decision, d.rule, d.reason) == (DecisionLabel.REPLACE, 8, "newer fact replaces current")
    assert (old.status, old.valid_to) == (Status.historical, D3) and d.affected == [c.id]
    assert n.status == Status.current and store.out_ids(n.id, EdgeType.SUPERSEDES) == [c.id]
    assert d.flagged == [dependent.id] and dep.status == Status.needs_review and dep.confidence == 0.4
    assert store.out_ids(n.id, EdgeType.DEPENDS_ON) == [other.id]


def test_rule_8_chat_0_6_vs_changelog_0_9_is_replace_not_dispute(store, fx, run):
    fx.add_fact(object="3.10", confidence=0.9)
    d, *_ = run(trust=0.6, at=D2, object="3.12", kind=SourceKind.chat)  # 0.9 - 0.3 float edge
    assert (d.decision, d.rule) == (DecisionLabel.REPLACE, 8)
    assert store.get_fact(d.new_fact).status == Status.current


def test_rule_8_explicit_valid_to_kept_when_replacement_is_later(store, fx, run):
    c = fx.add_fact(predicate="deploy_status", object="frozen", valid_to=D3)
    d, *_ = run(at=D4, predicate="deploy_status", object="open")  # after the freeze ended
    assert d.rule == 4 and store.get_fact(c.id).valid_to == D3


def test_rule_8_replacement_inside_window_closes_early(store, fx, run):
    c = fx.add_fact(predicate="deploy_status", object="frozen", valid_to=D4)
    d, *_ = run(at=D3, predicate="deploy_status", object="open")
    assert d.rule == 8 and store.get_fact(c.id).valid_to == D3


def test_rule_8_same_day_tie_gives_zero_length_interval(store, fx, run):
    c = fx.add_fact(object="3.10", valid_from=D2, confidence=0.9)
    d, *_ = run(at=D2, object="3.12")
    old = store.get_fact(c.id)  # must reload without validation error
    assert d.rule == 8 and (old.valid_from, old.valid_to) == (D2, D2)
    assert temporal.as_of(store, "server-a", "python_version", D2).id == d.new_fact


def test_decision_log_fields(store, fx, run):
    fx.add_fact(object="3.10", confidence=0.9)
    d, *_ = run(at=D2, object="3.12")
    assert d.at == D2 and d.event_id == "e1"


def test_demo_first_ten_events_reproduce_m13_table(store, fx):
    """Replay e01–e10 straight through resolve (hand-built sources) and check M13."""
    store.add_entity(Entity(id="deploy-script", name="deploy-script"))
    K, T, C, R, Dc = (SourceKind.changelog, SourceKind.ticket, SourceKind.chat,
                      SourceKind.rumor, SourceKind.doc)
    d = date
    # (event, date, kind, subject, predicate, object, extra fields, depends_on)
    events = [
        ("e01", d(2023, 1, 10), K, "server-a", "python_version", "3.10", {}, None),
        ("e02", d(2023, 1, 12), T, "deploy-script", "requires_python", "3.10", {}, "f_0001"),
        ("e03", d(2023, 3, 1), C, "server-a", "owner", "Priya", {}, None),
        ("e04", d(2023, 11, 15), K, "server-a", "python_version", "3.12", {}, None),
        ("e05", d(2023, 11, 16), R, "server-a", "python_version", "3.10", {}, None),
        ("e06", d(2023, 11, 20), K, "server-a", "python_version", "3.11",
         {"valid_from": d(2023, 6, 5)}, None),
        ("e07", d(2023, 11, 22), T, "server-a", "python_version", "3.12", {}, None),
        ("e08", d(2023, 12, 1), C, "server-a", "deploy_status", "frozen",
         {"valid_to": d(2023, 12, 20)}, None),
        ("e09", d(2023, 12, 8), K, "server-a", "python_version", "3.12.1", {}, None),
        ("e10", d(2023, 12, 10), Dc, "server-a", "python_version", "3.11", {"context": "staging"}, None),
    ]
    got = {}
    for eid, day, kind, subj, pred, obj, extra, dep in events:
        src = fx.add_source(kind=kind, trust={K: .9, T: .8, C: .6, R: .4, Dc: .7}[kind],
                            timestamp=day, event_id=eid)
        n = fx.fact(subject=subj, predicate=pred, object=obj, **{"valid_from": day, **extra})
        got[eid] = resolve(store, n, src, dep)

    table = {e: (x.decision.value, x.rule, x.new_fact, x.affected, x.flagged) for e, x in got.items()}
    assert table == {
        "e01": ("ADD", 4, "f_0001", [], []),
        "e02": ("ADD", 4, "f_0002", [], []),
        "e03": ("ADD", 4, "f_0003", [], []),
        "e04": ("REPLACE", 8, "f_0004", ["f_0001"], ["f_0002"]),
        "e05": ("REJECT", 6, "f_0005", ["f_0004"], []),
        "e06": ("COEXIST", 5, "f_0006", ["f_0001"], []),
        "e07": ("REJECT", 2, None, ["f_0004"], []),
        "e08": ("ADD", 4, "f_0007", [], []),
        "e09": ("MODIFY", 7, "f_0008", ["f_0004"], []),
        "e10": ("COEXIST", 4, "f_0009", [], []),
    }
    f = {i: store.get_fact(i) for i in (f"f_000{k}" for k in range(1, 10))}
    assert (f["f_0001"].status, f["f_0001"].valid_to) == (Status.historical, date(2023, 6, 5))
    assert (f["f_0006"].status, f["f_0006"].valid_to) == (Status.historical, date(2023, 11, 15))
    assert (f["f_0004"].status, f["f_0004"].valid_to) == (Status.historical, date(2023, 12, 8))
    assert f["f_0008"].status == Status.current and f["f_0005"].status == Status.disputed
    assert (f["f_0002"].status, f["f_0002"].confidence) == (Status.needs_review, 0.4)
    assert f["f_0004"].confidence == 0.99
