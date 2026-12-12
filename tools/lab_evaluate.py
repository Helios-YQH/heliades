"""Freeze exploration decisions, then evaluate once on a fresh pair of sites."""

import argparse
import json
from pathlib import Path

import numpy as np

from heliades.data import write_json
from heliades.lab_agent import ARMS
from heliades.lab_math import scope
from heliades.lab_stats import compact, concordance, experiment
from heliades.survey import digest

from .lab_frames import CFG, EXCLUDED, ROOTS

BASELINES = {
    "bright": "result = mean(z[disk] > 0.06)",
    "dark": "result = mean(z[disk] < -0.06)",
    "texture": "result = mean(grad(z)[disk])",
}
DESIGN = {
    "id": "lab-order-v1",
    "baselines": BASELINES,
    "selection": "maximin(original,blur)",
    "primary": "monthly permutation, one-sided, one agent winner",
    "min_months": 12,
    "alpha": 0.05,
}


def packet(path, split):
    days, pins, _, _ = ROOTS[split]
    archive = json.loads((CFG / pins).read_text())
    expected = [d for d in days if archive[d] and d not in EXCLUDED.get(split, {})]
    with np.load(path, allow_pickle=False) as f:
        if (
            f["dates"].tolist() != expected
            or str(f["split"]) != split
            or str(f["source"]) != digest({d: archive[d] for d in days})
            or f["images"].shape != (len(expected), 2, 300, 300)
            or f["quality"].shape != (len(expected), 2, 2)
        ):
            raise ValueError("different packet or dates")
        return {k: f[k] for k in f.files}


def gather(folder):
    proposals = {}
    for arm in ARMS:
        record = json.loads((folder / (arm + ".json")).read_text())
        if record["name"] != arm or record["status"] in ("active", "pending"):
            raise ValueError("unresolved study")
        if record["status"] != "frozen":
            continue
        trial = record["trials"][record["chosen"]]
        page = trial["program"]["reference"]
        matches = [src for src in record["sources"] if src["id"] == page]
        if "error" in trial or len(matches) != 1 or record["decision"]["id"] != record["chosen"]:
            raise ValueError("invalid evidence")
        proposals[arm] = {
            "program": trial["program"],
            "scope": scope(trial["program"]["question"]),
            "page": matches[0],
            "stage": record["chosen"],
            "decision": record["decision"],
            "development": record["source"],
            "query": record["log"][0]["action"]["query"],
        }
    if not proposals:
        raise ValueError("no valid programs")
    return proposals


def residuals(values, quality, dates):
    # Fit site-specific nuisance regressions without observations from the scored year.
    years = np.array([d[:4] for d in dates])
    out = np.zeros_like(np.asarray(values, dtype=float))
    for year in np.unique(years):
        mask = years == year
        if (~mask).sum() < 4:
            raise ValueError("insufficient training years")
        for site in range(2):
            q = quality[:, site, :]
            x = np.column_stack((np.ones(len(q)), q))
            y = np.asarray(values)[:, site]
            slope = np.linalg.lstsq(x[~mask], y[~mask], rcond=None)[0]
            out[mask, site] = y[mask] - x[mask] @ slope
    return out


def analyze(data, proposals, adjust=False):
    days = data["dates"]
    run = experiment(data["images"], days)
    methods = {**BASELINES, **{key: item["program"]["code"] for key, item in proposals.items()}}
    scores = {}
    for key, code in methods.items():
        result = run(code)
        if adjust:
            errors = residuals(result["values"], data["quality"], days)
            result["quality_adjusted"] = concordance(days, errors)
        scores[key] = result
    return {
        "scores": scores,
        "source": str(data["source"]),
        "dates": days.tolist(),
        "median_dt": float(np.median(data["offsets"])),
    }


def choose(selection, names):
    scores = selection["scores"]
    keys = [key for key in names if not scores[key]["constant"]]
    if not keys:
        raise ValueError("no nonconstant candidates")
    return min(keys, key=lambda k: (-min(scores[k][s]["score"] for s in ("aligned", "blur")), k))


def seal(selection, proposals):
    return {
        "design": digest(DESIGN),
        "proposals": digest(proposals),
        "selection": digest(
            {
                k: [v["aligned"]["months"], v["blur"]["months"]]
                for k, v in selection["scores"].items()
            }
        ),
        "source": selection["source"],
        "agent": choose(selection, proposals),
        "baseline": choose(selection, BASELINES),
    }


def prepare(selection_path, out, proposals):
    out.mkdir(parents=True, exist_ok=False)
    sel = analyze(packet(selection_path, "select"), proposals)
    protocol = seal(sel, proposals)
    write_json(out / "proposals.json", proposals)
    write_json(out / "selection.json", sel)
    write_json(out / "protocol.json", protocol)
    return protocol


def validate(external_path, out):
    result_path = out / "external.json"
    if result_path.exists():
        raise ValueError("existing result: replay in another folder")
    props, sel, protocol = [
        json.loads((out / (s + ".json")).read_text())
        for s in ("proposals", "selection", "protocol")
    ]
    if protocol != seal(sel, props):
        raise ValueError("frozen proposal or ranking changed")
    results = analyze(packet(external_path, "external"), props, True)
    primary = results["scores"][protocol["agent"]]["aligned"]
    results["protocol"] = protocol
    results["scope"] = scope(props[protocol["agent"]]["program"]["question"])
    results["status"] = (
        "insufficient"
        if len(primary["months"]) < DESIGN["min_months"]
        else "repeatable_order_only"
        if primary["p"] <= DESIGN["alpha"]
        else "inconclusive"
    )
    write_json(result_path, results)
    return {k: compact(v) for k, v in results["scores"].items()}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["freeze", "validate", "replay"])
    p.add_argument("packets", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--runs", type=Path)
    args = p.parse_args()
    if args.mode == "freeze":
        if not args.runs:
            p.error("provide --runs")
        print(prepare(args.packets / "select.npz", args.out, gather(args.runs)))
    else:
        if args.mode == "replay":
            props = json.loads((CFG / "lab/proposals.json").read_text())
            dev = packet(args.packets / "dev.npz", "dev")
            if any(v["development"] != str(dev["source"]) for v in props.values()):
                raise ValueError("wrong development cohort")
            actual = prepare(args.packets / "select.npz", args.out, props)
            if actual != json.loads((CFG / "lab/protocol.json").read_text()):
                raise ValueError("selection failed to reproduce")
            write_json(args.out / "development.json", analyze(dev, props))
        print(validate(args.packets / "external.npz", args.out))
