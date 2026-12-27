"""Reproducible local specialization, blind evaluation and two-reader audit."""

import json
from collections import Counter
from pathlib import Path

from ..omics.sources import canonical, require, sha
from ..runner import strict_json
from . import USE, VERSION
from .arena import LABELS, SYSTEM, audit, digest, episodes, oracle
from .metrics import evaluate, score_one, select
from .model import infer, naive, train
from .published import HERE, published, read

SIZES = {"train": 640, "dev": 96, "test": 128, "shift": 128}
PILOT = ("manifest.json", "report.json", "reference/model.json", "review/reader.html")
POLICY = {
    "use": USE,
    "clinical_release": False,
    "independent_adjudication": "pending",
    "external_validation": "pending",
    "institutional_authorization": "absent",
}


def encode(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def lines(records):
    return "".join(canonical(item) + "\n" for item in records).encode()


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)


def cases(seed):
    require(type(seed) is int and 0 <= seed < 2**128, "seed must be an unsigned 128-bit integer")
    parts = {s: episodes(seed, s, n) for s, n in SIZES.items()}
    require(len({c.root for seq in parts.values() for c in seq}) == sum(SIZES.values()), "overlapping studies")
    held = parts["test"] + parts["shift"] + published()
    all_cases = parts["train"] + parts["dev"] + held
    require(len({c.uid for c in all_cases}) == len(all_cases), "duplicate case")
    return parts["train"], parts["dev"], sorted(held, key=lambda c: digest([seed, c.uid]))


def supervised(cs):
    return lines(
        {"messages": c.messages() + [{"role": "assistant", "content": canonical(oracle(c.packet))}]} for c in cs
    )


def predict(model, held):
    replies = {}
    visits = 0
    for c in held:
        replies[c.uid], cost = infer(model, c.packet)
        visits += cost
    return replies, visits


def responses(replies):
    return lines({"id": uid, **answer} for uid, answer in replies.items())


def sources():
    paths = list(HERE.glob("*.py")) + [
        HERE / "reader.html",
        HERE / "sources.json",
        HERE / "regenerative.json",
        HERE.parent / "runner.py",
        HERE.parent / "omics" / "sources.py",
        HERE.parent / "omics" / "manifest.json",
        HERE.parent / "repair" / "observations.json",
    ]
    return {p.relative_to(HERE.parent).as_posix(): sha(p.read_bytes()) for p in paths}


def review_files():
    cs = published()
    cards = [{"id": c.uid, **c.packet} for c in cs]
    payload = canonical({"cards": cards, "instructions": SYSTEM, "labels": LABELS})
    template = (HERE / "reader.html").read_text(encoding="utf-8")
    require(template.count("__REVIEW_DATA__") == 1, "bad review template")
    return {
        "review/reader.html": template.replace("__REVIEW_DATA__", payload.replace("<", r"\u003c")).encode(),
        "review/form.json": encode({c.uid: None for c in cs}),
        "review/cards.jsonl": lines(cards),
    }


def bundle(seed):
    fit, dev, held = cases(seed)
    model = train(fit)
    dev_answers, _ = predict(model, dev)
    threshold = select([score_one(c, dev_answers[c.uid]) for c in dev])
    tree, visits = predict(model, held)
    baseline = {c.uid: naive(c.packet) for c in held}
    blind = lines({"id": c.uid, "messages": c.messages()} for c in held)
    answers = responses(tree)
    report = {
        "version": VERSION,
        "seed": seed,
        "policy": POLICY,
        "synthetic_study_counts": SIZES,
        "training_chats": len(fit),
        "training_report_rows": model["n"],
        "dev_confidence_cut": threshold,
        "dev": evaluate(dev, dev_answers, threshold)["dev"],
        "tree": evaluate(held, tree, threshold),
        "first_available": evaluate(held, baseline),
        "cost": {
            "requests": len(held),
            "request_bytes": len(blind),
            "tree_reply_bytes": len(answers),
            "tree_node_visits": visits,
            "first_available_reply_bytes": len(responses(baseline)),
            "remote_calls": 0,
        },
    }
    files = {
        "training/messages.jsonl": supervised(fit),
        "development/messages.jsonl": supervised(dev),
        "blind/requests.jsonl": blind,
        "private/key.jsonl": lines(
            {
                "id": c.uid,
                "partition": c.partition,
                "root": c.root,
                "phase": c.phase,
                **oracle(c.packet),
                "report_trace": audit(c.packet),
            }
            for c in held
        ),
        "reference/model.json": encode(model),
        "reference/replies.jsonl": answers,
        "report.json": encode(report),
        **review_files(),
    }
    files["manifest.json"] = encode(
        {
            "version": VERSION,
            "seed": seed,
            "inputs": sources(),
            "outputs": {name: sha(data) for name, data in files.items()},
        }
    )
    return files


def build(folder, seed, pilot=False):
    files = bundle(seed)
    folder.mkdir(parents=True, exist_ok=False)
    for name in PILOT if pilot else files:
        write(folder / name, files[name])


def verify(folder, pilot=False):
    seed = read(folder / "manifest.json")["seed"]
    files = bundle(seed)
    for name in PILOT if pilot else files:
        path = folder / name
        require(path.is_file() and path.read_bytes() == files[name], f"replay mismatch in {name}")
    return seed


def frozen(folder, output):
    """Predict from only the exported weights and requests. No labels or fitting here."""
    manifest = read(folder / "manifest.json")
    blobs = []
    for name in ("reference/model.json", "blind/requests.jsonl"):
        data = (folder / name).read_bytes()
        require(sha(data) == manifest["outputs"][name], "frozen input changed")
        blobs.append(data)
    model = strict_json(blobs[0].decode())
    predictions = {}
    for line in blobs[1].decode().splitlines():
        request = strict_json(line)
        packet = strict_json(request["messages"][1]["content"])
        predictions[request["id"]] = infer(model, packet)[0]
    write(output, responses(predictions))


def parse_answers(data):
    answers = {}
    for line in data.decode().splitlines():
        row = strict_json(line)
        require(type(row) is dict and type(row.get("id")) is str, "missing submission ID")
        key = row.pop("id")
        require(key not in answers, "duplicate submission ID")
        answers[key] = row
    return answers


def score(folder, submission, output):
    seed = verify(folder)
    data = submission.read_bytes()
    held = cases(seed)[2]
    result = evaluate(held, parse_answers(data))
    write(
        output,
        encode(
            {
                "version": VERSION,
                "use": USE,
                "manifest_sha256": sha((folder / "manifest.json").read_bytes()),
                "submission_sha256": sha(data),
                "bytes": len(data),
                "scores": result,
            }
        ),
    )


def agreement(first, second):
    """Measure independent submissions. Human identity and independence require local oversight."""
    cs = published()
    ids = {c.uid for c in cs}
    for form in (first, second):
        require(type(form) is dict and set(form) == ids, "incomplete reviewer form")
        for c in cs:
            row = form[c.uid]
            require(score_one(c, row)["valid"] and "confidence" not in row, "invalid reviewer entry")
    counts = [Counter(r["finding"] for r in form.values()) for form in (first, second)]
    n = len(ids)
    observed = sum(first[i]["finding"] == second[i]["finding"] for i in ids) / n
    chance = sum(counts[0][label] * counts[1][label] for label in LABELS) / n**2
    disagreements = sorted(i for i in ids if first[i] != second[i])
    mismatches = [sorted(c.uid for c in cs if form[c.uid] != oracle(c.packet)) for form in (first, second)]
    return {
        "use": USE,
        "clinical_release": False,
        "questions": n,
        "label_agreement": observed,
        "label_cohen_kappa": round((observed - chance) / (1 - chance), 6) if chance < 1 else None,
        "exact_agreement": (n - len(disagreements)) / n,
        "disagreements": disagreements,
        "key_differences": mismatches,
        "requires_adjudication": sorted(set(disagreements).union(*mismatches)),
        "independence": "must be verified locally",
    }


def compare_forms(first: Path, second: Path, output: Path):
    require(not first.samefile(second), "two separate reviewer files required")
    forms = [p.read_bytes() for p in (first, second)]
    result = agreement(*(strict_json(data.decode()) for data in forms))
    result["reader_sha256"] = sha(review_files()["review/reader.html"])
    result["form_sha256"] = [sha(data) for data in forms]
    write(output, encode(result))
