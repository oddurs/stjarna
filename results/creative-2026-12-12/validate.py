"""Validate the discovery artifacts and optionally the retained observation files."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sqlite3
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read_csv(name: str) -> list[dict[str, str]]:
    with (ROOT / name).open() as stream:
        return list(csv.DictReader(stream))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path)
    args = parser.parse_args()
    manifest = json.loads((ROOT / "manifest.json").read_text())
    for name, digest in manifest["sha256"].items():
        require(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, f"Changed artifact: {name}")
    coverage = json.loads((ROOT / "coverage.json").read_text())["sources"]
    baseline = {r["source_id"]: r for r in coverage}
    require(len(baseline) == len(coverage) == 101, "Expected 101 distinct cached sources")
    require(all(isinstance(sid, str) for sid in baseline), "Source IDs must remain strings")
    screen = read_csv("residuals/screen.csv")
    require(len(screen) == 101 and {r["source_id"] for r in screen} == baseline.keys(), "Screen coverage changed")
    require(
        Counter(r["disposition"] for r in screen) == {"PASS": 4, "REJECTED": 94, "NO_PRIMARY": 3},
        "Residual dispositions changed",
    )
    for row in screen:
        if row["astro_sha256"]:
            require(row["astro_sha256"] == baseline[row["source_id"]]["sha256"], "Astrometry hash mismatch")
    trials = read_csv("residuals/nulls.csv")
    require(len(trials) == 64, "Expected 64 conditional astrometric permutations")
    require(len(read_csv("residuals/velocity.csv")) == 157, "Velocity trial count changed")
    visits = read_csv("independent/visits.csv")
    require(len(visits) == 86 and sum(int(r["n"]) for r in visits) == 1528, "Infrared exposure count changed")
    require(len(read_csv("independent/tests.csv")) == 8, "Expected eight fixed-period infrared tests")
    require(len(read_csv("physics/sample.csv")) == 32, "Expected 32 retained SB1 fits")
    require(len(read_csv("physics/points.csv")) == 102, "Eclipse astrometry coverage changed")
    require(len(read_csv("physics/phase_controls.csv")) == 200, "Eclipse phase controls changed")
    photometry = json.loads((ROOT / "eclipse-photometry/depths.json").read_text())
    require(
        len(read_csv("eclipse-photometry/measurements.csv")) == photometry["pairs"] == 253, "Eclipse photometry changed"
    )
    require(photometry["visits"] == 21, "Eclipse visit count changed")
    predictions = read_csv("physics/predictions.csv")
    conditional = json.loads((ROOT / "physics/test.json").read_text())["nominal"]
    require(len(predictions) == 102, "Eclipse prediction count changed")
    for name, expected in conditional["held_out_rms_mas"].items():
        rms = math.sqrt(sum(float(row[f"held_{name}_mas"]) ** 2 for row in predictions) / len(predictions))
        require(math.isclose(rms, expected, rel_tol=1e-10), f"Conditional RMS mismatch: {name}")
    blind = json.loads((ROOT / "physics/blind.json").read_text())
    require(sum(block["n"] for block in blind["blocks"]) == 102, "Training-only block count changed")
    for name, expected in blind["held_out_rms_mas"].items():
        rms = math.sqrt(sum(block["n"] * block["held_out_rms_mas"][name] ** 2 for block in blind["blocks"]) / 102)
        require(math.isclose(rms, expected, rel_tol=1e-10), f"Training-only RMS mismatch: {name}")
    print(f"{len(manifest['sha256'])} artifact SHA-256 checks passed.")
    print("101 cached sources: 98 residual searches, four screening passes, three unavailable primaries.")
    print("1,528 infrared exposures in 86 visits; eight fixed-period tests.")
    print("32 SB1 fits; 102 eclipse-source transits; 200 tested phase offsets.")
    print(
        "253 independent eclipse measurements; conditional and training-only prediction scores agree with their rows."
    )
    if args.database:
        connection = sqlite3.connect(f"{args.database.resolve().as_uri()}?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        try:
            rows = connection.execute(
                "SELECT source_id, astro_path, data_signature, result_json FROM targets JOIN fits USING(source_id)"
            ).fetchall()
        finally:
            connection.close()
        require(len(rows) == 101, "Database fit count changed")
        for row in rows:
            expected = baseline[str(row["source_id"])]
            require(row["data_signature"] == expected["data_signature"], "Stored data signature changed")
            require(
                hashlib.sha256((row["result_json"] or "").encode()).hexdigest() == expected["result_sha256"],
                "Original fit changed",
            )
            require(
                hashlib.sha256(Path(row["astro_path"]).read_bytes()).hexdigest() == expected["sha256"],
                "Raw astrometry changed",
            )
        print("All 101 original fits, data signatures and raw astrometry hashes match the retained database.")


if __name__ == "__main__":
    main()
