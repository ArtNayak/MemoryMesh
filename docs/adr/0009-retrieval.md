# ADR-0009 Retrieval is rule-based and template-answered
Status: Accepted · Modules: M08

Pipeline: entity (ADR-0008 n-gram match) → intent (`REVIEW`, `HISTORY`, `AS_OF`, `CURRENT`) → predicate (keyword map, M02) → context (`staging` in text else `prod`; UI override wins) → date (ISO `YYYY-MM-DD`, or `in <Month> <Year>` → **last day of that month**; UI override wins; else today) → `AnswerCard` dataclass with fact, validity, history, disputes, needs_review dependents, sources, `text` (template sentence), `found` flag. Template text is the answer; the LLM only rephrases when the UI box is ticked and may use only card facts. No retrieval randomness. Unmatched entity → card with `found=False` and text "No entity matching …". Full contract: M08.
