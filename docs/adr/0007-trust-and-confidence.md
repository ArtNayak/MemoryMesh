# ADR-0007 Trust and confidence
Status: Accepted · Modules: M02, M05, M07

- Default trust by source kind: changelog 0.9, ticket 0.8, doc 0.7, chat 0.6, rumor 0.4. An event may override with `source.trust` (0–1). Trust floor 0.3 (rule 1: `t < 0.3`).
- Fact confidence starts at its source trust (cap 0.99). Corroborating duplicate: `+0.1`, cap 0.99 (0.9→0.99). Flagged `needs_review`: `×0.5`, **once** (re-flagging an already `needs_review` fact does not halve again).
- Rule 6 test `t < C.confidence − 0.3` must be float-safe: compare `round(t, 2) < round(C.confidence - DISPUTE_MARGIN, 2)` (0.6 vs 0.9: `0.6 < 0.6` is False → replace; naive float gives 0.6000000000000001 and wrongly disputes). Unit-tested.
- No learning/tuning of trust (out of scope). Trust is per source, not per author.
