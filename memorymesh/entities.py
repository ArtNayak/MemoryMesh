from __future__ import annotations

import re

from rapidfuzz import fuzz

from memorymesh.graph_store import GraphStore
from memorymesh.models import Entity, EntityKind
from memorymesh.predicates import FUZZY_THRESHOLD


def normalize_name(name: str) -> str:
    return re.sub(r"[\s_]+", "-", name.strip().lower())


def _digits(s: str) -> list[str]:
    return re.findall(r"\d+", s)


def _forms(e: Entity) -> list[str]:
    return [normalize_name(x) for x in (e.id, e.name, *e.aliases)]


def _exact(store: GraphStore, key: str) -> Entity | None:
    return next((e for e in sorted(store.entities(), key=lambda e: e.id) if key in _forms(e)), None)


def _fuzzy(store: GraphStore, key: str) -> Entity | None:
    if len(key) < 3:
        return None
    best, best_score = None, FUZZY_THRESHOLD - 1
    for e in sorted(store.entities(), key=lambda e: e.id):  # sorted so ties keep the lowest id
        for form in _forms(e):
            score = fuzz.ratio(key, form)
            if len(form) >= 3 and _digits(key) == _digits(form) and score > best_score:
                best, best_score = e, score
    return best


def find_entity(store: GraphStore, name: str) -> Entity | None:
    key = normalize_name(name)
    return _exact(store, key) or _fuzzy(store, key)


def resolve_or_create(store: GraphStore, name: str, kind: EntityKind = EntityKind.service,
                      aliases: list[str] = []) -> Entity:
    e = find_entity(store, name)
    if e is None:
        e = Entity(id=normalize_name(name), name=name.strip(), aliases=list(aliases), kind=kind)
        store.add_entity(e)
        return e
    known = set(_forms(e))
    for alias in [name.strip(), *aliases]:
        if normalize_name(alias) not in known:
            e.aliases.append(alias)
            known.add(normalize_name(alias))
    store.save_entity(e)
    return e


def find_in_text(store: GraphStore, text: str) -> Entity | None:
    words = re.sub(r"[^\w\s-]", " ", text.lower()).split()
    grams = [("-".join(words[i:i + n])) for n in (3, 2, 1) for i in range(len(words) - n + 1)]
    for finder in (_exact, _fuzzy):  # exact for every n-gram before any fuzzy one
        for g in grams:
            if (e := finder(store, g)) is not None:
                return e
    return None
