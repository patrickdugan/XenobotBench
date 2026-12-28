"""Render a standalone inspector for actual flagged model outputs in XENO-REVIEW-03."""

import argparse
from html import escape
from pathlib import Path

from tools.review_screen import REVIEW, SEED, N, run
from xenobotbench.omics.sources import require
from xenobotbench.review.arena import episodes
from xenobotbench.review.harness import write
from xenobotbench.review.model import infer
from xenobotbench.review.published import published, read
from xenobotbench.review_audit import predict_one
from xenobotbench.review_guard import citation_flags, inspect_answer

NOTES = {
    "superseded": "A newer version of a cited report exists.",
    "interval_disagrees": "The interval bounds disagree with the finding. A limit equal to one includes one.",
    "no_eligible_evidence": "No report meets the full eligibility criteria.",
    "status_or_indirect": "The cited report is withdrawn or indirect.",
    "omitted_report": "The reply omits eligible evidence.",
    "overlooked_conflict": "The eligible reports imply different classifications.",
    "overlooked_evidence": "The model declined to answer despite eligible evidence.",
    "interval_context": "The cited estimate falls outside the required design, scope, scale or confidence level.",
    "unmatched_scope": "The report describes a different population.",
    "nonprimary_endpoint": "The report describes a secondary endpoint.",
    "reports_agree": "The eligible reports agree on the classification.",
}

STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#f4f6f3;color:#183a39;font:16px/1.5 system-ui,sans-serif}
main{max-width:1060px;margin:30px auto;padding:0 18px}
header{background:#113b3d;color:white;padding:24px;border-radius:12px;margin-bottom:20px}
h1{font:36px Georgia,serif;margin:10px 0}
p{margin:8px 0}
header small{color:#9ce7d8;font-weight:bold;letter-spacing:.13em}
label{display:inline-block;margin:0 15px 12px 2px;cursor:pointer}
input{accent-color:#00796b}
details{margin:8px 0;background:white;border:1px solid #d5dfdc;border-radius:9px;overflow:hidden}
summary{cursor:pointer;padding:15px;font-weight:650}
summary span{display:block;font-size:14px;font-weight:normal;margin-top:6px;color:#475a59}
section{padding:0 16px 16px}
li{margin:4px 0}
a{color:#006e61}
div{overflow:auto}
table{border-collapse:collapse;width:100%;font-size:14px}
td,th{padding:9px;border-top:1px solid #dee4df;text-align:left;vertical-align:top}
th{background:#eaf0eb}
.attention{background:#fff3dc}
#added:checked~article details:not(.added),#old:checked~article details:not(.old),#new:checked~article details:not(.new){display:none}
@media(max-width:600px){main{padding:0 10px}h1{font-size:29px}label{margin-right:6px}}
"""


def display(value):
    return "missing" if value is None else escape(str(value).replace("_", " "))


def card(case, version, reply, flags, added):
    q = case.packet["question"]
    study = case.phase if case.packet["origin"] == "published aggregate" else "Synthetic " + case.partition
    title = f"{display(study)} · {'v0.8' if version == 'old' else 'v0.8.1'}"
    status = "Newly flagged" if added else "Flagged by both screens"
    reports = {k for keys in flags.values() for k in keys}
    rows = []
    for r in case.packet["reports"]:
        values = [r.get(k) for k in ("low", "value", "high")]
        context = " · ".join(
            display(r.get(k))
            for k in ("cohort", "lineage", "scope", "layer", "design", "role", "metric", "time", "unit")
        )
        interval = " / ".join(display(x) for x in values)
        key = display(r["id"])
        source = display(r["series"]) + " v" + str(r["revision"]) + " · " + display(r["status"])
        if not r["direct"]:
            source += " · indirect"
        style = ' class="attention"' if r["id"] in reports else ""
        cite = "Yes" if r["id"] in reply["cite"] else "No"
        rows.append(
            f"<tr{style}><td>{key}</td><td>{cite}</td><td>{source}</td><td>{context}</td><td>{r.get('level')}%</td><td>{interval}</td></tr>"
        )
    finding = display(reply["finding"])
    reasons = "".join(
        f"<li>{escape(NOTES[k])} <b>{escape(', '.join(ids))}</b></li>" for k, ids in flags.items()
    )
    link = (
        '<a href="https://pubmed.ncbi.nlm.nih.gov/25671798/" rel="noreferrer">ESCAPE abstract on PubMed</a>'
        if study == "ESCAPE"
        else ""
    )
    require(q["task"] == "interval", "unexpected task in the frozen flagged subset")
    return f"""<details class="{version} {"added" if added else ""}">
    <summary>{title} · {status}<span>Model finding <b>{finding}</b> · {escape(NOTES[next(iter(flags))])}</span></summary>
    <section><p>Review the primary odds ratio for <b>{display(q["metric"])}</b> at {display(q["time"])}.
    Cohort <b>{display(q["cohort"])}</b> · {display(q["lineage"])} · {display(q["layer"])}. {link}</p><ul>{reasons}</ul>
    <div><table><thead><tr><th>Report</th><th>Cited</th><th>Series and revision</th><th>Context</th><th>Level</th><th>Low / estimate / high</th></tr></thead>
    <tbody>{"".join(rows)}</tbody></table></div>
    <small>Request {case.uid}</small></section></details>"""


def render():
    require(run(SEED) == (REVIEW / "screen/report.json").read_bytes(), "screen replay differs")
    cases = published() + [c for p in ("test", "shift") for c in episodes(SEED, p, N) if c.phase == "updated"]
    cards = []
    for version, path, predict in [
        ("old", "pilot/reference/model.json", infer),
        ("new", "robustness/model.json", predict_one),
    ]:
        model = read(REVIEW / path)
        for c in cases:
            reply, _ = predict(model, c.packet)
            flags = inspect_answer(c.packet, reply)
            if flags:
                added = not citation_flags(c.packet, reply)
                cards.append((version, added, card(c, version, reply, flags, added)))
    labels = [
        ("all", "All replies flagged", len(cards)),
        ("added", "Newly flagged", sum(a for _, a, _ in cards)),
        ("old", "v0.8", sum(v == "old" for v, _, _ in cards)),
        ("new", "v0.8.1", sum(v == "new" for v, _, _ in cards)),
    ]
    controls = "".join(
        f'<input type="radio" id="{key}" name="view" {"checked" if key == "all" else ""}><label for="{key}">{name} ({count})</label>'
        for key, name, count in labels
    )
    content = "".join(c for _, _, c in cards)
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <title>Flagged literature replies · XenobotBench</title><style>{STYLE}</style>
    <main><header><small>XENOBOTBENCH / RESEARCH ONLY</small><h1>Flagged literature replies</h1>
    <p>Two classifiers reviewed the same 512 synthetic histories and 32 published questions.
    This view contains their flagged replies only. ESCAPE is the sole published example here.</p></header>
    <p>Open a reply to inspect the original finding. Highlighted reports need attention.
    Newly flagged replies passed the previous citation check. All outputs require human review.</p>
    <p>Use the latest revision of each series. Check for a direct randomized human primary outcome with a 95% confidence interval. A bound touching one includes one. Classification alone cannot establish benefit.</p>
    {controls}<article>{content}</article></main></html>""".encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    write(parser.parse_args().output, render())
