"""Fit eclipse-clock alternatives to Gaia positions, with geometry and time varied together."""

import json

import numpy as np
from joint import DATA, PHOTO, ROOT, factors
from scipy.optimize import least_squares

from starnoodle.solvers.astrometry import single_star_columns
from starnoodle.solvers.kepler import AU_PER_DAY_TO_KM_S, kepler_xy, thiele_innes

LIGHT_SECONDS_PER_AU = AU_PER_DAY_TO_KM_S * 86400 / 299792.458
BASE = single_star_columns(DATA)
TIME = DATA.t.values
KEYS = (
    "period_d",
    "ecc",
    "tp_d",
    "jitter_mas",
    "slope",
    "axis_mas",
    "inclination_deg",
    "omega_deg",
    "node_deg",
    "ra",
    "dec",
    "parallax_mas",
    "pmra",
    "pmdec",
    "epoch_s",
    "rate_s_yr",
)


def predict(p: np.ndarray, kind: str) -> tuple[np.ndarray, float]:
    period, e, tp, _, slope, axis, inc, omega, node = p[:9]
    x, y = kepler_xy(TIME * 365.25, period, e, tp)
    a, b, f, g = thiele_innes(axis, inc, omega, node)
    projected = (a * x + f * y) * BASE[:, 1] + (b * x + g * y) * BASE[:, 0]
    z = x * np.sin(np.radians(omega)) + y * np.cos(np.radians(omega))
    expected = -(slope - 1) * axis * np.sin(np.radians(inc)) / p[11] * LIGHT_SECONDS_PER_AU
    amplitude = {"physical": expected, "reversed": -expected, "free": p[-1]}.get(kind, 0.0)
    delay = p[14] + p[15] * TIME + amplitude * z
    if kind == "quadratic":
        delay += p[16] * TIME**2
    flux, _ = factors(PHOTO, delay)
    return BASE @ p[9:14] + projected * (1 + slope * flux), amplitude


def solve(ref: dict, kind: str, train: np.ndarray) -> tuple[dict, np.ndarray]:
    err = DATA.err.values[train]

    def objective(p: np.ndarray) -> np.ndarray:
        prediction, _ = predict(p, kind)
        r = (DATA.w.values[train] - prediction[train]) / np.hypot(err, p[3])
        return np.concatenate((r, np.sqrt(np.log1p((p[3] / err) ** 2))))

    x0 = [ref[k] for k in KEYS[:4]] + ref["slopes"] + [ref[k] for k in KEYS[5:9]] + ref["linear"][:5]
    lower = [800, 0.001, -2000, 0, -25, 0.05, 1, -180, 0, -200, -200, 0.1, -200, -200, -3000, -2000]
    upper = [3500, 0.95, 2000, 2, 25, 20, 179, 540, 180, 200, 200, 20, 200, 200, 3000, 2000]
    scales = [1700, 0.3, 200, 0.05, 2, 2, 10, 25, 25, 1, 1, 2, 5, 5, 500, 250]
    extra = kind in ("free", "quadratic")
    if extra:
        lower.append(-2500)
        upper.append(2500)
        scales.append(500)
    starts = [(0.0, 0.0, 0.0), (700.0, -300.0, -800.0), (-700.0, 300.0, 800.0)]
    sols = []
    for offset, rate, size in starts:
        init = [*x0, offset, rate]
        if extra:
            init.append(size if kind == "free" else size * 0.1)
        result = least_squares(objective, init, bounds=(lower, upper), x_scale=scales)
        if result.success:
            sols.append(result)
    best = min(sols, key=lambda sol: sol.cost)
    p = best.x
    out, amplitude = predict(p, kind)
    nll2 = float(best.cost * 2 + np.log(2 * np.pi * err**2).sum())
    record = dict(zip(KEYS, p[:16], strict=True))
    if kind == "quadratic":
        record["quadratic_s_yr2"] = p[16]
    record.update(
        signed_coefficient_s=amplitude,
        k=len(p),
        neg2loglik=nll2,
        bic=nll2 + len(p) * np.log(len(err)),
        starts_converged=len(sols),
        at_bound=bool(best.active_mask.any()),
    )
    return record, DATA.w.values - out


def main() -> None:
    reference = json.loads((ROOT / "comparison.json").read_text())["moving"]
    ids = np.arange(len(DATA))
    blocks = np.array_split(ids, 5)
    records = {}
    for kind in ("linear", "quadratic", "physical", "reversed", "free"):
        full, _ = solve(reference["all"], kind, ids)
        folds = []
        errors = np.empty(len(DATA))
        for ix, ref in zip(blocks, reference["folds"], strict=True):
            row, resid = solve(ref, kind, ~np.isin(ids, ix))
            errors[ix] = resid[ix]
            row["rms_mas"] = float(np.sqrt(np.mean(resid[ix] ** 2)))
            folds.append(row)
        records[kind] = {
            "all": full,
            "folds": folds,
            "pooled_rms_mas": float(np.sqrt(np.mean(errors**2))),
            "test_residuals_mas": errors.tolist(),
        }
        print(
            kind,
            full["bic"],
            full["signed_coefficient_s"],
            records[kind]["pooled_rms_mas"],
            [round(f["rms_mas"], 5) for f in folds],
        )
    (ROOT / "clock.json").write_text(json.dumps(records, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
