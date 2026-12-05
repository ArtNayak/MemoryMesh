from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class EntityKind(StrEnum):
    server = "server"
    service = "service"
    script = "script"
    database = "database"


class Status(StrEnum):
    current = "current"
    historical = "historical"
    disputed = "disputed"
    rejected = "rejected"
    needs_review = "needs_review"


class DecisionLabel(StrEnum):
    ADD = "ADD"
    REPLACE = "REPLACE"
    MODIFY = "MODIFY"
    COEXIST = "COEXIST"
    REJECT = "REJECT"


class EdgeType(StrEnum):
    HAS_FACT = "HAS_FACT"
    FROM_SOURCE = "FROM_SOURCE"
    SUPERSEDES = "SUPERSEDES"
    REFINES = "REFINES"
    CONTRADICTS = "CONTRADICTS"
    DEPENDS_ON = "DEPENDS_ON"


class SourceKind(StrEnum):
    changelog = "changelog"
    ticket = "ticket"
    doc = "doc"
    chat = "chat"
    rumor = "rumor"


class Context(StrEnum):
    prod = "prod"
    staging = "staging"


class EventError(ValueError):
    pass


class ExtractionError(RuntimeError):
    pass


class Entity(BaseModel):
    id: str
    name: str
    aliases: list[str] = []
    kind: EntityKind = EntityKind.service


class Source(BaseModel):
    id: str
    kind: SourceKind
    author: str
    trust: float = Field(ge=0, le=1)
    timestamp: date
    text: str = ""
    event_id: str = ""


class Fact(BaseModel):
    id: str = ""
    subject: str
    predicate: str
    object: str
    context: Context = Context.prod
    valid_from: date
    valid_to: date | None = None
    recorded_at: date
    status: Status = Status.current
    confidence: float = Field(ge=0, le=1)
    reason: str = ""

    @model_validator(mode="after")
    def _valid_to_after_from(self) -> Fact:
        if self.valid_to is None or self.valid_to > self.valid_from:
            return self
        if self.valid_to < self.valid_from or self.status != Status.historical:
            raise ValueError("valid_to must be after valid_from")  # equal only for a same-day replacement
        return self


class Decision(BaseModel):
    decision: DecisionLabel
    rule: int = Field(ge=1, le=8)
    reason: str
    new_fact: str | None
    affected: list[str] = []
    flagged: list[str] = []
    at: date
    event_id: str | None = None
    warnings: list[str] = []


class DependsOn(BaseModel):
    subject: str
    predicate: str
    context: Context | None = None


class FactInput(BaseModel):
    subject: str
    predicate: str
    object: str
    context: Context = Context.prod
    valid_from: date | None = None
    valid_to: date | None = None
    depends_on: str | DependsOn | None = None
    subject_kind: EntityKind = EntityKind.service
    aliases: list[str] = []


class SourceInput(BaseModel):
    kind: SourceKind
    author: str
    trust: float | None = Field(default=None, ge=0, le=1)


class Event(BaseModel):
    id: str
    date: date
    source: SourceInput
    text: str | None = None
    facts: list[FactInput] | None = None

    @model_validator(mode="after")
    def _text_or_facts(self) -> Event:
        if not self.text and not self.facts:
            raise ValueError("event needs non-empty text or facts")
        return self


class AnswerCard(BaseModel):
    found: bool
    intent: str  # CURRENT|AS_OF|HISTORY|REVIEW
    entity: str | None = None
    predicate: str | None = None
    context: Context = Context.prod
    as_of: date
    fact: Fact | None = None
    effective_status: str | None = None  # includes derived "expired"
    sources: list[Source] = []
    history: list[Fact] = []
    disputes: list[Fact] = []
    needs_review: list[Fact] = []
    earlier: Fact | None = None
    later: Fact | None = None
    facts_by_predicate: dict[str, list[Fact]] = {}
    text: str = ""
