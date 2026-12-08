# ADR-0001 Conflict decisions are deterministic rules, not an LLM
Status: Accepted · Modules: M05

**Context.** Judges grade technical depth and viva explainability; a 3B local model is unreliable at conflict logic and non-reproducible.
**Decision.** `resolver.resolve(new_fact, source)` evaluates the 8 rules in the order of SPEC "Conflict engine rules"; first match wins. The LLM is used only for text→fact extraction (ADR-0004) and optional answer wording.
**Consequences.** Reproducible, unit-testable (one test per rule), benchmark can reach 100% on its own set. Cost: heuristic limits (e.g. rule 5 trusts backdated notes) — documented in M05, not fixed.
Detailed semantics and spec gap fixes: M05 and ADR-0020.
