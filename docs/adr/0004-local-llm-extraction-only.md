# ADR-0004 Local LLM (Ollama) used only to extract facts and optionally phrase answers
Status: Accepted · Modules: M09

**Decision.** Ollama + `qwen2.5:3b` (env `MM_MODEL` overrides; fallback `llama3.2:1b`), python package `ollama`, `temperature=0`, schema passed as `format`. Two call sites: `extract(text, note_date, source_kind)` and `phrase(card)` (UI checkbox, off by default). Output validated by pydantic; invalid facts dropped with a warning. If Ollama is unreachable → `ExtractionError("Ollama not reachable…")`; structured ingest never needs it.
**Why.** No key/login/rate limits; 3B is enough for sentence→triple. Every call logs tokens and latency to `logs/llm_usage.jsonl` (needed for the PPT AI checklist, ADR-0017).
**Cut line.** If unusable, P6 is cut (WORKFLOW); demo runs from structured facts.
