from __future__ import annotations

from datetime import date

import pytest

from memorymesh.memory import MemoryMesh
from memorymesh.models import EdgeType, EventError, ExtractionError, FactInput, Status

DEMO_TABLE = {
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


def event(id="e1", day="2024-01-01", text="x", facts=None, kind="changelog"):
    return {"id": id, "date": day, "source": {"kind": kind, "author": "a"}, "text": text,
            "facts": facts}


def fact(**kw):
    return {"subject": "server-a", "predicate": "python_version", "object": "3.11", **kw}


def replay(mm, demo_events):
    return {e["id"]: mm.ingest(e) for e in demo_events}


def test_demo_events_file_has_ten_events(demo_events):
    assert [e["id"] for e in demo_events] == [f"e{i:02d}" for i in range(1, 11)]
    assert all(e["text"] and e["facts"] for e in demo_events)


def test_demo_replay_gives_m13_decisions_and_ids(mm, demo_events):
    got = replay(mm, demo_events)
    assert all(len(ds) == 1 for ds in got.values())
    assert {e: (d.decision.value, d.rule, d.new_fact, d.affected, d.flagged)
            for e, [d] in got.items()} == DEMO_TABLE
    assert all(d.event_id == e for e, [d] in got.items())


def test_demo_final_state(mm, demo_events):
    replay(mm, demo_events)
    f = {x.id: x for x in mm.store.facts()}
    assert (f["f_0001"].status, f["f_0001"].valid_to) == (Status.historical, date(2023, 6, 5))
    assert (f["f_0006"].status, f["f_0006"].valid_to) == (Status.historical, date(2023, 11, 15))
    assert (f["f_0004"].status, f["f_0004"].valid_to) == (Status.historical, date(2023, 12, 8))
    assert f["f_0008"].status == Status.current and f["f_0005"].status == Status.disputed
    assert (f["f_0002"].status, f["f_0002"].confidence) == (Status.needs_review, 0.4)
    assert f["f_0004"].confidence == 0.99


def test_entities_and_alias_created_from_events(mm, demo_events):
    replay(mm, demo_events)
    a = mm.store.get_entity("server-a")
    assert a.kind == "server" and a.aliases == ["srv-a", "server A"]
    assert mm.store.get_entity("deploy-script").kind == "script"


def test_dependency_selector_links_current_fact(mm, demo_events):
    replay(mm, demo_events[:2])
    assert mm.store.out_ids("f_0002", EdgeType.DEPENDS_ON) == ["f_0001"]


def test_unresolved_selector_and_unknown_id_warn_without_edge(mm):
    dep = {"subject": "ghost", "predicate": "python_version"}
    [d] = mm.ingest(event("e1", facts=[fact(depends_on=dep)]))
    assert d.warnings == ["depends_on not resolved"]
    [d] = mm.ingest(event("e2", facts=[fact(predicate="owner", object="x", depends_on="f_9999")]))
    assert len(d.warnings) == 1 and "f_9999" in d.warnings[0]
    assert mm.store.out_ids(d.new_fact, EdgeType.DEPENDS_ON) == []


def test_text_only_event_without_extractor_raises_and_leaves_graph_untouched(mm):
    with pytest.raises(ExtractionError, match="needs an extractor"):
        mm.ingest(event("e1", text="server-a is on 3.11"))
    assert mm.store.entities() == [] and mm.store.decisions() == []


def test_fake_extractor_feeds_text_only_event(tmp_path):
    class Fake:
        def extract(self, text, note_date, source_kind, event_id=None):
            return [FactInput(subject="server-a", predicate="python_version", object="3.12")], ["w1"]

    mm = MemoryMesh(tmp_path, extractor=Fake())
    [d] = mm.ingest(event("e1", text="upgraded"))
    assert d.new_fact == "f_0001" and d.warnings == ["w1"]
    assert mm.query("server-a", "python_version") == "3.12"


def test_duplicate_event_id_raises_and_leaves_graph_untouched(mm):
    mm.ingest(event("e1", facts=[fact()]))
    before = (len(mm.store.G), len(mm.store.decisions()))
    with pytest.raises(EventError, match="duplicate event id"):
        mm.ingest(event("e1", facts=[fact(object="3.12")]))
    assert (len(mm.store.G), len(mm.store.decisions())) == before


@pytest.mark.parametrize("bad", [
    fact(predicate="colour"), fact(object="  "), fact(valid_from="2024-01-05", valid_to="2024-01-05"),
])
def test_invalid_fact_raises_before_any_mutation(mm, bad):
    good = fact(subject="srv-new", subject_kind="server")
    with pytest.raises(EventError):
        mm.ingest(event("e1", facts=[good, bad]))
    assert mm.store.entities() == [] and len(mm.store.G) == 0 and mm.store.new_source_id() == "s_0001"


def test_malformed_event_dict_raises_event_error(mm):
    with pytest.raises(EventError):
        mm.ingest({"id": "e1"})


def test_valid_from_defaults_to_event_date(mm):
    [d] = mm.ingest(event("e1", day="2024-02-02", facts=[fact()]))
    assert mm.store.get_fact(d.new_fact).valid_from == date(2024, 2, 2)


def test_reload_from_disk_gives_identical_answers(tmp_path, demo_events):
    mm = MemoryMesh(tmp_path)
    replay(mm, demo_events)
    again = MemoryMesh(tmp_path)
    for d in (date(2023, 3, 1), date(2023, 7, 1), date(2024, 1, 15)):
        assert again.query("server-a", "python_version", as_of=d) == mm.query("server-a", "python_version", as_of=d)
    assert again.store.facts() == mm.store.facts()


def test_decisions_jsonl_line_count_equals_decisions(mm, demo_events):
    replay(mm, demo_events)
    rows = mm.store.decisions()
    assert len(rows) == 10 and rows[6]["new_fact"] is None and rows[6]["event_id"] == "e07"
    assert set(rows[0]) == {"decision", "rule", "reason", "new_fact", "affected", "flagged", "at",
                            "event_id", "warnings"}


def test_reset_clears_everything_and_restarts_ids(mm, demo_events):
    replay(mm, demo_events)
    mm.reset()
    assert mm.store.facts() == [] and mm.store.decisions() == []
    assert mm.ingest(demo_events[0])[0].new_fact == "f_0001"


def test_query_confidence_needs_review(mm, demo_events):
    replay(mm, demo_events)
    q = lambda p, **kw: mm.query("server-a", p, **kw)  # noqa: E731
    assert q("python_version") == "3.12.1" and q("python_version", context="staging") == "3.11"
    assert q("python_version", as_of=date(2023, 3, 1)) == "3.10"
    assert q("python_version", as_of=date(2023, 7, 1)) == "3.11"
    assert q("owner") == "Priya" and q("deploy_status") is None  # freeze expired 2023-12-20
    assert mm.query("srv-a", "owner") == "Priya" and mm.query("ghost", "owner") is None
    assert mm.confidence("server-a", "python_version") == 0.9
    assert mm.confidence("ghost", "python_version") is None
    assert mm.needs_review("deploy-script", "requires_python") and not mm.needs_review("server-a", "owner")
    assert not mm.needs_review("ghost", "owner")


def test_query_multi_valued_is_sorted_comma_joined(mm):
    for i, lib in enumerate(["requests", "attrs", "zlib"]):
        mm.ingest(event(f"e{i}", facts=[fact(predicate="uses_library", object=lib)]))
    assert mm.query("server-a", "uses_library") == "attrs,requests,zlib"
    assert mm.query("server-a", "uses_library", as_of=date(2023, 1, 1)) is None



def test_ask_delegates_to_retrieval(mm, demo_events):
    replay(mm, demo_events)
    card = mm.ask("What Python is server-a on?", today=date(2024, 1, 15))
    assert card.fact.object == "3.12.1"
    assert mm.ask("What Python was srv-a on?", as_of=date(2023, 3, 1)).fact.object == "3.10"  # alias


def test_ask_unknown_entity(mm):
    card = mm.ask("What Python is ghost on?")
    assert not card.found and card.text == "No entity matching the question was found."


def test_run_demo_passes_all_assertions(tmp_path, capsys):
    from scripts.run_demo import main
    assert main(tmp_path) == 0
    out = capsys.readouterr().out
    assert "e04 REPLACE r8 f_0004 affected=[f_0001] flagged=[f_0002]" in out and "FAIL" not in out


def test_text_only_events_through_extractor_carry_warnings_and_hint_selector(tmp_path):
    import json as _json
    from memorymesh.extractor import Extractor

    def chat(**kw):
        note = kw["messages"][-1]["content"]
        if "needs 3.11" in note:
            items = [dict(subject="deploy-script", predicate="requires_python", object="3.11",
                          depends_on_hint=dict(subject="server-a", predicate="python_version")),
                     dict(subject="deploy-script", predicate="colour", object="red")]
        else:
            items = [dict(subject="server-a", predicate="python_version", object="3.11")]
        return {"message": {"content": _json.dumps({"facts": items})}}

    mm = MemoryMesh(tmp_path, extractor=Extractor(model="m", chat=chat, usage_log=tmp_path / "u.jsonl"))
    mm.ingest(event("e1", text="server-a is on 3.11"))
    [d] = mm.ingest(event("e2", text="deploy-script needs 3.11"))
    assert d.warnings and d.warnings[0].startswith("dropped fact: ")  # bad fact dropped, warning carried
    dep = mm.store.get_fact(d.new_fact)
    assert mm.store.out_ids(dep.id, EdgeType.DEPENDS_ON) == ["f_0001"]  # hint resolved to the current fact
    mm.ingest(event("e3", day="2024-02-01", facts=[fact(object="3.12", valid_from="2024-02-01")]))
    assert mm.needs_review("deploy-script", "requires_python")


def test_demo_timing_reports_medians_with_and_without_llm(tmp_path):
    import json as _json
    from memorymesh.extractor import Extractor
    from scripts.run_demo import timing

    def chat(**kw):
        item = dict(subject="server-a", predicate="python_version", object="3.12")
        return {"message": {"content": _json.dumps({"facts": [item]})}}

    plain = timing(runs=3)
    llm = timing(Extractor(model="m", chat=chat, usage_log=tmp_path / "u.jsonl"), runs=3)
    for t in (plain, llm):
        assert set(t) == {"ingest_s", "ask_s"} and all(v >= 0 for v in t.values())
    assert len((tmp_path / "u.jsonl").read_text().splitlines()) == 6  # 3 extracts + 3 phrases
