# ADR-0018 Structured workflow, phase gates, no stray files
Status: Accepted

Nine phases (P0–P8), each a doc under `docs/phases/` with numbered tasks (`P<n>-T<nn>`), acceptance command per task, and a gate. `ROADMAP.md` is the only progress tracker. File creation is limited to the ARCHITECTURE layout (amend via ADR). Per-task loop (test-first, verify, tick, commit, graph update) in `WORKFLOW.md`. Only sanctioned skips are the cut lines. Rationale: the owner must explain every module in a viva and the deadline is fixed, so order, tests and docs matter more than breadth.
