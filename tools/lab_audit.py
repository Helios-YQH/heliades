"""Exploratory stress tests for the already disclosed lab-order-v1 transfer set."""

import argparse
import json
from pathlib import Path

import numpy as np

from heliades.data import write_json
from heliades.lab_papers import pages, search
from heliades.lab_stats import compact, experiment
from heliades.survey import digest

from .lab_evaluate import CFG, packet, seal


def ratio(counts):
    wins, losses, ties = np.asarray(counts).T
    return (wins + 0.5 * ties) / (wins + losses + ties)


def compare(left, right):
    """Resample entire matched months, including all original dates and ties."""
    if not left or set(left) != set(right):
        raise ValueError("unmatched months")
    months = sorted(left)
    a, b = [np.asarray([scores[m] for m in months]) for scores in (left, right)]
    if not np.array_equal(a.sum(1), b.sum(1)):
        raise ValueError("unmatched pair counts")
    idx = np.random.default_rng(42).integers(len(months), size=(10000, len(months)))
    diffs = ratio(a[idx].sum(1)) - ratio(b[idx].sum(1))
    delta = ratio(a) - ratio(b)
    return {
        "month_wins_losses_ties": [int(f(delta, 0).sum()) for f in (np.greater, np.less, np.equal)],
        "pooled_delta": float(ratio(a.sum(0)) - ratio(b.sum(0))),
        "month_bootstrap_95": np.quantile(diffs, [0.025, 0.975]).tolist(),
    }


def annual(months):
    result = {}
    for year in sorted({m[:4] for m in months}):
        block = np.array([c for m, c in months.items() if m.startswith(year)]).sum(0)
        result[year] = {"n": int(block.sum()), "score": float(ratio(block))}
    return result


def check_pages(props, folder):
    corpus = list(pages(folder, json.loads((CFG / "lab/sources.json").read_text())))
    for item in props.values():
        hits = search(corpus, item["query"])
        if item["page"]["id"] != item["program"]["reference"] or not any(
            all(h[k] == item["page"][k] for k in ("id", "page_digest")) for h in hits
        ):
            raise ValueError("cannot recover cited page")


def audit(external, folder, papers=None):
    props, selection, protocol, report = [
        json.loads((folder / (name + ".json")).read_text())
        for name in ("proposals", "selection", "protocol", "external")
    ]
    pinned = json.loads((CFG / "lab/protocol.json").read_text())
    if protocol != pinned or protocol != seal(selection, props) or report["protocol"] != pinned:
        raise ValueError("requires frozen lab-order-v1 study")
    if papers:
        check_pages(props, papers)
    data = packet(external, "external")
    if report["dates"] != data["dates"].tolist() or report["source"] != str(data["source"]):
        raise ValueError("different cohorts")
    run = experiment(data["images"], data["dates"])
    b = props["b"]["program"]["code"]
    if run(b)["aligned"] != report["scores"]["b"]["aligned"]:
        raise ValueError("unreproducible primary")
    variants = {
        "sigma_1.5": b.replace("z,2.0", "z,1.5"),
        "sigma_3": b.replace("z,2.0", "z,3.0"),
        "all_components": b.replace("area(f,6)", "area(f,1)"),
        "no_dark_cut": b.replace("&(s<-0.01)", ""),
        "smooth_dark_only": "s=gauss(z,2.0)\nresult=mean(s[disk]<-0.01)",
        "bandpass_std": "result=std((gauss(z,2.0)-gauss(z,8.0))[disk])",
    }
    if len({b, *variants.values()}) != len(variants) + 1:
        raise ValueError("ablation did not change the intended code")
    monthly = {k: v["aligned"]["months"] for k, v in report["scores"].items()}
    return {
        "role": "post_hoc_only",
        "verified_pages": bool(papers),
        "protocol_digest": digest(pinned),
        "annual": {k: annual(v) for k, v in monthly.items()},
        "paired_b_minus": {
            k: compare(monthly["b"], monthly[k]) for k in ("bright", "texture", "dark")
        },
        "variants": {k: compact(run(v)) for k, v in variants.items()},
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("external", type=Path)
    p.add_argument("replay", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--papers", type=Path)
    args = p.parse_args()
    write_json(args.out, audit(args.external, args.replay, args.papers))
