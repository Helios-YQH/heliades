"""Fixed June-to-July KSO transfer. Never infer synchronous exposures."""

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from math import comb
from pathlib import Path
from statistics import mean, median

from heliades.data import sha256, write_json
from .kso_pairs import acquire, evaluate, matched
from .site_replay import acquire as training

CFG = Path(__file__).resolve().parents[1] / "configs/survey"
CALENDAR = [(f"2024-07-{day:02}", band) for day in range(1, 32) for band in ("ha", "wl")]
ARMS = ("ha", "wl", "lagged", "persistence")
ARCHIVES = {"ha": ("halpha3a", "halph"), "wl": ("phokada", "bband")}


def slots(pins):
    table = {}
    for name, checksum in pins.items():
        match = re.fullmatch(r"kanz_(halph|bband)_fi_(202407\d\d)_080(\d)[0-5]\d\.fts\.gz", name)
        if not match or not re.fullmatch("[0-9a-f]{64}", checksum):
            raise ValueError("invalid July pin")
        code, stamp, minute = match.groups()
        band = "ha" if code == "halph" else "wl"
        day = "2024-07-" + stamp[-2:]
        key = (day, band, int(minute))
        if (day, band) not in CALENDAR or key in table:
            raise ValueError("duplicate or invalid slot")
        archive = ARCHIVES[band][0]
        url = f"https://cesar.kso.ac.at/{archive}/2024/{stamp}/processed/{name}"
        table[key] = {"url": url, "sha256": checksum}
    if len(set(pins.values())) != len(pins):
        raise ValueError("duplicate frame")
    return [{"day": day, "band": band, "minute": minute,
             **table.get((day, band, minute), {"url": None})}
            for day, band in CALENDAR for minute in range(10)]


def paired(deltas):
    n = len(deltas)
    wins = sum(d > 1e-12 for d in deltas)
    losses = sum(d < -1e-12 for d in deltas)
    effective = wins + losses
    p = (sum(comb(effective, i) for i in range(wins, effective + 1)) / 2**effective
         if effective else None)
    loo = [mean(deltas[:i] + deltas[i+1:]) for i in range(n)] if n > 1 else []
    return {"days": n, "wins": wins, "losses": losses, "ties": n - effective,
            "p_one_sided": p, "mean_gain": mean(deltas) if n else None,
            "leave_one_day_out": [min(loo), max(loo)] if loo else None,
            "passes": effective >= 12 and p <= .05 and mean(deltas) > 0}


def study(dev, test):
    if any(r["day"] >= "2024-07-01" for r in dev) or any(r["day"] < "2024-07-01" for r in test):
        raise ValueError("wrong temporal split")
    hashes = [r["sha256"] for r in dev + test if r["status"] == "ok"]
    if len(hashes) != len(set(hashes)):
        raise ValueError("overlapping exposures")
    _, train = matched(dev)
    pairs, examples = matched(test)
    offsets = [abs(p["wl_minus_ha_s"]) for p in pairs]
    out = {"training_examples": len(train), "test_examples": len(examples),
           "frames": sum(r["status"] == "ok" for r in test),
           "paired": len(pairs), "within_5s": sum(x <= 5 for x in offsets),
           "median_abs_offset": median(offsets) if offsets else None,
           "support": sorted({r["day"] for r in examples})}
    if not train or not examples:
        return {**out, "status": "insufficient_data"}
    results = evaluate(test, development=dev)
    daily = results["mae"]
    evidence = {}
    for arm in ARMS:
        gains = {d: errors[arm] - errors["both"] for d, errors in daily.items()}
        evidence[arm] = {**paired(list(gains.values())),
                         "worse_on": [d for d, e in gains.items() if e < -1e-12]}
    status = "criterion_met" if all(row["passes"] for row in evidence.values()) else "criterion_not_met"
    if any(row["wins"] + row["losses"] < 12 for row in evidence.values()):
        status = "insufficient_data"
    return {**out, "status": status, "mae": daily,
            "macro_mae": results["macro_mae"], "controls": evidence}


def run(root):
    pins = CFG / "july-pins.json"
    raw = root / "raw"
    raw.mkdir(exist_ok=True, parents=True)
    # Load the published June archive by checksum. Both sets are read-only inputs.
    dev = training(root / "june")
    with ThreadPoolExecutor(3) as pool:
        test = list(pool.map(lambda s: acquire(raw, s), slots(json.loads(pins.read_text()))))
    output = {**study(dev, test), "test_manifest": sha256(pins),
              "development_manifest": sha256(CFG / "archive.tsv")}
    write_json(root / "july-frames.json", test)
    write_json(root / "controls.json", output)
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    args = p.parse_args()
    print(json.dumps(run(args.root), indent=2))
