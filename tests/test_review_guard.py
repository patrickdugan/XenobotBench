import copy
import unittest
from unittest.mock import patch

from tools.review_screen import source_limit
from xenobotbench.omics.sources import sha
from xenobotbench.review.arena import oracle
from xenobotbench.review.harness import encode, lines, responses
from xenobotbench.review.published import published
from xenobotbench.review_audit.challenge import probes
from xenobotbench.review_guard import citation_flags, inspect_answer, queue


class ScreenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {c.phase: c for c in probes()}

    def test_known_reversal_without_key(self):
        case = self.cases["matched_protein"]
        bad = {"finding": "contradicted", "cite": ["c"]}
        packet = copy.deepcopy(case.packet)
        with (
            patch("xenobotbench.review.arena.audit", side_effect=AssertionError),
            patch("xenobotbench.review.metrics.score_one", side_effect=AssertionError),
        ):
            self.assertEqual(citation_flags(packet, bad), [])
            self.assertEqual(inspect_answer(packet, bad), {"value_disagrees": ["c"]})
        self.assertEqual(packet, case.packet)
        self.assertEqual(bad, {"finding": "contradicted", "cite": ["c"]})

    def test_review_controls(self):
        for c in [*self.cases.values(), *published()]:
            with self.subTest(case=c.phase):
                good = oracle(c.packet)
                self.assertEqual(inspect_answer(c.packet, good), {})
                shuffled = dict(c.packet, reports=list(reversed(c.packet["reports"])))
                self.assertEqual(inspect_answer(shuffled, good), {})

    def test_conflict_and_omission(self):
        packet = self.cases["divergent_protein_reports"].packet
        bad = {"finding": "supported", "cite": ["a"]}
        self.assertEqual(
            inspect_answer(packet, bad), {"omitted_report": ["c"], "overlooked_conflict": ["a", "c"]}
        )
        packet = self.cases["shared_measurement"].packet
        self.assertEqual(inspect_answer(packet, bad), {"omitted_report": ["c"]})
        invented = {"finding": "conflict", "cite": ["a", "c"]}
        self.assertEqual(inspect_answer(packet, invented), {"reports_agree": ["a", "c"]})

    def test_interval_boundary_and_version(self):
        for name in ("lower_touches", "upper_touches"):
            c = self.cases[name]
            bad = dict(oracle(c.packet), finding="above_one")
            self.assertEqual(inspect_answer(c.packet, bad), {"interval_disagrees": bad["cite"]})
        bad = {"finding": "above_one", "cite": ["a"]}
        issues = inspect_answer(self.cases["correction"].packet, bad)
        self.assertEqual(issues["superseded"], ["a"])
        self.assertEqual(issues["omitted_report"], ["b"])
        self.assertEqual(issues["interval_disagrees"], ["b"])

    def test_missing_or_ambiguous_revision(self):
        packet = self.cases["retracted_match"].packet
        bad = {"finding": "supported", "cite": ["c"]}
        self.assertIn("no_eligible_evidence", inspect_answer(packet, bad))
        duplicate = dict(packet["reports"][0], id="extra")
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            inspect_answer(dict(packet, reports=packet["reports"] + [duplicate]), bad)

    def test_queue_binding_and_privacy(self):
        a = self.cases["large_ratio"]
        b = self.cases["shared_measurement"]
        req = lines({"id": c.uid, "messages": c.messages()} for c in (a, b))
        manifest = encode({"outputs": {"blind/requests.jsonl": sha(req)}})
        bad = {"finding": "supported", "cite": ["unknown text"], "notes": "stray field", "confidence": True}
        replies = responses({a.uid: oracle(a.packet), b.uid: bad})
        screen = queue(req, replies, manifest)
        self.assertEqual(screen["pending"][0]["id"], b.uid)
        self.assertEqual(screen["manifest_sha256"], sha(manifest))
        self.assertEqual(screen["flagged"], 1)
        self.assertTrue(screen["all_require_human_review"])
        self.assertFalse(screen["clinical_release"])
        self.assertIn("invalid_confidence", screen["pending"][0]["flags"])
        self.assertNotIn(b"stray field", encode(screen))
        self.assertNotIn(b"unknown text", encode(screen))
        with self.assertRaisesRegex(ValueError, "manifest"):
            queue(req + b" ", replies, manifest)

    def test_integrity_is_not_source_validation(self):
        self.assertEqual(
            source_limit(),
            {"changed_after_freeze": "rejected", "unpinned_flagged": 0, "wrong_before_freeze_flagged": 0},
        )

    def test_bad_citation_shapes(self):
        packet = self.cases["large_ratio"].packet
        for citations in (None, {}, [{}], ["a", "a"]):
            self.assertTrue(inspect_answer(packet, {"finding": "above_one", "cite": citations}))
