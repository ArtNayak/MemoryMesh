"""Builds data/benchmark.json (M12): 11 categories x 5 synthetic cases from real Python/PostgreSQL release dates."""
from __future__ import annotations

import json
import random
import re
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).parent
TODAY = date(2025, 1, 1)
LIBS = ["numpy", "pandas", "requests", "flask", "pydantic"]
SCRIPTS = ["deploy-script", "backup-script", "cron-script"]
CATEGORIES = ["plain_update", "refinement", "late_backfill", "low_trust_contradiction",
              "below_trust_floor", "duplicate", "context_split", "multi_valued", "time_bound",
              "as_of_query", "dependency"]
PG_CASES = {"plain_update", "late_backfill", "low_trust_contradiction", "below_trust_floor",
            "duplicate", "context_split", "as_of_query"}  # 5th case of these uses PostgreSQL


def load(name: str) -> dict:
    raw = json.loads((HERE / "raw" / f"{name}.json").read_text("utf-8"))
    for key in ("releases", "versions"):
        if key not in raw:
            raise KeyError(f"{name}.json: upstream format changed, missing {key!r}")
    return raw


def lines(raw: dict, pattern: str) -> list[tuple[date, str]]:
    out = [(date.fromisoformat(v["releaseDate"]), k) for k, v in raw["releases"].items()
           if re.fullmatch(pattern, k) and "releaseDate" in v]
    return sorted(x for x in out if date(2019, 1, 1) <= x[0] < date(2024, 6, 1))


def until(draw, ok):
    for _ in range(50):
        x = draw()
        if ok(x):
            return x
    raise RuntimeError("could not satisfy the category's date ordering in 50 tries")


class Gen:
    def __init__(self):
        self.rng = random.Random(42)
        self.py, self.pg = load("python"), load("postgresql")
        self.py_lines = lines(self.py, r"3\.\d+")
        self.pg_lines = lines(self.pg, r"\d{2}")

    # --- versions and dates
    def triple(self, pg: bool):
        ls = self.pg_lines if pg else self.py_lines
        i = self.rng.randrange(len(ls) - 2)
        return ls[i:i + 3]

    def when(self, release: date) -> date:
        return release + timedelta(days=self.rng.randint(1, 20))

    def dated_triple(self, pg: bool):
        vs = self.triple(pg)
        ts = until(lambda: [self.when(r) for r, _ in vs], lambda t: t[0] < t[1] < t[2])
        return [n for _, n in vs], ts

    def lag(self, day: date, top: int = 30) -> date:
        return day + timedelta(days=self.rng.randint(1, top))

    def subject(self, pg: bool):
        if pg:
            return "billing-db", "postgres_version", "database"
        return f"server-{self.rng.choice('bcdefghijklmnopqrstuvwxyz')}", "python_version", "server"

    # --- case recipes: each returns (events, checks)
    def plain_update(self, pg):
        (v1, v2, _), (t1, t2, _) = self.dated_triple(pg)
        s, p, k = self.subject(pg)
        return ([ev(1, t1, f(s, p, v1, k)), ev(2, t2, f(s, p, v2, k))],
                [cur(s, p, v2), asof(s, p, t1, v1), dec("e01", "ADD", 4), dec("e02", "REPLACE", 8)])

    def refinement(self, pg):
        (v, _, _), (t1, _, _) = self.dated_triple(False)
        s, p, k = self.subject(False)
        script = self.rng.choice(SCRIPTS)
        patches = [(date.fromisoformat(x["date"]), n) for n, x in self.py["versions"].items()
                   if n.startswith(v + ".") and date.fromisoformat(x["date"]) > t1
                   and date.fromisoformat(x["date"]) < date(2024, 11, 1)]
        pd, patch = self.rng.choice(sorted(patches))
        tp = self.when(pd)
        dep = {"subject": s, "predicate": p}
        return ([ev(1, t1, f(s, p, v, k)),
                 ev(2, t1 + timedelta(days=1), f(script, "requires_python", v, "script", depends_on=dep)),
                 ev(3, tp, f(s, p, patch, k))],
                [cur(s, p, patch), nr(script, "requires_python", False), dec("e03", "MODIFY", 7)])

    def late_backfill(self, pg):
        (v1, v2, v3), (t1, t2, t3) = self.dated_triple(pg)
        s, p, k = self.subject(pg)
        return ([ev(1, t1, f(s, p, v1, k)), ev(2, t3, f(s, p, v3, k)),
                 ev(3, self.lag(t3), f(s, p, v2, k, valid_from=t2))],
                [cur(s, p, v3), asof(s, p, t2, v2), asof(s, p, t1, v1), dec("e03", "COEXIST", 5)])

    def low_trust_contradiction(self, pg):
        (v1, v2, _), (t1, t2, _) = self.dated_triple(pg)
        s, p, k = self.subject(pg)
        return ([ev(1, t1, f(s, p, v1, k)), ev(2, t2, f(s, p, v2, k)),
                 ev(3, self.lag(t2), f(s, p, v1, k), kind="rumor", author="anon")],
                [cur(s, p, v2), dec("e03", "REJECT", 6)])

    def below_trust_floor(self, pg):
        (v1, v2, _), (t1, t2, _) = self.dated_triple(pg)
        s, p, k = self.subject(pg)
        return ([ev(1, t1, f(s, p, v1, k)),
                 ev(2, t2, f(s, p, v2, k), kind="chat", author="sam", trust=0.2)],
                [cur(s, p, v1), dec("e02", "REJECT", 1)])

    def duplicate(self, pg):
        (v1, _, _), (t1, _, _) = self.dated_triple(pg)
        s, p, k = self.subject(pg)
        return ([ev(1, t1, f(s, p, v1, k)),
                 ev(2, self.lag(t1), f(s, p, v1, k), kind="ticket", author="dana")],
                [cur(s, p, v1), dec("e02", "REJECT", 2), conf(s, p, 0.99)])

    def context_split(self, pg):
        (v1, v2, _), (t1, t2, _) = self.dated_triple(pg)
        s, p, k = self.subject(pg)
        return ([ev(1, t1, f(s, p, v1, k)),
                 ev(2, t2, f(s, p, v2, k, context="staging"), kind="doc", author="priya")],
                [cur(s, p, v1), cur(s, p, v2, "staging"), dec("e01", "ADD", 4), dec("e02", "COEXIST", 4)])

    def multi_valued(self, pg):
        l1, l2 = self.rng.sample(LIBS, 2)
        s, _, k = self.subject(False)
        t = self.when(self.rng.choice(self.py_lines)[0])
        return ([ev(1, t, f(s, "uses_library", l1, k)),
                 ev(2, self.lag(t), f(s, "uses_library", l2, k))],
                [cur(s, "uses_library", ",".join(sorted([l1, l2]))), dec("e02", "COEXIST", 3)])

    def time_bound(self, pg):
        s, _, k = self.subject(False)
        t = self.when(self.rng.choice(self.py_lines)[0])
        end = t + timedelta(days=self.rng.randint(5, 30))
        return ([ev(1, t, f(s, "deploy_status", "frozen", k, valid_to=end), kind="chat", author="sam")],
                [asof(s, "deploy_status", end - timedelta(days=1), "frozen"),
                 asof(s, "deploy_status", end, None), cur(s, "deploy_status", None)])

    def as_of_query(self, pg):
        (v1, v2, v3), (t1, t2, t3) = self.dated_triple(pg)
        s, p, k = self.subject(pg)
        return ([ev(1, t1, f(s, p, v1, k)), ev(2, t2, f(s, p, v2, k)), ev(3, t3, f(s, p, v3, k))],
                [asof(s, p, t1, v1), asof(s, p, t2, v2), asof(s, p, t3, v3)])

    def dependency(self, pg):
        (v1, v2, _), (t1, t2, _) = self.dated_triple(False)
        s, p, k = self.subject(False)
        script = self.rng.choice(SCRIPTS)
        dep = {"subject": s, "predicate": p}
        return ([ev(1, t1, f(s, p, v1, k)),
                 ev(2, t1 + timedelta(days=1), f(script, "requires_python", v1, "script", depends_on=dep)),
                 ev(3, t2, f(s, p, v2, k))],
                [nr(script, "requires_python", True), cur(s, p, v2), dec("e03", "REPLACE", 8)])


def iso(x):
    return x.isoformat() if isinstance(x, date) else x


def f(subject, predicate, obj, kind="server", **kw) -> dict:
    return {"subject": subject, "predicate": predicate, "object": obj, "subject_kind": kind,
            **{k: iso(v) for k, v in kw.items()}}


def ev(n, day, fact, kind="changelog", author="ops-bot", trust=None) -> dict:
    return {"id": f"e{n:02d}", "date": iso(day), "source": {"kind": kind, "author": author, "trust": trust},
            "text": f"{fact['subject']} {fact['predicate']} {fact['object']}", "facts": [fact]}


def cur(s, p, exp, context="prod"):
    return {"kind": "current", "subject": s, "predicate": p, "context": context, "expected": exp}


def asof(s, p, day, exp, context="prod"):
    return {"kind": "as_of", "subject": s, "predicate": p, "context": context, "date": iso(day), "expected": exp}


def nr(s, p, exp, context="prod"):
    return {"kind": "needs_review", "subject": s, "predicate": p, "context": context, "expected": exp}


def dec(event, label, rule):
    return {"kind": "decision", "event": event, "label": label, "rule": rule}


def conf(s, p, exp):
    return {"kind": "confidence", "subject": s, "predicate": p, "expected": exp}


def build() -> dict:
    g = Gen()
    cases = []
    for cat in CATEGORIES:
        for i in range(1, 6):
            events, checks = getattr(g, cat)(cat in PG_CASES and i == 5)
            cases.append({"id": f"{cat}-{i:02d}", "category": cat, "events": events, "checks": checks})
    return {"seed": 42, "today": TODAY.isoformat(), "cases": cases}


def write(bench: dict, path: Path) -> None:
    path.write_text(json.dumps(bench, indent=2, sort_keys=True) + "\n", "utf-8")


def main() -> None:
    bench = build()
    write(bench, HERE / "benchmark.json")
    print(f"wrote {len(bench['cases'])} cases to {HERE / 'benchmark.json'}")


if __name__ == "__main__":
    main()
