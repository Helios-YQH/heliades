"""Independent recomputation of the locked Phase 6 cross-site result.

Deliberately imports neither Heliades nor the scoring entry point. The z field,
the radial contrast normalization, the candidate Laplacian response, the fixed
bandpass control and the monthly within-month concordance (ties earn half) are
re-implemented here from the registered definitions, then compared with the
primary ``OUT.json`` at 1e-12.

Run after :mod:`tools.check_phase6`:

    python tools/verify_phase6.py --development DEV.npz \\
        --confirmation CONF.npz --report OUT.json
"""

import argparse
import hashlib
import json
import math
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from statistics import mean

import numpy as np
from scipy.ndimage import gaussian_filter, laplace

# Registered Phase 6 protocol (docs/22_phase6.md); the report must agree.
PLAN_SHA256 = "b7b62df386ed33bca799417229a96ad13867f95d333c46bc339e41b2996f4ad6"
CANDIDATE_FORMULA = (
    "result=mean(abs(laplace(gauss(z,3)))[disk])"
    "/median(abs(laplace(gauss(z,3)))[disk])"
)
CONTROL = "result=std((gauss(z,2.0)-gauss(z,8.0))[disk])"
CANDIDATE_SIGMA = 3.0
CONTROL_SCALES = (2.0, 8.0)
BLUR_SIGMA = 1.25
TIE_TOLERANCE = 1e-12
MIN_GROUPS = 12
ALPHA = 0.05
SIZE = 300
CENTER = 149.5
SCALE = 150.0

Y, X = np.indices((SIZE, SIZE), dtype=np.float64)
RADIUS = np.hypot((X - CENTER) / SCALE, (Y - CENTER) / SCALE)
DISK = RADIUS <= 0.85
BINS = np.floor(RADIUS * SCALE).astype(int)
INDEX = [np.where(BINS == ring) for ring in range(143)]


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def fields(image):
    """Radial contrast field, exactly as heliades.lab_math.fields defines it."""
    image = np.asarray(image)
    if image.shape != (SIZE, SIZE) or not np.isfinite(image).all():
        raise ValueError("require finite 300 x 300 image")
    median = np.median(image[DISK])
    if median <= 0:
        raise ValueError("invalid disk")
    intensity = image.astype(float) / median
    profile = np.array([np.median(intensity[pixels]) for pixels in INDEX])
    if profile.min() <= 0:
        raise ValueError("invalid radial profile")
    return intensity / profile[np.minimum(BINS, 142)] - 1


def candidate(z):
    """Registered observable: mean over median of the blob-scale Laplacian."""
    response = np.abs(laplace(gaussian_filter(z, CANDIDATE_SIGMA)))[DISK]
    return float(np.mean(response) / np.median(response))


def baseline(z):
    """campaign.CONTROL: std of the bandpassed contrast inside the disk."""
    band = gaussian_filter(z, CONTROL_SCALES[0]) - gaussian_filter(z, CONTROL_SCALES[1])
    return float(np.std(band[DISK]))


def score(left, right):
    """Monthly aligned concordance over within-month date pairs, ties half."""
    left = np.asarray(left, dtype=float)
    right = np.asarray(right, dtype=float)
    if left.shape != right.shape or left.ndim != 1 or left.size < 2:
        raise ValueError("need two parallel vectors of at least two dates")
    if not (np.isfinite(left).all() and np.isfinite(right).all()):
        raise ValueError("nonfinite measurements")
    products = [
        np.sign(left[i] - left[j]) * np.sign(right[i] - right[j])
        for i, j in combinations(range(left.size), 2)
    ]
    wins = sum(product > 0 for product in products)
    losses = sum(product < 0 for product in products)
    ties = len(products) - wins - losses
    return float((wins + 0.5 * ties) / len(products))


def monthly_rows(dates, images):
    """Per-month candidate/control concordance, matching measurements.py."""
    grouped = defaultdict(list)
    for index, day in enumerate(dates):
        grouped[str(day)[:6]].append(index)
    rows = {}
    for month in sorted(grouped):
        indexes = grouped[month]
        if len(indexes) < 2:
            continue
        candidate_values, baseline_values = [], []
        for index in indexes:
            first, second = images[index]
            aligned_a = fields(first)
            aligned_b = fields(second)
            blurred_b = fields(gaussian_filter(second, BLUR_SIGMA))
            candidate_values.append(
                [candidate(aligned_a), candidate(aligned_b), candidate(blurred_b)]
            )
            baseline_values.append(
                [baseline(aligned_a), baseline(aligned_b), baseline(blurred_b)]
            )
        candidate_values = np.asarray(candidate_values)
        baseline_values = np.asarray(baseline_values)
        aligned = [
            score(candidate_values[:, 0], candidate_values[:, 1]),
            score(baseline_values[:, 0], baseline_values[:, 1]),
        ]
        blurred = [
            score(candidate_values[:, 0], candidate_values[:, 2]),
            score(baseline_values[:, 0], baseline_values[:, 2]),
        ]
        rows[month] = {
            "dates": [str(dates[i]) for i in indexes],
            "aligned": aligned,
            "blurred": blurred,
            "effect": aligned[0] - aligned[1],
        }
    return rows


def summarize(effects):
    """One-sided exact sign test over month effects, matching the main result."""
    effects = [float(value) for value in effects]
    wins = sum(value > TIE_TOLERANCE for value in effects)
    losses = sum(value < -TIE_TOLERANCE for value in effects)
    non_tied = wins + losses
    probability = None
    if non_tied:
        probability = float(
            sum(math.comb(non_tied, k) for k in range(wins, non_tied + 1))
            / 2**non_tied
        )
    if non_tied < MIN_GROUPS:
        status = "insufficient_data"
    else:
        status = "criterion_met" if probability <= ALPHA else "criterion_not_met"
    return {
        "groups": len(effects),
        "wins": wins,
        "losses": losses,
        "ties": len(effects) - non_tied,
        "mean_effect": mean(effects) if effects else None,
        "p_one_sided": probability,
        "status": status,
    }


def sensitivity(rows):
    fields = ("aligned", "blurred")
    return {
        field: {
            method: mean(row[field][index] for row in rows.values())
            for index, method in enumerate(("candidate", "baseline"))
        }
        for field in fields
    }


def _close(got, want, label, differences):
    if want is None or got is None:
        if want is None and got is None:
            return
        raise ValueError(f"{label}: present in only one result")
    got = np.asarray(got, dtype=float)
    want = np.asarray(want, dtype=float)
    if got.shape != want.shape:
        raise ValueError(f"{label}: shape differs from the primary result")
    if got.size:
        gap = float(np.max(np.abs(got - want)))
        if not np.isfinite(gap):
            raise ValueError(f"{label}: nonfinite comparison")
        differences.append(gap)
        if gap > TIE_TOLERANCE:
            raise ValueError(f"{label}: differs from the primary result by {gap}")


def _contract(report):
    """Reject a report that does not describe the locked Phase 6 protocol."""
    if report.get("plan_sha256") != PLAN_SHA256:
        raise ValueError("report was not scored under the locked plan")
    protocol = report.get("protocol") or {}
    payload = {key: value for key, value in protocol.items() if key != "digest"}
    if not payload or digest(payload) != protocol.get("digest"):
        raise ValueError("protocol digest does not match its own contents")
    plan = protocol.get("plan") or {}
    formula = (plan.get("parameters") or {}).get("formula")
    if plan.get("study") != "cross_site" or formula != CANDIDATE_FORMULA:
        raise ValueError("report does not describe the locked candidate formula")
    rule = report.get("rule") or {}
    expected = {
        "baseline": CONTROL,
        "minimum_non_tied_groups": MIN_GROUPS,
        "one_sided_alpha": ALPHA,
        "tie_tolerance": TIE_TOLERANCE,
    }
    for key, value in expected.items():
        if rule.get(key) != value:
            raise ValueError(f"report rule differs at {key}")


def _compare(rows, report):
    differences = []
    expected = report.get("measurements")
    if not isinstance(expected, dict):
        raise ValueError("report has no monthly measurements")
    if set(rows) != set(expected):
        raise ValueError("month sets differ from the primary result")
    for month in sorted(rows):
        row, saved = rows[month], expected[month]
        if row["dates"] != saved.get("dates"):
            raise ValueError(f"{month}: dates differ from the primary result")
        for field in ("aligned", "blurred", "effect"):
            _close(row[field], saved.get(field), f"{month} {field}", differences)
    summary = summarize(row["effect"] for row in rows.values())
    for key in ("groups", "wins", "losses", "ties", "status"):
        if summary[key] != report.get(key):
            raise ValueError(f"{key}: differs from the primary result")
    _close(summary["mean_effect"], report.get("mean_effect"), "mean_effect", differences)
    _close(summary["p_one_sided"], report.get("p_one_sided"), "p_one_sided", differences)
    sensitivity_rows = sensitivity(rows)
    saved_sensitivity = report.get("sensitivity")
    if not isinstance(saved_sensitivity, dict):
        raise ValueError("report has no sensitivity")
    for field in ("aligned", "blurred"):
        for method in ("candidate", "baseline"):
            _close(
                sensitivity_rows[field][method],
                (saved_sensitivity.get(field) or {}).get(method),
                f"{field} {method}",
                differences,
            )
    return summary, sensitivity_rows, max(differences, default=0.0)


def verify(development, confirmation, report):
    """Recompute the primary result and return a verified summary."""
    if not isinstance(report, dict):
        report = json.loads(Path(report).read_text(encoding="utf-8"))
    _contract(report)
    for split, path in (("development", development), ("confirmation", confirmation)):
        actual = sha256(path)
        claimed = ((report.get("packet") or {}).get(split) or {}).get("sha256")
        if claimed is not None and claimed != actual:
            raise ValueError(f"{split} packet SHA-256 differs from the report")
        if split == "confirmation" and report.get("confirmation_sha256") not in (
            None,
            actual,
        ):
            raise ValueError("confirmation SHA-256 differs from the report")
    with np.load(Path(confirmation), allow_pickle=False) as bundle:
        dates = [str(day) for day in bundle["dates"]]
        images = np.array(bundle["images"])
    rows = monthly_rows(dates, images)
    summary, sensitivity_rows, differences = _compare(rows, report)
    return {
        "verified": True,
        "months": sorted(rows),
        "max_abs_difference": differences,
        **summary,
        "sensitivity": sensitivity_rows,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", type=Path, required=True, help="development NPZ")
    parser.add_argument("--confirmation", type=Path, required=True, help="confirmation NPZ")
    parser.add_argument(
        "--report", "--out", dest="report", type=Path, required=True, help="primary OUT.json"
    )
    args = parser.parse_args(argv)
    result = verify(args.development, args.confirmation, args.report)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
