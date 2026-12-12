"""Post-hoc monitoring exercise with shared date permutations and synthetic reversals."""

import argparse
import itertools
from pathlib import Path

import numpy as np

from heliades.campaign import MONTHS, REFERENCE
from heliades.data import write_json
from heliades.evidence import BET, Monitor
from heliades.measurements import MonthlyImages
from heliades.survey import digest

from .lab_checks import fingerprint
from .lab_evaluate import CFG, packet
from .reproduce_campaign import load


def permutation_scores(values):
    # One permutation of station B for all methods, preserving between-method dependence.
    x = np.asarray(values, dtype=float)
    if (
        x.ndim != 3
        or not 2 <= x.shape[1] <= 4
        or x.shape[2] != 2
        or not np.isfinite(x).all()
    ):
        raise ValueError("unexpected matrix")
    i, j = np.triu_indices(x.shape[1], 1)
    ref = np.sign(x[:, i, 0] - x[:, j, 0])
    result = []
    for perm in itertools.permutations(range(x.shape[1])):
        y = x[:, perm, 1]
        result.append((1 + (ref * np.sign(y[:, i] - y[:, j])).mean(axis=1)) / 2)
    return np.array(result)


def run(path, out):
    data = packet(path, "external")
    source = fingerprint(data)
    if source != load(CFG / "lab/checks.json")["packets"]["external"]:
        raise ValueError("development only")
    adapter = MonthlyImages(data, source)
    screen = Monitor(out / "screen.sqlite", REFERENCE, source)
    keys = screen.methods
    rng = np.random.default_rng(1212)
    draws = 10000
    capital = np.ones((draws, len(keys)))
    alerted = np.zeros(draws, dtype=bool)
    uncorrected = np.zeros(draws, dtype=bool)
    for month in MONTHS:
        batch = adapter.read(month)
        scores = dict.fromkeys(keys)
        if len(batch["ids"]) >= 2:
            rows = [adapter.evaluate(batch, REFERENCE[k]) for k in keys]
            scores = {k: r["score"] for k, r in zip(keys, rows)}
            perm = permutation_scores(np.array([r["values"] for r in rows])[:, :, :2])
            np.testing.assert_allclose(perm[0], list(scores.values()))
            np.testing.assert_allclose(perm.mean(axis=0), 0.5)
            null = perm[rng.integers(len(perm), size=draws)]
            capital *= 1 + BET * (2 * null - 1)
            uncorrected |= (capital >= 20).any(axis=1)
            alerted |= (capital >= screen.boundary).any(axis=1)
        screen.observe(month, scores, batch["source"])
    if set(screen.entries) != set(MONTHS):
        raise ValueError("unexpected months")
    # Replay the entire historical prefix into an isolated branch, then inject zero scores.
    branch = Monitor(
        out / "synthetic.sqlite", REFERENCE, digest([source, "synthetic-zero"])
    )
    for m, row in screen.entries.items():
        branch.observe(m, row["scores"], row["input"])
    active = [k for k in keys if screen.states[k].active]
    delays = {}
    for i in range(1, 25):
        m = f"{2026 + (i - 1) // 12}{1 + (i - 1) % 12:02}"
        acts = branch.observe(m, dict.fromkeys(keys, 0.0), "synthetic-zero")
        for key in active:
            if acts[key] == "withdraw":
                delays[key] = i
    results = {
        "scope": "development only",
        "source": source,
        "seal": screen.last,
        "boundary": screen.boundary,
        "bet": BET,
        "topics": keys,
        "active": active,
        "changes": [
            [m, k, a]
            for m, r in screen.entries.items()
            for k, a in r["actions"].items()
            if a not in ("monitor", "missing")
        ],
        "scored": sum(s.observations for s in screen.states.values()),
        "permutations": draws,
        "without_family_adjustment": int(uncorrected.sum()),
        "any_false_alert": int(alerted.sum()),
        "synthetic_zeros_to_withdraw": delays,
        "still_active_after_24": sorted(set(active) - set(delays)),
    }
    write_json(out / "screen.json", results)
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    print(run(args.packet, args.out))
