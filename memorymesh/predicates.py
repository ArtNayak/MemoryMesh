from __future__ import annotations

import re

from memorymesh.models import EventError, SourceInput, SourceKind

TRUST_FLOOR = 0.3
DISPUTE_MARGIN = 0.3
CORROBORATION_BONUS = 0.1
CONFIDENCE_CAP = 0.99
NEEDS_REVIEW_FACTOR = 0.5
DEPENDENCY_MAX_DEPTH = 3
FUZZY_THRESHOLD = 90

TRUST_DEFAULTS = {SourceKind.changelog: 0.9, SourceKind.ticket: 0.8, SourceKind.doc: 0.7,
                  SourceKind.chat: 0.6, SourceKind.rumor: 0.4}

PREDICATES = {"python_version": "functional", "postgres_version": "functional",
              "os": "functional", "owner": "functional", "deploy_status": "functional",
              "requires_python": "functional", "latest_patch": "functional",
              "support_status": "functional", "uses_library": "multi",
              "depends_on_service": "multi"}

PREDICATE_LABEL = {"python_version": "Python", "postgres_version": "PostgreSQL", "os": "OS",
                   "owner": "owner", "deploy_status": "deploy status",
                   "requires_python": "required Python", "latest_patch": "latest patch",
                   "support_status": "support status", "uses_library": "libraries",
                   "depends_on_service": "service dependencies"}

# first match wins, checked on the lowercased question (padded so " os " matches at the ends)
KEYWORD_MAP = (
    (("requires python", "required python", "needs python"), "requires_python"),
    (("python",), "python_version"),
    (("postgres",), "postgres_version"),
    (("operating system", " os ", "ubuntu", "linux"), "os"),
    (("owner", "who owns", "owns"), "owner"),
    (("frozen", "freeze"), "deploy_status"),
    (("librar", "package"), "uses_library"),
    (("depends on service", "service depends"), "depends_on_service"),
)
REVIEW_WORDS = ("still valid", "valid", "review", "stale", "out of date", "outdated", "affected")
HISTORY_WORDS = ("history", "timeline", "over time", "all versions", "changed")

_PREFIXES = {"python_version": ("python ", "v"), "requires_python": ("python ", "v"),
             "postgres_version": ("postgres ", "postgresql ", "v")}


def is_multi(predicate: str) -> bool:
    return PREDICATES[predicate] == "multi"


def check_predicate(name: str) -> str:
    name = name.strip().lower()
    if name not in PREDICATES:
        raise EventError(f"unknown predicate: {name!r}")
    return name


def normalize_object(predicate: str, text: str) -> str:
    text = " ".join(text.split())
    if predicate == "owner":
        return text
    text = text.casefold()
    for prefix in _PREFIXES.get(predicate, ()):
        text = text.removeprefix(prefix)
    return re.sub(r"\s", "-", text) if predicate == "os" else text


def trust_for(source: SourceInput) -> float:
    return TRUST_DEFAULTS[source.kind] if source.trust is None else source.trust


def predicate_for(question: str) -> str | None:
    q = f" {question.lower()} "
    return next((pred for words, pred in KEYWORD_MAP if any(w in q for w in words)), None)
