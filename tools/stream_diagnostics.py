"""Score what the reviewer actually challenged. Never replace its logged decisions."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean

from heliades.campaign import REFERENCE
from heliades.data import write_json
from heliades.lab_stats import simpler_control
from heliades.measurements import MonthlyImages
from heliades.stream_agent import TESTS, diagnostic, summarize

from .lab_checks import fingerprint
from .lab_evaluate import CFG, packet


def meaningful_tests(code):
    """Avoid literal self-comparisons. Other algebraic identities may remain."""
    return [t for t in TESTS if t != "simple" or simpler_control(code) != code]


def analyze(adapter, rows):
    scored = []
    for row in rows:
        if "score" not in row:
            continue
        key = row["id"]
        code = REFERENCE[key]
        batch = adapter.read(row["month"])
        original = adapter.measure(batch, code)
        variants = {t: diagnostic(adapter, batch, code, t, original) for t in TESTS}
        if (
            row["source"] != batch["source"]
            or original["score"] != row["score"]
            or variants[row["test"]] != row["diagnostic"]
        ):
            raise ValueError("review result does not reproduce")
        scored.append(
            {
                "month": row["month"],
                "id": key,
                "score": original["score"],
                "test": row["test"],
                "action": row["action"],
                "variants": variants,
                "identical_formula": row["test"] not in meaningful_tests(code),
                "fixed": adapter.evaluate(batch, REFERENCE["band"])["score"],
            }
        )
    if not scored:
        raise ValueError("nothing scored")
    return {
        "summary": summarize(rows),
        "constant_above_hits": sum(r["score"] > 0.5 for r in scored),
        "same_formula": sum(r["identical_formula"] for r in scored),
        "unused": sorted(set(REFERENCE) - {r["id"] for r in scored}),
        "mean_selected": mean(r["score"] for r in scored),
        "mean_fixed": mean(r["fixed"] for r in scored),
        "alternatives": {
            t: dict(
                Counter(
                    "lower"
                    if r["variants"][t] < r["score"]
                    else "higher"
                    if r["variants"][t] > r["score"]
                    else "same"
                    for r in scored
                )
            )
            for t in TESTS
        },
        "months": scored,
    }


def audit(packet_path, report_path):
    data = packet(packet_path, "external")
    src = fingerprint(data)
    if src != json.loads((CFG / "lab/checks.json").read_text())["packets"]["external"]:
        raise ValueError("wrong development packet")
    return analyze(MonthlyImages(data, src), json.loads(report_path.read_text())["months"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path)
    p.add_argument("report", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    results = audit(args.packet, args.report)
    write_json(args.out, results)
    print({k: v for k, v in results.items() if k != "months"})
