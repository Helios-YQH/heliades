"""Read-only station input. Close one UTC minute after both slots have settled."""

import math
import re
from collections import Counter
from datetime import datetime, timedelta
from statistics import median

from .journal import Journal

BANDS = {"ha", "wl"}


def timestamp(value):
    t = datetime.fromisoformat(value)
    if t.utcoffset() != timedelta(0):
        raise ValueError("UTC with explicit offset required")
    return t


def check(slot):
    if not isinstance(slot, dict) or set(slot) != {"minute", "observations"}:
        raise ValueError("expected a closed minute")
    t = timestamp(slot["minute"])
    obs = slot["observations"]
    if t.second or t.microsecond or not isinstance(obs, dict) or set(obs) != BANDS:
        raise ValueError("one explicit entry per band required")
    for item in obs.values():
        if item is None:
            continue
        if (
            not isinstance(item, dict)
            or set(item) != {"sha256", "utc", "gradient", "exposure_s"}
            or not re.fullmatch("[0-9a-f]{64}", str(item["sha256"]))
            or timestamp(item["utc"]).replace(second=0, microsecond=0) != t
        ):
            raise ValueError("invalid exposure identity or minute")
        for key in ("gradient", "exposure_s"):
            value = item[key]
            if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
                raise ValueError("invalid numeric field")
    return t


def ingest(path, station, slots, window=5.0):
    if (
        not isinstance(station, str)
        or not station.strip()
        or not math.isfinite(window)
        or not 0 <= window <= 60
    ):
        raise ValueError("invalid station or matching tolerance")
    study = Journal(path, {"type": "station-v1", "station": station, "window_s": float(window)})
    events = study.events()
    byminute = {timestamp(e["name"]): e["body"] for e in events[1:]}
    seen = {
        frame["sha256"]
        for s in byminute.values()
        for frame in s["slot"]["observations"].values()
        if frame
    }
    last = events[-1]["seal"]
    for slot in slots:
        dt = check(slot)
        if dt in byminute:
            if byminute[dt]["slot"] != slot:
                raise ValueError("revised minute requires separate replay")
            continue
        if byminute and dt <= max(byminute):
            raise ValueError("out of order")
        obs = slot["observations"]
        for item in obs.values():
            if item is not None:
                if item["sha256"] in seen:
                    raise ValueError("duplicate frame")
                seen.add(item["sha256"])
        offset = None
        if all(obs.values()):
            offset = (timestamp(obs["wl"]["utc"]) - timestamp(obs["ha"]["utc"])).total_seconds()
            status = "close_pair" if abs(offset) <= window else "offset_pair"
        else:
            status = "unpaired" if any(obs.values()) else "missing"
        # A review flag is a retention recommendation, never a delete command.
        row = {
            "slot": slot,
            "wl_minus_ha_s": offset,
            "status": status,
            "retain_raw": True,
            "review": status in ("close_pair", "unpaired"),
        }
        last = study.append(slot["minute"], row, last)
        byminute[dt] = row
    rows = list(byminute.values())
    offsets = [abs(r["wl_minus_ha_s"]) for r in rows if r["wl_minus_ha_s"] is not None]
    return {
        "station": station,
        "minutes": len(rows),
        "frames": len(seen),
        "status": dict(Counter(r["status"] for r in rows)),
        "median_abs_offset_s": median(offsets) if offsets else None,
        "review": [r["slot"]["minute"] for r in rows if r["review"]],
        "retention": "preserve all raw exposures",
        "scope": "timestamp proximity, not verified trigger synchronization",
        "last_seal": last,
    }
