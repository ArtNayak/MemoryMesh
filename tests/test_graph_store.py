from __future__ import annotations

import os
from datetime import date

import pytest

from memorymesh.graph_store import GraphStore
from memorymesh.models import (Decision, DecisionLabel, EdgeType, Entity, Fact, Source,
                               SourceKind, Status)

D = date(2026, 1, 1)


def _fact(fid, valid_from=D, **kw) -> Fact:
    base = dict(id=fid, subject="server-a", predicate="python_version", object="3.11",
                valid_from=valid_from, recorded_at=D, confidence=0.9)
    return Fact(**{**base, **kw})


def _seed(store) -> str:
    store.add_entity(Entity(id="server-a", name="Server A"))
    sid = store.new_source_id()
    store.add_source(Source(id=sid, kind=SourceKind.ticket, author="a", trust=0.8, timestamp=D))
    return sid


def test_entity_source_fact_round_trip(tmp_path):
    s = GraphStore(tmp_path)
    sid = _seed(s)
    f = _fact(s.new_fact_id())
    s.add_fact(f, sid)
    assert s.get_entity("server-a").name == "Server A" and s.get_entity("x") is None
    assert [e.id for e in s.entities()] == ["server-a"]
    assert s.get_source(sid).author == "a"
    assert s.get_fact("f_0001") == f
    assert [x.id for x in s.sources_of("f_0001")] == [sid]
    assert s.in_ids("f_0001", EdgeType.HAS_FACT) == ["server-a"]


def test_add_fact_requires_entity_and_id(tmp_path):
    s = GraphStore(tmp_path)
    with pytest.raises(RuntimeError):
        s.add_fact(_fact("f_0001"), "s_0001")
    s.add_entity(Entity(id="server-a", name="A"))
    with pytest.raises(RuntimeError):
        s.add_fact(_fact(""), "s_0001")


def test_facts_filters_and_order(tmp_path):
    s = GraphStore(tmp_path)
    sid = _seed(s)
    s.add_fact(_fact("f_0002", date(2026, 3, 1)), sid)
    s.add_fact(_fact("f_0001", date(2026, 3, 1)), sid)
    s.add_fact(_fact("f_0003", D, predicate="os", object="ubuntu-22.04"), sid)
    s.add_fact(_fact("f_0004", D, status=Status.rejected, context="staging"), sid)
    assert [f.id for f in s.facts()] == ["f_0003", "f_0004", "f_0001", "f_0002"]
    assert [f.id for f in s.facts(predicate="python_version", context="prod")] == [
        "f_0001", "f_0002"]
    assert [f.id for f in s.facts(status={Status.rejected})] == ["f_0004"]
    assert s.facts(subject="nope") == []


def test_save_fact_overwrites_and_copies_are_detached(tmp_path):
    s = GraphStore(tmp_path)
    sid = _seed(s)
    s.add_fact(_fact("f_0001"), sid)
    f = s.get_fact("f_0001")
    f.status = Status.historical
    assert s.get_fact("f_0001").status == Status.current
    s.save_fact(f)
    assert s.get_fact("f_0001").status == Status.historical


def test_edges_idempotent_and_sorted(tmp_path):
    s = GraphStore(tmp_path)
    s.add_edge("b", "a", EdgeType.SUPERSEDES)
    s.add_edge("b", "a", EdgeType.SUPERSEDES)
    s.add_edge("c", "a", EdgeType.SUPERSEDES)
    s.add_edge("b", "a", EdgeType.REFINES)
    assert s.in_ids("a", EdgeType.SUPERSEDES) == ["b", "c"]
    assert s.out_ids("b", EdgeType.SUPERSEDES) == ["a"]
    s.remove_edge("b", "a", EdgeType.SUPERSEDES)
    assert s.in_ids("a", EdgeType.SUPERSEDES) == ["c"]
    assert s.in_ids("a", EdgeType.REFINES) == ["b"]


def test_ids_increment_and_persist(tmp_path):
    s = GraphStore(tmp_path)
    assert (s.new_fact_id(), s.new_fact_id(), s.new_source_id()) == ("f_0001", "f_0002", "s_0001")
    s.save()
    t = GraphStore(tmp_path)
    assert (t.new_fact_id(), t.new_source_id()) == ("f_0003", "s_0002")


def test_save_reload_identical_and_atomic(tmp_path):
    s = GraphStore(tmp_path)
    sid = _seed(s)
    s.add_fact(_fact("f_0001", valid_to=date(2026, 5, 1)), sid)
    s.add_edge("f_0001", "f_0001", EdgeType.DEPENDS_ON)
    s.save()
    assert not list(tmp_path.glob("*.tmp"))
    t = GraphStore(tmp_path)
    assert t.facts() == s.facts() and t.entities() == s.entities()
    assert t.sources_of("f_0001") == s.sources_of("f_0001")
    assert t.out_ids("f_0001", EdgeType.DEPENDS_ON) == ["f_0001"]


def test_decisions_append_and_read(tmp_path):
    s = GraphStore(tmp_path)
    assert s.decisions() == []
    for i in (1, 2):
        s.append_decision(Decision(decision=DecisionLabel.ADD, rule=i, reason="r",
                                   new_fact=None, at=D))
    assert [d["rule"] for d in GraphStore(tmp_path).decisions()] == [1, 2]
    assert GraphStore(tmp_path).decisions()[0]["at"] == "2026-01-01"


def test_reset_clears_everything(tmp_path):
    s = GraphStore(tmp_path)
    _seed(s)
    s.append_decision(Decision(decision=DecisionLabel.ADD, rule=1, reason="r",
                               new_fact=None, at=D))
    s.save()
    s.reset()
    assert s.entities() == [] and s.decisions() == [] and s.new_fact_id() == "f_0001"
    assert not (tmp_path / "memory.json").exists()


def test_corrupt_file_raises(tmp_path):
    (tmp_path / "memory.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(RuntimeError, match="memory.json is corrupt"):
        GraphStore(tmp_path)


def test_fx_fixture_builds_linked_facts(store, fx):
    a, b = fx.add_fact(), fx.add_fact(predicate="os", object="ubuntu-22.04")
    assert (a.id, b.id) == ("f_0001", "f_0002")
    assert [f.id for f in store.facts(subject="server-a")] == ["f_0001", "f_0002"]
    assert store.sources_of("f_0002")[0].id == "s_0002"


def test_save_retries_when_replace_is_briefly_locked(store, monkeypatch):
    real, calls = os.replace, []

    def flaky(a, b):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError("locked")
        real(a, b)

    monkeypatch.setattr(os, "replace", flaky)
    monkeypatch.setattr("time.sleep", lambda s: None)
    store.save()
    assert len(calls) == 3 and (store.dir / "memory.json").exists()


def test_save_raises_after_five_locked_attempts_and_removes_tmp(store, monkeypatch):
    def locked(a, b):
        raise PermissionError("locked")

    monkeypatch.setattr(os, "replace", locked)
    monkeypatch.setattr("time.sleep", lambda s: None)
    with pytest.raises(PermissionError):
        store.save()
    assert not list(store.dir.glob("*.tmp"))
