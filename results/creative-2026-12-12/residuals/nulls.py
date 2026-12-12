"""Permutation check of the period scan conditional on each cached primary."""

import csv
import json
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from starnoodle.catalog import _result_from_dict
from starnoodle.gaia import load_epoch_astrometry
from starnoodle.hunt import vet_orbit
from starnoodle.solvers.astrometry import design, linear_fit, screen_residual_orbit, transit_normal_points

OUT = Path(__file__).resolve().parent


def trial(job: tuple) -> tuple:
    sid, path, mode, fit, seed = job
    primary = _result_from_dict(mode, json.loads(fit))
    data = transit_normal_points(load_epoch_astrometry(path))
    matrix = design(data, primary.period, primary.eccentricity, primary.t_periastron)
    coef, resid = linear_fit(matrix, data.w.values, data.err.values, primary.jitter)
    shuffled = np.random.default_rng(seed).permutation(resid)
    data["w"] = matrix @ coef + shuffled * np.hypot(data.err.values, primary.jitter)
    orbit, gain = screen_residual_orbit(data, primary, clip_sigma=None)
    return sid, seed, gain, vet_orbit(orbit)[0]


if __name__ == "__main__":
    with (
        sqlite3.connect(f"{Path(sys.argv[1]).resolve().as_uri()}?mode=ro", uri=True) as db,
        (OUT / "screen.csv").open() as src,
    ):
        jobs = []
        for r in csv.DictReader(src):
            if r["disposition"] != "PASS":
                continue
            sid = int(r["source_id"])
            path, mode, fit = db.execute(
                "SELECT astro_path,mode,result_json FROM targets JOIN fits USING(source_id) WHERE source_id=?", (sid,)
            ).fetchone()
            if mode not in {"joint", "astro"}:
                raise ValueError(mode)
            jobs.extend((sid, path, mode, fit, seed) for seed in range(16))
    with ProcessPoolExecutor(max_workers=4) as pool, (OUT / "nulls.csv").open("w") as dest:
        writer = csv.writer(dest, lineterminator="\n")
        writer.writerow(["source_id", "seed", "dbic", "passes_vetting"])
        for row in pool.map(trial, jobs):
            writer.writerow(row)
            dest.flush()
