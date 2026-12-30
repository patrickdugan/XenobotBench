import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from xenobotbench.review.arena import audit, episodes, oracle, question, report
from xenobotbench.review.harness import agreement, build, cases, frozen, parse_answers, verify
from xenobotbench.review.metrics import evaluate, score_one, select
from xenobotbench.review.model import train
from xenobotbench.review.published import published


class ReviewTest(unittest.TestCase):
    def test_withdrawal_and_lineage(self):
        q = question("A", "preclinical", "RNA", "change", "report", "summary", "reported")
        old = report(q, "a", "reported")
        gone = dict(old, id="b", revision=2, status="withdrawn")
        other = report(q, "c", "reported", lineage=None)
        packet = {"question": q, "reports": [other, gone, old]}
        self.assertEqual(audit(packet), {"a": "superseded", "b": "withdrawn", "c": "unmatched_lineage"})
        self.assertEqual(oracle(packet), {"finding": "insufficient", "cite": []})
        gone["status"] = "current"
        packet["reports"].append(report(q, "d", "absent"))
        self.assertEqual(oracle(packet), {"finding": "conflict", "cite": ["b", "d"]})
        packet["reports"].append(dict(gone, id="e"))
        with self.assertRaises(ValueError):
            oracle(packet)

    def test_interval(self):
        q = question("A", "human", "function", "test", "odds_ratio", "90 days")
        row = report(q, "a", 1.2, low=1, high=2, design="randomized", level=95, role="primary")

        def label(**kw):
            return oracle({"question": q, "reports": [dict(row, **kw)]})["finding"]

        self.assertEqual(label(), "includes_one")
        self.assertEqual(label(low=1.001), "above_one")
        for change in (
            dict(high=None),
            dict(high=0.9),
            dict(low=0),
            dict(level=90),
            dict(design="single_arm"),
            dict(unit="risk_ratio"),
            dict(role="secondary"),
        ):
            self.assertEqual(label(**change), "insufficient")

    def test_source_limits(self):
        cs = published()
        self.assertEqual(len(cs), 32)
        for c in cs:
            if c.phase in (
                "plate_count_as_donors",
                "same_sample_protein",
                "function_from_pixels",
                "edited_genome_from_expression",
                "library_count_as_donors",
                "patient_benefit",
            ):
                self.assertEqual(oracle(c.packet)["finding"], "insufficient")
        with self.assertRaises(ValueError):
            train(cs)
        with self.assertRaises(ValueError):
            select([score_one(cs[0], {})])

    def test_reject_bad_predictions(self):
        c = published()[0]
        good = oracle(c.packet)
        for change in (
            dict(cite=["invented"]),
            dict(confidence=True),
            dict(extra="recommendation"),
            dict(cite=good["cite"] * 2),
            dict(finding=[]),
        ):
            self.assertFalse(score_one(c, dict(good, **change))["valid"])
        self.assertTrue(score_one(c, dict(good, cite=[]))["unsupported"])
        with self.assertRaises(ValueError):
            parse_answers(b'{"id":"a"}\n{"id":"a"}')
        with self.assertRaises(ValueError):
            evaluate([c], {})

    def test_history(self):
        for a, b in zip(episodes(123, "shift", 24)[1::3], episodes(123, "shift", 24)[2::3], strict=True):
            self.assertEqual(a.root, b.root)
            self.assertEqual(oracle(a.packet), oracle(b.packet))

    def test_disagreement(self):
        cs = published()
        form = {c.uid: oracle(c.packet) for c in cs}
        uid = cs[0].uid
        different = {**form, uid: {"finding": "insufficient", "cite": []}}
        result = agreement(form, different)
        self.assertEqual(result["requires_adjudication"], [uid])
        self.assertLess(result["label_cohen_kappa"], 1)
        self.assertFalse(agreement(form, form)["clinical_release"])
        with self.assertRaises(ValueError):
            agreement({}, form)

    @patch("xenobotbench.review.harness.SIZES", {"train": 24, "dev": 6, "test": 6, "shift": 6})
    def test_blind_replay(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "pack"
            build(folder, 23)
            self.assertEqual(verify(folder), 23)
            fit, dev, held = cases(23)
            self.assertFalse({c.root for c in fit + dev} & {c.root for c in held})
            data = (folder / "blind/requests.jsonl").read_bytes()
            self.assertNotIn(b'"assistant"', data)
            self.assertNotIn(b"PMID", (folder / "training/messages.jsonl").read_bytes())
            output = folder / "out.jsonl"
            frozen(folder, output)
            self.assertEqual(output.read_bytes(), (folder / "reference/replies.jsonl").read_bytes())
            (folder / "blind/requests.jsonl").write_bytes(data + b" ")
            with self.assertRaises(ValueError):
                verify(folder)
