# ADR-0014 IDs, dates, determinism
Status: Accepted · Modules: M01, M03, M10

- Fact `f_0001…`, Source `s_0001…` allocated from counters in graph attributes, incremented at creation (rejected facts consume ids; duplicates under rule 2 do not create facts). Entity id = normalised slug.
- Dates: `datetime.date`; JSON as ISO strings. `today` is a parameter wherever it matters (`ask`, `effective_status`, tests); default `date.today()` only at the outermost call.
- One Source per event (kind, author, trust, timestamp = event date, text = event text or joined fact summary).
- Determinism: replaying the same event list on an empty store yields identical ids, decisions and graph. Tests rely on demo ids: e01→f_0001, e02→f_0002, e03→f_0003, e04→f_0004, e05→f_0005, e06→f_0006, e07→none (duplicate), e08→f_0007, e09→f_0008, e10→f_0009.
- Iteration order: sort by `(valid_from, id)` wherever order is observable.
