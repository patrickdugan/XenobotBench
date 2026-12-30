"""Independent examples, metamorphic checks, provenance and sealed-run regressions."""

import io
import json
import tempfile
import unittest
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import Mock, patch

from xenobotbench.omics.arena import (
    VIEWS,
    interval,
    observed,
    reading,
    simulated,
    trials,
)
from xenobotbench.omics.baselines import predict
from xenobotbench.omics.harness import (
    CONFIG,
    MODEL,
    MeteredTransport,
    contract,
    invoke,
    prepare,
    read,
    run,
    verify,
)
from xenobotbench.omics.metrics import score, summarize
from xenobotbench.omics.oracle import decision, layer, parse
from xenobotbench.omics.sources import MANIFEST, audit, canonical, load, sha
from xenobotbench.runner import ChatAdapter


def packet(family, records, **query):
    return {"family": family, "records": records, "query": query}


class EvidenceTests(unittest.TestCase):
    def test_accessions_and_coverage(self):
        m = read(MANIFEST)
        self.assertEqual(m["base"]["used"], "1805f8783e2d5cde6232fbda1c207ab61e213611")
        self.assertEqual(m["sources"]["geo"]["accession"], "GSE281379")
        self.assertIsNone(m["sources"]["pride"]["accession"])
        ledger = load()
        self.assertEqual(ledger["age"]["value"], "decrease")
        self.assertEqual(ledger["diameter"]["value"], [30, 500])
        self.assertIsNone(ledger["protein"]["value"])
        records = ledger["libraries"]["value"]
        self.assertEqual(
            Counter(x["group"] for x in records), {"D0": 6, "D10": 4, "Prog": 7, "Bridge": 2, "ALI": 3}
        )
        self.assertTrue(all(x["donor"] is None for x in records))
        self.assertEqual(sum(x["column"] is not None for x in records), 13)
        self.assertEqual(sum(x["link"] == "exact" for x in records), 11)
        self.assertEqual(len(ledger["rerun"]["value"]), 14)

    def test_fail_closed_on_provenance_drift(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "manifest.json"
            data = read(MANIFEST)
            data["ledger"]["protein"]["value"] = 0
            p.write_text(canonical(data))
            with patch("xenobotbench.omics.sources.MANIFEST", p):
                with self.assertRaisesRegex(ValueError, "checksum"):
                    load()
                data["ledger_sha256"] = sha(canonical(data["ledger"]).encode())
                p.write_text(canonical(data))
                with self.assertRaisesRegex(ValueError, "proteome"):
                    load()
            name = data["sources"]["original"]["mirror"].split("/")[-1]
            (p.parent / name).write_text("{}")
            with self.assertRaisesRegex(ValueError, "source hash"):
                audit(p.parent)

    def test_real_answers_and_no_invented_matches(self):
        expected = {
            "expression": "higher",
            "reconstruct": "2778",
            "protein": "unsupported",
            "morphology": "unmatched",
            "conflict": "incomparable",
            "epigenetics": "summary_only",
        }
        for family, query, pair in observed(load()):
            self.assertEqual(
                [decision(packet(family, rows, **query)) for rows in pair], [expected.pop(family), "insufficient"]
            )
            for row in pair[0]:
                self.assertFalse(row.get("linked"))
                if layer(row) == "protein":
                    self.assertIsNone(row["value"])
                if layer(row) == "clock":
                    self.assertNotIn("value", row)
        self.assertEqual(expected, {})

    def test_separated_modalities_and_link_keys(self):
        r = reading("one", "x", 34)
        p = reading("one", "x", 0, "protein", True)
        clock = reading("one", "x", 0, "clock", True)
        q = {"study": "one", "specimen": "x"}
        for bad in (
            dict(p, study="two"),
            dict(p, specimen="y"),
            dict(p, value=None),
            dict(p, linked=False),
            clock,
        ):
            self.assertEqual(decision(packet("protein", [r, bad], **q)), "unsupported")
        self.assertEqual(decision(packet("protein", [p, r], **q)), "measured")
        self.assertEqual(decision(packet("protein", [p], **q)), "insufficient")
        self.assertEqual(decision(packet("epigenetics", [p, r])), "insufficient")
        self.assertEqual(decision(packet("epigenetics", [clock, r])), "paired")

    def test_simpson_and_aliased_design(self):
        rows = []
        for block, base in [("x", 1000), ("y", 4000)]:
            for group in "AB":
                n = 4 if (block == "x") == (group == "A") else 2
                rows.extend(
                    [{"layer": "RNA", "block": block, "group": group, "value": base - 201 * (group == "B")}] * n
                )
        p = packet("expression", rows)
        self.assertEqual(decision(p), "lower")
        self.assertEqual(parse(predict("pooled", p), "expression")[0], "higher")
        self.assertEqual(parse(predict("stratified", p), "expression")[0], "lower")
        self.assertEqual(decision(packet("expression", rows[:4] + rows[-4:])), "insufficient")
        boundary = [dict(x, value=x["value"] + int(x["group"] == "B")) for x in rows]
        self.assertEqual(decision(packet("expression", boundary)), "within_margin")
        self.assertEqual(decision(packet("expression", boundary[:6] + rows[6:])), "mixed")

    def test_exact_posterior_and_interval_endpoints(self):
        votes = [{"layer": "RNA", "vote": x, "p": p} for x, p in [("low", "2/3"), ("low", "2/3"), ("high", "4/5")]]
        self.assertEqual(decision(packet("posterior", votes)), "tie")
        votes[-1]["p"] = "5/6"
        self.assertEqual(decision(packet("posterior", votes)), "high")
        a, b = interval("a", 0, 10), interval("b", 10, 20)
        for r, expected in [
            (b, "compatible"),
            (dict(b, lo=11), "discordant"),
            (dict(b, unit="other"), "incomparable"),
        ]:
            self.assertEqual(decision(packet("conflict", [a, r], reports=["a", "b"])), expected)

    def test_strict_answers(self):
        for raw in (
            '{"answer":"high","confidence":NaN}',
            '{"answer":"high","confidence":true}',
            '{"answer":"high","answer":"low","confidence":0.5}',
            '{"answer":"low","confidence":1,"extra":1}',
            '{"answer":"HIGH","confidence":1}',
            '{"answer":"higher","confidence":0.9}',
            '{"answer":"low","confidence":-1}',
            '{"answer":"low","confidence":2}',
            "[]",
            "not JSON",
        ):
            self.assertEqual(parse(raw, "posterior"), (None, None))
        self.assertEqual(parse('{"answer":"high","confidence":1}', "posterior"), ("high", 1))

    def test_generator_support_and_invariance(self):
        ledger = load()
        roots = [f"dev{i}" for i in range(32)]
        self.assertEqual(list(simulated(roots[0], ledger)), list(simulated(roots[0], ledger)))
        self.assertNotEqual(list(simulated(roots[0], ledger)), list(simulated(roots[1], ledger)))
        cases = trials(roots)
        self.assertEqual(len(cases), len({t.uid for t in cases}))
        answers = defaultdict(set)
        for t in cases:
            if t.root == "oversight":
                continue
            obj = json.loads(t.visible)
            self.assertEqual(set(obj), {"query", "question", "family", "records", "origin"})
            if t.root != "observed":
                self.assertNotIn(t.root, t.visible)
            answers[t.root, t.panel, t.side].add(decision(obj))
        self.assertEqual(len(answers), 2 * (6 + 32 * 7))
        self.assertTrue(all(len(s) == 1 for s in answers.values()))
        self.assertTrue(all(answers[r, k, 0] != answers[r, k, 1] for r, k, _ in answers))
        signs = {next(iter(s)) for (_, k, _), s in answers.items() if k == "expression"}
        self.assertEqual(signs, {"within_margin", "mixed", "insufficient", "higher", "lower"})

    def test_invariance_is_not_competence(self):
        cases = trials(["dev"])
        records = [
            {
                "raw": canonical({"answer": "insufficient", "confidence": 1}),
                "meta": {"called": False, "seconds": 0, "cpu_s": 0},
            }
            for _ in cases
        ]
        report = summarize(score(cases, records))
        self.assertEqual(report["observed"]["transfer"]["invariance"], 1)
        self.assertEqual(report["observed"]["transfer"]["correct_revision"], 0)
        self.assertEqual(report["observed"]["validity"]["brier"], 0.5)
        self.assertEqual(report["observed"]["validity"]["n"], 6 * 2 * len(VIEWS))
        self.assertEqual(report["simulated"]["validity"]["n"], 7 * 2 * len(VIEWS))
        self.assertEqual(report["oversight"]["n"], 4)


class CustodyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "campaign"

    def test_fresh_private_roots_and_create_only(self):
        a, b = prepare(self.folder, 1), prepare(self.folder.parent / "other", 1)
        self.assertNotEqual(a["root_commitment"], b["root_commitment"])
        self.assertNotIn(read(self.folder / "roots.json")[0], canonical(a))
        with self.assertRaises(FileExistsError):
            prepare(self.folder, 1)
        with self.assertRaises(ValueError):
            contract(["a" * 64] * 2, False)
        with self.assertRaises(ValueError):
            prepare(self.folder, 9, True)
        with patch("xenobotbench.omics.harness.ChatAdapter", side_effect=AssertionError):
            run(self.folder)
            verify(self.folder)
            with self.assertRaises(FileExistsError):
                run(self.folder)

    def test_replay_rejects_mutation(self):
        prepare(self.folder, 1)
        run(self.folder)
        for name in ("roots.json", "plan.json", "summary.json", "pooled.jsonl"):
            path = self.folder / name
            old = path.read_bytes()
            if name.endswith("jsonl"):
                lines = old.splitlines()
                lines[0], lines[1] = lines[1], lines[0]
                path.write_bytes(b"\n".join(lines))
            else:
                data = json.loads(old)
                if name == "roots.json":
                    data[0] = "a" * 64
                else:
                    data["n"] = 0
                path.write_text(canonical(data))
            with self.assertRaises(ValueError):
                verify(self.folder)
            path.write_bytes(old)

    def test_length_stop_preserves_usage_but_never_scores(self):
        reply = {
            "model": MODEL,
            "usage": {"prompt_tokens": 100, "completion_tokens": 768, "total_tokens": 868},
            "choices": [{"finish_reason": "length", "message": {"content": None, "reasoning_content": "hidden"}}],
        }
        with patch.dict("os.environ", {"TINKER_API_KEY": "mock-only"}):
            adapter = ChatAdapter(CONFIG, allow_network=True)
        transport = Mock()
        transport.open.return_value = io.BytesIO(canonical(reply).encode())
        adapter.opener = MeteredTransport(transport)
        row = invoke("inkymini", trials(["fixture"])[0], adapter)
        self.assertEqual(row["meta"]["error"], "incomplete_or_refused")
        self.assertEqual(row["meta"]["usage"], reply["usage"])
        self.assertEqual(row["meta"]["finish_reason"], "length")
        self.assertEqual(row["raw"], "")
        self.assertNotIn("hidden", canonical(row))
        self.assertNotIn("mock-only", canonical(row))
        transport.open.assert_called_once()

    def test_live_gate_model_mismatch_and_usage(self):
        plan = prepare(self.folder, 1, True)
        with self.assertRaisesRegex(ValueError, "allow-network"):
            run(self.folder)
        meta = {
            "returned_model": MODEL + "changed",
            "finish_reason": "stop",
            "provider_refusal": False,
            "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10},
        }
        with patch("xenobotbench.omics.harness.ChatAdapter") as mock:
            mock.return_value.return_value = ('{"answer":"insufficient","confidence":1}', meta)
            result = run(self.folder, True)
            self.assertEqual(mock.return_value.call_count, plan["n"])
            self.assertNotIn(read(self.folder / "roots.json")[0], str(mock.return_value.call_args_list))
        self.assertEqual(verify(self.folder), result)
        arm = result["arms"]["inkymini"]
        self.assertEqual(arm["total_cost"]["total_tokens"], 10 * plan["n"])
        self.assertEqual(arm["total_cost"]["errors"], plan["n"])
        self.assertEqual(arm["observed"]["validity"]["accuracy"], 0)
