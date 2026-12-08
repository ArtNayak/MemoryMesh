# ADR-0010 Dependencies: selector on ingest, BFS flagging on REPLACE
Status: Accepted (deviates from SPEC: structured form of hint) · Modules: M05, M07, M09, M10

- Input fact field `depends_on` is either a fact id (`"f_0001"`) or a selector `{"subject","predicate","context"?}`. `memory.ingest` resolves a selector to the **current** fact id for that key at that moment; unresolved → warning on the Decision, no edge. Edge `D --DEPENDS_ON--> C`.
- The extractor's `depends_on_hint` is the same selector object (nullable) — avoids a second NL-resolution step; the prompt tells the model to fill it only when a note says one fact needs another.
- Propagation (M07) runs after rule 8 on the closed fact C: BFS over **incoming** DEPENDS_ON edges, visited set, max depth 3, flag `needs_review` (halve confidence once, `reason`), return flagged ids. Rule 7 (refinement) moves incoming edges to N instead of flagging. Rules 5/6 never propagate.
- Facts flagged `needs_review` are never auto-cleared (out of scope; re-assertion is a duplicate that corroborates only).
