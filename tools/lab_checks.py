"""Verify the disclosed pilot against fixed packet contents and discrete scores."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from heliades.data import write_json
from heliades.lab_stats import challenge, compact, experiment
from heliades.survey import digest

from .lab_evaluate import CFG, packet, seal


def fingerprint(data):
    """Hash arrays, independent of ZIP compression and metadata timestamps."""

    def describe(a):
        a = np.asarray(a)
        return [a.dtype.str, a.shape, hashlib.sha256(a.tobytes(order="C")).hexdigest()]

    return digest({k: describe(data[k]) for k in sorted(data)})


def monthly(scores):
    return {
        k: {
            stage: v[stage]["months"]
            for stage in ("aligned", "blur", "quality_adjusted")
            if stage in v
        }
        for k, v in scores.items()
    }


def evidence(packets, replay, followup):
    def read(name):
        return json.loads((replay / (name + ".json")).read_text())

    selection, props, pinned = (
        read("selection"),
        read("proposals"),
        json.loads((CFG / "lab/protocol.json").read_text()),
    )
    if (
        pinned != seal(selection, props)
        or read("protocol") != pinned
        or read("external")["protocol"] != pinned
    ):
        raise ValueError("not the published experiment")
    trial = json.loads(followup.read_text())
    fingerprints = {}
    dates = set()
    results = {}
    for split in ("dev", "select", "external", "followup"):
        cohort = packet(packets / (split + ".npz"), split)
        if dates.intersection(cohort["dates"]):
            raise ValueError("overlapping dates")
        dates.update(cohort["dates"])
        fingerprints[split] = fingerprint(cohort)
        if split == "followup":
            if (
                str(cohort["source"]) != trial["archive"]
                or len(cohort["dates"]) != trial["n_dates"]
            ):
                raise ValueError("mismatched followup")
            results[split] = digest(trial)
        else:
            r = read(
                "development" if split == "dev" else "selection" if split == "select" else split
            )
            if str(cohort["source"]) != r["source"] or r["dates"] != cohort["dates"].tolist():
                raise ValueError("mismatched scores")
            results[split] = digest(monthly(r["scores"]))
    return {"packets": fingerprints, "results": results, "unique_dates": len(dates)}


def challenges(dev):
    """Re-run retained scripts and their simpler controls on development images only."""
    props = json.loads((CFG / "lab/proposals.json").read_text())
    data = packet(dev, "dev")
    run = experiment(data["images"], data["dates"])
    rows = {}
    for key, item in props.items():
        code = item["program"]["code"]
        metrics = compact(run(code))
        rows[key] = {
            "candidate": metrics,
            "comparison": challenge(code, metrics, run),
            "scope": item["scope"],
        }
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="mode", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("packets", type=Path)
    verify.add_argument("replay", type=Path)
    verify.add_argument("followup", type=Path)
    compare = commands.add_parser("challenge")
    compare.add_argument("dev", type=Path)
    compare.add_argument("out", type=Path)
    args = p.parse_args()
    if args.mode == "challenge":
        write_json(args.out, challenges(args.dev))
    else:
        saved = json.loads((CFG / "lab/checks.json").read_text())
        current = evidence(args.packets, args.replay, args.followup)
        if current != saved:
            raise SystemExit(
                "packet or outcome hash mismatch; inspect the environment and recompute from pinned FITS"
            )
        print("Verified dates:", current["unique_dates"])
