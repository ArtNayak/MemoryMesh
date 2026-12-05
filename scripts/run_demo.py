"""python -m scripts.run_demo — ingest the 10 demo events, ask the 7 M13 questions, assert the answers."""
from __future__ import annotations

import json
import statistics
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

from memorymesh.baselines import LastWriteWins
from memorymesh.extractor import Extractor
from memorymesh.memory import MemoryMesh

ROOT = Path(__file__).parent.parent
TODAY = date(2024, 1, 15)


def main(data_dir: Path = ROOT / "data" / "runtime" / "demo") -> int:
    mm = MemoryMesh(data_dir)
    mm.reset()
    lww = LastWriteWins()
    for e in json.loads((ROOT / "data" / "demo_events.json").read_text("utf-8")):
        lww.ingest(e)
        for d in mm.ingest(e):
            print(f"{e['id']} {d.decision.value} r{d.rule} {d.new_fact or '-'} "
                  f"affected=[{','.join(d.affected)}] flagged=[{','.join(d.flagged)}]")

    def ask(q, **kw):
        card = mm.ask(q, today=TODAY, **kw)
        print(f"\nQ: {q}\n{card.text}")
        return card

    c1 = ask("What Python is server-a on?")
    lww_answer = lww.query("server-a", "python_version")
    print(f"LastWriteWins says: {lww_answer}   |   MemoryMesh says: {c1.fact.object}")
    c2 = ask("What Python was server-a on 2023-07-01?")
    c3 = ask("What Python was server-a on 2023-03-01?")
    c4 = ask("Is the deploy script still valid?")
    c5a = ask("Was server-a frozen on 2023-12-15?")
    c5b = ask("Is server-a frozen today?")
    c6 = ask("What Python does server-a run in staging?")

    checks = {
        "1 current Python 3.12.1, earlier 3.12, 1 dispute": c1.fact.object == "3.12.1" and c1.context == "prod"
        and c1.earlier.object == "3.12" and len(c1.disputes) == 1,
        "1b LastWriteWins gets Q1 wrong (not 3.12.1)": lww_answer != c1.fact.object,
        "2 as of 2023-07-01 is 3.11": (c2.fact.object, c2.fact.valid_from, c2.fact.valid_to)
        == ("3.11", date(2023, 6, 5), date(2023, 11, 15)),
        "3 as of 2023-03-01 is 3.10": c3.fact.object == "3.10",
        "4 deploy script needs REVIEW": c4.intent == "REVIEW" and [(f.subject, f.predicate, f.object)
                                                                    for f in c4.needs_review]
        == [("deploy-script", "requires_python", "3.10")],
        "5a frozen on 2023-12-15": c5a.found and c5a.fact.object == "frozen",
        "5b not frozen today (expired)": not c5b.found and "expired" in c5b.text,
        "6 staging Python is 3.11": c6.fact.object == "3.11" and c6.context == "staging",
    }
    print()
    for name, ok in checks.items():
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    return 0 if all(checks.values()) else 1


def timing(extractor: Extractor | None = None, runs: int = 5) -> dict[str, float]:
    """Median seconds to ingest e04 (text-only through the LLM when given) and answer Q1 (+ phrase)."""
    events = json.loads((ROOT / "data" / "demo_events.json").read_text("utf-8"))
    ingest, ask = [], []
    for _ in range(runs):
        with tempfile.TemporaryDirectory() as tmp:
            mm = MemoryMesh(Path(tmp), extractor)
            for e in events[:3]:
                mm.ingest(e)
            e04 = {k: v for k, v in events[3].items() if not (extractor and k == "facts")}
            t0 = time.perf_counter()
            mm.ingest(e04)
            t1 = time.perf_counter()
            card = mm.ask("What Python is server-a on?", today=TODAY)
            if extractor:
                extractor.phrase(card)
            ingest.append(t1 - t0)
            ask.append(time.perf_counter() - t1)
    return {"ingest_s": statistics.median(ingest), "ask_s": statistics.median(ask)}


def main_time() -> int:
    print(f"without LLM: {timing()}")
    try:
        print(f"with LLM:    {timing(Extractor())}")
    except Exception as e:  # ExtractionError when Ollama is down
        print(f"with LLM:    unavailable ({e})")
    return 0


if __name__ == "__main__":
    sys.exit(main_time() if "--time" in sys.argv else main())
