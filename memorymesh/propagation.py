from __future__ import annotations

from collections import deque
from datetime import date

from memorymesh.graph_store import GraphStore
from memorymesh.models import EdgeType, Fact, Status
from memorymesh.predicates import DEPENDENCY_MAX_DEPTH, NEEDS_REVIEW_FACTOR


def propagate(store: GraphStore, closed: Fact, on: date) -> list[str]:
    queue, visited, flagged = deque([(closed, 1)]), {closed.id}, []
    while queue:
        parent, depth = queue.popleft()
        if depth > DEPENDENCY_MAX_DEPTH:
            continue
        for did in store.in_ids(parent.id, EdgeType.DEPENDS_ON):
            if did in visited:
                continue
            visited.add(did)
            d = store.get_fact(did)
            if d is None or d.status not in (Status.current, Status.needs_review):
                continue
            if d.status == Status.current:
                d.status = Status.needs_review
                d.confidence = round(d.confidence * NEEDS_REVIEW_FACTOR, 4)
                d.reason = (f"depends on {parent.subject} {parent.predicate} {parent.object}, "
                            f"replaced on {on}" if depth == 1 else
                            f"depends on {parent.subject} {parent.predicate} {parent.object}, "
                            "which needs review")
                store.save_fact(d)
                flagged.append(did)
            queue.append((d, depth + 1))
    return flagged
