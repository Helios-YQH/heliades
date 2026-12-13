"""Post-unblinding checks only. Never promote a replay to an independent result."""

import argparse
import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from statistics import mean

import numpy as np
from scipy.ndimage import gaussian_filter

from heliades.data import sha256
from .check_transfer import CORE, measure

CFG = Path(__file__).resolve().parents[1] / "configs/discovery"


def diagnose(packet, tag):
    expected = json.loads((CFG / (tag + "-freeze.json")).read_text())["protocol"]
    if sha256(packet) != expected["confirmation_sha256"]:
        raise ValueError("unexpected packet")
    months = defaultdict(list)
    frames = []
    with np.load(packet, allow_pickle=False) as data:
        for day, (a, b), delta in zip(data["dates"], data["images"], data["offsets"], strict=True):
            values = np.array([measure(a), measure(b), measure(gaussian_filter(b, 1.25))])
            months[str(day[:6])].append(values)
            for site, frame, tail in zip(("BB", "CT"), (a, b), values[:2, 0]):
                lo, center, hi = np.percentile(frame[CORE], [1, 50, 99])
                frames.append({"date": str(day), "site": site, "spread": float((hi-lo)/center),
                               "tail": float(tail), "offset_s": float(delta)})
    rows = {}
    for month, batch in months.items():
        if len(batch) < 2:
            continue
        signs = []
        for x, y in combinations(batch, 2):
            a, b, blur = np.sign(x-y)
            signs.append([a[0]*b[0], a[1]*b[1], a[0]*blur[0]])
        rows[month] = ((np.mean(signs, axis=0)+1)/2).tolist()
    aligned, baseline, blurred = np.array(list(rows.values())).T
    quarters = defaultdict(list)
    for month, scores in rows.items():
        quarters[(month[:4], (int(month[4:])-1)//3)].append(scores[0])
    complete = [mean(v) for v in quarters.values() if len(v) == 3]
    largest = sorted(frames, key=lambda f: -f["spread"])[:2]
    return {"months": len(rows), "mean": float(aligned.mean()), "baseline": float(baseline.mean()),
            "blurred": float(blurred.mean()), "negative": [k for k,r in rows.items() if r[0] < .5],
            "beats_baseline": int(sum(aligned > baseline)), "below_baseline": int(sum(aligned < baseline)),
            "blur_changes": [k for k,r in rows.items() if r[0] != r[2]],
            "complete_quarters": len(complete), "quarterly_min": min(complete),
            "largest_spreads": largest, "june_2016": [r for r in frames if r["date"].startswith("201606")]}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path)
    p.add_argument("--tag", choices=["replication", "transfer"], required=True)
    a = p.parse_args()
    print(json.dumps(diagnose(a.packet, a.tag), indent=2))
