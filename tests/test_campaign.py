import importlib.util
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from heliades.campaign import (
    MONTHS,
    REFERENCE,
    create_project,
    overview,
    release,
    state,
    topics,
)
from heliades.journal import Journal

LAB = all(importlib.util.find_spec(p) for p in ("numpy", "astropy", "scipy", "cv2"))


class JournalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "desk.sqlite"

    def test_reserve_before_call(self):
        j = Journal(self.path, {"budget_micro_usd": 10000})

        def interrupted(messages):
            self.assertEqual(j.spending()["pending"], {"first": 6000})
            raise TimeoutError

        with self.assertRaises(TimeoutError):
            j.request("first", [], interrupted, lambda u: 0)
        j = Journal(self.path, j.design)
        for label in ["first", "second"]:
            with self.assertRaises(ValueError):
                j.request(label, [], interrupted, lambda u: 0)

    def test_replay_bills_once(self):
        j = Journal(self.path, {"budget_micro_usd": 8000})
        provider = Mock(return_value=("{}", {"tokens": 1}))
        result = j.request("q", [], provider, lambda u: 0.001)
        self.assertEqual(result, j.request("q", [], provider, lambda u: 0.001))
        self.assertEqual(provider.call_count, 1)
        self.assertEqual(j.spending()["paid_micro_usd"], 1000)
        with self.assertRaises(ValueError):
            j.request("q", [1], provider, lambda u: 0.0)
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE calls SET cost=0")
        with self.assertRaises(ValueError):
            j.spending()

    def test_stale_writer_and_tamper(self):
        j = Journal(self.path, {"name": "survey"})
        root = j.events()[0]["seal"]
        first = j.append("a", [1], root)
        self.assertEqual(first, j.append("a", [1], root))
        with self.assertRaises(ValueError):
            j.append("a", [2], root)
        with self.assertRaises(ValueError):
            j.append("b", [2], root)
        with self.assertRaises(ValueError):
            Journal(self.path, {"name": "other"})
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE events SET body='{}' WHERE seq=1")
        with self.assertRaises(ValueError):
            j.events()

    def project(self):
        j = create_project(self.path, "data", "research", "contrast", "policy", "bank")
        j.append(
            "propose/base",
            {"accepted": {k: {"code": v} for k, v in REFERENCE.items()}},
            j.events()[-1]["seal"],
        )
        return j

    def test_interrupted_release(self):
        j = self.project()

        def fail(month):
            self.assertEqual(j.events()[-1]["name"], "freeze/" + month)
            raise OSError

        with self.assertRaises(OSError):
            release(j, MONTHS[0], fail, None)
        sealed = j.events()[-1]
        j = Journal(self.path, j.design)
        reader = lambda month: {"month": month, "ids": ["day"], "source": "archive"}
        release(j, MONTHS[0], reader, None)
        self.assertEqual(sealed, j.events()[-2])
        self.assertEqual(overview(j.events())["missing"], 3)
        with self.assertRaises(ValueError):
            release(j, MONTHS[0], reader, None)
        with self.assertRaises(ValueError):
            release(j, MONTHS[2], reader, None)
        with self.assertRaises(ValueError):
            release(j, MONTHS[1], reader, None)

    def test_pressure_run(self):
        j = self.project()
        for i, month in enumerate(MONTHS):

            def read(m):
                return {"ids": [m + "05", m + "12"], "month": m, "source": "fake"}

            def measure(batch, code, year=i // 12):
                return {"score": int(year < 2), "blur": 0.6, "pairs": 1, "ties": 0, "simple": 0.5}

            release(j, month, read, measure)
        summary = overview(j.events())
        self.assertEqual(summary["scored"], 144)
        self.assertEqual(len(topics(j.events())), 10)
        self.assertGreater(summary["states"].get("recheck", 0), 0)

    def test_state_change(self):
        result = {"score": 1, "blur": 1, "ties": 0, "pairs": 1, "simple": 1}
        self.assertEqual(state([result] * 3), "retain")
        self.assertEqual(state([result] * 3 + [{**result, "score": 0}] * 3), "recheck")
        self.assertEqual(state([{**result, "score": 0.7}] * 3), "simplify")

    @unittest.skipUnless(LAB, "requires lab")
    def test_model_can_abstain_and_bad_code_isolated(self):
        from heliades.investigator import normalize, parse

        hits = [{"id": "paper#p1", "page_digest": "ok"}]
        sample = {
            "question": "disk variability",
            "risk": "seeing",
            "page": 1,
            "code": "result=std(z[disk])",
        }
        ok, errors = normalize(
            [sample, {**sample, "page": 0}, {**sample, "code": "result=open(1)"}], hits, {}, 2022
        )
        self.assertEqual(len(ok), 1)
        self.assertEqual(len(errors), 2)
        self.assertEqual(parse("[]"), {})
        self.assertEqual(parse('{"x":NaN}'), {})

    @unittest.skipUnless(LAB, "requires lab")
    def test_single_month_observations(self):
        import numpy as np

        from heliades.measurements import MonthlyImages

        dates = np.array(["20220104", "20220111", "20220204"])
        frames = np.random.default_rng(5).normal(1, 0.03, (3, 2, 300, 300))
        tool = MonthlyImages({"dates": dates, "images": frames}, "snapshot")
        block = tool.read("202201")
        self.assertEqual(block["ids"], dates[:2].tolist())
        r = tool.measure(block, REFERENCE["area"])
        self.assertEqual(r["pairs"], 1)
        self.assertEqual(r["control"], REFERENCE["band"])
        with self.assertRaises(ValueError):
            tool.measure({**block, "ids": dates.tolist()}, REFERENCE["band"])
