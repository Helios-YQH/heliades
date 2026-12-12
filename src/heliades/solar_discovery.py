"""Run registered tests over paired GONG images or closed KSO station minutes."""

import json
from collections import Counter
from datetime import datetime
from math import comb
from statistics import mean

from .campaign import CONTROL
from .data import resolve_asset, sha256
from .site import check, timestamp

STUDIES = {
    "cross_site": ("gong", "GONG H-alpha within-month date ordering across two sites."),
    "blur_robustness": (
        "gong",
        "GONG H-alpha across-site ranking after simulated one-site blur.",
    ),
    "timing": (
        "kso",
        "KSO H-alpha/white-light timestamp proximity among paired minutes.",
    ),
}
IMAGE_SCHEMA = {
    "formula": (
        "Python assignments with a final scalar result, for example result=std(z[disk]). "
        "z is radial-normalized contrast; I, x, y, r, disk are arrays. Functions include "
        "std, mean, abs, quantile, gauss, grad, area and count. No imports."
    )
}
TIMING_SCHEMA = {
    "seconds": "integer 1 to 30",
    "fraction": "number from 0.5 through 0.95",
}
MIN_GROUPS = 12


class SolarStudies:
    version = "solar-discovery-v1"

    def __init__(self, config_path, inputs):
        self.config_path = config_path
        self.inputs = inputs
        self.loaded = {}

    def catalog(self):
        return {
            study: {
                "description": description,
                "parameters": TIMING_SCHEMA if instrument == "kso" else IMAGE_SCHEMA,
                "comparison": self.rule(study)["comparison"],
            }
            for study, (instrument, description) in STUDIES.items()
            if instrument in self.inputs
        }

    def inventory(self):
        summaries = {}
        for study, details in self.catalog().items():
            data = self.development(study)
            if study == "timing":
                slots = data["minutes"]
                coverage = {
                    "days": len(data["days"]),
                    "minutes": len(slots),
                    "paired_minutes": sum(
                        all(slot["observations"].values()) for slot in slots
                    ),
                }
            else:
                months = Counter(day[:6] for day in data["images"].dates)
                coverage = {
                    "paired_dates": len(data["days"]),
                    "scorable_months": sum(count >= 2 for count in months.values()),
                }
            summaries[study] = {**details, "development_coverage": coverage}
        return summaries

    def rule(self, study):
        if study == "timing":
            comparison = "daily close-pair fraction minus the proposed target, over paired minutes"
            unit = "UTC day"
        else:
            score = "blurred" if study == "blur_robustness" else "aligned"
            comparison = (
                f"{score} monthly concordance minus the fixed bandpass baseline"
            )
            unit = "month"
        return {
            "comparison": comparison,
            "group": unit,
            "baseline": None if study == "timing" else CONTROL,
            "minimum_non_tied_groups": MIN_GROUPS,
            "one_sided_alpha": 0.05,
            "tie_tolerance": 1e-12,
            "assumption": "The sign test assumes independent non-tied group signs under the null.",
            "scope": "Numeric survey proxy or FITS timestamps within the registered partition.",
        }

    def parameters(self, study, parameters):
        if not isinstance(parameters, dict):
            raise TypeError("parameters must be an object")
        if study == "timing":
            if set(parameters) != {"seconds", "fraction"}:
                raise ValueError("timing needs seconds and fraction")
            seconds, fraction = parameters["seconds"], parameters["fraction"]
            if (
                type(seconds) is not int
                or not 1 <= seconds <= 30
                or type(fraction) not in (int, float)
                or not 0.5 <= fraction <= 0.95
            ):
                raise ValueError("invalid timing hypothesis bounds")
            return {"seconds": seconds, "fraction": float(fraction)}
        from .lab_math import compile_formula

        if set(parameters) != {"formula"} or parameters["formula"] == CONTROL:
            raise ValueError("need an image formula different from the reference")
        compile_formula(parameters["formula"])
        return parameters

    def checksum(self, study, split):
        instrument = STUDIES[study][0]
        return self.inputs[instrument][split]["sha256"]

    def _open(self, study, split):
        instrument = STUDIES[study][0]
        key = (instrument, split)
        if key not in self.loaded:
            spec = self.inputs[instrument][split]
            path = resolve_asset(self.config_path, spec["path"])
            expected = spec["sha256"]
            if sha256(path) != expected:
                raise ValueError(f"{instrument} {split} SHA-256 mismatch")
            data = (
                _read_gong(path, expected) if instrument == "gong" else _read_kso(path)
            )
            self.loaded[key] = {**data, "sha256": expected}
        return self.loaded[key]

    def development(self, study):
        return self._open(study, "development")

    def independent(self, study):
        development = self.development(study)
        if self.checksum(study, "confirmation") == development["sha256"]:
            raise ValueError("confirmation duplicates development")
        held = self._open(study, "confirmation")
        if (
            held["days"] & development["days"]
            or held["exposures"] & development["exposures"]
        ):
            raise ValueError("confirmation overlaps development dates or exposures")
        return held

    def evaluate(self, candidate, data, *, confirm=False):
        study = candidate["study"]
        if study == "timing":
            rows, coverage = _timing(data["minutes"], candidate["parameters"])
        else:
            rows = _concordance(
                data["images"], candidate["parameters"]["formula"], study
            )
            coverage = {"dates": len(data["days"])}
        differences = [row["effect"] for row in rows.values()]
        wins = sum(value > 1e-12 for value in differences)
        losses = sum(value < -1e-12 for value in differences)
        n = wins + losses
        result = {
            "status": "measured" if differences else "insufficient_data",
            "source_sha256": data["sha256"],
            "archive_manifest_digest": data.get("archive_manifest_digest"),
            "mean_effect": mean(differences) if differences else None,
            "groups": len(differences),
            "wins": wins,
            "losses": losses,
            "ties": len(differences) - n,
            "coverage": coverage,
            "measurements": rows,
        }
        if confirm:
            p = sum(comb(n, k) for k in range(wins, n + 1)) / 2**n if n else None
            result["p_one_sided"] = p
            if n < MIN_GROUPS:
                result["status"] = "insufficient_data"
            else:
                result["status"] = "criterion_met" if p <= 0.05 else "criterion_not_met"
        return result


def _read_gong(path, source):
    import numpy as np

    from .measurements import MonthlyImages

    with np.load(path, allow_pickle=False) as bundle:
        dates, images = bundle["dates"], bundle["images"]
        archive = str(bundle["source"].item()) if "source" in bundle else None
    if dates.ndim != 1 or dates.dtype.kind != "U":
        raise ValueError("expected GONG dates as a one-dimensional Unicode array")
    if any(datetime.strptime(d, "%Y%m%d").strftime("%Y%m%d") != d for d in dates):
        raise ValueError("invalid GONG dates")
    if not dates.size or images.shape != (dates.size, 2, 300, 300):
        raise ValueError("expected one pair of 300 x 300 images for each GONG date")
    if max(Counter(d[:6] for d in dates).values()) > 4:
        raise ValueError("the GONG tester supports up to four dates per month")
    adapter = MonthlyImages({"images": images, "dates": dates}, source)
    return {
        "days": {datetime.strptime(d, "%Y%m%d").date() for d in dates},
        "exposures": set(),
        "images": adapter,
        "archive_manifest_digest": archive,
    }


def _read_kso(path):
    slots = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(slots, list) or not slots:
        raise ValueError("expected a nonempty list of closed minutes")
    days = set()
    exposures = set()
    previous = None
    for slot in slots:
        minute = check(slot)
        if previous is not None and minute <= previous:
            raise ValueError("closed minutes must be unique and chronological")
        previous = minute
        days.add(minute.date())
        for exposure in slot["observations"].values():
            if exposure:
                identity = exposure["sha256"]
                if identity in exposures:
                    raise ValueError("duplicate KSO exposure")
                exposures.add(identity)
    return {"days": days, "exposures": exposures, "minutes": slots}


def _timing(minutes, parameters):
    daily = {}
    for slot in minutes:
        day = timestamp(slot["minute"]).date().isoformat()
        row = daily.setdefault(day, {"minutes": 0, "paired": 0, "close": 0})
        row["minutes"] += 1
        ha, wl = (slot["observations"][band] for band in ("ha", "wl"))
        if ha and wl:
            row["paired"] += 1
            offset = abs((timestamp(ha["utc"]) - timestamp(wl["utc"])).total_seconds())
            row["close"] += offset <= parameters["seconds"]
    coverage = {
        key: sum(row[key] for row in daily.values())
        for key in ("minutes", "paired", "close")
    }
    coverage["days"] = daily
    rows = {
        day: {
            "effect": row["close"] / row["paired"] - parameters["fraction"],
            **row,
        }
        for day, row in daily.items()
        if row["paired"]
    }
    return rows, coverage


def _concordance(adapter, formula, study):
    field = "blur" if study == "blur_robustness" else "score"
    rows = {}
    for month in sorted({date[:6] for date in adapter.dates}):
        batch = adapter.read(month)
        if len(batch["ids"]) < 2:
            continue
        candidate = adapter.evaluate(batch, formula)
        baseline = adapter.evaluate(batch, CONTROL)
        rows[month] = {
            "effect": candidate[field] - baseline[field],
            "dates": batch["ids"],
            "aligned": [candidate["score"], baseline["score"]],
            "blurred": [candidate["blur"], baseline["blur"]],
        }
    return rows
