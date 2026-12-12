"""Test an eclipse-dependent displacement against a stationary and a moving blend."""

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from starnoodle.gaia import load_epoch_astrometry
from starnoodle.solvers.astrometry import design, linear_fit, transit_normal_points
from starnoodle.solvers.kepler import AU_PER_DAY_TO_KM_S, GM_SUN_KM3_S2, campbell

ROOT = Path(__file__).resolve().parent
SID = "4883510895115548928"


def export_points(path: Path, fit: dict) -> None:
    dt = transit_normal_points(load_epoch_astrometry(path))
    dt = dt.sort_values("t").reset_index(drop=True)
    dt.to_csv(ROOT / "points.csv", index=False)
    keys = (
        "period",
        "period_error",
        "eccentricity",
        "eccentricity_error",
        "t_periastron",
        "arg_periastron",
        "inclination",
        "semi_major_axis",
        "parallax",
        "jitter",
        "max_phase_gap",
        "n_cycles",
        "n_transits",
        "dbic_vs_jerk",
    )
    meta = {
        "source_id": SID,
        "filename": path.name,
        "epoch_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "points_sha256": hashlib.sha256((ROOT / "points.csv").read_bytes()).hexdigest(),
        "original_fit": {key: fit[key] for key in keys},
    }
    (ROOT / "orbit.json").write_text(json.dumps(meta, indent=2, allow_nan=False) + "\n")


def rms(values: np.ndarray) -> float:
    return float(np.sqrt(np.mean(values**2)))


def phases(dt: pd.DataFrame, model: dict, offset: float) -> tuple:
    t = dt.t.values * 365.25 + (2457936.875 - 2455197.5)
    phase = ((t - float(model["reference_time"])) * float(model["frequency"]) + offset) % 1
    assert model["model_type"] == "TWOGAUSSIANS"
    components = []
    for j in (1, 2):
        prefix = f"geom_model_gaussian{j}_"
        d = (phase - float(model[prefix + "phase"]) + 0.5) % 1 - 0.5
        components.append(float(model[prefix + "depth"]) * np.exp(-0.5 * (d / float(model[prefix + "sigma"])) ** 2))
    depth = components[0] + components[1]
    return phase, depth, 10 ** (0.4 * depth) - 1, components[1] > components[0]


def evaluate(
    dt: pd.DataFrame, orbit: dict, model: dict, jitter: float, offset: float = 0.0, cutoff: float = 0.004
) -> tuple:
    matrix = design(dt, *[float(orbit[k]) for k in ("period", "eccentricity", "t_periastron")])
    phase, depth, factor, primary = phases(dt, model, offset)
    uneclipsed = depth < cutoff
    w, err = dt.w.values, dt.err.values
    ids = np.arange(len(dt))
    # The first five columns span a fixed sky offset, relative parallax and linear drift.
    blends = matrix[:, :5] * factor[:, None]

    def predict(train):
        clean = uneclipsed & train
        coef, _ = linear_fit(matrix[clean], w[clean], err[clean], jitter)
        residual = w - matrix @ coef
        proj = matrix[:, 5:] @ coef[5:]
        x = proj * factor
        slope = float((x[train] @ residual[train]) / (x[train] @ x[train]))

        def blend(n, subtract, free=False):
            terms = np.column_stack((blends[:, :n], x)) if free else blends[:, :n]
            beta = np.linalg.lstsq(terms[train], (residual - subtract)[train], rcond=None)[0]
            return residual - subtract - terms @ beta

        return (
            {
                "orbit_only": residual,
                "eclipse": residual - slope * x,
                "static": blend(2, 0),
                "drifting": blend(5, x),
                "static_plus_orbit": blend(2, 0, True),
                "drifting_plus_orbit": blend(5, 0, True),
            },
            slope,
            proj,
            coef,
        )

    errors, slope, proj, coef = predict(ids >= 0)

    def score(e):
        return {k: rms(v) for k, v in e.items()}

    stats = {"offset": offset, "slope": slope, "n_eclipse": int(sum(~uneclipsed)), "rms_mas": score(errors)}
    held = {k: np.empty(len(dt)) for k in errors}
    blocks = []
    labels = np.zeros(len(dt), dtype=int)
    for i, idx in enumerate(np.array_split(ids, 5)):
        labels[idx] = i + 1
        train = np.ones(len(dt), dtype=bool)
        train[idx] = False
        e, b, _, _ = predict(train)
        for k in held:
            held[k][idx] = e[k][idx]
        blocks.append(
            {
                "block": i + 1,
                "train_slope": b,
                "n": len(idx),
                "eclipsed": int(sum(~uneclipsed[idx])),
                "held_out_rms_mas": score({k: v[idx] for k, v in e.items()}),
            }
        )
    stats.update(blocks=blocks, held_out_rms_mas=score(held))
    if offset != 0:
        return stats, None
    x = proj * factor
    slopes = [predict(ids != i)[1] for i in ids]
    stats["leave_one_out_slope_range"] = [min(slopes), max(slopes)]
    phase_order = sorted(phase)
    stats.update(
        max_phase_gap=max(b - a for a, b in zip(phase_order, [*phase_order[1:], 1 + phase_order[0]], strict=True)),
        out_of_eclipse_rms_mas=rms(errors["orbit_only"][uneclipsed]),
        large_residuals=int(sum(abs(errors["orbit_only"]) > 0.1)),
        large_in_eclipse=int(sum((abs(errors["orbit_only"]) > 0.1) & ~uneclipsed)),
        axis_mas=float(campbell(*coef[5:])[0]),
        inc_deg=float(campbell(*coef[5:])[1]),
        plx_mas=float(coef[2]),
    )
    for key, mask in (("primary", primary), ("secondary", ~primary)):
        subset = mask & ~uneclipsed
        stats[key] = {
            "n": int(sum(subset)),
            "slope": float(x[subset] @ errors["orbit_only"][subset] / (x[subset] @ x[subset])),
            "positive": int(sum((proj > 0) & subset)),
            "negative": int(sum((proj < 0) & subset)),
            "matching_sign": int(sum(subset & (proj * errors["orbit_only"] > 0))),
        }
    data = dict(
        transit_id=dt.transit_id.values,
        block=labels,
        phase=phase,
        depth_mag=depth,
        eclipse=~uneclipsed,
        primary_side=primary,
        projected_orbit_mas=proj,
        template_mas=x,
        residual_mas=errors["orbit_only"],
        **{f"held_{k}_mas": v for k, v in held.items()},
    )
    return stats, pd.DataFrame(data)


def physics(spec: dict, stats: dict, z: int) -> dict:
    k = float(spec["semi_amplitude_primary"]) + z * float(spec["semi_amplitude_primary_error"])
    p = float(spec["period"])
    e = float(spec["eccentricity"])
    sini = math.sin(math.radians(stats["inc_deg"]))
    projected = p * k * math.sqrt(1 - e**2) / (math.tau * AU_PER_DAY_TO_KM_S)
    d = stats["axis_mas"] * sini / (stats["plx_mas"] * projected)
    b = 1 / (1 + (stats["slope"] - 1) * d)
    beta = b * (1 - d)
    f = 86400 * p * k**3 * (1 - e**2) ** 1.5 / (math.tau * GM_SUN_KM3_S2)
    total = f / (b * sini) ** 3
    return {
        "k_kms": k,
        "axis_ratio": d,
        "mass_fraction": b,
        "light_fraction": beta,
        "eb_solar": b * total,
        "other_solar": (1 - b) * total,
        "predicted_slope_if_rv_source_eclipses_and_axis_reverses": 1 + 1 / d,
    }


def main() -> None:
    dt = pd.read_csv(ROOT / "points.csv")
    meta = json.loads((ROOT / "orbit.json").read_text())
    assert hashlib.sha256((ROOT / "points.csv").read_bytes()).hexdigest() == meta["points_sha256"]
    tables = json.loads((ROOT / "catalogs.json").read_text())

    def row(key):
        return next(r for r in tables[key]["rows"] if r["source_id"] == SID)

    spec, model = row("nss_two_body_orbit"), row("geometric")
    fit = meta["original_fit"]
    jitter = fit["jitter"]
    nominal, table = evaluate(dt, fit, model, jitter)
    table.to_csv(ROOT / "predictions.csv", index=False)
    response = {
        "source_id": SID,
        "nominal": nominal,
        "conditional_mass_light": [physics(spec, nominal, z) for z in (-1, 0, 1)],
        "sb1_timing": evaluate(dt, spec, model, jitter)[0],
        "masks": {str(cut): evaluate(dt, fit, model, jitter, cutoff=cut)[0] for cut in (0.001, 0.01, 0.02)},
    }
    # Preserve a primary minimum near the reference date when testing harmonics.
    response["harmonic_checks"] = {}
    for multiplier in (0.5, 2.0):
        primary = float(model["derived_primary_ecl_phase"])
        alternate = {**model, "frequency": float(model["frequency"]) * multiplier}
        alt, _ = evaluate(dt, fit, alternate, jitter, offset=primary * (1 - multiplier))
        response["harmonic_checks"][str(multiplier)] = alt["held_out_rms_mas"]
    control = []
    for j in range(200):
        run = nominal if j == 0 else evaluate(dt, fit, model, jitter, j / 200)[0]
        control.append(dict(offset=j / 200, slope=run["slope"], **run["held_out_rms_mas"]))
    pd.DataFrame(control).to_csv(ROOT / "phase_controls.csv", index=False)
    response["better_or_equal_nonzero_offsets"] = sum(r["eclipse"] <= control[0]["eclipse"] for r in control[1:])
    (ROOT / "test.json").write_text(json.dumps(response, indent=2, allow_nan=False) + "\n")
    print(len(dt), "transits, conditional test", nominal["held_out_rms_mas"], "slope", nominal["slope"])


if __name__ == "__main__":
    main()
