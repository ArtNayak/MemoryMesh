"""Builds data/demo_events.json (M13): the 10-event demo, checked against real Python release dates."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
SERVER_A = {"subject": "server-a", "subject_kind": "server"}


def _fact(predicate: str, obj: str, **kw) -> dict:
    return {"subject": "server-a", "predicate": predicate, "object": obj, **kw}


def _event(id: str, date: str, kind: str, author: str, text: str, *facts: dict) -> dict:
    return {"id": id, "date": date, "source": {"kind": kind, "author": author, "trust": None},
            "text": text, "facts": list(facts)}


def events() -> list[dict]:
    dep = {"subject": "server-a", "predicate": "python_version"}
    return [
        _event("e01", "2023-01-10", "changelog", "ops-bot", "server-a runs Python 3.10 in prod",
               _fact("python_version", "3.10", **SERVER_A, aliases=["srv-a", "server A"])),
        _event("e02", "2023-01-12", "ticket", "dana", "deploy-script requires Python 3.10",
               {"subject": "deploy-script", "predicate": "requires_python", "object": "3.10",
                "subject_kind": "script", "depends_on": dep}),
        _event("e03", "2023-03-01", "chat", "sam", "Priya owns server-a", _fact("owner", "Priya")),
        _event("e04", "2023-11-15", "changelog", "ops-bot", "Upgraded server-a to Python 3.12",
               _fact("python_version", "3.12")),
        _event("e05", "2023-11-16", "rumor", "anon", "I think server-a is still on 3.10",
               _fact("python_version", "3.10")),
        _event("e06", "2023-11-20", "changelog", "ops-bot",
               "Backfill: server-a moved to 3.11 on 2023-06-05",
               _fact("python_version", "3.11", valid_from="2023-06-05")),
        _event("e07", "2023-11-22", "ticket", "dana", "server-a is on Python 3.12",
               _fact("python_version", "3.12")),
        _event("e08", "2023-12-01", "chat", "sam", "Deploy freeze on server-a until 2023-12-20",
               _fact("deploy_status", "frozen", valid_to="2023-12-20")),
        _event("e09", "2023-12-08", "changelog", "ops-bot", "server-a patched to Python 3.12.1",
               _fact("python_version", "3.12.1")),
        _event("e10", "2023-12-10", "doc", "priya", "Staging copy of server-a runs Python 3.11",
               _fact("python_version", "3.11", context="staging")),
    ]


def check_release_dates(raw: dict) -> None:
    got = (raw["releases"]["3.11"]["releaseDate"], raw["releases"]["3.12"]["releaseDate"],
           raw["versions"]["3.12.1"]["date"])
    assert got == ("2022-10-24", "2023-10-02", "2023-12-07"), f"python.json release dates changed: {got}"


def main() -> None:
    check_release_dates(json.loads((HERE / "raw" / "python.json").read_text("utf-8")))
    out = HERE / "demo_events.json"
    out.write_text(json.dumps(events(), indent=2, sort_keys=True) + "\n", "utf-8")
    print(f"wrote {len(events())} events to {out}")


if __name__ == "__main__":
    main()
