import unittest

from heliades.review import Reviewer


class ReviewerTests(unittest.TestCase):
    def test_only_shared_policy_reuses_another_topics_history(self):
        menu = ["blur", "center"]
        shared = Reviewer()
        local = Reviewer(False)
        for model in (shared, local):
            self.assertEqual(model.pick("a", menu), "blur")
            model.observe("a", "blur", 0.2, 0.2)
            self.assertEqual(model.pick("a", menu), "center")
            model.observe("a", "center", 0.3, 0.6)
        self.assertEqual(shared.pick("b", menu), "center")
        self.assertEqual(local.pick("b", menu), "blur")
        self.assertEqual(shared.pick("b", ["blur"]), "blur")

    def test_no_reward_for_favoring_a_sign(self):
        r = Reviewer()
        with self.assertRaises(ValueError):
            r.pick("id", [])
        with self.assertRaises(ValueError):
            r.observe("id", "a", float("nan"), 1)
        r.observe("id", "a", 0, 1)
        r.observe("id", "b", 1, 0)
        self.assertEqual(r.pick("id", ["a", "b"]), "a")
        self.assertEqual(r.pick("id", ["b", "a"]), "b")
