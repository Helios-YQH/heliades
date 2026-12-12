import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from tools.cv_archive import choose, fetch

EXTRAS = all(importlib.util.find_spec(p) for p in ("numpy", "astropy", "quickjs"))


class DownloadTests(unittest.TestCase):
    def test_nominal_time_and_ties(self):
        day = "20230305"
        names = ["055957L", "060054U", "054000L", "054001U", "060105U", "062000L"]
        listing = " ".join(f'href="{day}{n}h.fits.fz"' for n in names)
        self.assertEqual(choose(day, listing), [day + n + "h.fits.fz" for n in names[:2]])
        self.assertEqual(choose(day, listing.replace("Uh.", "Ch.")), [])
        with self.assertRaises(ValueError):
            choose(day, "empty")

    def test_cached_mutation_and_filename(self):
        with tempfile.TemporaryDirectory() as directory:
            f = Path(directory)
            name = "20230305060100Lh.fits.fz"
            (f / name).write_bytes(b"changed")
            for file in (name, "../invalid"):
                with self.assertRaises(ValueError):
                    fetch(f, "20230305", {file: "f" * 64})


@unittest.skipUnless(EXTRAS, "survey extra")
class VisionTests(unittest.TestCase):
    def setUp(self):
        import numpy as np

        self.np = np
        self.frames = np.zeros((2, 96, 96))
        self.frames[0, 25, 40] = 1
        self.frames[1, 40, 25] = 1

    def test_numeric_worker_without_io_or_clock(self):
        from heliades.cv import features

        values = features(
            'let n=96;return [p.length,n,+(typeof process==="undefined"),+(typeof Date==="undefined"),+(typeof fetch==="undefined")];',
            self.frames,
        )
        self.assertEqual(values[0].tolist(), [9216, 96, 1, 1, 1])
        self.assertEqual(features("return [n];", self.frames).tolist(), [[96], [96]])
        for body in (
            "return [NaN];",
            "return [true];",
            "return new Array(257).fill(1);",
            "while(true){}",
            "return p[2440]?[1]:[1,2];",
        ):
            with self.assertRaises(ValueError):
                features(body, self.frames)

    def test_bidirectional_scoring_and_ties(self):
        from heliades.cv import month_scores

        a = self.np.eye(5)
        ids = [[0, 1], [2, 3, 4]]
        self.assertEqual(month_scores(a, a, ids), [1, 1])
        self.assertEqual(month_scores(a, a[[1, 0, 3, 4, 2]], ids), [0, 0])
        self.np.testing.assert_allclose(month_scores(a * 0, a * 0, ids), [0.5, 1 / 3])
        with self.assertRaises(ValueError):
            month_scores(a, a, [[0, 0]])

    def test_rotation_is_applied_to_ud_only(self):
        from heliades.cv import baseline, score, stress

        a = self.frames
        applied = stress(a)
        self.assertAlmostEqual(applied[0, 70, 55], 0.25)
        self.assertEqual(a[0, 25, 40], 1)
        np = self.np
        for name in ("symmetric", "radial_symmetric"):
            np.testing.assert_allclose(baseline(name, a), baseline(name, a[:, ::-1, ::-1]))
        res = score({"images": np.stack([a, a], axis=1), "groups": [[0, 1]]}, reference="pixels")
        self.assertEqual(res["normal"], 1.0)
        self.assertEqual(res["stress"], 0.5)

    def test_model_never_receives_holdout(self):
        from heliades.cv_agent import train
        from heliades.cv_revision import run

        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            for data in ({"split": "test"}, {"split": "dev", "dates": ["20240105"]}):
                with self.assertRaises(ValueError):
                    train(data, folder, lambda _: self.fail())
                with self.assertRaises(ValueError):
                    run(data, folder, folder, lambda _: self.fail())

    def test_comparison_and_freeze_guard(self):
        from heliades.cv import compare
        from tools.cv_benchmark import REFERENCES, evaluate, lock

        cmp = compare({"by_month": [(1, 1), (0.5, 1)]}, {"by_month": [(1, 1), (0.5, 0)]})
        self.assertEqual((cmp["ties"], cmp["wins"], cmp["p_one_sided"]), (1, 1, 0.5))
        props = {"scripts": {"open-direct": {"script": "return [0];"}}}
        val = {"scores": {k: {"balanced": 0.8} for k in (*REFERENCES, "open-direct")}}
        seal = lock(props, val)
        props["scripts"]["open-direct"]["script"] = "return [42];"
        with self.assertRaisesRegex(ValueError, "changed"):
            evaluate(None, props, val, seal)

    def test_second_pass_requires_a_completed_script(self):
        from heliades.cv_revision import revise

        ctr = []

        def call(messages):
            ctr.append(messages)
            action = (
                {"id": "invented", "limitation": "fake"}
                if len(ctr) == 3
                else {"hypothesis": "signal", "script": "return [n];"}
            )
            return json.dumps(action), {"prompt_tokens": 1, "completion_tokens": 1}

        data = {
            "images": self.np.stack([self.frames] * 2, axis=1),
            "groups": [[0, 1]],
            "source": "dev",
        }
        with tempfile.TemporaryDirectory() as directory:
            name = "open-direct"
            record = {"turns": []}
            result = revise(name, record, data, Path(directory), call)
            self.assertEqual(result["status"], "invalid_decision")
            self.assertNotIn("winner", result)
            self.assertNotIn("best_script", ctr[-1][-1]["content"])
            self.assertEqual(revise(name, record, data, Path(directory), call), result)
            self.assertEqual(len(ctr), 3)
