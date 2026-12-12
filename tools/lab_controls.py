"""Counterexamples on development data only. No simulated features are observations."""

import argparse
import json
from pathlib import Path

import numpy as np

from heliades.data import write_json
from heliades.lab_math import X, Y, compile_formula, fields

from .lab_evaluate import BASELINES, packet


def perturbations(image, theta):
    # Equal pixel count and location; the axis ratio is the only mask design change.
    dx = X - 0.42 * np.cos(theta)
    dy = Y - 0.42 * np.sin(theta)
    u = dx * np.cos(theta) + dy * np.sin(theta)
    v = -dx * np.sin(theta) + dy * np.cos(theta)
    variants = {}
    for label, ratio in (("round", 1), ("long", 6)):
        dist = u * u * ratio + v * v / ratio
        idx = np.argpartition(dist.ravel(), 119)[:120]
        for sign, multiplier in (("dark", 0.85), ("bright", 1.15)):
            new = image.copy()
            new.flat[idx] *= multiplier
            variants[label + "_" + sign] = new
    return variants


def control(images, scripts):
    funcs = {key: compile_formula(code) for key, code in scripts.items()}
    values = {key: [] for key in funcs}
    for i, image in enumerate(images):
        variants = {"base": image, **perturbations(image, 2 * np.pi * (i % 12) / 12)}
        mapped = {name: fields(img) for name, img in variants.items()}
        for key, func in funcs.items():
            measured = {name: func(env) for name, env in mapped.items()}
            values[key].append(
                {k: v - measured["base"] for k, v in measured.items() if k != "base"}
            )
    report = {}
    for key, rows in values.items():
        report[key] = {
            "n": len(rows),
            "median_delta": {k: float(np.median([row[k] for row in rows])) for k in rows[0]},
            "long_dark_greater_abs": sum(
                bool(abs(row["long_dark"]) > abs(row["round_dark"]) + 1e-12) for row in rows
            ),
            "round_dark_greater_abs": sum(
                bool(abs(row["long_dark"]) < abs(row["round_dark"]) - 1e-12) for row in rows
            ),
        }
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dev", type=Path)
    p.add_argument("proposals", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    proposals = json.loads(a.proposals.read_text())
    scripts = {k: v["program"]["code"] for k, v in proposals.items()}
    write_json(a.out, control(packet(a.dev, "dev")["images"][:, 0], {**BASELINES, **scripts}))
