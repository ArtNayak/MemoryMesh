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
