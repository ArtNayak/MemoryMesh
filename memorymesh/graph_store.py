from __future__ import annotations

import json
import os
import time
from pathlib import Path

import networkx as nx
from pydantic import ValidationError

from memorymesh.models import Decision, EdgeType, Entity, Fact, Source, Status

_MODELS = {"entity": Entity, "fact": Fact, "source": Source}


class GraphStore:
    def __init__(self, data_dir: Path):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._path = self.dir / "memory.json"
        self._log = self.dir / "decisions.jsonl"
        self.G = self._load()

    def _load(self) -> nx.MultiDiGraph:
        if not self._path.exists():
            return self._empty()
        try:
            G = nx.node_link_graph(json.loads(self._path.read_text("utf-8")), edges="edges",
                                   directed=True, multigraph=True)
            for n, a in G.nodes(data=True):
                _MODELS[a["type"]].model_validate({**a, "id": n})
        except (ValueError, KeyError, TypeError, ValidationError) as e:
            raise RuntimeError(f"memory.json is corrupt: {e}") from e
        return G

    @staticmethod
    def _empty() -> nx.MultiDiGraph:
        G = nx.MultiDiGraph()
        G.graph.update(next_fact=1, next_source=1)
        return G

    # ids
    def new_fact_id(self) -> str:
        n = self.G.graph["next_fact"]
        self.G.graph["next_fact"] = n + 1
        return f"f_{n:04d}"

    def new_source_id(self) -> str:
        n = self.G.graph["next_source"]
        self.G.graph["next_source"] = n + 1
        return f"s_{n:04d}"

    # nodes
    def _put(self, kind: str, model) -> None:
        self.G.add_node(model.id, **{**model.model_dump(mode="json"), "type": kind})

    def _get(self, kind: str, id: str):
        if id not in self.G or self.G.nodes[id].get("type") != kind:
            return None
        return _MODELS[kind].model_validate({**self.G.nodes[id], "id": id})

    def _all(self, kind: str) -> list:
        return [_MODELS[kind].model_validate({**a, "id": n}) for n, a in self.G.nodes(data=True)
                if a.get("type") == kind]

    def add_entity(self, e: Entity) -> None:
        self._put("entity", e)

    save_entity = add_entity

    def get_entity(self, id: str) -> Entity | None:
        return self._get("entity", id)

    def entities(self) -> list[Entity]:
        return self._all("entity")

    def add_source(self, s: Source) -> None:
        self._put("source", s)

    def get_source(self, id: str) -> Source | None:
        return self._get("source", id)

    def sources(self) -> list[Source]:
        return self._all("source")

    def sources_of(self, fact_id: str) -> list[Source]:
        out = [self.get_source(i) for i in self.out_ids(fact_id, EdgeType.FROM_SOURCE)]
        return sorted((s for s in out if s), key=lambda s: (s.timestamp, s.id))

    def add_fact(self, f: Fact, source_id: str) -> None:
        if not f.id:
            raise RuntimeError("add_fact: fact has no id (allocate with new_fact_id)")
        if self.get_entity(f.subject) is None:
            raise RuntimeError(f"add_fact {f.id}: unknown subject entity {f.subject!r}")
        self._put("fact", f)
        self.add_edge(f.subject, f.id, EdgeType.HAS_FACT)
        self.add_edge(f.id, source_id, EdgeType.FROM_SOURCE)

    def save_fact(self, f: Fact) -> None:
        if self.get_fact(f.id) is None:
            raise RuntimeError(f"save_fact {f.id}: no such fact")
        self._put("fact", f)

    def get_fact(self, id: str) -> Fact | None:
        return self._get("fact", id)

    def facts(self, subject=None, predicate=None, context=None,
              status: set[Status] | None = None) -> list[Fact]:
        want = (("subject", subject), ("predicate", predicate), ("context", context))
        return sorted((f for f in self._all("fact")
                       if all(v is None or getattr(f, k) == v for k, v in want)
                       and (status is None or f.status in status)),
                      key=lambda f: (f.valid_from, f.id))

    # edges (keyed by type, so a repeat add is a no-op)
    def add_edge(self, src: str, dst: str, t: EdgeType) -> None:
        self.G.add_edge(src, dst, key=t.value)

    def remove_edge(self, src: str, dst: str, t: EdgeType) -> None:
        if self.G.has_edge(src, dst, key=t.value):
            self.G.remove_edge(src, dst, key=t.value)

    def out_ids(self, node: str, t: EdgeType) -> list[str]:
        if node not in self.G:
            return []
        return sorted({v for _, v, k in self.G.out_edges(node, keys=True) if k == t.value})

    def in_ids(self, node: str, t: EdgeType) -> list[str]:
        if node not in self.G:
            return []
        return sorted({u for u, _, k in self.G.in_edges(node, keys=True) if k == t.value})

    # persistence
    def save(self) -> None:
        tmp = self._path.with_name(self._path.name + ".tmp")
        tmp.write_text(json.dumps(nx.node_link_data(self.G, edges="edges")), "utf-8")
        for attempt in range(5):  # OneDrive/antivirus can hold memory.json for a moment on Windows
            try:
                return os.replace(tmp, self._path)
            except PermissionError:
                if attempt == 4:
                    tmp.unlink(missing_ok=True)
                    raise
                time.sleep(0.05 * (attempt + 1))  # 50-200 ms backoff

    def append_decision(self, d: Decision) -> None:
        with self._log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(d.model_dump(mode="json")) + "\n")

    def decisions(self) -> list[dict]:
        if not self._log.exists():
            return []
        return [json.loads(line) for line in self._log.read_text("utf-8").splitlines() if line]

    def reset(self) -> None:
        self._path.unlink(missing_ok=True)
        self._log.unlink(missing_ok=True)
        self.G = self._empty()
