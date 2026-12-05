from __future__ import annotations

from memorymesh.entities import find_entity, find_in_text, normalize_name, resolve_or_create
from memorymesh.graph_store import GraphStore
from memorymesh.models import Entity, EntityKind


def test_normalize_name():
    assert normalize_name("  Server_A  ") == "server-a"
    assert normalize_name("server A") == "server-a"


def test_surface_variants_resolve_to_same_entity(tmp_path):
    s = GraphStore(tmp_path)
    e = resolve_or_create(s, "server-a")
    assert resolve_or_create(s, "server A").id == e.id
    assert resolve_or_create(s, "Server_A").id == e.id
    assert [x.id for x in s.entities()] == ["server-a"]


def test_alias_matches_only_when_listed(tmp_path):
    s = GraphStore(tmp_path)
    resolve_or_create(s, "server-a")
    assert find_entity(s, "srv-a") is None
    resolve_or_create(s, "server-a", aliases=["srv-a"])
    assert find_entity(s, "SRV A").id == "server-a"


def test_digit_guard(tmp_path):
    s = GraphStore(tmp_path)
    resolve_or_create(s, "server-10")
    assert find_entity(s, "server-1") is None
    assert find_entity(s, "server-10").id == "server-10"


def test_fuzzy_typo_matches_and_appends_alias(tmp_path):
    s = GraphStore(tmp_path)
    resolve_or_create(s, "server-a")
    assert find_entity(s, "sever-a").id == "server-a"
    e = resolve_or_create(s, "sever-a")
    assert e.id == "server-a" and "sever-a" in e.aliases
    assert resolve_or_create(s, "sever-a").aliases.count("sever-a") == 1


def test_new_entity_created_with_kind_and_aliases(tmp_path):
    s = GraphStore(tmp_path)
    e = resolve_or_create(s, " Deploy Script ", EntityKind.script, ["ds"])
    assert (e.id, e.name, e.kind, e.aliases) == ("deploy-script", "Deploy Script",
                                                  EntityKind.script, ["ds"])
    assert s.get_entity("deploy-script") == e


def test_tie_goes_to_lowest_id(tmp_path):
    s = GraphStore(tmp_path)
    for n in ("database-server-ba", "database-server-bc"):  # too close for resolve_or_create
        s.add_entity(Entity(id=n, name=n))
    assert find_entity(s, "database-server-bb").id == "database-server-ba"


def test_find_in_text(tmp_path):
    s = GraphStore(tmp_path)
    resolve_or_create(s, "server-a")
    resolve_or_create(s, "deploy-script", EntityKind.script)
    assert find_in_text(s, "What Python is server-a on?").id == "server-a"
    assert find_in_text(s, "Is the deploy script still valid?").id == "deploy-script"
    assert find_in_text(s, "What is the weather today?") is None
