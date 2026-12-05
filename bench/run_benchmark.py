"""python -m bench.run_benchmark — score MemoryMesh, NaiveAppend and LastWriteWins on data/benchmark.json."""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import date
from pathlib import Path

from memorymesh.baselines import LastWriteWins, NaiveAppend
from memorymesh.memory import MemoryMesh

ROOT = Path(__file__).parent.parent
SCORED = ("current", "as_of", "needs_review")  # checks every system can answer
SYSTEMS = ("MemoryMesh", "NaiveAppend", "LastWriteWins")


def _evaluate(system, checks, today: date, decisions: dict) -> list[tuple[dict, bool]]:
    out = []
    for c in checks:
        k = c["kind"]
        if k == "current":
            got = (system.query(c["subject"], c["predicate"], c["context"], as_of=today)
                   if isinstance(system, MemoryMesh) else system.query(c["subject"], c["predicate"], c["context"]))
            ok = got == c["expected"]
        elif k == "as_of":
            got = system.query(c["subject"], c["predicate"], c["context"], as_of=date.fromisoformat(c["date"]))
            ok = got == c["expected"]
        elif k == "needs_review":
            ok = system.needs_review(c["subject"], c["predicate"], c["context"]) == c["expected"]
        elif k == "decision" and isinstance(system, MemoryMesh):
            d = decisions.get(c["event"])
            ok = d is not None and (d.decision.value, d.rule) == (c["label"], c["rule"])
        elif k == "confidence" and isinstance(system, MemoryMesh):
            ok = system.confidence(c["subject"], c["predicate"]) == c["expected"]
        else:
            continue
        out.append((c, ok))
    return out


def _score(rows: list[bool]) -> dict:
    return {"passed": sum(rows), "total": len(rows), "accuracy": round(sum(rows) / len(rows), 4) if rows else None}


def _summarise(results: list[tuple[str, dict, bool]]) -> dict:
    scored = [r for r in results if r[1]["kind"] in SCORED]
    acc = lambda rs: _score([ok for _, _, ok in rs])["accuracy"]  # noqa: E731
    cats = sorted({cat for cat, _, _ in scored}, key=lambda c: [r[0] for r in scored].index(c))
    return {
        "overall": acc(scored), "passed": sum(ok for *_, ok in scored), "total": len(scored),
        "current_accuracy": acc([r for r in scored if r[1]["kind"] == "current"]),
        "as_of_accuracy": acc([r for r in scored if r[1]["kind"] == "as_of"]),
        "dependency_recall": acc([r for r in scored if r[1]["kind"] == "needs_review" and r[1]["expected"]]),
        "by_category": {c: _score([ok for cat, _, ok in scored if cat == c]) for c in cats},
    }


def run(bench_path: Path = ROOT / "data" / "benchmark.json",
        out_path: Path | None = ROOT / "bench" / "results.json") -> dict:
    bench = json.loads(bench_path.read_text("utf-8"))
    today = date.fromisoformat(bench["today"])
    per_system: dict[str, list[tuple[str, dict, bool]]] = {s: [] for s in SYSTEMS}
    failures: list[str] = []
    for case in bench["cases"]:
        with tempfile.TemporaryDirectory() as tmp:
            for name, system in (("MemoryMesh", MemoryMesh(Path(tmp))), ("NaiveAppend", NaiveAppend()),
                                 ("LastWriteWins", LastWriteWins())):
                decisions = {}
                for e in case["events"]:
                    ds = system.ingest(e)
                    if ds:
                        decisions[e["id"]] = ds[0]
                for c, ok in _evaluate(system, case["checks"], today, decisions):
                    per_system[name].append((case["category"], c, ok))
                    if name == "MemoryMesh" and not ok:
                        failures.append(f"{case['id']}:{c['kind']}")
    results = {"seed": bench["seed"], "today": bench["today"], "n_cases": len(bench["cases"]),
               "systems": {s: _summarise(r) for s, r in per_system.items()}}
    mm_extra = [ok for _, c, ok in per_system["MemoryMesh"] if c["kind"] not in SCORED]
    results["systems"]["MemoryMesh"]["decision_accuracy"] = _score(mm_extra)["accuracy"]
    results["systems"]["MemoryMesh"]["failures"] = failures
    if out_path:
        out_path.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", "utf-8")
    return results


def passed(results: dict) -> bool:
    s = results["systems"]
    mm = s["MemoryMesh"]
    return (mm["overall"] == 1.0 and mm["decision_accuracy"] in (None, 1.0)  # None: set has no decision checks
            and mm["overall"] > s["NaiveAppend"]["overall"] and mm["overall"] > s["LastWriteWins"]["overall"])


def main(real: bool = False) -> int:
    r = run(ROOT / "data" / "benchmark_real.json", ROOT / "bench" / "results_real.json") if real else run()
    s = r["systems"]
    pct = lambda x: "  n/a " if x is None else f"{x:6.1%}"  # noqa: E731
    print(f"{'category':26}" + "".join(f"{n:>15}" for n in SYSTEMS))
    for cat in s["MemoryMesh"]["by_category"]:
        print(f"{cat:26}" + "".join(f"{pct(s[n]['by_category'][cat]['accuracy']):>15}" for n in SYSTEMS))
    print(f"{'OVERALL':26}" + "".join(f"{pct(s[n]['overall']):>15}" for n in SYSTEMS))
    print(f"\nMemoryMesh decision accuracy: {pct(s['MemoryMesh']['decision_accuracy']).strip()}"
          f"   failures: {s['MemoryMesh']['failures'] or 'none'}")
    return 0 if passed(r) else 1


if __name__ == "__main__":
    sys.exit(main("--real" in sys.argv))
