"""No host credentials, no paths in actions, no unbounded pipe capture."""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def execute(packet, files, timeout=18):
    if (not isinstance(files, dict) or "main.py" not in files or len(files) > 6
            or any(not re.fullmatch(r"[a-z][a-z0-9_]{0,31}\.py", k)
                   or not isinstance(v, str) for k, v in files.items())
            or len(json.dumps(files)) > 24000):
        raise ValueError("expected main.py and up to five small helpers")
    env = {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
    worker = Path(__file__).with_name("studio_worker.py").resolve()
    with tempfile.TemporaryDirectory() as root, tempfile.TemporaryFile() as out:
        try:
            task = subprocess.run([sys.executable, "-IB", str(worker), str(packet.resolve())],
                                  cwd=root, input=json.dumps(files).encode(), env=env,
                                  stdout=out, stderr=subprocess.DEVNULL, timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"error": "timeout"}
        if task.returncode:
            if task.returncode == -31:
                return {"error": "worker blocked a system call; use only data arrays and simple numpy (no file or network access)"}
            return {"error": f"worker stopped ({task.returncode})"}
        out.seek(0)
        try:
            value = json.loads(out.read(32769))
            if isinstance(value, dict) and set(value) in ({"result"}, {"error"}):
                json.dumps(value, allow_nan=False)
                return value
        except (ValueError, RecursionError):
            pass
        return {"error": "invalid worker output"}
