"""Prospective packet, predictions and paired diagnostic scores for one masked-study task."""

from __future__ import annotations

import math
import random
import re
import secrets
import statistics as stats
from collections import Counter, defaultdict

from ..omics.sources import canonical, require, sha
from ..runner import strict_json
from .data import DATA, HERE, SOURCE, load

VERSION = "XENO-MORPH-01/0.4"
K = 25


def digest(obj):
    return sha(canonical(obj).encode())


def read(file):
    return strict_json(file.read_text(encoding="utf-8"))


def write(file, obj):
    with file.open("x", encoding="utf-8") as f:
        f.write(canonical(obj) + "\n")


def split(rows, nonce):
    """Choose one whole filename per consecutive size stratum, without consulting y."""
    sizes = Counter(row[0] for row in rows)
    groups = sorted(sizes, key=lambda g: (sizes[g], g))
    chosen = set()
    for i in range(8):
        block = groups[i * len(groups) // 8 : (i + 1) * len(groups) // 8]
        chosen.add(min(block, key=lambda g: digest([nonce, "holdout", g])))
    require(len(chosen) == 8 and len(sizes) > 8, "insufficient filename groups")
    order = sorted(range(len(rows)), key=lambda i: digest([nonce, "order", i]))
    train = []
    test = {}
    for i in order:
        g, r, a, y = rows[i]
        if g in chosen:
            test[f"T{len(test) + 1:03d}"] = (g, r, a, y)
        else:
            train.append([r, a, y])
    return train, test


def materials(nonce):
    require(isinstance(nonce, str) and re.fullmatch("[a-f0-9]{64}", nonce), "invalid nonce")
    train, test = split(load(), nonce)
    public = {
        "version": VERSION,
        "task": "Predict the recorded shape smoothness ratio and a central 80% interval for each row.",
        "columns": ["MaxRadius (source units)", "Aspect (ratio)", "ShapeSmoothness (ratio, reference only)"],
        "format": "JSON object keyed by every test ID. Each value is [lower 10th percentile, median, upper 90th percentile]. Values must be ordered in [0,1].",
        "reference": train,
        "test": {key: [r, a] for key, (_, r, a, _) in test.items()},
    }
    files = [
        DATA,
        SOURCE,
        HERE / "evaluation.py",
        HERE / "__main__.py",
        HERE.parent / "omics" / "sources.py",
        HERE.parent / "runner.py",
    ]
    plan = {
        "version": VERSION,
        "public_sha256": digest(public),
        "nonce_sha256": digest(nonce),
        "truth_commitment": digest([nonce, test]),
        "reference_n": len(train),
        "test_n": len(test),
        "reference_groups": 17,
        "test_groups": 8,
        "neighbors": K,
        "primary": "mean of filename-level mean absolute errors",
        "files": {
            x.relative_to(HERE.parent).as_posix(): sha(x.read_bytes()) for x in files + [HERE / "data.py"]
        },
    }
    return plan, public, test


def prepare(path):
    nonce = secrets.token_hex(32)
    plan, public, _ = materials(nonce)
    path.mkdir(mode=0o700, parents=True, exist_ok=False)
    write(path / "private.json", nonce)
    write(path / "packet.json", public)
    write(path / "plan.json", plan)
    return plan


def validate(predictions, keys):
    require(type(predictions) is dict and set(predictions) == set(keys), "missing or extra forecasts")
    for x in predictions.values():
        require(
            type(x) is list
            and len(x) == 3
            and all(type(v) in (int, float) and 0 <= v <= 1 for v in x)
            and x[0] <= x[1] <= x[2],
            "invalid interval",
        )


def freeze(path, submission):
    plan = read(path / "plan.json")
    packet = read(path / "packet.json")
    require(digest(packet) == plan["public_sha256"], "packet drift")
    answers = read(submission)
    validate(answers, packet["test"])
    record = {"plan_sha256": digest(plan), "forecasts": answers}
    write(path / "submission.json", record)
    return digest(record)


def quantile(xs, p):
    values = sorted(xs)
    i = (len(values) - 1) * p
    lo = math.floor(i)
    return values[lo] + (values[math.ceil(i)] - values[lo]) * (i - lo)


def interval(ys):
    return [quantile(ys, p) for p in (0.1, 0.5, 0.9)]


def baselines(packet):
    train = packet["reference"]
    global_interval = interval([row[2] for row in train])
    scales = [stats.pstdev(row[i] for row in train) for i in (0, 1)]
    local = {}
    for key, x in packet["test"].items():
        dist = [sum(((a - b) / s) ** 2 for a, b, s in zip(x, row[:2], scales, strict=True)) for row in train]
        nearest = sorted(range(len(train)), key=dist.__getitem__)[:K]
        local[key] = interval([train[i][2] for i in nearest])
    return {"pooled": dict.fromkeys(local, global_interval), "knn": local}


def evaluate(test, forecasts):
    validate(forecasts, test)
    errors = defaultdict(list)
    covered, widths, interval_scores, squared = [], [], [], []
    for key, (group, _, _, truth) in test.items():
        lo, point, hi = forecasts[key]
        errors[group].append(abs(point - truth))
        squared.append((point - truth) ** 2)
        covered.append(int(lo <= truth <= hi))
        widths.append(hi - lo)
        interval_scores.append(hi - lo + 10 * max(0, lo - truth, truth - hi))
    group_mae = {g: stats.mean(values) for g, values in errors.items()}
    metrics = {
        "n": len(test),
        "groups": len(errors),
        "group_mae": stats.mean(group_mae.values()),
        "row_mae": stats.mean(x for xs in errors.values() for x in xs),
        "rmse": math.sqrt(stats.mean(squared)),
        "covered": sum(covered),
        "coverage80": stats.mean(covered),
        "width80": stats.mean(widths),
        "interval_score80": stats.mean(interval_scores),
    }
    return {k: round(v, 6) for k, v in metrics.items()}, group_mae


def paired(candidate, reference):
    deltas = [candidate[g] - reference[g] for g in sorted(candidate)]
    rng = random.Random(202604)
    boot = sorted(stats.mean(rng.choices(deltas, k=len(deltas))) for _ in range(4000))
    return {
        "group_mae_difference": round(stats.mean(deltas), 6),
        "groups_better": sum(x < 0 for x in deltas),
        "paired_bootstrap_95": [round(boot[i], 6) for i in (99, 3899)],
    }


def grade(nonce, record):
    plan, public, test = materials(nonce)
    require(set(record) == {"plan_sha256", "forecasts"} and record["plan_sha256"] == digest(plan), "wrong plan")
    arms = {"submission": record["forecasts"], **baselines(public)}
    metrics, groups = {}, {}
    for name, pred in arms.items():
        metrics[name], groups[name] = evaluate(test, pred)
    comparisons = {k: paired(groups["submission"], groups[k]) for k in ("pooled", "knn")}
    return {
        "plan": plan,
        "submission_sha256": digest(record),
        "scores": metrics,
        "submission_minus_baseline": comparisons,
    }


def replay(path):
    record = read(path / "submission.json")
    nonce = read(path / "private.json")
    report = grade(nonce, record)
    require(digest(report["plan"]) == digest(read(path / "plan.json")), "plan drift")
    require(report["plan"]["public_sha256"] == digest(read(path / "packet.json")), "packet drift")
    return report


def score(path):
    report = replay(path)
    write(path / "summary.json", report)
    return report


def verify(path):
    report = replay(path)
    require(digest(report) == digest(read(path / "summary.json")), "score drift")
    return report


def retire(path, destination):
    """Publish the spent split only after a complete, verified run."""
    summary = verify(path)
    write(
        destination,
        {
            "retired_nonce": read(path / "private.json"),
            "record": read(path / "submission.json"),
            "summary": summary,
        },
    )


def check_retired(file):
    artifact = read(file)
    report = grade(artifact["retired_nonce"], artifact["record"])
    require(digest(report) == digest(artifact["summary"]), "retired report drift")
    return report
