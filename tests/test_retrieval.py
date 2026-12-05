from __future__ import annotations

from datetime import date

import pytest

from memorymesh.retrieval import answer, parse_date

TODAY = date(2024, 1, 15)


@pytest.fixture
def demo(mm, demo_events):
    for e in demo_events:
        mm.ingest(e)
    return lambda q, **kw: answer(mm.store, q, today=TODAY, **kw)


@pytest.mark.parametrize("q, want", [
    ("What Python was server-a on 2023-07-01?", date(2023, 7, 1)),
    ("What was it in July 2023?", date(2023, 7, 31)),
    ("on December 2023", date(2023, 12, 31)),
    ("at the end of Feb 2024", date(2024, 2, 29)),
    ("during sept 2023", date(2023, 9, 30)),
    ("What Python is server-a on?", None),
    ("the 3.12 release", None),
])
def test_parse_date(q, want):
    assert parse_date(q) == want


def test_q1_current_python(demo):
    c = demo("What Python is server-a on?")
    assert (c.found, c.intent, c.entity, c.predicate, c.context) == (True, "CURRENT", "server-a", "python_version", "prod")
    assert c.fact.object == "3.12.1" and c.earlier.object == "3.12" and c.effective_status == "current"
    assert [f.object for f in c.history] == ["3.10", "3.11", "3.12", "3.12.1"]
    assert [f.object for f in c.disputes] == ["3.10"] and c.disputes[0].status == "disputed"
    assert [f.subject for f in c.needs_review] == ["deploy-script"]
    assert c.sources[0].author == "ops-bot"
    assert "server-a: python_version = 3.12.1 on 2024-01-15 (prod)" in c.text
    assert "Valid 2023-12-08 to open" in c.text and "Refined from 3.12" in c.text


def test_q2_as_of_july(demo):
    c = demo("What Python was server-a on 2023-07-01?")
    assert c.intent == "AS_OF" and c.as_of == date(2023, 7, 1)
    assert (c.fact.object, c.fact.valid_from, c.fact.valid_to) == ("3.11", date(2023, 6, 5), date(2023, 11, 15))


def test_q3_as_of_march(demo):
    assert demo("What Python was server-a on 2023-03-01?").fact.object == "3.10"


def test_q4_review(demo):
    c = demo("Is the deploy script still valid?")
    assert (c.intent, c.found, c.entity) == ("REVIEW", True, "deploy-script")
    assert [(f.subject, f.predicate, f.object) for f in c.needs_review] == [("deploy-script", "requires_python", "3.10")]
    assert "deploy-script requires_python 3.10 needs review: depends on server-a python_version" in c.text


def test_q5a_frozen_then(demo):
    c = demo("Was server-a frozen on 2023-12-15?")
    assert c.found and c.fact.object == "frozen"


def test_q5b_frozen_today_is_expired(demo):
    c = demo("Is server-a frozen today?")
    assert not c.found and c.fact is None and "expired" in c.text
    assert "Last known: frozen until 2023-12-20" in c.text


def test_q6_staging(demo):
    c = demo("What Python does server-a run in staging?")
    assert c.fact.object == "3.11" and c.context == "staging"


def test_owner(demo):
    assert demo("Who owns server-a?").fact.object == "Priya"


def test_context_arg_wins_over_word(demo):
    c = demo("What Python does server-a run in staging?", context="prod")
    assert c.context == "prod" and c.fact.object == "3.12.1"


def test_as_of_arg_wins_over_question_date(demo):
    c = demo("What Python was server-a on 2023-07-01?", as_of=date(2023, 3, 1))
    assert c.fact.object == "3.10"


def test_history_intent(demo):
    c = demo("Show the python history of server-a")
    assert c.intent == "HISTORY" and c.fact.object == "3.12.1"
    assert c.text.startswith("server-a python_version: 3.10 (2023-01-10→2023-06-05) → 3.11 (2023-06-05→2023-11-15)")
    assert "3.10 (2023-11-16→open) [disputed]" in c.text and c.text.count("→ ") == 4


def test_valid_matches_whole_words_only(demo):
    assert demo("What Python is server-a on? invalidated?").intent == "CURRENT"


def test_entity_only_question_lists_predicates(demo):
    c = demo("Tell me about server-a")
    assert c.found and c.predicate is None and c.intent == "CURRENT"
    assert [f.object for f in c.facts_by_predicate["python_version"]] == ["3.12.1"]
    assert "owner = Priya" in c.text and "deploy_status" not in c.text


def test_unknown_entity(demo):
    c = demo("What Python is mystery-box on?")
    assert not c.found and c.text == "No entity matching the question was found."


def test_global_review_question(demo):
    c = demo("what needs review?")
    assert c.intent == "REVIEW" and [f.subject for f in c.needs_review] == ["deploy-script"]


def test_nothing_needs_review(mm):
    c = answer(mm.store, "what needs review?", today=TODAY)
    assert not c.found and c.text == "Nothing needs review."


def test_review_for_entity_without_flags(demo):
    c = demo("Is server-a stale?")
    assert not c.found and c.text == "Nothing needs review for server-a."


def test_no_fact_recorded_without_history(demo):
    c = demo("What Python was server-a on 2022-01-01?")
    assert not c.found and c.text == "No python_version recorded for server-a on 2022-01-01 (prod)."


def test_disputes_only_those_recorded_by_the_as_of_date(demo):
    assert len(demo("What Python is server-a on?").disputes) == 1  # rumor recorded 2023-11-16
    assert demo("What Python was server-a on 2023-07-01?").disputes == []
    assert demo("What Python was server-a on 2023-03-01?").disputes == []
    assert demo("What Python was server-a on 2023-11-20?").disputes[0].recorded_at == date(2023, 11, 16)
