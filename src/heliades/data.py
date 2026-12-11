"""Dataset manifests and observation-table validation."""

import csv
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

COLUMNS = ("group_id", "frame_id", "morphology_proxy", "quality_proxy", "activity_proxy")
KINDS = {"synthetic_features", "science_fits", "quicklook", "model_generated"}
SPLITS = {"exploration", "confirmation", "unassigned"}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8")


def load_manifest(path):
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("schema_version") != 1:
        raise ValueError("expected a v1 dataset manifest")
    dataset_id = manifest.get("dataset_id")
    if not isinstance(dataset_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", dataset_id):
        raise ValueError("invalid dataset_id")
    assets = manifest.get("assets")
    if not isinstance(assets, list) or not assets:
        raise ValueError("manifest requires at least one asset")
    seen = set()
    for asset in assets:
        if not isinstance(asset, dict):
            raise ValueError("expected an asset object")
        if not isinstance(asset.get("kind"), str) or asset["kind"] not in KINDS:
            raise ValueError("invalid asset kind")
        if not isinstance(asset.get("split"), str) or asset["split"] not in SPLITS:
            raise ValueError("invalid asset split")
        name = asset.get("path")
        if not isinstance(name, str) or not name or name in seen:
            raise ValueError("asset paths must be nonempty and unique")
        seen.add(name)
        source = asset.get("source")
        if not isinstance(source, dict) or not isinstance(source.get("reference"), str) or not source["reference"]:
            raise ValueError(f"{name}: source reference required")
        asset_path = resolve_asset(path, name)
        if not asset_path.is_file() or asset.get("sha256") != sha256(asset_path):
            raise ValueError(f"{name}: missing file or SHA-256 mismatch")
    return manifest


def resolve_asset(manifest_path, relative):
    root = manifest_path.resolve().parent
    rel = Path(relative)
    resolved = (root / rel).resolve()
    if rel.is_absolute() or ".." in rel.parts or root not in resolved.parents:
        raise ValueError(f"asset must stay inside its dataset directory: {relative}")
    return resolved


def load_features(table):
    rows = []
    frames = set()
    with table.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"{table.name}: unexpected feature columns")
        for line, row in enumerate(reader, 2):
            if None in row or any(not row[column] for column in COLUMNS):
                raise ValueError(f"{table.name}:{line}: incomplete feature row")
            frame = row["frame_id"]
            if frame in frames:
                raise ValueError(f"{table.name}:{line}: duplicate frame_id")
            frames.add(frame)
            values = tuple(float(row[column]) for column in COLUMNS[2:])
            if not all(math.isfinite(value) for value in values):
                raise ValueError(f"{table.name}:{line}: non-finite measurement")
            rows.append((row["group_id"], frame, *values))
    if not rows:
        raise ValueError(f"{table.name}: empty feature table")
    return rows


def inspect_manifest(path):
    manifest = load_manifest(path)
    counts = Counter((asset["kind"], asset["split"]) for asset in manifest["assets"])
    return {"dataset_id": manifest["dataset_id"], "sha256": sha256(path),
            "assets": [{"kind": kind, "split": split, "count": count}
                       for (kind, split), count in sorted(counts.items())]}


def metadata_value(value, reason="not recorded in source"):
    return {"value": value, "missing_reason": reason if value is None else None}
