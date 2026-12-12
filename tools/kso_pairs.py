"""KSO paired acquisition and leave-one-day-out image-quality pilot."""

import argparse
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen

import numpy as np
from astropy.io import fits

from heliades.data import sha256, write_json

SEARCH = (
    "https://cesar.kso.ac.at/database/kso_allobs_res.php?filelist=on&submit=Search"
    "&start={day}&stime=08%3A00&etime=08%3A10&type={band}&FITS=on&exp=on&qual=on&CW=on"
)
LINK = re.compile(r'https://cesar\.kso\.ac\.at/[^\s<>"]+/processed/kanz_[^\s<>"]+\.fts\.gz')
BANDS = {"ha": "halph", "wl": "bband"}


def read(url):
    for attempt in range(3):
        try:
            with urlopen(url, timeout=45) as response:
                payload = response.read(16_000_001)
                if len(payload) > 16_000_000:
                    raise ValueError("unexpected file size")
                return payload
        except (OSError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def select(day_band):
    day, band = day_band
    urls = sorted(set(LINK.findall(read(SEARCH.format(day=day, band=band)).decode())))
    slots = []
    for minute in range(10):
        prefix = f"kanz_{BANDS[band]}_fi_{day.replace('-', '')}_08{minute:02d}"
        candidates = [url for url in urls if Path(url).name.startswith(prefix)]
        url = min(candidates, key=lambda s: abs(int(s.split("_")[-1][4:6]) - 25), default=None)
        slots.append({"day": day, "band": band, "minute": minute, "url": url})
    print(day, band, len(urls), flush=True)
    return slots


def extract(path, slot):
    img, h = fits.getdata(path, header=True)
    t = datetime.fromisoformat(h["DATE-OBS"])
    if (
        h["OBS_TYPE"].lower() != BANDS[slot["band"]]
        or h["TIMESYS"] != "UTC"
        or t.date().isoformat() != slot["day"]
        or (t.hour, t.minute) != (8, slot["minute"])
        or h["FILENAME"] != path.name
        or h["SOLAR_R"] <= 0
    ):
        raise ValueError(f"inconsistent FITS header {path.name}")
    y, x = np.ogrid[: img.shape[0] - 1, : img.shape[1] - 1]
    core = (x + 1 - h["CENTER_X"]) ** 2 + (y + 1 - h["CENTER_Y"]) ** 2 <= (0.75 * h["SOLAR_R"]) ** 2
    a = img[:-1, :-1][core].astype(float)
    g = (np.abs(img[1:, :-1][core] - a).mean() + np.abs(img[:-1, 1:][core] - a).mean()) / 2
    if not a.size or np.median(a) <= 0:
        raise ValueError("invalid disk core")
    return {
        "utc": h["DATE-OBS"],
        "exposure_s": h["XPOSURE"],
        "quality": h["QUALITY"],
        "wavelength": h["WAVELNTH"],
        "gradient": float(g / np.median(a)),
    }


def acquire(folder, slot):
    if not slot["url"]:
        return {**slot, "status": "no_frame"}
    path = folder / Path(slot["url"]).name
    if not path.exists():
        payload = read(slot["url"])
        if not payload.startswith(b"\x1f\x8b"):
            raise ValueError("expected gzip FITS")
        temp = path.with_suffix(".part")
        temp.write_bytes(payload)
        temp.replace(path)
    if "sha256" in slot and sha256(path) != slot["sha256"]:
        raise ValueError("archive hash changed")
    return {**slot, "sha256": sha256(path), "status": "ok", **extract(path, slot)}


def download(folder, holdout=False, cache=None):
    cache = cache or folder
    cache.mkdir(parents=True, exist_ok=True)
    folder.mkdir(parents=True, exist_ok=True)
    plan = folder / "slots.json"
    with ThreadPoolExecutor(max_workers=4) as pool:
        if not plan.exists():
            days = range(21, 29) if holdout else range(17, 21)
            queries = [(f"2024-06-{day}", band) for day in days for band in BANDS]
            write_json(plan, [r for batch in pool.map(select, queries) for r in batch])
        slots = json.loads(plan.read_text())
        expected_days = range(21, 29) if holdout else range(17, 21)
        expected = {(f"2024-06-{d}", b, m) for d in expected_days for b in BANDS for m in range(10)}
        if (
            len(slots) != len(expected)
            or {(s["day"], s["band"], s["minute"]) for s in slots} != expected
        ):
            raise ValueError("wrong or incomplete split")
        for slot in slots:
            if slot["url"] and not LINK.fullmatch(slot["url"]):
                raise ValueError("invalid archive link")
        records = list(pool.map(lambda slot: acquire(cache, slot), slots))
        write_json(folder / "manifest.json", records)
        return records


def matched(records):
    """Exactly the same support for each model. Never carry a lag across dates."""
    active = {(r["day"], r["minute"], r["band"]): r for r in records if r["status"] == "ok"}
    if len(active) != sum(r["status"] == "ok" for r in records):
        raise ValueError("duplicate slots")
    pairs, examples = [], []
    for (d, m, band), a in sorted(active.items()):
        if band != "ha" or (d, m, "wl") not in active:
            continue
        w = active[d, m, "wl"]
        delta = (
            datetime.fromisoformat(w["utc"]) - datetime.fromisoformat(a["utc"])
        ).total_seconds()
        pairs.append({"day": d, "minute": m, "wl_minus_ha_s": delta})
        lag = active.get((d, m - 2, "wl"))
        target = active.get((d, m + 1, "ha"))
        if lag and target:
            if not lag["utc"] < min(a["utc"], w["utc"]) <= max(a["utc"], w["utc"]) < target["utc"]:
                raise ValueError("noncausal time ordering")
            examples.append(
                {
                    "day": d,
                    "minute": m,
                    "ha": a["gradient"],
                    "wl": w["gradient"],
                    "lag": lag["gradient"],
                    "target": target["gradient"],
                }
            )
    return pairs, examples


def ridge(train, test, cols):
    x, z = (np.array([[r[c] for c in cols] for r in rows]) for rows in (train, test))
    y = np.array([r["target"] for r in train])
    mean, std = x.mean(axis=0), x.std(axis=0)
    std[std == 0] = 1.0
    x, z = (x - mean) / std, (z - mean) / std
    beta = np.linalg.solve(x.T @ x + np.eye(len(cols)), x.T @ (y - y.mean()))
    return y.mean() + z @ beta


def evaluate(records, development=None):
    pairs, examples = matched(records)
    days = sorted({r["day"] for r in examples})
    offsets = [abs(p["wl_minus_ha_s"]) for p in pairs]
    result = {
        "pairs": pairs,
        "n": len(examples),
        "days": days,
        "median_abs_offset_s": float(np.median(offsets)) if offsets else None,
    }
    reference = None
    if development is not None:
        _, reference = matched(development)
        if not reference or not days or max(r["day"] for r in reference) >= min(days):
            raise ValueError("need disjoint chronological development and test days")
    if len(days) < 2 and reference is None:
        return {**result, "status": "insufficient_days"}
    arms = {"ha": ["ha"], "wl": ["wl"], "both": ["ha", "wl"], "lagged": ["ha", "lag"]}
    errors = {}
    for d in days:
        train = reference if reference is not None else [r for r in examples if r["day"] != d]
        test = [r for r in examples if r["day"] == d]
        pred = {name: ridge(train, test, cols) for name, cols in arms.items()}
        pred["persistence"] = np.array([r["ha"] for r in test])
        truth = np.array([r["target"] for r in test])
        errors[d] = {name: float(np.abs(truth - values).mean()) for name, values in pred.items()}
    return {
        **result,
        "status": "exploratory",
        "mae": errors,
        "macro_mae": {k: float(np.mean([v[k] for v in errors.values()])) for k in errors[days[0]]},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--train", type=Path, help="June 17–20 folder for a fixed June 21–28 test")
    args = parser.parse_args()
    training = download(args.train) if args.train else None
    results = evaluate(download(args.folder, bool(args.train)), training)
    write_json(args.folder / "pilot.json", results)
    print({k: v for k, v in results.items() if k != "pairs"})


if __name__ == "__main__":
    main()
