"""Guard the common support and joint July decision."""

import importlib.util
import unittest


@unittest.skipUnless(all(importlib.util.find_spec(x) for x in ("astropy", "numpy")),
                     "requires survey extras")
class July(unittest.TestCase):
    def test_slot_identity_and_absence(self):
        from tools.july_controls import slots

        a = "kanz_halph_fi_20240701_080023.fts.gz"
        b = "kanz_halph_fi_20240701_080025.fts.gz"
        rows = slots({a: "1" * 64})
        self.assertEqual(len(rows), 620)
        self.assertTrue(rows[0]["url"].endswith(a))
        self.assertIsNone(rows[1]["url"])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            slots({a: "1" * 64, b: "2" * 64})
        with self.assertRaisesRegex(ValueError, "invalid"):
            slots({a.replace("0701", "0700"): "1" * 64})

    def test_ties_minimum_and_magnitude(self):
        from tools.july_controls import paired

        self.assertFalse(paired([0.] * 30)["passes"])
        self.assertFalse(paired([1.] * 11 + [0.])["passes"])
        self.assertTrue(paired([1.] * 12)["passes"])
        self.assertFalse(paired([1.] * 12 + [-15.])["passes"])
        self.assertEqual(paired([1., 2., 3.])["leave_one_day_out"], [1.5, 2.5])

    def test_empty_test_and_overlap(self):
        from tools.july_controls import study

        self.assertEqual(study([], [])["status"], "insufficient_data")
        row = {"status": "ok", "sha256": "a" * 64}
        with self.assertRaisesRegex(ValueError, "overlapping"):
            study([{**row, "day": "2024-06-17"}], [{**row, "day": "2024-07-01"}])
