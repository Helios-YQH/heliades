"""Recompute the scaled dark-tail test without importing the discovery code."""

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
CORE = RADIUS < 112.5
BINS = RADIUS.astype(int)
RINGS = [np.where(BINS == j) for j in range(143)]


def measure(image):
    # Global median cancels in the ratio to each annular median.
    raw = image.astype(float)
    radial = np.array([np.median(raw[idx]) for idx in RINGS])
    z = raw / radial[np.minimum(BINS, 142)] - 1
    fine = gaussian_filter(z, 2)
    excess = (gaussian_filter(z, 10) - fine)[CORE]
    tail = np.maximum(0, excess / excess.std() - 1.5).mean()
    return tail, (fine - gaussian_filter(z, 8))[DISK].std()


def check(packet, report):
    cfg = Path(__file__).resolve().parents[1] / "configs/discovery"
    expected = json.loads((cfg / "transfer-freeze.json").read_text())["protocol"]
    actual = next(e["body"] for e in report["events"] if e["name"] == "freeze").copy()
    for plan in (actual, expected):
        del plan["development_evidence"]
    with packet.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    if expected != actual or sha != expected["confirmation_sha256"]:
        raise ValueError("changed frozen study")
    months = defaultdict(dict)
    with np.load(packet, allow_pickle=False) as data:
        for day, (a, b) in zip(data["dates"], data["images"], strict=True):
            months[str(day[:6])][str(day)] = np.array(
                [measure(a), measure(b), measure(gaussian_filter(b, 1.25))]
            )
    rows = {}
    for month, records in months.items():
        if len(records) < 2:
            continue
        signs = []
        for first, second in combinations(records.values(), 2):
            a, b, blurred = np.sign(first - second)
            signs.append([a * b, a * blurred])
        aligned, degraded = ((np.mean(signs, axis=0) + 1) / 2).tolist()
        rows[month] = {"aligned": aligned, "blurred": degraded,
                       "effect": aligned[0] - 0.5, "dates": list(records)}
    outcome = report["outcome"]
    if set(rows) != set(outcome["measurements"]):
        raise ValueError("different month sets")
    for month, row in rows.items():
        saved = outcome["measurements"][month]
        if row["dates"] != saved["dates"]:
            raise ValueError("different dates")
        for field in ("aligned", "blurred", "effect"):
            np.testing.assert_allclose(row[field], saved[field], rtol=0, atol=1e-12)
    values = [row["effect"] for row in rows.values()]
    wins = sum(x > 1e-12 for x in values)
    losses = sum(x < -1e-12 for x in values)
    test = binomtest(wins, wins + losses, alternative="greater")
    p = test.pvalue
    verdict = "insufficient_data" if wins + losses < 12 else (
        "criterion_met" if p <= 0.05 else "criterion_not_met")
    if (verdict != outcome["status"] or wins != outcome["wins"] or losses != outcome["losses"]
            or len(values) != outcome["groups"] or len(values) - wins - losses != outcome["ties"]
            or abs(mean(values) - outcome["mean_effect"]) > 1e-12
            or abs(p - outcome["p_one_sided"]) > 1e-12):
        raise ValueError("different primary result")
    for field in ("aligned", "blurred"):
        for index, method in enumerate(["candidate", "baseline"]):
            if abs(mean(r[field][index] for r in rows.values())
                   - outcome["sensitivity"][field][method]) > 1e-12:
                raise ValueError("different sensitivity")
    ci = binomtest(wins, wins + losses).proportion_ci(method="exact")
    return {"groups": len(rows), "wins": wins, "losses": losses, "p": p,
            "non_tie_win_fraction_ci95": list(ci), "status": verdict}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.packet, json.loads(args.report.read_text()))))
