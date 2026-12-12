"""Run or replay a question portfolio, then lock scripts for blind transfer."""

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

from heliades.campaign import DESIGN, MONTHS, REPEATS, create_project, release, report
from heliades.data import write_json
from heliades.deepseek import complete
from heliades.investigator import VERSION, nominate, propose
from heliades.journal import Journal
from heliades.lab_papers import pages
from heliades.measurements import MonthlyImages
from heliades.survey import digest

from .lab_checks import fingerprint
from .lab_evaluate import CFG, packet

TRACKS = [("fixed", REPEATS[0])] + [(arm, r) for r in REPEATS for arm in ("coding", "research")]


def export(journal):
    events = journal.events()
    return {e["name"]: e for e in events if e["name"].startswith("propose/") or e["name"] == "lock"}


def restore(journal, record, name):
    events = journal.events()
    item = record[name]
    if item["name"] != name:
        raise ValueError("different milestone")
    seen = next((e for e in events if e["name"] == name), None)
    if seen:
        if seen != item:
            raise ValueError("different replay")
        return
    prev = events[-1]["seal"]
    if digest([len(events), prev, name, item["body"]]) != item["seal"]:
        raise ValueError("measurements or frozen decision differ")
    journal.append(name, item["body"], prev)


def run(data, out, papers=None, bank=None, client=None, replay=None, through=48, tracks=TRACKS):
    out.mkdir(parents=True, exist_ok=True)
    source = fingerprint(data)
    expected = json.loads((CFG / "lab/checks.json").read_text())["packets"]["external"]
    if source != expected:
        raise ValueError("wrong calibration or development split")
    adapter = MonthlyImages(data, source)
    if replay:
        bank = json.loads((replay / "lock.json").read_text())["corpus"]
    elif not papers:
        raise ValueError("live studies require literature")
    else:
        bank = digest(papers)
    billing = Journal(
        out / "usage.sqlite",
        {
            "version": VERSION,
            "source": source,
            "corpus": bank,
            "design": digest(DESIGN),
            "budget_micro_usd": 120000,
        },
    )
    projects = {}
    records = {}
    for arm, repeat in tracks:
        key = f"{arm}-{repeat}"
        projects[key] = create_project(out / (key + ".sqlite"), source, arm, repeat, VERSION, bank)
        if replay:
            records[key] = json.loads((replay / (key + ".json")).read_text())
    # All arms allocate independently. The only shared cache is a pure measurement function.
    for i, month in enumerate(MONTHS[:through]):
        if month.endswith("01") and not replay:
            with ThreadPoolExecutor(max_workers=3) as executor:
                plan = partial(
                    propose, year=int(month[:4]), papers=papers, billing=billing, client=client
                )
                list(executor.map(plan, projects.values()))
        for key, project in projects.items():
            events = project.events()
            if any(e["name"] == "observe/" + month for e in events):
                continue
            if month.endswith("01"):
                year = int(month[:4])
                if replay:
                    restore(project, records[key], "propose/base")
                    if project.design["arm"] != "fixed":
                        restore(project, records[key], f"propose/{year}")
                print("year", year, key, len(project.events()), billing.spending(), flush=True)
            release(project, month, adapter.read, adapter.measure)
        if (i + 1) % 12 == 0:
            print("released", month, flush=True)
    locks = {}
    for key, project in projects.items():
        if through == len(MONTHS):
            if replay:
                restore(project, records[key], "lock")
            else:
                nominate(project, billing, client)
            record = export(project)
            locks[key] = {"selection": record["lock"]["body"], "digest": digest(record)}
            write_json(out / (key + ".json"), record)
        print(key, report(project, out / key), flush=True)
    if len(locks) == len(TRACKS):
        lock = {
            "design": digest(DESIGN),
            "source": source,
            "corpus": bank,
            "policy": VERSION,
            "arms": locks,
        }
        if replay and lock != json.loads((replay / "lock.json").read_text()):
            raise ValueError("lock did not reproduce")
        write_json(out / "lock.json", lock)
    print(billing.spending(), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path)
    p.add_argument("out", type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", type=Path, metavar="PDF_DIR")
    mode.add_argument("--replay", type=Path, metavar="FROZEN_DIR")
    p.add_argument("--through", type=int, choices=range(1, 49), default=48, metavar="MONTH_COUNT")
    args = p.parse_args()
    data = packet(args.packet, "external")
    if args.replay:
        return run(data, args.out, replay=args.replay, through=args.through)
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        p.error("set DEEPSEEK_API_KEY for live requests")
    corpus = list(pages(args.live, json.loads((CFG / "lab/sources.json").read_text())))
    run(data, args.out, papers=corpus, client=lambda m: complete(key, m), through=args.through)


if __name__ == "__main__":
    main()
