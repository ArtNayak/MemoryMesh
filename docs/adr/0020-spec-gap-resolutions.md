# ADR-0020 Spec gaps and deviations (resolved up front)
Status: Accepted. Where this ADR, a module doc and SPEC.md disagree, this ADR wins over SPEC.

## 1. Rule 2 for multi-valued predicates
C = the current fact with the same object (casefold), if any. For multi-valued predicates rule 2 therefore means "already known"; otherwise rule 3 COEXIST. Rule 2 for functional predicates uses the single current fact.

## 2. Rule 2 vs expired time-bound facts
C is "the current fact in G that is not expired on `N.valid_from`" (`valid_to is None or N.valid_from < valid_to`). An expired fact counts as history for every rule, so a re-announced freeze is a new fact (rule 4), not a duplicate. Several expired-but-`current` facts may coexist in a group.

## 3. Rule order and same-day ties
Order 1→8 exactly as SPEC. Rule 5 uses strict `<`; equal `valid_from` with a different object falls to 6–8 (rule 8 closes C with `valid_to == valid_from`, a zero-length, never-valid interval).

## 4. Closing intervals
`valid_to = min(existing, N.valid_from)` in rules 7, 8 and `rechain` (ADR-0005). `rechain` also applies the same min.

## 5. Float-safe dispute test — ADR-0007.

## 6. Deviations from SPEC (all intentional)
- Extra files: `memorymesh/entities.py`, `memorymesh/memory.py`, empty `__init__.py` in `data/ scripts/ bench/ tests/`.
- Source kind `rumor` added to the kind list (it already had a trust value).
- `depends_on` / `depends_on_hint` are structured selectors, not words (ADR-0010).
- `expired` status derived, not stored (ADR-0005). `recorded_at`/decision `at` = event date.
- "in <Month> <Year>" → last day of month (ADR-0009). Fuzzy entity match has a digit-equality guard (ADR-0008).
- LongMemEval stays as an **optional stretch, built last** (ADR-0027, Phase 9). `data/memory.json` default path unused (ADR-0015).
- Rule 8 reason text: `"newer fact replaces current"`.

## 7. Known limits (document in README; do not fix)
Backdated low-trust notes are accepted by rule 5; disputed facts are never promoted; `needs_review` is never auto-cleared; no timezone support; one domain; synthetic benchmark.
