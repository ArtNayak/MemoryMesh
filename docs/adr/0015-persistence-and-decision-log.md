# ADR-0015 Persistence and decision log
Status: Accepted · Modules: M03

- `GraphStore(data_dir)` loads `<data_dir>/memory.json` if present else starts empty. `save()` = write `memory.json.tmp` then `os.replace`. `memory.ingest` calls `save()` once after the whole event.
- `<data_dir>/decisions.jsonl`: append-only, one JSON object per Decision, keys exactly: `decision, rule, reason, new_fact, affected, flagged, at, event_id, warnings`. `new_fact` is null for rule 2. Written by `memory.ingest` after save.
- `reset()` deletes both files and clears the graph.
- Reload invariant (tested): save → load → every `as_of`/`history` answer identical.
- Default dirs: library/tests pass `tmp_path`; scripts and app use `data/runtime/<name>/`; `data/memory.json` default from SPEC is **not used** (kept out of VCS).
