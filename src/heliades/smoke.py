"""Evaluator-side integration smoke for the public synthetic cases."""

import json

from .data import load_features, load_manifest, resolve_asset, write_json
from .fixtures import CASES
from .runner import run_baseline


def _partition(manifest_path, expected_split):
    manifest = load_manifest(manifest_path)
    assets = manifest["assets"]
    if len(assets) != 1 or assets[0]["split"] != expected_split:
        raise ValueError(f"expected a single {expected_split} asset")
    rows = load_features(resolve_asset(manifest_path, assets[0]["path"]))
    return {row[0] for row in rows}, {row[1] for row in rows}


def evaluate(root, out, timeout):
    results = {}
    for case in CASES:
        research = root / "research" / case / "manifest.json"
        holdout = root / "evaluator" / case / "manifest.json"
        explore_groups, explore_frames = _partition(research, "exploration")
        held_groups, held_frames = _partition(holdout, "confirmation")
        if explore_groups & held_groups or explore_frames & held_frames:
            raise ValueError(f"{case}: overlapping group or frame IDs")
        arms = {}
        for manifest in (research, holdout):
            run, record = run_baseline(manifest, out, timeout)
            if record["status"] != "succeeded":
                raise ValueError(f"{case}: see failed run {run}")
            metrics = json.loads((run / "metrics.json").read_text(encoding="utf-8"))
            arms[record["split"]] = {"run_id": record["run_id"], **metrics}
        results[case] = arms

    def adjusted(case, split):
        return results[case][split]["quality_adjusted_slope"]

    # Broad deterministic regression checks on public smoke data.
    checks = {
        "signal_recovers": all(adjusted("signal", split) > 0.5
                               for split in ("exploration", "confirmation")),
        "confounding_attenuates": all(
            abs(adjusted("confounded", split)) < 0.35
            and results["confounded"][split]["marginal_slope"] > 0.45
            for split in ("exploration", "confirmation")
        ),
        "null_stays_small": all(abs(adjusted("null", split)) < 0.35
                                for split in ("exploration", "confirmation")),
        "reversal_detected": adjusted("reversal", "exploration") > 0.5
                             and adjusted("reversal", "confirmation") < -0.5,
    }
    summary = {"schema_version": 1, "checks": checks, "cases": results}
    write_json(out / "smoke.json", summary)
    return summary
