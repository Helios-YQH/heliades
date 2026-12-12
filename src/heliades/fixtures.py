"""Public synthetic smoke cases. These seeds are for development."""

import csv
import random
from pathlib import Path

from .data import COLUMNS, sha256, write_json

CASES = {
    "signal": "Activity depends on morphology in both batches.",
    "confounded": "Quality drives morphology and activity in both batches.",
    "null": "Activity is independent of morphology and quality.",
    "reversal": "The positive effect in exploration reverses in confirmation.",
}


def generate(root, seed):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    evaluate = root / "evaluator"
    evaluate.mkdir()
    expectations = {}
    for offset, (case, description) in enumerate(CASES.items()):
        expectations[case] = description
        for batch, split in enumerate(("exploration", "confirmation")):
            rng = random.Random(seed + 2 * offset + batch)
            target = (root / "research" if batch == 0 else evaluate) / case
            target.mkdir(parents=True)
            _write_case(target, case, split, rng)
    write_json(evaluate / "truth.json", {"seed": seed, "cases": expectations})


def _write_case(target, case, split, rng):
    table = target / "observations.csv"
    with table.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(COLUMNS)
        for group in range(60):
            prefix = "a" if split == "exploration" else "b"
            group_id = f"{prefix}{group:03d}"
            quality = rng.gauss(0, 1)
            morphology = rng.gauss(0, 0.65) + 0.85 * quality
            coefficient = {"signal": 0.9, "reversal": 0.9 if prefix == "a" else -0.9}.get(case, 0)
            quality_effect = 1.1 if case == "confounded" else 0
            activity = coefficient * morphology + quality_effect * quality + rng.gauss(0, 0.45)
            for frame in range(6):
                values = (round(value + rng.gauss(0, 0.11), 8)
                          for value in (morphology, quality, activity))
                writer.writerow([group_id, f"{group_id}-{frame}", *values])
    write_json(target / "manifest.json", {
        "schema_version": 1,
        "dataset_id": f"{case}-{split}",
        "assets": [{
            "kind": "synthetic_features", "path": table.name, "sha256": sha256(table),
            "split": split, "source": {"reference": "Heliades public smoke generator"},
            "metadata": {"units": "dimensionless", "group_unit": "simulated region"},
        }],
    })
