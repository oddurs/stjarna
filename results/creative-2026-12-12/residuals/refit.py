"""Compare simultaneous orbital motion with competing trends on the same transits."""

import csv
import hashlib
import json
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares, minimize_scalar

from starnoodle.gaia import load_epoch_astrometry, load_epoch_rv
from starnoodle.solvers.astrometry import design, jerk_columns, linear_fit, single_star_columns, transit_normal_points
from starnoodle.solvers.kepler import campbell
from starnoodle.solvers.radial_velocity import _rv_design, fit_rv_orbit, radial_velocity_model

OUT = Path(__file__).resolve().parent


def optimize(
    dt: pd.DataFrame, start: list[float] | np.ndarray, trend: bool = False, fixed: bool = False, velocity: bool = False
) -> tuple:
    base = None if velocity else (jerk_columns(dt) if trend else single_star_columns(dt))
    w, err = (dt.rv.values, dt.rv_err.values) if velocity else (dt.w.values, dt.err.values)
    x = np.asarray(start, dtype=float)

    def matrix(p):
        if velocity:
            return _rv_design(dt.t.values * 365.25, *p)
        return np.column_stack([base, *[design(dt, *q, base=base)[:, -4:] for q in p.reshape(-1, 3)]])

    lo = np.tile([1.2 if velocity else 8.0, 0.0, -np.inf], len(x) // 3)
    hi = np.tile([9 * np.ptp(dt.t.values) * 365.25 + 1, 0.99, np.inf], len(x) // 3)
    x = np.clip(x, lo, hi)
    use = np.arange(len(x)) != len(x) - 3 if fixed else np.ones(len(x), dtype=bool)
    jitter = 0.0
    for _ in range(10):

        def resid(y, jitter=jitter):
            params = x.copy()
            params[use] = y
            return linear_fit(matrix(params), w, err, jitter)[1]

        scale = np.repeat(x[::3], 3)
        scale[1::3] = 0.1
        sol = least_squares(resid, x[use], bounds=(lo[use], hi[use]), x_scale=scale[use], max_nfev=300)
        x[use] = sol.x
        mat = matrix(x)

        def loss(j, mat=mat):
            r = linear_fit(mat, w, err, j)[1]
            return float(np.sum(np.log(err**2 + j * j)) + r @ r)

        z = minimize_scalar(loss, bounds=(0, 100 if velocity else 10), method="bounded").x
        if loss(0) < loss(z):
            z = 0.0
        change = abs(z - jitter)
        jitter = z
        if change < 1e-6:
            break
    coef = linear_fit(mat, w, err, jitter)[0]
    bic = loss(jitter) + (mat.shape[1] + use.sum() + 1) * np.log(len(dt))
    return x, bic, jitter, coef, sol.success, sol.jac


def refit(job: tuple) -> dict:
    r, path, rv_path, stored = job
    dt = transit_normal_points(load_epoch_astrometry(path))
    pri = json.loads(stored)
    primary = [pri[k] for k in ("period", "eccentricity", "t_periastron")]
    secondary = [float(r[k]) for k in ("secondary_days", "secondary_e", "secondary_peri_days")]
    a = optimize(dt, primary)
    alternatives = [secondary]
    if r["source_id"] == "2077494755035436416":
        alternatives.extend(
            [period, e, period * phase / 4] for period in (94.25, 94.5) for e in (0.05, 0.3, 0.7) for phase in range(4)
        )
    b = min((optimize(dt, start, trend=True) for start in alternatives), key=lambda fit: fit[1])
    both, bic, jitter, coef, ok, jac = optimize(dt, primary + secondary)
    record = {
        "source_id": r["source_id"],
        "transits": len(dt),
        "long_days": both[0],
        "long_e": both[1],
        "short_days": both[3],
        "short_e": both[4],
        "short_peri_days": both[5] % both[3],
        "jitter_mas": jitter,
        "dbic_vs_long": a[1] - bic,
        "dbic_vs_short_jerk": b[1] - bic,
        "short_with_jerk_days": b[0][0],
        "converged": [bool(v) for v in (a[4], b[4], ok)],
        "short_coefficients": coef[-4:].tolist(),
    }
    folds = [optimize(dt.drop(index=i), both) for i in dt.index]
    periods = [v[0][3] for v in folds]
    geom = campbell(*coef[-4:])
    cov = np.linalg.pinv(jac.T @ jac)
    record.update(
        short_sigma_days=float(np.sqrt(cov[3, 3])),
        short_a_mas=float(geom[0]),
        short_i_deg=float(geom[1]),
        short_omega_deg=float(geom[2]),
        long_coverage=float(np.ptp(dt.t.values) * 365.25 / both[0]),
        parallax_mas=coef[2],
        loto_days=[min(periods), max(periods)],
        loto_unconverged=sum(not v[4] for v in folds),
    )
    print(r["source_id"], record["loto_days"], flush=True)
    if rv_path:
        rv = load_epoch_rv(rv_path)
        best = fit_rv_orbit(rv)
        record.update(
            rv_sigma_days=best.period_error,
            rv_n=best.n_rv,
            rv_total=best.n_rv_total,
            rv_gap=best.max_phase_gap,
            rv_cycles=best.n_cycles,
            rv_K_kms=best.semi_amplitude_kms,
            rv_K_err_kms=best.semi_amplitude_kms_error,
            rv_alias_dbic=best.alias_dbic,
        )
        record.update(
            rv_sha256=hashlib.sha256(Path(rv_path).read_bytes()).hexdigest(),
            rv_days=best.period,
            rv_dbic=best.rv_dbic_vs_const,
        )
        if r["source_id"] == "2077494755035436416":
            result = {}
            for name, data, seed in [
                ("astrometry", dt, both),
                ("velocity", rv, np.array([best.period, best.eccentricity, best.t_periastron])),
            ]:
                velocity = name == "velocity"
                free = optimize(data, seed, velocity=velocity)

                def constrained(period, seed=seed, data=data, velocity=velocity):
                    trial = seed.copy()
                    trial[-3] = period
                    return optimize(data, trial, fixed=True, velocity=velocity)

                fixed = min(
                    (
                        optimize(data, [*seed[:-3], 94.5, e, 94.5 * phase / 4], fixed=True, velocity=velocity)
                        for e in (0.05, 0.3, 0.7)
                        for phase in range(4)
                    ),
                    key=lambda fit: fit[1],
                )
                values = []
                for period in np.arange(93.8, 94.71, 0.025):
                    testfit = constrained(period)
                    values.append([round(period, 3), float(testfit[1] + np.log(len(data)) - free[1])])
                result[name] = {
                    "local_optimum": free[0][-3],
                    "fixed_94_5_dbic": fixed[1] - free[1],
                    "fixed_94_5_delta_neg2loglike": fixed[1] - free[1] + np.log(len(data)),
                    "delta_neg2loglike": values,
                }
            record["profiles"] = result
            predicted = radial_velocity_model(rv.t.values * 365.25, *both[-3:], coef[2], *geom[:3], 0.0)
            record["rv_photocenter_correlation"] = float(np.corrcoef(predicted, rv.rv.values)[0, 1])
    return record


def main() -> None:
    with (
        sqlite3.connect(f"{Path(sys.argv[1]).resolve().as_uri()}?mode=ro", uri=True) as db,
        (OUT / "screen.csv").open() as src,
    ):
        jobs = [
            (
                r,
                *db.execute(
                    "SELECT astro_path,rv_path,result_json FROM targets JOIN fits USING(source_id) WHERE source_id=?",
                    (r["source_id"],),
                ).fetchone(),
            )
            for r in csv.DictReader(src)
            if r["disposition"] == "PASS"
        ]
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(refit, jobs))
    (OUT / "refit.json").write_text(json.dumps(rows, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
