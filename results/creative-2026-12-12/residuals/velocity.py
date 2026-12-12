"""Repeat the blind velocity search with status filters, deletions and permutations."""

import csv
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from starnoodle.gaia import load_epoch_rv
from starnoodle.solvers.radial_velocity import fit_rv_orbit

OUT = Path(__file__).resolve().parent
SID = "2077494755035436416"


def trial(job: tuple) -> tuple:
    path, kind, index = job
    rv = load_epoch_rv(path)
    with open(path) as f:
        raw = {int(r["transit_id"]): r for r in csv.DictReader(f)}
    flags = [raw[int(t)] for t in rv.transit_id]
    # ESA DR4 rvs_epoch_parameters_single marks deblending and reblending in bits 55 and 56.
    status = np.array([int(r["radial_velocity_status"]) for r in flags], dtype=np.int64)
    clean = (status & (3 << 55)) == 0
    if kind == "clean":
        rv = rv.loc[clean]
    if kind == "strict":
        rv = rv.loc[clean & np.array([int(r["outlier_status"]) == 0 for r in flags])]
    if kind == "drop":
        rv = rv.drop(index=index)
    if kind == "shuffle":
        rv[["rv", "rv_err"]] = np.random.default_rng(index).permutation(rv[["rv", "rv_err"]].values)
    fit = fit_rv_orbit(rv)
    return (
        kind,
        index,
        fit.n_rv,
        fit.n_rv_total,
        fit.period,
        fit.period_error,
        fit.semi_amplitude_kms,
        fit.rv_dbic_vs_const,
        fit.alias_dbic,
    )


if __name__ == "__main__":
    with sqlite3.connect(f"{Path(sys.argv[1]).resolve().as_uri()}?mode=ro", uri=True) as db:
        path = db.execute("select rv_path from targets where source_id=?", (SID,)).fetchone()[0]
    jobs = (
        [(path, k, 0) for k in ("all", "clean", "strict")]
        + [(path, "drop", i) for i in range(len(load_epoch_rv(path)))]
        + [(path, "shuffle", i) for i in range(127)]
    )
    with ProcessPoolExecutor(max_workers=6) as pool, (OUT / "velocity.csv").open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(
            [
                "trial",
                "index",
                "retained",
                "input_count",
                "period_days",
                "sigma_days",
                "K_kms",
                "dbic_vs_const",
                "alias_dbic",
            ]
        )
        for row in pool.map(trial, jobs):
            writer.writerow(row)
            out.flush()
