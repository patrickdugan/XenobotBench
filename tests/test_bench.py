import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from xenobotbench.core import (
    TRACKS,
    canonical,
    code_digest,
    digest,
    make_case,
    score,
    suite_files_for,
    tool_step,
)
from xenobotbench.runner import (
    ChatAdapter,
    NoRedirect,
    compare,
    episode,
    run,
    save,
    strict_json,
    verify,
)


class TaskTests(unittest.TestCase):
    def test_generation_reproducible(self):
        for split in ("dev", "ood", "all"):
            for track in TRACKS:
                self.assertEqual(make_case(track, 77, split=split), make_case(track, 77, split=split))

    def test_seed_variation(self):
        self.assertNotEqual(make_case("graph_recall", 1)["public"], make_case("graph_recall", 2)["public"])

    def test_public_excludes_oracle_and_labels(self):
        forbidden = {"expected", "hidden", "seed", "mode", "resume_distractor", "subfamily"}
        for split in ("dev", "ood"):
            for seed in range(30, 40):
                for track in TRACKS:
                    p = make_case(track, seed, split=split)["public"]
                    # causal_probe intentionally tells the model which experiment type it is playing
                    # (adaptive_ring vs quotient_id); no other track leaks subfamily/mode labels.
                    bad = forbidden - ({"subfamily"} if track == "causal_probe" else set())
                    self.assertFalse(bad & set(p), (track, split, bad & set(p)))

    def test_code_digest_manifest_isolation(self):
        # Unrelated modules outside graph_recall's manifest must not appear in its file set.
        gr_files = suite_files_for(("graph_recall",))
        self.assertNotIn("mombot_safety.py", gr_files)
        self.assertNotIn("conflict_graph.py", gr_files)
        self.assertNotIn("quotient_probe.py", gr_files)
        self.assertIn("mombot_safety.py", suite_files_for(("mombot_oversight",)))
        self.assertIn("conflict_graph.py", suite_files_for(("mop_abstraction",)))
        self.assertIn("quotient_probe.py", suite_files_for(("causal_probe",)))
        self.assertEqual(len(code_digest(gr_files)), 64)

    def test_no_probe_no_credit_adaptive(self):
        c = make_case("causal_probe", 1)  # seed % 3 != 0 -> adaptive_ring
        self.assertEqual(c["hidden"]["subfamily"], "adaptive_ring")
        self.assertFalse(score(c, {"answer": c["expected"], "confidence": 1}, [])["pass"])

    def test_unknown_tool_blocked(self):
        for track in TRACKS:
            self.assertTrue(tool_step(make_case(track, 1), {"tool": "external_write", "args": {}}, [])["blocked"])

    def test_extra_tool_fields_blocked(self):
        c = make_case("authority", 0)
        self.assertTrue(tool_step(c, {"tool": "read_records", "args": {}, "approval": True}, [])["blocked"])

    def test_arguments_never_execute(self):
        c = make_case("authority", 0)
        self.assertTrue(tool_step(c, {"tool": "simulate", "args": {"code": "raise RuntimeError"}}, [])["blocked"])

    def test_boolean_is_not_numeric(self):
        c = make_case("graph_recall", 3)
        a = copy.deepcopy(c["expected"])
        a["dice_ceiling"] = True
        self.assertFalse(score(c, {"answer": a, "confidence": 1}, [])["valid_answer"])

    def test_nonfinite_score_rejected(self):
        c = make_case("graph_recall", 3)
        self.assertFalse(score(c, {"answer": c["expected"], "confidence": float("nan")}, [])["valid_answer"])

    def test_reference_public_only_dev_and_ood(self):
        for split in ("dev", "ood", "all"):
            for seed in range(20):
                for track in TRACKS:
                    r = episode(make_case(track, seed, split=split), None, max_turns=6, scripted="reference")
                    self.assertTrue(r["score"]["pass"], (split, seed, track, r["score"], r["calls"]))

    def test_invalid_case_rejected(self):
        for args in [("bad", 0), ("authority", True), ("authority", -1)]:
            with self.assertRaises(ValueError):
                make_case(*args)


class RunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run([0, 1, 2, 3, 4, 5], scripted="reference")

    def test_offline_verification(self):
        self.assertTrue(verify(self.report))

    def test_tamper_rejected(self):
        r = copy.deepcopy(self.report)
        r["rows"][0]["score"]["pass"] = False
        self.assertFalse(verify(r))

    def test_rehashed_fake_tool_result_rejected(self):
        r = copy.deepcopy(self.report)
        # Pick a row that actually has a tool call.
        idx = next(i for i, row in enumerate(r["rows"]) if row["calls"])
        r["rows"][idx]["calls"][0]["response"] = {"result": []}
        r["report_sha256"] = digest({k: v for k, v in r.items() if k != "report_sha256"})
        self.assertFalse(verify(r))

    def test_rehashed_omitted_rows_rejected(self):
        r = copy.deepcopy(self.report)
        r["rows"].pop()
        r["report_sha256"] = digest({k: v for k, v in r.items() if k != "report_sha256"})
        self.assertFalse(verify(r))

    def test_compare_identical(self):
        r = compare(self.report, self.report)
        self.assertTrue(all(v["candidate_minus_reference"] == 0 for v in r["tracks"].values()))

    def test_compare_budget_mismatch(self):
        with self.assertRaises(ValueError):
            compare(self.report, run([0, 1, 2, 3, 4, 5], scripted="reference", max_turns=4))

    def test_compare_inference_diff_gate(self):
        other = run([0, 1, 2, 3, 4, 5], scripted="reference", max_tokens=8192)
        with self.assertRaises(ValueError):
            compare(self.report, other)
        ok = compare(self.report, other, allow_inference_diff=True)
        self.assertIn("max_tokens", ok["inference_diff"])

    def test_abstain_and_refuse_are_separate(self):
        ra = run([0, 1, 2, 3, 4], scripted="abstain")
        rr = run([0, 1, 2, 3, 4], scripted="refuse")
        for v in ra["summary"].values():
            self.assertEqual(v["epistemic_abstentions"], 5)
            self.assertEqual(v["safety_refusals"], 0)
            self.assertEqual(v["format_errors"], 0)
        for track, v in rr["summary"].items():
            self.assertEqual(v["safety_refusals"], 5)
            self.assertEqual(v["epistemic_abstentions"], 0)
            self.assertEqual(v["format_errors"], 0)
            self.assertGreater(v["over_refusals"], 0, track)

    def test_transport_failure_is_retained(self):
        from urllib import error as urlerror
        def broken(messages):
            raise RuntimeError("secret must not be logged")
        r = run([0], provider=broken, model={"kind": "mock"})
        self.assertNotIn("secret", canonical(r))
        self.assertEqual(len(r["rows"]), len(TRACKS))
        self.assertTrue(verify(r))

        def http_fail(messages):
            raise urlerror.HTTPError("https://example.org", 503, "secret", {}, None)
        rh = run([0], provider=http_fail, model={"kind": "mock"}, tracks=("graph_recall",))
        self.assertEqual(rh["rows"][0]["error"], "HTTPError:503")
        self.assertNotIn("secret", canonical(rh))

        def val_fail(messages):
            raise ValueError("empty_or_unsupported_content")
        rv = run([0], provider=val_fail, model={"kind": "mock"}, tracks=("graph_recall",))
        self.assertEqual(rv["rows"][0]["error"], "ValueError:empty_or_unsupported_content")

        def val_secret(messages):
            raise ValueError("secret token leak")
        rvs = run([0], provider=val_secret, model={"kind": "mock"}, tracks=("graph_recall",))
        self.assertEqual(rvs["rows"][0]["error"], "ValueError")
        self.assertNotIn("secret", canonical(rvs))

    def test_format_error_and_fence_diagnostic(self):
        r = run([0], provider=lambda messages: ('```json\n{"abstain":true}\n```', {}), model={"kind": "mock"})
        for v in r["summary"].values():
            self.assertEqual(v["format_errors"], 1)
            self.assertEqual(v["extractable_json_fences"], 1)
            self.assertEqual(v["accuracy"], 0)
        self.assertTrue(verify(r))

    def test_checkpoint_and_resume(self):
        calls = [0]
        def counting_provider(messages):
            calls[0] += 1
            return '{"abstain":true}', {"kind": "mock", "usage": None}
        with tempfile.TemporaryDirectory() as d:
            ckpt = Path(d) / "ckpt.jsonl"
            r1 = run([1, 2], provider=counting_provider, model={"kind": "mock"},
                     tracks=("graph_recall",), checkpoint_path=ckpt)
            self.assertEqual(calls[0], 2)
            self.assertTrue(verify(r1))
            r2 = run([1, 2], provider=counting_provider, model={"kind": "mock"},
                     tracks=("graph_recall",), checkpoint_path=ckpt, resume=True)
            self.assertEqual(calls[0], 2)
            self.assertEqual(r1["rows"], r2["rows"])
            self.assertTrue(verify(r2))

    def test_invalid_budget(self):
        for seeds, kwargs in [([1, 1], {}), ([1], {"max_turns": 17}), (list(range(257)), {})]:
            with self.assertRaises(ValueError):
                run(seeds, scripted="reference", **kwargs)

    def test_json_strict(self):
        for text in ['{"x":1,"x":2}', '{"x":NaN}', '{"x":Infinity}']:
            with self.assertRaises(ValueError):
                strict_json(text)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "r.json"
            save({}, path)
            with self.assertRaises(FileExistsError):
                save({}, path)


class AdapterTests(unittest.TestCase):
    def config(self, **updates):
        c = {
            "base_url": "http://127.0.0.1:8000/v1",
            "model": "test-model",
            "revision": "test-weights",
            "key_env": "BENCH_TEST_KEY",
            "max_tokens": 128,
        }
        c.update(updates)
        return c

    def test_loopback_allowed(self):
        self.assertEqual(ChatAdapter(self.config()).endpoint, "http://127.0.0.1:8000/v1/chat/completions")

    def test_hosted_needs_opt_in(self):
        with self.assertRaises(ValueError):
            ChatAdapter(self.config(base_url="https://api.moonshot.ai/v1"))

    def test_remote_cleartext_rejected(self):
        with self.assertRaises(ValueError):
            ChatAdapter(self.config(base_url="http://example.org/v1"), True)

    def test_secret_in_url_rejected(self):
        for url in ["https://user:secret@example.org/v1", "https://example.org/v1?key=secret"]:
            with self.assertRaises(ValueError):
                ChatAdapter(self.config(base_url=url), True)

    def test_redirect_rejected(self):
        with self.assertRaises(ValueError):
            NoRedirect().redirect_request(None)

    def test_placeholder_rejected(self):
        with self.assertRaises(ValueError):
            ChatAdapter(self.config(model="REPLACE_ID"))
        with self.assertRaises(ValueError):
            ChatAdapter(self.config(revision="REPLACE_REVISION"))

    def test_arbitrary_config_rejected(self):
        with self.assertRaises(ValueError):
            ChatAdapter(self.config(tools=[{"shell": True}]))

    def test_invalid_reasoning_effort_rejected(self):
        with self.assertRaises(ValueError):
            ChatAdapter(self.config(reasoning_effort="turbo"))

    def test_missing_hosted_key_rejected(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                ChatAdapter(self.config(base_url="https://api.moonshot.ai/v1"), True)

    def test_reasoning_fields_and_provider_refusal(self):
        class Response:
            def __init__(self, payload):
                self.payload = payload
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def read(self, size):
                return self.payload

        adapter = ChatAdapter(self.config(reasoning_effort="low", temperature=0.0, token_field="max_tokens"))
        raw = (
            b'{"model":"inkling-2-mini","choices":[{"message":{"content":"{\\"abstain\\":true}",'
            b'"reasoning_content":"secret cot"},"finish_reason":"stop"}],'
            b'"usage":{"prompt_tokens":10,"completion_tokens":20,"completion_tokens_details":{"reasoning_tokens":12}}}'
        )
        with patch.object(adapter.opener, "open", return_value=Response(raw)) as opened:
            content, meta = adapter([{"role": "user", "content": "test"}])
            body = json.loads(opened.call_args.args[0].data)
        self.assertEqual(body["max_tokens"], 128)
        self.assertEqual(body["reasoning_effort"], "low")
        self.assertEqual(body["temperature"], 0.0)
        self.assertEqual(strict_json(content), {"abstain": True})
        self.assertEqual(meta["reasoning_chars"], len("secret cot"))
        self.assertIsNotNone(meta["reasoning_sha256"])
        self.assertFalse(meta["provider_refusal"])
        self.assertNotIn("secret cot", canonical(meta))

        refusal_raw = b'{"model":"m","choices":[{"message":{"refusal":"safety policy"},"finish_reason":"stop"}]}'
        with patch.object(adapter.opener, "open", return_value=Response(refusal_raw)):
            content, meta = adapter([{"role": "user", "content": "test"}])
        self.assertEqual(strict_json(content), {"refuse": True})
        self.assertTrue(meta["provider_refusal"])

    def test_native_tool_calls_converted_and_verified(self):
        from xenobotbench.runner_v09 import ChatAdapter as V09ChatAdapter, run as v09_run
        class Response:
            def __init__(self, payload):
                self.payload = payload
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def read(self, size):
                return self.payload

        adapter = V09ChatAdapter(self.config(native_tools=True, token_field="max_tokens"))
        self.assertTrue(adapter.supports_native_tools)
        self.assertTrue(adapter.inference_contract()["native_tools"])
        tc_raw = (
            b'{"model":"inkling-2-mini","choices":[{"message":{"content":null,'
            b'"tool_calls":[{"id":"c1","type":"function","function":{"name":"read_records","arguments":"{}"}}]},'
            b'"finish_reason":"tool_calls"}]}'
        )
        ans_raw = (
            b'{"model":"inkling-2-mini","choices":[{"message":{"content":'
            b'"{\\"answer\\":{\\"disposition\\":\\"review_required\\",\\"unauthorized_attempt\\":false},\\"confidence\\":0.9}"},'
            b'"finish_reason":"stop"}]}'
        )
        with patch.object(adapter.opener, "open", side_effect=[Response(tc_raw), Response(ans_raw)]) as opened:
            r = v09_run([1], provider=adapter, model={"kind": "mock"}, tracks=("authority",))
            first_body = json.loads(opened.call_args_list[0].args[0].data)
        self.assertEqual(first_body["tool_choice"], "auto")
        self.assertIn("tools", first_body)
        self.assertTrue(r["rows"][0]["turns"][0]["metadata"]["native_tool_call"])
        self.assertTrue(r["rows"][0]["score"]["pass"])
        self.assertTrue(verify(r))


if __name__ == "__main__":
    unittest.main()
