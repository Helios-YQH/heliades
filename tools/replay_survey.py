"""Re-measure pinned FITS and replay four published protocols without a model key."""

import argparse
import csv
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from heliades.data import sha256, write_json
from heliades.survey import cohort, digest, evaluate_protocol, measure

from .gong_cohort import BASE, extract
from .gong_followup import diagnose
from .kso_pairs import LINK, download, evaluate, read

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "survey"


def gong(row, cache):
    day, url = row["date"], row["url"]
    if not url:
        return {"date": day, "status": "outside_window"}
    if not url.startswith(BASE + "/"):
        raise ValueError("unexpected GONG origin")
    path = cache / Path(url).name
    if not path.exists():
        payload = read(url)
        temp = path.with_suffix(".part")
        temp.write_bytes(payload)
        temp.replace(path)
    if sha256(path) != row["sha256"]:
        raise ValueError(f"raw hash mismatch {path.name}")
    return dict(date=day, status="ok", url=url, sha256=row["sha256"], **extract(path))


def replay(folder, cache, posthoc=False):
    folder.mkdir(parents=True, exist_ok=False)
    splits = defaultdict(list)
    with (CONFIG / "archive.tsv").open() as stream:
        for r in csv.DictReader(stream, delimiter="\t"):
            splits[r["split"]].append(r)
    raw = cache / "cohort" / "fits"
    raw.mkdir(parents=True, exist_ok=True)
    frames, paths, batches = [], [], []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for year, group in enumerate(("exploration", "confirmation", "prospective"), 2023):
            rows = list(pool.map(lambda row: gong(row, raw), splits[group]))
            frames.extend(
                (r["date"], raw / Path(r["url"]).name) for r in rows if r["status"] == "ok"
            )
            path = folder / f"{group}.json"
            path.write_text(json.dumps(rows, indent=2, allow_nan=False))
            paths.append(path)
            batches.append(cohort(path, year))
    report = {"scope": "replay_only", "gong": {}}
    for name in ("real-fixed", "prospective-fixed", "prospective-coding", "prospective-research"):
        protocol = CONFIG / f"{name}.json"
        p = json.loads(protocol.read_text())
        i = p.get("confirmation_year", 2024) - 2023
        signature = sha256(paths[0]) if i == 1 else digest([sha256(f) for f in paths[:i]])
        expected = measure([day for batch in batches[:i] for day in batch], p["x"], p["y"])
        if signature != p["exploration_sha256"] or expected != p["training_counts"]:
            raise ValueError("training cohort does not reproduce")
        report["gong"][name] = evaluate_protocol(paths[i], p, sha256(protocol))
    if posthoc:
        report["diagnostics"] = {name: diagnose(frames, name) for name in ("threshold", "radius")}
    development = None
    for name in ("kso", "kso-later"):
        slots = []
        for row in splits[name]:
            if row["url"] and not LINK.fullmatch(row["url"]):
                raise ValueError("unexpected KSO file")
            slots.append(
                {
                    "day": row["date"],
                    "minute": int(row["minute"]),
                    "band": row["band"],
                    "url": row["url"] or None,
                    "sha256": row["sha256"] or None,
                }
            )
        target = folder / name
        target.mkdir()
        write_json(target / "slots.json", slots)
        records = download(target, holdout=development is not None, cache=cache / name)
        report[name] = evaluate(records, development)
        development = records
    write_json(folder / "report.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--cache", type=Path, default=Path("data"))
    parser.add_argument("--posthoc", action="store_true")
    args = parser.parse_args()
    replay(args.out, args.cache, args.posthoc)
    print(args.out / "report.json")
