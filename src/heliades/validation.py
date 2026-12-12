"""Freeze consumption by input digest before dispatching an independent evaluator."""

import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .solar_discovery import SolarStudies
from .survey import digest


def reserve(path, protocol):
    # A crash can retry the same hypothesis, never switch it after unblinding.
    signature = digest([protocol["plan"], protocol["rule"]])
    packet = protocol["confirmation_sha256"]
    with closing(sqlite3.connect(path, timeout=20)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS consumed (packet TEXT PRIMARY KEY, plan TEXT)"
        )
        db.execute("INSERT OR IGNORE INTO consumed VALUES (?, ?)", (packet, signature))
        saved = db.execute(
            "SELECT plan FROM consumed WHERE packet=?", (packet,)
        ).fetchone()
        if saved != (signature,):
            raise ValueError(
                "confirmation packet already reserved for another protocol"
            )


def evaluate(config_path, inputs, protocol):
    """Compare the frozen contract with the installed measurement implementation."""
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
    try:
        return studies.evaluate(plan, data, confirm=True)
    except (ValueError, ArithmeticError) as exc:
        return {"status": "measurement_failed", "error": str(exc)[:180]}


def validate(config_path, inputs, protocol):
    # The child gets no provider, model history, environment secrets or inherited stdin.
    payload = [str(config_path.resolve()), inputs, protocol]
    with TemporaryDirectory() as directory:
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
            raise ValueError(
                "confirmation timed out, resume the frozen study"
            ) from None
        except subprocess.CalledProcessError:
            raise ValueError(
                "confirmation worker failed, check installation and packets"
            ) from None
    record = json.loads(result.stdout)
    if "invalid" in record:
        raise ValueError(record["invalid"])
    return record


if __name__ == "__main__":
    path, inputs, protocol = json.load(sys.stdin)
    try:
        record = evaluate(Path(path), inputs, protocol)
    except (OSError, KeyError, ValueError, ImportError) as error:
        record = {"invalid": str(error)}
    print(json.dumps(record, allow_nan=False))
