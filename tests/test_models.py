from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from memorymesh.models import (
    Decision,
    DecisionLabel,
    Event,
    Fact,
    FactInput,
    Source,
    SourceInput,
    SourceKind,
)

D = date(2026, 1, 1)


def _fact(**kw) -> Fact:
    base = dict(subject="server-a", predicate="os", object="ubuntu 22.04", valid_from=D,
                recorded_at=D, confidence=0.9)
    return Fact(**{**base, **kw})


def _src() -> SourceInput:
    return SourceInput(kind=SourceKind.ticket, author="ops")


def test_event_with_text_only_valid():
    assert Event(id="e1", date=D, source=_src(), text="hi").facts is None


def test_event_with_facts_only_valid():
    fi = FactInput(subject="a", predicate="os", object="x")
    assert Event(id="e1", date=D, source=_src(), facts=[fi]).text is None


@pytest.mark.parametrize("kw", [{}, {"text": ""}, {"facts": []}, {"text": "", "facts": []}])
def test_event_needs_text_or_facts(kw):
    with pytest.raises(ValidationError):
        Event(id="e1", date=D, source=_src(), **kw)


def test_valid_to_must_follow_valid_from():
    with pytest.raises(ValidationError):
        _fact(valid_to=D)
    assert _fact(valid_to=date(2026, 2, 1)).valid_to == date(2026, 2, 1)


@pytest.mark.parametrize("bad", [-0.1, 1.1])
def test_trust_and_confidence_bounded(bad):
    with pytest.raises(ValidationError):
        Source(id="s_0001", kind=SourceKind.chat, author="a", trust=bad, timestamp=D)
    with pytest.raises(ValidationError):
        SourceInput(kind=SourceKind.chat, author="a", trust=bad)
    with pytest.raises(ValidationError):
        _fact(confidence=bad)


def test_decision_rule_bounded():
    with pytest.raises(ValidationError):
        Decision(decision=DecisionLabel.ADD, rule=9, reason="x", new_fact=None, at=D)


def test_json_round_trip():
    f = _fact(valid_to=date(2026, 2, 1), id="f_0001")
    assert Fact.model_validate(f.model_dump(mode="json")) == f
    d = Decision(decision=DecisionLabel.REPLACE, rule=3, reason="r", new_fact="f_0001", at=D)
    dumped = d.model_dump(mode="json")
    assert dumped["decision"] == "REPLACE" and dumped["at"] == "2026-01-01"
    assert Decision.model_validate(dumped) == d


def test_zero_length_interval_only_for_historical():
    assert _fact(valid_to=D, status="historical").valid_to == D  # same-day replacement (ADR-0021)
    with pytest.raises(ValueError):
        _fact(valid_to=D)
