"""Audit the residual period search for every cached primary solution."""

import csv
import hashlib
import json
import math
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from starnoodle.catalog import _result_from_dict
from starnoodle.gaia import load_epoch_astrometry
from starnoodle.hunt import vet_orbit
from starnoodle.solvers.astrometry import screen_residual_orbit
from starnoodle.verify import check_scan_law_alias

OUT = Path(__file__).resolve().parent


def search(job: tuple) -> dict:
    sid, mode, tier, cached, path, fit = job
    path = Path(path)
    row = {
        "source_id": str(sid),
        "mode": mode,
        "primary_tier": tier,
        "astro_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "cached_dbic": cached,
    }
    if mode == "error":
        return dict(row, disposition="NO_PRIMARY")
    primary = _result_from_dict(mode, json.loads(fit))
    data = load_epoch_astrometry(path)
    second, gain = screen_residual_orbit(data, primary)
    if cached is not None and not math.isclose(cached, gain, abs_tol=1e-5):
        raise ValueError(f"Cached score mismatch for {sid}: {gain} vs {cached}")
    passed, reasons = vet_orbit(second)
    alias = check_scan_law_alias(second.period, second.max_phase_gap)
    return dict(
        row,
        disposition="PASS" if passed else "REJECTED",
        primary_days=primary.period,
        primary_e=primary.eccentricity,
        secondary_days=second.period,
        secondary_error_days=second.period_error,
        secondary_e=second.eccentricity,
        secondary_peri_days=second.t_periastron,
        secondary_mas=second.semi_major_axis,
        transits=second.n_transits,
        cycles=second.n_cycles,
        significance=second.significance,
        dbic=gain,
        dbic_accel=second.dbic_vs_accel,
        dbic_jerk=second.dbic_vs_jerk,
        alias_dbic=second.alias_dbic if math.isfinite(second.alias_dbic) else None,
        scan_alias=alias.status,
        reasons="|".join(reasons),
    )


def main(database: str) -> None:
    with sqlite3.connect(f"{Path(database).resolve().as_uri()}?mode=ro", uri=True) as db:
        jobs = db.execute(
            "SELECT f.source_id,f.mode,f.tier,f.residual_2nd_dbic,t.astro_path,f.result_json FROM fits f JOIN targets t USING(source_id) ORDER BY f.residual_2nd_dbic DESC,f.source_id"
        ).fetchall()
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = []
        for row in pool.map(search, jobs):
            rows.append(row)
            if row.get("dbic", 0) >= 25:
                print(row, flush=True)
    with (OUT / "screen.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(
        len(rows),
        "targets,",
        sum(r["disposition"] == "PASS" for r in rows),
        "residual passes,",
        sum(r["disposition"] == "NO_PRIMARY" for r in rows),
        "missing primary fits",
    )


if __name__ == "__main__":
    main(sys.argv[1])
