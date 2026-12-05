from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest

from memorymesh.graph_store import GraphStore
from memorymesh.models import Entity, Fact, Source, SourceKind

D = date(2026, 1, 1)


@pytest.fixture
def store(tmp_path):
    return GraphStore(tmp_path)


@pytest.fixture
def fx(store):
    def fact(**kw) -> Fact:
        base = dict(subject="server-a", predicate="python_version", object="3.11",
                    valid_from=D, recorded_at=D, confidence=0.9)
        return Fact(**{**base, **kw})

    def source(**kw) -> Source:
        base = dict(kind=SourceKind.ticket, author="ops", trust=0.8, timestamp=D)
        return Source(**{"id": store.new_source_id(), **base, **kw})

    def add_source(**kw) -> Source:
        s = source(**kw)
        store.add_source(s)
        return s

    def add_fact(source_id: str | None = None, **kw) -> Fact:
        f = fact(**{"id": store.new_fact_id(), **kw})
        if store.get_entity(f.subject) is None:
            store.add_entity(Entity(id=f.subject, name=f.subject))
        store.add_fact(f, source_id or add_source().id)
        return f

    return SimpleNamespace(fact=fact, source=source, add_source=add_source, add_fact=add_fact)
