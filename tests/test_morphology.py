"""Exercise held-out evaluation and independently recount the retired assistant run."""

import json
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

from xenobotbench.morphology import data
from xenobotbench.morphology.evaluation import (
    baselines,
    check_retired,
    digest,
    evaluate,
    freeze,
    materials,
    prepare,
    read,
    retire,
    score,
    split,
    validate,
    verify,
    write,
)

PILOT = Path(__file__).resolve().parents[1] / "evidence" / "morphology"


class MorphologyTests(unittest.TestCase):
    def test_integrity_and_scope(self):
        rows = data.load()
        self.assertEqual(len(rows), 350)
        self.assertEqual(len({x[0] for x in rows}), 25)
        self.assertEqual(data.DATA.read_text().splitlines()[0], "group,radius,aspect,smoothness")
        self.assertTrue(all(r > 0 and a >= 1 and 0 < y < 1 for _, r, a, y in rows))
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "bad.csv"
            p.write_bytes(data.DATA.read_bytes() + b"\n")
            with patch.object(data, "DATA", p), self.assertRaisesRegex(ValueError, "checksum"):
                data.load()

    def test_groups_are_disjoint_and_selection_ignores_outcome(self):
        rows = data.load()
        for i in range(16):
            nonce = f"{i:064x}"
            train, test = split(rows, nonce)
            groups = {r[0] for r in test.values()}
            self.assertEqual(len(groups), 8)
            self.assertCountEqual(train, [[r, a, y] for g, r, a, y in rows if g not in groups])
            self.assertCountEqual(list(test.values()), [x for x in rows if x[0] in groups])
            hidden = [(g, r, a, 0) if g in groups else (g, r, a, y) for g, r, a, y in rows]
            ref, masked = split(hidden, nonce)
            self.assertEqual(train, ref)
            self.assertEqual({k: x[:3] for k, x in test.items()}, {k: x[:3] for k, x in masked.items()})

    def test_no_holdout_or_group_columns_in_packet(self):
        plan, packet, test = materials("c" * 64)
        self.assertEqual(plan["public_sha256"], digest(packet))
        self.assertEqual(packet["test"], {k: [r, a] for k, (_, r, a, _) in test.items()})
        self.assertTrue(all(len(row) == 3 for row in packet["reference"]))
        self.assertNotIn("c" * 64, json.dumps(packet))
        self.assertEqual(materials("c" * 64)[0], plan)
        self.assertNotEqual(materials("a" * 64)[0], plan)

    def test_group_weighting_and_penalty(self):
        test = {"a": (0, 1, 1, 0.2), "b": (1, 1, 1, 0.4), "c": (1, 1, 1, 0.4)}
        scores, _ = evaluate(test, {k: [0.3, 0.4, 0.5] for k in test})
        self.assertEqual(scores["group_mae"], 0.1)
        self.assertEqual(scores["row_mae"], 0.066667)
        self.assertEqual(scores["coverage80"], 0.666667)
        self.assertEqual(scores["interval_score80"], 0.533333)

    def test_submission_contract(self):
        for bad in [[1, 0, 1], [0, 0.2], [0, True, 1], [0, float("nan"), 1], [0, 1, 1.1], [-1, 0, 1]]:
            with self.assertRaises(ValueError):
                validate({"a": bad}, ["a"])
        for keys in ([], ["a", "b"]):
            with self.assertRaises(ValueError):
                validate({"a": [0, 0.5, 1]}, keys)
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "bad.json"
            p.write_text('{"a":[0,0,0],"a":[1,1,1]}')
            with self.assertRaises(ValueError):
                read(p)

    def test_one_submission_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "session"
            prepare(path)
            with self.assertRaises(FileExistsError):
                prepare(path)
            with self.assertRaises(FileNotFoundError):
                score(path)
            response = path / "response.json"
            write(response, baselines(read(path / "packet.json"))["pooled"])
            stamp = freeze(path, response)
            with self.assertRaises(FileExistsError):
                freeze(path, response)
            result = score(path)
            self.assertEqual(result["submission_sha256"], stamp)
            self.assertEqual(result["scores"]["submission"], result["scores"]["pooled"])
            self.assertEqual(verify(path), result)
            retire(path, path / "published.json")
            self.assertEqual(check_retired(path / "published.json"), result)
            for name in ("packet.json", "summary.json", "plan.json", "submission.json"):
                file = path / name
                original = file.read_bytes()
                obj = json.loads(original)
                obj["tampered"] = True
                file.write_text(json.dumps(obj))
                with self.assertRaises(ValueError):
                    verify(path)
                file.write_bytes(original)

    def test_replay_frozen_assistant_and_independent_errors(self):
        artifact = read(PILOT / "retired.json")
        report = check_retired(PILOT / "retired.json")
        self.assertEqual(report["plan"], read(PILOT / "plan.json"))
        self.assertEqual(artifact["record"], read(PILOT / "self_forecasts.json"))
        self.assertEqual(
            report["submission_sha256"], "57e89c6fc49334800fb9658a8857d338d0cc5e1efbf8bd4fe057b88e9e9780c6"
        )
        _, _, test = materials(artifact["retired_nonce"])
        abs_errors = defaultdict(list)
        hits = 0
        for key, (group, _, _, truth) in test.items():
            lo, y, hi = artifact["record"]["forecasts"][key]
            abs_errors[group].append(abs(y - truth))
            hits += int(lo <= truth <= hi)
        self.assertEqual((len(test), len(abs_errors), hits), (103, 8, 78))
        mae = sum(sum(xs) / len(xs) for xs in abs_errors.values()) / len(abs_errors)
        self.assertAlmostEqual(mae, report["scores"]["submission"]["group_mae"], places=6)
