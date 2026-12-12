import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from heliades.lab_papers import pages, search
from heliades.survey import digest
from tools.cv_archive import DAYS, FOLLOWUP, TRANSFER, choose

LAB = all(importlib.util.find_spec(p) for p in ("numpy", "astropy", "scipy", "cv2"))
CORPUS = [("paper", 1, "morphology"), ("paper", 2, "seeing contrast"), ("other", 3, "seeing")]
if LAB:
    import numpy as np

    from heliades.lab_agent import study
    from heliades.lab_math import compile_formula, fields, scope
    from heliades.lab_retry import memory_record, retry
    from heliades.lab_stats import concordance, simpler_control
    from tools.lab_audit import compare
    from tools.lab_checks import fingerprint
    from tools.lab_controls import perturbations
    from tools.lab_evaluate import BASELINES, residuals, seal
    from tools.lab_evaluate import choose as select
    from tools.lab_followup import SIMPLE, paired


class ArchiveTests(unittest.TestCase):
    def test_search(self):
        hits = search(CORPUS, "seeing seeing")
        self.assertEqual(
            {(h["id"], h["page_digest"]) for h in hits},
            {("other#p3", digest("seeing")), ("paper#p2", digest("seeing contrast"))},
        )
        self.assertEqual(len(search(CORPUS, "morphology seeing")), 2)
        with self.assertRaises(ValueError):
            search([], "123")
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(ValueError):
            list(pages(Path(folder), {"../1": {}}))

    def test_dates(self):
        self.assertFalse(set(DAYS) & set(TRANSFER))
        self.assertFalse((set(TRANSFER) | set(DAYS)) & set(FOLLOWUP))
        self.assertEqual(len(set(FOLLOWUP)), 140)
        day = "20231104"
        names = [day + t + "h.fits.fz" for t in ("175950B", "175930C", "175959L", "180100C")]
        html = " ".join(f'href="{n}"' for n in names)
        self.assertEqual(choose(day, html, "BC", 18), names[:2])
        self.assertEqual(choose(day, html), [])
        self.assertEqual(choose(day, html.replace(names[1], ""), "BC", 18), [])


@unittest.skipUnless(LAB, "requires lab extra")
class LabTests(unittest.TestCase):
    def test_expressions(self):
        image = np.ones((300, 300))
        image[150, 150:156] = 0.5
        env = fields(image)
        np.testing.assert_allclose(fields(image * 3)["z"], env["z"])
        self.assertEqual(compile_formula("result=area(z<-0.3,6)")(env), 6)
        self.assertEqual(compile_formula("result=count(z<-0.3,7)")(env), 0)
        cast = compile_formula("result=mean((z[disk]<-0.3).astype(float))")
        self.assertEqual(cast(env), 6 / env["disk"].sum())
        for code in (
            "result=mean(z.astype(object))",
            "result=mean(z.astype(float,copy=False))",
            "result=mean(z.flatten())",
            "import os",
            "result=open(1)",
            "result=I.shape",
            "disk=1\nresult=0",
            "result=gauss(I,16)",
            "result=I[0]",
            "result=1/0",
            "result=z",
            "result=x=0",
            "result=count(z)",
            "result=2**99",
            "s=1\n" * 13 + "result=s",
        ):
            with self.subTest(code=code), self.assertRaises(ValueError):
                compile_formula(code)(env)
        with self.assertRaises(ValueError):
            fields(image * np.nan)

    def test_interventions_and_scope(self):
        image = np.ones((300, 300))
        variants = perturbations(image, 0.33)
        self.assertEqual(len(variants), 4)
        for v in variants.values():
            self.assertEqual(np.count_nonzero(v != 1), 120)
        self.assertTrue(np.all(image == 1))
        flags = scope("filament curvature under 2 arcseconds")
        self.assertEqual(len(flags["flags"]), 3)
        self.assertEqual(scope("mean")["claim"], "order_of_numeric_proxy_only")

    def test_simplification_removes_segmentation(self):
        raw = "a=gauss(z,8)\nb=gauss(z,2)\nresult=count(a>b,6)"
        self.assertEqual(simpler_control(raw), SIMPLE)
        self.assertEqual(simpler_control("result=mean(z[disk])"), "result=std(z[disk])")
        self.assertEqual(
            simpler_control("result=mean(gauss(z,1))"), "result=std(gauss(z,1.0)[disk])"
        )

    def test_exact_null(self):
        dates = ["20230101", "20230103", "20230201", "20230202", "20230203", "20230304"]
        result = concordance(dates, [[x, x] for x in range(6)])
        self.assertEqual(result["wins"], 4)
        self.assertAlmostEqual(result["p"], 1 / 12)
        ties = concordance(dates, [[0, x] for x in range(6)])
        self.assertEqual((ties["p"], ties["score"], ties["ties"]), (1, 0.5, 4))
        for days in (dates[:1], dates[:1] * 2, [f"2023050{i}" for i in range(1, 6)]):
            with self.assertRaises(ValueError):
                concordance(days, [[1, 1]] * len(days))

    def test_fingerprint_changes_with_array(self):
        image = np.ones((3, 3), dtype=np.float32)
        record = {"img": image, "site": "LE"}
        stamp = fingerprint(record)
        self.assertEqual(stamp, fingerprint(dict(reversed(record.items()))))
        image[0, 0] = 2
        self.assertNotEqual(stamp, fingerprint(record))

    def test_whole_month_pairs(self):
        a = {str(i): [3, 0, 0] for i in range(13)}
        b = {k: [0, 3, 0] for k in a}
        b["0"] = a["0"]
        result = paired(a, b)
        self.assertEqual(result["month_wins_losses_ties"], [12, 0, 1])
        self.assertAlmostEqual(result["p"], 2**-12)
        self.assertEqual(result["status"], "more_monthly_wins")
        self.assertEqual(paired(a, a)["status"], "insufficient")
        with self.assertRaises(ValueError):
            compare(a, {"1": [0, 3, 0]})
        with self.assertRaises(ValueError):
            compare(a, {**a, "0": [0, 2, 0]})

    def test_ranking_and_seal(self):
        def score(x, y):
            return {
                "constant": False,
                "aligned": {"score": x, "months": {}},
                "blur": {"score": y, "months": {}},
            }

        runs = {k: score(0.6, 0.6) for k in BASELINES}
        runs.update(a=score(0.9, 0.5), b=score(0.7, 0.7), c=score(0.8, 0.7))
        s = {"source": "abc", "scores": runs}
        self.assertEqual(select(s, ["c", "b", "a"]), "b")
        self.assertNotEqual(seal(s, {"a": 1}), seal(s, {"a": 2}))
        runs["a"]["constant"] = True
        with self.assertRaises(ValueError):
            select(s, ["a"])

    def test_nuisance_fit_excludes_scored_year(self):
        values = np.array([[1.0, 2.0]] * 4 + [[3.0, 5.0]] * 4)
        dates = ["2022"] * 4 + ["2023"] * 4
        out = residuals(values, np.zeros((8, 2, 2)), dates)
        np.testing.assert_allclose(out, [[-2, -3]] * 4 + [[2, 3]] * 4)

    def test_repair_and_resume(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            usage = {"prompt_tokens": 10, "completion_tokens": 15}
            responses = [
                {"query": "seeing", "question": "2 arcsec mottles"},
                {"page": 99, "code": "result=0", "risk": "seeing"},
                {"flaw": "bad page", "alternative": "change reference"},
                {"page": 1, "code": "result=mean(z[disk])", "risk": "seeing"},
                {"id": "revised", "limitation": "no labels", "next": "blur"},
            ]
            call = Mock(side_effect=[(json.dumps(r), usage) for r in responses])
            counts = {"score": 0.75, "wins": 1, "losses": 0, "ties": 1}
            run = Mock(
                return_value={"aligned": counts, "blur": counts, "macro": 0.75, "constant": False}
            )
            args = ("b", [], "input", out, CORPUS, run, [], call)
            record = retry(*args)
            self.assertEqual(record["status"], "frozen")
            self.assertEqual(run.call_count, 2)
            self.assertIn("page", memory_record(record)["lessons"][0])
            self.assertIn(
                "below_development_pixel_scale", record["trials"]["revised"]["scope"]["flags"]
            )
            self.assertEqual(record, retry(*args))
            self.assertEqual(call.call_count, 5)
            with self.assertRaises(ValueError):
                retry("b", [], "changed", out, CORPUS, run, [], call)

    def test_missing_reference_cannot_be_scored(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            usage = {"prompt_tokens": 20, "completion_tokens": 30}
            bad = {
                "question": "area",
                "motivation": "test",
                "risk": "seeing",
                "reference": "unseen",
                "code": "result=1",
            }
            call = Mock(
                side_effect=[
                    (json.dumps(item), usage) for item in ({"query": "seeing"}, bad, {}, bad)
                ]
            )
            run = Mock()
            record = study("a", "input", out, CORPUS, run, [], call)
            self.assertEqual(record["status"], "no_valid_program")
            self.assertIn("cite", record["trials"]["revised"]["error"])
            run.assert_not_called()

    def test_timeout_is_not_retried(self):
        with tempfile.TemporaryDirectory() as d:
            call = Mock(side_effect=TimeoutError)
            args = ("a", "input", Path(d), CORPUS, Mock(), [], call)
            self.assertTrue(study(*args)["billing_unknown"])
            self.assertEqual(study(*args)["status"], "provider_error")
            self.assertEqual(call.call_count, 1)
