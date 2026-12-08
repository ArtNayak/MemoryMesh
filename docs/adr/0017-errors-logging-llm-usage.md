# ADR-0017 Errors, logging, LLM usage log
Status: Accepted · Modules: M01, M09

- Exceptions: `EventError(ValueError)`, `ExtractionError(RuntimeError)` in `models.py`. UI catches both and shows `st.error`.
- LLM usage: every Ollama call appends to `logs/llm_usage.jsonl`: `{ts, purpose: extract|phrase, model, event_id|null, prompt_eval_count, eval_count, latency_s}`; `latency_s` via `time.perf_counter()`. Needed for the PPT AI checklist (token usage for e04, e06, free-typed Ubuntu note; median of 5 latency runs).
- `scripts/run_demo.py` and `bench/run_benchmark.py` print results and exit non-zero on a failed assertion.
- Latency measurement helper lives in `scripts/run_demo.py --time` (ingest + ask, median of 5, with/without LLM) — no separate profiling module.
