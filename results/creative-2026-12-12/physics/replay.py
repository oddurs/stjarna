"""Test fixed spectroscopic timing against slow astrometric motion."""

import csv
import hashlib
import json
import math
import sqlite3
import sys
from pathlib import Path

from starnoodle.gaia import load_epoch_astrometry
from starnoodle.solvers.astrometry import (
    _profile_neg2ll,
    acceleration_columns,
    design,
    jerk_columns,
    linear_fit,
    single_star_columns,
    transit_normal_points,
)
from starnoodle.solvers.kepler import AU_PER_DAY_TO_KM_S, GM_SUN_KM3_S2, campbell, companion_mass

ROOT = Path(__file__).resolve().parent
TARGET = "6071009669625828224"


def light_ratio(spec: dict, host: float, axis: float, inclination: float, plx: float, k_shift: int = 0) -> dict:
    period = float(spec["period"])
    e = float(spec["eccentricity"])
    k = float(spec["semi_amplitude_primary"]) + k_shift * float(spec["semi_amplitude_primary_error"])
    projected = period * k * math.sqrt(1 - e**2) / (math.tau * AU_PER_DAY_TO_KM_S)
    sini = math.sin(math.radians(inclination))
    f = 86400 * period * k**3 * (1 - e**2) ** 1.5 / (math.tau * GM_SUN_KM3_S2)
    m2 = float(companion_mass(f / sini**3, host))
    mass_fraction = m2 / (m2 + host)
    ratio = axis * sini / (plx * projected)
    return {
        "k_kms": k,
        "projected_au": projected,
        "m2_solar": m2,
        "axis_ratio": ratio,
        "beta_faint": mass_fraction * (1 - ratio),
        "beta_bright": mass_fraction * (1 + ratio),
    }


def profile(dt, spec: dict, host: float) -> dict:
    w, err = dt.w.values, dt.err.values
    n = len(dt)
    base = single_star_columns(dt)
    timing = [float(spec[key]) for key in ("period", "eccentricity", "t_periastron")]

    def solve(matrix, extra=0, offset=None):
        ll = _profile_neg2ll(matrix, w, err)
        ans = {"bic": ll + (matrix.shape[1] + extra + 1) * math.log(n)}
        if offset is None:
            return ans

        def fit(j):
            coef, r = linear_fit(matrix, w, err, j)
            obj = float(r @ r) + sum(math.log(v * v + j * j) for v in err)
            return obj, coef

        # Recover the linear coefficients at the profiled jitter.
        lo, hi = 0.0, 1.0
        for _ in range(36):
            a, b = (2 * lo + hi) / 3, (lo + 2 * hi) / 3
            if fit(a)[0] < fit(b)[0]:
                hi = b
            else:
                lo = a
        jitter = (lo + hi) / 2
        obj, coef = fit(jitter)
        assert abs(ll - obj) < 1e-4
        axis, inc, omega, node = map(float, campbell(*coef[offset : offset + 4]))
        ans.update(
            jitter_mas=jitter,
            plx_mas=float(coef[2]),
            inner_axis_mas=axis,
            inner_inclination_deg=inc,
            inner_omega_deg=omega,
            inner_node_deg=node,
            inner=[light_ratio(spec, host, axis, inc, float(coef[2]), z) for z in (-1, 0, 1)],
        )
        return ans

    out = {"n": n, "baseline_days": float((dt.t.max() - dt.t.min()) * 365.25)}
    for name, m in (("single", base), ("acceleration", acceleration_columns(dt)), ("jerk", jerk_columns(dt))):
        out[name] = solve(m)
        out[name + "_sb1"] = solve(design(dt, *timing, base=m), offset=m.shape[1])
    inner = design(dt, *timing)
    # A circular second orbit has four linear coefficients and one frequency.
    grid = list(range(900, 10001, 50))
    scores = [solve(design(dt, p, 0, 0, base=inner), extra=1)["bic"] for p in grid]
    p = grid[scores.index(min(scores))]
    out["circular_sb1"] = dict(period_days=p, **solve(design(dt, p, 0, 0, base=inner), extra=1, offset=5))
    out["circular_profile"] = {str(day): score for day, score in zip(grid, scores, strict=True)}
    return out


def main() -> None:
    db = sqlite3.connect(Path(sys.argv[1]).resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    tables = json.loads((ROOT / "catalogs.json").read_text())
    specs = {row["source_id"]: row for row in tables["nss_two_body_orbit"]["rows"] if row["solution_type"] == "SB1"}
    query = """SELECT * FROM fits JOIN targets USING(source_id) WHERE sb1_period IS NOT NULL ORDER BY source_id"""
    rows = []
    eb = []
    for row in db.execute(query):
        sid = str(row["source_id"])
        sb = json.loads(row["sb1_metadata_json"])
        f = json.loads(row["result_json"])
        spec = specs[sid]
        p = float(spec["period"])
        assert math.isclose(p, row["sb1_period"])
        values = light_ratio(spec, row["m1"], sb["semi_major_axis"], sb["inclination"], sb["parallax"])
        rows.append(
            dict(
                source_id=sid,
                passed=row["passed"],
                mode=row["mode"],
                period_days=f["period"],
                sb1_days=p,
                period_ratio=f["period"] / p,
                e=f["eccentricity"],
                sb1_e=float(spec["eccentricity"]),
                dbic_vs_jerk=f["dbic_vs_jerk"],
                host_solar=row["m1"],
                seed_axis_mas=sb["semi_major_axis"],
                seed_plx_mas=sb["parallax"],
                seed_i_deg=sb["inclination"],
                seed_tuwe=sb["tuwe_orbit"],
                **values,
            )
        )
        for model in tables["geometric"]["rows"]:
            if model["source_id"] != sid:
                continue
            v = json.loads(row["verification_json"] or "{}")
            eb.append(
                {
                    "source_id": sid,
                    "eclipse_days": 1 / float(model["frequency"]),
                    "sb1_days": p,
                    "sb1_to_eclipse": p * float(model["frequency"]),
                    "astrometric_days": f["period"],
                    "n_cycles": f["n_cycles"],
                    "max_phase_gap": f["max_phase_gap"],
                    "eccentricity": f["eccentricity"],
                    "other_dr4_sources_10arcsec": len(tables["nb_" + sid]["rows"]) - 1,
                    "primary_flux_loss": 1 - 10 ** (-0.4 * float(model["derived_primary_ecl_depth"])),
                    "screen_passed": row["passed"],
                    "retained_verification": v.get("overall_status"),
                    "screen_reasons": " | ".join(json.loads(row["reasons_json"])),
                }
            )
        if sid == "4883510895115548928":
            from eclipse import export_points

            export_points(Path(row["astro_path"]), f)
        if sid == TARGET:
            path = Path(row["astro_path"])
            dt = transit_normal_points(load_epoch_astrometry(path))
            result = dict(
                source_id=sid,
                filename=path.name,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                n_fits=db.execute("SELECT COUNT(*) FROM fits").fetchone()[0],
                rejected=json.loads(row["reasons_json"]),
                **profile(dt, spec, row["m1"]),
            )
            (ROOT / "timing.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    db.close()
    for filename, data in (("sample.csv", rows), ("eclipses.csv", eb)):
        with (ROOT / filename).open("w", newline="") as fp:
            writer = csv.DictWriter(fp, fieldnames=list(data[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    secondary, primary = sorted(tables["wide"]["rows"], key=lambda r: r["source_id"])
    delta_g = float(secondary["phot_g_mean_mag"]) - float(primary["phot_g_mean_mag"])
    dra = float(secondary["ra"]) - float(primary["ra"])
    ddec = float(secondary["dec"]) - float(primary["dec"])
    rho = 3600 * math.hypot(dra * math.cos(math.radians(float(primary["dec"]))), ddec)
    projected = 1000 * rho / float(primary["parallax"])
    years = 1576 / 365.25
    wide = {
        "primary": primary["source_id"],
        "secondary": secondary["source_id"],
        "separation_arcsec": rho,
        "delta_g": delta_g,
        "flux_ratio": 10 ** (-0.4 * delta_g),
        "projected_au": projected,
        "period_days": 1576,
        "minimum_solar": (projected / 2) ** 3 / years**2,
        "three_solar_axis_au": (3 * years**2) ** (1 / 3),
    }
    (ROOT / "wide.json").write_text(json.dumps(wide, indent=2) + "\n")
    print(f"{len(rows)} SB1 fits, {sum(r['passed'] for r in rows)} passed screening")


if __name__ == "__main__":
    main()
