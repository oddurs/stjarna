"""Estimate orbital motion and eclipse displacement simultaneously on transit averages."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from starnoodle.solvers.astrometry import design, linear_fit, single_star_columns
from starnoodle.solvers.kepler import campbell

ROOT = Path(__file__).resolve().parent
INPUT = ROOT.parents[1] / "creative-2026-12-12" / "physics"
META = json.loads((INPUT / "orbit.json").read_text())
SID = "4883510895115548928"
assert META["source_id"] == SID
assert hashlib.sha256((INPUT / "points.csv").read_bytes()).hexdigest() == META["points_sha256"]
DATA = pd.read_csv(INPUT / "points.csv").sort_values("t").reset_index(drop=True)
PHOTO = next(r for r in json.loads((INPUT / "catalogs.json").read_text())["geometric"]["rows"] if r["source_id"] == SID)
MODELS = (
    "moving",
    "split",
    "orbit",
    "static",
    "drifting",
    "chromatic",
    "scan",
    "scan_sky",
    "moving_static",
    "moving_drift",
    "moving_scan",
)
STARTS = ((1700, 0.35, 0.10), (1300, 0.6, -0.08), (2250, 0.25, 0.23), (1700, 0.25, 0.46))


def factors(photo: dict, delay: np.ndarray | float = 0.0, data: pd.DataFrame = DATA) -> tuple[np.ndarray, np.ndarray]:
    t = data.t.values * 365.25 + (2457936.875 - 2455197.5)
    frequency = float(photo["frequency"])
    nominal = ((t - float(photo["reference_time"])) * frequency) % 1
    phase = (nominal - delay * frequency / 86400) % 1
    assert photo["model_type"] == "TWOGAUSSIANS"
    parts = []
    for j in (1, 2):
        prefix = f"geom_model_gaussian{j}_"
        d = (phase - float(photo[prefix + "phase"]) + 0.5) % 1 - 0.5
        parts.append(float(photo[prefix + "depth"]) * np.exp(-0.5 * (d / float(photo[prefix + "sigma"])) ** 2))
    if float(photo["geom_model_gaussian1_depth"]) > float(photo["geom_model_gaussian2_depth"]):
        parts.reverse()
    return 10 ** (0.4 * (parts[0] + parts[1])) - 1, parts[1] > parts[0]


def fit(
    name: str,
    train: np.ndarray,
    photo: dict = PHOTO,
    starts: tuple = STARTS,
    data: pd.DataFrame = DATA,
    expanded: bool = False,
) -> tuple[dict, np.ndarray]:
    fac, primary = factors(photo, data=data)
    base = single_star_columns(data)
    angle = data.theta.values
    scan = np.column_stack(
        [np.ones(len(angle)), np.sin(2 * angle), np.cos(2 * angle), np.sin(3 * angle), np.cos(3 * angle)]
    )
    extra = {
        "static": base[:, :2],
        "drifting": base,
        "chromatic": scan[:, :1],
        "scan": scan,
        "moving_static": base[:, :2],
        "moving_drift": base,
        "moving_scan": scan,
        "scan_sky": np.column_stack((scan, base[:, :2])),
    }.get(name)
    n_slope = 2 if name == "split" else int(name.startswith("moving"))
    w = data.w.values
    err = data.err.values[train]
    t_days = data.t.values * 365.25

    def matrix(p: np.ndarray) -> np.ndarray:
        m = design(data, p[0], p[1], p[2] * p[0], base=base, sin_th=base[:, 0], cos_th=base[:, 1], t_days=t_days)
        slope = np.where(primary, p[4], p[5]) if n_slope == 2 else p[4] if n_slope else float(name == "drifting")
        m[:, 5:] *= (1 + fac * slope)[:, None]
        return np.column_stack([m, extra * fac[:, None]]) if extra is not None else m

    def objective(p: np.ndarray) -> np.ndarray:
        _, r = linear_fit(matrix(p)[train], w[train], err, p[3])
        return np.concatenate([r, np.sqrt(np.log1p((p[3] / err) ** 2))])

    maximum = [10000, 0.99] if expanded else [3500, 0.95]
    fits = []
    seeds = [(*point, 2.0) for point in starts]
    if n_slope and len(starts) > 1:
        seeds.append((*starts[0], -6.0))
    for period, ecc, phase, initial_slope in seeds:
        sol = least_squares(
            objective,
            [period, ecc, phase, 0.05] + [initial_slope] * n_slope,
            bounds=([800, 0.001, -1, 0] + [-25] * n_slope, [*maximum, 1, 2] + [25] * n_slope),
            x_scale=[1700, 0.3, 0.2, 0.05] + [2] * n_slope,
        )
        if sol.success:
            fits.append(sol)
    best = min(fits, key=lambda result: result.cost)
    p = best.x
    m = matrix(p)
    coef, _ = linear_fit(m[train], w[train], err, p[3])
    prediction = m @ coef
    resid = w - prediction
    variance = err**2 + p[3] ** 2
    k = len(p) + len(coef)
    nll2 = float(np.sum(np.log(2 * np.pi * variance) + resid[train] ** 2 / variance))
    axis, inc, omega, node = campbell(*coef[5:9])
    row = {
        "period_d": p[0],
        "ecc": p[1],
        "tp_d": p[0] * (p[2] % 1),
        "jitter_mas": p[3],
        "axis_mas": axis,
        "inclination_deg": inc,
        "omega_deg": omega,
        "node_deg": node,
        "parallax_mas": coef[2],
        "slopes": p[4:].tolist(),
        "linear": coef.tolist(),
        "k": k,
        "neg2loglik": nll2,
        "bic": nll2 + k * np.log(len(err)),
        "train_rms_mas": float(np.sqrt(np.mean(resid[train] ** 2))),
        "starts_tried": len(seeds),
        "active_bounds": [
            key
            for key, sign in zip(
                ("period", "ecc", "phase", "jitter", "slope", "secondary_slope"), best.active_mask, strict=False
            )
            if sign
        ],
        "starts_converged": len(fits),
        "at_bound": bool(best.active_mask.any()),
    }
    return row, prediction


def elements(row: dict) -> dict:
    return {
        key: row[key]
        for key in (
            "period_d",
            "ecc",
            "tp_d",
            "jitter_mas",
            "axis_mas",
            "inclination_deg",
            "omega_deg",
            "node_deg",
            "parallax_mas",
        )
    } | {"slope": row["slopes"][0]}


def bootstrap() -> None:
    """Draw consecutive groups of transit rows with replacement at fixed photometry."""
    rng = np.random.default_rng(20261212)
    n = len(DATA)
    rows = []
    for _ in range(256):
        blocks = rng.integers(n, size=(n + 4) // 5)
        sample = ((blocks[:, None] + np.arange(5)) % n).reshape(-1)[:n]
        row, _ = fit("moving", sample, starts=STARTS[:1])
        rows.append(elements(row))
    samples = pd.DataFrame(rows)
    samples.to_csv(ROOT / "bootstrap.csv", index=False)
    print(samples.quantile([0, 0.16, 0.5, 0.84, 1]).T)


def validate(label: str, name: str, photo: dict, data: pd.DataFrame, starts: tuple, expanded: bool = False) -> dict:
    ids = np.arange(len(data))
    all_fit, _ = fit(name, ids, photo, starts, data, expanded)
    errors = np.empty(len(data))
    folds = []
    for ix in np.array_split(ids, 5):
        trained, pred = fit(name, ~np.isin(ids, ix), photo, starts, data, expanded)
        errors[ix] = data.w.values[ix] - pred[ix]
        trained["rms_mas"] = float(np.sqrt(np.mean(errors[ix] ** 2)))
        folds.append(trained)
    result = {
        "all": all_fit,
        "folds": folds,
        "pooled_rms_mas": float(np.sqrt(np.mean(errors**2))),
        "test_residuals_mas": errors.tolist(),
    }
    print(
        label,
        round(all_fit["bic"], 3),
        round(result["pooled_rms_mas"], 5),
        [round(f["rms_mas"], 4) for f in folds],
    )
    return result


def controls() -> None:
    folder = ROOT.parent / "controls"
    records = {}
    for row in json.loads((folder / "inputs.json").read_text()):
        sid = row["source_id"]
        if sid not in {"4632931233072288896", "4702006058222771072"}:
            continue
        path = folder / f"{sid}.csv"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row["points_sha256"]
        data = pd.read_csv(path).sort_values("t").reset_index(drop=True)
        sb = row["sb1"]
        period = float(sb["period"])
        starts = (*STARTS, (period, float(sb["eccentricity"]), float(sb["t_periastron"]) / period))
        records[sid] = {
            name: validate(f"{sid} {name}", name, row["model"], data, starts)
            for name in ("orbit", "moving", "split", "static", "drifting", "moving_static")
        }
        if sid == "4632931233072288896":
            broad = (*starts, (4800, 0.65, -0.05), (8000, 0.85, -0.02))
            for name in ("orbit", "static", "moving"):
                records[sid][name + "_expanded"] = validate(
                    f"{sid} {name}_expanded", name, row["model"], data, broad, expanded=True
                )
    assert len(records) == 2
    (ROOT / "controls.json").write_text(json.dumps(records, indent=2, allow_nan=False) + "\n")


def compare() -> None:
    records = {}
    ir = json.loads((ROOT.parent / "photometry" / "template.json").read_text())
    optical = json.loads((ROOT.parent / "photometry" / "optical-template.json").read_text())
    for label in (
        *MODELS,
        "ir_split",
        "ir_drifting",
        "ir_static",
        "optical_moving",
        "optical_split",
        "optical_drifting",
        "optical_static",
    ):
        name = label.removeprefix("ir_").removeprefix("optical_")
        photo = ir if label.startswith("ir_") else optical if label.startswith("optical_") else PHOTO
        records[label] = validate(label, name, photo, DATA, STARTS)
    (ROOT / "comparison.json").write_text(json.dumps(records, indent=2, allow_nan=False) + "\n")


def perturb() -> None:
    keys = ["frequency"] + [f"geom_model_gaussian{j}_{key}" for j in (1, 2) for key in ("phase", "sigma", "depth")]
    rows = []
    for key in keys:
        for sign in (-1, 1):
            change = float(PHOTO[key]) + sign * float(PHOTO[key + "_error"])
            photo = PHOTO | {key: change}
            fit_row, _ = fit("moving", np.arange(len(DATA)), photo)
            rows.append(dict(parameter=key, sigma=sign, value=change, bic=fit_row["bic"], **elements(fit_row)))
    pd.DataFrame(rows).to_csv(ROOT / "perturb.csv", index=False)


if __name__ == "__main__":
    controls()
    perturb()
    bootstrap()
    compare()
