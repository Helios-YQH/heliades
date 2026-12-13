"""Fixed 2024 KSO transfer. Stage and pin both timelines before measuring pixels."""
import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean

from scipy.stats import binomtest

from .kso_pairs import BANDS, LINK, acquire, evaluate, fits, read, select, sha256, write_json


def stage(root, month):
    folder = root / "kso"
    folder.mkdir(exist_ok=True, parents=True)
    days = range(17, 29) if month == 6 else range(1, 32)
    queries = [(f"2024-{month:02}-{d:02}", band) for d in days for band in BANDS]
    plan = root / f"{month}.json"

    def pin(slot):
        if not slot["url"]:
            return slot
        if not LINK.fullmatch(slot["url"]):
            raise ValueError("unexpected archive URL")
        path = folder / Path(slot["url"]).name
        if not path.exists():
            payload = read(slot["url"])
            if not payload.startswith(b"\x1f\x8b"):
                raise ValueError("invalid gzip")
            tmp = path.with_suffix(".part")
            tmp.write_bytes(payload)
            tmp.replace(path)
        return dict(slot, sha256=sha256(path), utc=fits.getheader(path)["DATE-OBS"])

    with ThreadPoolExecutor(4) as pool:
        if not plan.exists():
            write_json(plan, [s for batch in pool.map(select, queries) for s in batch])
        slots = json.loads(plan.read_text())
        if [(s["day"], s["band"], s["minute"]) for s in slots] != [
                (day, band, m) for day, band in queries for m in range(10)]:
            raise ValueError("calendar changed")
        rows = list(pool.map(pin, slots))
    lock = root / f"timeline-{month}.json"
    if lock.exists() and rows != json.loads(lock.read_text()):
        raise ValueError("timeline changed")
    write_json(lock, rows)
    return rows


def compare(errors):
    contrasts = {}
    for arm in ("ha", "wl", "lagged", "persistence"):
        diff = {d: row[arm] - row["both"] for d, row in errors.items()}
        wins = sum(v > 0 for v in diff.values())
        n = sum(v != 0 for v in diff.values())
        p = binomtest(wins, n, alternative="greater").pvalue if n else None
        loo = [mean(v for d, v in diff.items() if d != drop) for drop in diff] if len(diff) > 1 else []
        contrasts[arm] = dict(wins=wins, n=n, p=p, losses=[d for d, v in diff.items() if v < 0],
                              leave_one_out=[min(loo), max(loo)] if loo else [],
                              passed=bool(n >= 12 and p <= .05 and mean(diff.values()) > 0))
    return dict(contrasts=contrasts, supported=all(c["passed"] for c in contrasts.values()))


def run(root):
    train, test = stage(root, 6), stage(root, 7)
    cfg = Path("configs/survey")
    with (cfg / "archive.tsv").open() as f:
        june = {Path(r["url"]).name: r["sha256"] for r in csv.DictReader(f, delimiter="\t")
                if r["split"].startswith("kso") and r["url"]}
    july = json.loads((cfg / "july-pins.json").read_text())
    for rows, expected in ((train, june), (test, july)):
        if {Path(s["url"]).name: s["sha256"] for s in rows if s["url"]} != expected:
            raise ValueError("archive differs from the registered replay")
    if sum(bool(s["url"]) for s in train) != 91:
        raise ValueError("unexpected training coverage")
    def measure(rows):
        return [acquire(root / "kso", s) for s in rows]
    report = evaluate(measure(test), measure(train))
    write_json(root / "july.json", {**report, **compare(report["mae"])})


if __name__ == "__main__":
    run(Path(sys.argv[1]))
