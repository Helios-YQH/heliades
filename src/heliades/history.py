"""Rehydrate an observation registry from pinned manifests, without reading images."""

import csv
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import date
from pathlib import Path

from .data import sha256
from .survey import digest

# Keep these exact protocol bindings even in a wheel without repository data.
# Each identifier is the digest of [plan, rule], not of directory-specific seals.
BOUND = {
    "bfd97e452c121382d14923a34a3ec863a16ef539d7ec40011779d35170b60465":
        "fe0de33feb41b4906e6543de31d55892ab53aae715dfed9d9bb8129e03a2b081",
    "62763e3503b8a203c9c4bae42390f321f92c1589dbc82ba06405259a1e283f58":
        "8cc5359558602d48983608698323d39d80f2abf0d21ac65e9bb68dfeba4ba161",
}
# Full protocol from e177332, including its development evidence and decision.
# It shares the transfer sample. Only an exact archival replay is permitted.
REPLAY_ONLY = {"3050162a81c35bc4e1d5194c4f88e486d259239e559182b3955a3da1b5cb9a61"}
MANIFEST_SET = "84af9d7ed4519fa572d6e15a252448d31903e87eafba5c59b786784f0dd9b58d"
HISTORY = ("cv/pins.json", "cv/extension.json", "lab/transfer.json", "lab/followup.json",
           "campaign/confirm.json", "campaign/holdout.json")


def check_binding(protocol):
    packet = protocol["confirmation_sha256"]
    if digest(protocol) in REPLAY_ONLY:
        return "archival_replay"
    if packet in BOUND and digest([protocol["plan"], protocol["rule"]]) != BOUND[packet]:
        raise ValueError("historical confirmation packet already reserved for another protocol")


def calendar(root):
    """Map instrument, unit kind and identity to immutable historical use."""
    root = Path(root)
    entries = {}
    manifests = {}

    def read(name):
        path = root / name
        manifests[name] = sha256(path)
        return json.loads(path.read_text(encoding="utf-8"))

    def register(site, day, hashes, owner="historical"):
        day = date.fromisoformat(day).isoformat()
        keys = [(site, "day", day)]
        for h in hashes:
            if not re.fullmatch("[a-f0-9]{64}", h):
                raise ValueError("bad historical exposure hash")
            keys.append((site, "frame", h))
        for key in keys:
            if entries.setdefault(key, owner) != owner:
                raise ValueError(f"conflicting calendar use for {key}")

    for name in HISTORY:
        for day, frames in read(name).items():
            register("gong", day, frames.values())
    for asset in read("gong_sample.json")["assets"]:
        register("gong", asset["path"][:8], [asset["sha256"]])
    for name in ("survey/archive.tsv", "survey/extension.tsv"):
        manifests[name] = sha256(root / name)
        with (root / name).open(encoding="utf-8") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                site = "kso" if row["split"].startswith("kso") else "gong"
                register(site, row["date"], [row["sha256"]] if row["sha256"] else [])
    for d in range(1, 32):
        register("kso", date(2024, 7, d).isoformat(), [])
    for filename, h in read("survey/july-pins.json").items():
        register("kso", filename.split("_")[3], [h])
    # January through May 2022 are shared development observations.
    for name, years in (("pins", {2018, 2019, 2020}), ("replication-pins", {2017, 2021}),
                        ("transfer-pins", {2015, 2016})):
        owner = "sealed"
        if name != "pins":
            protocol = read(f"discovery/{name[:-5]}-freeze.json")["protocol"]
            owner = protocol["confirmation_sha256"]
            if owner not in BOUND:
                raise ValueError("unrecognized historical freeze")
            check_binding(protocol)
        for day, frames in read(f"discovery/{name}.json").items():
            if int(day[:4]) not in years:
                if not day.startswith("2022") or day > "20220531":
                    raise ValueError("unexpected historical date")
                register("gong", day, frames.values())
            else:
                register("gong", day, frames.values(), owner)
    if digest(manifests) != MANIFEST_SET:
        raise ValueError("historical manifests changed; review calendar before seeding")
    return entries, manifests


def seed(path, root):
    """All-or-nothing initialization. A conflicting local study is never overwritten."""
    entries, manifests = calendar(root)
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(path, timeout=20)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS units
                    (instrument TEXT, kind TEXT, unit TEXT, owner TEXT,
                    PRIMARY KEY(instrument,kind,unit))""")
        db.execute("CREATE TABLE IF NOT EXISTS consumed (packet TEXT PRIMARY KEY, plan TEXT)")
        for packet, signature in BOUND.items():
            db.execute("INSERT OR IGNORE INTO consumed VALUES (?,?)", (packet, signature))
            if db.execute("SELECT plan FROM consumed WHERE packet=?", (packet,)).fetchone() != (signature,):
                raise ValueError("conflicting historical protocol")
        old = {(s, k, identity): owner for s, k, identity, owner in db.execute("SELECT * FROM units")}
        for key, owner in entries.items():
            if key in old:
                if old[key] == owner or (old[key] == "development" and owner == "historical"):
                    continue
                raise ValueError(f"conflicting historical observation: {key}")
            db.execute("INSERT INTO units VALUES (?,?,?,?)", (*key, owner))
    counts = Counter(f"{s}/{kind}" for s, kind, _ in entries)
    return {"manifests": len(manifests), "manifest_set": digest(manifests),
            "counts": dict(sorted(counts.items())), "bound_packets": len(BOUND),
            "sealed_frames": sum(kind == "frame" and owner == "sealed"
                                 for (_, kind, _), owner in entries.items())}
