"""Audit whether cached astrometry contains a usable brightness time series."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sqlite3
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    connection = sqlite3.connect(f"{args.database.resolve().as_uri()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        targets = connection.execute(
            "SELECT t.source_id, t.astro_path, f.data_signature, f.result_json, f.passed "
            "FROM targets t JOIN fits f USING (source_id) ORDER BY t.source_id"
        ).fetchall()
    finally:
        connection.close()
    rows = []
    for target in targets:
        path = Path(target["astro_path"])
        with path.open() as stream:
            observations = list(csv.DictReader(stream))
        magnitudes = [
            float(row["g_mag"]) for row in observations if row.get("g_mag") and math.isfinite(float(row["g_mag"]))
        ]
        unique = len(set(magnitudes))
        rows.append(
            {
                "source_id": str(target["source_id"]),
                "observation_file": path.name,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "data_signature": target["data_signature"],
                "result_sha256": hashlib.sha256((target["result_json"] or "").encode()).hexdigest(),
                "screening_pass": bool(target["passed"]),
                "raw_rows": len(observations),
                "finite_g_mag_rows": len(magnitudes),
                "unique_g_mag": unique,
                "g_mag_min": min(magnitudes) if magnitudes else None,
                "g_mag_max": max(magnitudes) if magnitudes else None,
                "status": "MISSING" if unique == 0 else "CONSTANT_FIELD" if unique == 1 else "VARIABLE_FIELD",
            }
        )
    counts = dict(Counter(row["status"] for row in rows))
    output = {
        "created_utc": datetime.now(UTC).isoformat(),
        "baseline_revision": "edb6bb085f309e95eded802d46e4e84ebf67025b",
        "question": "Can the cached g_mag field test brightness-correlated astrometric motion?",
        "counts": counts,
        "interpretation": (
            "A constant field is not evidence of a constant star. "
            "These files cannot support a brightness-centroid correlation test."
        ),
        "sources": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")
    print(f"{len(rows)} cached astrometry files audited: {counts}.")


if __name__ == "__main__":
    main()
