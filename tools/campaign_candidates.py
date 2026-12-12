"""Exploratory analysis of original model scripts, kept separate from nominations."""

import argparse
import json
from pathlib import Path

from heliades.campaign import metric, topics
from heliades.data import write_json
from heliades.measurements import MonthlyImages
from heliades.survey import digest

from .campaign_transfer import score, verify_lock
from .cv_archive import HOLDOUT
from .lab_checks import fingerprint
from .lab_evaluate import CFG, packet


def choose(events):
    pool = topics(events)
    ok = {
        k: s
        for k, s in pool.items()
        if s["origin"] != "fixed"
        and sum("score" in v for v in s["history"]) >= 3
        and s["state"] not in ("needs_repair", "uninformative")
    }
    if not ok:
        return None
    key = min(ok, key=lambda k: (-metric(ok[k]), k))
    return {
        "id": key,
        "code": ok[key]["code"],
        "development": metric(ok[key]),
        "n": sum("score" in x for x in ok[key]["history"]),
        "question": ok[key]["question"],
    }


def freeze(folder, frozen):
    lock = verify_lock(frozen)
    choices = {}
    for name in sorted(lock["arms"]):
        if name.startswith("fixed-"):
            continue
        events = json.loads((folder / name / "record.json").read_text())["events"]
        prev = None
        for i, event in enumerate(events):
            prev = digest([i, prev, event["name"], event["body"]])
            if prev != event["seal"]:
                raise ValueError("broken development trail")
        if prev != json.loads((frozen / (name + ".json")).read_text())["lock"]["seal"]:
            raise ValueError("foreign development results")
        choices[name] = choose(events)
    return {
        "scope": "secondary, selected after nominations",
        "lock": digest(lock),
        "choices": choices,
    }


def evaluate(path, frozen):
    choices = json.loads((frozen / "originals.json").read_text())
    if choices["lock"] != digest(verify_lock(frozen)):
        raise ValueError("wrong selection")
    data = packet(path, "holdout")
    adapter = MonthlyImages(data, fingerprint(data))
    months = sorted({d[:6] for d in HOLDOUT})
    scores = {
        k: score(adapter, months, item and item["code"]) for k, item in choices["choices"].items()
    }
    return {
        "scope": choices["scope"],
        "selection": digest(choices),
        "source": adapter.source,
        "tracks": scores,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("freeze", "evaluate"))
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--frozen", type=Path, default=CFG / "campaign")
    args = p.parse_args()
    if args.out.exists():
        p.error("fresh path required")
    write_json(args.out, (freeze if args.mode == "freeze" else evaluate)(args.source, args.frozen))
