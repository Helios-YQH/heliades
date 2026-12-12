"""Counterfactual diagnostic choices on fixed topic trajectories. No intervention on later topics."""

import argparse
from collections import Counter
from pathlib import Path

from heliades.campaign import REFERENCE
from heliades.data import write_json
from heliades.review import Reviewer
from heliades.stream_agent import meaningful_tests

from .reproduce_campaign import load, verify


def replay(rows, policy):
    if policy not in ("model", "shared", "local", "cycle"):
        raise ValueError("unregistered reviewer")
    reviewer = Reviewer(transfer=policy == "shared")
    tests = Counter()
    results = []
    last = ""
    for row in rows:
        if row["month"] <= last:
            raise ValueError("need unique ordered observations")
        last = row["month"]
        topic = row["id"]
        available = meaningful_tests(REFERENCE[topic])
        if policy == "model":
            choice = row["test"]
        elif policy == "cycle":
            choice = min(available, key=lambda t: tests[t])
        else:
            choice = reviewer.pick(topic, available)
        tests[choice] += 1
        before = row["score"]
        after = row["variants"][choice]
        reviewer.observe(topic, choice, before, after)
        results.append(
            {"month": last, "id": topic, "test": choice, "delta": after - before}
        )
    return {
        "n": len(results),
        "lower": sum(r["delta"] < 0 for r in results),
        "higher": sum(r["delta"] > 0 for r in results),
        "tests": dict(tests),
        "history": results,
    }


def compare(folder):
    verify(folder)
    result = {}
    for name in ["diagnostics", "coverage-check"]:
        rows = load(folder / (name + ".json"))["months"]
        result[name] = {
            p: replay(rows, p) for p in ("model", "shared", "local", "cycle")
        }
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    result = compare(args.folder)
    write_json(args.folder / "review.json", result)
    for name, policies in result.items():
        for key, values in policies.items():
            print(name, key, {k: v for k, v in values.items() if k != "history"})
