from __future__ import annotations

from datetime import date

import pytest

from memorymesh.baselines import DatedLog, LastWriteWins, NaiveAppend


def ev(id, subject="server-a", obj="3.10", predicate="python_version", **fact):
    return {"id": id, "date": "2024-01-01", "source": {"kind": "changelog", "author": "a"},
            "facts": [{"subject": subject, "predicate": predicate, "object": obj, **fact}]}


@pytest.fixture(params=[NaiveAppend, LastWriteWins, DatedLog])
def base(request):
    return request.param()


def test_unknown_subject_none_and_needs_review_false(base):
    assert base.query("ghost", "python_version") is None
    assert base.needs_review("ghost", "python_version") is False


def test_normalises_subject_and_object(base):
    base.ingest(ev("e1", subject="Server A", obj="Python 3.10"))
    assert base.query("server-a", "python_version") == "3.10"


def test_text_only_event_is_ignored(base):
    base.ingest({"id": "e1", "date": "2024-01-01", "source": {"kind": "doc", "author": "a"}, "text": "x"})
    assert base.query("server-a", "python_version") is None


def test_reset(base):
    base.ingest(ev("e1"))
    base.reset()
    assert base.query("server-a", "python_version") is None


def test_naive_returns_first_value_after_update():
    n = NaiveAppend()
    n.ingest(ev("e1", obj="3.10"))
    n.ingest(ev("e2", obj="3.12"))
    assert n.query("server-a", "python_version") == "3.10"


def test_lww_returns_latest_even_rumor_other_context_and_as_of():
    b = LastWriteWins()
    b.ingest(ev("e1", obj="3.12"))
    b.ingest(ev("e2", obj="3.10", context="staging"))
    assert b.query("server-a", "python_version", "prod", date(2020, 1, 1)) == "3.10"
    b.ingest(ev("e3", obj="3.9", valid_from="2020-01-01"))  # late backfill still wins
    assert b.query("server-a", "python_version") == "3.9"


def test_lww_overwrites_multi_valued():
    b = LastWriteWins()
    b.ingest(ev("e1", predicate="uses_library", obj="numpy"))
    b.ingest(ev("e2", predicate="uses_library", obj="pandas"))
    assert b.query("server-a", "uses_library") == "pandas"


def test_demo_replay_lww_is_3_11_not_3_12_1(demo_events):
    b = LastWriteWins()
    for e in demo_events:
        b.ingest(e)
    assert b.query("server-a", "python_version") == "3.11"
    assert b.needs_review("deploy-script", "requires_python") is False


def test_dated_log_answers_by_scanning_for_the_last_fact_valid_on_the_date():
    b = DatedLog()
    b.ingest(ev("e1", obj="3.10", valid_from="2023-01-01"))
    b.ingest(ev("e2", obj="3.12", valid_from="2023-11-01"))
    b.ingest(ev("e3", obj="3.11", valid_from="2023-06-01"))  # late backfill is handled by date order
    q = lambda d=None: b.query("server-a", "python_version", as_of=d and date.fromisoformat(d))  # noqa: E731
    assert (q("2023-03-01"), q("2023-07-01"), q("2023-12-01"), q()) == ("3.10", "3.11", "3.12", "3.12")
    assert q("2022-01-01") is None


def test_dated_log_handles_expiry_and_context_but_not_trust_or_dependencies():
    b = DatedLog()
    b.ingest(ev("e1", predicate="deploy_status", obj="frozen", valid_to="2024-02-01", valid_from="2024-01-01"))
    assert b.query("server-a", "deploy_status", as_of=date(2024, 1, 31)) == "frozen"
    assert b.query("server-a", "deploy_status", as_of=date(2024, 2, 1)) is None
    b.ingest(ev("e2", obj="3.11", context="staging"))
    assert b.query("server-a", "python_version") is None  # prod unaffected by staging
    b.ingest(ev("e3", obj="3.12"))
    b.ingest({**ev("e4", obj="3.9"), "source": {"kind": "rumor", "author": "anon"}})  # trust ignored: later rumor wins
    assert b.query("server-a", "python_version") == "3.9"
    assert b.needs_review("server-a", "python_version") is False
