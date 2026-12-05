from __future__ import annotations

from datetime import date

from memorymesh import propagation, temporal
from memorymesh.graph_store import GraphStore
from memorymesh.models import Decision, DecisionLabel, EdgeType, Fact, Source, Status
from memorymesh.predicates import (CONFIDENCE_CAP, CORROBORATION_BONUS, DISPUTE_MARGIN,
                                   TRUST_FLOOR, is_multi)


def _active(f: Fact, d: date) -> bool:
    return f.valid_to is None or d < f.valid_to


def resolve(store: GraphStore, n: Fact, src: Source, depends_on: str | None = None) -> Decision:
    t = src.trust
    n.confidence = min(t, CONFIDENCE_CAP)
    n.recorded_at = src.timestamp

    def keep(status: Status) -> None:
        n.id = store.new_fact_id()
        n.status = status
        store.add_fact(n, src.id)

    def dep() -> None:
        if depends_on:
            store.add_edge(n.id, depends_on, EdgeType.DEPENDS_ON)

    def decide(label, rule, reason, affected=(), flagged=(), new=True) -> Decision:
        return Decision(decision=label, rule=rule, reason=reason, new_fact=n.id if new else None,
                        affected=list(affected), flagged=list(flagged), at=src.timestamp,
                        event_id=src.event_id)

    if t < TRUST_FLOOR:
        keep(Status.rejected)
        return decide(DecisionLabel.REJECT, 1, "below trust floor")

    multi = is_multi(n.predicate)
    G = store.facts(n.subject, n.predicate, n.context, {Status.current, Status.historical})
    live = [f for f in G if f.status == Status.current and _active(f, n.valid_from)]
    if multi:
        C = next((f for f in live if f.object.casefold() == n.object.casefold()), None)
    elif len(live) > 1:
        raise RuntimeError(f"{len(live)} active current facts for {n.subject} {n.predicate}")
    else:
        C = live[0] if live else None

    if C and C.object.casefold() == n.object.casefold():
        if src.id not in store.out_ids(C.id, EdgeType.FROM_SOURCE):
            store.add_edge(C.id, src.id, EdgeType.FROM_SOURCE)
            C.confidence = round(min(C.confidence + CORROBORATION_BONUS, CONFIDENCE_CAP), 4)  # once per source
            store.save_fact(C)
        return decide(DecisionLabel.REJECT, 2, "duplicate; corroborated by new source",
                      [C.id], new=False)

    if multi:
        keep(Status.current)
        dep()
        return decide(DecisionLabel.COEXIST, 3, "multi-valued predicate")

    if C is None:
        elsewhere = any(f.context != n.context for f in
                        store.facts(n.subject, n.predicate, None, {Status.current, Status.historical}))
        keep(Status.current)
        dep()
        return (decide(DecisionLabel.COEXIST, 4, "new context") if elsewhere
                else decide(DecisionLabel.ADD, 4, "first fact"))

    if n.valid_from < C.valid_from:
        n.id = store.new_fact_id()
        n.status = Status.historical
        changed = temporal.rechain(G + [n])
        for f in changed:
            if f.id != n.id:
                store.save_fact(f)
        store.add_fact(n, src.id)
        dep()
        return decide(DecisionLabel.COEXIST, 5, "history backfill",
                      [f.id for f in changed if f.id != n.id])

    if round(t, 2) < round(C.confidence - DISPUTE_MARGIN, 2):
        keep(Status.disputed)
        store.add_edge(n.id, C.id, EdgeType.CONTRADICTS)
        return decide(DecisionLabel.REJECT, 6,
                      "lower-trust conflict with corroborated current fact", [C.id])

    keep(Status.current)
    C.status = Status.historical
    C.valid_to = n.valid_from if C.valid_to is None else min(C.valid_to, n.valid_from)
    store.save_fact(C)
    dep()

    if n.object.casefold().startswith(C.object.casefold() + "."):
        store.add_edge(n.id, C.id, EdgeType.REFINES)
        for d_id in store.in_ids(C.id, EdgeType.DEPENDS_ON):
            store.remove_edge(d_id, C.id, EdgeType.DEPENDS_ON)
            store.add_edge(d_id, n.id, EdgeType.DEPENDS_ON)
        return decide(DecisionLabel.MODIFY, 7, "refinement of current value", [C.id])

    store.add_edge(n.id, C.id, EdgeType.SUPERSEDES)
    flagged = propagation.propagate(store, C, n.valid_from)
    return decide(DecisionLabel.REPLACE, 8, "newer fact replaces current", [C.id], flagged)
