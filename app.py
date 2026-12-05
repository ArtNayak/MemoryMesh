"""streamlit run app.py — MemoryMesh demo UI. Renders MemoryMesh; holds no business logic (M14)."""
from __future__ import annotations

import html
import json
import os
import re
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st
from pyvis.network import Network

from bench.run_benchmark import SYSTEMS, run as run_benchmark
from memorymesh import temporal
from memorymesh.baselines import LastWriteWins
from memorymesh.extractor import Extractor
from memorymesh.memory import MemoryMesh
from memorymesh.models import Decision, EdgeType, EventError, ExtractionError, SourceKind, Status

ROOT = Path(__file__).parent
STATUS_COLOUR = {"current": "#2e7d32", "historical": "#9e9e9e", "disputed": "#c62828",
                 "needs_review": "#ef6c00", "expired": "#bdbdbd"}
EDGE_STYLE = {EdgeType.SUPERSEDES: ("#757575", False), EdgeType.REFINES: ("#1565c0", False),
              EdgeType.CONTRADICTS: ("#c62828", True), EdgeType.DEPENDS_ON: ("#ef6c00", True),
              EdgeType.HAS_FACT: ("#90a4ae", False)}
BADGE = {"ADD": "green", "REPLACE": "green", "MODIFY": "blue", "COEXIST": "blue", "REJECT": "red"}
QUICK = ["What Python is server-a on?", "What Python was server-a on 2023-07-01?",
         "What Python was server-a on 2023-03-01?", "Is the deploy script still valid?",
         "Was server-a frozen on 2023-12-15?", "Is server-a frozen today?",
         "What Python does server-a run in staging?"]


def ollama_up() -> bool:
    try:
        import ollama
        ollama.list()
        return True
    except Exception:  # noqa: BLE001 - any failure means "text extraction disabled"
        return False


def reset() -> None:
    s = st.session_state
    s.mm.reset()
    s.lww, s.cursor, s.log, s.n_user = LastWriteWins(), 0, [], 0


def fact_text(d: Decision) -> str | None:
    f = st.session_state.mm.store.get_fact(d.new_fact) if d.new_fact else None
    return f and f"{f.subject} {f.predicate} = {f.object} (from {f.valid_from})"


def init() -> None:
    s = st.session_state
    if "mm" in s:
        return
    s.ollama = ollama_up()
    s.extractor = Extractor()
    s.mm = MemoryMesh(Path(os.environ.get("MM_APP_DIR", ROOT / "data" / "runtime" / "app")),
                      s.extractor if s.ollama else None)
    s.events = json.loads((ROOT / "data" / "demo_events.json").read_text("utf-8"))
    # a browser refresh is a new session: rebuild the UI state from the stored graph (Reset starts empty)
    done = {x.event_id for x in s.mm.store.sources()}
    s.cursor = next((i for i, e in enumerate(s.events) if e["id"] not in done), len(s.events))
    s.lww = LastWriteWins()  # shortcut: typed JSON events added by hand are not replayed into it
    for e in s.events[:s.cursor]:
        s.lww.ingest(e)
    s.n_user = max((int(i[1:]) for i in done if re.fullmatch(r"u\d+", i)), default=0)
    s.log = [{"event": x["event_id"], "d": (d := Decision(**x)), "fact": fact_text(d)}
             for x in reversed(s.mm.store.decisions())]


def ingest(event: dict) -> None:
    s = st.session_state
    try:
        decisions = s.mm.ingest(event)
    except (EventError, ExtractionError) as e:
        st.error(str(e))
        return
    s.lww.ingest(event)
    for d in decisions:
        s.log.insert(0, {"event": event["id"], "d": d, "fact": fact_text(d)})


def decision_cards(limit: int | None = None) -> None:
    for row in st.session_state.log[:limit]:
        d = row["d"]
        with st.container(border=True):
            st.markdown(f"**{row['event']}** :{BADGE[d.decision.value]}-badge[{d.decision.value}] rule {d.rule}"
                        + (f" · {row['fact']}" if row["fact"] else ""))
            st.caption(d.reason)
            if d.affected or d.flagged:
                st.write(f"affected: {', '.join(d.affected) or '-'} · flagged for review: {', '.join(d.flagged) or '-'}")
            for w in d.warnings:
                st.warning(w)


def ingest_tab() -> None:
    s = st.session_state
    st.subheader("Demo events")
    nxt = s.events[s.cursor] if s.cursor < len(s.events) else None
    if nxt:
        st.info(f"Next: **{nxt['id']}** · {nxt['date']} · {nxt['source']['kind']} · {nxt['text']}")
    else:
        st.success("All demo events loaded.")
    c1, c2 = st.columns(2)
    if c1.button("Load next event", disabled=nxt is None):
        ingest(nxt)
        s.cursor += 1
        st.rerun()
    if c2.button("Load all", disabled=nxt is None):
        for e in s.events[s.cursor:]:
            ingest(e)
        s.cursor = len(s.events)
        st.rerun()

    st.subheader("Free-text note")
    if not s.ollama:
        st.warning("Text extraction disabled: Ollama is not reachable. Typed (JSON) events still work.")
    with st.form("note"):
        text = st.text_area("Note", placeholder="server-a moved to Ubuntu 24.04 today")
        a, b, c = st.columns(3)
        kind = a.selectbox("Source kind", [k.value for k in SourceKind], index=2)
        author = b.text_input("Author", "ops")
        day = c.date_input("Note date", date.today())
        if st.form_submit_button("Ingest", disabled=not s.ollama) and text.strip():
            s.n_user += 1
            ingest({"id": f"u{s.n_user:02d}", "date": day.isoformat(), "text": text,
                    "source": {"kind": kind, "author": author}})
    with st.expander("Structured JSON event"):
        raw = st.text_area("One event as JSON", height=160, key="raw")
        if st.button("Ingest JSON"):
            try:
                ingest(json.loads(raw))
            except (ValueError, TypeError) as e:  # bad JSON or a non-object
                st.error(f"Invalid JSON event: {e}")
    st.subheader("Decisions")
    decision_cards()


def graph_html(store, d: date, context: str, with_sources: bool) -> str | None:
    net = Network(height="500px", width="100%", directed=True, cdn_resources="in_line")
    net.barnes_hut(gravity=-8000, central_gravity=0.3, spring_length=150, overlap=1)  # default-ish pull, no node on another
    drawn: dict[str, str] = {}
    label = lambda t: t.replace("<", "＜")  # noqa: E731 - "<" in a label could close pyvis's <script>

    def add(f) -> None:
        status = temporal.effective_status(f, d)
        if status == "historical" and temporal.valid_at(f, d):
            status = "current"  # as of d this was the live fact, whatever happened to it later
        srcs = "; ".join(f"{x.kind.value}/{x.author} {x.timestamp} trust {x.trust}" for x in store.sources_of(f.id))
        net.add_node(f.id, label=label(f"{f.predicate}={f.object}"), shape="box", color=STATUS_COLOUR[status],
                     font={"color": "white", "size": 18}, title=html.escape(f"{f.valid_from} -> {f.valid_to or 'open'} | "
                     f"{status} | confidence {f.confidence:.2f} | {srcs}"))
        drawn[f.id] = f.subject

    for f in store.facts(context=context):
        status = temporal.effective_status(f, d)
        if f.status == Status.disputed and f.recorded_at > d:
            continue  # a rumour that had not been recorded yet on that date
        if f.status != Status.rejected and (temporal.valid_at(f, d) or status in ("disputed", "needs_review", "expired")):
            add(f)
    for u, v, t in list(store.G.edges(keys=True)):  # one hop along fact-to-fact edges, so a flagged fact shows what it depends on
        other = store.get_fact(v) if u in drawn and t != EdgeType.HAS_FACT and t != EdgeType.FROM_SOURCE else None
        if other and v not in drawn and other.status != Status.rejected:
            add(other)
    for e in {*drawn.values()}:
        net.add_node(e, label=label(e), shape="box", color="#1565c0", font={"color": "white", "size": 18})
    for u, v, t in store.G.edges(keys=True):
        t = EdgeType(t)
        if t == EdgeType.FROM_SOURCE:
            if with_sources and u in drawn:
                net.add_node(v, label="", shape="dot", size=6, color="#9e9e9e", title=v)
                net.add_edge(u, v, color="#e0e0e0", title="FROM_SOURCE")
        elif v in drawn and (u in drawn or u in drawn.values()):
            colour, dashed = EDGE_STYLE[t]
            net.add_edge(u, v, color=colour, dashes=dashed, title=t.value)
    return net.generate_html() if drawn else None


def graph_tab() -> None:
    store = st.session_state.mm.store
    a, b, c = st.columns(3)
    day = a.date_input("As of", date.today(), key="g_day")
    context = b.selectbox("Context", ["prod", "staging"], key="g_ctx")
    with_sources = c.checkbox("Show sources", key="g_src")
    html = graph_html(store, day, context, with_sources)
    if html is None:
        st.info("Nothing valid on this date in this context." if store.facts() else
                "Nothing to draw yet: load some events on the Ingest tab.")
        return
    st.iframe(html, height=520)
    st.markdown(" ".join(f":{c}-badge[{n}]" for n, c in [("current", "green"), ("historical", "gray"),
                ("disputed", "red"), ("needs review", "orange"), ("entity", "blue")])
                + "  \nedges: grey = supersedes, blue = refines, red dashed = contradicts, orange dashed = depends on")


def table(facts) -> pd.DataFrame:
    return pd.DataFrame([{"fact": f"{f.predicate} = {f.object}", "valid_from": f.valid_from, "valid_to": f.valid_to,
                          "status": f.status.value, "confidence": f.confidence} for f in facts])


def ask_tab() -> None:
    s = st.session_state
    st.write("Quick questions")
    for i, q in enumerate(QUICK):
        st.button(q, key=f"quick{i}", on_click=lambda q=q: s.update(q=q))
    question = st.text_input("Question", key="q")
    a, b, c = st.columns(3)
    as_of = a.date_input("As of", date.today(), key="a_day") if a.checkbox("Choose a date") else None
    context = b.selectbox("Context", ["auto", "prod", "staging"])
    phrase = c.checkbox("Phrase with LLM", disabled=not s.ollama)
    if not question.strip():
        return
    card = s.mm.ask(question, as_of, None if context == "auto" else context, date.today())
    left, right = st.columns(2)
    with left:
        st.markdown("#### MemoryMesh")
        if phrase:
            try:
                st.markdown(f"### {s.extractor.phrase(card)}")
            except ExtractionError as e:
                st.error(str(e))
        st.markdown(f"### {card.text}")
        if card.sources:
            st.caption("Sources: " + ", ".join(f"{x.kind.value}/{x.author} ({x.timestamp})" for x in card.sources))
    with right:
        st.markdown("#### Last-write-wins would say")
        if card.entity and card.predicate and card.intent in ("CURRENT", "AS_OF"):
            lww = s.lww.query(card.entity, card.predicate, card.context.value)
            mine = card.fact.object if card.fact else None
            (st.success if lww == mine else st.error)(f"{card.entity} {card.predicate}: {lww}")
        else:
            st.caption("Only for a single-fact question.")
    for title, facts in (("History", card.history), ("Disputes", card.disputes), ("Needs review", card.needs_review)):
        with st.expander(f"{title} ({len(facts)})", expanded=title == "History" and bool(facts)):
            st.dataframe(table(facts)) if facts else st.write("None.")
    with st.expander(f"Sources ({len(card.sources)})"):
        st.dataframe(pd.DataFrame([{"kind": x.kind.value, "author": x.author, "date": x.timestamp, "trust": x.trust}
                                   for x in card.sources]))


def benchmark_tab() -> None:
    saved = ROOT / "bench" / "results.json"
    st.caption("Synthetic benchmark: 55 cases, 11 categories (see README for what it does and does not prove).")
    if st.button("Run benchmark"):
        with st.spinner("Running 55 cases..."):
            st.session_state.bench = run_benchmark(out_path=None)  # never overwrite the committed results
    res = st.session_state.get("bench")
    if res is None and saved.exists():
        res = json.loads(saved.read_text("utf-8"))
        st.caption(f"Saved results from bench/results.json (modified {pd.Timestamp(saved.stat().st_mtime, unit='s'):%Y-%m-%d %H:%M}).")
    if res is None:
        return
    sysm = res["systems"]
    rows = {c: {n: sysm[n]["by_category"][c]["accuracy"] for n in SYSTEMS} for c in sysm["MemoryMesh"]["by_category"]}
    rows["OVERALL"] = {n: sysm[n]["overall"] for n in SYSTEMS}
    df = pd.DataFrame(rows).T
    st.dataframe(df.style.format("{:.1%}"))
    st.bar_chart(df)
    st.metric("MemoryMesh decision accuracy", f"{sysm['MemoryMesh']['decision_accuracy']:.0%}")


def main() -> None:
    st.set_page_config(page_title="MemoryMesh", layout="wide")
    init()
    s = st.session_state
    with st.sidebar:
        st.title("MemoryMesh")
        st.caption("Conflict-aware temporal memory for infrastructure facts")
        if st.button("Reset memory"):
            reset()
            st.rerun()
        (st.success if s.ollama else st.error)(f"Ollama {'ready' if s.ollama else 'not reachable: text extraction disabled'}")
        st.caption(f"Model: {s.extractor.model}")
    for tab, fn in zip(st.tabs(["Ingest", "Graph", "Ask", "Benchmark"]),
                       (ingest_tab, graph_tab, ask_tab, benchmark_tab)):
        with tab:
            fn()


main()
