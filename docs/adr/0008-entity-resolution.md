# ADR-0008 Entity resolution
Status: Accepted · Modules: M04

1. `normalize_name`: lowercase, strip, replace runs of whitespace/underscore with `-` ("server A" → `server-a`, "Deploy Script" → `deploy-script`). Entity id = normalised canonical name.
2. Exact match on normalised name or any normalised alias → same entity.
3. Else fuzzy: `rapidfuzz.fuzz.ratio ≥ 90` against all names/aliases **and** the sequences of digits in both names are equal (guards `server-1` vs `server-10`, ratio 94). Best score wins; tie → lexicographically first id.
4. Else create a new entity (kind from event fact `subject_kind`, default `service`; aliases from optional `aliases`).
5. A matched fuzzy surface form is appended to the entity's aliases.
Retrieval uses the same matcher over 1–3 word n-grams of the question (joined with `-`). Chosen for one domain; no embeddings (out of scope).
