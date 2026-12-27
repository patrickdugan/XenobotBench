"""Generate the standalone pilot viewer from two replay-verified reports."""

import argparse
from pathlib import Path

from xenobotbench.omics.harness import read
from xenobotbench.omics.sources import canonical
from xenobotbench.repair.data import load, split
from xenobotbench.repair.harness import materials, parse, verify
from xenobotbench.repair.scoring import oracle
from xenobotbench.runner import strict_json

from .repair_budget import PILOT, check

TEMPLATE = Path(__file__).with_name("repair_view.html")


def render():
    scores = verify(PILOT)
    record = read(PILOT)["record"]
    extra = check(PILOT.with_name("budget.json"))
    _, cases = materials(record["plan"]["seed"], True)
    primary = {}
    checks = []
    for t, receipt in zip(cases, record["receipts"], strict=True):
        answer = parse(receipt)
        if t.root == "forecast":
            primary[t.panel] = answer
        elif t.root == "fixed":
            from_question = t.visible.split("\n", 1)[1]
            checks.append([strict_json(from_question)["question"], answer["answer"], oracle(t)])
    rows = []
    for key, label in [("ratio", "Ratio baseline"), ("mean", "Mean baseline")]:
        base = scores["statistical"][key]["primary"]
        rows.append([label, base["forecasts"], base["mae"], base["interval_score"]])
    for label, forecast, result in [
        ("Assistant", record["author"]["forecasts"], scores["assistant"]),
        ("InkyMini · 768", primary, scores["inkymini"]),
        ("InkyMini · 2,048", extra["predictions"], extra),
    ]:
        rows.append([label, forecast, result["forecast"]["mae"], result["forecast"]["interval_score"]])
    payload = {"rows": rows, "observations": split(load())[2], "questions": sorted(checks)}
    return TEMPLATE.read_text().replace("__DATA__", canonical(payload).replace("<", "\\u003c"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    view = render()
    with args.file.open("x", encoding="utf-8") as out:
        out.write(view)
