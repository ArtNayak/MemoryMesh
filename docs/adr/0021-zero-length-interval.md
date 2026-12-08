# ADR-0021 Zero-length validity interval for historical facts
Status: Accepted (auto)

ADR-0020 §3 makes rule 8 close `C` with `valid_to == valid_from` when a same-day fact with a different object replaces it. `Fact`'s validator required `valid_to > valid_from`, so that fact could be saved but never reloaded from `memory.json`.

Decision: the validator accepts `valid_to == valid_from` only when `status == historical`; `valid_to < valid_from` and equal-on-any-other-status still raise. Such a fact is never valid (`valid_from <= d < valid_to` is empty), so `as_of` skips it. Alternatives rejected: skip validation on load (hides real corruption); never close same-day (leaves two current facts).
