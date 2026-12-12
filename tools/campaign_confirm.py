"""Independent calendar test of the selected normalized contrast formula."""

import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from astropy.io import fits
from scipy.stats import binomtest

from heliades.campaign import CONTROL
from heliades.data import sha256, write_json
from heliades.measurements import MonthlyImages
from heliades.survey import digest

from .campaign_transfer import compare_controls, score
from .cv_archive import CONFIRM
from .lab_checks import fingerprint
from .lab_evaluate import CFG, packet

RATIO = "c=gauss(z,2.0)-gauss(z,8.0)\nm=mean(abs(c[disk]))\nresult=std(c[disk])/(m+0.001)"
RULE = {
    "id": "normalized-v1",
    "source": "research-contrast/q2022_1",
    "days": digest(CONFIRM),
    "candidate": RATIO,
    "baseline": CONTROL,
    "primary": "one-sided sign, monthly wins candidate > baseline, >=12 non-ties, alpha=.05",
    "secondary": "leave-one-year-out, paired month bootstrap, blur and year scores descriptive",
}


def reason(h):
    if h.get("ECLIPSE", 0) == 1:
        return "eclipse"
    required = {"FNDLMBXC": 1024, "FNDLMBYC": 1024, "FNDLMBMI": 900, "FNDLMBMA": 900}
    if any(k not in h or not abs(h[k] - v) <= 0.51 for k, v in required.items()):
        return "geometry"
    if h.get("NAXIS1") != 2048 or h.get("NAXIS2") != 2048:
        return "shape"
    return None


def quality(folder, pins):
    """Check the complete manifest before measuring a single pixel."""
    if set(pins) != set(CONFIRM):
        raise ValueError("incomplete windows")
    excluded = {}
    for day, names in pins.items():
        if not names:
            continue
        if len(names) != 2:
            raise ValueError("wrong pair size")
        for name, checksum in names.items():
            path = folder / name
            if Path(name).name != name or name[:8] != day or sha256(path) != checksum:
                raise ValueError("different raw exposure")
            h = fits.getheader(path, 1)
            if (
                h["SITE"] != {"B": "BB", "C": "CT"}[name[14]]
                or h["IMTYPE"].strip() != "H-ALPHA"
                or datetime.fromisoformat(h["DATE-OBS"])
                != datetime.strptime(name[:14], "%Y%m%d%H%M%S")
            ):
                raise ValueError("header mismatch")
            issue = reason(h)
            if issue:
                excluded.setdefault(day, {})[name] = issue
    return {k: ({} if k in excluded else v) for k, v in pins.items()}, excluded


def sensitivities(a, b):
    months = a["monthly"]
    if set(months) != set(b["monthly"]):
        raise ValueError("unmatched months")

    def signs(skip):
        deltas = [
            v["score"] - b["monthly"][m]["score"]
            for m, v in months.items()
            if not m.startswith(skip)
        ]
        w = sum(x > 0 for x in deltas)
        l = sum(x < 0 for x in deltas)
        return {
            "wins": w,
            "losses": l,
            "ties": len(deltas) - w - l,
            "p": float(binomtest(w, w + l, 0.5, alternative="greater").pvalue) if w + l else 1.0,
        }

    omit = sorted({m[:4] for m in months})
    if "201912" in months:
        omit.append("201912")
    return {key: signs(key) for key in omit}


def confirm(path):
    original = json.loads((CFG / "campaign/originals.json").read_text())["choices"][
        "research-contrast"
    ]
    if original["code"] != RATIO or original["id"] != "q2022_1":
        raise ValueError("changed candidate")
    data = packet(path, "confirm")
    source = fingerprint(data)
    adapter = MonthlyImages(data, source)
    months = sorted({d[:6] for d in CONFIRM})
    a, b = [score(adapter, months, c) for c in (RATIO, CONTROL)]
    primary = compare_controls(a, b)
    for old, new in [("band_by_year", "candidate_by_year"), ("area_by_year", "baseline_by_year")]:
        primary[new] = primary.pop(old)
    return {
        "design": digest(RULE),
        "source": source,
        "dates": len(adapter.dates),
        "coverage": dict(Counter(len(adapter.read(m)["ids"]) for m in months)),
        "primary": primary,
        "omitting": sensitivities(a, b),
        "candidate": a,
        "baseline": b,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["check", "evaluate"])
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error("use a fresh output")
    if a.mode == "check":
        pins = json.loads((CFG / "campaign/confirm-archive.json").read_text())
        kept, excluded = quality(a.source, pins)
        print("rejected pairs", excluded)
        write_json(a.out, kept)
    else:
        result = confirm(a.source)
        write_json(a.out, result)
        print(result["primary"])
