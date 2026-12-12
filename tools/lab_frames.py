"""Construct site-separated packets without exposing any headers to image programs."""

import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np
from astropy.io import fits

from heliades.data import sha256
from heliades.survey import digest

from .cv_archive import CONFIRM, DAYS, FOLLOWUP, HOLDOUT, TRANSFER

CFG = Path(__file__).resolve().parents[1] / "configs"
ROOTS = {
    "dev": (DAYS[:144], "cv/pins.json", ("LE", "UD"), 6),
    "select": (DAYS[144:], "cv/pins.json", ("LE", "UD"), 6),
    "followup": (FOLLOWUP, "lab/followup.json", ("BB", "CT"), 18),
    "confirm": (CONFIRM, "campaign/confirm.json", ("BB", "CT"), 18),
    "holdout": (HOLDOUT, "campaign/holdout.json", ("LE", "UD"), 6),
    "external": (TRANSFER, "lab/transfer.json", ("BB", "CT"), 18),
}


# This date failed the existing geometry contract before any transfer scores
# were calculated. Keep both archive hashes in the download and audit trail.
EXCLUDED = {"holdout": {"20191226": "20191226060230Lh.fits.fz"}}


def check_exclusion(folder, pins, name):
    if len(pins) != 2 or name not in pins or any(sha256(folder / n) != v for n, v in pins.items()):
        raise ValueError("changed exclusion input")
    h = fits.getheader(folder / name, 1)
    if h.get("ECLIPSE") != 1 or h.get("RADIUS") != 0 or "FNDLMBMA" in h or "FNDLMBMI" in h:
        raise ValueError("exclusion reason changed")


def read_frame(path, stamp, site, checksum):
    if sha256(path) != checksum:
        raise ValueError("raw hash changed")
    with fits.open(path) as hdus:
        h = hdus[1].header
        if (
            h["TELESCOP"] != "NSO-GONG"
            or h["IMTYPE"].strip() != "H-ALPHA"
            or h["SITE"] != site
            or datetime.fromisoformat(h["DATE-OBS"]) != stamp
        ):
            raise ValueError(f"unexpected FITS header: {path.name}")
        if any(
            abs(h[k] - v) > 0.51
            for k, v in (
                ("FNDLMBXC", 1024),
                ("FNDLMBYC", 1024),
                ("FNDLMBMA", 900),
                ("FNDLMBMI", 900),
            )
        ):
            raise ValueError("unexpected disk geometry")
        pixels = hdus[1].data[124:1924, 124:1924].reshape(300, 6, 300, 6).mean(axis=(1, 3))
        return pixels.astype(np.float32), float(h["SHARPNSS"]), float(h["SKYBRITE"])


def prepare(folder, split, out):
    days, path, sites, hour = ROOTS[split]
    pins = json.loads((CFG / path).read_text())
    prepare_pairs(folder, split, out, pins, days, sites, hour)


def prepare_pairs(folder, split, out, pins, days, sites, hour):
    dates, images, quality, offsets = [], [], [], []
    seen = set()
    for d in days:
        if d in EXCLUDED.get(split, {}):
            check_exclusion(folder, pins[d], EXCLUDED[split][d])
            continue
        if not pins[d]:
            continue
        if len(pins[d]) != 2:
            raise ValueError("one observation per site required")
        names = sorted(pins[d])
        names.sort(key=lambda n: n[14])
        pair, q, times = [], [], []
        for name, site in zip(names, sites):
            checksum = pins[d][name]
            if name[:8] != d or name[14:] != site[0] + "h.fits.fz" or checksum in seen:
                raise ValueError("duplicate or invalid exposure")
            seen.add(checksum)
            stamp = datetime.strptime(name[:14], "%Y%m%d%H%M%S")
            times.append((stamp - stamp.replace(hour=hour, minute=0, second=0)).total_seconds())
            img, sharp, sky = read_frame(folder / name, stamp, site, checksum)
            pair.append(img)
            q.append([sharp, sky])
        if abs(times[0] - times[1]) > 60 or max(map(abs, times)) > 2700:
            raise ValueError("bad time match")
        dates.append(d)
        images.append(pair)
        quality.append(q)
        offsets.append(abs(times[0] - times[1]))
    if not images or not np.isfinite(images).all() or not np.isfinite(quality).all():
        raise ValueError("missing measurements")
    out.parent.mkdir(exist_ok=True, parents=True)
    with out.open("xb") as stream:
        np.savez(
            stream,
            images=images,
            dates=dates,
            quality=quality,
            offsets=offsets,
            split=split,
            source=digest({d: pins[d] for d in days}),
        )
    print(split, len(dates), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("split", choices=ROOTS)
    p.add_argument("folder", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    prepare(a.folder, a.split, a.out)
