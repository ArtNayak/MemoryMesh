# ADR-0022 LWW contrast in run_demo waits for baselines
Status: Accepted (auto) · Modules: M13, M11

M13 asks `scripts/run_demo.py` to print a `LastWriteWins` answer beside MemoryMesh's for Q1, but `baselines.py` is built in P5-T01, after the P4 gate. P4 `run_demo` prints and asserts the 7 MemoryMesh answers only; P5-T01 adds the LWW column (Q1 → `3.11`) and its assertion. `--time` stays in P6-T06 as in the roadmap.
