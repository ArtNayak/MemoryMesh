# ADR-0025 UI regression test with Streamlit AppTest
Status: Accepted (auto) · Modules: M14

`tests/test_app.py` is added to the layout. It drives `app.py` headlessly with `streamlit.testing.v1.AppTest` (demo replay, the 7 questions, refresh restore, tooltip escaping, Ollama-off, benchmark tab), so a late UI edit cannot silently break a tab. The app reads its runtime dir from env `MM_APP_DIR` (default `data/runtime/app`) so tests use a temp dir. A browser refresh no longer wipes the graph: the session state is rebuilt from the stored graph (`Reset memory` starts empty).

Amendment (graph, from the browser check): as of date D a fact that was valid on D is drawn green even if its status is `historical` today; a disputed fact is hidden when `recorded_at > D`; the empty-graph message distinguishes "no events" from "nothing valid on this date/context"; physics spacing and iframe height tuned so labels do not overlap and the legend is visible at 1080p.
