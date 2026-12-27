"""Check a pinned author table against its workbook. Never evaluate formulas."""

from __future__ import annotations

import csv
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from ..omics.sources import canonical, require, sha
from ..runner import strict_json

HERE = Path(__file__).parent
MANIFEST = HERE / "sources.json"
TABLE = HERE / "observations.json"
COLUMNS = ["BridgeProp", "Neuron", "Adj", "Far"]
TEST_PLATE = "Plate1"


def cells(archive, number):
    strings = [
        "".join(t.text or "" for t in s.findall(".//{*}t"))
        for s in ET.fromstring(archive.read("xl/sharedStrings.xml"))
    ]
    sheet = ET.fromstring(archive.read(f"xl/worksheets/sheet{number}.xml"))
    result = {}
    for cell in sheet.findall(".//{*}c"):
        v = cell.findtext("{*}v")
        if v:
            result[cell.attrib["r"]] = strings[int(v)] if cell.get("t") == "s" else v
    return result


def extract(repo):
    sources = strict_json(MANIFEST.read_text())
    blobs = {}
    for filename, digest in sources["files"].items():
        data = (repo / "Fig6" / filename).read_bytes()
        require(sha(data) == digest, f"source mismatch for {filename}")
        blobs[filename] = data
    with zipfile.ZipFile(io.BytesIO(blobs["Fig6_ScarRaw.xlsx"])) as z:
        scar, detail = cells(z, 1), cells(z, 2)
    table = csv.reader(io.StringIO(blobs["ScarRaw.csv"].decode("utf-8-sig")))
    require(next(table) == COLUMNS, "wrong columns")
    require([scar[f"{k}1"] for k in "ABCD"] == COLUMNS, "workbook column drift")
    require([detail[f"{k}15"] for k in "KLMN"] == COLUMNS, "summary column drift")
    rows = []
    for i, row in enumerate(table, 2):
        name = detail[f"A{i}"]
        require(re.fullmatch(r"Plate[0-9]+Bot[0-9]+", name), "bad record ID")
        record = {"id": name, "plate": name.split("Bot")[0], "reason": detail.get(f"R{i}")}
        for field, v, a, b in zip(COLUMNS, row, "ABCD", "KLMN", strict=True):
            for other in (scar[f"{a}{i}"], detail[f"{b}{i + 14}"]):
                require(v == other or abs(float(v) - float(other)) < 1e-8, "inconsistent source tables")
            record[field] = None if v == "NA" else float(v)
        rows.append(record)
    return rows


def load():
    manifest = strict_json(MANIFEST.read_text())
    raw = TABLE.read_bytes()
    require(sha(raw) == manifest["derived_sha256"], "table drift")
    rows = strict_json(raw.decode())
    require(len(rows) == len({r["id"] for r in rows}) == 9, "ID drift")
    for r in rows:
        if r["reason"] is None:
            require(all(0 <= r[k] <= 1 for k in COLUMNS), "invalid image fraction")
        else:
            require(all(r[k] is None for k in COLUMNS), "unexpected partial row")
    require(len(complete(rows)) == 5, "wrong number of eligible records")
    return rows


def complete(rows):
    return [r for r in rows if r["reason"] is None]


def split(rows, plate=TEST_PLATE):
    eligible = complete(rows)
    train = [r for r in eligible if r["plate"] != plate]
    targets = [r for r in eligible if r["plate"] == plate]
    require(train and targets, "empty split")
    visible = [{k: v for k, v in r.items() if k != "BridgeProp"} for r in targets]
    return train, visible, {r["id"]: r["BridgeProp"] for r in targets}


def audit(repo):
    require(canonical(extract(repo)) == canonical(load()), "source extraction drift")
