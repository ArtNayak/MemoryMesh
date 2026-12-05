from __future__ import annotations

import calendar
import re
from datetime import date

from memorymesh import entities, temporal
from memorymesh.graph_store import GraphStore
from memorymesh.models import AnswerCard, EdgeType, Fact, Status
from memorymesh.predicates import HISTORY_WORDS, PREDICATES, REVIEW_WORDS, predicate_for

_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_MONTHS = {m.lower(): i for i in range(1, 13) for m in (calendar.month_name[i], calendar.month_abbr[i])}
_MONTHS["sept"] = 9
_MONTH_YEAR = re.compile(rf"\b({'|'.join(sorted(_MONTHS, key=len, reverse=True))})\b\.?\s+(\d{{4}})\b", re.I)


def parse_date(question: str) -> date | None:
    if m := _ISO.search(question):
        try:
            return date(*map(int, m.groups()))
        except ValueError:
            return None
    if m := _MONTH_YEAR.search(question):
        month, year = _MONTHS[m[1].lower()], int(m[2])
        return date(year, month, calendar.monthrange(year, month)[1])
    return None


def _has(words: tuple[str, ...], q: str) -> bool:
    return any(re.search(rf"\b{re.escape(w)}\b", q) for w in words)


def _span(f: Fact) -> str:
    return f"{f.valid_from}→{f.valid_to or 'open'}"


def answer(store: GraphStore, question: str, as_of: date | None = None, context: str | None = None,
           today: date | None = None) -> AnswerCard:
    today = today or date.today()
    q = question.lower()
    ent = entities.find_in_text(store, question)
    parsed = None if as_of else parse_date(question)
    d = as_of or parsed or today
    context = context or ("staging" if re.search(r"\bstaging\b", q) else "prod")
    pred = predicate_for(question)
    if _has(REVIEW_WORDS, q):
        intent = "REVIEW"
    elif _has(HISTORY_WORDS, q):
        intent = "HISTORY"
    else:
        intent = "AS_OF" if (as_of or parsed) and d != today else "CURRENT"
    card = AnswerCard(found=False, intent=intent, entity=ent and ent.id, predicate=pred,
                      context=context, as_of=d)
    if intent == "REVIEW":
        _review(store, card, ent)
    elif ent is None:
        card.text = "No entity matching the question was found."
    elif pred is None:
        _entity_only(store, card, ent.id)
    elif intent == "HISTORY":
        _history(store, card)
    else:
        _point(store, card, today)
    return card


def _review(store: GraphStore, card: AnswerCard, ent) -> None:
    card.needs_review = store.facts(ent and ent.id, status={Status.needs_review})
    card.found = bool(card.needs_review)
    card.text = " ".join(f"{f.subject} {f.predicate} {f.object} needs review: {f.reason}."
                         for f in card.needs_review) or f"Nothing needs review{f' for {ent.id}' if ent else ''}."


def _entity_only(store: GraphStore, card: AnswerCard, entity: str) -> None:
    for p in PREDICATES:
        if hits := temporal.as_of_all(store, entity, p, card.as_of, card.context):
            card.facts_by_predicate[p] = hits
    card.found = bool(card.facts_by_predicate)
    card.text = "\n".join(f"{p} = {', '.join(f.object for f in fs)}" for p, fs in card.facts_by_predicate.items()) \
        or f"No facts recorded for {entity} on {card.as_of} ({card.context})."


def _history(store: GraphStore, card: AnswerCard) -> None:
    card.history = temporal.history(store, card.entity, card.predicate, card.context)
    card.fact = temporal.as_of(store, card.entity, card.predicate, card.as_of, card.context)
    card.found = bool(card.history)
    card.text = f"{card.entity} {card.predicate}: " + " → ".join(
        f"{f.object} ({_span(f)})" + (" [disputed]" if f.status == Status.disputed else "")
        for f in card.history)


def _point(store: GraphStore, card: AnswerCard, today: date) -> None:
    e, p, c, d = card.entity, card.predicate, card.context, card.as_of
    full = temporal.history(store, e, p, c)
    f = card.fact = temporal.as_of(store, e, p, d, c)
    if f is None:
        ended = [h for h in full if h.valid_to and h.valid_to <= d and h.status != Status.disputed]
        last = max(ended, key=lambda h: (h.valid_to, h.id), default=None)
        card.text = f"No {p} recorded for {e} on {d} ({c})." + (
            f" Last known: {last.object} until {last.valid_to} (expired)." if last else "")
        return
    card.found = True
    card.effective_status = temporal.effective_status(f, today)
    card.sources = store.sources_of(f.id)
    card.history = [h for h in full if h.status != Status.disputed]
    card.disputes = [h for h in full if h.status == Status.disputed and h.recorded_at <= d]  # only rumors already heard by d
    dep_ids = {i for h in full for i in store.in_ids(h.id, EdgeType.DEPENDS_ON)}
    card.needs_review = [
        n for n in store.facts(status={Status.needs_review}) if n.id in dep_ids]
    note = ""
    for t, verb in ((EdgeType.SUPERSEDES, "Replaced"), (EdgeType.REFINES, "Refined from")):
        if ids := store.out_ids(f.id, t):
            card.earlier = store.get_fact(ids[0])
            note = f" {verb} {card.earlier.object}."
            break
    for t, verb in ((EdgeType.SUPERSEDES, "replaced by"), (EdgeType.REFINES, "refined to")):
        if ids := store.in_ids(f.id, t):
            card.later = store.get_fact(ids[0])
            note += f" Later {verb} {card.later.object}."
            break
    src = card.sources[0]
    extra = f"; {len(card.sources) - 1} corroborating" if len(card.sources) > 1 else ""
    card.text = (f"{e}: {p} = {f.object} on {d} ({c}). Valid {f.valid_from} to {f.valid_to or 'open'}. "
                 f"Source: {src.kind.value} by {src.author}, trust {src.trust:.1f}{extra}.{note}")
