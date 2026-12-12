"""Replay a fixed proposal stream with and without the failure cooldown.

Holding the proposals fixed prevents a model from adapting its future questions
to the alternative history. It estimates a local scheduling effect only.
"""

import argparse
import json
from pathlib import Path
from statistics import mean

from heliades.campaign import MONTHS, create_project, overview, release, topics
from heliades.data import write_json
from heliades.investigator import VERSION
from heliades.measurements import MonthlyImages
from heliades.survey import digest

from .campaign_transfer import verify_lock
from .lab_checks import fingerprint
from .lab_evaluate import CFG, packet


def utility(events):
    """Mean monthly value after averaging three slot utilities, failed experiments score zero."""
    rows = {}
    for item in events:
        if not item["name"].startswith("observe/"):
            continue
        month = item["body"]
        if len(month["ids"]) < 2:
            continue
        values = month["measurements"]
        rows[month["month"]] = {
            "score": mean(min(t.get("score", 0), t.get("blur", 0)) for t in values.values()),
            "selected": sorted(values),
        }
    return rows


def feedback(events):
    """Follow the life of each model proposal, including unsuccessful ones."""
    pool = topics(events)
    records = {}
    for key, item in pool.items():
        sample = [h for h in item["history"] if "score" in h]
        if item["origin"] == "fixed":
            continue
        if sample:
            gap = mean(
                min(h["score"], h["blur"]) - min(h["simple"], h["simple_blur"]) for h in sample
            )
        else:
            gap = None
        records[key] = {
            "months": len(sample),
            "delta": gap,
            "state": item["state"],
            "evidence": [h["evidence"] for h in sample],
        }
    return records


def compare(adapter, record, key, lock, out):
    runs = {}
    for policy in ("research", "coding"):
        project = create_project(
            out / (key + "-" + policy + ".sqlite"),
            lock["source"],
            policy,
            key.split("-")[1],
            VERSION,
            lock["corpus"],
        )
        for i, month in enumerate(MONTHS):
            if any(e["name"] == "observe/" + month for e in project.events()):
                continue
            if month.endswith("01"):
                for label in (["base"] if i == 0 else []) + [month[:4]]:
                    name = "propose/" + label
                    events = project.events()
                    if not any(e["name"] == name for e in events):
                        project.append(name, record[name]["body"], events[-1]["seal"])
            release(project, month, adapter.read, adapter.measure)
        events = project.events()
        if policy == key.split("-")[0]:
            final = record["lock"]
            if digest([len(events), events[-1]["seal"], "lock", final["body"]]) != final["seal"]:
                raise ValueError("original trajectory did not reproduce")
        runs[policy] = {
            "summary": overview(events),
            "months": utility(events),
            "proposals": feedback(events),
        }
    a, b = [runs[k]["months"] for k in ("research", "coding")]
    if set(a) != set(b):
        raise ValueError("incomparable months")
    return {
        "policies": runs,
        "cooldown_minus_plain": mean(a[m]["score"] - b[m]["score"] for m in a),
        "different_months": sum(a[m]["selected"] != b[m]["selected"] for m in a),
    }


def ablate(path, folder, out):
    lock = verify_lock(folder)
    data = packet(path, "external")
    if fingerprint(data) != lock["source"]:
        raise ValueError("wrong development data")
    adapter = MonthlyImages(data, lock["source"])
    out.mkdir(parents=True, exist_ok=True)
    result = {}
    for key in sorted(lock["arms"]):
        if key.startswith("fixed-"):
            continue
        raw = json.loads((folder / (key + ".json")).read_text())
        result[key] = compare(adapter, raw, key, lock, out)
        print(key, result[key]["different_months"], result[key]["cooldown_minus_plain"], flush=True)
    write_json(out / "ablation.json", result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--frozen", type=Path, default=CFG / "campaign")
    a = p.parse_args()
    ablate(a.packet, a.frozen, a.out)
