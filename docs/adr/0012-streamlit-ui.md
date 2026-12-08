# ADR-0012 Streamlit + pyvis + pandas UI
Status: Accepted · Modules: M14

Single `app.py`, four tabs (Ingest, Graph, Ask, Benchmark) + sidebar Reset. State in `st.session_state`: a `MemoryMesh` on `data/runtime/app/`, a parallel `LastWriteWins`, the demo cursor. Colours: current green `#2e7d32`, historical grey `#9e9e9e`, disputed red `#c62828`, needs_review orange `#ef6c00`; rejected hidden; expired (derived) shown grey dashed label. UI contains no business logic: it calls `MemoryMesh` and renders. No auth, no deployment. Run: `streamlit run app.py`. Layout and behaviour: M14.
