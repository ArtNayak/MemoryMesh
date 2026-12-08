# ADR-0026 UI theme file and styling rules
Status: Accepted (auto) · Modules: M14

New file `.streamlit/config.toml` (Streamlit's own theme config; no code). Visual rules (dark, updated): black ground `#0a0a0a`, one orange accent `#ff7a1a`, needs-review is yellow so it never clashes with the accent, muted status colours that keep 4.5:1 contrast with their label text, system fonts only (the demo must run offline), monospace for ids, dates and numbers, no emoji, 4 px corners, a short CSS block in `app.py` for spacing and the header. Widget keys and labels used by `tests/test_app.py` do not change. Branch `ui-redesign`.
