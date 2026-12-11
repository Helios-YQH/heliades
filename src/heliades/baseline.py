"""Bundled baseline. Average frames per region before comparing slopes."""

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

from .data import load_features, write_json


def _slope(x, y):
    if len(x) != len(y) or len(x) < 2 or min(x) == max(x):
        raise ValueError("slope needs at least two distinct predictor values")
    return statistics.linear_regression(x, y).slope


def _residuals(x, y):
    slope = _slope(x, y)
    mean_x, mean_y = statistics.mean(x), statistics.mean(y)
    return [yi - mean_y - slope * (xi - mean_x) for xi, yi in zip(x, y)]


def analyze(rows):
    groups = defaultdict(list)
    for group_id, _, morphology, quality, activity in rows:
        groups[group_id].append((morphology, quality, activity))
    if len(groups) < 4:
        raise ValueError("baseline requires at least four independent groups")
    means = [tuple(map(statistics.mean, zip(*groups[key]))) for key in sorted(groups)]
    morphology, quality, activity = zip(*means)
    residual_morphology = _residuals(quality, morphology)
    residual_activity = _residuals(quality, activity)
    variance = statistics.pvariance(residual_morphology)
    if variance <= 1e-12 * statistics.pvariance(morphology):
        raise ValueError("morphology and quality are collinear")
    return {
        "n_frames": len(rows), "n_groups": len(means),
        "marginal_slope": _slope(morphology, activity),
        "quality_adjusted_slope": _slope(residual_morphology, residual_activity),
    }, means


def figure(points):
    x, _, y = zip(*points)

    def scale(value, values, offset, span):
        width = max(values) - min(values)
        return offset + span * (value - min(values)) / width if width else offset + span / 2

    marks = "\n".join(
        f'<circle cx="{scale(xi, x, 70, 520):.2f}" cy="{scale(yi, y, 325, -270):.2f}" '
        'r="3" fill="#176b87" opacity="0.7"/>'
        for xi, _, yi in points
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="650" height="390" viewBox="0 0 650 390">
<rect width="650" height="390" fill="white"/>
<g fill="#162630" font-family="sans-serif">
<text x="325" y="30" text-anchor="middle" font-size="18">Synthetic region means</text>
<text x="330" y="372" text-anchor="middle">Morphology proxy</text>
<text transform="translate(26,195) rotate(-90)" text-anchor="middle">Activity proxy</text>
<text x="70" y="345" text-anchor="middle">{min(x):.2f}</text>
<text x="590" y="345" text-anchor="middle">{max(x):.2f}</text>
<text x="64" y="325" text-anchor="end">{min(y):.2f}</text>
<text x="64" y="60" text-anchor="end">{max(y):.2f}</text>
</g>
<path d="M70 55V325H590" stroke="#41545f" fill="none"/>
{marks}
</svg>
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("table", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    metrics, points = analyze(load_features(args.table))
    write_json(args.output / "metrics.json", metrics)
    (args.output / "scatter.svg").write_text(figure(points), encoding="utf-8")
    print(json.dumps(metrics, sort_keys=True))


if __name__ == "__main__":
    main()
