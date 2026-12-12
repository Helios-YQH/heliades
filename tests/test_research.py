import json
import tempfile
import unittest
from pathlib import Path

from heliades.fixtures import generate
from heliades.research import run_research


class ResearchTest(unittest.TestCase):
    def test_requires_real_evidence_and_respects_turn_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generate(root / "dataset", 7341)
            manifest = root / "dataset" / "research" / "confounded" / "manifest.json"
            calls = []

            def complete(messages):
                calls.append(messages[-1]["content"])
                return json.dumps({
                    "action": "finish", "question": "What changes?",
                    "interpretation": "There is no evidence yet.", "limitation": "Synthetic data.",
                    "evidence": ["invented-id"],
                }), {"prompt_tokens": 100, "completion_tokens": 50}

            record = run_research(manifest, root / "run", complete, max_turns=2)
            self.assertEqual(record["status"], "turn_limit")
            self.assertEqual(len(calls), 2)
            self.assertIn("successful measurement IDs", calls[1])
            self.assertNotIn("candidate", record)

    def test_confirmation_never_reaches_model(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generate(root / "dataset", 7341)
            manifest = root / "dataset" / "evaluator" / "signal" / "manifest.json"

            def complete(_):
                self.fail("confirmation input must be rejected before the model call")

            with self.assertRaisesRegex(ValueError, "synthetic exploration table"):
                run_research(manifest, root / "run", complete, 2)
            self.assertFalse((root / "run").exists())
