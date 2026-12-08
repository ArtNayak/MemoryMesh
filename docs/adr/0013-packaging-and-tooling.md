# ADR-0013 Packaging and tooling
Status: Accepted

- Plain package `memorymesh/` imported from repo root (`pytest.ini`: `pythonpath = .`, `testpaths = tests`, `markers = llm`, `addopts = -q -m "not llm"`). No `pyproject`, no install step, no linter/formatter dependency, no Docker.
- `requirements.txt` (pinned with `>=` floors): `networkx>=3.4 pydantic>=2.6 rapidfuzz>=3.6 ollama>=0.3 streamlit>=1.35 pyvis>=0.3.2 pandas>=2.1 pytest>=8`.
- venv at `.venv`; Windows commands `.venv\Scripts\python -m pytest`, `.venv\Scripts\python -m streamlit run app.py`.
- Python entry points are scripts run as modules from root: `python -m scripts.run_demo`, `python -m data.build_demo_scenario`, `python -m data.build_benchmark`, `python -m bench.run_benchmark` (so `data/`, `scripts/`, `bench/` need `__init__.py`—allowed exception, empty files).
- Config via env only: `MM_MODEL`, `OLLAMA_HOST` (ollama default). No config files.
