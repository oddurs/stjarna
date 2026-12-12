"""Check queue continuity and request counts without opening a database."""

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parent
manifest = root / "retry" / "manifest.csv"
dispositions = root / "dispositions.csv"
shortlist = root / "audit" / "shortlist.csv"
previous = root.parent / "screening-2026-12-11.csv"
requests = json.loads((root / "requests.json").read_text())
for file, key in (
    (manifest, "manifest_sha256"),
    (dispositions, "dispositions_sha256"),
    (shortlist, "shortlist_sha256"),
    (previous, "queue_input_sha256"),
):
    if hashlib.sha256(file.read_bytes()).hexdigest() != requests[key]:
        raise ValueError(f"Checksum mismatch for {file.name}")

with previous.open() as stream:
    pending = {r["source_id"]: r for r in csv.DictReader(stream) if r["tier"] == "PENDING"}
with dispositions.open() as stream:
    rows = list(csv.DictReader(stream))
if len(rows) != 27 or {r["source_id"] for r in rows} != pending.keys():
    raise ValueError("Source IDs differ from the 27 pending targets")
for row in rows:
    prior = pending[row["source_id"]]
    for axis in ("ra", "dec"):
        if abs(float(prior[axis + "_deg"]) - float(row[axis])) > 1e-8:
            raise ValueError(f"Coordinate mismatch for {row['source_id']}")
counts = Counter(r["epoch_request"] for r in rows)
if counts != {"HTTP_500": 6, "INTERRUPTED": 3, "NOT_REQUESTED": 18}:
    raise ValueError(f"Unexpected dispositions {counts}")
with shortlist.open() as stream:
    fresh = {r["source_id"] for r in csv.DictReader(stream)}
with manifest.open() as stream:
    retry = list(csv.DictReader(stream))
origins = dict.fromkeys(pending, "dispositions.csv")
origins.update(dict.fromkeys(fresh, "audit/shortlist.csv"))
if len(origins) != 33 or len(retry) != 33 or {r["source_id"]: r["provenance"] for r in retry} != origins:
    raise ValueError("Retry manifest differs from the 27 pending and six fresh targets")
print("27 pending IDs and coordinates match. Four SHA-256 checks passed.")
print("33 distinct retry IDs with provenance, including six new targets.")
print("6 HTTP 500 responses, 3 interrupted requests, 18 targets not requested.")
