import json
import tempfile
import unittest
from pathlib import Path

from heliades.data import sha256, write_json
from heliades.fixtures import generate
from heliades.runner import run_baseline
from heliades.smoke import evaluate


class PilotTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.sample = self.root / "dataset"
        generate(self.sample, 7341)
        self.manifest = self.sample / "research" / "signal" / "manifest.json"

    def test_four_cases_and_replay(self):
        out = self.root / "runs"
        result = evaluate(self.sample, out, timeout=30)
        self.assertTrue(all(result["checks"].values()), result["checks"])
        first_id = result["cases"]["signal"]["exploration"]["run_id"]
        first = out / first_id
        replay, record = run_baseline(self.manifest, out, timeout=30)
        self.assertEqual(record["status"], "succeeded")
        for name in ("metrics.json", "scatter.svg"):
            self.assertEqual(sha256(first / name), sha256(replay / name))
        claim = record["claims"][0]
        self.assertEqual(claim["run_id"], record["run_id"])
        self.assertEqual(sha256(replay / claim["evidence"]), record["artifacts"][claim["evidence"]])

    def test_rejects_changed_source(self):
        with (self.manifest.parent / "observations.csv").open("a", encoding="utf-8") as stream:
            stream.write("corrupted\n")
        out = self.root / "runs"
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            run_baseline(self.manifest, out, timeout=30)
        self.assertFalse(out.exists())

    def test_rejects_shared_group_even_with_correct_hash(self):
        confirm = self.sample / "evaluator" / "signal" / "manifest.json"
        manifest = json.loads(confirm.read_text())
        table = confirm.parent / "observations.csv"
        rows = table.read_text().splitlines()
        fields = rows[1].split(",")
        fields[0] = "a000"
        rows[1] = ",".join(fields)
        table.write_text("\n".join(rows) + "\n")
        manifest["assets"][0]["sha256"] = sha256(table)
        write_json(confirm, manifest)
        with self.assertRaisesRegex(ValueError, "overlapping group or frame"):
            evaluate(self.sample, self.root / "runs", timeout=30)
