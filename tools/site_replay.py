"""Repackage two-band reference data as a read-only simulated station feed."""

import argparse
import csv
from datetime import UTC, datetime
from pathlib import Path

from heliades.data import write_json
from heliades.site import ingest

from .kso_pairs import download
from .replay_survey import CONFIG


def acquire(root):
    with (CONFIG / "archive.tsv").open() as handle:
        rows = [r for r in csv.DictReader(handle, delimiter="\t") if r["split"].startswith("kso")]
    records = []
    for test in (False, True):
        folder = root / ("test" if test else "dev")
        folder.mkdir(parents=True, exist_ok=True)
        slots = [
            {
                "day": r["date"],
                "minute": int(r["minute"]),
                "band": r["band"],
                "url": r["url"] or None,
                "sha256": r["sha256"],
            }
            for r in rows
            if (r["date"] >= "2024-06-21") == test
        ]
        write_json(folder / "slots.json", slots)
        records.extend(download(folder, test, root / "raw"))
    write_json(root / "frames.json", records)
    return records


def convert(records):
    slots = {}
    for r in records:
        minute = f"{r['day']}T08:{r['minute']:02}:00+00:00"
        obs = slots.setdefault(minute, {})
        if r["band"] in obs:
            raise ValueError("duplicate slot")
        if r["status"] == "ok":
            stamp = datetime.fromisoformat(r["utc"])
            if stamp.tzinfo is None:
                # extract() already verified TIMESYS=UTC in the FITS header.
                stamp = stamp.replace(tzinfo=UTC)
            obs[r["band"]] = {
                "utc": stamp.isoformat(),
                **{k: r[k] for k in ("gradient", "exposure_s", "sha256")},
            }
        elif r["status"] == "no_frame":
            obs[r["band"]] = None
        else:
            raise ValueError("unresolved exposure")
    return [{"minute": m, "observations": s} for m, s in sorted(slots.items())]


def run(root):
    slots = convert(acquire(root))
    write_json(root / "minutes.json", slots)
    journal = root / "site.sqlite"
    ingest(journal, "KSO", slots[:113])
    result = ingest(journal, "KSO", slots)
    write_json(root / "summary.json", result)
    print({k: v for k, v in result.items() if k != "review"})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    args = p.parse_args()
    run(args.root)
