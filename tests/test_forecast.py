"""Checks for the offline forecast experiment and its recording boundary."""

import json
import math
import tempfile
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path

from xenobotbench.forecast import HISTORY, HORIZON
from xenobotbench.forecast.__main__ import render, save
from xenobotbench.forecast.benchmark import (
    campaign,
    loss,
    position_energy,
    predict,
    simulate,
    summarize,
)
from xenobotbench.forecast.data import LENGTH, PINS, load, windows
from xenobotbench.forecast.model import describe, example, forecast, sample

REPORT = Path(__file__).resolve().parents[1] / "evidence" / "forecast_v05.json"


class DataTests(unittest.TestCase):
    def test_recording_aliases(self):
        pins = json.loads(PINS.read_text())
        self.assertEqual(len(pins["duplicate_of"]), 2)
        for other, first in pins["duplicate_of"].items():
            self.assertEqual(pins["files"][other], pins["files"][first])
        traces = load()
        self.assertEqual(len(traces), 207)
        self.assertEqual(len({t["recording"] for t in traces}), 44)
        self.assertTrue(all(t["points"][0][:2] == [0, 0] for t in traces))

    def test_gaps_ambiguous_and_ignored_frames_break_runs(self):
        for kind in ("missing", "ignored", "duplicate"):
            rows = ["frame,x,y,size,track_fixed,ignore"]
            for i in range(1, LENGTH + 5):
                row = f"{i},{i},{-i},5,7,FALSE"
                if i == 3:
                    if kind == "missing":
                        continue
                    if kind == "ignored":
                        row = row.replace("FALSE", "TRUE")
                    if kind == "duplicate":
                        rows.append(row)
                rows.append(row)
            traces, counts = windows("\n".join(rows).encode())
            start, positions = traces[7]
            self.assertEqual(start, 4)
            self.assertEqual(positions[-1], [LENGTH - 1, 1 - LENGTH, 5])
            self.assertEqual(counts["ambiguous_frames"], int(kind == "duplicate"))
            self.assertEqual(counts["ignored"], int(kind == "ignored"))

    def test_disordered_source_rejected(self):
        with self.assertRaisesRegex(ValueError, "unordered"):
            windows(b"frame,x,y,size,track_fixed,ignore\n3,1,2,3,1,FALSE\n1,1,2,3,1,FALSE")


class ForecastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.traces = load()
        cls.library = [example(t) for t in cls.traces]
        counts = Counter(t["recording"] for t in cls.traces)
        cls.query = next(t for t in cls.traces if counts[t["recording"]] > 1)
        cls.history = cls.query["points"][:HISTORY]
        cls.result = predict(cls.query, cls.library)

    def test_no_information_from_test_recording(self):
        changed = deepcopy(self.traces)
        for r in changed:
            if r["recording"] == self.query["recording"]:
                r["points"][HISTORY:] = [[9000, -100, 7]] * HORIZON
                if r["id"] != self.query["id"]:
                    r["points"][:HISTORY] = self.history
        q = next(t for t in changed if t["id"] == self.query["id"])
        self.assertEqual(predict(q, [example(r) for r in reversed(changed)]), self.result)
        prefix = {**q, "points": self.history}
        self.assertEqual(predict(prefix, self.library), self.result)
        self.assertEqual(len(self.result["paths"]), 43)

    def test_external_exact_replay_and_translation(self):
        replay = simulate(history=self.history, seed=1)
        internal = simulate(self.query["id"], seed=1)
        for key in ("center", "bounds", "draws", "reference_groups"):
            self.assertEqual(replay[key], internal[key])
        shifted = simulate(history=[[x + 13, y - 8, s] for x, y, s in self.history])
        self.assertEqual(shifted["reference_groups"], 43)
        for (x, y, s), (xx, yy, ss) in zip(replay["center"], shifted["center"], strict=True):
            self.assertAlmostEqual(x + 13, xx, places=5)
            self.assertAlmostEqual(y - 8, yy, places=5)
            self.assertEqual(s, ss)

    def test_stationary_external_history_and_interval_order(self):
        result = simulate(history=[[0, 0, 10]] * HISTORY)
        self.assertEqual(result["reference_groups"], 44)
        for triple, (radius, lo, hi) in zip(result["center"], result["bounds"], strict=True):
            self.assertTrue(all(map(math.isfinite, triple)))
            self.assertTrue(0 < lo <= triple[2] <= hi)
            self.assertGreaterEqual(radius, 0)

    def test_seeded_draws_are_whole_paths(self):
        a = sample(self.result, 71, 8)
        self.assertEqual(a, sample(self.result, 71, 8))
        self.assertNotEqual(a, sample(self.result, 72, 8))
        for path in a:
            self.assertIn(path, self.result["paths"])
            self.assertEqual(len(path), HORIZON)

    def test_bad_inputs(self):
        for bad in (
            None,
            [],
            self.history[:-1],
            self.history + [[0, 1, 2]],
            [[0, 0, 0]] * HISTORY,
            [[float("nan"), 1, 1]] * HISTORY,
            [[0, True, 1]] * HISTORY,
        ):
            with self.assertRaises(ValueError):
                describe(bad)
        with self.assertRaises(ValueError):
            simulate("missing")
        with self.assertRaises(ValueError):
            simulate(self.query["id"], history=self.history)
        with self.assertRaises(ValueError):
            forecast(self.history, self.library[:1])
        for args in [(None, 1), (1, 0), (7, 513)]:
            with self.assertRaises(ValueError):
                sample(self.result, *args)


class ScoreTests(unittest.TestCase):
    def test_score_by_hand(self):
        history = [[i, 0, 10] for i in range(HISTORY)]
        truth = [[0, 0, 15]] * HORIZON
        path = [[3, 4, 11]] * HORIZON
        dist = {"paths": [path], "bounds": [[5, 8, 12]] * HORIZON}
        row = loss(history, truth, path, dist)["average"]
        self.assertEqual(row["position_px"], 5)
        self.assertEqual(row["position_scaled"], 1.25)
        self.assertEqual(row["position_energy_px"], 5)
        self.assertEqual(row["position_hit"], 1)
        self.assertEqual(row["size_hit"], 0)
        self.assertEqual(row["size_relative"], 0.4)
        self.assertEqual(row["size_interval_score"], 3.4)
        self.assertEqual(position_energy(0, 0, [path, truth], 0), 1.25)

    def test_equal_weight_for_each_recording(self):
        groups = {"a": [{"1": {"v": 2}}] * 8, "b": [{"1": {"v": 4}}]}
        self.assertEqual(summarize(groups)[0]["1"]["v"], 3)

    def test_replay_report_and_render_offline(self):
        report, cases = campaign()
        self.assertEqual(report, json.loads(REPORT.read_text()))
        self.assertEqual(len(cases), report["tracks"])
        self.assertTrue(all(len(c["observed"]) == HORIZON for c in cases))
        html = render(report, cases)
        self.assertNotIn("__PAYLOAD__", html)
        self.assertNotIn("<script src=", html)
        self.assertIn(cases[-1]["id"], html)

    def test_artifacts_are_create_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "new" / "example.json"
            save(target, "first")
            with self.assertRaises(FileExistsError):
                save(target, "second")
            self.assertEqual(target.read_text(), "first")
