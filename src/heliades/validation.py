"""Freeze consumption by input digest before dispatching an independent evaluator."""

import json
import sqlite3
import shutil
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .data import resolve_asset, sha256
from .history import BOUND, check_binding
from .solar_discovery import STUDIES, SolarStudies
from .survey import digest


def reserve(path, protocol):
    # A crash can retry the same hypothesis, never switch it after unblinding.
    role = check_binding(protocol)
    packet = protocol["confirmation_sha256"]
    signature = digest([protocol["plan"], protocol["rule"]])
    if role == "archival_replay":
        signature = BOUND[packet]
    with closing(sqlite3.connect(path, timeout=20)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS consumed (packet TEXT PRIMARY KEY, plan TEXT)"
        )
        if role == "archival_replay":
            db.execute("CREATE TABLE IF NOT EXISTS replays (protocol TEXT PRIMARY KEY, packet TEXT)")
            db.execute("INSERT OR IGNORE INTO replays VALUES (?,?)", (digest(protocol), packet))
        db.execute("INSERT OR IGNORE INTO consumed VALUES (?, ?)", (packet, signature))
        saved = db.execute(
            "SELECT plan FROM consumed WHERE packet=?", (packet,)
        ).fetchone()
        if saved != (signature,):
            raise ValueError(
                "confirmation packet already reserved for another protocol"
            )


def register_units(path, instrument, data, packet=None):
    """Allow retries on the original packet, never a new split of exposed units."""
    keys = [(instrument, "day", day.isoformat()) for day in data["days"]]
    keys.extend((instrument, "frame", sha) for sha in data["exposures"])
    owner = packet or "development"
    with closing(sqlite3.connect(path, timeout=20)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS units
            (instrument TEXT, kind TEXT, unit TEXT, owner TEXT,
             PRIMARY KEY(instrument,kind,unit))""")
        for key in keys:
            row = db.execute(
                "SELECT owner FROM units WHERE instrument=? AND kind=? AND unit=?", key
            ).fetchone()
            if row and row[0] == "sealed":
                raise ValueError("observation is reserved and not released")
            if row and row[0] != owner:
                # Previously scored data may be used for development. Retain its owner.
                if packet is not None:
                    raise ValueError("confirmation overlaps previously registered " + key[1])
            elif not row:
                db.execute("INSERT INTO units VALUES (?,?,?,?)", (*key, owner))


def evaluate(config_path, inputs, protocol, registry=None):
    """Compare the frozen contract with the installed measurement implementation."""
    role = check_binding(protocol)
    studies = SolarStudies(config_path, inputs)
    plan = protocol["plan"]
    study = plan["study"]
    if (
        protocol["rule"] != studies.rule(study)
        or protocol["confirmation_sha256"] != studies.checksum(study, "confirmation")
        or studies.parameters(study, plan["parameters"]) != plan["parameters"]
    ):
        raise ValueError("confirmation contract changed since freeze")
    data = studies.independent(study)
    if registry:
        reserve(registry, protocol)
        register_units(registry, STUDIES[study][0], data, protocol["confirmation_sha256"])
    try:
        result = studies.evaluate(plan, data, confirm=True)
    except (ValueError, ArithmeticError) as exc:
        result = {"status": "measurement_failed", "error": str(exc)[:180]}
    if role == "archival_replay":
        result["evidence_role"] = role
    return result


def explore_image(config_path, inputs, candidate):
    # Include only the development file and its checksum. Never send the full catalog.
    payload = {"gong": {"development": inputs["gong"]["development"]}}
    return _worker(config_path, payload, candidate, confirmation=False)


def validate(config_path, inputs, protocol, registry=None):
    return _worker(config_path, inputs, protocol, confirmation=True, registry=registry)


def _worker(config_path, inputs, task, *, confirmation, registry=None):
    # The child gets no provider, model history, environment secrets or inherited stdin.
    ledger = str(Path(registry).resolve()) if registry else None
    with TemporaryDirectory() as directory:
        if not confirmation:
            # Only stage a verified copy, never a link or the real project path.
            # Isolation here is by interpreter and input contract, not a kernel sandbox.
            spec = inputs["gong"]["development"]
            packet = Path(directory) / "development.npz"
            shutil.copyfile(resolve_asset(config_path, spec["path"]), packet)
            packet.chmod(0o400)
            if sha256(packet) != spec["sha256"]:
                raise ValueError("gong development SHA-256 mismatch")
            inputs = {"gong": {"development": {"path": packet.name, "sha256": spec["sha256"]}}}
            config_path = packet.parent / "input.json"
        payload = [str(config_path.resolve()), inputs, task, confirmation, ledger]
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-c",
                    (
                        "import runpy, sys; sys.path.insert(0, sys.argv[1]); "
                        "runpy.run_module('heliades.validation', run_name='__main__')"
                    ),
                    str(Path(__file__).resolve().parents[1]),
                ],
                cwd=directory,
                input=json.dumps(payload, allow_nan=False),
                env={"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
                text=True,
                capture_output=True,
                timeout=240,
                check=True,
            )
        except subprocess.TimeoutExpired:
            if not confirmation:
                return {
                    "status": "measurement_failed",
                    "error": "development program timed out",
                }
            raise ValueError(
                "confirmation timed out, resume the frozen study"
            ) from None
        except subprocess.CalledProcessError as exc:
            if not confirmation and exc.returncode < 0:
                return {
                    "status": "measurement_failed",
                    "error": "development worker interrupted",
                }
            raise ValueError(
                "measurement worker failed, check installation and packets"
            ) from None
    record = json.loads(result.stdout)
    if "invalid" in record:
        raise ValueError(record["invalid"])
    return record


if __name__ == "__main__":
    path, inputs, task, confirmation, registry = json.load(sys.stdin)
    if sys.platform == "linux":
        import resource

        for limit, cap in (
            (resource.RLIMIT_AS, 4 * 1024**3),
            (resource.RLIMIT_CPU, 210),
            (resource.RLIMIT_CORE, 0),
        ):
            _, hard = resource.getrlimit(limit)
            bound = cap if hard == resource.RLIM_INFINITY else min(cap, hard)
            resource.setrlimit(limit, (bound, bound))
    try:
        if confirmation:
            record = evaluate(Path(path), inputs, task, registry)
        else:
            studies = SolarStudies(Path(path), inputs)
            development = studies.development(task["study"])
            try:
                record = studies.evaluate(task, development)
            except (ValueError, ArithmeticError) as exc:
                record = {"status": "measurement_failed", "error": str(exc)[:180]}
    except (OSError, KeyError, ValueError, ImportError) as error:
        record = {"invalid": str(error)}
    print(json.dumps(record, allow_nan=False))
