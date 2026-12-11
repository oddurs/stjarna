"""Astrometric 12-parameter Keplerian and 14-parameter orbit+acceleration solvers."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy.optimize import brentq, least_squares, minimize_scalar

from starnoodle.solvers.kepler import (
    DAYS_PER_YEAR,
    ELEMENTS,
    _campbell_jacobian,
    align_omega_node,
    astrometric_mass_function,
    circ_diff,
    companion_mass,
    kepler_xy,
    kepler_xy_derivs,
    thiele_innes,
)


@dataclass(frozen=True)
class OrbitResult:
    """Fitted Keplerian orbit elements, uncertainties, and astrometric diagnostics."""

    period: float
    period_error: float
    eccentricity: float
    eccentricity_error: float
    t_periastron: float
    t_periastron_error: float
    semi_major_axis: float
    semi_major_axis_error: float
    inclination: float
    inclination_error: float
    arg_periastron: float
    arg_periastron_error: float
    pos_ascending_node: float
    pos_ascending_node_error: float
    parallax: float
    parallax_error: float
    pmra: float
    pmra_error: float
    pmdec: float
    pmdec_error: float
    mass_function: float
    mass_function_error: float
    jitter: float
    rms_mas: float
    single_star_rms_mas: float
    n_transits: int
    n_ccd_kept: int
    n_ccd_total: int
    tuwe_single: float
    tuwe_orbit: float
    dbic: float
    dbic_vs_single: float
    dbic_vs_accel: float
    dbic_vs_jerk: float
    max_phase_gap: float
    n_cycles: float
    significance: float
    alias_dbic: float = float("inf")

    def element(self, name: str) -> tuple[float, float]:
        """Return (value, error) for any fitted element or 'mass_function'."""
        return (float(getattr(self, name)), float(getattr(self, f"{name}_error")))

    def elements_dict(self) -> dict[str, tuple[float, float]]:
        """Return a mapping of element name to (value, error) for all elements and mass_function."""
        return {name: self.element(name) for name in (*ELEMENTS, "mass_function")}

    def companion_mass(self, m1: float, m1_err: float = 0.0) -> tuple[float, float]:
        """Solve companion mass M2 (M_sun) and uncertainty given host mass M1 (M_sun)."""
        return companion_mass(
            self.mass_function,
            m1,
            f_m_err=self.mass_function_error,
            m1_err=m1_err,
        )

    def to_dict(self) -> dict[str, float | int]:
        """Return all fields as a flat dictionary."""
        return asdict(self)


@dataclass(frozen=True)
class OrbitWithAccelResult(OrbitResult):
    """14-parameter inner Keplerian orbit plus outer constant acceleration (hierarchical triple model)."""

    accel_ra: float = 0.0
    accel_ra_error: float = 0.0
    accel_dec: float = 0.0
    accel_dec_error: float = 0.0
    accel_mag: float = 0.0
    dbic_vs_orbit12: float = 0.0


def single_star_columns(df: pd.DataFrame) -> np.ndarray:
    """5-parameter single-star astrometric design columns: (da, dd, plx, pma, pmd)."""
    s, c = np.sin(df.theta.values), np.cos(df.theta.values)
    t = df.t.values
    return np.column_stack([s, c, df.f_al.values, t * s, t * c])


def acceleration_columns(df: pd.DataFrame, *, base: np.ndarray | None = None) -> np.ndarray:
    """7-parameter constant-acceleration design columns: single-star + (0.5*t^2*sin, 0.5*t^2*cos)."""
    if base is None:
        base = single_star_columns(df)
    s, c = np.sin(df.theta.values), np.cos(df.theta.values)
    t2 = 0.5 * (df.t.values**2)
    return np.column_stack([base, t2 * s, t2 * c])


def jerk_columns(df: pd.DataFrame, *, accel: np.ndarray | None = None) -> np.ndarray:
    """9-parameter constant-jerk design columns: acceleration + (t^3/6*sin, t^3/6*cos)."""
    if accel is None:
        accel = acceleration_columns(df)
    s, c = np.sin(df.theta.values), np.cos(df.theta.values)
    t3 = (df.t.values**3) / 6.0
    return np.column_stack([accel, t3 * s, t3 * c])


def design(
    df: pd.DataFrame,
    period: float,
    ecc: float,
    t_peri: float,
    *,
    base: np.ndarray | None = None,
    sin_th: np.ndarray | None = None,
    cos_th: np.ndarray | None = None,
    t_days: np.ndarray | None = None,
) -> np.ndarray:
    """Linear design matrix: single-star (or acceleration) columns plus Thiele-Innes (A, B, F, G)."""
    if sin_th is None:
        sin_th = np.sin(df.theta.values)
    if cos_th is None:
        cos_th = np.cos(df.theta.values)
    if base is None:
        base = single_star_columns(df)
    if t_days is None:
        t_days = df.t.values * DAYS_PER_YEAR
    x, y = kepler_xy(t_days, period, ecc, t_peri)
    return np.column_stack([base, x * cos_th, x * sin_th, y * cos_th, y * sin_th])


def linear_fit(matrix: np.ndarray, w: np.ndarray, err: np.ndarray, jitter: float) -> tuple[np.ndarray, np.ndarray]:
    """Weighted linear least-squares solve with excess noise jitter added in quadrature."""
    sigma = np.hypot(err, jitter)
    coef, *_ = np.linalg.lstsq(matrix / sigma[:, None], w / sigma, rcond=None)
    resid = (w - matrix @ coef) / sigma
    return coef, resid


def transit_normal_points(df: pd.DataFrame, clip_sigma: float | None = 3.0) -> pd.DataFrame:
    """Clip within-transit CCD glitches and collapse each transit to an inverse-variance normal point."""
    if clip_sigma is not None and len(df) > 0:
        med = df.groupby("transit_id")["w"].transform("median").values
        inlier = np.abs(df.w.values - med) <= clip_sigma * df.err.values
        kept_per_tr = pd.Series(inlier, index=df.index).groupby(df["transit_id"]).transform("sum").values
        df = df.loc[inlier | (kept_per_tr < 2)]

    iv = 1.0 / (df.err.values**2)
    tmp = pd.DataFrame(
        {
            "transit_id": df.transit_id.values,
            "iv": iv,
            "t_iv": df.t.values * iv,
            "s_iv": np.sin(df.theta.values) * iv,
            "c_iv": np.cos(df.theta.values) * iv,
            "f_al": df.f_al.values,
            "w_iv": df.w.values * iv,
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


def _period_grid(baseline_days: float, min_period: float, max_period: float) -> np.ndarray:
    """Build a period grid oversampled in frequency at short periods and geometric at long periods."""
    split_period = min(max_period, max(min_period, baseline_days / 4.0))
    grids = []
    if min_period < split_period:
        f_hi = 1.0 / min_period
        f_lo = 1.0 / split_period
        df = 1.0 / (4.0 * max(baseline_days, 1.0))
        n_freq = max(64, int(np.ceil((f_hi - f_lo) / df)) + 1)
        freqs = np.linspace(f_lo, f_hi, n_freq)
        grids.append(1.0 / freqs[::-1])
    if split_period < max_period:
        grids.append(np.geomspace(split_period, max_period, 120))
    if not grids:
        return np.array([min_period], dtype=float)
    return np.unique(np.concatenate(grids))


def grid_search(
    dt: pd.DataFrame,
    max_period: float,
    *,
    min_period: float = 10.0,
    top_k: int = 6,
    base: np.ndarray | None = None,
) -> list[tuple[float, float, float]]:
    """Vectorized QR-projected grid search over transit normal points; returns top_k distinct starts."""
    t, theta, w, err = dt.t.values, dt.theta.values, dt.w.values, dt.err.values
    s, c = np.sin(theta), np.cos(theta)
    s_base = single_star_columns(dt) if base is None else base
    s_mat = s_base / err[:, None]
    y = w / err
    q_mat, _ = np.linalg.qr(s_mat, mode="reduced")
    y_perp = y - q_mat @ (q_mat.T @ y)
    base_chi2 = float(y_perp @ y_perp)
    c_w, s_w = c / err, s / err
    t_days = t * DAYS_PER_YEAR
    baseline_days = float(t_days.max() - t_days.min())

    periods = _period_grid(baseline_days, min_period, max_period)
    eccs = np.array([0.0, 0.08, 0.18, 0.28, 0.38, 0.48, 0.58, 0.68, 0.76, 0.83, 0.89, 0.93, 0.96, 0.98])
    phases = np.linspace(0.0, 1.0, 32, endpoint=False)

    n_bins = 2048
    u_grid = np.linspace(0.0, 1.0, n_bins + 1)
    x_tab, y_tab = kepler_xy(u_grid[None, :], 1.0, eccs[:, None], 0.0)
    n_ecc, n_ph = len(eccs), len(phases)
    diag_idx = np.arange(4)

    best_per_period = []
    for period in periods:
        u = ((t_days[None, :] / period - phases[:, None]) % 1.0) * n_bins
        idx = u.astype(np.intp)
        frac = (u - idx)[None, :, :]
        x = x_tab[:, idx] + frac * (x_tab[:, idx + 1] - x_tab[:, idx])
        yk = y_tab[:, idx] + frac * (y_tab[:, idx + 1] - y_tab[:, idx])
        x = x.reshape(n_ecc * n_ph, -1)
        yk = yk.reshape(n_ecc * n_ph, -1)

        a_mat = np.stack([x * c_w, x * s_w, yk * c_w, yk * s_w], axis=-1)
        qt_a = q_mat.T @ a_mat
        a_t = a_mat.swapaxes(-1, -2)
        ata = a_t @ a_mat - qt_a.swapaxes(-1, -2) @ qt_a
        ata[:, diag_idx, diag_idx] += 1e-12
        aty = a_t @ y_perp
        beta = np.linalg.solve(ata, aty[..., None])[..., 0]
        gain = np.sum(aty * beta, axis=-1)

        best_idx = int(np.argmax(gain))
        e_i, p_i = divmod(best_idx, n_ph)
        best_per_period.append(
            (base_chi2 - float(gain[best_idx]), float(period), float(eccs[e_i]), float(phases[p_i] * period))
        )

    best_per_period.sort(key=lambda row: row[0])
    chosen: list[tuple[float, float, float, float]] = []
    for cand in best_per_period:
        p_cand = cand[1]
        is_distinct = all(
            (abs(1.0 / p_cand - 1.0 / prev[1]) * baseline_days > 0.5) or (abs(np.log(p_cand / prev[1])) > 0.15)
            for prev in chosen
        )
        if is_distinct:
            chosen.append(cand)
            if len(chosen) >= top_k:
                break
    return [(c[1], c[2], c[3]) for c in chosen]


def make_varpro(
    base: np.ndarray,
    sin_th: np.ndarray,
    cos_th: np.ndarray,
    t_days: np.ndarray,
    w: np.ndarray,
    err: np.ndarray,
    jitter: float,
):
    """Variable-projection residual and exact Golub-Pereyra Jacobian, with base columns projected out."""
    sigma = np.hypot(err, jitter)
    q_mat, _ = np.linalg.qr(base / sigma[:, None], mode="reduced")
    y = w / sigma
    y_perp = y - q_mat @ (q_mat.T @ y)
    c_w, s_w = cos_th / sigma, sin_th / sigma

    def project(x: np.ndarray, yk: np.ndarray) -> np.ndarray:
        a_mat = np.column_stack([x * c_w, x * s_w, yk * c_w, yk * s_w])
        return a_mat - q_mat @ (q_mat.T @ a_mat)

    def residuals(p: np.ndarray) -> np.ndarray:
        x, yk = kepler_xy(t_days, float(p[0]), float(p[1]), float(p[2]))
        a_perp = project(x, yk)
        u, sv, _ = np.linalg.svd(a_perp, full_matrices=False)
        keep = sv > 1e-12 * sv[0]
        u_k = u[:, keep]
        return y_perp - u_k @ (u_k.T @ y_perp)

    def jacobian(p: np.ndarray) -> np.ndarray:
        x, yk, (dx_dp, dy_dp), (dx_de, dy_de), (dx_dt, dy_dt) = kepler_xy_derivs(
            t_days, float(p[0]), float(p[1]), float(p[2])
        )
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


def full_jacobian(
    base: np.ndarray,
    sin_th: np.ndarray,
    cos_th: np.ndarray,
    t_days: np.ndarray,
    sigma: np.ndarray,
    full: np.ndarray,
) -> np.ndarray:
    """Exact analytic Jacobian of weighted residuals w.r.t. all (3 + n_base + 4) parameters."""
    n_base = base.shape[1]
    period, ecc, t_peri = float(full[0]), float(full[1]), float(full[2])
    a, b, f, g = full[3 + n_base : 7 + n_base]
    x, y, (dx_dp, dy_dp), (dx_de, dy_de), (dx_dt, dy_dt) = kepler_xy_derivs(t_days, period, ecc, t_peri)

    dm_dx = a * cos_th + b * sin_th
    dm_dy = f * cos_th + g * sin_th

    jac = np.empty((len(t_days), 7 + n_base))
    jac[:, 0] = -(dm_dx * dx_dp + dm_dy * dy_dp) / sigma
    jac[:, 1] = -(dm_dx * dx_de + dm_dy * dy_de) / sigma
    jac[:, 2] = -(dm_dx * dx_dt + dm_dy * dy_dt) / sigma
    jac[:, 3 : 3 + n_base] = -base / sigma[:, None]
    jac[:, 3 + n_base] = -(x * cos_th) / sigma
    jac[:, 4 + n_base] = -(x * sin_th) / sigma
    jac[:, 5 + n_base] = -(y * cos_th) / sigma
    jac[:, 6 + n_base] = -(y * sin_th) / sigma
    return jac


def _profile_neg2ll(matrix: np.ndarray, w: np.ndarray, err: np.ndarray) -> float:
    """Minimize -2 ln L(jitter) = sum(ln(err^2 + j^2) + r^2 / (err^2 + j^2)) over jitter >= 0."""
    coef0, _ = linear_fit(matrix, w, err, 0.0)
    r0 = w - matrix @ coef0
    hi = max(10.0 * float(np.std(r0)), 1.0)

    def obj(jitter: float) -> float:
        coef, _ = linear_fit(matrix, w, err, jitter)
        resid = w - matrix @ coef
        var = err**2 + jitter**2
        return float(np.sum(np.log(var) + (resid**2) / var))

    res = minimize_scalar(obj, bounds=(0.0, hi), method="bounded", options={"xatol": 1e-6})
    return float(min(obj(0.0), float(res.fun)))


def solve_jitter(resid_raw: np.ndarray, err: np.ndarray, dof: int) -> float:
    """Find excess noise jitter >= 0 that sets reduced chi2 to 1."""
    if dof <= 0 or float(np.sum((resid_raw / err) ** 2)) <= dof:
        return 0.0
    hi = float(np.sqrt(np.mean(resid_raw**2)))
    if hi == 0.0:
        return 0.0
    while float(np.sum(resid_raw**2 / (err**2 + hi**2))) > dof:
        hi *= 2.0
    return float(brentq(lambda j: float(np.sum(resid_raw**2 / (err**2 + j**2))) - dof, 0.0, hi))


def _refine_with_jitter(
    dt: pd.DataFrame,
    base: np.ndarray,
    sin_th: np.ndarray,
    cos_th: np.ndarray,
    t_days: np.ndarray,
    w: np.ndarray,
    err: np.ndarray,
    p_init: np.ndarray,
    bounds: tuple[list[float], list[float]],
) -> tuple[np.ndarray, np.ndarray, float, np.ndarray]:
    """Iteratively refine nonlinear parameters and excess transit jitter."""
    n_params = 7 + base.shape[1]
    dof = len(dt) - n_params
    p = p_init.copy()
    jitter = 0.0
    for _ in range(6):
        mat = design(dt, float(p[0]), float(p[1]), float(p[2]), base=base, sin_th=sin_th, cos_th=cos_th, t_days=t_days)
        coef, _ = linear_fit(mat, w, err, jitter)
        new_jitter = solve_jitter(w - mat @ coef, err, dof)
        if abs(new_jitter - jitter) < 1e-5:
            jitter = new_jitter
            break
        jitter = new_jitter
        resid_fn, jac_fn = make_varpro(base, sin_th, cos_th, t_days, w, err, jitter)
        sol = least_squares(resid_fn, p, jac=jac_fn, bounds=bounds, x_scale=[p[0], 0.1, p[0]])
        p = sol.x
    mat = design(dt, float(p[0]), float(p[1]), float(p[2]), base=base, sin_th=sin_th, cos_th=cos_th, t_days=t_days)
    coef, _ = linear_fit(mat, w, err, jitter)
    return p, coef, jitter, mat


def _compute_alias_dbic(
    trials: list[np.ndarray],
    best_p: np.ndarray,
    dt: pd.DataFrame,
    base: np.ndarray,
    sin_th: np.ndarray,
    cos_th: np.ndarray,
    t_days: np.ndarray,
    w: np.ndarray,
    err: np.ndarray,
) -> float:
    """Profile-likelihood -2 ln L margin between best solution and best distinct period alias."""
    baseline = float(t_days.max() - t_days.min())
    p_best = float(best_p[0])
    mat_best = design(
        dt, p_best, float(best_p[1]), float(best_p[2]), base=base, sin_th=sin_th, cos_th=cos_th, t_days=t_days
    )
    ll_best = _profile_neg2ll(mat_best, w, err)
    best_alt = float("inf")
    for cand in trials:
        p_alt = float(cand[0])
        if abs(1.0 / p_alt - 1.0 / p_best) * baseline <= 0.5:
            continue
        mat_alt = design(
            dt, p_alt, float(cand[1]), float(cand[2]), base=base, sin_th=sin_th, cos_th=cos_th, t_days=t_days
        )
        ll_alt = _profile_neg2ll(mat_alt, w, err)
        if ll_alt < best_alt:
            best_alt = ll_alt
    if not np.isfinite(best_alt):
        return float("inf")
    return float(max(0.0, best_alt - ll_best))


def fit_orbit(
    df: pd.DataFrame,
    *,
    max_period: float | None = None,
    min_period: float = 10.0,
    clip_sigma: float | None = 3.0,
    transit_clip_sigma: float | None = 3.0,
    top_k: int = 6,
) -> OrbitResult:
    """Fit a 12-parameter Keplerian orbit to Gaia DR4 epoch astrometry."""
    dt = transit_normal_points(df, clip_sigma=clip_sigma)
    if len(dt) <= 12:
        raise ValueError(f"need more than 12 transits to fit an orbit, got {len(dt)}")

    n_ccd_total = len(df)
    w = dt.w.values
    err = dt.err.values
    sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
    t_days = dt.t.values * DAYS_PER_YEAR
    base = single_star_columns(dt)

    baseline_days = float(t_days.max() - t_days.min())
    if max_period is None:
        max_period = max(3.0 * baseline_days, 1000.0)

    bounds = ([0.8 * min_period, 0.0, -np.inf], [max_period * 3.0, 0.99, np.inf])
    starts = grid_search(dt, max_period, min_period=min_period, top_k=top_k)

    resid_fn, jac_fn = make_varpro(base, sin_th, cos_th, t_days, w, err, 0.0)
    sol = None
    trial_params: list[np.ndarray] = []
    for cand in starts:
        trial = least_squares(resid_fn, cand, jac=jac_fn, bounds=bounds, x_scale=[cand[0], 0.1, cand[0]])
        trial_params.append(trial.x.copy())
        if sol is None or trial.cost < sol.cost:
            sol = trial

    assert sol is not None
    p, coef, jitter, mat = _refine_with_jitter(dt, base, sin_th, cos_th, t_days, w, err, sol.x, bounds)

    if transit_clip_sigma is not None:
        for _ in range(5):
            sigma = np.hypot(err, jitter)
            resid = w - mat @ coef
            inlier = np.abs(resid) <= transit_clip_sigma * sigma
            if bool(np.all(inlier)) or int(np.sum(inlier)) <= 12:
                break
            dt = dt.loc[inlier].reset_index(drop=True)
            w = dt.w.values
            err = dt.err.values
            sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
            t_days = dt.t.values * DAYS_PER_YEAR
            base = single_star_columns(dt)
            resid_fn, jac_fn = make_varpro(base, sin_th, cos_th, t_days, w, err, jitter)
            sol = least_squares(resid_fn, p, jac=jac_fn, bounds=bounds, x_scale=[p[0], 0.1, p[0]])
            p, coef, jitter, mat = _refine_with_jitter(dt, base, sin_th, cos_th, t_days, w, err, sol.x, bounds)

    n_transits = len(dt)
    n_ccd_kept = int(dt["n_ccd"].sum())
    dof = n_transits - 12

    coef0, resid0 = linear_fit(base, w, err, 0.0)
    chi2_single = float(resid0 @ resid0)
    tuwe_single = float(np.sqrt(chi2_single / (n_transits - 5)))
    single_star_rms_mas = float(np.std(w - base @ coef0))

    accel_mat = acceleration_columns(dt, base=base)
    jerk_mat = jerk_columns(dt, accel=accel_mat)

    _, resid_formal = linear_fit(mat, w, err, 0.0)
    chi2_orbit_formal = float(resid_formal @ resid_formal)
    tuwe_orbit = float(np.sqrt(chi2_orbit_formal / dof))
    log_n = float(np.log(n_transits))
    dbic = float((chi2_single - chi2_orbit_formal) - 7.0 * log_n)

    neg2ll_single = _profile_neg2ll(base, w, err)
    neg2ll_accel = _profile_neg2ll(accel_mat, w, err)
    neg2ll_jerk = _profile_neg2ll(jerk_mat, w, err)
    neg2ll_orbit = _profile_neg2ll(mat, w, err)
    dbic_vs_single = float((neg2ll_single - neg2ll_orbit) - 7.0 * log_n)
    dbic_vs_accel = float((neg2ll_accel - neg2ll_orbit) - 5.0 * log_n)
    dbic_vs_jerk = float((neg2ll_jerk - neg2ll_orbit) - 3.0 * log_n)
    alias_dbic = _compute_alias_dbic(trial_params, p, dt, base, sin_th, cos_th, t_days, w, err)

    period = float(p[0])
    t_peri = float(p[2])
    phases = np.sort(((t_days - t_peri) / period) % 1.0)
    max_phase_gap = float(np.max(np.diff(np.append(phases, phases[0] + 1.0))))
    n_cycles = float((t_days.max() - t_days.min()) / period)

    full = np.concatenate([p, coef])
    sigma = np.hypot(err, jitter)
    jac = full_jacobian(base, sin_th, cos_th, t_days, sigma, full)
    _, sv, vt = np.linalg.svd(jac, full_matrices=False)
    keep = sv > 1e-10 * sv[0]
    inv_sv2 = np.where(keep, 1.0 / np.where(keep, sv**2, 1.0), 0.0)
    cov = (vt.T * inv_sv2) @ vt

    best, jac_c = _campbell_jacobian(*full[8:12])
    cov_c = jac_c @ cov[8:12, 8:12] @ jac_c.T
    c_errs = np.sqrt(np.maximum(0.0, np.diag(cov_c)))

    a0_best = float(best[0])
    a0_err = float(c_errs[0])
    plx = float(full[5])
    fm_best = float(astrometric_mass_function(a0_best, plx, period))
    if a0_best > 0.0 and plx > 0.0 and period > 0.0:
        g_fm = np.zeros(12, dtype=float)
        g_fm[0] = -2.0 * fm_best / period
        g_fm[5] = -3.0 * fm_best / plx
        g_fm[8:12] = (3.0 * fm_best / a0_best) * jac_c[0]
        fm_err = float(np.sqrt(max(0.0, float(g_fm @ cov @ g_fm))))
    else:
        fm_err = float("nan")

    resid = w - mat @ coef
    return OrbitResult(
        period=period,
        period_error=float(np.sqrt(max(0.0, float(cov[0, 0])))),
        eccentricity=float(full[1]),
        eccentricity_error=float(np.sqrt(max(0.0, float(cov[1, 1])))),
        t_periastron=float(t_peri % period),
        t_periastron_error=float(np.sqrt(max(0.0, float(cov[2, 2])))),
        semi_major_axis=a0_best,
        semi_major_axis_error=a0_err,
        inclination=float(best[1]),
        inclination_error=float(c_errs[1]),
        arg_periastron=float(best[2]),
        arg_periastron_error=float(c_errs[2]),
        pos_ascending_node=float(best[3]),
        pos_ascending_node_error=float(c_errs[3]),
        parallax=plx,
        parallax_error=float(np.sqrt(max(0.0, float(cov[5, 5])))),
        pmra=float(full[6]),
        pmra_error=float(np.sqrt(max(0.0, float(cov[6, 6])))),
        pmdec=float(full[7]),
        pmdec_error=float(np.sqrt(max(0.0, float(cov[7, 7])))),
        mass_function=fm_best,
        mass_function_error=fm_err,
        jitter=float(jitter),
        rms_mas=float(np.std(resid)),
        single_star_rms_mas=single_star_rms_mas,
        n_transits=n_transits,
        n_ccd_kept=n_ccd_kept,
        n_ccd_total=n_ccd_total,
        tuwe_single=tuwe_single,
        tuwe_orbit=tuwe_orbit,
        dbic=dbic,
        dbic_vs_single=dbic_vs_single,
        dbic_vs_accel=dbic_vs_accel,
        dbic_vs_jerk=dbic_vs_jerk,
        max_phase_gap=max_phase_gap,
        n_cycles=n_cycles,
        significance=float(a0_best / a0_err) if a0_err > 0.0 else float("inf"),
        alias_dbic=alias_dbic,
    )


def fit_orbit_with_acceleration(
    df: pd.DataFrame,
    *,
    orbit12: OrbitResult | None = None,
    max_period: float | None = None,
    min_period: float = 10.0,
    clip_sigma: float | None = 3.0,
    transit_clip_sigma: float | None = 3.0,
    top_k: int = 6,
) -> OrbitWithAccelResult:
    """Fit a 14-parameter inner Keplerian orbit + outer constant acceleration (hierarchical triple)."""
    dt = transit_normal_points(df, clip_sigma=clip_sigma)
    if len(dt) <= 14:
        raise ValueError(f"need more than 14 transits to fit orbit + acceleration, got {len(dt)}")

    n_ccd_total = len(df)
    w = dt.w.values
    err = dt.err.values
    sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
    t_days = dt.t.values * DAYS_PER_YEAR
    base5 = single_star_columns(dt)
    base7 = acceleration_columns(dt, base=base5)

    baseline_days = float(t_days.max() - t_days.min())
    if max_period is None:
        max_period = max(min(1.5 * baseline_days, 2500.0), min_period * 2.0)

    bounds = ([0.8 * min_period, 0.0, -np.inf], [max_period * 2.0, 0.99, np.inf])
    starts = grid_search(dt, max_period, min_period=min_period, top_k=top_k, base=base7)

    resid_fn, jac_fn = make_varpro(base7, sin_th, cos_th, t_days, w, err, 0.0)
    sol = None
    trial_params: list[np.ndarray] = []
    for cand in starts:
        trial = least_squares(resid_fn, cand, jac=jac_fn, bounds=bounds, x_scale=[cand[0], 0.1, cand[0]])
        trial_params.append(trial.x.copy())
        if sol is None or trial.cost < sol.cost:
            sol = trial

    assert sol is not None
    p, coef, jitter, mat = _refine_with_jitter(dt, base7, sin_th, cos_th, t_days, w, err, sol.x, bounds)

    if transit_clip_sigma is not None:
        for _ in range(5):
            sigma = np.hypot(err, jitter)
            resid = w - mat @ coef
            inlier = np.abs(resid) <= transit_clip_sigma * sigma
            if bool(np.all(inlier)) or int(np.sum(inlier)) <= 14:
                break
            dt = dt.loc[inlier].reset_index(drop=True)
            w = dt.w.values
            err = dt.err.values
            sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
            t_days = dt.t.values * DAYS_PER_YEAR
            base5 = single_star_columns(dt)
            base7 = acceleration_columns(dt, base=base5)
            resid_fn, jac_fn = make_varpro(base7, sin_th, cos_th, t_days, w, err, jitter)
            sol = least_squares(resid_fn, p, jac=jac_fn, bounds=bounds, x_scale=[p[0], 0.1, p[0]])
            p, coef, jitter, mat = _refine_with_jitter(dt, base7, sin_th, cos_th, t_days, w, err, sol.x, bounds)

    n_transits = len(dt)
    n_ccd_kept = int(dt["n_ccd"].sum())
    dof = n_transits - 14

    coef0, resid0 = linear_fit(base5, w, err, 0.0)
    chi2_single = float(resid0 @ resid0)
    tuwe_single = float(np.sqrt(chi2_single / (n_transits - 5)))
    single_star_rms_mas = float(np.std(w - base5 @ coef0))

    jerk_mat = jerk_columns(dt, accel=base7)
    _, resid_formal = linear_fit(mat, w, err, 0.0)
    chi2_orbit_formal = float(resid_formal @ resid_formal)
    tuwe_orbit = float(np.sqrt(chi2_orbit_formal / dof))
    log_n = float(np.log(n_transits))
    dbic = float((chi2_single - chi2_orbit_formal) - 9.0 * log_n)

    neg2ll_single = _profile_neg2ll(base5, w, err)
    neg2ll_accel = _profile_neg2ll(base7, w, err)
    neg2ll_jerk = _profile_neg2ll(jerk_mat, w, err)
    neg2ll_orbit14 = _profile_neg2ll(mat, w, err)

    if orbit12 is None:
        orbit12 = fit_orbit(df, min_period=min_period, clip_sigma=clip_sigma, transit_clip_sigma=transit_clip_sigma)
    mat12 = design(
        dt,
        orbit12.period,
        orbit12.eccentricity,
        orbit12.t_periastron,
        base=base5,
        sin_th=sin_th,
        cos_th=cos_th,
        t_days=t_days,
    )
    neg2ll_orbit12 = _profile_neg2ll(mat12, w, err)

    dbic_vs_single = float((neg2ll_single - neg2ll_orbit14) - 9.0 * log_n)
    dbic_vs_accel = float((neg2ll_accel - neg2ll_orbit14) - 7.0 * log_n)
    dbic_vs_jerk = float((neg2ll_jerk - neg2ll_orbit14) - 5.0 * log_n)
    dbic_vs_orbit12 = float((neg2ll_orbit12 - neg2ll_orbit14) - 2.0 * log_n)
    alias_dbic = _compute_alias_dbic(trial_params, p, dt, base7, sin_th, cos_th, t_days, w, err)

    period = float(p[0])
    t_peri = float(p[2])
    phases = np.sort(((t_days - t_peri) / period) % 1.0)
    max_phase_gap = float(np.max(np.diff(np.append(phases, phases[0] + 1.0))))
    n_cycles = float((t_days.max() - t_days.min()) / period)

    full = np.concatenate([p, coef])
    sigma = np.hypot(err, jitter)
    jac = full_jacobian(base7, sin_th, cos_th, t_days, sigma, full)
    _, sv, vt = np.linalg.svd(jac, full_matrices=False)
    keep = sv > 1e-10 * sv[0]
    inv_sv2 = np.where(keep, 1.0 / np.where(keep, sv**2, 1.0), 0.0)
    cov = (vt.T * inv_sv2) @ vt

    best, jac_c = _campbell_jacobian(*full[10:14])
    cov_c = jac_c @ cov[10:14, 10:14] @ jac_c.T
    c_errs = np.sqrt(np.maximum(0.0, np.diag(cov_c)))

    a0_best = float(best[0])
    a0_err = float(c_errs[0])
    plx = float(full[5])
    fm_best = float(astrometric_mass_function(a0_best, plx, period))
    if a0_best > 0.0 and plx > 0.0 and period > 0.0:
        g_fm = np.zeros(14, dtype=float)
        g_fm[0] = -2.0 * fm_best / period
        g_fm[5] = -3.0 * fm_best / plx
        g_fm[10:14] = (3.0 * fm_best / a0_best) * jac_c[0]
        fm_err = float(np.sqrt(max(0.0, float(g_fm @ cov @ g_fm))))
    else:
        fm_err = float("nan")

    accel_ra = float(full[8])
    accel_dec = float(full[9])
    resid = w - mat @ coef
    return OrbitWithAccelResult(
        period=period,
        period_error=float(np.sqrt(max(0.0, float(cov[0, 0])))),
        eccentricity=float(full[1]),
        eccentricity_error=float(np.sqrt(max(0.0, float(cov[1, 1])))),
        t_periastron=float(t_peri % period),
        t_periastron_error=float(np.sqrt(max(0.0, float(cov[2, 2])))),
        semi_major_axis=a0_best,
        semi_major_axis_error=a0_err,
        inclination=float(best[1]),
        inclination_error=float(c_errs[1]),
        arg_periastron=float(best[2]),
        arg_periastron_error=float(c_errs[2]),
        pos_ascending_node=float(best[3]),
        pos_ascending_node_error=float(c_errs[3]),
        parallax=plx,
        parallax_error=float(np.sqrt(max(0.0, float(cov[5, 5])))),
        pmra=float(full[6]),
        pmra_error=float(np.sqrt(max(0.0, float(cov[6, 6])))),
        pmdec=float(full[7]),
        pmdec_error=float(np.sqrt(max(0.0, float(cov[7, 7])))),
        mass_function=fm_best,
        mass_function_error=fm_err,
        jitter=float(jitter),
        rms_mas=float(np.std(resid)),
        single_star_rms_mas=single_star_rms_mas,
        n_transits=n_transits,
        n_ccd_kept=n_ccd_kept,
        n_ccd_total=n_ccd_total,
        tuwe_single=tuwe_single,
        tuwe_orbit=tuwe_orbit,
        dbic=dbic,
        dbic_vs_single=dbic_vs_single,
        dbic_vs_accel=dbic_vs_accel,
        dbic_vs_jerk=dbic_vs_jerk,
        max_phase_gap=max_phase_gap,
        n_cycles=n_cycles,
        significance=float(a0_best / a0_err) if a0_err > 0.0 else float("inf"),
        alias_dbic=alias_dbic,
        accel_ra=accel_ra,
        accel_ra_error=float(np.sqrt(max(0.0, float(cov[8, 8])))),
        accel_dec=accel_dec,
        accel_dec_error=float(np.sqrt(max(0.0, float(cov[9, 9])))),
        accel_mag=float(np.hypot(accel_ra, accel_dec)),
        dbic_vs_orbit12=dbic_vs_orbit12,
    )


def screen_residual_orbit(
    df_astro: pd.DataFrame,
    orbit1: OrbitResult,
    *,
    min_period: float = 10.0,
    max_period: float | None = None,
    clip_sigma: float | None = 3.0,
    transit_clip_sigma: float | None = 3.0,
) -> tuple[OrbitResult, float]:
    """Subtract a fitted 1st orbit from df_astro and screen residuals for a 2nd periodic companion."""
    dt = transit_normal_points(df_astro, clip_sigma=clip_sigma)
    is_triple = isinstance(orbit1, OrbitWithAccelResult)
    base = acceleration_columns(dt) if is_triple else single_star_columns(dt)
    w = dt.w.values
    err = dt.err.values
    sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
    t_days = dt.t.values * DAYS_PER_YEAR
    mat1 = design(
        dt,
        orbit1.period,
        orbit1.eccentricity,
        orbit1.t_periastron,
        base=base,
        sin_th=sin_th,
        cos_th=cos_th,
        t_days=t_days,
    )
    coef1, _ = linear_fit(mat1, w, err, orbit1.jitter)
    # Subtract the fitted orbital terms (and outer acceleration for 14p triples), leaving only 5p single-star + residuals.
    w_model_extra = mat1[:, 5:] @ coef1[5:]

    df_res = dt.copy()
    df_res["w"] = w - w_model_extra
    baseline_days = float(t_days.max() - t_days.min())
    p_max = max_period if max_period is not None else max(min(1.5 * baseline_days, 2500.0), min_period * 2.0)

    orbit2 = fit_orbit(
        df_res,
        max_period=p_max,
        min_period=min_period,
        clip_sigma=None,
        transit_clip_sigma=transit_clip_sigma,
    )
    return orbit2, float(orbit2.dbic_vs_single)


def published_orbit_residual(
    df: pd.DataFrame,
    pub: Mapping[str, float] | pd.Series,
    *,
    clip_sigma: float | None = 3.0,
) -> float:
    """Hold a published orbit fixed, fit only the five single-star parameters on transit normal points."""
    dt = transit_normal_points(df, clip_sigma=clip_sigma)
    a, b, f, g = thiele_innes(
        float(pub["semi_major_axis"]),
        float(pub["inclination"]),
        float(pub["arg_periastron"]),
        float(pub["pos_ascending_node"]),
    )
    x, y = kepler_xy(
        dt.t.values * DAYS_PER_YEAR, float(pub["period"]), float(pub["eccentricity"]), float(pub["t_periastron"])
    )
    s, c = np.sin(dt.theta.values), np.cos(dt.theta.values)
    w_shifted = dt.w.values - (b * x + g * y) * s - (a * x + f * y) * c
    base = single_star_columns(dt)
    coef, _ = linear_fit(base, w_shifted, dt.err.values, 0.0)
    return float(np.std(w_shifted - base @ coef))


def compare_with_published(
    result: OrbitResult,
    pub: Mapping[str, float] | pd.Series,
) -> tuple[dict[str, dict[str, float]], float]:
    """Compare fitted elements against a published solution, returning per-element pulls and max |pull|."""
    pub_type = pub.get("solution_type") if hasattr(pub, "get") else None
    node_resolved = hasattr(result, "gamma_kms") and pub_type != "Orbital"
    if node_resolved:
        aligned_omega = result.arg_periastron
        node_period = 360.0
    else:
        aligned_omega, _ = align_omega_node(
            result.arg_periastron, result.pos_ascending_node, float(pub["pos_ascending_node"])
        )
        node_period = 180.0
    wrap = {"arg_periastron": 360.0, "pos_ascending_node": node_period, "t_periastron": result.period}
    rows: dict[str, dict[str, float]] = {}
    worst = 0.0
    for key in ELEMENTS:
        val, err = result.element(key)
        ref, ref_err = float(pub[key]), float(pub[f"{key}_error"])
        cmp_val = float(aligned_omega) if key == "arg_periastron" else val
        diff = float(circ_diff(cmp_val, ref, wrap[key])) if key in wrap else cmp_val - ref
        pull = float(diff / np.hypot(err, ref_err))
        if np.isfinite(pull):
            worst = max(worst, abs(pull))
        rows[key] = {"val": val, "err": err, "ref": ref, "ref_err": ref_err, "diff": diff, "pull": pull}
    return rows, worst
