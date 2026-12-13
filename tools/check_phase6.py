"""Score the locked Phase 6 cross-site study through the independent validator.

The 96-date plan is locked by SHA-256. This entry point:

1. verifies the plan digest, the 96 days, the study name and the formula;
2. stages both packets next to a generated ``project.json`` (the review path
   resolves packet paths against that project, so they must live beside it);
3. freezes the protocol as plan + ``SolarStudies.rule("cross_site")`` + the
   confirmation packet digest, reserves it in the registry and runs the main
   test in the isolated worker of :mod:`heliades.validation`;
4. writes the monthly measurements, the sign-test summary, the descriptive
   blur sensitivity and the protocol digest to ``OUT.json``.

The path bytes of a Windows checkout may carry CRLF line endings while the
locked digest is over the canonical LF content, so the digest check compares
both forms. The recorded ``plan_sha256`` is always the locked digest.

Only ``heliades.validation`` may score the confirmation packet: no candidate
component picks dates or drops pairs here.
"""

import argparse
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np

from heliades.data import sha256, write_json
from heliades.lab_math import compile_formula
from heliades.solar_discovery import SolarStudies
from heliades.survey import digest
from heliades.validation import reserve, validate

PLAN_SHA256 = "b7b62df386ed33bca799417229a96ad13867f95d333c46bc339e41b2996f4ad6"
PLAN_DAYS = 96
STUDY = "cross_site"
SIZE = 300
GOAL = (
    "Phase 6: test the locked GONG BB/CT observable on the 96 registered "
    "2021-2022 dates against the fixed bandpass baseline."
)
# Fields kept from the worker result and copied into OUT.json unchanged.
SUMMARY_FIELDS = (
    "groups",
    "wins",
    "losses",
    "ties",
    "mean_effect",
    "p_one_sided",
    "status",
)


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def load_plan(path):
    """Return ``(plan, canonical_sha, on_disk_sha)`` or reject a changed plan."""
    path = Path(path)
    data = path.read_bytes()
    on_disk = _sha256(data)
    canonical = _sha256(data.replace(b"\r\n", b"\n"))
    if PLAN_SHA256 not in (on_disk, canonical):
        raise ValueError("plan SHA-256 does not match the locked Phase 6 protocol")
    try:
        plan = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("plan is not valid JSON") from exc
    if not isinstance(plan, dict):
        raise ValueError("plan must be a JSON object")
    days = plan.get("days")
    if not isinstance(days, list) or len(days) != PLAN_DAYS:
        raise ValueError(f"plan must lock exactly {PLAN_DAYS} days")
    if len(set(days)) != PLAN_DAYS:
        raise ValueError("plan days must be unique")
    for day in days:
        if not isinstance(day, str) or (
            datetime.strptime(day, "%Y%m%d").strftime("%Y%m%d") != day
        ):
            raise ValueError(f"invalid plan day: {day!r}")
    if plan.get("study") != STUDY:
        raise ValueError(f"plan study must be {STUDY}")
    formula = plan.get("formula")
    if not isinstance(formula, str) or not formula.strip():
        raise ValueError("plan formula must be a nonempty script")
    compile_formula(formula)
    return plan, canonical, on_disk


def _read_packet(path, label):
    """Read dates and descriptive extras without scoring the images."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"{label} packet not found: {path}")
    with np.load(path, allow_pickle=False) as bundle:
        if "dates" not in bundle.files or "images" not in bundle.files:
            raise ValueError(f"{label} packet needs dates and images")
        dates = bundle["dates"]
        images = bundle["images"]
        extras = {
            key: bundle[key]
            for key in ("offsets", "quality", "split", "source")
            if key in bundle.files
        }
    if dates.ndim != 1 or dates.dtype.kind != "U" or not dates.size:
        raise ValueError(f"{label} dates must be a nonempty Unicode vector")
    if images.shape != (dates.size, 2, SIZE, SIZE):
        raise ValueError(f"{label} needs two {SIZE} x {SIZE} images per date")
    if images.dtype.kind not in "fiu" or not np.isfinite(images).all():
        raise ValueError(f"{label} images must be finite numbers")
    days = []
    for value in dates:
        day = str(value)
        if datetime.strptime(day, "%Y%m%d").strftime("%Y%m%d") != day:
            raise ValueError(f"{label} contains an invalid date: {day!r}")
        days.append(day)
    if len(set(days)) != len(days):
        raise ValueError(f"{label} dates must be unique")
    if days != sorted(days):
        raise ValueError(f"{label} dates must be chronological")
    return days, extras


def _stage(work, source, name, expected):
    """Copy a packet into the project directory unless it already lives there."""
    source = Path(source).resolve()
    destination = (work / name).resolve()
    if destination != source:
        shutil.copyfile(source, destination)
    if sha256(destination) != expected:
        raise ValueError(f"staged {name} SHA-256 mismatch")
    return destination


def _coverage(plan, dates, extras, groups):
    plan_days = plan["days"]
    observed = set(dates)
    coverage = {
        "expected_dates": len(plan_days),
        "paired_dates": len(dates),
        "months": len({day[:6] for day in dates}),
        "scorable_months": groups,
        "missing_dates": [day for day in plan_days if day not in observed],
        "sites": plan.get("site_order"),
        "hour_utc": plan.get("hour"),
    }
    offsets = extras.get("offsets")
    if offsets is not None and len(offsets) == len(dates):
        values = np.asarray(offsets, dtype=float)
        coverage["pair_offset_seconds"] = {
            "max": float(values.max()),
            "mean": float(values.mean()),
            "values": [float(value) for value in values],
        }
    split = extras.get("split")
    if split is not None:
        coverage["split"] = str(split.item() if hasattr(split, "item") else split)
    return coverage


def score(plan_path, development, confirmation, registry, out):
    """Run the locked primary test and write ``out``; return the record."""
    plan, plan_digest, on_disk = load_plan(plan_path)
    development = Path(development).resolve()
    confirmation = Path(confirmation).resolve()
    development_digest = sha256(development)
    confirmation_digest = sha256(confirmation)
    if development_digest == confirmation_digest:
        raise ValueError("confirmation duplicates development packet")

    development_days, _ = _read_packet(development, "development")
    confirmation_days, extras = _read_packet(confirmation, "confirmation")
    locked = set(plan["days"])
    unknown = [day for day in confirmation_days if day not in locked]
    if unknown:
        raise ValueError(
            "confirmation date not in the locked plan: " + ", ".join(unknown[:5])
        )
    overlap = sorted(set(development_days) & set(confirmation_days))
    if overlap:
        raise ValueError(
            "confirmation overlaps development dates: " + ", ".join(overlap[:5])
        )

    out = Path(out)
    work = out.resolve().parent
    work.mkdir(parents=True, exist_ok=True)
    development_path = _stage(work, development, "development.npz", development_digest)
    confirmation_path = _stage(
        work, confirmation, "confirmation.npz", confirmation_digest
    )
    inputs = {
        "gong": {
            "development": {"path": development_path.name, "sha256": development_digest},
            "confirmation": {
                "path": confirmation_path.name,
                "sha256": confirmation_digest,
            },
        }
    }
    project = work / "project.json"
    write_json(project, {"goal": GOAL, "inputs": inputs})

    rule = SolarStudies(project, inputs).rule(STUDY)
    protocol = {
        "plan": {
            "study": STUDY,
            "parameters": {"formula": plan["formula"]},
        },
        "rule": rule,
        "confirmation_sha256": confirmation_digest,
    }
    registry = Path(registry).resolve()
    registry.parent.mkdir(parents=True, exist_ok=True)
    reserve(registry, protocol)
    result = validate(project, inputs, protocol, registry)
    protocol_digest = digest(protocol)

    record = {
        "plan_sha256": plan_digest,
        "plan_sha256_ondisk": on_disk,
        "plan_path": str(Path(plan_path).resolve()),
        "plan_days": len(plan["days"]),
        "plan_formula": plan["formula"],
        "development_sha256": development_digest,
        "confirmation_sha256": confirmation_digest,
        "packet": {
            "development": {
                "path": str(development),
                "staged": str(development_path),
                "sha256": development_digest,
            },
            "confirmation": {
                "path": str(confirmation),
                "staged": str(confirmation_path),
                "sha256": confirmation_digest,
            },
        },
        "protocol": {
            "digest": protocol_digest,
            "confirmation_sha256": confirmation_digest,
            "plan": protocol["plan"],
            "rule": rule,
        },
        "protocol_digest": protocol_digest,
        "implementation": {
            "module": "heliades.solar_discovery",
            "version": SolarStudies.version,
        },
        "rule": rule,
        "coverage": _coverage(plan, confirmation_days, extras, result.get("groups")),
    }
    for field in SUMMARY_FIELDS:
        record[field] = result.get(field)
    record["measurements"] = result.get("measurements")
    record["sensitivity"] = result.get("sensitivity")
    if "error" in result:
        record["error"] = result["error"]
    write_json(out, record)
    if record["status"] == "measurement_failed":
        raise ValueError("measurement failed: " + str(result.get("error"))[:180])

    summary = {
        "out": str(out.resolve()),
        "protocol_digest": record["protocol"]["digest"],
        "monthly_effects": {
            month: row["effect"]
            for month, row in (record["measurements"] or {}).items()
        },
        **{field: record[field] for field in SUMMARY_FIELDS},
        "plan_sha256": record["plan_sha256"],
        "development_sha256": record["development_sha256"],
        "confirmation_sha256": record["confirmation_sha256"],
    }
    print(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False))
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True, help="locked plan JSON")
    parser.add_argument("--development", type=Path, required=True, help="development NPZ")
    parser.add_argument("--confirmation", type=Path, required=True, help="confirmation NPZ")
    parser.add_argument("--registry", type=Path, required=True, help="observation registry SQLite")
    parser.add_argument("--out", type=Path, required=True, help="output JSON")
    args = parser.parse_args(argv)
    score(args.plan, args.development, args.confirmation, args.registry, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
