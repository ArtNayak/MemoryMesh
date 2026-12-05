from __future__ import annotations

import pytest

from memorymesh import predicates as p
from memorymesh.models import EventError, SourceInput, SourceKind


@pytest.mark.parametrize("kind,t", [("changelog", .9), ("ticket", .8), ("doc", .7),
                                    ("chat", .6), ("rumor", .4)])
def test_trust_defaults(kind, t):
    assert p.trust_for(SourceInput(kind=SourceKind(kind), author="a")) == t


def test_explicit_trust_wins():
    assert p.trust_for(SourceInput(kind=SourceKind.rumor, author="a", trust=0.0)) == 0.0


def test_unknown_predicate_raises_and_known_lowercases():
    with pytest.raises(EventError):
        p.check_predicate("colour")
    assert p.check_predicate("Python_Version") == "python_version"


def test_is_multi_for_all_eight():
    multi = {"uses_library", "depends_on_service"}
    assert set(p.PREDICATES) >= multi and len(p.PREDICATES) == 10
    for name in p.PREDICATES:
        assert p.is_multi(name) == (name in multi)
        assert name in p.PREDICATE_LABEL


@pytest.mark.parametrize("pred,raw,want", [
    ("python_version", "Python 3.12", "3.12"),
    ("python_version", "  v3.11 ", "3.11"),
    ("requires_python", "python  3.10", "3.10"),
    ("postgres_version", "v16", "16"),
    ("postgres_version", "PostgreSQL 15", "15"),
    ("postgres_version", "Postgres 14", "14"),
    ("os", "Ubuntu 24.04", "ubuntu-24.04"),
    ("owner", "  Alice  Smith", "Alice Smith"),
    ("deploy_status", "Frozen", "frozen"),
    ("uses_library", "  NumPy ", "numpy"),
])
def test_normalize_object(pred, raw, want):
    assert p.normalize_object(pred, raw) == want


def test_dispute_margin_is_float_safe():
    # naive 0.9 - 0.3 == 0.6000000000000001, so 0.6 < that is wrongly True
    assert 0.6 < 0.9 - p.DISPUTE_MARGIN
    assert not round(0.6, 2) < round(0.9 - p.DISPUTE_MARGIN, 2)
    assert round(min(0.9 + p.CORROBORATION_BONUS, p.CONFIDENCE_CAP), 2) == 0.99


@pytest.mark.parametrize("q,want", [
    ("what python is server-a on", "python_version"),
    ("what python does the app require", "python_version"),
    ("who owns server-a", "owner"),
    ("is it frozen", "deploy_status"),
    ("which postgres", "postgres_version"),
    ("which operating system", "os"),
    ("what libraries", "uses_library"),
    ("it requires python what", "requires_python"),
    ("is the deploy script still valid", None),
])
def test_predicate_for(q, want):
    assert p.predicate_for(q) == want
