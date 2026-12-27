"""Create-only campaigns, restricted inference profile, offline receipt replay."""

from __future__ import annotations

import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor

from ..omics.harness import MODEL, MeteredTransport, digest, now, read, write
from ..omics.metrics import costs
from ..omics.sources import canonical, require, sha
from ..runner import ChatAdapter, strict_json
from . import VERSION
from .arena import FIXED, trials
from .data import HERE, load
from .scoring import controls, evaluate

PROFILE = HERE.parent / "omics" / "inkymini.json"
CONFIG_HASH = "bd1eec6e581b10d18298948abea802d1b1a29534978daa7949c71bc4b7b1dff5"
AUTHOR_HASH = "acce89f3a8777c13572ffa705d2b0371becea5c4b68f9a981c07b5ec6c8cee18"
WORKERS = 4


def profile():
    data = PROFILE.read_bytes()
    require(sha(data) == CONFIG_HASH, "InkyMini profile drift")
    return strict_json(data.decode())


def materials(seed, live):
    require(type(seed) is str and re.fullmatch("[0-9a-f]{64}", seed) and type(live) is bool, "invalid plan")
    cases = trials(load(), seed)
    files = [*HERE.glob("*.py"), HERE / "observations.json", HERE / "sources.json", HERE.parent / "runner.py"]
    files += [HERE.parent / "omics" / name for name in ("arena.py", "harness.py", "metrics.py", "sources.py")]
    config = profile() if live else None
    plan = {
        "version": VERSION,
        "seed": seed,
        "live": live,
        "files": {p.relative_to(HERE.parent).as_posix(): sha(p.read_bytes()) for p in sorted(files)},
        "provider": config,
        "max_calls": len(cases) if live else 0,
        "max_completion_tokens": len(cases) * config["max_tokens"] if live else 0,
        "workers": WORKERS if live else 0,
        "cases_sha256": digest([t.uid for t in cases]),
    }
    return plan, cases


def prompts(cases):
    return [{"id": t.uid, "prompt": t.visible} for t in cases]


def prepare(path, live=False):
    plan, cases = materials(secrets.token_hex(32), live)
    path.mkdir(mode=0o700, parents=True, exist_ok=False)
    write(path / "plan.json", plan)
    write(path / "prompts.json", prompts(cases))
    return len(cases)


def invoke(provider, t):
    started, cpu = time.monotonic(), time.thread_time()
    meta = {"called": True}
    raw = ""
    try:
        raw, info = provider([{"role": "user", "content": t.visible}])
        for k in (
            "returned_model",
            "finish_reason",
            "provider_refusal",
            "retry_count",
            "usage",
            "system_fingerprint",
        ):
            meta[k] = info.get(k)
        if meta["returned_model"] != MODEL:
            meta["error"] = "model_mismatch"
        elif meta["finish_reason"] != "stop" or meta["provider_refusal"]:
            meta["error"] = "incomplete_or_refused"
    except (OSError, ValueError, TypeError, IndexError, KeyError, RecursionError) as exc:
        meta["error"] = type(exc).__name__
        if type(getattr(exc, "code", None)) is int:
            meta["http_status"] = exc.code
    meta.update(seconds=round(time.monotonic() - started, 6), cpu_s=round(time.thread_time() - cpu, 6))
    return {"id": t.uid, "raw": raw, "meta": meta}


def parse(row):
    meta = row["meta"]
    require(meta["called"] is True and type(row["raw"]) is str, "invalid receipt")
    for field in ("cpu_s", "seconds"):
        require(type(meta[field]) in (int, float) and 0 <= meta[field] < float("inf"), "invalid timing")
    if meta.get("error"):
        return None
    require(
        meta["returned_model"] == MODEL
        and meta["retry_count"] == 0
        and meta["finish_reason"] == "stop"
        and meta["provider_refusal"] is False,
        "incomplete receipt",
    )
    try:
        return strict_json(row["raw"])
    except (ValueError, RecursionError):
        return None


def replay(record):
    plan = record["plan"]
    expected, cases = materials(plan["seed"], plan["live"])
    require(canonical(plan) == canonical(expected), "plan drift")
    rows = load()
    out = {"statistical": controls(rows)}
    if record["author"] is not None:
        author = record["author"]
        require(
            digest(author) == AUTHOR_HASH and set(author["claims"]) == set(FIXED), "assistant freeze mismatch"
        )
        answers = {t.uid: author["claims"][t.panel] for t in cases if t.root == "fixed"}
        out["assistant"] = evaluate(rows, cases, author["forecasts"], answers, author=True)
        out["assistant"]["cost"] = None
    require(
        type(record["wall_s"]) in (int, float) and 0 <= record["wall_s"] < float("inf"), "invalid elapsed time"
    )
    receipts = record["receipts"]
    if plan["live"]:
        predicted, answers = {}, {}
        for t, r in zip(cases, receipts, strict=True):
            require(t.uid == r["id"], "unexpected response ID")
            if t.root == "forecast":
                predicted[t.panel] = parse(r)
            else:
                answers[t.uid] = parse(r)
        live = evaluate(rows, cases, predicted, answers)
        live["cost"] = costs(receipts)
        live["cost"]["wall_s"] = record["wall_s"]
        out["inkymini"] = live
    else:
        require(receipts == [] and record["wall_s"] == 0, "unexpected network data")
    return {"record_sha256": digest(record), **out}


def open_plan(path):
    plan = read(path / "plan.json")
    expected, cases = materials(plan["seed"], plan["live"])
    require(
        canonical(plan) == canonical(expected) and read(path / "prompts.json") == prompts(cases),
        "plan or prompt drift",
    )
    return plan, cases


def score_submission(path, submission):
    """One answer per opaque prompt ID. Explicit null is scored as invalid."""
    _, cases = open_plan(path)
    responses = read(submission)
    require(type(responses) is dict and set(responses) == {t.uid for t in cases}, "submission IDs differ")
    write(path / "submission.json", responses)
    numeric = {t.panel: responses[t.uid] for t in cases if t.root == "forecast"}
    answers = {t.uid: responses[t.uid] for t in cases if t.root != "forecast"}
    scores = evaluate(load(), cases, numeric, answers)
    write(path / "submission-scores.json", {"submission_sha256": digest(responses), "scores": scores})


def run(path, allow_network=False, author_path=None):
    plan, cases = open_plan(path)
    author = None
    if author_path:
        author = read(author_path)
        require(digest(author) == AUTHOR_HASH, "assistant freeze mismatch")
    provider = None
    if plan["live"]:
        require(allow_network, "requires explicit --allow-network")
        provider = ChatAdapter(profile(), allow_network=True)
        provider.opener = MeteredTransport(provider.opener)
    record = {"plan": plan, "author": author, "started": now(), "receipts": [], "wall_s": 0}
    write(path / "started.json", {"started": record["started"], "commitment": digest(record)})
    if provider is not None:
        start = time.monotonic()
        with (path / "receipts.jsonl").open("x", buffering=1) as output, ThreadPoolExecutor(WORKERS) as pool:
            for row in pool.map(lambda t: invoke(provider, t), cases):
                output.write(canonical(row) + "\n")
                record["receipts"].append(row)
        record["wall_s"] = round(time.monotonic() - start, 6)
    record["finished"] = now()
    report = {"record": record, "scores": replay(record)}
    write(path / "report.json", report)
    return report["scores"]


def verify(file):
    obj = read(file)
    require(canonical(obj["scores"]) == canonical(replay(obj["record"])), "score or receipt drift")
    return obj["scores"]
