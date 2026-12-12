"""Time-blind cross-site matching for paired full-disk H-alpha observations."""

import json
import math
import subprocess
import sys
import tempfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

from .data import sha256
from .survey import digest

SPLITS = {"dev": (2021, 2022), "select": (2023,), "test": (2024, 2025), "extension": (2026,)}
Y, X = np.indices((96, 96))
RADIUS = np.hypot(X - 47.5, Y - 47.5)
MASK = RADIUS <= 45


def load_frame(path, site, expected):
    from astropy.io import fits

    if sha256(path) != expected:
        raise ValueError("changed frame")
    stamp = datetime.strptime(path.name[:14], "%Y%m%d%H%M%S")
    with fits.open(path) as hdus:
        h = hdus[1].header
        if (
            h["SITE"] != site
            or h["TELESCOP"] != "NSO-GONG"
            or h["IMTYPE"].strip() != "H-ALPHA"
            or datetime.fromisoformat(h["DATE-OBS"]) != stamp
        ):
            raise ValueError(f"unexpected header for {path.name}")
        if any(
            abs(h[k] - val) > 0.51
            for k, val in (
                ("FNDLMBXC", 1024),
                ("FNDLMBYC", 1024),
                ("FNDLMBMA", 900),
                ("FNDLMBMI", 900),
            )
        ) or hdus[1].data.shape != (2048, 2048):
            raise ValueError("unexpected disk geometry")
        disk = hdus[1].data[160:1888, 160:1888].reshape(96, 18, 96, 18).mean(axis=(1, 3))
    ref = np.median(disk[MASK])
    if ref <= 0 or not np.isfinite(disk).all():
        raise ValueError("invalid image")
    return np.where(MASK, disk / ref - 1, 0.0).round(5)


def packet(folder, pins, split):
    """Pairing uses headers, never pixel quality. Discard singleton months before evaluation."""
    dates = [
        f"{y}{m:02}{d:02}"
        for y in SPLITS[split]
        for m in range(1, 12 if y == 2026 else 13)
        for d in (5, 12, 19, 26)
    ]
    active = [d for d in dates if pins[d]]
    groups = defaultdict(list)
    frames = []
    offsets = []
    seen = set()
    for day in active:
        pair = pins[day]
        if len(pair) != 2:
            raise ValueError("incomplete pair")
        names = sorted(pair, key=lambda s: s[14])
        t = []
        for name, site in zip(names, ("LE", "UD")):
            if (
                name[:8] != day
                or name[14:] != site[0] + "h.fits.fz"
                or not name[:14].isdigit()
                or pair[name] in seen
            ):
                raise ValueError("wrong date, station or duplicate exposure")
            seen.add(pair[name])
            stamp = datetime.strptime(name[:14], "%Y%m%d%H%M%S")
            t.append((stamp - stamp.replace(hour=6, minute=0, second=0)).total_seconds())
        if max(map(abs, t)) > 2700 or abs(t[0] - t[1]) > 60:
            raise ValueError("unmatched timestamps")
        offsets.append(abs(t[0] - t[1]))
        images = [load_frame(folder / n, s, pair[n]) for n, s in zip(names, ("LE", "UD"))]
        groups[day[:6]].append(len(frames))
        frames.append(images)
    ids = [v for v in groups.values() if len(v) > 1]
    if not ids:
        raise ValueError("no month contains a distractor")
    return {
        "split": split,
        "source": digest({d: pins[d] for d in dates}),
        "groups": ids,
        "dates": active,
        "offsets": offsets,
        "images": np.array(frames),
    }


def features(script, images):
    # The only payload sent to the worker is a function body plus anonymous pixel arrays.
    pixels = np.asarray(images).reshape(-1, 96 * 96)
    data = json.dumps(
        {"script": script, "images": pixels.tolist()}, allow_nan=False, separators=(",", ":")
    )
    worker = Path(__file__).with_name("cv_worker.py").resolve()
    with tempfile.TemporaryDirectory() as temp:
        try:
            result = subprocess.run(
                [sys.executable, "-I", str(worker)],
                input=data,
                text=True,
                capture_output=True,
                timeout=35,
                cwd=temp,
                env={},
                check=True,
            )
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
            raise ValueError("isolated feature worker stopped") from None
    values = json.loads(result.stdout)
    if isinstance(values, dict) and "error" in values:
        raise ValueError(values["error"])
    out = np.asarray(values, dtype=float)
    if (
        out.ndim != 2
        or out.shape[0] != len(pixels)
        or not 1 <= out.shape[1] <= 256
        or not np.isfinite(out).all()
    ):
        raise ValueError("malformed feature matrix")
    return out


def baseline(name, images):
    if name in ("radial", "radial_symmetric", "compact24"):
        # Remove the azimuthal background on each image, then pool antipodes if requested.
        residual = images.copy()
        bins = RADIUS.astype(int)
        for r in range(45):
            idx = bins == r
            residual[:, idx] -= np.median(residual[:, idx], axis=1)[:, None]
        if name == "compact24":
            grid = residual.reshape(-1, 6, 16, 8, 12).mean(axis=(2, 4)).reshape(-1, 48)
            return (grid[:, :24] + grid[:, ::-1][:, :24]) / 2
        if name == "radial_symmetric":
            residual = (residual + residual[:, ::-1, ::-1]) / 2
        return residual[:, MASK]
    if name == "grid":
        return images.reshape(-1, 16, 6, 16, 6).mean(axis=(2, 4)).reshape(-1, 256)
    if name == "symmetric":
        grid = baseline("grid", images)
        return (grid + grid[:, ::-1]) / 2
    if name == "hist":
        return np.array(
            [
                np.histogram(np.clip(p[MASK], -0.3, 0.3), bins=48, range=(-0.3, 0.3))[0]
                for p in images
            ]
        )
    if name == "pixels":
        return images[:, MASK]
    raise ValueError("unknown baseline")


def stress(images):
    """Rotate UD by 180 degrees and blur slightly. Synthetic orientation stress only."""
    b = images[:, ::-1, ::-1]
    for axis in (1, 2):
        b = (np.roll(b, 1, axis) + 2 * b + np.roll(b, -1, axis)) / 4
    return np.where(MASK, b, 0.0).round(5)


def month_scores(left, right, groups):
    """Return bidirectional top-1 accuracy per month. Exact ties get fractional credit."""
    if left.shape != right.shape or not np.isfinite(left).all() or not np.isfinite(right).all():
        raise ValueError("non-comparable matrices")

    def unit(a):
        return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-12)

    scores = []
    for ids in groups:
        if len(ids) < 2 or len(ids) != len(set(ids)):
            raise ValueError("invalid candidates")
        sim = unit(left[ids]) @ unit(right[ids]).T

        def top1(m):
            best = np.isclose(m, m.max(axis=1, keepdims=True), rtol=0, atol=1e-10)
            return float(np.mean(np.diag(best) / best.sum(axis=1)))

        scores.append((top1(sim) + top1(sim.T)) / 2)
    return scores


def score(data, script=None, *, reference=None):
    if (script is None) == (reference is None):
        raise ValueError("choose a script or a baseline")
    images = data["images"]

    def run(batch):
        return baseline(reference, batch) if reference else features(script, batch)

    both = run(images.reshape(-1, 96, 96))
    left, right = both[::2], both[1::2]
    rotated = run(stress(images[:, 1]))
    normal = month_scores(left, right, data["groups"])
    harder = month_scores(left, rotated, data["groups"])
    return {
        "normal": float(np.mean(normal)),
        "stress": float(np.mean(harder)),
        "balanced": float((np.mean(normal) + np.mean(harder)) / 2),
        "width": int(left.shape[1]),
        "by_month": list(zip(normal, harder)),
    }


def compare(a, b):
    """Paired month win/loss test for the preselected primary comparison."""
    ds = [(sum(x) - sum(y)) / 2 for x, y in zip(a["by_month"], b["by_month"], strict=True)]
    wins = sum(d > 1e-10 for d in ds)
    losses = sum(d < -1e-10 for d in ds)
    n = wins + losses
    return {
        "delta": float(np.mean(ds)),
        "wins": wins,
        "losses": losses,
        "ties": len(ds) - n,
        "p_one_sided": sum(math.comb(n, i) for i in range(wins, n + 1)) / 2**n if n else None,
    }
