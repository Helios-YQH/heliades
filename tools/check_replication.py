"""Independent numeric check for the frozen 2017/2021 GONG replication only.

Deliberately does not import Heliades or run the candidate program. Use after
audit_discovery has checked the event signatures against replication-checks.
"""

import argparse
import hashlib
import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from statistics import mean

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.stats import binomtest

AXIS = np.arange(300) - 149.5
RADIUS = np.sqrt(AXIS[:, None] ** 2 + AXIS[None, :] ** 2)
DISK = RADIUS <= 127.5
BINS = RADIUS.astype(int)
RINGS = [np.where(BINS == j) for j in range(143)]


def measure(image):
    scaled = image.astype(float) / np.median(image[DISK])
    profile = np.array([np.median(scaled[pixels]) for pixels in RINGS])
    contrast = scaled / profile[BINS.clip(max=142)] - 1
    band = gaussian_filter(contrast, 2) - gaussian_filter(contrast, 8)
    outer = np.abs(band[(RADIUS > 105) & DISK]).mean()
    central = np.abs(band[RADIUS < 75]).mean()
    return outer - central, band[DISK].std()


def score(rows):
    # Columns are the candidate and the control. Rows cover A, B and blurred B.
    comparisons = []
    for left, right in combinations(rows, 2):
        a, b, blurred = np.sign(left - right)
        comparisons.append([a * b, a * blurred])
    return (np.mean((np.array(comparisons) + 1) / 2, axis=0)).tolist()


def check(packet, report):
    frozen = (
        Path(__file__).resolve().parents[1]
        / "configs/discovery/replication-freeze.json"
    )
    protocol = json.loads(frozen.read_text())["protocol"].copy()
    actual = next(e["body"] for e in report["events"] if e["name"] == "freeze").copy()
    for record in (protocol, actual):
        del record["development_evidence"]  # replay has a different journal
    with packet.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    if protocol != actual or sha != protocol["confirmation_sha256"]:
        raise ValueError("not the frozen replication")
    months = defaultdict(dict)
    with np.load(packet, allow_pickle=False) as bundle:
        for day, (a, b) in zip(bundle["dates"], bundle["images"], strict=True):
            months[day[:6]][str(day)] = np.array(
                [measure(a), measure(b), measure(gaussian_filter(b, 1.25))]
            )
    results = {}
    for month, days in months.items():
        if len(days) >= 2:
            aligned, blurred = score(days.values())
            results[month] = {
                "dates": list(days),
                "aligned": aligned,
                "blurred": blurred,
                "effect": aligned[0] - 0.5,
            }
    outcome = report["outcome"]
    if results != outcome["measurements"]:
        raise ValueError("monthly scores differ")
    effects = [row["effect"] for row in results.values()]
    wins = sum(x > 1e-12 for x in effects)
    losses = sum(x < -1e-12 for x in effects)
    p = float(binomtest(wins, wins + losses, alternative="greater").pvalue)
    summary = {
        "groups": len(results),
        "wins": wins,
        "losses": losses,
        "ties": len(results) - wins - losses,
        "mean_effect": mean(effects),
        "p_one_sided": p,
        "sensitivity": {
            condition: {
                key: mean(row[condition][i] for row in results.values())
                for i, key in enumerate(("candidate", "baseline"))
            }
            for condition in ("aligned", "blurred")
        },
    }
    if any(outcome[k] != value for k, value in summary.items()):
        raise ValueError("summary differs")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.packet, json.loads(args.report.read_text())), indent=2))
