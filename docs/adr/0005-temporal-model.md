# ADR-0005 Temporal model
Status: Accepted · Modules: M06, M05

- Interval is half-open `[valid_from, valid_to)`; `valid_to=None` is open. Boundary date belongs to the next fact.
- `valid_at(f, d)`: `f.valid_from <= d` and (`valid_to is None or d < valid_to`) and status ∉ {rejected, disputed}. `needs_review` facts are still valid (flagged, not removed).
- `expired` is **never stored**. `effective_status(f, today)` returns `"expired"` when status is `current` and `valid_to` is not None and `today >= valid_to`. No scheduler.
- When a fact is closed by REPLACE/MODIFY/rechain: `valid_to = min(existing valid_to, N.valid_from)` — never extend an explicit time-bound end (e.g. freeze until 12-20 replaced on 01-05 stays 12-20).
- `recorded_at` = the event's `date` (not wall clock) so replay is deterministic.
- Dates only (no time of day). `as_of` with no date uses `today` (injectable; default `date.today()`).
- A time-bound current fact that has expired counts as history: it is not "C" for any rule, so a re-assertion is a new fact (ADR-0020 §2).
