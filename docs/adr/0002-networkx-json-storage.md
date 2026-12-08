# ADR-0002 NetworkX MultiDiGraph persisted as JSON
Status: Accepted · Modules: M03

**Decision.** One `networkx.MultiDiGraph`; node attribute `type ∈ {entity, fact, source}`; edge key = edge type string. Persist with `nx.node_link_data(G, edges="edges")` / `node_link_graph(d, edges="edges")` (networkx ≥ 3.4) to `<data_dir>/memory.json` after every `ingest`. Graph-level attributes hold id counters (`next_fact`, `next_source`).
**Why.** No server, inspectable file, typed multi-edges. Whole-file rewrite is O(n) — fine for hundreds of facts (`# ponytail: rewrite-all persistence, switch to sqlite/neo4j past ~50k facts`).
**Rejected.** Neo4j/SQLite (install cost), RDF (overkill).
