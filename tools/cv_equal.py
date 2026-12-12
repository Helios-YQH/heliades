"""Separate 2026 check: same descriptor length, same dates, same two conditions."""

import argparse
import json
from pathlib import Path

from heliades.cv import compare, score
from heliades.data import write_json
from heliades.survey import digest

from .cv_benchmark import inputs, overview


def compare_equal(folder, config):
    seal = json.loads((config / "seal.json").read_text())
    proposals = json.loads((config / "scripts.json").read_text())
    if digest(proposals) != seal["proposals"] or seal["agent"] != "texture-direct":
        raise ValueError("use the original 24-feature proposal")
    data = inputs(folder, "extension")
    pins = json.loads((config / "extension.json").read_text())
    if data["source"] != digest(pins):
        raise ValueError("changed extension inputs")
    trial = score(data, proposals["scripts"][seal["agent"]]["script"])
    control = score(data, reference="compact24")
    if trial["width"] != 24 or control["width"] != 24:
        raise ValueError("dimension mismatch")
    return {
        "inputs": overview(data),
        "agent": trial,
        "compact24": control,
        "paired": compare(trial, control),
        "posthoc_full_width": score(data, reference="radial_symmetric"),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--config", type=Path, default=Path("configs/cv"))
    a = p.parse_args()
    if a.out.exists():
        p.error("supply a new file")
    write_json(a.out, compare_equal(a.folder, a.config))
