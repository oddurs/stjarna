"""Validate artifact hashes and independently recompute prediction statistics."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read_json(name: str) -> dict | list:
    def reject(value: str) -> None:
        raise ValueError(f"Nonfinite JSON value in {name}: {value}")

    return json.loads((ROOT / name).read_text(), parse_constant=reject)


def read_csv(name: str) -> list[dict[str, str]]:
    with (ROOT / name).open() as stream:
        return list(csv.DictReader(stream))


def rms(values: list[float]) -> float:
    return math.sqrt(sum(x * x for x in values) / len(values))


def check_fit(record: dict, n: int, label: str, k: int) -> None:
    errors = record["test_residuals_mas"]
    require(len(errors) == n and len(record["folds"]) == 5, f"Wrong withheld counts: {label}")
    require(math.isclose(rms(errors), record["pooled_rms_mas"], rel_tol=1e-9), f"Pooled RMS: {label}")
    full = record["all"]
    require(full["k"] == k, f"Parameter count: {label}")
    require(math.isclose(full["neg2loglik"] + k * math.log(n), full["bic"], rel_tol=1e-9), f"BIC: {label}")
    offset = 0
    for i, fold in enumerate(record["folds"]):
        length = n // 5 + int(i < n % 5)
        require(
            math.isclose(rms(errors[offset : offset + length]), fold["rms_mas"], rel_tol=1e-9), f"Block RMS: {label}"
        )
        require(fold["k"] == k and fold["starts_converged"] > 0, f"Unsolved block: {label}")
        require(
            math.isclose(fold["neg2loglik"] + k * math.log(n - length), fold["bic"], rel_tol=1e-9),
            f"Block BIC: {label}",
        )
        offset += length


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path)
    args = parser.parse_args()
    manifest = read_json("manifest.json")
    for relative, digest in manifest["sha256"].items():
        require(hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == digest, f"Changed artifact: {relative}")
    for relative, digest in manifest["previous_inputs"].items():
        require(
            hashlib.sha256((ROOT.parent / relative).read_bytes()).hexdigest() == digest,
            f"Changed prior input: {relative}",
        )
    sizes = {
        "orbit": 13,
        "moving": 14,
        "split": 15,
        "static": 15,
        "drifting": 18,
        "chromatic": 14,
        "scan": 18,
        "scan_sky": 20,
        "moving_static": 16,
        "moving_drift": 19,
        "moving_scan": 19,
    }
    fits = 0
    for key, row in read_json("motion/comparison.json").items():
        base = key.removeprefix("optical_").removeprefix("ir_")
        check_fit(row, 102, key, sizes[base])
        fits += 1
    for source, records in read_json("motion/controls.json").items():
        for key, row in records.items():
            check_fit(row, 88, f"{source}/{key}", sizes[key.removesuffix("_expanded")])
            fits += 1
    for key, row in read_json("motion/clock.json").items():
        check_fit(row, 102, f"clock/{key}", 17 if key in ("free", "quadratic") else 16)
        fits += 1
    require(fits == 38, "Expected 38 model comparisons")
    phot = read_json("photometry/results.json")
    require(phot["infrared"]["rows"] == 253 and phot["optical"]["rows"] == 393, "Photometry row counts changed")
    for kind in ("infrared", "optical"):
        require(
            len(read_csv(f"photometry/{kind}-draws.csv")) + phot[kind]["failed_bootstraps"] == 500,
            "Photometry bootstrap count changed",
        )
    require(len(read_csv("motion/bootstrap.csv")) == 256, "Orbit bootstrap count changed")
    require(len(read_csv("motion/perturb.csv")) == 14, "Template sensitivity count changed")
    controls = read_json("controls/inputs.json")
    require(len(controls) == 6, "Six-system control count changed")
    for row in controls:
        require(isinstance(row["source_id"], str), "Source IDs must remain strings")
        path = ROOT / "controls" / f"{row['source_id']}.csv"
        require(hashlib.sha256(path.read_bytes()).hexdigest() == row["points_sha256"], "Transit hash changed")
        require(len(read_csv(f"controls/{row['source_id']}-phases.csv")) == 100, "Phase-control count changed")
    print(
        f"{len(manifest['sha256'])} artifact hashes and {len(manifest['previous_inputs'])} prior input hashes passed."
    )
    print("38 model comparisons: parameter counts, BIC and all five withheld prediction scores agree.")
    print("253 infrared pairs, 393 optical measurements; 500 resamples attempted per survey; 256 orbit resamples.")
    print("Six eclipse systems, 100 phase tests each; 14 template perturbations.")
    if args.database:
        baseline = {r["source_id"]: r for r in read_json("../creative-2026-12-12/coverage.json")["sources"]}
        with closing(sqlite3.connect(f"{args.database.resolve().as_uri()}?mode=ro", uri=True)) as db:
            rows = db.execute(
                "SELECT source_id,result_json,data_signature,astro_path FROM fits JOIN targets USING(source_id)"
            ).fetchall()
            require(len(rows) == 101, "Original fit count changed")
            for sid, result, signature, path in rows:
                expected = baseline[str(sid)]
                require(
                    hashlib.sha256((result or "").encode()).hexdigest() == expected["result_sha256"],
                    "Original fit changed",
                )
                require(signature == expected["data_signature"], "Data signature changed")
                require(
                    hashlib.sha256(Path(path).read_bytes()).hexdigest() == expected["sha256"],
                    "Original astrometry changed",
                )
        print("All 101 original fits, data signatures and raw astrometry hashes remain unchanged.")


if __name__ == "__main__":
    main()
