"""Propagate the eclipse-centroid geometry and the catalog SB1 covariance."""

import csv
import hashlib
import json
import math
import sys
from pathlib import Path
from statistics import NormalDist

import numpy as np

from starnoodle.solvers.kepler import AU_PER_DAY_TO_KM_S, GM_SUN_KM3_S2

ROOT = Path(__file__).resolve().parent
PHOTO = ROOT.parents[1] / "creative-2026-12-12" / "eclipse-photometry"
FIELDS = (
    "center_of_mass_velocity",
    "period",
    "semi_amplitude_primary",
    "eccentricity",
    "arg_periastron",
    "t_periastron",
)


def covariance(sb: dict) -> tuple:
    assert sb["bit_index"] == "127" and sb["solution_type"] == "SB1" and sb["subtype"] == "Elliptical"
    corr = np.eye(6)
    corr[np.tril_indices(6, -1)] = [float(v) for v in sb["correlations"].strip("()").split(",")]
    corr += np.tril(corr, -1).T
    assert np.linalg.eigvalsh(corr).min() > 0
    mean = np.array([float(sb[f]) for f in FIELDS])
    errors = np.array([float(sb[f + "_error"]) for f in FIELDS])
    return mean, corr * errors[:, None] * errors[None, :]


def conditional(fit: dict, mean: np.ndarray, cov: np.ndarray) -> tuple:
    # Marginalize systemic velocity. The node ambiguity permits a 180-degree flip.
    indices = [1, 3, 4, 5]
    delta = np.array([fit[k] for k in ("period_d", "ecc", "omega_deg", "tp_d")]) - mean[indices]
    delta[2] = (delta[2] + 90) % 180 - 90
    delta[3] -= round(delta[3] / fit["period_d"]) * fit["period_d"]
    shape = cov[np.ix_(indices, indices)]
    b = np.linalg.solve(shape, cov[indices, 2])
    return (
        float(delta @ np.linalg.solve(shape, delta)),
        float(mean[2] + delta @ b),
        math.sqrt(cov[2, 2] - cov[2, indices] @ b),
    )


def components(fit: dict, k: float) -> dict:
    p, e = fit["period_d"], fit["ecc"]
    sin_i = math.sin(math.radians(fit["inclination_deg"]))
    conversion = math.tau * AU_PER_DAY_TO_KM_S * sin_i / (p * math.sqrt(1 - e * e))
    a_ph = fit["axis_mas"] / fit["parallax_mas"]
    # Removing flux at the pair shifts the centroid by its distance from the pair.
    a_eb = (fit["slope"] - 1) * a_ph
    k_eb = a_eb * conversion
    a_star = k / conversion
    rel = a_star + a_eb
    mass_fraction = a_star / rel
    beta = (a_star - a_ph) / rel
    total = 86400 * p * (k + k_eb) ** 3 * (1 - e * e) ** 1.5 / (math.tau * GM_SUN_KM3_S2 * sin_i**3)
    delay = a_eb * sin_i * AU_PER_DAY_TO_KM_S * 86400 / 299792.458
    shape = math.sqrt(1 - (e * math.cos(math.radians(fit["omega_deg"]))) ** 2)
    return {
        "single_k_kms": k,
        "pair_k_kms": k_eb,
        "k_difference_kms": k - k_eb,
        "pair_axis_au": a_eb,
        "pair_ltte_coefficient_s": delay,
        "pair_ltte_half_range_s": delay * shape,
        "pair_light_fraction_g": beta,
        "pair_mass_fraction": mass_fraction,
        "pair_mass_solar": total * mass_fraction,
        "single_mass_solar": total * (1 - mass_fraction),
        "relative_axis_au": rel,
        "relative_axis_mas": rel * fit["parallax_mas"],
        "slope_if_pair_sb1": 1 + a_star / a_ph,
    }


def propagate(samples: list, mean: np.ndarray, cov: np.ndarray, scale: float, light_floor: float) -> dict:
    # Midpoints of equal conditional probability bins avoid a random seed.
    z = [NormalDist().inv_cdf((i + 0.5) / 128) for i in range(128)]
    rows = []
    weights = []
    for fit in samples:
        q, k, sigma = conditional(fit, mean, cov)
        for step in z:
            rows.append(components(fit, k + scale * step * sigma))
            weights.append(math.exp(-0.5 * q / scale**2))
    weights = np.array(weights)

    def quantile(field):
        values = np.array([r[field] for r in rows])
        return np.quantile(values, [0.025, 0.16, 0.5, 0.84, 0.975], weights=weights, method="inverted_cdf").tolist()

    return {
        "sb1_error_multiplier": scale,
        "quantiles": {key: quantile(key) for key in rows[0]},
        "weight_below_g_light_floor": float(
            np.average([r["pair_light_fraction_g"] < light_floor for r in rows], weights=weights)
        ),
        "weight_pair_k_ge_sb1": float(np.average([r["k_difference_kms"] <= 0 for r in rows], weights=weights)),
    }


def loss(mag: float) -> float:
    return 1 - 10 ** (-0.4 * mag)


def color(g: list, ir: list, model: dict) -> dict:
    # Fixed fractions of each star disappear in the two passbands.
    q = [x / y for x, y in zip(ir, g, strict=True)]
    b = model["pair_light_fraction_g"]
    bounds = sorted([q[0] * x + q[1] * (b - x) for x in (g[0], b - g[1])])
    axes = [(model["pair_mass_fraction"] - f) * model["relative_axis_mas"] for f in bounds]
    return {
        "depth_loss": ir,
        "floor": sum(ir),
        "band_over_g": q,
        "possible_light_fraction": bounds,
        "signed_axis_mas": sorted(axes),
    }


def main() -> None:
    motion = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "motion"

    photo_path = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT.parent / "photometry"
    fitted = json.loads((photo_path / "results.json").read_text())

    def read_csv(name):
        with (motion / name).open() as f:
            return [{k: float(v) for k, v in r.items() if k != "parameter"} for r in csv.DictReader(f)]

    archive = json.loads((ROOT / "archive.json").read_text())
    (sb,) = archive["nss_two_body_orbit"]["rows"]
    mean, cov = covariance(sb)
    phot = json.loads((PHOTO / "ephemeris.json").read_text())
    depths = json.loads((PHOTO / "depths.json").read_text())
    assert phot["source_id"] == depths["source_id"] == sb["source_id"]
    g = [loss(phot[f"geom_model_gaussian{i}_depth"]) for i in (2, 1)]
    models = json.loads((motion / "comparison.json").read_text())

    def evaluate(fit):
        q, k, sigma = conditional(fit, mean, cov)
        return {"shape_quadratic": q, "conditional_sigma_kms": sigma, **components(fit, k)}

    tests = {}
    for key in ("moving", "moving_static", "moving_drift", "moving_scan"):
        fit = models[key]["all"]
        tests[key] = evaluate({**fit, "slope": fit["slopes"][0]})
    nominal = tests["moving"]
    for key, clock in json.loads((motion / "clock.json").read_text()).items():
        tests["clock_" + key] = evaluate(clock["all"])
    # A line-weighted velocity can understate the single star's motion.
    ref = models["moving"]["all"]
    blended = {}
    for fraction in (0.1, 0.2):
        corrected = (nominal["single_k_kms"] + fraction * nominal["pair_k_kms"]) / (1 - fraction)
        blended[str(fraction)] = components({**ref, "slope": ref["slopes"][0]}, corrected)
    ext = []
    e = ref["ecc"]
    w = math.radians(ref["omega_deg"])
    for nu in (-w, math.pi - w):
        E = math.atan2(math.sqrt(1 - e * e) * math.sin(nu), e + math.cos(nu))
        phase = ((E - e * math.sin(E)) / math.tau) % 1
        velocity = math.cos(nu + w) + e * math.cos(w)
        ext.append(
            {
                "days_after_periastron": phase * ref["period_d"],
                "single_minus_systemic_kms": velocity * nominal["single_k_kms"],
                "pair_minus_systemic_kms": -velocity * nominal["pair_k_kms"],
            }
        )
    # Check the eclipse light floor and two equivalent forms of the orbit geometry.
    assert nominal["pair_light_fraction_g"] > sum(g)
    assert math.isclose(
        (nominal["pair_mass_fraction"] - nominal["pair_light_fraction_g"]) * nominal["relative_axis_mas"],
        ref["axis_mas"],
    )
    assert math.isclose(
        tests["clock_physical"]["pair_ltte_coefficient_s"],
        -json.loads((motion / "clock.json").read_text())["physical"]["all"]["signed_coefficient_s"],
        rel_tol=1e-5,
    )
    boot = read_csv("bootstrap.csv")
    perturb = [evaluate(f) for f in read_csv("perturb.csv")]
    control_fits = json.loads((motion / "controls.json").read_text())
    control_archive = PHOTO.parent / "physics" / "catalogs.json"
    previous = json.loads(control_archive.read_text())
    controls = {}
    for spec in archive["controls_orbits"]["rows"]:
        sid = spec["source_id"]
        fits = control_fits[sid]["moving"]
        geometry = next(r for r in previous["geometric"]["rows"] if r["source_id"] == sid)
        floor = sum(loss(float(geometry["derived_" + depth + "_ecl_depth"])) for depth in ("primary", "secondary"))
        neighbors = previous["nb_" + sid]["rows"]
        nearby = sum(10 ** (-0.4 * float(r["phot_g_mean_mag"])) for r in neighbors if r["source_id"] != sid)
        total = sum(10 ** (-0.4 * float(r["phot_g_mean_mag"])) for r in neighbors)
        place = {"g_floor": floor, "resolved_flux_fraction": nearby / total, "solutions": []}
        for fit in (fits["all"], *fits["folds"]):
            q, k, sigma = conditional(fit, *covariance(spec))
            item = components({**fit, "slope": fit["slopes"][0]}, k)
            place["solutions"].append({"shape_quadratic": q, "conditional_sigma_kms": sigma, **item})
        controls[sid] = place
    sources = [
        ROOT / "archive.json",
        photo_path / "results.json",
        control_archive,
        motion / "controls.json",
        PHOTO / "ephemeris.json",
        PHOTO / "depths.json",
        *[motion / f for f in ("comparison.json", "bootstrap.csv", "perturb.csv", "clock.json")],
    ]
    output = {
        "source_id": sb["source_id"],
        "input_sha256": {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sources},
        "sb1_order": FIELDS,
        "sb1_covariance": cov.tolist(),
        "models": tests,
        "controls_all_then_folds": controls,
        "bootstrap_size": len(boot),
        "quantile_levels": [0.025, 0.16, 0.5, 0.84, 0.975],
        "sensitivity": [propagate(boot, mean, cov, s, sum(g)) for s in (1, 2)],
        "template_minmax": {key: [min(r[key] for r in perturb), max(r[key] for r in perturb)] for key in nominal},
        "velocity_extrema": ext,
        "line_blend_tests": blended,
        "g_depth_loss": g,
        "g_floor": sum(g),
        "independently_fitted_templates": {
            band: color(g, [loss(d[i]) for d in fitted[product]["depths"]], nominal)
            for product, i, band in (("infrared", 0, "W1"), ("infrared", 1, "W2"), ("optical", 0, "V"))
        },
        "earlier_gaia_template_bands": {
            band: color(g, [loss(d[i]) for d in depths["depths"]], nominal) for i, band in enumerate(("W1", "W2"))
        },
    }
    (ROOT / "components.json").write_text(json.dumps(output, allow_nan=False, indent=2) + "\n")
    print("Bootstrap fits:", len(boot), "template perturbations:", len(perturb))
    print(nominal)
    print(output["independently_fitted_templates"])
    for case in output["sensitivity"]:
        print(
            "SB1 error scale",
            case["sb1_error_multiplier"],
            "velocity gap quantiles",
            case["quantiles"]["k_difference_kms"],
        )


if __name__ == "__main__":
    main()
