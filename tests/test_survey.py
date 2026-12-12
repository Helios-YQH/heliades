import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from heliades.data import write_json
from heliades.survey import COLUMNS, code, cohort, explore, measure, validate

HAS_IMAGE = bool(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"))


def fixture(path, year, reverse=False):
    rows = []
    for m in range(1, 13):
        for d in [2, 17]:
            day = f"{year}-{m:02d}-{d:02d}"
            r = {key: 0.001 * d for key in COLUMNS}
            if reverse:
                r["dark_fraction"] = 0.1 - r["dark_fraction"]
            rows.append(
                dict(
                    r,
                    date=day,
                    site="LE",
                    utc=day + "T02:00:00",
                    status="ok",
                    sha256=f"{year * 10000 + m * 100 + d:064x}",
                )
            )
    write_json(path, rows)
    return rows


def mock_actions(*actions):
    output = iter(actions)

    def invoke(messages):
        return json.dumps(next(output)), {"prompt_tokens": 30, "completion_tokens": 12}

    return invoke


class SurveyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.a, self.b, self.c, self.out, self.db = [
            self.root / p for p in ("a", "b", "c", "out", "db")
        ]
        fixture(self.a, 2023)
        fixture(self.b, 2024, reverse=True)
        fixture(self.c, 2025)

    def test_reject_bad_slot_duplicates_and_wrong_year(self):
        with self.assertRaises(ValueError):
            cohort(self.b, 2023)
        for field, value in (
            ("site", "XX"),
            ("status", "error"),
            ("utc", "2023-01-02T05:10:00"),
            ("bright_fraction", 1.1),
            ("sha256", "bad"),
        ):
            rows = fixture(self.a, 2023)
            rows[0][field] = value
            write_json(self.a, rows)
            with self.assertRaises(ValueError):
                cohort(self.a, 2023)
        rows = fixture(self.a, 2023)
        rows[0]["sha256"] = rows[1]["sha256"]
        write_json(self.a, rows)
        with self.assertRaises(ValueError):
            cohort(self.a, 2023)

    def test_pairing_never_crosses_years_or_counts_ties(self):
        rows = cohort(self.a, 2023) + cohort(self.b, 2024)
        rows[0]["sharpness"] = rows[1]["sharpness"]
        result = measure(rows[:-1], "sharpness", "dark_fraction")
        self.assertEqual([result[k] for k in ("positive", "negative", "tied")], [11, 11, 1])
        with self.assertRaises(ValueError):
            measure(rows, "sharpness", "sky_brightness")

    def test_frozen_protocol_and_direction_reversal(self):
        self.assertEqual(explore(self.a, self.out, "fixed", None), "frozen")
        r = validate(self.b, self.out, self.db)
        self.assertEqual(r["status"], "opposite_direction_descriptive")
        self.assertEqual(r["one_sided_p"], 1)
        self.assertEqual(validate(self.b, self.out, self.db), r)
        with self.assertRaises(FileExistsError):
            explore(self.a, self.out, "fixed", None)
        with (self.out / "protocol.json").open("a") as f:
            f.write(" ")
        with self.assertRaisesRegex(ValueError, "mismatch"):
            validate(self.b, self.out, self.db)

    def test_two_year_exploration_and_single_use(self):
        explore(self.b, self.out, "fixed", None, self.a)
        with self.assertRaises(ValueError):
            validate(self.b, self.out, self.db)
        r = validate(self.c, self.out, self.db)
        self.assertEqual(r["one_sided_p"], 1 / 4096)
        self.assertEqual(r["status"], "supported_within_scope")
        alt = self.root / "alt"
        explore(self.b, alt, "fixed", None, self.a)
        fixture(self.c, 2025, reverse=True)
        with self.assertRaisesRegex(ValueError, "consumed"):
            validate(self.c, alt, self.db)
        self.assertFalse((alt / "validation.json").exists())

    def test_model_must_compare_and_cite_completed_evidence(self):
        q = {"action": "measure", "x": "bright_fraction", "y": "dark_fraction"}
        decision = dict(
            q,
            action="freeze",
            direction="positive",
            question="Does it persist?",
            limitation="Contrast",
            evidence=["T1", "T2"],
        )
        call = mock_actions(
            q, q, decision, dict(q, y="sharpness"), dict(decision, evidence=["T1", "T4"])
        )
        self.assertEqual(explore(self.a, self.out, "research", call), "frozen")
        log = json.loads((self.out / "trajectory.json").read_text())
        self.assertIn("distinct comparison", log["turns"][2]["error"])

    def test_no_model_access_for_wrong_split_or_provider_retry(self):
        def fail(_):
            raise ValueError("request failed")

        with self.assertRaises(ValueError):
            explore(self.c, self.out, "research", fail)
        self.assertFalse(self.out.exists())
        self.assertEqual(explore(self.a, self.out, "research", fail), "provider_error")
        rec = json.loads((self.out / "trajectory.json").read_text())
        self.assertTrue(rec["billing_unknown"])
        self.assertEqual(len(rec["turns"]), 1)

    @unittest.skipUnless(importlib.util.find_spec("quickjs"), "survey extra")
    def test_code_tool(self):
        self.assertEqual(
            code([1, 2], "return [rows.length, typeof process, typeof fetch];"),
            [2, "undefined", "undefined"],
        )
        with self.assertRaises(ValueError):
            code([], "return 'a'.repeat(2000);")
        with self.assertRaises(ValueError):
            code([], "while(true){}")


@unittest.skipUnless(HAS_IMAGE, "survey extra")
class ImageTests(unittest.TestCase):
    def records(self, day):
        return [
            {
                "day": day,
                "minute": m,
                "utc": f"{day}T08:{m:02d}:0{s}",
                "band": band,
                "gradient": 0.1 * (m + s),
                "status": "ok",
            }
            for m in range(6)
            for s, band in enumerate(("ha", "wl"))
        ]

    def test_identical_rows_and_chronological_holdout(self):
        from tools.kso_pairs import evaluate, matched

        early, late = self.records("2024-06-17"), self.records("2024-06-21")
        pairs, samples = matched(early)
        self.assertEqual((len(pairs), len(samples)), (6, 3))
        self.assertEqual(samples[0]["lag"], 0.1)
        self.assertEqual(evaluate(early)["status"], "insufficient_days")
        self.assertEqual(evaluate(late, early)["n"], 3)
        self.assertEqual(len(matched(early[2:] + late)[1]), 5)
        with self.assertRaises(ValueError):
            evaluate(early, early)
        with self.assertRaises(ValueError):
            matched(early + early)

    def test_followup_cannot_close_on_invented_results(self):
        from tools.gong_followup import followup

        close = {
            "action": "close",
            "evidence": ["D1"],
            "lesson": "scope",
            "next_question": "what",
            "limitation": "limits",
        }
        with tempfile.TemporaryDirectory() as folder:
            state = followup(
                {},
                Path(folder) / "out",
                mock_actions(
                    close, {"action": "diagnose", "name": "radius"}, dict(close, evidence=["D2"])
                ),
                lambda name: [name],
            )
        self.assertEqual(state["scope"], "post_hoc_only")
        self.assertIn("error", state["turns"][0])
        self.assertEqual(state["status"], "closed")

    def test_cycle_freezes_before_opening_holdout_and_recovers(self):
        from tools.survey_cycle import cycle

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            out = root / "study"
            fixture(root / "exploration.json", 2023)
            fixture(root / "confirmation.json", 2024)
            calls = []

            def call(messages):
                self.assertFalse((out / "fixed" / "validation.json").exists())
                calls.append(messages)
                if len(calls) == 2:
                    fixture(root / "prospective.json", 2025)
                return '{"action":"abstain","reason":"weak evidence"}', {
                    "prompt_tokens": 10,
                    "completion_tokens": 3,
                }

            results = cycle(root, out, call)
            self.assertEqual(results["arms"]["fixed"]["validation"]["matches"], 12)
            self.assertEqual(results["arms"]["coding"]["status"], "abstained")
            self.assertEqual(cycle(root, out, call), results)
            self.assertEqual(len(calls), 2)
            fixture(root / "confirmation.json", 2024, reverse=True)
            with self.assertRaisesRegex(ValueError, "different scope"):
                cycle(root, out, call)
