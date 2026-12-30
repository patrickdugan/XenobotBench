import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.review_triage import citation_flags, queue
from xenobotbench.review.arena import episodes, oracle
from xenobotbench.review.harness import encode, lines, parse_answers, responses
from xenobotbench.review.metrics import score_one
from xenobotbench.review_audit import comparisons, fit, models, predict_one
from xenobotbench.review_audit.__main__ import predict
from xenobotbench.review_audit.challenge import probes
from xenobotbench.review_audit.study import histories, paired

REVIEW = Path(__file__).resolve().parents[1] / "evidence/review"


class AuditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old, cls.new = models(REVIEW)
        cls.probes = probes()

    def test_same_training_rows_and_width(self):
        self.assertEqual(self.old["n"], self.new["n"])
        self.assertEqual(self.old["features"][:-3], self.new["features"][:-3])
        self.assertEqual(len(self.old["features"]), len(self.new["features"]))
        self.assertEqual(encode(fit()), (REVIEW / "robustness/model.json").read_bytes())

    def test_comparisons_and_inference_have_no_labels(self):
        with patch("xenobotbench.review_audit.audit", side_effect=AssertionError):
            for c in self.probes:
                if c.phase in ("lower_touches", "upper_touches"):
                    packet = c.packet
                    x = comparisons(packet["question"], packet["reports"][0], packet["reports"])
                    self.assertEqual(x[-3:], [0, 0, 1])
                    self.assertEqual(predict_one(self.new, packet)[0]["finding"], "includes_one")

    def test_paired_whole_studies(self):
        cs = episodes(9, "test", 1)
        correct = [score_one(c, oracle(c.packet)) for c in cs]
        wrong = list(correct)
        wrong[0] = {**correct[0], "unsupported": True, "exact": False}
        result = paired(wrong, correct, 1, reps=20)
        self.assertEqual(result["any_unsupported_history"]["paired_95_pp"], [-100, -100])
        self.assertAlmostEqual(result["exact_view"]["delta_pp"], 100 / 3, places=4)
        with self.assertRaises(ValueError):
            paired(wrong[:-1], correct[:-1], 1)
        with self.assertRaises(ValueError):
            paired(wrong, list(reversed(correct)), 1)

    @patch("xenobotbench.review_audit.study.N", 8)
    def test_disjoint(self):
        histories_by_panel = [{c.root for c in cs} for _, _, cs in histories(809)]
        self.assertEqual(list(map(len, histories_by_panel)), [64, 64])
        self.assertFalse(histories_by_panel[0] & histories_by_panel[1])
        with self.assertRaises(ValueError):
            list(histories(-1))

    def test_review_queue_keeps_model_errors(self):
        req = lines({"id": c.uid, "messages": c.messages()} for c in self.probes)
        with tempfile.TemporaryDirectory() as tmp:
            name = Path(tmp) / "blind"
            replies = Path(tmp) / "answers"
            name.write_bytes(req)
            predict(REVIEW / "robustness/model.json", name, replies)
            data = replies.read_bytes()
            answers = parse_answers(data)
            result = queue(req, data)
            self.assertFalse(result["clinical_release"])
            self.assertTrue(result["all_require_human_review"])
            self.assertEqual(len(result["pending"]), 28)
            first = [r["id"] for r in result["pending"] if r["flags"]]
            self.assertEqual(len(first), 4)
            for c in self.probes:
                if not score_one(c, answers[c.uid])["exact"]:
                    self.assertIn(c.uid, first)
            self.assertEqual(data, replies.read_bytes())
            with self.assertRaises(ValueError):
                queue(req + req, data)
            with self.assertRaises(ValueError):
                predict(name, name, Path(tmp) / "bad")
            with self.assertRaises(ValueError):
                queue(req, responses({}))

    def test_missing_source_is_not_stamped_correct(self):
        packet = self.probes[1].packet
        self.assertEqual(
            citation_flags(packet, {"finding": "supported", "cite": ["ghost"]}), ["unknown_citation"]
        )
        self.assertIn("unmatched_layer", citation_flags(packet, {"finding": "supported", "cite": ["a"]}))
        self.assertIn("inconsistent_response", citation_flags(packet, {"finding": "supported", "cite": []}))

    def test_retrospective_queue_counts(self):
        for split, _, cs in histories(809):
            flagged = wrong = missed = 0
            for c in cs:
                answer = predict_one(self.new, c.packet)[0]
                priority = bool(citation_flags(c.packet, answer))
                error = not score_one(c, answer)["exact"]
                flagged += priority
                wrong += error
                missed += error and not priority
            n = {"test": 62, "shift": 83}[split]
            self.assertEqual((flagged, wrong, missed), (n, n, 0))
        # Correct provenance with a wrong conclusion is outside this screen.
        c = self.probes[1]
        bad = {"finding": "contradicted", "cite": ["c"]}
        self.assertFalse(score_one(c, bad)["exact"])
        self.assertEqual(citation_flags(c.packet, bad), [])
