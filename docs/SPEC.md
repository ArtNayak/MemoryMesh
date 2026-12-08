# MemoryMesh — Project Documentation and Build Plan

> **Initial plan; later decisions are in the ADRs, and current results are in the README.**

Dec 5, 2026 · @Atharva

## Summary

MemoryMesh (SNH-AI-03) is feasible with fully open data and a local LLM, and can be finished in about 12 hours of vibe-coded work if the scope below is held. The submission deadline is 6 December 2026 with no time of day stated, so this plan aims to submit by 16:00 IST on 6 December.

**What gets built:** a conflict-aware memory for an engineering team's infrastructure knowledge (servers, services, versions, owners, freezes). It ingests notes and changelog entries, stores facts in a temporal graph, decides for every new fact whether to add, replace, modify, keep alongside, or reject it, flags facts that depend on something that changed, and answers "what is true now" and "what was true on date X" with sources.

**Three choices that keep it small:**

- **The conflict engine is deterministic rules, not an LLM.** It is fast, testable, and easy to explain in the viva. The LLM is used only to turn free text into structured facts.
- **The graph is NetworkX saved to a JSON file.** No database server to install.
- **The LLM runs locally through Ollama.** No API key, no login, no rate limits.

**Hackathon facts that shape the plan:**

| Item | Value |
| --- | --- |
| Deadline | 6 December 2026, time not stated |
| Entry | Individual only |
| AI-assisted coding | Allowed, but you must be able to explain the code |
| Submission | Problem, solution, tech used, PPT (Drive link, PDF), GitHub repo, demo video (max 5 min) |
| Judging | Technical 25%, Innovation 20%, Impact 20%, UX 15%, Scalability 10%, Demo 10% |

Check the submission page or the organisers' announcements for the exact cutoff time before you start. If it turns out to be noon, cut at the 10:00 line in the build plan.

> **Revision note (project docs).** The rule fixes below (rule 6 rounding, definition of C, `min()` on `valid_to`, `rechain`, digit-guarded entity matching, regression tests) are merged into this file. Remaining deliberate differences between this brief and the build are listed in `docs/adr/0020-spec-gap-resolutions.md` §6 (extra files `entities.py` and `memory.py`; `rumor` source kind; structured `depends_on` selectors; `expired` derived not stored; event date as `recorded_at`; "in Month Year" means month end; phase order with temporal and propagation before the resolver) and `docs/adr/0021-longmemeval-optional-stretch.md` (LongMemEval is an optional last phase). Precedence: module docs > ADRs > this file.

## Feasibility analysis

Verdict: **feasible, no change of project needed.** Every risk below was checked on 5 December 2026; the only real risk is time, which the scope cuts handle.

| Risk | What was checked | Result | Verdict |
| --- | --- | --- | --- |
| No open data with conflicting, time-stamped facts | Searched for memory benchmarks and versioned release data; downloaded the GitHub files | Real version release dates download from GitHub with no login (python.json, 22 KB; postgresql.json, 43 KB). Two published memory benchmarks (LongMemEval, MemoryAgentBench) have MIT-licensed knowledge-update and conflict-resolution data | Pass |
| Data behind a login or API rate limit | Fetched each source page; tried raw downloads | GitHub raw files: no login, no key. Hugging Face pages show no gating or terms prompt. My workspace could not reach Hugging Face because of its own network allowlist, so you confirm that one with a single command (Data sources section) | Pass, one 10-second check for you |
| LLM cost or rate limits | Chose a local model | Ollama runs models on your laptop with no account and no rate limits. The LLM only does text-to-fact extraction, so a 3B model is enough | Pass, check your RAM (8 GB minimum) |
| Graph too slow to build in a day | Scoped storage | NetworkX plus a JSON file; no database install. Rules-based engine is under 300 lines | Pass |
| Hard to prove it works | Planned evaluation | A generated benchmark of 55 conflict cases with known answers, scored against two baselines. No LLM needed to score it | Pass |
| Time: about 18 hours to deadline | Hour plan with cut lines | Core build about 12 hours, with 6 hours of sleep and submission by 16:00. LLM extraction and the external benchmark are cuttable | Tight but doable |
| Rules: originality and disclosure | Read the official rules | AI tools and open-source allowed; disclose datasets, models and libraries; be able to explain the code | Pass if disclosed (Submission section) |

The two items for you to verify before starting are listed under Data sources (Hugging Face download, only needed for the stretch goal) and Tech stack (Ollama runs on your laptop).

## Data sources

Two sources are required and both download from GitHub with no login, no key and no rate limit; one benchmark is an optional stretch goal. All three were checked to exist, be openly licensed, and be used by others for this exact purpose.

| Source | Use in MemoryMesh | Access | License | Used by others | Status |
| --- | --- | --- | --- | --- | --- |
| [endoflife-date/release-data](https://github.com/endoflife-date/release-data) (`releases/python.json`, `releases/postgresql.json`) | Real version numbers and release dates for the demo scenario and the 55-case benchmark, so every "upgraded to 3.12 on date X" fact is realistic | GitHub raw URL, no login. Downloaded and verified: 18 Python release lines, 288 Python versions, 30 PostgreSQL release lines | MIT | Powers endoflife.date (500+ contributors); used for official Python CI images | **Required** |
| Self-generated demo scenario and benchmark (`data/build_demo_scenario.py`, `data/build_benchmark.py`) | The demo storyline and the scored test set, with known correct answers | Generated locally from the file above | Yours | Same method as MemoryAgentBench's constructed FactConsolidation set | **Required** |
| [LongMemEval](https://github.com/xiaowu0162/LongMemEval) (`longmemeval_oracle.json` from [Hugging Face](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned)) | External check on real chat histories: run a small slice of its knowledge-update questions through MemoryMesh | Public Hugging Face file, no gating shown. Oracle file only, not the 2.7 GB M file | MIT | ICLR 2025 benchmark; Zep (a temporal knowledge-graph memory) reports results on it | **Optional stretch** |

**Your one check (only if you attempt the stretch):** run this and confirm a JSON file of a few MB arrives. If it asks for a login or fails, skip the stretch; nothing else depends on it.

```bash
curl -L -o data/raw/longmemeval_oracle.json https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/resolve/main/longmemeval_oracle.json
```

**Download commands for the required data:**

```bash
mkdir -p data/raw
curl -L -o data/raw/python.json https://raw.githubusercontent.com/endoflife-date/release-data/main/releases/python.json
curl -L -o data/raw/postgresql.json https://raw.githubusercontent.com/endoflife-date/release-data/main/releases/postgresql.json
```

Format: `{"releases": {"3.12": {"releaseDate": "2023-10-02", "eol": "2028-10-31"}}, "versions": {"3.12.1": {"date": "2023-12-07"}}}`.

**Considered and not used:**

- **MemoryAgentBench FactConsolidation** (MIT, Hugging Face): good conflict data, but its smallest stream is about 6k tokens of numbered facts in a long context, which adds loading and LLM time without changing the demo. Mention it in the PPT as related work.
- **LoCoMo** (Snap Research): CC BY-NC 4.0, and its questions test conversation recall more than fact updates. Not needed.
- **endoflife.date API and peps.python.org JSON:** same data as the GitHub files, but they are live web APIs. The GitHub files avoid any API dependency.

## Requirements

MemoryMesh must cover all six deliverables in SNH-AI-03 and nothing more; anything not in the "In scope" list waits until after submission.

**Problem.** AI memory systems store and retrieve, but real facts go stale, contradict each other, repeat, or hold only for a period. An assistant that remembers "Server A uses Python 3.10" after the server moved to 3.12 gives confidently wrong answers.

**User.** An engineer or an AI agent asking an infrastructure knowledge base questions such as "what Python is server-a on?", "what was it on in July?", and "is anything now out of date because of that change?"

**Deliverable mapping (SNH-AI-03 to MemoryMesh):**

| Required deliverable | How MemoryMesh meets it | Module |
| --- | --- | --- |
| Memory graph | Entity, Fact and Source nodes with typed edges, saved to JSON | `graph_store.py` |
| Contradiction engine | Rules decide ADD, REPLACE, MODIFY, COEXIST or REJECT for each new fact, with a reason | `resolver.py` |
| Temporal reasoning system | Every fact has `valid_from` and `valid_to`; as-of queries; time-bound facts expire | `temporal.py` |
| Provenance tracker | Every fact links to its Source (kind, author, trust, timestamp); repeats add corroborating sources | `graph_store.py`, `resolver.py` |
| Context-aware retrieval | Answers filter by as-of date, context (prod or staging) and status, and cite sources | `retrieval.py` |
| Demo with intentionally conflicting information | Ten-event scripted scenario plus a 55-case benchmark against two baselines | `data/`, `bench/`, `app.py` |

The brief also lists confidence, context and dependencies as things to track: confidence comes from source trust plus corroboration, context is a field on each fact, and dependencies are `DEPENDS_ON` edges with propagation (`propagation.py`).

**In scope:**

1. Ingest a fact as structured JSON or as one line of free text (text goes through the local LLM).
2. Resolve conflicts with deterministic rules and log every decision.
3. Answer current, as-of, history and "what needs review" questions.
4. Streamlit UI with four tabs: Ingest, Graph, Ask, Benchmark.
5. Benchmark script with two baselines and a results table.

**Out of scope (do not build):**

- User accounts, a database server, Docker, or deployment.
- Embeddings or vector search; fuzzy name matching is enough for one domain.
- LLM-based conflict decisions.
- Multiple domains. Infrastructure facts only.
- Learning or tuning of trust scores.

**Success criteria:**

- [ ] All six deliverables visible in the demo video.
- [ ] Demo scenario answers all six demo questions correctly.
- [ ] Benchmark runs end to end in under a minute and beats both baselines overall.
- [ ] Core rules covered by pytest tests that pass.

## Architecture

Every fact, whether typed as JSON or extracted from text by the local LLM, passes through one deterministic resolver before it reaches the graph.

&#91;embedded content: MemoryMesh architecture · 8 components\]

The resolver is the only component that changes the graph's truth; propagation runs after a REPLACE, retrieval reads the graph with an as-of date and context, and the benchmark scores MemoryMesh against two baselines on the same events.

## Graph schema

The graph has three node types and six edge types; facts are nodes (not edges) so each one can carry its own provenance, time range and dependency links.

**Node types:**

| Node | Key fields | Example |
| --- | --- | --- |
| Entity | `id`, `name`, `aliases` (list), `kind` (server, service, script, database) | `server-a`, aliases `["srv-a", "server A"]` |
| Fact | `id`, `subject` (entity id), `predicate`, `object`, `context` (default `prod`), `valid_from`, `valid_to` (null = open), `recorded_at`, `status`, `confidence` (0 to 1), `reason` | `server-a python_version 3.12`, prod, from 2023-11-15 |
| Source | `id`, `kind` (changelog, ticket, chat, doc), `author`, `trust` (0 to 1), `timestamp`, `text` | changelog entry by ops-bot, trust 0.9 |

**Fact status values:** `current` (true now), `historical` (was true, closed), `disputed` (contradicts a higher-trust current fact), `rejected` (duplicate or below trust floor, kept for audit), `needs_review` (depends on a fact that changed), `expired` (its own `valid_to` has passed).

**Edge types:**

| Edge | From → To | Meaning |
| --- | --- | --- |
| `HAS_FACT` | Entity → Fact | The fact is about this entity |
| `FROM_SOURCE` | Fact → Source | Where the fact came from; a fact can have several (corroboration) |
| `SUPERSEDES` | Fact → Fact | New fact replaced an old one |
| `REFINES` | Fact → Fact | New fact made an old one more specific (3.12 to 3.12.1) |
| `CONTRADICTS` | Fact → Fact | Disputed fact conflicts with a current one |
| `DEPENDS_ON` | Fact → Fact | This fact is only valid while the other one holds |

**Predicate registry** (`predicates.py`). Each predicate is either functional (one value at a time per subject and context) or multi-valued. This one table decides replace versus coexist.

| Predicate | Type | Example object |
| --- | --- | --- |
| `python_version` | functional | `3.12.1` |
| `postgres_version` | functional | `16` |
| `os` | functional | `ubuntu-22.04` |
| `owner` | functional | `Priya` |
| `deploy_status` | functional | `frozen` |
| `requires_python` | functional | `3.10` |
| `uses_library` | multi-valued | `numpy` |
| `depends_on_service` | multi-valued | `postgres-main` |

**Source trust defaults:** changelog 0.9, ticket 0.8, doc 0.7, chat 0.6, rumor or unverified 0.4. Trust floor 0.3.

**Persistence:** `networkx.MultiDiGraph`, saved with `networkx.node_link_data` to `data/memory.json` after every ingest, plus an append-only `data/decisions.jsonl` log of every resolver decision.

## Conflict engine rules

The resolver checks eight rules in order and the first match decides; every decision is one of ADD, REPLACE, MODIFY, COEXIST or REJECT, and is logged with the rule number and a one-line reason. The brief's four outcomes (replace, modify, coexist, reject) are all here; ADD is simply the first fact on a topic.

Definitions for a new fact **N** (trust `t` from its source): **G** = existing facts with the same subject, predicate and context whose status is current or historical; **C** = the current fact in G that is not expired on N.valid\_from, if any. An expired fact counts as history, so a re-announced freeze is a new fact, not a duplicate.

| # | Condition (first match wins) | Decision | What happens to the graph |
| --- | --- | --- | --- |
| 1 | `t` < 0.3 | REJECT (below trust floor) | N stored with status `rejected` |
| 2 | C exists and N.object equals C.object | REJECT (duplicate) | N not stored as a new fact; add `FROM_SOURCE` from C to N's source; C.confidence + 0.1, max 0.99 |
| 3 | Predicate is multi-valued | COEXIST (multi-valued) | N stored `current` |
| 4 | No C exists | ADD, or COEXIST (new context) if the same subject and predicate exist in another context | N stored `current` |
| 5 | N.valid\_from is earlier than C.valid\_from | COEXIST (history backfill) | N stored `historical`; re-chain the timeline so each fact's `valid_to` is the next fact's `valid_from` |
| 6 | `round(t, 2)` < `round(C.confidence − 0.3, 2)` (0.9 − 0.3 is 0.6000000000000001 in floating point) | REJECT (disputed) | N stored `disputed`; `CONTRADICTS` edge N → C; C stays current |
| 7 | N.object starts with C.object + "." (3.12 → 3.12.1) | MODIFY (refinement) | C becomes `historical`, C.valid\_to = min(C.valid\_to, N.valid\_from); `REFINES` edge N → C; move C's incoming `DEPENDS_ON` edges to N |
| 8 | Anything else | REPLACE | C becomes `historical`, C.valid\_to = min(C.valid\_to, N.valid\_from); `SUPERSEDES` edge N → C; run dependency propagation from C |

**Confidence:** a new fact starts at its source trust. Each corroborating duplicate adds 0.1 (max 0.99). A fact flagged `needs_review` has its confidence halved.

**Why these rules beat "last write wins":** rule 5 stops an old, late-arriving note from becoming the current truth; rule 6 stops a low-trust rumour from overwriting a corroborated fact; rule 4 keeps staging and prod apart; rule 7 keeps dependencies valid on a minor refinement instead of flagging them.

**Decision record** (one line in `decisions.jsonl`):

```json
{"decision": "REPLACE", "rule": 8, "reason": "newer fact replaces current", "new_fact": "f_0004", "affected": ["f_0001"], "flagged": ["f_0002"], "at": "2023-11-15"}
```

**Resolver pseudocode** (paste into Claude Code as the spec):

```python
def resolve(n: Fact, src: Source) -> Decision:
    t = src.trust
    if t < TRUST_FLOOR: return reject(n, "below trust floor", rule=1)
    group = store.facts(n.subject, n.predicate, n.context, status={"current", "historical"})
    c = next((f for f in group if f.status == "current"), None)
    if c and c.object == n.object: return corroborate(c, src, rule=2)
    if PREDICATES[n.predicate] == "multi": return add(n, "COEXIST", "multi-valued", rule=3)
    if c is None:
        other_ctx = store.facts(n.subject, n.predicate, context=ANY_BUT(n.context))
        return add(n, "COEXIST" if other_ctx else "ADD", "new context" if other_ctx else "first fact", rule=4)
    if n.valid_from < c.valid_from: return backfill(n, group, rule=5)
    if round(t, 2) < round(c.confidence - 0.3, 2): return dispute(n, c, rule=6)  # round: 0.9 - 0.3 is 0.6000000000000001
    if n.object.startswith(c.object + "."): return refine(n, c, rule=7)
    return replace(n, c, rule=8)  # also calls propagate(c)
```

## Temporal reasoning, provenance and dependencies

Three small functions cover time, provenance and dependencies; each is a pure function over the graph, which keeps them easy to test.

**Temporal reasoning** (`temporal.py`):

- `valid_at(fact, date)`: true when `valid_from <= date` and (`valid_to` is null or `date < valid_to`), and status is not `rejected` or `disputed`.
- `as_of(subject, predicate, date, context="prod")`: returns the one fact valid at that date. This answers "what Python was server-a on in July 2023?".
- `history(subject, predicate, context)`: all non-rejected facts sorted by `valid_from`, for the timeline view.
- `rechain(group)`: sorts a functional group by `valid_from` and sets each `valid_to` to the earlier of its own `valid_to` and the next fact's `valid_from`, so a closing fact never extends a time-bound interval; the last stays open unless it has its own `valid_to`. Used by rule 5 (backfill).
- **Time-bound facts:** a fact may arrive with its own `valid_to` ("deploy freeze until 2023-12-20"). It is current until that date and shown as `expired` after it. Expiry is computed at query time, not stored, so no scheduler is needed.

**Provenance** (`graph_store.py`): every stored fact has at least one `FROM_SOURCE` edge. The answer card lists each source's kind, author, date and trust, so a reader sees why the system believes something. Corroborations show as extra sources on the same fact.

**Dependency propagation** (`propagation.py`):

1. When rule 8 (REPLACE) closes fact C, find every fact D with an edge `D DEPENDS_ON C`.
2. Set D.status = `needs_review`, halve D.confidence, and record the reason ("depends on server-a python\_version 3.10, replaced by 3.12 on 2023-11-15").
3. Repeat for facts that depend on D (breadth-first), keeping a visited set to stop loops, to a maximum depth of 3.
4. Return the list of flagged facts so the decision record and the UI can show them.

Dependencies are declared on ingest: a structured fact can carry `"depends_on": "<fact id>"`, and the text extractor fills it when a note says something like "the deploy script needs server-a's Python 3.10". Rule 7 (MODIFY) moves dependency edges to the refined fact instead of flagging them.

## Text extraction, retrieval and answers

The LLM appears in exactly two places, extraction and optional answer wording; retrieval itself is rule-based so answers are reproducible.

**Text extraction** (`extractor.py`): one Ollama call per note, with a JSON schema passed as Ollama's `format` so the model must return valid JSON.

```text
System: Extract infrastructure facts from the note. Use only these predicates:
python_version, postgres_version, os, owner, deploy_status, requires_python,
uses_library, depends_on_service. Use entity names exactly as written.
If the note gives a date the fact became true, put it in valid_from (YYYY-MM-DD),
else use the note date. If it says "until <date>", put that in valid_to.
If a fact needs another fact to stay true, fill depends_on_hint with that fact
in words. Return {"facts": []} if there is nothing to extract.

User: Note date: 2023-11-15. Source: changelog.
Note: "Upgraded server-a from Python 3.10 to 3.12 today."
```

Expected output: `{"facts": [{"subject": "server-a", "predicate": "python_version", "object": "3.12", "context": "prod", "valid_from": "2023-11-15", "valid_to": null, "depends_on_hint": null}]}`. Each extracted fact is validated with Pydantic (unknown predicate or bad date: dropped and shown as a warning), then sent to the same resolver as structured facts.

**Entity resolution:** lower-case and strip the name, then match against every entity's name and aliases with `rapidfuzz` (same entity only if the score is 90 or above and both names contain identical digit sequences, so `server-1` and `server-10`, which score 94.1, stay separate). Anything else creates a new entity. The same digit check applies when retrieval matches a question to an entity. That is enough for one domain.

**Retrieval** (`retrieval.py`), for a question plus an optional as-of date and context:

1. Find the entity: fuzzy-match the question's words against entity names and aliases.
2. Find the predicate: a keyword map ("python" → `python_version`, "owner" or "who owns" → `owner`, "frozen" or "freeze" → `deploy_status`, "postgres" → `postgres_version`).
3. Detect the context ("staging" in the question, else `prod`) and a date ("on 2023-07-01", "in July 2023"; else today).
4. Return the fact from `as_of`, plus its history, any disputed facts against it, any `needs_review` facts that depend on it, and its sources.
5. If no predicate matched, return all valid facts for the entity, grouped by predicate.

**Answer card** (template, no LLM needed): "server-a ran Python 3.11 on 2023-07-01 (prod). Valid 2023-06-05 to 2023-11-15. Source: changelog by ops-bot, trust 0.9. Later replaced by 3.12." A checkbox "Phrase with LLM" sends only these retrieved facts to Ollama to write one sentence; it is told to use nothing else.

## Tech stack, setup and repo structure

Python 3.11 or newer, eight pip packages and one local model; nothing needs an account.

| Layer | Choice | Why |
| --- | --- | --- |
| Graph | `networkx` (MultiDiGraph) + JSON file | No server; typed multi-edges; easy to inspect |
| Data models | `pydantic` | Validates LLM output and JSON input |
| Name matching | `rapidfuzz` | Fast fuzzy match for entity aliases |
| LLM | Ollama + `qwen2.5:3b` (about 2 GB), Python package `ollama` | Local, free, no rate limit; supports JSON-schema output |
| UI | `streamlit` + `pyvis` (graph view) + `pandas` (tables) | Whole UI in one Python file |
| Tests | `pytest` | Rule tests for the resolver |

**Setup (do this first, 20 minutes):**

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   macOS/Linux: source .venv/bin/activate
pip install networkx pydantic rapidfuzz ollama streamlit pyvis pandas pytest
# Install Ollama from https://ollama.com/download, then:
ollama pull qwen2.5:3b
ollama run qwen2.5:3b "Reply with the word ok"
```

**Your laptop check:** if the last command answers within about 10 seconds, the LLM is fine. If it is very slow or runs out of memory, try `llama3.2:1b`; if that also fails, skip text extraction and use the structured JSON ingest only (the demo still covers every deliverable).

**Repo structure:**

```text
memorymesh/
├── app.py                      # Streamlit UI: Ingest, Graph, Ask, Benchmark tabs
├── memorymesh/
│   ├── models.py               # Entity, Fact, Source, Decision (pydantic)
│   ├── predicates.py           # predicate registry, trust defaults, keyword map
│   ├── graph_store.py          # NetworkX wrapper, add/get/query, save/load JSON
│   ├── resolver.py             # the 8 rules
│   ├── temporal.py             # valid_at, as_of, history, rechain
│   ├── propagation.py          # dependency flagging
│   ├── retrieval.py            # question -> facts -> answer card
│   ├── extractor.py            # Ollama text -> facts
│   └── baselines.py            # NaiveAppend, LastWriteWins
├── data/
│   ├── raw/python.json, raw/postgresql.json
│   ├── build_demo_scenario.py  # -> demo_events.json
│   └── build_benchmark.py      # -> benchmark.json
├── bench/run_benchmark.py      # -> bench/results.json
├── tests/test_resolver.py, test_temporal.py, test_propagation.py
├── requirements.txt
└── README.md
```

**Input event format** (one JSON object per note; the demo file is a list of these):

```json
{"id": "e04", "date": "2023-11-15",
 "source": {"kind": "changelog", "author": "ops-bot"},
 "text": "Upgraded server-a from Python 3.10 to 3.12 today.",
 "facts": [{"subject": "server-a", "predicate": "python_version", "object": "3.12",
            "context": "prod", "valid_from": "2023-11-15"}]}
```

If `facts` is present it is used directly; if only `text` is present the extractor fills it. The demo ships with both, so it runs without the LLM.

## Build plan

About 12 working hours across tonight and tomorrow, with submission at 16:00 IST on 6 December and the engine finished before you sleep. Each block ends with a "done when" check; do not start the next block until it passes.

| When (IST) | Block | Done when |
| --- | --- | --- |
| Sat 21:45–22:15 | Setup: repo, venv, packages, Ollama pull, download the two data files, `git init` | `ollama run` answers; both JSON files in `data/raw/` |
| 22:15–23:45 | `models.py`, `predicates.py`, `graph_store.py`, `resolver.py` + `tests/test_resolver.py` (one test per rule) | 8 resolver tests pass |
| 23:45–00:45 | `temporal.py`, `propagation.py` + tests | as-of, rechain, expiry and propagation tests pass |
| 00:45–01:45 | `build_demo_scenario.py`, `retrieval.py` (rule-based), a CLI script that ingests the demo and prints the 6 demo answers | All 6 demo answers correct in the terminal. **Commit and sleep.** |
| Sun 08:00–09:15 | `build_benchmark.py`, `baselines.py`, `run_benchmark.py` | Results table prints; MemoryMesh beats both baselines |
| 09:15–10:15 | `extractor.py` with Ollama; wire text-only events through it | A typed note becomes a stored fact with a decision |
| 10:15–12:45 | `app.py`: Ingest, Graph, Ask, Benchmark tabs | Full demo runs in the browser from an empty graph |
| 12:45–13:30 | README (setup, architecture, rules, results, disclosures), cleanup, push to GitHub | Fresh clone runs with the README steps |
| 13:30–14:30 | PPT, export to PDF, upload to Google Drive, set "anyone with the link" | Link opens in a private window |
| 14:30–15:30 | Record the demo video (under 5 minutes), upload, get link | Video link plays in a private window |
| 15:30–16:00 | Fill and submit the form | Confirmation received |

**Cut lines** (if you are behind at these times, cut and move on):

- **01:45, demo answers not all correct:** sleep anyway; fix first thing at 08:00 and drop the LLM block.
- **10:15, extractor not working:** drop it. Ingest structured facts only and say "text extraction via local LLM is the next step" in the video.
- **12:45, UI incomplete:** keep Ingest and Ask; show the graph as a static pyvis HTML and the benchmark as a printed table.
- **The LongMemEval stretch goal:** skip it unless the README is pushed by 12:00; no deliverable depends on it.

If the deadline turns out to be earlier than 16:00, keep the order and cut from the 09:15 block onwards.

## Benchmark and test plan

A generated set of 55 conflict cases (11 categories × 5) with known answers is scored for MemoryMesh and two baselines; the numbers you report are whatever the script prints, so run it before writing the PPT.

**How cases are generated** (`build_benchmark.py`, fixed `random.seed(42)`): pick a random entity (`server-b` … `server-z`, `billing-db`, `etl-job`), pick real versions from `python.json` or `postgresql.json`, and set each event date on or after that version's real release date. Each case is a short event list plus one or more questions with the expected answer and the expected decision label.

| Category | Event pattern | Correct behaviour | Rule |
| --- | --- | --- | --- |
| Plain update | v1 then newer v2, same trust | v2 current, v1 historical | 8 |
| Refinement | 3.12 then 3.12.1 | 3.12.1 current, dependency kept | 7 |
| Late backfill | v1 (Jan), v3 (Nov), then v2 dated Jun arrives last | v3 current; v2 valid Jun–Nov | 5 |
| Low-trust contradiction | changelog v2, then rumor says v1 | v2 stays current, rumor disputed | 6 |
| Below trust floor | trust 0.2 source says v2 | ignored | 1 |
| Duplicate | same fact from 2 sources | one fact, confidence up | 2 |
| Context split | prod v1, staging v2 | both current in their context | 4 |
| Multi-valued | uses numpy, then uses pandas | both current | 3 |
| Time-bound | frozen until date D | frozen before D, not after | temporal |
| As-of query | v1 → v2 → v3 | correct version at 3 dates | temporal |
| Dependency | script requires v1, then v1 replaced | script flagged `needs_review` | propagation |

**Baselines** (`baselines.py`, same input events):

- **NaiveAppend:** stores every fact as text; answers with the first stored fact whose subject and predicate match. No updates, no time.
- **LastWriteWins:** keeps one value per subject and predicate, overwritten by whatever arrives last. No context, no trust, no history.

**Metrics:** current-answer accuracy, as-of accuracy, decision-label accuracy (MemoryMesh only), dependency-flag recall, overall accuracy. Output `bench/results.json` and a per-category table.

**Results table template** (fill from the script, never by hand):

| Category | NaiveAppend | LastWriteWins | MemoryMesh |
| --- | --- | --- | --- |
| (11 rows from the script) |  |  |  |
| Overall |  |  |  |

By design, LastWriteWins is expected to fail late backfill, low-trust contradiction, context split, time-bound, as-of and dependency cases, and NaiveAppend to fail most updates. If MemoryMesh scores below 100% on its own generated set, that is a bug to fix, and say plainly in the PPT that the set is synthetic and was built alongside the rules.

**Unit tests** (`pytest`, written in the 22:15 and 23:45 blocks):

- [ ] One test per resolver rule (8), each asserting decision label, statuses and edges.
- [ ] `rechain` with an out-of-order backfill.
- [ ] `as_of` at a boundary date (`valid_to` is exclusive).
- [ ] Time-bound fact before and after its `valid_to`.
- [ ] Propagation two levels deep, and a dependency loop that stops.
- [ ] Save, reload, and get the same answers.

**Regression tests** (added after review):

- [ ] Dispute boundary: a chat note (trust 0.6) against a changelog fact (confidence 0.9) is not a dispute; it takes rule 8 (REPLACE).
- [ ] Freeze interval: a freeze valid until 20 Dec, replaced by a fact dated 25 Dec, keeps `valid_to` = 20 Dec. A replacement dated 15 Dec closes it at 15 Dec.
- [ ] Expired duplicate: an expired freeze announced again after its end date is stored as a new fact, not rejected as a duplicate.
- [ ] Entity matching: `server-1` and `server-10` stay two entities; `srv-a` matches `server-a` only through its listed alias.

**Optional LongMemEval check** (stretch, only with time left): load `longmemeval_oracle.json`, keep questions with `question_type == "knowledge-update"`, take the first 20, extract facts from each evidence session with the session date as `valid_from`, ask with `as_of = question_date`, and grade by whether the expected answer string appears in the reply. Report it as a small exploratory sample, not a benchmark score.

## Demo scenario and video script

Ten events about one server trigger every rule the judges need to see, and six questions prove the results; the Python versions and dates are real (3.11 released 2022-10-24, 3.12 on 2023-10-02, 3.12.1 on 2023-12-07).

**Demo events** (`build_demo_scenario.py` writes these to `demo_events.json`):

| # | Date | Source (trust) | Note | Expected decision |
| --- | --- | --- | --- | --- |
| e01 | 2023-01-10 | changelog (0.9) | server-a runs Python 3.10 in prod | ADD |
| e02 | 2023-01-12 | ticket (0.8) | deploy-script requires Python 3.10 (depends on e01) | ADD |
| e03 | 2023-03-01 | chat (0.6) | Priya owns server-a | ADD |
| e04 | 2023-11-15 | changelog (0.9) | Upgraded server-a to Python 3.12 | REPLACE; deploy-script flagged `needs_review` |
| e05 | 2023-11-16 | rumor (0.4) | "I think server-a is still on 3.10" | REJECT (disputed), `CONTRADICTS` edge |
| e06 | 2023-11-20 | changelog (0.9) | Backfill: server-a moved to 3.11 on 2023-06-05 | COEXIST (history backfill) |
| e07 | 2023-11-22 | ticket (0.8) | server-a is on Python 3.12 | REJECT (duplicate), confidence 0.9 → 0.99 |
| e08 | 2023-12-01 | chat (0.6) | Deploy freeze on server-a until 2023-12-20 | ADD (time-bound) |
| e09 | 2023-12-08 | changelog (0.9) | server-a patched to Python 3.12.1 | MODIFY (refinement) |
| e10 | 2023-12-10 | doc (0.7) | Staging copy of server-a runs Python 3.11 | COEXIST (new context) |

**Demo questions and expected answers:**

| Question | Expected answer |
| --- | --- |
| What Python is server-a on? | 3.12.1 (prod), refined from 3.12; history 3.10 → 3.11 → 3.12 → 3.12.1; one disputed rumor |
| What Python was server-a on 2023-07-01? | 3.11 (valid 2023-06-05 to 2023-11-15) |
| What Python was server-a on 2023-03-01? | 3.10 |
| Is the deploy script still valid? | Needs review: it requires 3.10, which was replaced on 2023-11-15 |
| Was server-a frozen on 2023-12-15? Is it frozen today? | Yes then; no today (freeze expired 2023-12-20) |
| What Python does server-a run in staging? | 3.11 |

What LastWriteWins would say for contrast: after e06 it answers 3.11 as current, and after e10 it answers 3.11 for prod. Show this side by side in the Ask tab; it is the clearest argument for the project.

**Video script (under 5 minutes):**

| Time | Show | Say |
| --- | --- | --- |
| 0:00–0:30 | Title slide, then the problem slide | Memories go stale, conflict, repeat and expire; plain memory stores return the wrong fact |
| 0:30–1:00 | Architecture slide | Facts are graph nodes with time, source and dependencies; deterministic rules decide; local LLM only extracts |
| 1:00–2:45 | Ingest tab, step through e01–e10; Graph tab after e04, e05, e06, e10 | Read each decision card aloud; point at green (current), grey (historical), red (disputed), orange (needs review) |
| 2:45–3:30 | Ask tab, the six questions, then the LastWriteWins comparison | Answers cite sources and dates; the baseline gets 3.11 wrong |
| 3:30–4:15 | Benchmark tab | 55 cases, 11 categories, per-category table versus two baselines |
| 4:15–4:45 | Type a fresh note into Ingest ("server-a moved to Ubuntu 24.04 today") | The local model turns text into a fact and the same rules apply |
| 4:45–5:00 | Closing slide | Limits and next steps in one line each |

Record with OBS or the Windows Game Bar at 1080p; do one dry run first and keep the graph to the ten demo events so it stays readable.

## Submission checklist and PPT outline

The official [PPT format](https://snh.hiringspectov.com/submission/format/) requires five sections plus an AI-track checklist that asks for token usage and latency, so the extractor must log both from the start.

**PPT slides (follow the official order):**

| Slide | Official section | Content |
| --- | --- | --- |
| 1 | Basic information | Atharva Nayak, AI track, Project ID, "MemoryMesh: Conflict-Aware Long-Term AI Memory" |
| 2 | Problem and context | SNH-AI-03; stale and conflicting memories; users: engineers and AI agents using an infra knowledge base; why it matters: wrong answers from outdated facts |
| 3 | Solution overview | Architecture diagram (from this doc); what was built during the hackathon |
| 4 | Solution overview | The 8 conflict rules as a table; graph schema picture |
| 5 | AI track guidance | AI approach: LLM information extraction (local Qwen2.5 3B via Ollama) + rule-based temporal knowledge graph; AI-powered components: extractor, optional answer wording |
| 6 | Impact and demo summary | Benchmark table vs two baselines; differentiators: backfill, trust-aware disputes, context, dependency propagation; demo flow |
| 7 | AI track checklist | Filled table below |
| 8 | Limits and next steps | Synthetic benchmark; one domain; next: learned trust, embeddings, LongMemEval run |

**AI track checklist, and how to get each number:**

| Item | Value or how to measure |
| --- | --- |
| Models and providers | Qwen2.5 3B Instruct, run locally via Ollama; no cloud API |
| Datasets | endoflife-date/release-data (MIT); self-generated demo and 55-case benchmark |
| Fine-tuning and training time | None; no training |
| Token usage for 2–3 scenarios | Log `prompt_eval_count` and `eval_count` from each Ollama response; report for the e04 note, the e06 backfill note and the free-typed Ubuntu note |
| End-to-end latency | Time ingest (extract + resolve + save) and ask with `time.perf_counter()`; report median of 5 runs, with and without LLM |
| GPU and VRAM | Your laptop's CPU/GPU and RAM; Qwen2.5 3B needs about 2 GB of memory |
| Embeddings or vector DB | None; fuzzy name matching and a graph store |
| Pipeline details | Text → LLM extraction → Pydantic validation → rule resolver → NetworkX temporal graph → rule-based retrieval → answer card |

**Form fields:**

- [ ] Registration ID and Project ID
- [ ] Full name, email, mobile
- [ ] Problem statement: SNH-AI-03 MemoryMesh (paste the brief's problem in one paragraph)
- [ ] Proposed solution: the Summary section's first two paragraphs, reworded in your voice
- [ ] Technologies used: Python, NetworkX, Pydantic, RapidFuzz, Ollama (Qwen2.5 3B), Streamlit, PyVis, pandas, pytest
- [ ] PPT: PDF on Google Drive, "anyone with the link can view", tested in a private window
- [ ] GitHub repo: public, README with setup, architecture, rules, results and disclosures
- [ ] Demo video: under 5 minutes, link tested in a private window

**Disclosure paragraph for the README and PPT** (the rules require it):

> Built during SNH'26 (1–6 December 2026) with AI-assisted coding (Claude Code). Third-party components: endoflife-date/release-data (MIT) for version release dates; Ollama with Qwen2.5 3B for text extraction; open-source Python libraries listed in requirements.txt. The benchmark is self-generated.

## Claude Code prompts

Export this doc as Markdown, save it in the repo as `docs/SPEC.md`, and give Claude Code these prompts one at a time, in build-plan order; commit after each one passes its check.

1. **Core engine (22:15).**

   ```text
   Read docs/SPEC.md. Build memorymesh/models.py, predicates.py, graph_store.py and
   resolver.py exactly as the "Graph schema" and "Conflict engine rules" sections say.
   Use networkx MultiDiGraph, pydantic models, dates as datetime.date. graph_store
   saves with node_link_data to a path given at construction. Every resolve() call
   returns a Decision and appends it to decisions.jsonl. Then write
   tests/test_resolver.py with one test per rule 1-8 asserting decision, statuses
   and edges. Run pytest and fix until green. Keep it simple: no extra features.
   ```
2. **Time and dependencies (23:45).**

   ```text
   Following docs/SPEC.md "Temporal reasoning, provenance and dependencies", add
   memorymesh/temporal.py (valid_at, as_of, history, rechain; valid_to exclusive;
   expiry computed at query time) and memorymesh/propagation.py (BFS over incoming
   DEPENDS_ON, visited set, max depth 3, halve confidence, status needs_review).
   Wire rechain into resolver rule 5, propagate into rule 8, and edge-moving into
   rule 7. Add tests for each bullet in the spec's unit test list. Run pytest.
   ```
3. **Demo data and retrieval (00:45).**

   ```text
   Create data/build_demo_scenario.py that writes data/demo_events.json with the
   10 events in docs/SPEC.md "Demo scenario", each with text and structured facts.
   Build memorymesh/retrieval.py per the spec (fuzzy entity match with rapidfuzz,
   keyword predicate map, staging/prod context, date parsing for YYYY-MM-DD and
   "in <Month> <Year>", answer card dict with fact, history, disputes, needs_review
   dependents, sources). Add scripts/run_demo.py that ingests the events into a
   fresh graph and prints each decision, then the 6 demo questions with answers.
   Assert the expected answers from the spec.
   ```
4. **Benchmark (08:00).**

   ```text
   Per docs/SPEC.md "Benchmark and test plan": data/build_benchmark.py generates 55
   cases (11 categories x 5, random.seed(42)) using real versions and release dates
   from data/raw/python.json and postgresql.json, event dates on or after release.
   memorymesh/baselines.py: NaiveAppend and LastWriteWins with the same ingest/ask
   interface as MemoryMesh. bench/run_benchmark.py scores all three, prints a
   per-category table and writes bench/results.json. Runtime under 60 seconds.
   ```
5. **LLM extractor (09:15).**

   ```text
   Build memorymesh/extractor.py using the ollama Python package, model from env
   MM_MODEL (default qwen2.5:3b), with the system prompt in docs/SPEC.md and a JSON
   schema passed as format. Validate with pydantic; drop invalid facts with a
   warning. Log prompt_eval_count, eval_count and wall-clock latency for every
   call to logs/llm_usage.jsonl. If Ollama is unreachable, raise a clear error
   the UI can show. Events with only "text" go through the extractor.
   ```
6. **UI (10:15).**

   ```text
   Build app.py in Streamlit with four tabs. Ingest: "Load demo" steps through
   demo_events.json one event at a time with a decision card (decision, rule,
   reason, affected and flagged facts); a text box for a new note with source kind
   and date. Graph: pyvis graph in st.components.v1.html, colours current green,
   historical grey, disputed red, needs_review orange, rejected hidden; an as-of
   date picker. Ask: question box, as-of date, context; answer card with sources;
   a column showing what LastWriteWins would answer. Benchmark: run button and the
   per-category table plus a bar chart. Add a sidebar "Reset memory" button.
   ```
7. **README (12:45).**

   ```text
   Write README.md: one-paragraph pitch, setup steps, how to run demo, tests,
   benchmark and app, architecture summary, the 8 rules table, benchmark results
   copied from bench/results.json, token and latency numbers from
   logs/llm_usage.jsonl, limitations, and the disclosure paragraph from the spec.
   ```

After each prompt, ask Claude Code to explain the code it wrote in five bullet points and save them to `docs/NOTES.md`; that file is your viva preparation.

## Risks and fallbacks

The largest risk is running out of time, so every fallback below removes work rather than adding it.

| Risk | Sign | Fallback |
| --- | --- | --- |
| Deadline earlier than 16:00 | Organisers' announcement | Keep block order; cut from the 09:15 block onwards |
| Ollama too slow or out of memory | `ollama run` takes over 30 s | Use `llama3.2:1b`; else structured ingest only |
| LLM returns bad facts | Pydantic drops them, wrong predicates | Demo uses the structured facts in `demo_events.json`; show text ingest on one simple sentence only |
| Rule bugs in edge cases | Benchmark category below 100% | Fix the rule with a failing test first; never hand-edit results |
| pyvis graph unreadable | Overlapping labels | Show only server-a's neighbourhood; hide rejected facts |
| Viva questions on AI-written code | Cannot explain a module | Read `docs/NOTES.md`; the resolver is the one module to know line by line |
| Plagiarism or originality check | Similarity to Zep or Graphiti | Your code is written from this spec; cite Zep as related work in the PPT |

## Sources

Pages opened and checked on 5 December 2026.

- [SNH'26 home: timeline, rules summary, judging](https://snh.hiringspectov.com/)
- [SNH'26 AI track problem statements](https://snh.hiringspectov.com/tracks/ai/)
- [SNH'26 official rules](https://snh.hiringspectov.com/rules/)
- [SNH'26 submission form](https://snh.hiringspectov.com/submission/) and [PPT format](https://snh.hiringspectov.com/submission/format/)
- [endoflife-date/release-data on GitHub](https://github.com/endoflife-date/release-data) (MIT; python.json and postgresql.json downloaded and inspected)
- [LongMemEval repository](https://github.com/xiaowu0162/LongMemEval) and [dataset on Hugging Face](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned) (MIT)
- [LongMemEval paper, ICLR 2025](https://arxiv.org/abs/2410.10813v2)
- [MemoryAgentBench dataset](https://huggingface.co/datasets/ai-hyz/MemoryAgentBench) (MIT) and [paper](https://arxiv.org/html/2507.05257v1)
- [LoCoMo repository](https://github.com/snap-research/locomo) (CC BY-NC 4.0)
- [Zep: A Temporal Knowledge Graph Architecture for Agent Memory](https://arxiv.org/abs/2501.13956v1) (related work)
