"""Rebuild one GONG annual packet from pinned raw inputs for the portfolio pilot."""

import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from astropy.io import fits

from heliades.data import write_json

from .replay_survey import CONFIG, gong


def comparison(image, distance2):
    """Hold target pixels fixed; change only which pixels define the reference."""
    core = image[distance2 <= 0.60**2]
    ring = image[(distance2 >= 0.65**2) & (distance2 <= 0.75**2)]
    result = {}
    for name, reference in (("core", core), ("ring", ring)):
        if not reference.size or not np.isfinite(reference).all():
            raise ValueError("missing or nonfinite reference pixels")
        median = float(np.median(reference))
        if median <= 0:
            raise ValueError("nonpositive reference")
        result[name + "_bright"] = float(np.mean(core > 1.15 * median))
        result[name + "_dark"] = float(np.mean(core < 0.85 * median))
    return result


def frame(row, cache):
    r = gong(row, cache)
    if r["status"] == "ok":
        with fits.open(cache / Path(r["url"]).name) as hdus:
            h, image = hdus[1].header, hdus[1].data
            y, x = np.ogrid[: image.shape[0], : image.shape[1]]
            d2 = ((x + 1 - h["FNDLMBXC"]) / h["FNDLMBMA"]) ** 2 + (
                (y + 1 - h["FNDLMBYC"]) / h["FNDLMBMI"]
            ) ** 2
            r.update(comparison(image, d2))
    return r


def build(year, cache):
    file = CONFIG / ("extension.tsv" if year == 2026 else "archive.tsv")
    with file.open() as stream:
        slots = [
            r
            for r in csv.DictReader(stream, delimiter="\t")
            if r["date"].startswith(f"{year}-") and not r["split"].startswith("kso")
        ]
    if not slots:
        raise ValueError("no registered observations")
    cache.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        return list(pool.map(lambda r: frame(r, cache), slots))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", type=int, choices=range(2023, 2027))
    parser.add_argument("out", type=Path)
    parser.add_argument("--cache", type=Path, default=Path("data/cohort/fits"))
    args = parser.parse_args()
    if args.out.exists():
        parser.error("use a fresh output file")
    args.out.parent.mkdir(exist_ok=True, parents=True)
    write_json(args.out, build(args.year, args.cache))
