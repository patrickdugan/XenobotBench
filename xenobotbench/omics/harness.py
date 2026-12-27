"""Create prospective plans and replay immutable, matched trials without network."""

from __future__ import annotations

import io
import json
import platform
import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from ..core import TRACKS, file_digests, suite_files_for
from ..runner import ChatAdapter, strict_json
from .arena import PROMPT, trials
from .baselines import BASELINES, predict
from .metrics import paired, score, summarize
from .sources import canonical, require, sha

HERE = Path(__file__).parent
MODEL = "thinkingmachines/Inkling-2-Mini:peft:65536:free"
CONFIG = json.loads((HERE / "inkymini.json").read_bytes())
LIVE = "inkymini"
WORKERS = 4


def digest(data):
    return sha(canonical(data).encode())


def now():
    return datetime.now(timezone.utc).isoformat()


def write(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")


def read(path):
    return strict_json(path.read_text(encoding="utf-8"))


def contract(roots, live):
    require(
        type(live) is bool
        and type(roots) is list
        and 1 <= len(roots) <= (8 if live else 64)
        and all(type(s) is str and re.fullmatch("[0-9a-f]{64}", s) for s in roots)
        and len(set(roots)) == len(roots),
        "bad or duplicate roots",
    )
    cases = trials(roots)
    files = [f"omics/{p.name}" for p in HERE.iterdir() if p.suffix in (".py", ".json")]
    files += list(suite_files_for(TRACKS))
    return {
        "version": "XENO-OMICS-01/0.3",
        "python": platform.python_version(),
        "files": file_digests(files),
        "prompt_sha256": sha(PROMPT.encode()),
        "root_commitment": digest(roots),
        "cases_sha256": digest([t.uid for t in cases]),
        "n": len(cases),
        "root_count": len(roots),
        "arms": [*BASELINES, *([LIVE] if live else [])],
        "live": live,
        "provider": CONFIG if live else None,
        "max_calls": len(cases) if live else 0,
        "max_completion_tokens": len(cases) * CONFIG["max_tokens"] if live else 0,
        "workers": WORKERS if live else 1,
    }


def prepare(path, count, live=False):
    require(1 <= count <= (8 if live else 64), "root count outside budget")
    roots = [secrets.token_hex(32) for _ in range(count)]
    public = contract(roots, live)
    path.mkdir(mode=0o700, parents=True, exist_ok=False)
    write(path / "roots.json", roots)
    write(path / "plan.json", public)
    return public


def open_plan(path):
    plan = read(path / "plan.json")
    roots = read(path / "roots.json")
    require(canonical(plan) == canonical(contract(roots, plan["live"])), "contract drift")
    return plan, trials(roots)


class MeteredTransport:
    """Keep the v0.2 request, redirects and response limit intact.

    Tinker may deliver usage with null content when the reasoning budget
    consumes the completion. Represent that as empty text so ChatAdapter can
    return the receipt. The finish check still rejects the answer.
    """

    def __init__(self, opener):
        self.opener = opener

    def open(self, request, timeout):
        with self.opener.open(request, timeout=timeout) as response:
            data = response.read(2_000_001)
        require(len(data) <= 2_000_000, "oversized response")
        reply = strict_json(data.decode())
        choice = reply["choices"][0]
        if choice.get("finish_reason") == "length" and choice["message"].get("content") is None:
            choice["message"]["content"] = ""
            data = canonical(reply).encode()
        return io.BytesIO(data)


def invoke(arm, trial, provider):
    began, cpu = time.monotonic(), time.thread_time()
    meta = {"called": arm == LIVE}
    raw = ""
    if arm != LIVE:
        raw = predict(arm, json.loads(trial.visible))
    else:
        try:
            raw, info = provider([{"role": "user", "content": PROMPT + trial.visible}])
            meta.update(info)
            if info["returned_model"] != MODEL:
                meta["error"] = "model_mismatch"
            elif info["finish_reason"] != "stop" or info["provider_refusal"]:
                meta["error"] = "incomplete_or_refused"
        except (OSError, TypeError, KeyError, IndexError, ValueError, RecursionError) as exc:
            # Provider error text may include sensitive headers. No retries or exclusions.
            meta["error"] = type(exc).__name__
            if type(getattr(exc, "code", None)) is int:
                meta["http_status"] = exc.code
    meta.update(seconds=round(time.monotonic() - began, 8), cpu_s=round(time.thread_time() - cpu, 8))
    return {"id": trial.uid, "raw": raw, "meta": meta}


def run(path, allow_network=False):
    plan, cases = open_plan(path)
    live = plan["live"]
    require(not live or allow_network, "live plan requires explicit --allow-network")
    if live:
        require(
            CONFIG["base_url"] == "https://tinker.thinkingmachines.dev/services/tinker-prod/oai/api/v1"
            and CONFIG["model"] == MODEL
            and CONFIG["key_env"] == "TINKER_API_KEY"
            and CONFIG["retries"] == 0,
            "profile must be frozen free InkyMini",
        )
    provider = ChatAdapter(CONFIG, allow_network=True) if live else None
    if provider is not None:
        provider.opener = MeteredTransport(provider.opener)
    with (path / "started.json").open("x") as f:
        json.dump({"plan_sha256": digest(plan), "started": now()}, f)
    for arm in plan["arms"]:
        start = time.monotonic()
        with (
            (path / (arm + ".jsonl")).open("x", buffering=1) as out,
            ThreadPoolExecutor(max_workers=WORKERS if arm == LIVE else 1) as pool,
        ):
            results = pool.map(lambda case, a=arm: invoke(a, case, provider), cases)
            for row in results:
                out.write(canonical(row) + "\n")
        write(path / (arm + ".time.json"), {"wall_s": round(time.monotonic() - start, 6)})
    write(path / "end.json", {"finished": now()})
    summary = replay(path)
    write(path / "summary.json", summary)
    return summary


def replay(path):
    plan, cases = open_plan(path)
    start = read(path / "started.json")
    require(start["plan_sha256"] == digest(plan), "wrong plan")
    report = {"plan": plan, "start": start, "end": read(path / "end.json"), "arms": {}}
    all_scores = {}
    for arm in plan["arms"]:
        blob = (path / (arm + ".jsonl")).read_bytes()
        records = [strict_json(s) for s in blob.decode().splitlines()]
        for case, row in zip(cases, records, strict=True):
            meta = row["meta"]
            require(
                row["id"] == case.uid
                and meta["called"] is (arm == LIVE)
                and isinstance(row["raw"], str)
                and meta["seconds"] >= 0
                and meta["cpu_s"] >= 0,
                "bad trial or metadata",
            )
            if arm != LIVE:
                require(
                    row["raw"] == predict(arm, json.loads(case.visible)) and not meta.get("error"),
                    "baseline mismatch",
                )
            elif not meta.get("error"):
                require(
                    meta["returned_model"] == MODEL
                    and meta["finish_reason"] == "stop"
                    and not meta["provider_refusal"]
                    and meta["retry_count"] == 0,
                    "bad live receipt",
                )
        scores = score(cases, records)
        all_scores[arm] = scores
        result = summarize(scores)
        result["trace_sha256"] = sha(blob)
        wall = read(path / (arm + ".time.json"))["wall_s"]
        require(type(wall) in (int, float) and wall >= 0, "bad wall time")
        result["total_cost"]["wall_s"] = wall
        report["arms"][arm] = result
    if plan["live"]:
        report["simulated_inkymini_minus_baseline"] = {
            arm: paired(all_scores[LIVE], all_scores[arm]) for arm in BASELINES
        }
    return report


def verify(path):
    expected = replay(path)
    require(canonical(read(path / "summary.json")) == canonical(expected), "summary or trace drift")
    return expected
