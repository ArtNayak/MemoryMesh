"""streamlit run app.py — MemoryMesh demo UI. Renders MemoryMesh; holds no business logic (M14)."""
from __future__ import annotations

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
STATUS_COLOUR = {"current": "#2f9e6b", "historical": "#6b7785", "disputed": "#d64550",
                 "needs_review": "#e3b341", "expired": "#2a2a2a"}
EDGE_STYLE = {EdgeType.SUPERSEDES: ("#8b93a0", False), EdgeType.REFINES: ("#ff7a1a", False),
              EdgeType.CONTRADICTS: ("#d64550", True), EdgeType.DEPENDS_ON: ("#e3b341", True),
              EdgeType.HAS_FACT: ("#4a4a4a", False)}
BADGE = {"ADD": "green", "REPLACE": "green", "MODIFY": "blue", "COEXIST": "blue", "REJECT": "red"}
QUICK = ["What Python is server-a on?", "What Python was server-a on 2023-07-01?",
         "What Python was server-a on 2023-03-01?", "Is the deploy script still valid?",
         "Was server-a frozen on 2023-12-15?", "Is server-a frozen today?",
         "What Python does server-a run in staging?"]
MONO = 'Consolas, "Cascadia Mono", monospace'
CSS = f"""<style>
[data-testid="stHeader"], [data-testid="stSidebarCollapsedControl"] {{display: none}}
.block-container {{max-width: 1180px; padding: 1.4rem 2rem 3rem}}
.mm-word {{font-size: 1.35rem; font-weight: 650; letter-spacing: -.01em}}
.mm-sub {{color: #8b8b8b; font-size: .85rem; margin-top: .1rem}}
.mm-label {{font-size: .72rem; font-weight: 600; letter-spacing: .09em; text-transform: uppercase; color: #8b8b8b; margin: 1.1rem 0 .4rem}}
.mm-status {{font-size: .8rem; color: #8b8b8b; text-align: right}}
.mm-dot {{display: inline-block; width: .5rem; height: .5rem; border-radius: 50%; margin-right: .4rem; background: #d64550}}
.mm-dot.ok {{background: #2f9e6b}}
code {{font-family: {MONO}; font-size: .85em}}
.mm-legend {{font-size: .8rem; color: #8b8b8b; margin-top: .6rem}}
.mm-legend i {{display: inline-block; width: .65rem; height: .65rem; border-radius: 2px; margin: 0 .35rem 0 .9rem; vertical-align: -1px}}
.mm-legend i:first-child {{margin-left: 0}}
[data-testid="stTabs"] button[role="tab"] {{font-size: .95rem; padding: .5rem 1rem}}
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stExpander"] {{border-color: #2a2a2a; box-shadow: none}}
[data-testid="stMetricValue"] {{font-family: {MONO}; font-weight: 500}}
.stButton button {{box-shadow: none}}
.st-key-quick button, .st-key-quick button > div {{justify-content: flex-start; text-align: left; width: 100%}}
h3 {{font-size: 1.3rem !important; font-weight: 600 !important; line-height: 1.4 !important}}
iframe {{border: 1px solid #2a2a2a; border-radius: 4px}}
</style>"""


def label(text: str) -> None:  # text is always a literal from this file, never user input
    st.markdown(f'<div class="mm-label">{text}</div>', unsafe_allow_html=True)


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
    if not st.session_state.log:
        st.caption("No decisions yet. Load an event and each rule decision appears here.")
    for row in st.session_state.log[:limit]:
        d = row["d"]
        with st.container(border=True):
            st.markdown(f"**{row['event']}** &nbsp; :{BADGE[d.decision.value]}-badge[{d.decision.value}] &nbsp; rule {d.rule}"
                        + (f"  \n{row['fact']}" if row["fact"] else ""))
            st.caption(d.reason)
            if d.affected or d.flagged:
                st.caption(f"affected: {', '.join(d.affected) or '-'} · flagged for review: {', '.join(d.flagged) or '-'}")
            for w in d.warnings:
                st.warning(w)


def ingest_tab() -> None:
    s = st.session_state
    left, right = st.columns([5, 6], gap="large")
    with left:
        label("Demo events")
        nxt = s.events[s.cursor] if s.cursor < len(s.events) else None
        st.progress(s.cursor / len(s.events), text=f"{s.cursor} of {len(s.events)} loaded")
        if nxt:
            st.markdown(f"**{nxt['id']}** · {nxt['date']} · {nxt['source']['kind']}  \n> {nxt['text']}")
        else:
            st.caption("All demo events are loaded.")
        c1, c2 = st.columns(2)
        if c1.button("Load next event", disabled=nxt is None, type="primary", width="stretch"):
            ingest(nxt)
            s.cursor += 1
            st.rerun()
        if c2.button("Load all", disabled=nxt is None, width="stretch"):
            for e in s.events[s.cursor:]:
                ingest(e)
            s.cursor = len(s.events)
            st.rerun()

        label("Free-text note")
        if not s.ollama:
            st.error("Text extraction disabled: Ollama is not reachable. Typed (JSON) events still work.")
        with st.form("note", border=False):
            text = st.text_area("Note", placeholder="server-a moved to Ubuntu 24.04 today", label_visibility="collapsed")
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
    with right:
        label(f"Decisions ({len(s.log)})")
        with st.container(height=680, border=False):
            decision_cards()


def graph_html(store, d: date, context: str, with_sources: bool) -> str | None:
    net = Network(height="500px", width="100%", directed=True, cdn_resources="in_line", bgcolor="#0a0a0a")
    net.barnes_hut(gravity=-3000, central_gravity=0.5, spring_length=100, overlap=1)  # default-ish pull, no node on another
    drawn: dict[str, str] = {}
    label_ = lambda t: t.replace("<", "＜")  # noqa: E731 - "<" in a label could close pyvis's <script>

    def add(f) -> None:
        status = temporal.effective_status(f, d)
        if status == "historical" and temporal.valid_at(f, d):
            status = "current"  # as of d this was the live fact, whatever happened to it later
        srcs = "; ".join(f"{x.kind.value}/{x.author} {x.timestamp} trust {x.trust}" for x in store.sources_of(f.id))
        net.add_node(f.id, label=label_(f"{f.predicate}={f.object}"), shape="box", color=STATUS_COLOUR[status],
                     font={"color": "#ededed" if status in ("expired",) else "#0a0a0a" if status == "needs_review" else "white", "size": 26, "face": "Segoe UI"},
                     title=label_(f"{f.valid_from} to {f.valid_to or 'open'} | {status} | confidence {f.confidence:.2f} | {srcs}"))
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
        net.add_node(e, label=label_(e), shape="box", color="#ededed",
                     font={"color": "#0a0a0a", "size": 26, "face": "Segoe UI"})
    for u, v, t in store.G.edges(keys=True):
        t = EdgeType(t)
        if t == EdgeType.FROM_SOURCE:
            if with_sources and u in drawn:
                net.add_node(v, label="", shape="dot", size=6, color="#6b7785", title=v)
                net.add_edge(u, v, color="#3a3a3a", title="FROM_SOURCE")
        elif v in drawn and (u in drawn or u in drawn.values()):
            colour, dashed = EDGE_STYLE[t]
            net.add_edge(u, v, color=colour, dashes=dashed, title=t.value, width=1 if t == EdgeType.HAS_FACT else 2)
    dark = "<style>html, body {background: #0a0a0a; margin: 0} .card {border: 0 !important; background: #0a0a0a}</style></head>"
    return net.generate_html().replace("</head>", dark, 1) if drawn else None


def graph_tab() -> None:
    store = st.session_state.mm.store
    a, b, c = st.columns([2, 2, 3], vertical_alignment="bottom")
    day = a.date_input("As of", date.today(), key="g_day")
    context = b.selectbox("Context", ["prod", "staging"], key="g_ctx")
    with_sources = c.checkbox("Show sources", key="g_src")
    html = graph_html(store, day, context, with_sources)
    if html is None:
        st.info("Nothing valid on this date in this context." if store.facts() else
                "Nothing to draw yet: load some events on the Ingest tab.")
        return
    st.iframe(html, height=520)
    key = "".join(f'<i style="background:{STATUS_COLOUR[k]}"></i>{n}' for k, n in
                  [("current", "current"), ("historical", "historical"), ("disputed", "disputed"),
                   ("needs_review", "needs review"), ("expired", "expired")]) + '<i style="background:#ededed"></i>entity'
    st.markdown(f'<div class="mm-legend">{key}</div><div class="mm-legend">edges: grey supersedes · orange refines · '
                'red dashed contradicts · yellow dashed depends on</div>', unsafe_allow_html=True)


def table(facts) -> pd.DataFrame:
    return pd.DataFrame([{"fact": f"{f.predicate} = {f.object}", "valid_from": f.valid_from, "valid_to": f.valid_to,
                          "status": f.status.value, "confidence": f.confidence} for f in facts])


def ask_tab() -> None:
    s = st.session_state
    left, right = st.columns([4, 7], gap="large")
    with left:
        label("Try a question")
        with st.container(key="quick"):
            for i, q in enumerate(QUICK):
                st.button(q, key=f"quick{i}", on_click=lambda q=q: s.update(q=q), width="stretch")
    with right:
        question = st.text_input("Question", key="q", placeholder="Ask about a server, a version or a date")
        a, b, c = st.columns(3, vertical_alignment="bottom")
        as_of = a.date_input("As of", date.today(), key="a_day") if a.checkbox("Choose a date") else None
        context = b.selectbox("Context", ["auto", "prod", "staging"])
        phrase = c.checkbox("Phrase with LLM", disabled=not s.ollama)
        if not question.strip():
            st.caption("Pick a question on the left or type your own. Answers come from the graph, not from the model.")
            return
        card = s.mm.ask(question, as_of, None if context == "auto" else context, date.today())
        label("MemoryMesh")
        if phrase:
            try:
                st.markdown(f"### {s.extractor.phrase(card)}")
            except ExtractionError as e:
                st.error(str(e))
        st.markdown(f"### {card.text}")
        if card.sources:
            st.caption("Sources: " + ", ".join(f"{x.kind.value}/{x.author} ({x.timestamp})" for x in card.sources))
        label("Last-write-wins would say")
        if card.entity and card.predicate and card.intent in ("CURRENT", "AS_OF"):
            lww = s.lww.query(card.entity, card.predicate, card.context.value)
            mine = card.fact.object if card.fact else None
            (st.success if lww == mine else st.error)(f"{card.entity} {card.predicate}: {lww}")
        else:
            st.caption("Only for a single-fact question.")
        for title, facts in (("History", card.history), ("Disputes", card.disputes), ("Needs review", card.needs_review)):
            with st.expander(f"{title} ({len(facts)})", expanded=title == "History" and bool(facts)):
                if facts:
                    st.dataframe(table(facts), hide_index=True)
                else:
                    st.write("None.")
        with st.expander(f"Sources ({len(card.sources)})"):
            st.dataframe(pd.DataFrame([{"kind": x.kind.value, "author": x.author, "date": x.timestamp, "trust": x.trust}
                                       for x in card.sources]), hide_index=True)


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
    label("Overall accuracy")
    for col, n in zip(st.columns(len(SYSTEMS)), SYSTEMS):
        col.metric(n, f"{sysm[n]['overall']:.1%}")
    label("By category")
    df = pd.DataFrame({c: {n: sysm[n]["by_category"][c]["accuracy"] for n in SYSTEMS}
                       for c in sysm["MemoryMesh"]["by_category"]}).T
    st.dataframe(df.style.format("{:.0%}"), width="stretch")
    st.caption(f"MemoryMesh decision accuracy (rule and outcome): {sysm['MemoryMesh']['decision_accuracy']:.0%}")


def main() -> None:
    st.set_page_config(page_title="MemoryMesh", layout="wide", initial_sidebar_state="collapsed")
    st.markdown(CSS, unsafe_allow_html=True)
    init()
    s = st.session_state
    head, status, btn = st.columns([6, 3, 1.6], vertical_alignment="center")
    head.markdown('<div class="mm-word">MemoryMesh</div><div class="mm-sub">Conflict-aware temporal memory for infrastructure facts</div>',
                  unsafe_allow_html=True)
    status.markdown(f'<div class="mm-status"><span class="mm-dot {"ok" if s.ollama else ""}"></span>'
                    f'{s.extractor.model if s.ollama else "Ollama offline"}</div>', unsafe_allow_html=True)
    if btn.button("Reset memory", width="stretch"):
        reset()
        st.rerun()
    for tab, fn in zip(st.tabs(["Ingest", "Graph", "Ask", "Benchmark"]),
                       (ingest_tab, graph_tab, ask_tab, benchmark_tab)):
        with tab:
            fn()


main()
