# ADR-0003 Facts are nodes, not edges
Status: Accepted · Modules: M01, M03

**Decision.** Node types Entity, Fact, Source. Edges: `HAS_FACT` Entity→Fact, `FROM_SOURCE` Fact→Source (≥1 per stored fact, several = corroboration), `SUPERSEDES`/`REFINES`/`CONTRADICTS` newFact→oldFact, `DEPENDS_ON` dependent→dependency.
**Why.** A fact carries its own provenance, time range, status, confidence and dependency links; edges cannot hold multi-edge history cleanly. Fact object is a plain string; no object-entity linking (`depends_on_service` object stays a string).
**Consequences.** Queries walk Entity→HAS_FACT→Fact. `graph_store` hides this; no other module touches raw nodes.
