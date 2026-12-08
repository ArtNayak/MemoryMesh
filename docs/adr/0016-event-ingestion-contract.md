# ADR-0016 Event ingestion contract
Status: Accepted · Modules: M01, M10, M09

```json
{"id": "e04", "date": "2023-11-15",
 "source": {"kind": "changelog", "author": "ops-bot", "trust": null},
 "text": "Upgraded server-a to Python 3.12 today.",
 "facts": [{"subject": "server-a", "predicate": "python_version", "object": "3.12",
            "context": "prod", "valid_from": "2023-11-15", "valid_to": null,
            "depends_on": null, "subject_kind": "server", "aliases": []}]}
```
- Required: `id` (unique within a store; duplicate → `EventError`), `date`, `source.kind ∈ {changelog, ticket, doc, chat, rumor}`, `source.author`, and at least one of `text` / `facts`.
- Defaults: `trust` ← kind default; fact `context="prod"` (`prod|staging` only); `valid_from=event.date`; `valid_to=None` (must be > valid_from); `subject_kind="service"`.
- `facts` present → used directly, extractor never called (text kept for provenance). Only `text` → `extractor.extract`; no extractor configured → `ExtractionError`.
- Facts of one event are resolved in list order; one `Decision` each. `ingest` returns the list. Validation errors raise `EventError` **before** any mutation (all-or-nothing per event).
- Events are replayed in the order given (the demo's e06 arrives after e05 on purpose); ingest never sorts.
