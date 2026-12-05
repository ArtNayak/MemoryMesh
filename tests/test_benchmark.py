from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from data import build_benchmark

RAW = Path(build_benchmark.__file__).parent / "raw"
CATEGORIES = ["plain_update", "refinement", "late_backfill", "low_trust_contradiction",
              "below_trust_floor", "duplicate", "context_split", "multi_valued", "time_bound",
              "as_of_query", "dependency"]


@pytest.fixture(scope="module")
def bench():
    return build_benchmark.build()


def test_55_cases_11_categories_of_5_unique_ids(bench):
    cases = bench["cases"]
    assert (bench["seed"], bench["today"], len(cases)) == (42, "2025-01-01", 55)
    assert [c["category"] for c in cases] == [cat for cat in CATEGORIES for _ in range(5)]
    assert [c["id"] for c in cases[:2]] == ["plain_update-01", "plain_update-02"]
    assert len({c["id"] for c in cases}) == 55


def test_build_twice_is_identical_and_file_is_byte_stable(tmp_path):
    a, b = build_benchmark.build(), build_benchmark.build()
    assert a == b
    build_benchmark.write(a, tmp_path / "x.json")
    build_benchmark.write(b, tmp_path / "y.json")
    assert (tmp_path / "x.json").read_bytes() == (tmp_path / "y.json").read_bytes()


def _release_dates():
    out = {}
    for name in ("python", "postgresql"):
        raw = json.loads((RAW / f"{name}.json").read_text("utf-8"))
        out[name] = {**{k: v["releaseDate"] for k, v in raw["releases"].items()},
                     **{k: v["date"] for k, v in raw["versions"].items()}}
    return out


def test_every_version_fact_is_dated_after_its_release(bench):
    rel = _release_dates()
    seen = 0
    for c in bench["cases"]:
        for e in c["events"]:
            for f in e["facts"]:
                table = {"python_version": "python", "requires_python": "python",
                         "postgres_version": "postgresql"}.get(f["predicate"])
                if table:
                    seen += 1
                    start = f.get("valid_from", e["date"])
                    assert start > rel[table][f["object"]], (c["id"], f)
                    assert start <= bench["today"]
    assert seen > 100


def test_time_bound_checks_reference_the_end_date(bench):
    for c in (c for c in bench["cases"] if c["category"] == "time_bound"):
        d = date.fromisoformat(c["events"][0]["facts"][0]["valid_to"])
        got = {k["date"]: k["expected"] for k in c["checks"] if k["kind"] == "as_of"}
        assert got == {(d - timedelta(days=1)).isoformat(): "frozen", d.isoformat(): None}


def test_check_kinds_are_known(bench):
    kinds = {k["kind"] for c in bench["cases"] for k in c["checks"]}
    assert kinds == {"current", "as_of", "needs_review", "decision", "confidence"}


# --- runner
from bench import run_benchmark  # noqa: E402


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    path = tmp_path_factory.mktemp("b") / "benchmark.json"
    build_benchmark.write(build_benchmark.build(), path)
    return run_benchmark.run(path, out_path=None)


def test_memorymesh_is_perfect_and_baselines_strictly_lower(results):
    s = results["systems"]
    assert s["MemoryMesh"]["overall"] == 1.0 and s["MemoryMesh"]["decision_accuracy"] == 1.0
    assert s["MemoryMesh"]["failures"] == []
    assert s["NaiveAppend"]["overall"] < 1.0 and s["LastWriteWins"]["overall"] < 1.0
    assert run_benchmark.passed(results)


def test_results_schema(results):
    assert {"seed", "today", "n_cases", "systems"} <= set(results) and results["n_cases"] == 55
    for name, r in results["systems"].items():
        assert {"overall", "passed", "total", "current_accuracy", "as_of_accuracy",
                "dependency_recall", "by_category"} <= set(r), name
        assert list(r["by_category"]) == CATEGORIES
        assert all({"passed", "total", "accuracy"} == set(v) for v in r["by_category"].values())


def test_lww_fails_its_known_weak_categories(results):
    by = results["systems"]["LastWriteWins"]["by_category"]
    for cat in ("late_backfill", "context_split", "time_bound", "dependency"):
        assert by[cat]["accuracy"] < 1.0, cat


def test_committed_files_match_a_fresh_build():
    root = Path(build_benchmark.__file__).parent
    fresh = json.dumps(build_benchmark.build(), indent=2, sort_keys=True) + "\n"
    assert (root / "benchmark.json").read_text("utf-8") == fresh
    saved = json.loads((root.parent / "bench" / "results.json").read_text("utf-8"))
    assert saved == run_benchmark.run(out_path=None)


# --- real-data set (ADR-0023)
@pytest.fixture(scope="module")
def real():
    return build_benchmark.build_real()


def test_real_set_has_hundreds_of_real_events_and_is_deterministic(real):
    events = [e for c in real["cases"] for e in c["events"]]
    assert len(real["cases"]) > 40 and len(events) > 800
    assert {c["category"] for c in real["cases"]} == {"python_real", "postgresql_real"}
    assert real == build_benchmark.build_real()


def test_real_ground_truth_comes_from_the_data(real):
    raw = json.loads((RAW / "python.json").read_text("utf-8"))
    case = next(c for c in real["cases"] if c["id"] == "python-3.12")
    patches = {e["facts"][0]["object"]: e["date"] for e in case["events"] if e["facts"][0]["predicate"] == "latest_patch"}
    assert patches["3.12.1"] == raw["versions"]["3.12.1"]["date"] == "2023-12-07"
    cur = next(k for k in case["checks"] if k["kind"] == "current" and k["predicate"] == "latest_patch")
    assert cur["expected"] == max(patches, key=lambda v: (patches[v], tuple(map(int, v.split(".")))))
    end = raw["releases"]["3.12"]["eol"]
    sup = {k["date"]: k["expected"] for k in case["checks"] if k["predicate"] == "support_status" and k["kind"] == "as_of"}
    assert sup[end] is None and "supported" in sup.values()


@pytest.fixture(scope="module")
def real_results(tmp_path_factory):
    path = tmp_path_factory.mktemp("r") / "benchmark_real.json"
    build_benchmark.write(build_benchmark.build_real(), path)
    return run_benchmark.run(path, out_path=None)


def test_real_memorymesh_perfect_baselines_lower(real_results):
    s = real_results["systems"]
    assert s["MemoryMesh"]["overall"] == 1.0 and s["MemoryMesh"]["failures"] == []
    assert s["NaiveAppend"]["overall"] < 0.5 and s["LastWriteWins"]["overall"] < 0.5
    assert s["LastWriteWins"]["as_of_accuracy"] < 1.0
    assert run_benchmark.passed(real_results, real=True)


def test_real_committed_files_match_a_fresh_build():
    root = Path(build_benchmark.__file__).parent
    fresh = json.dumps(build_benchmark.build_real(), indent=2, sort_keys=True) + "\n"
    assert (root / "benchmark_real.json").read_text("utf-8") == fresh
    saved = json.loads((root.parent / "bench" / "results_real.json").read_text("utf-8"))
    assert saved == run_benchmark.run(root / "benchmark_real.json", out_path=None)


# --- review follow-ups
def test_real_today_is_pinned_to_the_raw_snapshot(real):
    assert real["today"] == "2026-12-05"


def test_real_event_counts_are_explained(real):
    kinds = [e["facts"][0]["predicate"] for c in real["cases"] for e in c["events"]]
    assert (kinds.count("latest_patch"), kinds.count("support_status")) == (790, 48)
    # 848 versions in the raw files; 58 have no release-line entry (Python 1.x-2.5, PostgreSQL 2.0-7.4)
    total = sum(len(json.loads((RAW / f"{n}.json").read_text("utf-8"))["versions"]) for n in ("python", "postgresql"))
    assert total - kinds.count("latest_patch") == 58


def test_dated_log_reference_is_perfect_on_real_replay_but_not_on_synthetic(results, real_results):
    assert real_results["systems"]["DatedLog"]["overall"] == 1.0  # real replay proves engine correctness only
    assert results["systems"]["DatedLog"]["overall"] < results["systems"]["MemoryMesh"]["overall"]
    for cat in ("low_trust_contradiction", "below_trust_floor", "multi_valued"):
        assert results["systems"]["DatedLog"]["by_category"][cat]["accuracy"] < 1.0


def _fake(decision, overall=1.0):
    mm = {"overall": overall, "decision_accuracy": decision}
    low = {"overall": 0.4}
    return {"systems": {"MemoryMesh": mm, "NaiveAppend": low, "LastWriteWins": low}}


def test_synthetic_gate_still_requires_decision_accuracy_of_100_percent():
    assert run_benchmark.passed(_fake(1.0))
    assert not run_benchmark.passed(_fake(0.98))
    assert not run_benchmark.passed(_fake(None))  # missing decisions only tolerated for the real set
    assert run_benchmark.passed(_fake(None), real=True)
    assert not run_benchmark.passed(_fake(0.98), real=True)
    assert not run_benchmark.passed(_fake(1.0, overall=0.99))
