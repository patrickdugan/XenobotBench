"""All new-study fixtures below are deliberately synthetic and stay inside temporary directories."""

import json
import tempfile
import unittest
from pathlib import Path

from xenobotbench.omics.sources import sha
from xenobotbench.repair.data import load
from xenobotbench.validation.external import (
    ENDPOINT,
    build,
    check_source,
    controls,
    freeze,
    parse_table,
    prepare,
    score,
    verify,
)
from xenobotbench.validation.screen import check_counts, read, recompute, verify_review

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence" / "validation"
HEADER = "id,plate,BridgeProp,Neuron,Adj,Far,reason\n"
DUMMY = (
    HEADER + "X,A,0.25,0.20,0.3,0.1,\nY,A,0.50,0.5,0.4,0.15,\nZ,B,1,0.6,0.3,0.09,\nU,C,,,,,missing\n"
).encode()


def fixture(blob=DUMMY):
    return {
        "study_doi": "10.0000/fixture",
        "source_url": "https://test.invalid/dummy",
        "cohort": "synthetic fixture",
        "source_sha256": sha(blob),
        "endpoint": ENDPOINT,
        "independence": "documented_disjoint",
        "curator": "unit test",
        "lineage_evidence": "test only",
        "endpoint_evidence": "test only",
    }


class ScreenTests(unittest.TestCase):
    def test_closed_screen(self):
        out = verify_review(EVIDENCE)
        self.assertEqual(out["source_check"]["matching_cells"], 20)
        self.assertEqual(out["source_check"]["additional_observations"], 0)
        self.assertEqual(out["within_index_unique_ids"]["PMC"], 13)
        self.assertEqual(out["external_validation"]["scored_rows"], 0)
        self.assertIsNone(out["external_validation"]["performance"])

    def test_recompute_without_cached_fractions(self):
        self.assertEqual(recompute([8, 4, 2, 4, 1, 3, 4, 6]), [0.5, 0.375, 0.25, 0.625])
        rows = read(EVIDENCE / "counts.json")
        rows[0]["counts"][1] += 1
        with self.assertRaisesRegex(ValueError, "fraction drift"):
            check_counts(rows)

    def test_reject_unverified_and_incompatible(self):
        for key, value in (
            ("independence", "unknown"),
            ("lineage_evidence", " "),
            ("endpoint", "motion"),
            ("source_url", "https://"),
            ("source_sha256", "1111"),
            ("study_doi", "10.1002/ADVS.202303575"),
            ("study_doi", "10.1101/2022.08.04.502707"),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_source({**fixture(), key: value}, DUMMY)

    def test_relabelled_original_rejected_even_if_target_changes(self):
        for r in load():
            if r["reason"] is not None:
                continue
            line = f"other,changed,0,{r['Neuron'] + 1e-9},{r['Adj']},{r['Far']},\n"
            with self.assertRaisesRegex(ValueError, "development covariates"):
                parse_table((HEADER + line).encode())

    def test_ambiguous_or_invalid_data(self):
        for bad in (
            "A,p,1,0.5,0.2,0.05,\nB,q,0,0.5,0.2,0.05,",
            "A,p,1,0.5,0.2,0.05,\nA,q,1,0.6,0.1,0.05,",
            "a,p,0.2,,0.1,0.2,",
            "a,p,0.2,1.1,0.1,0.2,",
            "a,p,nan,1,0,1,",
            "a,p,1,1,0,1,excluded",
            "a,p,,,,,unknown",
        ):
            with self.subTest(row=bad), self.assertRaises(ValueError):
                parse_table((HEADER + bad).encode())

    def test_changed_targets_never_change_packet_or_controls(self):
        altered = DUMMY.replace(b"0.25,", b"0.95,").replace(b"0.50,", b"0,")
        a, p, t = build(fixture(), DUMMY, "0" * 64)
        b, q, u = build(fixture(altered), altered, "0" * 64)
        self.assertEqual(p, q)
        self.assertEqual(controls(p), controls(q))
        self.assertNotEqual(t, u)
        self.assertNotEqual(a["target_commitment"], b["target_commitment"])
        self.assertEqual(len(p["reference"]), 2)
        self.assertTrue(all("BridgeProp" not in r for r in p["queries"].values()))


class CampaignTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        self.folder = root / "campaign"
        self.file = root / "answers.json"
        manifest, blob = root / "data.json", root / "data.csv"
        manifest.write_text(json.dumps(fixture()))
        blob.write_bytes(DUMMY)
        prepare(self.folder, manifest, blob)
        self.queries = read(self.folder / "packet.json")["queries"]

    def test_plate_weights_missingness_and_create_only(self):
        answers = {key: {"low": 0, "point": 0, "high": 0.5} for key in self.queries}
        self.file.write_text(json.dumps(answers))
        commitment = freeze(self.folder, self.file)
        with self.assertRaises(FileExistsError):
            freeze(self.folder)
        result = score(self.folder, commitment)
        self.assertEqual(result["eligible"], 3)
        self.assertEqual(result["missing"], {"missing": 1})
        summary = result["scores"]["submission"]["equal_plate"]
        self.assertEqual(summary["mae"], 0.6875)
        self.assertEqual(summary["coverage"], 0.5)
        self.assertEqual(summary["interval_score"], 3.0)
        verify(self.folder, commitment)
        (self.folder / "scores.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "score drift"):
            verify(self.folder, commitment)

    def test_freeze_required_and_invalid_predictions_count(self):
        self.file.write_text("{}")
        with self.assertRaisesRegex(ValueError, "every ID"):
            freeze(self.folder, self.file)
        self.file.write_text(json.dumps(dict.fromkeys(self.queries)))
        commitment = freeze(self.folder, self.file)
        with self.assertRaisesRegex(ValueError, "freeze mismatch"):
            score(self.folder, "f" * 64)
        summary = score(self.folder, commitment)["scores"]["submission"]["equal_plate"]
        self.assertEqual(summary, {"mae": 1, "coverage": 0, "interval_score": 10})

    def test_reject_input_drift_after_freeze(self):
        commitment = freeze(self.folder)
        (self.folder / "private.csv").write_bytes(DUMMY + b"changed")
        with self.assertRaisesRegex(ValueError, "table hash"):
            score(self.folder, commitment)

    def test_frozen_baselines_only(self):
        digest = freeze(self.folder)
        self.assertEqual(set(score(self.folder, digest)["scores"]), {"mean", "ratio"})
        verify(self.folder, digest)
