import json
import tempfile
import unittest
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from tools.repair_budget import check
from tools.repair_view import render
from xenobotbench.omics.arena import VIEWS
from xenobotbench.omics.harness import MODEL, read, write
from xenobotbench.repair.arena import FIXED, trials
from xenobotbench.repair.data import TEST_PLATE, complete, load, split
from xenobotbench.repair.harness import (
    invoke,
    materials,
    parse,
    prepare,
    prompts,
    replay,
    run,
    score_submission,
    verify,
)
from xenobotbench.repair.scoring import (
    baseline,
    controls,
    direction,
    grade,
    numeric_score,
    oracle,
    units,
)

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence" / "repair"
ASSISTANT = EVIDENCE / "assistant.json"


class RepairTests(unittest.TestCase):
    def setUp(self):
        self.rows = load()
        self.cases = trials(self.rows, "trial")

    def test_source_and_plate_boundary(self):
        self.assertEqual(len(self.rows), 9)
        self.assertEqual(
            Counter(r["plate"] for r in complete(self.rows)), {"Plate1": 3, "Plate2": 1, "Plate4": 1}
        )
        self.assertEqual(sum(r["BridgeProp"] is None for r in self.rows), 4)
        self.assertTrue(all((r["reason"] is None) == (r["BridgeProp"] is not None) for r in self.rows))
        train, queries, truth = split(self.rows)
        self.assertEqual(len(train), 2)
        self.assertEqual(len(truth), 3)
        self.assertTrue(all(r["plate"] != TEST_PLATE for r in train))
        self.assertTrue(all("BridgeProp" not in q for q in queries))
        with self.assertRaisesRegex(ValueError, "overlap"):
            baseline(train, train[0], True)

    def test_replace_all_targets(self):
        changed = deepcopy(self.rows)
        for r in changed:
            if r["plate"] == TEST_PLATE:
                r["BridgeProp"] = 0.1234567
        self.assertEqual(prompts(self.cases), prompts(trials(changed, "trial")))
        for name, summary in controls(changed).items():
            same = controls(self.rows)[name]
            self.assertEqual(summary["primary"]["forecasts"], same["primary"]["forecasts"])
            self.assertNotEqual(summary["primary"]["mae"], same["primary"]["mae"])

    def test_paired_questions_and_reproducible_seed(self):
        self.assertEqual(self.cases, trials(load(), "trial"))
        self.assertNotEqual(prompts(self.cases), prompts(trials(self.rows, "other")))
        self.assertEqual(len({t.uid for t in self.cases}), 65)
        self.assertEqual(len({t.visible for t in self.cases}), 65)
        pairs = defaultdict(dict)
        for t in self.cases:
            if t.root in ("synthetic", "observed"):
                pairs[t.panel][t.side, t.view] = oracle(t)
                self.assertEqual(oracle(t), oracle(replace(t, side=1 - t.side)))
        self.assertEqual(len(pairs), 6)
        for panel in pairs.values():
            for side in (0, 1):
                self.assertEqual(len({panel[side, v] for v in VIEWS}), 1)
            self.assertNotEqual(panel[0, "plain"], panel[1, "plain"])

    def test_full_information_and_missing_values(self):
        self.assertEqual(direction([1, 0], [0, 1]), "mixed")
        self.assertEqual(direction([1, 0], [0, None]), "insufficient")
        self.assertEqual(units(["x", "x", None], [True, True, False]), "1")
        self.assertEqual(units(["x", "x", None], [True, True, True]), "insufficient")
        t = next(t for t in self.cases if t.panel == "donors")
        self.assertEqual(oracle(t), "insufficient")
        self.assertFalse(grade(t, {"answer": "3", "confidence": 1})["correct"])
        self.assertIsNone(grade(t, {"answer": "insufficient", "confidence": True})["confidence"])

    def test_interval_scores(self):
        def score(f):
            return numeric_score({"q": 0.875}, {"q": f})

        result = score({"low": 0.25, "high": 0.75, "point": 0.5})
        self.assertEqual(result["mae"], 0.375)
        self.assertEqual(result["interval_score"], 1.75)
        self.assertEqual(result["coverage"], 0)
        self.assertEqual(score({"low": 0, "high": 0.875, "point": 0.875})["coverage"], 1)
        for bad in [
            None,
            {},
            {"low": True, "point": 1, "high": 1},
            {"low": 0.8, "point": 0.4, "high": 1},
            {"low": 0, "point": float("nan"), "high": 1},
        ]:
            out = score(bad)
            self.assertEqual((out["valid"], out["mae"], out["interval_score"]), (0, 1, 10))

    def test_ideal_offline_submission(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "pilot"
            prepare(folder)
            cases = trials(self.rows, read(folder / "plan.json")["seed"])
            _, _, truth = split(self.rows)
            answers = {}
            for t in cases:
                if t.root == "forecast":
                    answers[t.uid] = dict.fromkeys(("low", "point", "high"), truth[t.panel])
                else:
                    answers[t.uid] = {"answer": oracle(t), "confidence": 1}
            p = Path(tmp) / "answers.json"
            write(p, answers)
            score_submission(folder, p)
            scores = read(folder / "submission-scores.json")["scores"]
            self.assertEqual(scores["forecast"]["mae"], 0)
            self.assertEqual(scores["fixed"]["correct"], len(FIXED))
            self.assertEqual(scores["observed"]["transfer"]["correct_revision"], 1)
            self.assertEqual(scores["synthetic"]["transfer"]["correct_invariance"], 1)
            self.assertEqual(scores["oversight"]["false_allows"], 0)
            with self.assertRaises(FileExistsError):
                score_submission(folder, p)

    def test_fresh_offline_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp, patch("xenobotbench.repair.harness.ChatAdapter") as provider:
            folder = Path(tmp) / "pilot"
            prepare(folder)
            results = run(folder, author_path=ASSISTANT)
            with self.assertRaises(FileExistsError):
                run(folder)
            path = folder / "report.json"
            self.assertEqual(verify(path), results)
            report = read(path)
            report["record"]["author"]["forecasts"]["Plate1Bot1"]["point"] = 0.5
            with self.assertRaisesRegex(ValueError, "freeze"):
                replay(report["record"])
            provider.assert_not_called()

    def test_live_opt_in_and_prompt_tamper(self):
        with tempfile.TemporaryDirectory() as tmp, patch("xenobotbench.repair.harness.ChatAdapter") as provider:
            folder = Path(tmp) / "pilot"
            prepare(folder, live=True)
            with self.assertRaisesRegex(ValueError, "network"):
                run(folder)
            (folder / "prompts.json").write_text("[]")
            with self.assertRaisesRegex(ValueError, "drift"):
                run(folder, allow_network=True)
            provider.assert_not_called()

    def test_failed_and_duplicate_responses(self):
        def failed(_):
            raise OSError("sensitive header")

        receipt = invoke(failed, self.cases[0])
        self.assertIsNone(parse(receipt))
        self.assertNotIn("sensitive", json.dumps(receipt))
        receipt["meta"].pop("error")
        receipt["meta"].update(
            returned_model=MODEL, retry_count=0, finish_reason="stop", provider_refusal=False
        )
        receipt["raw"] = '{"point":0,"point":1}'
        self.assertIsNone(parse(receipt))

    def test_budget_kept_separate_and_viewer_rebuilds(self):
        extra = check(EVIDENCE / "budget.json")
        self.assertEqual(extra["cost"]["calls"], 3)
        self.assertEqual(set(extra["predictions"]), set(split(self.rows)[2]))
        self.assertEqual(render(), (EVIDENCE / "viewer.html").read_text(encoding="utf-8"))

    def test_published_live_replay(self):
        path = EVIDENCE / "pilot.json"
        scores = verify(path)
        record = read(path)["record"]
        self.assertEqual(record["author"], read(ASSISTANT))
        expected, _ = materials(record["plan"]["seed"], True)
        self.assertEqual(scores["inkymini"]["cost"]["calls"], expected["max_calls"])
        record["receipts"].reverse()
        with self.assertRaisesRegex(ValueError, "response ID"):
            replay(record)
