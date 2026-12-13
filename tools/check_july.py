"""Independently check June/July KSO gradients, support, ridge fits and decision."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean, median

import numpy as np
from astropy.io import fits
from scipy.stats import binomtest

CFG = Path(__file__).resolve().parents[1] / "configs/survey"


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(root, pins):
    by_day = defaultdict(dict)
    for name, sha in pins.items():
        path = root / name
        if checksum(path) != sha:
            raise ValueError("archive mismatch")
        im, hdr = fits.getdata(path, header=True)
        time = datetime.fromisoformat(hdr["DATE-OBS"])
        band = {"halph": "ha", "bband": "wl"}[hdr["OBS_TYPE"].lower()]
        key = time.minute, band
        if (time.strftime("%Y%m%d_%H%M") not in name or time.hour != 8
                or time.minute >= 10 or hdr["TIMESYS"] != "UTC"
                or key in by_day[time.date()]):
            raise ValueError("invalid observation time")
        # Use an independent row/column extraction on the original FITS.
        y, x = np.ogrid[1:im.shape[0], 1:im.shape[1]]
        i, j = np.nonzero(np.hypot(y - hdr["CENTER_Y"], x - hdr["CENTER_X"])
                          <= .75 * hdr["SOLAR_R"])
        a = im[i, j].astype(float)
        grad = np.abs(im[i + 1, j] - a) + np.abs(im[i, j + 1] - a)
        by_day[time.date()][key] = time, grad.mean() / (2 * np.median(a))
    rows, offsets = defaultdict(list), []
    for day, obs in sorted(by_day.items()):
        for m in range(10):
            h, w = obs.get((m, "ha")), obs.get((m, "wl"))
            if not (h and w):
                continue
            offsets.append(abs((w[0] - h[0]).total_seconds()))
            past, future = obs.get((m - 2, "wl")), obs.get((m + 1, "ha"))
            if past and future:
                if not past[0] < min(h[0], w[0]) <= max(h[0], w[0]) < future[0]:
                    raise ValueError("noncausal example")
                rows[str(day)].append([h[1], w[1], past[1], future[1]])
    return rows, offsets


def check(root):
    result = json.loads((root / "controls.json").read_text())
    with (CFG / "archive.tsv").open() as f:
        june = {Path(r["url"]).name: r["sha256"] for r in csv.DictReader(f, delimiter="\t")
                if r["split"].startswith("kso") and r["url"]}
    july = json.loads((CFG / "july-pins.json").read_text())
    if (set(june.values()) & set(july.values()) or result["development_manifest"] != checksum(CFG / "archive.tsv")
            or result["test_manifest"] != checksum(CFG / "july-pins.json")):
        raise ValueError("changed archive or overlapping observations")
    dev, _ = read(root / "june/raw", june)
    test, offsets = read(root / "raw", july)
    train = np.vstack(list(dev.values()))
    if (list(test) != result["support"] or len(train) != result["training_examples"]
            or sum(map(len, test.values())) != result["test_examples"]
            or len(july) != result["frames"] or len(offsets) != result["paired"]
            or sum(x <= 5 for x in offsets) != result["within_5s"]
            or median(offsets) != result["median_abs_offset"]):
        raise ValueError("changed coverage or support")
    # Solve augmented least squares with an unpenalized intercept.
    errors = defaultdict(dict)
    for arm, cols in {"ha": [0], "wl": [1], "lagged": [0, 2], "both": [0, 1]}.items():
        x = train[:, cols]
        center, scale = x.mean(axis=0), x.std(axis=0)
        scale[scale == 0] = 1
        X = np.column_stack((np.ones(len(x)), (x - center) / scale))
        penalty = np.eye(len(cols) + 1)[1:]
        beta = np.linalg.lstsq(np.vstack((X, penalty)),
                               np.r_[train[:, -1], np.zeros(len(cols))], rcond=None)[0]
        for d, records in test.items():
            rows = np.array(records)
            prediction = beta[0] + ((rows[:, cols] - center) / scale) @ beta[1:]
            errors[d][arm] = float(np.abs(rows[:, -1] - prediction).mean())
            errors[d]["persistence"] = float(np.abs(rows[:, -1] - rows[:, 0]).mean())
    for d, estimates in errors.items():
        for arm, value in estimates.items():
            np.testing.assert_allclose(value, result["mae"][d][arm], atol=1e-14, rtol=0)
    passes, sufficient = [], True
    for arm in ("ha", "wl", "lagged", "persistence"):
        gain = [row[arm] - row["both"] for row in errors.values()]
        wins, losses = sum(g > 1e-12 for g in gain), sum(g < -1e-12 for g in gain)
        n = wins + losses
        sufficient &= n >= 12
        p = float(binomtest(wins, n, alternative="greater").pvalue) if n else None
        control = result["controls"][arm]
        if (wins, losses, p) != (control["wins"], control["losses"], control["p_one_sided"]):
            raise ValueError("paired test differs")
        passes.append(n >= 12 and p <= .05 and mean(gain) > 0)
    verdict = "criterion_met" if all(passes) else "criterion_not_met"
    verdict = verdict if sufficient else "insufficient_data"
    if result["status"] != verdict:
        raise ValueError("joint decision differs")
    return {"frames": len(june) + len(july), "days": len(errors),
            "daily_errors": 5 * len(errors), "status": verdict}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(check(parser.parse_args().root)))
