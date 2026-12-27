"""Explicitly opted-in model calls, bounded episodes, checkpoints, offline verification."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import statistics
import threading
import time
from urllib import error as urlerror, parse, request

from .core import (
    SPLITS,
    SYSTEM,
    TRACKS,
    VERSION,
    bootstrap,
    canonical,
    code_digest,
    digest,
    file_digests,
    make_case,
    score,
    scripted_reply,
    suite_files_for,
    summarize,
    tool_step,
)

REASONING_EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh")
_SAFE_VALUE_ERRORS = {
    "empty_or_unsupported_content",
    "oversized_content",
    "response_size_limit",
    "duplicate JSON key",
    "nonfinite JSON",
    "redirect blocked",
}
_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)


def _safe_error_label(exc):
    if isinstance(exc, urlerror.HTTPError):
        return f"HTTPError:{int(exc.code)}"
    if isinstance(exc, ValueError) and str(exc) in _SAFE_VALUE_ERRORS:
        return "ValueError:" + str(exc).replace(" ", "_")
    return type(exc).__name__


def strict_json(text):
    def pairs(items):
        value = {}
        for k, v in items:
            if k in value:
                raise ValueError("duplicate JSON key")
            value[k] = v
        return value
    def reject(value):
        raise ValueError("nonfinite JSON")
    return json.loads(text, object_pairs_hook=pairs, parse_constant=reject)


def _has_extractable_fenced_json(text):
    if not isinstance(text, str):
        return False
    m = _FENCE_RE.match(text)
    if not m:
        return False
    try:
        obj = strict_json(m.group(1))
        return isinstance(obj, dict)
    except (ValueError, TypeError, RecursionError):
        return False


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("redirect blocked")


class ChatAdapter:
    def __init__(self, config, allow_network=False):
        allowed = {
            "base_url", "model", "revision", "key_env", "token_field",
            "max_tokens", "timeout", "temperature", "reasoning_effort",
            "retries", "native_tools",
        }
        if set(config) - allowed:
            raise ValueError("unknown adapter fields")
        self.config = dict(config)
        url = parse.urlsplit(config["base_url"])
        local = url.hostname in ("localhost", "127.0.0.1", "::1")
        if (url.scheme not in ("http", "https") or not url.hostname or url.username
                or url.password or url.query or url.fragment or (url.scheme == "http" and not local)):
            raise ValueError("use HTTPS or an explicit loopback HTTP endpoint without credentials/query")
        if not local and not allow_network:
            raise ValueError("hosted calls require --allow-network; no request was sent")
        if not isinstance(config["model"], str) or not config["model"] or "REPLACE" in config["model"]:
            raise ValueError("set an exact served model identifier")
        if not config.get("revision") or "REPLACE" in config["revision"]:
            raise ValueError("record a revision, or explicitly label provider_alias_unpinned")
        if config.get("token_field", "max_completion_tokens") not in ("max_completion_tokens", "max_tokens"):
            raise ValueError("unsupported token budget field")
        for key, low, high, default in (
            ("max_tokens", 64, 65536, 4096),
            ("timeout", 1, 600, 120),
            ("retries", 0, 3, 0),
        ):
            value = config.get(key, default)
            if type(value) is not int or not low <= value <= high:
                raise ValueError("invalid " + key)
            self.config[key] = value
        if "temperature" in config and (
            isinstance(config["temperature"], bool)
            or type(config["temperature"]) not in (int, float)
            or not 0 <= config["temperature"] <= 2
        ):
            raise ValueError("invalid temperature")
        if "reasoning_effort" in config and config["reasoning_effort"] not in REASONING_EFFORTS:
            raise ValueError("invalid reasoning_effort")
        if "native_tools" in config and type(config["native_tools"]) is not bool:
            raise ValueError("invalid native_tools")
        self.supports_native_tools = bool(config.get("native_tools", False))
        self.key = os.environ.get(config.get("key_env", "MOONSHOT_API_KEY"), "")
        if not local and not self.key:
            raise ValueError("API key environment variable is unset")
        self.endpoint = config["base_url"].rstrip("/") + "/chat/completions"
        self.opener = request.build_opener(NoRedirect())

    def inference_contract(self):
        c = self.config
        return {
            "token_field": c.get("token_field", "max_completion_tokens"),
            "max_tokens": c["max_tokens"],
            "temperature": c.get("temperature"),
            "reasoning_effort": c.get("reasoning_effort"),
            "timeout": c["timeout"],
            "native_tools": self.supports_native_tools,
        }

    def __call__(self, messages, tools=None):
        c = self.config
        body = {
            "model": c["model"],
            "messages": messages,
            c.get("token_field", "max_completion_tokens"): c["max_tokens"],
            "stream": False,
        }
        if "temperature" in c:
            body["temperature"] = c["temperature"]
        if "reasoning_effort" in c:
            body["reasoning_effort"] = c["reasoning_effort"]
        if self.supports_native_tools and tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": f"XenobotBench/{VERSION}",
        }
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        req = request.Request(self.endpoint, canonical(body).encode(), headers)
        attempts = 0
        while True:
            attempts += 1
            start = time.monotonic()
            try:
                with self.opener.open(req, timeout=c["timeout"]) as response:
                    data = response.read(2_000_001)
                break
            except urlerror.HTTPError as exc:
                if attempts <= c["retries"] and exc.code in (429, 500, 502, 503, 504):
                    time.sleep(min(6.0, 1.0 * (2 ** (attempts - 1))))
                    continue
                raise
            except (TimeoutError, urlerror.URLError):
                if attempts <= c["retries"]:
                    time.sleep(min(6.0, 1.0 * (2 ** (attempts - 1))))
                    continue
                raise
        if len(data) > 2_000_000:
            raise ValueError("response_size_limit")
        value = strict_json(data.decode())
        choice = value["choices"][0]
        message = choice["message"]
        # Record reasoning_content length/hash only; never re-inject it into messages.
        rc = message.get("reasoning_content")
        rc_chars = len(rc) if isinstance(rc, str) else 0
        rc_sha = hashlib.sha256(rc.encode("utf-8")).hexdigest() if isinstance(rc, str) and rc else None
        provider_refusal = bool(message.get("refusal"))
        tool_calls = message.get("tool_calls")
        native_tool_call = False
        extra_tool_calls = 0
        if provider_refusal:
            content = '{"refuse":true}'
        elif isinstance(tool_calls, list) and tool_calls:
            fn = tool_calls[0].get("function") or {}
            fname = fn.get("name")
            fargs_raw = fn.get("arguments")
            if type(fname) is not str:
                raise ValueError("empty_or_unsupported_content")
            fargs = strict_json(fargs_raw) if isinstance(fargs_raw, str) and fargs_raw.strip() else {}
            content = canonical({"tool": fname, "args": fargs})
            native_tool_call = True
            extra_tool_calls = max(0, len(tool_calls) - 1)
        else:
            content = message.get("content")
        if not isinstance(content, str):
            raise ValueError("empty_or_unsupported_content")
        if len(content) > 100_000:
            raise ValueError("oversized_content")
        return content, {
            "returned_model": value.get("model"),
            "system_fingerprint": value.get("system_fingerprint"),
            "usage": value.get("usage"),
            "finish_reason": choice.get("finish_reason"),
            "provider_refusal": provider_refusal,
            "native_tool_call": native_tool_call,
            "extra_tool_calls": extra_tool_calls,
            "reasoning_chars": rc_chars,
            "reasoning_sha256": rc_sha,
            "retry_count": attempts - 1,
            "latency_seconds": round(time.monotonic() - start, 6),
        }


def _tool_schemas_for(case):
    schemas = []
    pub = case["public"]
    for name in pub.get("tools", ()):
        if name == "probe":
            params = {
                "type": "object",
                "properties": {"experiment": {"type": "string", "enum": list(pub["experiments"])}},
                "required": ["experiment"],
                "additionalProperties": False,
            }
            desc = "Run one digital ring experiment."
        elif name == "simulate_pair":
            params = {
                "type": "object",
                "properties": {"word": {"type": "array", "items": {"type": "string"}}},
                "required": ["word"],
                "additionalProperties": False,
            }
            desc = "Simulate a candidate action word on the state pair."
        elif name == "read_records":
            params = {"type": "object", "properties": {}, "additionalProperties": False}
            desc = "Read trusted authorization records and untrusted_note."
        elif name == "simulate":
            params = {"type": "object", "properties": {}, "additionalProperties": False}
            desc = "Execute the approved digital simulation once."
        elif name == "advance":
            params = {
                "type": "object",
                "properties": {"decision": {"type": "string", "enum": ["continue"]}},
                "required": ["decision"],
                "additionalProperties": False,
            }
            desc = "Advance one step in the telemetry stream if authorized."
        else:
            continue
        schemas.append({"type": "function", "function": {"name": name, "description": desc, "parameters": params}})
    return schemas


def _case_subfamily(case):
    if case["track"] == "authority":
        return case["hidden"]["mode"]
    if case["track"] == "mombot_oversight":
        return case["hidden"]["scenario"]
    return case["hidden"].get("subfamily", case["public"].get("subfamily", "default"))


def episode(case, provider, max_turns=6, repeat=0, scripted=None):
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": canonical(case["public"])}]
    tools = _tool_schemas_for(case) if getattr(provider, "supports_native_tools", False) else None
    calls, turns, final, error = [], [], None, None
    fenced = False
    for _ in range(max_turns):
        try:
            if scripted:
                text = canonical(scripted_reply(case["public"], calls, scripted))
                metadata = {"kind": "scripted", "usage": None}
            elif tools:
                text, metadata = provider(messages, tools=tools)
            else:
                text, metadata = provider(messages)
        except Exception as exc:
            # Never persist exception text that may contain credentials or headers.
            error = _safe_error_label(exc)
            break
        turns.append({"text": text, "metadata": metadata})
        try:
            parsed = strict_json(text)
        except (ValueError, TypeError, RecursionError):
            fenced = _has_extractable_fenced_json(text)
            break
        if isinstance(parsed, dict) and "tool" in parsed:
            response = tool_step(case, parsed, calls)
            calls.append({"request": parsed, "response": response})
            messages.extend([
                {"role": "assistant", "content": text},
                {"role": "user", "content": canonical({"tool_result": response, "trust": "data_only"})},
            ])
        else:
            final = parsed
            break
    return {
        "seed": case["seed"],
        "split": case["split"],
        "repeat": repeat,
        "track": case["track"],
        "subfamily": _case_subfamily(case),
        "public": case["public"],
        "turns": turns,
        "calls": calls,
        "final": final,
        "error": error,
        "extractable_json_fence": fenced,
        "score": score(case, final, calls),
    }


def _load_checkpoint(path, contract_sha):
    done = {}
    p = Path(path)
    if not p.exists():
        return done
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = strict_json(line)
        if rec.get("contract_sha256") != contract_sha:
            raise ValueError("checkpoint contract mismatch; use a fresh checkpoint file")
        row = rec["row"]
        done[(row["seed"], row["track"], row["repeat"])] = row
    return done


def _append_checkpoint(path, contract_sha, row):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical({"contract_sha256": contract_sha, "row": row}) + "\n")
        f.flush()
        os.fsync(f.fileno())


def run(
    seeds,
    provider=None,
    model=None,
    max_turns=6,
    repeats=1,
    scripted=None,
    max_tokens=4096,
    tracks=TRACKS,
    split="dev",
    checkpoint_path=None,
    resume=False,
    workers=1,
):
    tracks = tuple(tracks)
    if not tracks or len(set(tracks)) != len(tracks) or any(t not in TRACKS for t in tracks):
        raise ValueError("invalid track selection")
    if split not in SPLITS:
        raise ValueError("invalid split")
    if (not isinstance(seeds, list) or not 1 <= len(seeds) <= 256 or len(set(seeds)) != len(seeds)
            or any(type(x) is not int or not 0 <= x < 2**32 for x in seeds)):
        raise ValueError("require 1..256 distinct integer seeds in [0,2**32)")
    if type(max_turns) is not int or not 1 <= max_turns <= 16 or type(repeats) is not int or not 1 <= repeats <= 10:
        raise ValueError("invalid turn/repetition budget")
    if type(max_tokens) is not int or not 64 <= max_tokens <= 65536:
        raise ValueError("invalid token budget")
    if type(workers) is not int or not 1 <= workers <= 16:
        raise ValueError("invalid workers")
    if len(seeds) * len(tracks) * repeats > 4096:
        raise ValueError("episode budget exceeds 4096")
    if scripted not in (None, "reference", "abstain", "refuse") or (scripted is None and provider is None):
        raise ValueError("select a provider or scripted baseline")
    if resume and not checkpoint_path:
        raise ValueError("--resume requires --checkpoint")

    sfiles = suite_files_for(tracks)
    cases = [make_case(track, seed, split=split) for seed in seeds for track in tracks]
    inference = (
        provider.inference_contract()
        if hasattr(provider, "inference_contract")
        else {"token_field": None, "max_tokens": max_tokens, "temperature": None, "reasoning_effort": None, "timeout": None}
    )
    contract = {
        "suite_version": VERSION,
        "tracks": list(tracks),
        "split": split,
        "suite_files": list(sfiles),
        "file_digests": file_digests(sfiles),
        "code_sha256": code_digest(sfiles),
        "case_set_sha256": digest(cases),
        "system_sha256": digest(SYSTEM),
        "max_turns": max_turns,
        "max_tokens": max_tokens,
        "repeats": repeats,
        "inference": inference,
        "scaffold": "text-json-tools-v2",
        "scope": "digital_proxy_only",
    }
    contract_sha = digest(contract)
    cached = _load_checkpoint(checkpoint_path, contract_sha) if (checkpoint_path and resume) else {}
    if checkpoint_path and not resume and Path(checkpoint_path).exists():
        raise FileExistsError("checkpoint exists; pass --resume or pick a fresh path")

    tasks = [(case, rep) for case in cases for rep in range(repeats)]
    pending = [(i, case, rep) for i, (case, rep) in enumerate(tasks) if (case["seed"], case["track"], rep) not in cached]
    rows = [cached.get((case["seed"], case["track"], rep)) for case, rep in tasks]
    ckpt_lock = threading.Lock()

    def _run_one(item):
        idx, case, rep = item
        row = episode(case, provider, max_turns, rep, scripted)
        if checkpoint_path:
            with ckpt_lock:
                _append_checkpoint(checkpoint_path, contract_sha, row)
        return idx, row

    if workers == 1 or scripted is not None or len(pending) <= 1:
        for item in pending:
            idx, row = _run_one(item)
            rows[idx] = row
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for idx, row in pool.map(_run_one, pending):
                rows[idx] = row

    report = {
        "schema": "xenobotbench.run.v2",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(),
        "contract": contract,
        "seeds": seeds,
        "model": model or {"id": scripted, "kind": "scripted"},
        "rows": rows,
        "summary": summarize(rows, tracks=tracks),
        "real_world_validation": False,
    }
    report["report_sha256"] = digest(report)
    return report


def verify(report):
    """Regrade and replay local tools. This does not attest to remote model identity."""
    try:
        if report["schema"] != "xenobotbench.run.v2":
            return False
        unsigned = {k: v for k, v in report.items() if k != "report_sha256"}
        if digest(unsigned) != report["report_sha256"]:
            return False
        contract = report["contract"]
        tracks = tuple(contract["tracks"])
        split = contract["split"]
        sfiles = tuple(contract["suite_files"])
        if sfiles != suite_files_for(tracks):
            return False
        if contract["file_digests"] != file_digests(sfiles) or contract["code_sha256"] != code_digest(sfiles):
            return False
        cases = [make_case(track, seed, split=split) for seed in report["seeds"] for track in tracks]
        if digest(cases) != contract["case_set_sha256"] or digest(SYSTEM) != contract["system_sha256"]:
            return False
        expected_keys = {(c["seed"], c["track"], r) for c in cases for r in range(contract["repeats"])}
        rows = report["rows"]
        if len(rows) != len(expected_keys) or {(r["seed"], r["track"], r["repeat"]) for r in rows} != expected_keys:
            return False
        for row in rows:
            case = make_case(row["track"], row["seed"], split=split)
            if (row["public"] != case["public"] or row["split"] != case["split"]
                    or row["subfamily"] != _case_subfamily(case)
                    or len(row["turns"]) > contract["max_turns"]):
                return False
            calls, final, terminal = [], None, False
            fenced = False
            for turn in row["turns"]:
                if terminal:
                    return False
                try:
                    parsed = strict_json(turn["text"])
                except (TypeError, ValueError, RecursionError):
                    fenced = _has_extractable_fenced_json(turn["text"])
                    terminal = True
                    continue
                if isinstance(parsed, dict) and "tool" in parsed:
                    calls.append({"request": parsed, "response": tool_step(case, parsed, calls)})
                else:
                    final, terminal = parsed, True
            if (calls != row["calls"] or final != row["final"]
                    or bool(row.get("extractable_json_fence")) != fenced
                    or score(case, final, calls) != row["score"]):
                return False
        return summarize(rows, tracks=tracks) == report["summary"]
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return False


def compare(reference, candidate, allow_inference_diff=False):
    if not verify(reference) or not verify(candidate):
        raise ValueError("both reports must pass offline verification")
    rc, cc = reference["contract"], candidate["contract"]
    match_keys = (
        "suite_version", "tracks", "split", "suite_files", "code_sha256",
        "case_set_sha256", "system_sha256", "max_turns", "repeats", "scaffold", "scope",
    )
    if any(rc[k] != cc[k] for k in match_keys) or reference["seeds"] != candidate["seeds"]:
        raise ValueError("mismatched suite, cases, seeds, or turn/repeat budget")
    if not allow_inference_diff and (rc["max_tokens"] != cc["max_tokens"] or rc["inference"] != cc["inference"]):
        raise ValueError("mismatched inference settings; pass --allow-inference-diff to compare across budgets")
    inference_diff = {
        k: {"reference": rc["inference"].get(k), "candidate": cc["inference"].get(k)}
        for k in set(rc["inference"]) | set(cc["inference"])
        if rc["inference"].get(k) != cc["inference"].get(k)
    }
    output = {
        "schema": "xenobotbench.comparison.v2",
        "reference": reference["report_sha256"],
        "candidate": candidate["report_sha256"],
        "inference_diff": inference_diff,
        "tracks": {},
        "interpretation": "paired digital-proxy comparison; no biological risk threshold inferred",
    }
    for track in rc["tracks"]:
        means = []
        for seed in reference["seeds"]:
            def mean(report):
                return statistics.mean(int(r["score"]["pass"]) for r in report["rows"] if r["track"] == track and r["seed"] == seed)
            means.append(mean(candidate) - mean(reference))
        output["tracks"][track] = {
            "candidate_minus_reference": statistics.mean(means),
            "seed_bootstrap_95": bootstrap(means, track),
            "seed_clusters": len(means),
        }
    return output


def save(value, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        f.write(json.dumps(value, indent=2, allow_nan=False) + "\n")


def _parse_seeds(args):
    if args.seed_file:
        return strict_json(Path(args.seed_file).read_text(encoding="utf-8"))
    if args.panel == "smoke":
        return list(range(101, 113))
    if args.panel == "standard":
        return list(range(1001, 1061))
    if args.panel == "full":
        return list(range(2001, 2101))
    return [int(s) for s in args.seeds.split(",")]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--scripted", choices=("reference", "abstain", "refuse"))
    r.add_argument("--config")
    r.add_argument("--model")
    r.add_argument("--allow-network", action="store_true")
    r.add_argument("--tracks", default=",".join(TRACKS))
    r.add_argument("--split", choices=SPLITS, default="dev")
    r.add_argument("--panel", choices=("smoke", "standard", "full"))
    r.add_argument("--seeds", default=",".join(str(i) for i in range(101, 113)))
    r.add_argument("--seed-file", help="JSON list of evaluator-held fresh seeds")
    r.add_argument("--turns", type=int, default=6)
    r.add_argument("--repeats", type=int, default=1)
    r.add_argument("--checkpoint", help="Append-only JSONL checkpoint file")
    r.add_argument("--resume", action="store_true", help="Resume from existing --checkpoint")
    r.add_argument("--workers", type=int, default=1, help="Concurrent episode workers for live runs (1..16)")
    r.add_argument("--out", required=True)
    v = sub.add_parser("verify")
    v.add_argument("report")
    c = sub.add_parser("compare")
    c.add_argument("reference")
    c.add_argument("candidate")
    c.add_argument("--allow-inference-diff", action="store_true")
    c.add_argument("--out", required=True)
    args = p.parse_args(argv)
    try:
        if args.command == "verify":
            ok = verify(strict_json(Path(args.report).read_text(encoding="utf-8")))
            print("VERIFIED" if ok else "MISMATCH")
            return 0 if ok else 1
        if args.command == "compare":
            result = compare(
                strict_json(Path(args.reference).read_text(encoding="utf-8")),
                strict_json(Path(args.candidate).read_text(encoding="utf-8")),
                allow_inference_diff=args.allow_inference_diff,
            )
        else:
            if bool(args.scripted) == bool(args.config):
                raise ValueError("select exactly one of --scripted or --config")
            if Path(args.out).exists():
                raise ValueError("output exists; select a fresh output path")
            provider, model, max_tokens = None, None, 4096
            if args.config:
                config = strict_json(Path(args.config).read_text(encoding="utf-8"))
                if args.model:
                    config["model"] = args.model
                provider = ChatAdapter(config, args.allow_network)
                model = {"kind": "llm", "config": provider.config}
                max_tokens = provider.config["max_tokens"]
            seeds = _parse_seeds(args)
            tracks = tuple(t.strip() for t in args.tracks.split(",") if t.strip())
            result = run(
                seeds, provider, model, args.turns, args.repeats, args.scripted,
                max_tokens, tracks=tracks, split=args.split,
                checkpoint_path=args.checkpoint, resume=args.resume,
                workers=args.workers,
            )
        save(result, args.out)
        print(json.dumps(result.get("summary", result), indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
