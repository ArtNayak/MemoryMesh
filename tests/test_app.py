from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import ollama
import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).parent.parent / "app.py")
QUESTIONS = ["3.12.1", "3.11", "3.10", "needs review", "frozen", "expired", "(staging)"]


@pytest.fixture
def start(tmp_path, monkeypatch):
    monkeypatch.setenv("MM_APP_DIR", str(tmp_path / "app"))
    monkeypatch.setattr(ollama, "list", lambda: (_ for _ in ()).throw(ConnectionError("off")))

    def make() -> AppTest:
        at = AppTest.from_file(APP, default_timeout=60).run()
        assert not at.exception
        return at
    return make


def click(at: AppTest, label: str) -> None:
    next(b for b in at.button if b.label == label).click()
    at.run()
    assert not at.exception


def test_load_all_matches_demo_table_and_answers_seven_questions(start):
    at = start()
    click(at, "Load all")
    got = [(r["event"], r["d"].decision.value, r["d"].rule) for r in reversed(at.session_state.log)]
    assert got == [("e01", "ADD", 4), ("e02", "ADD", 4), ("e03", "ADD", 4), ("e04", "REPLACE", 8),
                   ("e05", "REJECT", 6), ("e06", "COEXIST", 5), ("e07", "REJECT", 2), ("e08", "ADD", 4),
                   ("e09", "MODIFY", 7), ("e10", "COEXIST", 4)]
    for i, want in enumerate(QUESTIONS):
        at.button(key=f"quick{i}").click()
        at.run()
        assert not at.exception
        answer = next(m.value for m in at.markdown if m.value.startswith("### "))
        assert want in answer, (i, answer)
        if i == 0:  # last-write-wins is wrong on Q1 and shown as an error box
            assert any("python_version: 3.11" in e.value for e in at.error)


def test_refresh_restores_state_and_reset_empties_it(start):
    at = start()
    for _ in range(4):
        click(at, "Load next event")
    again = start()  # a browser refresh = a new session on the same stored graph
    assert again.session_state.cursor == 4 and len(again.session_state.log) == 4
    assert again.session_state.lww.query("server-a", "python_version") == "3.12"
    click(again, "Reset memory")
    assert (again.session_state.cursor, again.session_state.log) == (0, [])
    assert start().session_state.cursor == 0


def test_html_in_a_fact_cannot_break_the_graph(start):
    at = start()
    event = {"id": "j1", "date": "2024-01-20", "source": {"kind": "doc", "author": "<b>x</b>&"}, "text": "t",
             "facts": [{"subject": "server-a", "predicate": "owner", "object": "a</script><img src=x>&b"}]}
    at.text_area(key="raw").set_value(json.dumps(event))
    click(at, "Ingest JSON")
    at.session_state.g_day = date(2024, 1, 20)
    at.run()
    page = at.get("iframe")[0].proto.srcdoc
    # "<" becomes a full-width look-alike; pyvis json-escapes ">" and "&", so no tag or </script> reaches the page
    assert "a</script>" not in page and "<img src=x>" not in page and "<b>x</b>" not in page
    titles = [n.get("title", "") for n in json.loads(re.search(r"nodes = new vis.DataSet\((\[.*?\])\);", page, re.S).group(1))]
    assert any("doc/＜b>x＜/b>&" in t for t in titles)  # the browser sees the text, with "<" neutralised


def test_ollama_off_disables_text_ingest_but_not_the_rest(start):
    at = start()
    assert any("text extraction disabled" in e.value.lower() for e in at.error)
    assert next(b for b in at.button if b.label == "Ingest").disabled
    click(at, "Load all")
    assert len(at.session_state.log) == 10


def test_benchmark_run_equals_saved_results(start):
    at = start()
    click(at, "Run benchmark")
    saved = json.loads((Path(APP).parent / "bench" / "results.json").read_text("utf-8"))
    assert at.session_state.bench == saved


def graph_nodes(at: AppTest) -> dict[str, list[str]]:
    import re
    page = at.get("iframe")[0].proto.srcdoc
    nodes = json.loads(re.search(r"nodes = new vis.DataSet\((\[.*?\])\);", page, re.S).group(1))
    out: dict[str, list[str]] = {}
    for n in nodes:
        out.setdefault(n["label"], []).append(n["color"])
    return out


def test_graph_as_of_colours_and_empty_message(start):
    at = start()
    click(at, "Load all")
    at.session_state.g_day = date(2023, 7, 1)
    at.run()
    nodes = graph_nodes(at)
    assert nodes["python_version=3.11"] == ["#2d6a4f"]  # the live fact on that date is green, not grey
    assert nodes["python_version=3.10"].count("#b3261e") == 0  # the December rumour did not exist yet
    at.session_state.g_ctx = "staging"
    at.run()
    assert any("Nothing valid on this date" in i.value for i in at.info)
    at.session_state.g_day = date(2024, 1, 15)
    at.session_state.g_ctx = "prod"
    at.run()
    assert "#b3261e" in graph_nodes(at)["python_version=3.10"] and graph_nodes(at)["deploy_status=frozen"] == ["#d9dde2"]
