"""Check a simpler post-hoc alternative on separate years without reselection."""

import argparse
import json
from pathlib import Path

from scipy.stats import binomtest

from heliades.data import write_json
from heliades.lab_stats import compact, experiment
from heliades.survey import digest

from .lab_audit import annual, compare
from .lab_evaluate import BASELINES, CFG, packet

SIMPLE = "result=std((gauss(z,2.0)-gauss(z,8.0))[disk])"
DESIGN = {
    "split": "followup",
    "target": "bandpass_std over b, original only",
    "test": "one-sided sign on non-tied monthly concordances",
    "minimum_informative_months": 12,
    "alpha": 0.05,
    "simple": SIMPLE,
    "agent": "b",
}


def paired(simple, agent):
    comparison = compare(simple, agent)
    w, l, _ = comparison["month_wins_losses_ties"]
    p = float(binomtest(w, w + l, 0.5, alternative="greater").pvalue) if w + l else 1.0
    status = (
        "insufficient"
        if w + l < DESIGN["minimum_informative_months"]
        else "more_monthly_wins"
        if p <= DESIGN["alpha"]
        else "inconclusive"
    )
    return {**comparison, "p": p, "status": status}


def followup(path):
    props = json.loads((CFG / "lab/proposals.json").read_text())
    protocol = json.loads((CFG / "lab/protocol.json").read_text())
    if protocol["agent"] != "b" or digest(props) != protocol["proposals"]:
        raise ValueError("expected frozen b")
    data = packet(path, "followup")
    run = experiment(data["images"], data["dates"])
    scripts = {
        "bandpass_std": SIMPLE,
        "b": props["b"]["program"]["code"],
        "texture": BASELINES["texture"],
    }
    results = {k: run(v) for k, v in scripts.items()}
    months = {k: r["aligned"]["months"] for k, r in results.items()}
    return {
        "design": DESIGN,
        "n_dates": len(data["dates"]),
        "archive": str(data["source"]),
        "paired": paired(months["bandpass_std"], months["b"]),
        "methods": {
            k: {**compact(v), "annual": annual(months[k]), "months": months[k]}
            for k, v in results.items()
        },
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    if args.out.exists():
        p.error("output exists")
    write_json(args.out, followup(args.packet))
