# ADR-0006 Predicate registry decides replace vs coexist
Status: Accepted · Modules: M02, M05

Registry in `predicates.py` (SPEC table): functional = `python_version, postgres_version, os, owner, deploy_status, requires_python`; multi = `uses_library, depends_on_service`. Unknown predicate → `EventError` at ingest (extractor: dropped + warning). New predicates need an ADR amendment.
**Object normalisation** (`normalize_object(predicate, text)`): strip + collapse whitespace; casefold for all but `owner`; for `python_version`/`requires_python` strip leading `python `/`v`; for `postgres_version` strip leading `postgres `/`postgresql `/`v`. Equality in the resolver uses `.casefold()` of the stored object. `deploy_status` values: `frozen|unfrozen`.
**Multi-valued duplicates:** C for rule 2 is "current fact with the same object" (ADR-0020 §1).
**Keyword map** (retrieval): see M02.
