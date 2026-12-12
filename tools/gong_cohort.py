"""Build the fixed single-site cohort for the archived H-alpha research pilot."""

import argparse
import hashlib
import json
import re
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import numpy as np
from astropy.io import fits

BASE = "https://gong2.nso.edu/HA/haf"
FEATURES = {
    "bright_fraction": "fraction above 1.15 times disk-core median within radius 0.75 R",
    "dark_fraction": "fraction below 0.85 times disk-core median within radius 0.75 R",
    "north_south": "north minus south bright-pixel fraction in the same core, image y increasing north",
    "sharpness": "pipeline SHARPNSS quality proxy",
    "sky_brightness": "pipeline SKYBRITE corner background proxy",
}


def extract(path, radius=0.75, threshold=0.15):
    with fits.open(path) as hdus:
        hdu = hdus[1]
        h = hdu.header
        if h["SITE"] != "LE" or h["IMTYPE"].strip() != "H-ALPHA":
            raise ValueError("unexpected instrument or channel")
        img = hdu.data
        cy, cx = h["FNDLMBYC"] - 1, h["FNDLMBXC"] - 1
        y, x = np.ogrid[: img.shape[0], : img.shape[1]]
        mask = ((x - cx) / h["FNDLMBMA"]) ** 2 + ((y - cy) / h["FNDLMBMI"]) ** 2 <= radius**2
        median = float(np.median(img[mask]))
        if median <= 0:
            raise ValueError("invalid core median")
        bright = img > (1 + threshold) * median
        return {
            "utc": h["DATE-OBS"],
            "site": h["SITE"],
            "bright_fraction": float(bright[mask].mean()),
            "dark_fraction": float((img[mask] < (1 - threshold) * median).mean()),
            "north_south": float(bright[mask & (y >= cy)].mean() - bright[mask & (y < cy)].mean()),
            "sharpness": float(h["SHARPNSS"]),
            "sky_brightness": float(h["SKYBRITE"]),
        }


def retrieve(day, cache):
    compact = day.strftime("%Y%m%d")
    base = f"{BASE}/{compact[:6]}/{compact}/"
    try:
        with urlopen(base, timeout=25) as response:
            names = re.findall(
                r'href="(' + compact + r'\d{6}Lh\.fits\.fz)"', response.read().decode()
            )
        target = datetime.combine(day, datetime.strptime("02:00", "%H:%M").time())

        def distance(name):
            stamp = datetime.strptime(name[:14], "%Y%m%d%H%M%S")
            return abs((stamp - target).total_seconds()), name

        if not names or distance(min(names, key=distance))[0] > 1800:
            return {"date": day.isoformat(), "status": "outside_window"}
        name = min(names, key=distance)
        path = cache / name
        if not path.exists():
            with urlopen(base + name, timeout=35) as response:
                payload = response.read(15_000_001)
            if len(payload) > 15_000_000:
                raise ValueError("unexpected file size")
            with tempfile.NamedTemporaryFile(dir=cache, delete=False) as stream:
                stream.write(payload)
            Path(stream.name).replace(path)
        return {
            "date": day.isoformat(),
            "status": "ok",
            "url": base + name,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            **extract(path),
        }
    except (URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
        return {"date": day.isoformat(), "status": "error", "error": str(exc)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cache = args.output / "fits"
    cache.mkdir(parents=True, exist_ok=True)
    for year, split in [(2023, "exploration"), (2024, "confirmation"), (2025, "prospective")]:
        if (args.output / f"{split}.json").exists():
            continue
        dates = [date(year, m, d) for m in range(1, 13) for d in (2, 17)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            records = list(pool.map(lambda day: retrieve(day, cache), dates))
        (args.output / f"{split}.json").write_text(json.dumps(records, indent=2, allow_nan=False))
        print(split, sum(r["status"] == "ok" for r in records), "/", len(records), flush=True)


if __name__ == "__main__":
    main()
