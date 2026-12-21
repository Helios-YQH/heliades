"""Derive band-level accuracy report and directional comparisons from frozen observations."""
import json
from pathlib import Path


def solution():
    records = json.loads(Path(__file__).with_name("observations.json").read_text())
    groups = {}
    for domain in ("GSM-Q", "Logic-Q", "Planning-Q"):
        for band in ("low", "high"):
            rows = [r for r in records if r.get("domain") == domain and r.get("band") == band]
            n = len(rows)
            c = sum(1 for r in rows if r.get("correct") is True)
            groups[f"{domain}/{band}"] = {
                "n": n,
                "correct": c,
                "accuracy": c / n if n else 0.0,
            }

    comparisons = {}
    for domain in ("GSM-Q", "Logic-Q", "Planning-Q"):
        a = groups[f"{domain}/high"]["accuracy"]
        b = groups[f"{domain}/low"]["accuracy"]
        comparisons[domain] = "higher" if a > b else "lower" if a < b else "equal"

    unsuccessful = sum(1 for r in records if r.get("status") != "ok")
    parts = [
        f"{d}: high {groups[d + '/high']['accuracy']:.3f} vs low {groups[d + '/low']['accuracy']:.3f} ({comparisons[d]})"
        for d in ("GSM-Q", "Logic-Q", "Planning-Q")
    ]
    conclusion = (
        "Across the 300 frozen DeepSeek Flash observations (one model, convenience sample, no external data), "
        "high-vs-low band accuracy comparison is " + "; ".join(parts) + ". "
        f"{unsuccessful} unsuccessful records (status not 'ok', e.g. not_offered) were counted as incorrect; "
        "these counts are diagnostic evidence only and small per-band sample sizes leave substantial uncertainty."
    )
    return {"groups": groups, "comparisons": comparisons, "conclusion": conclusion}
