"""Fit a Keplerian orbit to Gaia DR4 epoch astrometry and compare it with the published one.

Each ~44 s FoV transit (~9 CCDs) is cleaned of within-transit CCD glitches and collapsed to an
inverse-variance transit normal point, matching Gaia DR4 NSS's transit-level noise model:
    w = (da + pma*t + B*X + G*Y) * sin(theta) + (dd + pmd*t + A*X + F*Y) * cos(theta) + plx * f_al
Perspective acceleration is not modelled.
"""

import argparse
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
import pandas as pd
from scipy.optimize import brentq, least_squares

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
TAP = "https://gea.esac.esa.int/tap-server/tap/sync"
NS_PER_YEAR = 1e9 * 86400 * 365.25
REF_EPOCH_YEARS_AFTER_J2010 = 7.5  # DR4 reference epoch is J2017.5; times count from J2010.0
ELEMENTS = [
    "period",
    "eccentricity",
    "t_periastron",
    "semi_major_axis",
    "inclination",
    "arg_periastron",
    "pos_ascending_node",
    "parallax",
    "pmra",
    "pmdec",
]


def parse_tuple(cell, cast=float):
    return [cast(v) for v in cell.strip("()").split(",")]


def load(source_id):
    """One row per CCD measurement that the Gaia astrometric solution used."""
    transits = pd.read_csv(RAW / f"{source_id}.epoch_astrometry.csv", comment="#")
    rows = []
    for tr in transits.itertuples():
        cols = zip(
            parse_tuple(tr.used_by_agis_al, lambda v: v.strip() == "true"),
            parse_tuple(tr.obs_time_tcb),
            parse_tuple(tr.scan_pos_angle),
            parse_tuple(tr.centroid_pos_al),
            parse_tuple(tr.centroid_pos_error_al),
        )
        for used, t_ns, theta, w, err in cols:
            if used and np.isfinite(w) and np.isfinite(err) and err > 0:
                t = (t_ns + tr.obs_time_bary_corr) / NS_PER_YEAR - REF_EPOCH_YEARS_AFTER_J2010
                rows.append((t, np.radians(theta), tr.parallax_factor_al, w, err, tr.transit_id))
    return pd.DataFrame(rows, columns=["t", "theta", "f_al", "w", "err", "transit_id"]).sort_values(
        "t", ignore_index=True
    )


def eccentric_anomaly(t_days, period, ecc, t_peri):
    """Solve Kepler's equation E - e*sin(E) = M via Halley's method on wrapped M."""
    mean = (2 * np.pi * (t_days - t_peri) / period + np.pi) % (2 * np.pi) - np.pi
    e_anom = mean + ecc * np.sin(mean) + 0.5 * ecc**2 * np.sin(2 * mean)
    for _ in range(15):
        s, c = np.sin(e_anom), np.cos(e_anom)
        f = e_anom - ecc * s - mean
        fp = 1.0 - ecc * c
        step = f / (fp - 0.5 * f * ecc * s / fp)
        e_anom -= step
        if np.max(np.abs(step)) < 1e-13:
            break
    return e_anom


def kepler_xy(t_days, period, ecc, t_peri):
    """Unit elliptical coordinates (X, Y)."""
    e_anom = eccentric_anomaly(t_days, period, ecc, t_peri)
    return np.cos(e_anom) - ecc, np.sqrt(1.0 - ecc**2) * np.sin(e_anom)


def kepler_xy_derivs(t_days, period, ecc, t_peri):
    """Unit elliptical coordinates (X, Y) and analytic partial derivatives w.r.t. (P, e, T_peri)."""
    e_anom = eccentric_anomaly(t_days, period, ecc, t_peri)
    sin_e, cos_e = np.sin(e_anom), np.cos(e_anom)
    root = np.sqrt(1.0 - ecc**2)
    denom = 1.0 - ecc * cos_e

    x = cos_e - ecc
    y = root * sin_e

    dx_dm = -sin_e / denom
    dy_dm = (root * cos_e) / denom
    dm_dp = -2.0 * np.pi * (t_days - t_peri) / (period**2)
    dm_dt = -2.0 * np.pi / period

    dx_dp, dy_dp = dx_dm * dm_dp, dy_dm * dm_dp
    dx_dt, dy_dt = dx_dm * dm_dt, dy_dm * dm_dt
    dx_de = -(sin_e**2) / denom - 1.0
    dy_de = (sin_e * x) / (root * denom)
    return x, y, (dx_dp, dy_dp), (dx_de, dy_de), (dx_dt, dy_dt)


def single_star_columns(d):
    s, c = np.sin(d.theta.values), np.cos(d.theta.values)
    t = d.t.values
    return np.column_stack([s, c, d.f_al.values, t * s, t * c])  # da, dd, plx, pma, pmd


def design(d, period, ecc, t_peri, *, base=None, sin_th=None, cos_th=None, t_days=None):
    if sin_th is None:
        sin_th = np.sin(d.theta.values)
    if cos_th is None:
        cos_th = np.cos(d.theta.values)
    if base is None:
        base = single_star_columns(d)
    if t_days is None:
        t_days = d.t.values * 365.25
    x, y = kepler_xy(t_days, period, ecc, t_peri)
    return np.column_stack([base, x * cos_th, x * sin_th, y * cos_th, y * sin_th])  # A, B, F, G


def linear_fit(matrix, w, err, jitter):
    sigma = np.hypot(err, jitter)
    coef, *_ = np.linalg.lstsq(matrix / sigma[:, None], w / sigma, rcond=None)
    resid = (w - matrix @ coef) / sigma
    return coef, resid


def transit_normal_points(d, clip_sigma=3.0):
    """Clip within-transit CCD glitches and collapse each transit to an inverse-variance normal point."""
    if clip_sigma is not None and len(d) > 0:
        med = d.groupby("transit_id")["w"].transform("median").values
        inlier = np.abs(d.w.values - med) <= clip_sigma * d.err.values
        # Keep all CCDs in a transit if clipping would leave fewer than 2 measurements.
        kept_per_tr = pd.Series(inlier, index=d.index).groupby(d["transit_id"]).transform("sum").values
        d = d.loc[inlier | (kept_per_tr < 2)]

    iv = 1.0 / (d.err.values**2)
    tmp = pd.DataFrame(
        {
            "transit_id": d.transit_id.values,
            "iv": iv,
            "t_iv": d.t.values * iv,
            "s_iv": np.sin(d.theta.values) * iv,
            "c_iv": np.cos(d.theta.values) * iv,
            "f_al": d.f_al.values,
            "w_iv": d.w.values * iv,
        }
    )
    g = tmp.groupby("transit_id", sort=False)
    sum_iv = g["iv"].sum().values
    return pd.DataFrame(
        {
            "t": g["t_iv"].sum().values / sum_iv,
            "theta": np.arctan2(g["s_iv"].sum().values, g["c_iv"].sum().values),
            "f_al": g["f_al"].first().values,
            "w": g["w_iv"].sum().values / sum_iv,
            "err": 1.0 / np.sqrt(sum_iv),
            "transit_id": g["iv"].count().index.values,
            "n_ccd": g["iv"].count().values,
        }
    )


def grid_search(dt, max_period, top_k=5):
    """Vectorized QR-projected grid search over transit normal points; returns top_k distinct starts."""
    t, theta, f_al, w, err = dt.t.values, dt.theta.values, dt.f_al.values, dt.w.values, dt.err.values
    s, c = np.sin(theta), np.cos(theta)
    s_mat = np.column_stack([s, c, f_al, t * s, t * c]) / err[:, None]
    y = w / err
    q_mat, _ = np.linalg.qr(s_mat, mode="reduced")
    y_perp = y - q_mat @ (q_mat.T @ y)
    base_chi2 = float(y_perp @ y_perp)
    c_w, s_w = c / err, s / err
    t_days = t * 365.25

    periods = np.geomspace(30.0, max_period, 400)
    eccs = np.linspace(0.0, 0.95, 20)
    phases = np.linspace(0.0, 1.0, 24, endpoint=False)

    # Precompute (X, Y) lookup tables on a 1024-bin phase grid for all 20 eccentricities.
    n_bins = 1024
    u_grid = np.linspace(0.0, 1.0, n_bins + 1)
    x_tab, y_tab = kepler_xy(u_grid[None, :], 1.0, eccs[:, None], 0.0)  # (20, n_bins + 1)
    n_ecc, n_ph = len(eccs), len(phases)
    diag_idx = np.arange(4)

    best_per_period = []
    for period in periods:
        u = ((t_days[None, :] / period - phases[:, None]) % 1.0) * n_bins  # (24, N)
        idx = u.astype(np.intp)
        frac = (u - idx)[None, :, :]  # (1, 24, N)
        x = x_tab[:, idx] + frac * (x_tab[:, idx + 1] - x_tab[:, idx])
        yk = y_tab[:, idx] + frac * (y_tab[:, idx + 1] - y_tab[:, idx])
        x = x.reshape(n_ecc * n_ph, -1)
        yk = yk.reshape(n_ecc * n_ph, -1)

        a_mat = np.stack([x * c_w, x * s_w, yk * c_w, yk * s_w], axis=-1)  # (480, N, 4)
        qt_a = q_mat.T @ a_mat  # (480, 5, 4)
        a_t = a_mat.swapaxes(-1, -2)
        ata = a_t @ a_mat - qt_a.swapaxes(-1, -2) @ qt_a
        ata[:, diag_idx, diag_idx] += 1e-12
        aty = a_t @ y_perp  # (480, 4)
        beta = np.linalg.solve(ata, aty[..., None])[..., 0]
        gain = np.sum(aty * beta, axis=-1)

        best_idx = int(np.argmax(gain))
        e_i, p_i = divmod(best_idx, n_ph)
        best_per_period.append(
            (base_chi2 - float(gain[best_idx]), float(period), float(eccs[e_i]), float(phases[p_i] * period))
        )

    best_per_period.sort(key=lambda row: row[0])
    chosen = []
    for cand in best_per_period:
        if all(abs(np.log(cand[1] / prev[1])) > 0.15 for prev in chosen):
            chosen.append(cand)
            if len(chosen) >= top_k:
                break
    return [c[1:] for c in chosen]


def make_varpro(base, sin_th, cos_th, t_days, w, err, jitter):
    """Variable-projection residual and exact Golub-Pereyra Jacobian, with single-star columns projected out."""
    sigma = np.hypot(err, jitter)
    q_mat, _ = np.linalg.qr(base / sigma[:, None], mode="reduced")
    y = w / sigma
    y_perp = y - q_mat @ (q_mat.T @ y)
    c_w, s_w = cos_th / sigma, sin_th / sigma

    def project(x, yk):
        a_mat = np.column_stack([x * c_w, x * s_w, yk * c_w, yk * s_w])
        return a_mat - q_mat @ (q_mat.T @ a_mat)

    def residuals(p):
        x, yk = kepler_xy(t_days, *p)
        a_perp = project(x, yk)
        u, sv, _ = np.linalg.svd(a_perp, full_matrices=False)
        keep = sv > 1e-12 * sv[0]
        u_k = u[:, keep]
        return y_perp - u_k @ (u_k.T @ y_perp)

    def jacobian(p):
        x, yk, (dx_dp, dy_dp), (dx_de, dy_de), (dx_dt, dy_dt) = kepler_xy_derivs(t_days, *p)
        a_perp = project(x, yk)
        u, sv, vt = np.linalg.svd(a_perp, full_matrices=False)
        keep = sv > 1e-12 * sv[0]
        u_k = u[:, keep]
        s_inv = np.where(keep, 1.0 / sv, 0.0)
        uty = u.T @ y_perp
        beta = vt.T @ (s_inv * uty)
        r = y_perp - u_k @ (u_k.T @ y_perp)

        jac = np.empty((len(t_days), 3))
        for k, (dx, dy) in enumerate(((dx_dp, dy_dp), (dx_de, dy_de), (dx_dt, dy_dt))):
            da_perp = project(dx, dy)
            v = da_perp @ beta
            term1 = v - u_k @ (u_k.T @ v)
            term2 = u @ (s_inv * (vt @ (da_perp.T @ r)))
            jac[:, k] = -(term1 + term2)
        return jac

    return residuals, jacobian


def full_jacobian(base, sin_th, cos_th, t_days, sigma, full):
    """Exact analytic Jacobian of weighted residuals w.r.t. all 12 parameters."""
    period, ecc, t_peri = full[:3]
    a, b, f, g = full[8:12]
    x, y, (dx_dp, dy_dp), (dx_de, dy_de), (dx_dt, dy_dt) = kepler_xy_derivs(t_days, period, ecc, t_peri)

    # d(model)/d(X) and d(model)/d(Y)
    dm_dx = a * cos_th + b * sin_th
    dm_dy = f * cos_th + g * sin_th

    jac = np.empty((len(t_days), 12))
    jac[:, 0] = -(dm_dx * dx_dp + dm_dy * dy_dp) / sigma
    jac[:, 1] = -(dm_dx * dx_de + dm_dy * dy_de) / sigma
    jac[:, 2] = -(dm_dx * dx_dt + dm_dy * dy_dt) / sigma
    jac[:, 3:8] = -base / sigma[:, None]
    jac[:, 8] = -(x * cos_th) / sigma
    jac[:, 9] = -(x * sin_th) / sigma
    jac[:, 10] = -(y * cos_th) / sigma
    jac[:, 11] = -(y * sin_th) / sigma
    return jac


def solve_jitter(resid_raw, err, dof):
    """Find jitter >= 0 that sets reduced chi2 to 1."""
    if float(np.sum((resid_raw / err) ** 2)) <= dof:
        return 0.0
    hi = float(np.sqrt(np.mean(resid_raw**2)))
    while float(np.sum(resid_raw**2 / (err**2 + hi**2))) > dof:
        hi *= 2.0
    return float(brentq(lambda j: float(np.sum(resid_raw**2 / (err**2 + j**2))) - dof, 0.0, hi))


def campbell(a, b, f, g):
    """Thiele-Innes constants to (a0 mas, inclination deg, omega deg, Omega deg), Omega in [0, 180)."""
    u = (a * a + b * b + f * f + g * g) / 2
    v = a * g - b * f
    a0 = np.sqrt(u + np.sqrt(np.maximum(0.0, (u + v) * (u - v))))
    w_plus_o = np.arctan2(b - f, a + g)
    w_minus_o = np.arctan2(-b - f, a - g)
    omega, node = (w_plus_o + w_minus_o) / 2, (w_plus_o - w_minus_o) / 2
    flip = (node % (2 * np.pi)) >= np.pi
    node, omega = (node + np.pi * flip) % (2 * np.pi), (omega + np.pi * flip) % (2 * np.pi)
    inc = np.arccos(np.clip(v / a0**2, -1, 1))
    return a0, np.degrees(inc), np.degrees(omega), np.degrees(node)


def align_omega_node(omega, node, ref_node):
    """Shift (omega, node) by 180 deg together when node crosses the 0/180 astrometric branch cut."""
    flip = np.abs(circ_diff(node, ref_node, 360.0)) > 90.0
    return (omega + 180.0 * flip) % 360.0, (node + 180.0 * flip) % 360.0


def thiele_innes(a0, inc, omega, node):
    i, w, o = np.radians([inc, omega, node])
    return (
        a0 * (np.cos(w) * np.cos(o) - np.sin(w) * np.sin(o) * np.cos(i)),
        a0 * (np.cos(w) * np.sin(o) + np.sin(w) * np.cos(o) * np.cos(i)),
        a0 * (-np.sin(w) * np.cos(o) - np.cos(w) * np.sin(o) * np.cos(i)),
        a0 * (-np.sin(w) * np.sin(o) + np.cos(w) * np.cos(o) * np.cos(i)),
    )


def astrometric_mass_function(a0_mas, plx_mas, period_days):
    """Astrometric mass function f_M = (a0 / plx)^3 / (P / yr)^2 in solar masses."""
    return (a0_mas / plx_mas) ** 3 / (period_days / 365.25) ** 2


def fit(d, max_period, clip_sigma=3.0):
    dt = transit_normal_points(d, clip_sigma=clip_sigma)
    n_ccd_kept = int(dt["n_ccd"].sum())
    w = dt.w.values
    err = dt.err.values
    sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
    t_days = dt.t.values * 365.25
    base = single_star_columns(dt)

    coef0, resid0 = linear_fit(base, w, err, 0.0)
    chi2_single = float(resid0 @ resid0)
    tuwe_single = np.sqrt(chi2_single / (len(dt) - 5))
    print(
        f"single-star fit: {len(dt)} transits ({n_ccd_kept}/{len(d)} CCDs), "
        f"residual RMS {np.std(w - base @ coef0):.3f} mas, TUWE {tuwe_single:.2f}"
    )

    def make_design(p):
        return design(dt, *p, base=base, sin_th=sin_th, cos_th=cos_th, t_days=t_days)

    bounds = ([20.0, 0.0, -np.inf], [max_period * 3.0, 0.98, np.inf])
    starts = grid_search(dt, max_period, top_k=5)

    # Multi-start refinement on transit normal points so period aliases do not trap the solver.
    resid_fn, jac_fn = make_varpro(base, sin_th, cos_th, t_days, w, err, 0.0)
    sol = None
    for cand in starts:
        trial = least_squares(resid_fn, cand, jac=jac_fn, bounds=bounds, x_scale=[cand[0], 0.1, cand[0]])
        if sol is None or trial.cost < sol.cost:
            sol = trial

    dof = len(dt) - 12
    chi2_orbit_formal = float(sol.fun @ sol.fun)
    tuwe_orbit = np.sqrt(chi2_orbit_formal / dof)
    dbic = (chi2_single - chi2_orbit_formal) - 7.0 * np.log(len(dt))

    jitter = 0.0
    for _ in range(6):
        mat = make_design(sol.x)
        coef, _ = linear_fit(mat, w, err, jitter)
        new_jitter = solve_jitter(w - mat @ coef, err, dof)
        if abs(new_jitter - jitter) < 1e-5:
            jitter = new_jitter
            break
        jitter = new_jitter
        resid_fn, jac_fn = make_varpro(base, sin_th, cos_th, t_days, w, err, jitter)
        sol = least_squares(resid_fn, sol.x, jac=jac_fn, bounds=bounds, x_scale=[sol.x[0], 0.1, sol.x[0]])

    # Exact 12x12 covariance via SVD of the analytic Jacobian.
    mat = make_design(sol.x)
    coef, _ = linear_fit(mat, w, err, jitter)
    full = np.concatenate([sol.x, coef])
    sigma = np.hypot(err, jitter)
    jac = full_jacobian(base, sin_th, cos_th, t_days, sigma, full)
    _, sv, vt = np.linalg.svd(jac, full_matrices=False)
    cov = (vt.T / (sv**2)) @ vt

    draws = np.random.default_rng(0).multivariate_normal(full, cov, 20000)
    draws = draws[(draws[:, 1] >= 0) & (draws[:, 1] < 1)]
    if len(draws) < 100:
        raise RuntimeError("too few valid eccentricity draws; covariance may be ill-conditioned")
    best = campbell(*full[8:12])
    a0, inc, omega, node = campbell(*draws[:, 8:12].T)
    omega, node = align_omega_node(omega, node, best[3])
    period = full[0]
    a0_err = float(np.std(a0))
    valid_plx = draws[:, 5] > 0
    fm_best = float(astrometric_mass_function(best[0], full[5], period))
    fm_err = float(np.std(astrometric_mass_function(a0[valid_plx], draws[valid_plx, 5], draws[valid_plx, 0])))

    result = {
        "period": (full[0], np.std(draws[:, 0])),
        "eccentricity": (full[1], np.std(draws[:, 1])),
        "t_periastron": (full[2] % period, np.std(draws[:, 2])),
        "semi_major_axis": (best[0], a0_err),
        "inclination": (best[1], np.std(inc)),
        "arg_periastron": (best[2], circ_std(omega)),
        "pos_ascending_node": (best[3], circ_std(node, 180)),
        "parallax": (full[5], np.sqrt(cov[5, 5])),
        "pmra": (full[6], np.sqrt(cov[6, 6])),
        "pmdec": (full[7], np.sqrt(cov[7, 7])),
        "mass_function": (fm_best, fm_err),
    }
    resid = w - mat @ coef
    print(
        f"orbit fit: {len(dt)} transits, residual RMS {np.std(resid):.3f} mas, "
        f"transit jitter {jitter:.3f} mas"
    )
    print(
        f"diagnostics: a0/err {best[0] / a0_err:.1f}, TUWE {tuwe_single:.2f} -> {tuwe_orbit:.2f}, "
        f"dBIC {dbic:.1f}, f_M {fm_best:.4g} +- {fm_err:.2g} M_sun"
    )
    return result


def circ_std(deg, period=360):
    ang = np.radians(deg) * 360 / period
    resultant = np.clip(np.hypot(np.mean(np.sin(ang)), np.mean(np.cos(ang))), 1e-15, 1.0)
    return np.degrees(np.sqrt(-2 * np.log(resultant))) * period / 360


def published(source_id, table, where=""):
    cols = ",".join(f"{c},{c}_error" for c in ELEMENTS)
    query = f"SELECT {cols} FROM gaiadr4.{table} WHERE source_id={source_id} {where}".strip()
    url = f"{TAP}?{urlencode({'REQUEST': 'doQuery', 'LANG': 'ADQL', 'FORMAT': 'csv', 'QUERY': query})}"
    with urlopen(url, timeout=30) as resp:
        return pd.read_csv(resp).iloc[0]


def published_orbit_residual(d, pub, clip_sigma=3.0):
    """Hold the published orbit fixed, fit only the five single-star parameters on transit normal points."""
    dt = transit_normal_points(d, clip_sigma=clip_sigma)
    a, b, f, g = thiele_innes(pub.semi_major_axis, pub.inclination, pub.arg_periastron, pub.pos_ascending_node)
    x, y = kepler_xy(dt.t.values * 365.25, pub.period, pub.eccentricity, pub.t_periastron)
    s, c = np.sin(dt.theta.values), np.cos(dt.theta.values)
    w_shifted = dt.w.values - (b * x + g * y) * s - (a * x + f * y) * c
    base = single_star_columns(dt)
    coef, _ = linear_fit(base, w_shifted, dt.err.values, 0.0)
    return np.std(w_shifted - base @ coef)


def circ_diff(a, b, period):
    return (a - b + period / 2) % period - period / 2


def main(name, source_id, table, where, max_period):
    print(f"\n=== {name} (Gaia DR4 {source_id}), reference: gaiadr4.{table} ===")
    d = load(source_id)
    pub = published(source_id, table, where)
    ours = fit(d, max_period)
    print(f"published orbit held fixed: residual RMS {published_orbit_residual(d, pub):.3f} mas")
    print(f"{'element':20s} {'ours':>12s} {'+-':>9s} {'published':>12s} {'+-':>9s} {'diff/sigma':>10s}")
    aligned_omega, _ = align_omega_node(
        ours["arg_periastron"][0], ours["pos_ascending_node"][0], pub["pos_ascending_node"]
    )
    wrap = {"arg_periastron": 360, "pos_ascending_node": 180, "t_periastron": ours["period"][0]}
    worst = 0.0
    for key in ELEMENTS:
        val, err = ours[key]
        ref, ref_err = pub[key], pub[f"{key}_error"]
        cmp_val = aligned_omega if key == "arg_periastron" else val
        diff = circ_diff(cmp_val, ref, wrap[key]) if key in wrap else cmp_val - ref
        pull = diff / np.hypot(err, ref_err)
        worst = max(worst, abs(pull))
        print(f"{key:20s} {val:12.4f} {err:9.4f} {ref:12.4f} {ref_err:9.4f} {pull:10.2f}")
    print(f"largest difference: {worst:.2f} sigma")
    return worst


TARGETS = {
    "gaia4": ("Gaia-4", 1457486023639239296, "nss_two_body_orbit", "AND solution_type='Orbital'", 2500),
    "bh3": ("Gaia BH3 (Gaia-only)", 4318465066420528000, "nss_two_body_orbit", "", 6000),
    "bh3-combined": ("Gaia BH3 (Gaia+ground RV)", 4318465066420528000, "bh_two_body_orbit", "", 6000),
}
DEFAULT_TARGETS = ("gaia4", "bh3")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fit Keplerian orbits to Gaia DR4 epoch astrometry.")
    parser.add_argument(
        "targets", nargs="*", choices=list(TARGETS), help="Targets to fit (default: gaia4, bh3)"
    )
    args = parser.parse_args()
    for key in args.targets or DEFAULT_TARGETS:
        main(*TARGETS[key])
