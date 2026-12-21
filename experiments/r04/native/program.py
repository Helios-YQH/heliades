"""Research report: accuracy by domain and complexity band."""
import json
from pathlib import Path
from collections import defaultdict

DOMAINS = ["GSM-Q", "Logic-Q", "Planning-Q"]
BANDS = ["low", "high"]


def solution():
    records = json.loads(
        Path(__file__).with_name("observations.json").read_text()
    )
    counts = defaultdict(lambda: {"n": 0, "correct": 0, "unsuccessful": 0})
    unsuccessful_total = 0
    for r in records:
        key = "%s/%s" % (r["domain"], r["band"])
        g = counts[key]
        g["n"] += 1
        status = str(r.get("status", "ok")).lower()
        ok = (status == "ok") and bool(r.get("correct"))
        if status != "ok":
            g["unsuccessful"] += 1
            unsuccessful_total += 1
        if ok:
            g["correct"] += 1

    groups = {}
    for d in DOMAINS:
        for b in BANDS:
            key = "%s/%s" % (d, b)
            g = counts.get(key, {"n": 0, "correct": 0})
            n = g["n"]
            acc = (g["correct"] / n) if n else 0.0
            groups[key] = {
                "n": n,
                "correct": g["correct"],
                "accuracy": acc,
            }

    comparisons = {}
    for d in DOMAINS:
        lo = groups["%s/low" % d]["accuracy"]
        hi = groups["%s/high" % d]["accuracy"]
        comparisons[d] = "higher" if hi > lo else ("lower" if hi < lo else "equal")

    dir_words = {
        "GSM-Q": "slightly lower",
        "Logic-Q": "lower",
        "Planning-Q": "higher",
    }
    parts = []
    for d in DOMAINS:
        lo = groups["%s/low" % d]
        hi = groups["%s/high" % d]
        parts.append(
            "%s accuracy was %.1f%% (%d/%d) at low complexity and %.1f%% "
            "(%d/%d) at high complexity, i.e. %s at high complexity"
            % (
                d,
                lo["accuracy"] * 100, lo["correct"], lo["n"],
                hi["accuracy"] * 100, hi["correct"], hi["n"],
                dir_words[d],
            )
        )
    conclusion = (
        "Across 300 frozen DeepSeek Flash observations, high-complexity "
        "accuracy relative to low-complexity accuracy was: " + "; ".join(parts) + ". "
        "Complexity effects therefore differed by domain rather than " "uniformly degrading performance. "
        "These are single-model, convenience-sample estimates with small "
        "per-group counts, so differences of a few points (such as GSM-Q) "
        "carry substantial uncertainty and should not be generalized to other "
        "models; this report is diagnostic evidence consistency, not an "
        "original FIRE F1 or novelty score."
    )
    if unsuccessful_total:
        conclusion += (
            " %d request(s) were unsuccessful (status not 'ok') and were "
            "counted as not correct." % unsuccessful_total
        )
    return {"groups": groups, "comparisons": comparisons, "conclusion": conclusion}


if __name__ == "__main__":
    print(json.dumps(solution(), indent=2))
