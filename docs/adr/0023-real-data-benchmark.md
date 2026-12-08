# ADR-0023 Real-data benchmark (second case file)
Status: Accepted (auto) · Modules: M02, M12

Complements the 55-case synthetic set (rule coverage: rumours, backfills, dependencies, which real data lacks) with a set derived from `python.json` / `postgresql.json` with no hand labelling.
- Per release line (e.g. `python-3.12`, `postgresql-16`) one case: a `support_status = supported` fact from the line's release date with `valid_to` = its real end-of-life date, then one `latest_patch` event per real patch version, dated with its real release date, replayed in (date, version) order.
- Checks come from the same data: current patch today, latest patch on 3 seeded dates (and before the first release), supported on EOL−1 / EOL / before release, supported today.
- New predicates `latest_patch`, `support_status` (both functional) in M02. No new modules: `data/build_benchmark.py --real` → `data/benchmark_real.json`; `bench/run_benchmark.py --real` → `bench/results_real.json`; same runner, same pass rule.
- Category = product (`python_real`, `postgresql_real`). The set is real data but still a replay of release history, not production incidents; the PPT says so.
