"""Phase 6 scoring entry, locked-plan guard and independent recomputation."""

import contextlib
import hashlib
import importlib.util
import io
import json
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

LAB = all(
    importlib.util.find_spec(name) for name in ("numpy", "astropy", "scipy", "cv2")
)
ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "configs/discovery/phase6-plan.json"
PLAN_SHA256 = "b7b62df386ed33bca799417229a96ad13867f95d333c46bc339e41b2996f4ad6"
CONTROL = "result=std((gauss(z,2.0)-gauss(z,8.0))[disk])"
CONFIRMATION_DAYS = [
    f"2021{month:02}{day:02}" for month in (1, 2, 3) for day in (1, 8, 15)
]
DEVELOPMENT_DAYS = ["20190501", "20190508", "20190601"]

if LAB:
    import numpy as np

    from tools import check_phase6, verify_phase6


def write_packet(path, days, seed, split):
    """A small 300 x 300 packet with the same schema as the real packets."""
    rng = np.random.default_rng(seed)
    images = (1.0 + 0.02 * rng.standard_normal((len(days), 2, 300, 300))).astype(
        np.float32
    )
    with Path(path).open("xb") as stream:
        np.savez(
            stream,
            dates=np.array(days, dtype="<U8"),
            images=images,
            split=np.array(split),
            offsets=np.array([12.0] * len(days)),
        )


@unittest.skipUnless(LAB, "requires lab extra")
class Phase6Test(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.plan = self.root / "plan.json"
        self.plan.write_bytes(PLAN.read_bytes())
        self.development = self.root / "dev.npz"
        self.confirmation = self.root / "conf.npz"
        write_packet(self.development, DEVELOPMENT_DAYS, 1, "development")
        write_packet(self.confirmation, CONFIRMATION_DAYS, 2, "confirmation")
        self.registry = self.root / "registry.sqlite"
        self.out = self.root / "out.json"

    def run_entry(self, plan=None, confirmation=None):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = check_phase6.main(
                [
                    "--plan",
                    str(plan or self.plan),
                    "--development",
                    str(self.development),
                    "--confirmation",
                    str(confirmation or self.confirmation),
                    "--registry",
                    str(self.registry),
                    "--out",
                    str(self.out),
                ]
            )
        self.stdout = stdout.getvalue()
        return code

    def test_main_entry_writes_expected_record(self):
        self.assertEqual(self.run_entry(), 0)
        report = json.loads(self.out.read_text())
        expected = {
            "plan_sha256",
            "development_sha256",
            "confirmation_sha256",
            "packet",
            "protocol",
            "rule",
            "coverage",
            "groups",
            "wins",
            "losses",
            "ties",
            "mean_effect",
            "p_one_sided",
            "status",
            "measurements",
            "sensitivity",
        }
        self.assertLessEqual(expected, set(report))
        self.assertEqual(report["plan_sha256"], PLAN_SHA256)
        self.assertEqual(
            report["confirmation_sha256"],
            hashlib.sha256(self.confirmation.read_bytes()).hexdigest(),
        )
        self.assertEqual(report["plan_formula"], json.loads(PLAN.read_text())["formula"])
        self.assertEqual(report["groups"], 3)
        self.assertEqual(
            sorted(report["measurements"]), ["202101", "202102", "202103"]
        )
        for month, row in report["measurements"].items():
            self.assertEqual(
                row["dates"],
                [day for day in CONFIRMATION_DAYS if day.startswith(month)],
            )
            self.assertEqual(len(row["aligned"]), 2)
            self.assertEqual(len(row["blurred"]), 2)
            self.assertAlmostEqual(
                row["effect"], row["aligned"][0] - row["aligned"][1], places=15
            )
        self.assertEqual(
            report["wins"] + report["losses"] + report["ties"], report["groups"]
        )
        self.assertEqual(report["status"], "insufficient_data")
        self.assertEqual(report["rule"]["baseline"], CONTROL)
        self.assertEqual(report["rule"]["minimum_non_tied_groups"], 12)
        self.assertEqual(report["rule"]["one_sided_alpha"], 0.05)
        self.assertEqual(report["rule"]["tie_tolerance"], 1e-12)
        self.assertEqual(report["coverage"]["expected_dates"], 96)
        self.assertEqual(report["coverage"]["paired_dates"], len(CONFIRMATION_DAYS))
        self.assertEqual(report["coverage"]["pair_offset_seconds"]["max"], 12.0)
        self.assertEqual(sorted(report["coverage"]["missing_dates"]), report["coverage"]["missing_dates"])
        self.assertIn("plan_sha256", json.loads(self.stdout))
        # The same packet may be retried, but not re-reserved for a new protocol.
        self.assertEqual(self.run_entry(), 0)
        with sqlite3.connect(self.registry) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM consumed").fetchone()[0], 1)

    def test_plan_sha_mismatch_rejected(self):
        plan = json.loads(self.plan.read_text())
        plan["formula"] += " "
        tampered = self.root / "tampered.json"
        tampered.write_text(json.dumps(plan))
        with self.assertRaisesRegex(ValueError, "plan SHA-256"):
            self.run_entry(plan=tampered)

    def test_plan_line_endings_keep_locked_digest(self):
        lf = self.root / "lf.json"
        lf.write_bytes(PLAN.read_bytes().replace(b"\r\n", b"\n"))
        crlf = self.root / "crlf.json"
        crlf.write_bytes(lf.read_bytes().replace(b"\n", b"\r\n"))
        for path in (lf, crlf):
            plan, canonical, _ = check_phase6.load_plan(path)
            self.assertEqual(canonical, PLAN_SHA256)
            self.assertEqual(len(plan["days"]), 96)

    def test_confirmation_overlapping_development_rejected(self):
        days = sorted(DEVELOPMENT_DAYS + [CONFIRMATION_DAYS[0]])
        self.development.unlink()
        write_packet(self.development, days, 3, "development")
        with self.assertRaisesRegex(ValueError, "confirmation overlaps development"):
            self.run_entry()

    def test_confirmation_outside_locked_plan_rejected(self):
        days = CONFIRMATION_DAYS[:-1] + ["20210323"]
        self.confirmation.unlink()
        write_packet(self.confirmation, days, 4, "confirmation")
        with self.assertRaisesRegex(ValueError, "not in the locked plan"):
            self.run_entry()

    def test_independent_recompute_matches_primary(self):
        self.assertEqual(self.run_entry(), 0)
        report = json.loads(self.out.read_text())
        verdict = verify_phase6.verify(self.development, self.confirmation, self.out)
        self.assertTrue(verdict["verified"])
        self.assertEqual(verdict["months"], sorted(report["measurements"]))
        for key in ("groups", "wins", "losses", "ties", "status"):
            self.assertEqual(verdict[key], report[key])
        for key in ("mean_effect", "p_one_sided"):
            if report[key] is None:
                self.assertIsNone(verdict[key])
            else:
                self.assertAlmostEqual(verdict[key], report[key], places=12)
        self.assertLessEqual(verdict["max_abs_difference"], 1e-12)
        tampered = json.loads(self.out.read_text())
        month = sorted(tampered["measurements"])[0]
        tampered["measurements"][month]["aligned"][0] += 1e-6
        wrong = self.root / "tampered-out.json"
        wrong.write_text(json.dumps(tampered))
        with self.assertRaisesRegex(ValueError, "differs from the primary result"):
            verify_phase6.verify(self.development, self.confirmation, wrong)

    def test_tie_tolerance_and_half_credit(self):
        summary = verify_phase6.summarize(
            [0.5] * 12 + [1e-13, -1e-13, 1e-12, -1e-12]
        )
        self.assertEqual(
            (summary["groups"], summary["wins"], summary["losses"], summary["ties"]),
            (16, 12, 0, 4),
        )
        self.assertAlmostEqual(summary["p_one_sided"], 2**-12)
        self.assertEqual(summary["status"], "criterion_met")
        tied = verify_phase6.summarize([1e-12, -1e-12, 0.0])
        self.assertEqual((tied["wins"], tied["losses"], tied["ties"]), (0, 0, 3))
        self.assertIsNone(tied["p_one_sided"])
        self.assertEqual(tied["status"], "insufficient_data")
        # A tie at one site earns half credit in the monthly concordance.
        self.assertAlmostEqual(
            verify_phase6.score(
                np.array([1.0, 1.0, 2.0]), np.array([1.0, 2.0, 3.0])
            ),
            5 / 6,
        )
        self.assertEqual(
            verify_phase6.score(np.array([1.0, 1.0]), np.array([2.0, 2.0])), 0.5
        )

    def test_cli_argument_checks(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                check_phase6.main([])
            self.assertEqual(caught.exception.code, 2)
            with self.assertRaises(SystemExit):
                check_phase6.main(["--plan", "x", "--bogus"])
            with self.assertRaises(SystemExit):
                verify_phase6.main([])
        with self.assertRaises(FileNotFoundError):
            self.run_entry(plan=self.root / "missing.json")
