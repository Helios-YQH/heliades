"""Score a locked program per track on a previously unused station pair and period."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean

from heliades.campaign import AREA, CONTROL, DESIGN, MONTHS
from heliades.data import write_json
from heliades.investigator import VERSION
from heliades.measurements import MonthlyImages
from heliades.survey import digest

from .campaign import TRACKS
from .cv_archive import HOLDOUT
from .lab_audit import annual
from .lab_checks import fingerprint
from .lab_evaluate import CFG, packet
from .lab_followup import paired


def verify_lock(folder):
    lock = json.loads((folder / "lock.json").read_text())
    expected = json.loads((CFG / "lab/checks.json").read_text())["packets"]["external"]
    if (
        lock["design"] != digest(DESIGN)
        or lock["policy"] != VERSION
        or lock["source"] != expected
        or set(lock["arms"]) != {f"{a}-{r}" for a, r in TRACKS}
    ):
        raise ValueError("incompatible transfer protocol")
    for key, arm in lock["arms"].items():
        record = json.loads((folder / (key + ".json")).read_text())
        if digest(record) != arm["digest"] or record["lock"]["body"] != arm["selection"]:
            raise ValueError("selection drift")
    return lock


def score(adapter, months, code):
    rows = {}
    for month in months:
        batch = adapter.read(month)
        if len(batch["ids"]) < 2:
            continue
        try:
            if code is None:
                raise ValueError("no nomination")
            r = adapter.evaluate(batch, code)
            rows[month] = {k: v for k, v in r.items() if k != "values"}
        except ValueError as e:
            rows[month] = {"score": 0, "blur": 0, "error": str(e)[:120]}
    if not rows:
        raise ValueError("no informative months")
    return {
        "monthly": rows,
        "n_months": len(rows),
        "failed": sum("error" in r for r in rows.values()),
        **{k: mean(r[k] for r in rows.values()) for k in ("score", "blur")},
    }


def compare_controls(band, area):
    def counts(r):
        if r["failed"]:
            raise ValueError("primary control failed")
        return {m: [v["wins"], v["losses"], v["ties"]] for m, v in r["monthly"].items()}

    a, b = counts(band), counts(area)
    return {**paired(a, b), "band_by_year": annual(a), "area_by_year": annual(b)}


def evaluate(folder, path):
    lock = verify_lock(folder)
    data = packet(path, "holdout")
    source = fingerprint(data)
    adapter = MonthlyImages(data, source)
    months = sorted({d[:6] for d in HOLDOUT})
    if set(months) & set(MONTHS):
        raise ValueError("years overlap")
    band, area = [score(adapter, months, code) for code in (CONTROL, AREA)]
    results = {
        key: score(adapter, months, item["selection"].get("code"))
        for key, item in lock["arms"].items()
    }
    return {
        "design": lock["design"],
        "lock": digest(lock),
        "source": source,
        "dates": len(adapter.dates),
        "coverage": dict(Counter(len(adapter.read(m)["ids"]) for m in months)),
        "primary": compare_controls(band, area),
        "controls": {"band": band, "area": area},
        "tracks": results,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--frozen", type=Path, default=CFG / "campaign")
    a = p.parse_args()
    if a.out.exists():
        p.error("choose a new output file")
    result = evaluate(a.frozen, a.packet)
    write_json(a.out, result)
    print(result["primary"])
    for k, r in result["tracks"].items():
        print(k, r["score"], r["blur"], r["failed"])


if __name__ == "__main__":
    main()
