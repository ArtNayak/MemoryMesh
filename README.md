# MemoryMesh — conflict-aware, temporal graph memory for infrastructure facts

[![CI](https://github.com/ArtNayak/MemoryMesh/actions/workflows/ci.yml/badge.svg)](https://github.com/ArtNayak/MemoryMesh/actions/workflows/ci.yml)

SNH-AI-03 · AI track · Atharva Nayak · SNH'26 (1–6 December 2026)

AI agents and engineers keep notes such as "server-a runs Python 3.11". Notes go stale, contradict each other, repeat, arrive late
and expire. A plain memory store returns whichever note it saw last. MemoryMesh stores each fact as a node in a graph with its
validity dates, source, trust and dependencies, and decides every conflict with eight fixed rules. A small local LLM reads free
text, but it never decides what is true.

```text
"Which Python is server-a on?"      MemoryMesh: 3.12.1 (prod, since 2023-12-08)     Last-write-wins: 3.11  (wrong)
"Is the deploy script still valid?" MemoryMesh: needs review (it requires 3.10, replaced 2023-11-15)
```

**Graph tab** — the memory after the 10 demo events (green current, grey historical, red disputed, amber needs review):

![Graph tab with the 10 demo events loaded](docs/img/graph-tab.png)

**Ask tab** — MemoryMesh's answer next to what a last-write-wins memory would say (red = wrong):

![Ask tab: MemoryMesh says 3.12.1, last-write-wins says 3.11](docs/img/ask-tab.png)

## Setup

Tested with Python 3.13.3 and Streamlit 1.68.0 (fresh virtual environment from `requirements.txt`, Windows 11).

```bash
python -m venv .venv
.venv/Scripts/activate            # Windows. Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Everything except free-text extraction runs without Ollama and without a network: the release data is committed
(`data/raw/`, see [THIRD_PARTY.md](THIRD_PARTY.md)).

For free-text notes install [Ollama](https://ollama.com) and pull the model once:

```bash
ollama pull qwen2.5:3b            # about 1.9 GB; set MM_MODEL to use another model
```

## Run

| What | Command |
|---|---|
| Tests (215; 3 more need Ollama) | `python -m pytest` · with the real model: `python -m pytest -m llm` |
| Scripted demo: 10 events, 7 asserted answers, exit 1 on any failure | `python -m scripts.run_demo` |
| Demo timing, median of 5, with and without the LLM | `python -m scripts.run_demo --time` |
| Benchmark on the 55 synthetic cases (writes `bench/results.json`) | `python -m bench.run_benchmark` |
| Benchmark on the real release data (writes `bench/results_real.json`) | `python -m bench.run_benchmark --real` |
| Web UI | `streamlit run app.py` |

The UI has four tabs: **Ingest** (step through the 10 demo events, type a note, or paste a JSON event; each decision shows its rule
and reason), **Graph** (the memory on any date and context), **Ask** (the 7 demo questions, with a last-write-wins column next to
each answer) and **Benchmark**. A browser refresh restores the stored memory; **Reset memory** starts empty. To record the demo:
click Reset memory, then Load all.

"7 questions": the brief lists six, and the "was it frozen then, and is it frozen today" question is asked as two.

## Run with Docker

```bash
docker build -t memorymesh .
docker run -p 8501:8501 memorymesh
```

Then open http://localhost:8501. Free-text extraction is off in the container (the UI shows "Ollama offline") unless it can reach
an Ollama server: pass `-e OLLAMA_HOST=http://host.docker.internal:11434` to use one running on the host. Everything else, including
the demo, the Graph and Ask tabs and the benchmark, works without it.

## How it works

```text
note text ──► Ollama qwen2.5:3b (JSON schema, temperature 0) ──► pydantic validation ─┐
typed JSON event ────────────────────────────────────────────────────────────────────┤
                                                                                     ▼
                      entity matching (rapidfuzz) ──► 8-rule resolver ──► NetworkX temporal graph + decisions.jsonl
                                                          │                         │
                                       dependency propagation (DEPENDS_ON)          ▼
                                                                  rule-based retrieval ──► answer card
```

- **Facts are nodes**: subject, predicate, object, context (prod/staging), `valid_from` (inclusive), `valid_to` (exclusive), status
  (current, historical, disputed, rejected, needs_review; "expired" is derived from the dates), confidence, and the sources that
  state it. Edges: `HAS_FACT`, `FROM_SOURCE`, `SUPERSEDES`, `REFINES`, `CONTRADICTS`, `DEPENDS_ON`.
- **One writer of truth**: every fact, typed or extracted, goes through the same resolver. It is a plain function: same input,
  same decision, and every decision is logged with its rule number and reason.
- **The LLM only extracts**: invalid items are dropped with a warning; connection errors give a clear message.
- **Retrieval has no LLM**: entity, date, context and predicate are read from the question by rules, so answers are repeatable.
  An optional "Phrase with LLM" checkbox rewords the answer card into one sentence.
- **Dependencies**: when a fact is replaced, every current fact that depends on it (up to three hops) becomes `needs_review`.

### The eight conflict rules (first match wins)

New fact **N** has trust `t` from its source. **C** is the current fact for the same subject, predicate and context that is still
active on N's start date.

| # | Condition | Decision | Effect |
|---|---|---|---|
| 1 | `t` < 0.3 | REJECT (below trust floor) | stored as `rejected` |
| 2 | C exists and N has the same object | REJECT (duplicate) | not stored; the source is added to C, confidence +0.1 (max 0.99) |
| 3 | predicate holds several values (`uses_library`, `depends_on_service`) | COEXIST | stored as `current` |
| 4 | no C | ADD, or COEXIST if the fact exists in another context | stored as `current` |
| 5 | N starts before C | COEXIST (history backfill) | stored as `historical`; the timeline is re-chained |
| 6 | `t` is more than 0.3 below C's confidence | REJECT (disputed) | stored as `disputed`, `CONTRADICTS` edge; C stays current |
| 7 | N's object extends C's (3.12 → 3.12.1) | MODIFY (refinement) | C becomes `historical`, `REFINES` edge, dependencies move to N |
| 8 | anything else | REPLACE | C becomes `historical`, `SUPERSEDES` edge, dependents flagged `needs_review` |

Default source trust: changelog 0.9, ticket 0.8, doc 0.7, chat 0.6, rumor 0.4 (`memorymesh/predicates.py`); an event can override it.

### Repository layout

```text
memorymesh/    models, predicates, graph_store, entities, resolver, temporal, propagation, retrieval, extractor, memory, baselines
data/          demo events, benchmark builders, committed raw release data
bench/         benchmark runner and committed results
scripts/       run_demo.py
app.py         Streamlit UI
tests/         pytest suite
```

## Results

Systems compared on identical event streams: **NaiveAppend** (keeps every row, answers with the first match), **LastWriteWins**
(overwrites on arrival), **DatedLog** (a time-aware log: latest dated fact wins, no trust, context or dependencies), **MemoryMesh**.
Each case is checked on up to three questions (current value, value as of a date, needs-review), 105 checks over 55 cases.

| Category (checks passed) | NaiveAppend | LastWriteWins | DatedLog | MemoryMesh |
|---|---|---|---|---|
| as_of_query | 5/15 | 5/15 | 15/15 | 15/15 |
| below_trust_floor | 5/5 | 0/5 | 0/5 | 5/5 |
| context_split | 5/10 | 5/10 | 10/10 | 10/10 |
| dependency | 0/10 | 5/10 | 5/10 | 10/10 |
| duplicate | 5/5 | 5/5 | 5/5 | 5/5 |
| late_backfill | 5/15 | 5/15 | 15/15 | 15/15 |
| low_trust_contradiction | 0/5 | 0/5 | 0/5 | 5/5 |
| multi_valued | 0/5 | 0/5 | 0/5 | 5/5 |
| plain_update | 5/10 | 5/10 | 10/10 | 10/10 |
| refinement | 5/10 | 10/10 | 10/10 | 10/10 |
| time_bound | 5/15 | 5/15 | 15/15 | 15/15 |
| **Synthetic overall** | **40/105 (38.1%)** | **45/105 (42.9%)** | **85/105 (81.0%)** | **105/105 (100.0%)** |
| **Real release data** (48 lines) | 90/432 (20.8%) | 118/432 (27.3%) | 432/432 (100.0%) | 432/432 (100.0%) |

MemoryMesh also gets all 55 resolver decisions (rule and outcome) right on the synthetic set.

How to read these numbers honestly:

- The synthetic set was built alongside the rules, so 100% shows the rules do what they claim, not that they generalise. It covers
  rumours, backfills, contexts and dependencies, which real data does not contain.
- The real set is 48 Python and PostgreSQL release lines: 790 real patch-release events plus 48 support-window facts, with ground
  truth read from the same files. It shows the engine handles real timelines. It is **not** an advantage over a simple time-aware
  log: DatedLog also scores 100% there. The advantage is in the synthetic categories DatedLog fails (rumours, multi-valued facts,
  dependencies).
- The real set's "today" is pinned to the data snapshot date, 2026-12-05, so results do not change with the wall clock. 58 of the
  848 versions in the files are not replayed because they have no release-line entry (Python 1.x–2.5, PostgreSQL 2.0–7.4).

### Local LLM cost (qwen2.5:3b via Ollama, no cloud API)

| Note | Prompt tokens | Completion tokens | Latency, median of 5 |
|---|---|---|---|
| e04 "Upgraded server-a to Python 3.12" | 253 | 53 | 0.83 s |
| e06 "Backfill: server-a moved to 3.11 on 2023-06-05" | 265 | 57 | 0.87 s |
| "server-a moved to Ubuntu 24.04 today" | 253 | 53 | 0.80 s |

Without the LLM, ingesting an event and answering a question takes about 1.6 ms; with it, ingest (extraction) takes 0.85 s and
answer plus optional phrasing 0.94 s (`python -m scripts.run_demo --time`). Medians of 5 warm runs with the model loaded and other
applications closed; the first call after the model loads takes several seconds longer. Hardware: Intel i5-13450HX, 23.7 GB RAM,
NVIDIA RTX 4050 Laptop GPU. The 3B model needs about 1.9 GB.

## Limitations

- A backdated low-trust note is accepted by rule 5 (it becomes history, never current).
- A disputed fact is never promoted automatically, and `needs_review` is never cleared automatically.
- No time-zone support; dates only.
- One domain (infrastructure facts, ten predicates); the benchmark is synthetic apart from the release-data replay.
- A 3B model sometimes picks a wrong predicate. Validation drops impossible output, but a plausible wrong fact is stored (with
  chat-level trust) like any other note.

## Documentation and licence

The spec and build plan is [docs/SPEC.md](docs/SPEC.md) (written before the build; the ADRs and this README are current); every design decision is an ADR in [docs/adr/](docs/adr/). Code is MIT-licensed
([LICENSE](LICENSE)); third-party data terms are in [THIRD_PARTY.md](THIRD_PARTY.md).

## Disclosure

Built during SNH'26 (1–6 December 2026) with AI-assisted coding (Claude Code). Third-party components: endoflife-date/release-data
(MIT) for version release dates; Ollama with Qwen2.5 3B for text extraction; open-source Python libraries listed in
`requirements.txt` (networkx, pydantic, rapidfuzz, ollama, streamlit, pyvis, pandas, pytest). The synthetic benchmark is
self-generated. No model was trained or fine-tuned.
