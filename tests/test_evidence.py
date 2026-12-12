import importlib.util
import tempfile
import unittest
from pathlib import Path

from heliades.evidence import Monitor, Record, update


class RevisionTests(unittest.TestCase):
    def test_scores(self):
        s = Record()
        for invalid in (True, -0.2, float("nan"), 1.5, "0"):
            with self.assertRaises(ValueError):
                update(s, invalid, 20)
        self.assertEqual(update(s, None, 20), (s, "missing"))
        self.assertEqual(update(s, 0.5, 20)[0].capital, 1.0)

    def test_reversal_remembers_original_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "history.sqlite"

            def restart():
                return Monitor(p, {"x": "formula"}, "archive")

            screen = restart()
            for i in range(1, 7):
                acts = screen.observe(f"2024{i:02}", {"x": 1.0}, "image")
            self.assertEqual(acts["x"], "promote")
            screen = restart()
            self.assertEqual(
                screen.observe("202407", {"x": 0.0}, "exception")["x"], "withdraw"
            )
            self.assertFalse(screen.states["x"].active)
            self.assertGreater(screen.states["x"].capital, 1)
            self.assertEqual(
                screen.observe("202408", {"x": None}, "missing")["x"], "missing"
            )
            screen.observe("202409", {"x": 1.0}, "another")
            self.assertEqual(
                screen.observe("202410", {"x": 1.0}, "final")["x"], "restore"
            )
            saved = restart()
            self.assertEqual(saved.states, screen.states)
            self.assertEqual(saved.observe("202406", {"x": 1.0}, "image"), acts)
            self.assertEqual(saved.states, screen.states)
            for m, scores in (
                ("202407", {"x": 1.0}),
                ("202301", {"x": 0}),
                ("202413", {"x": 0}),
                ("202411", {}),
            ):
                with self.assertRaises(ValueError):
                    saved.observe(m, scores, "image")
            self.assertEqual(saved.last, screen.last)

    @unittest.skipUnless(
        all(importlib.util.find_spec(p) for p in ("numpy", "astropy", "scipy", "cv2")),
        "requires lab",
    )
    def test_null_changes_one_site_for_all_methods(self):
        from tools.campaign_monitor import permutation_scores

        scores = permutation_scores(
            [[[0, 0], [1, 1]], [[0, 0], [1, 1]], [[0, 0], [1, 0]]]
        )
        self.assertEqual(scores.tolist(), [[1.0, 1.0, 0.5], [0.0, 0.0, 0.5]])
