"""Exploratory 2,048-token arm. Same three public prompts, one call each. No substitutions."""

import argparse
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from xenobotbench.omics.harness import MeteredTransport, digest, now, read, write
from xenobotbench.omics.metrics import costs
from xenobotbench.omics.sources import canonical, require, sha
from xenobotbench.repair.data import load, split
from xenobotbench.repair.harness import invoke, materials, parse, profile, verify
from xenobotbench.repair.scoring import numeric_score
from xenobotbench.runner import ChatAdapter

PILOT = Path(__file__).resolve().parents[1] / "evidence" / "repair" / "pilot.json"
PRIMARY = "ce93c1502e6c3dbd6d1500c4ea3fe1730a956f01816b69fa4c62f7cf3d0df304"


def plan():
    require(verify(PILOT)["record_sha256"] == PRIMARY, "primary arm drift")
    _, cases = materials(read(PILOT)["record"]["plan"]["seed"], True)
    numeric = [t for t in cases if t.root == "forecast"]
    require(len(numeric) == 3, "wrong prompt count")
    return {
        "primary": PRIMARY,
        "profile": {**profile(), "max_tokens": 2048},
        "prompts": [t.uid for t in numeric],
        "script_sha256": sha(Path(__file__).read_bytes()),
        "scope": "Exploratory budget sensitivity after unblinding, all three original prompts",
    }, numeric


def score(record):
    spec, cases = plan()
    require(canonical(record["plan"]) == canonical(spec), "follow-up plan drift")
    pred = {}
    receipts = record["receipts"]
    for t, r in zip(cases, receipts, strict=True):
        require(t.uid == r["id"], "wrong prompt ID")
        pred[t.panel] = parse(r)
    return {
        "digest": digest(record),
        "predictions": pred,
        "forecast": numeric_score(split(load())[2], pred),
        "cost": {**costs(receipts), "wall_s": record["wall_s"]},
    }


def run(folder):
    spec, cases = plan()
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    write(folder / "plan.json", spec)
    provider = ChatAdapter(spec["profile"], allow_network=True)
    provider.opener = MeteredTransport(provider.opener)
    started = time.monotonic()
    record = {"plan": spec, "started": now()}
    with ThreadPoolExecutor(3) as pool:
        record["receipts"] = list(pool.map(lambda t: invoke(provider, t), cases))
    record.update(wall_s=round(time.monotonic() - started, 6), finished=now())
    write(folder / "report.json", {"record": record, "scores": score(record)})


def check(file):
    obj = read(file)
    require(canonical(score(obj["record"])) == canonical(obj["scores"]), "follow-up receipt drift")
    return obj["scores"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "verify"))
    parser.add_argument("path", type=Path)
    parser.add_argument("--allow-network", action="store_true")
    args = parser.parse_args()
    if args.action == "run":
        require(args.allow_network, "requires explicit --allow-network")
        run(args.path)
    else:
        print("VERIFIED", check(args.path)["digest"])
