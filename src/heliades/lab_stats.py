"""Monthly concordance of image-derived scalars across sites, with exact conditional null."""

from collections import Counter, defaultdict
from itertools import combinations, permutations

import numpy as np
from scipy.ndimage import gaussian_filter

from .lab_math import compile_formula, fields


def concordance(dates, values):
    """Pooled within-month day pairs. A tie at either site earns half credit."""
    values = np.asarray(values, dtype=float)
    if (
        values.shape != (len(dates), 2)
        or not np.isfinite(values).all()
        or len(set(dates)) != len(dates)
    ):
        raise ValueError("invalid date pairs")
    grouped = defaultdict(list)
    for day, pair in zip(dates, values):
        grouped[str(day)[:6]].append(pair)
    null = Counter({0: 1})
    wins = losses = ties = 0
    months = {}
    for month, pairs in sorted(grouped.items()):
        if len(pairs) < 2:
            continue
        if len(pairs) > 4:
            raise ValueError("at most four dates per month")
        a, b = np.array(pairs).T
        indices = list(combinations(range(len(a)), 2))

        def signs(other, a=a, indices=indices):
            return [int(np.sign(a[i] - a[j]) * np.sign(other[i] - other[j])) for i, j in indices]

        observed = signs(b)
        wins += observed.count(1)
        losses += observed.count(-1)
        ties += observed.count(0)
        months[month] = [observed.count(1), observed.count(-1), observed.count(0)]
        block = Counter(sum(signs(order)) for order in permutations(b))
        updated = Counter()
        for total, weight in null.items():
            for score, n in block.items():
                updated[total + score] += n * weight
        null = updated
    n = wins + losses + ties
    if n == 0:
        raise ValueError("no within-month comparisons")
    return {
        "score": (wins + 0.5 * ties) / n,
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "months": months,
        "p": sum(count for v, count in null.items() if v >= wins - losses) / sum(null.values()),
    }


def month_mean(r):
    return float(np.mean([(w + 0.5 * t) / (w + l + t) for w, l, t in r["months"].values()]))


def experiment(images, dates):
    base = [(fields(a), fields(b)) for a, b in images]
    blurred = [fields(gaussian_filter(b, 1.25)) for _, b in images]

    def run(code):
        calc = compile_formula(code)
        pairs = np.asarray([(calc(a), calc(b)) for a, b in base])
        stressed = np.stack([pairs[:, 0], [calc(b) for b in blurred]], axis=1)
        original = concordance(dates, pairs)
        after = concordance(dates, stressed)
        return {
            "aligned": original,
            "blur": after,
            "macro": month_mean(original),
            "constant": bool(np.any(np.ptp(pairs, axis=0) == 0)),
            "values": pairs.tolist(),
        }

    return run


def compact(result):
    a = result["aligned"]
    return {
        "concordance": round(a["score"], 4),
        "blur": round(result["blur"]["score"], 4),
        "monthly_mean": round(result["macro"], 4),
        "wins_losses_ties": [a["wins"], a["losses"], a["ties"]],
        "constant": result["constant"],
    }


def simpler_control(code):
    """Match the smoothing scales in a script but remove object/area selection."""
    import ast

    scales = set()
    for expr in ast.walk(ast.parse(code)):
        if (
            isinstance(expr, ast.Call)
            and isinstance(expr.func, ast.Name)
            and expr.func.id == "gauss"
            and len(expr.args) == 2
            and isinstance(expr.args[0], ast.Name)
            and expr.args[0].id == "z"
            and isinstance(expr.args[1], ast.Constant)
            and type(expr.args[1].value) in (int, float)
            and 0.25 <= expr.args[1].value <= 15
        ):
            scales.add(float(expr.args[1].value))
    if not scales:
        return "result=std(z[disk])"
    smoothed = f"gauss(z,{min(scales)})"
    if len(scales) > 1:
        smoothed = f"({smoothed}-gauss(z,{max(scales)}))"
    return f"result=std({smoothed}[disk])"


def challenge(code, metrics, run):
    control = simpler_control(code)
    scores = compact(run(control))

    def worst(record):
        return min(record["concordance"], record["blur"])

    return {
        "control": control,
        "original": scores["concordance"],
        "blur": scores["blur"],
        "control_matches_or_exceeds_minimum": not scores["constant"]
        and worst(scores) >= worst(metrics),
        "scope": "development only, descriptive, no object labels",
    }
