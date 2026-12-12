"""On development images only, check descriptors against the model's invariance claims."""

import argparse
import json
from pathlib import Path

import numpy as np

from heliades.cv import baseline, features
from heliades.data import write_json

from .cv_benchmark import REFERENCES, inputs


def changes(a, b):
    if a.shape != b.shape:
        raise ValueError("variable descriptor length")
    norms = np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1)
    good = norms > 1.0e-12
    sims = (a[good] * b[good]).sum(axis=1) / norms[good]
    return {
        "frames": len(a),
        "undefined_cosine": int((~good).sum()),
        "unchanged": int(np.isclose(a, b, atol=1.0e-9, rtol=1.0e-7).all(axis=1).sum()),
        "median_cosine": float(np.median(sims)) if len(sims) else None,
    }


def audit(folder, proposals):
    images = inputs(folder, "dev")["images"].reshape(-1, 96, 96)
    rotated = images[:, ::-1, ::-1]
    out = {}
    for name in REFERENCES:
        out[name] = changes(baseline(name, images), baseline(name, rotated))
    for name, model in proposals["scripts"].items():
        out[name] = changes(features(model["script"], images), features(model["script"], rotated))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("folder", "scripts", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    write_json(args.out, audit(args.folder, json.loads(args.scripts.read_text())))
