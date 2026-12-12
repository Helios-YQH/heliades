import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

LAB = all(importlib.util.find_spec(p) for p in ("numpy", "astropy", "scipy", "cv2"))


@unittest.skipUnless(LAB, "requires lab")
class StreamTests(unittest.TestCase):
    def test_closed_loop_and_replay(self):
        from heliades.stream_agent import run_agent

        image = Mock(source="archive")
        image.read.side_effect = lambda m: {"ids": ["a", "b"], "source": m}
        image.measure.return_value = {"score": 1, "blur": 0.5, "ties": 0, "pairs": 1}
        calls = []

        def client(messages):
            prompt = json.loads(messages[-1]["content"])
            calls.append(prompt)
            if "diagnostic" in prompt:
                obj = {"action": "pause", "lesson": "blurs"}
            elif "pick" in prompt:
                obj = {"test": "blur", "reason": "focus"}
            else:
                obj = {"id": next(iter(prompt)), "prediction": "above"}
            return json.dumps(obj), {"prompt_tokens": 1, "completion_tokens": 1}

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            run_agent(image, path, client=client, through=1)
            result = run_agent(image, path, client=client, through=3)
            self.assertEqual(len(calls), 9)
            self.assertNotIn(next(iter(calls[0])), calls[3])
            self.assertEqual(result["lower_after_challenge"], 3)
            record = json.loads((path / "actions.json").read_text())
            self.assertEqual(run_agent(image, path / "replay", replay=record, through=3), result)
            record["decisions"]["202201/pick"]["input"] = "wrong"
            with self.assertRaises(ValueError):
                run_agent(image, path / "tamper", replay=record, through=3)

    def test_coverage_and_identity_checks(self):
        from heliades.campaign import REFERENCE
        from heliades.stream_agent import guarded_menu, meaningful_tests

        pool = {"a": {"n": 0}, "b": {"n": 4}}
        self.assertEqual(list(guarded_menu(pool)), ["a"])
        self.assertNotIn("simple", meaningful_tests(REFERENCE["contrast"]))
        self.assertNotIn("simple", meaningful_tests(REFERENCE["band"]))
        self.assertIn("simple", meaningful_tests(REFERENCE["area"]))

    def test_no_confirmation_overlap(self):
        from tools.campaign_confirm import reason
        from tools.cv_archive import CONFIRM, DAYS, FOLLOWUP, HOLDOUT, TRANSFER

        self.assertEqual(len(set(CONFIRM)), 240)
        self.assertFalse(set(CONFIRM) & set(DAYS + TRANSFER + FOLLOWUP + HOLDOUT))
        h = {
            "FNDLMBXC": 1024,
            "FNDLMBYC": 1024,
            "FNDLMBMA": 900,
            "FNDLMBMI": 900,
            "NAXIS1": 2048,
            "NAXIS2": 2048,
        }
        self.assertIsNone(reason(h))
        self.assertEqual(reason({**h, "ECLIPSE": 1}), "eclipse")
        self.assertEqual(reason({**h, "FNDLMBMA": 898}), "geometry")

    def test_sensitivity(self):
        from tools.campaign_confirm import sensitivities

        a = {
            "monthly": {m: {"score": v} for m, v in zip(("201801", "201901", "201912"), (0, 1, 1))}
        }
        b = {"monthly": {m: {"score": 0.5} for m in a["monthly"]}}
        r = sensitivities(a, b)
        self.assertEqual(r["2018"]["p"], 0.25)
        self.assertEqual(r["201912"]["p"], 0.75)

    def test_selection_is_pinned(self):
        from tools.campaign_confirm import RATIO
        from tools.campaign_transfer import verify_lock
        from tools.lab_evaluate import CFG

        lock = verify_lock(CFG / "campaign")
        self.assertEqual(len(lock["arms"]), 7)
        original = json.loads((CFG / "campaign/originals.json").read_text())
        self.assertEqual(original["choices"]["research-contrast"]["code"], RATIO)
