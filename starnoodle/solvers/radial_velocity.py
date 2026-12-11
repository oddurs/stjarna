"""Pure radial-velocity and joint astrometry+RV Keplerian orbit solvers."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from starnoodle.solvers.astrometry import (
    OrbitResult,
    _period_grid,
    _profile_neg2ll,
    acceleration_columns,
    design,
    fit_orbit,
    jerk_columns,
    linear_fit,
    single_star_columns,
    solve_jitter,
    transit_normal_points,
)
from starnoodle.solvers.kepler import (
    AU_PER_DAY_TO_KM_S,
    DAYS_PER_YEAR,
    GM_SUN_KM3_S2,
    astrometric_mass_function,
    campbell,
    eccentric_anomaly,
    kepler_xy,
    thiele_innes,
)


@dataclass(frozen=True)
class JointOrbitResult(OrbitResult):
    """Joint astrometry + radial-velocity orbit fit result (180-deg node ambiguity resolved)."""

    gamma_kms: float = 0.0
    gamma_kms_error: float = 0.0
    semi_amplitude_kms: float = 0.0
    rv_dbic_vs_const: float = 0.0
    rv_jitter_kms: float = 0.0
    rv_rms_kms: float = 0.0
    n_rv: int = 0


@dataclass(frozen=True)
class RVOrbitResult:
    """Pure radial-velocity Keplerian orbit fit result."""

    period: float
    period_error: float
    eccentricity: float
    eccentricity_error: float
    t_periastron: float
    t_periastron_error: float
    arg_periastron: float
    arg_periastron_error: float
    semi_amplitude_kms: float
    semi_amplitude_kms_error: float
    gamma_kms: float
    gamma_kms_error: float
    mass_function_spec: float
    mass_function_spec_error: float
    rv_rms_kms: float
    rv_jitter_kms: float
    n_rv: int
    n_rv_total: int
    rv_dbic_vs_const: float
    alias_dbic: float
    n_cycles: float
    max_phase_gap: float

    def to_dict(self) -> dict[str, float | int]:
        return asdict(self)


def radial_velocity_model(
    t_days: np.ndarray,
    period: float,
    ecc: float,
    t_peri: float,
    parallax: float,
    a0_mas: float,
    inc_deg: float,
    omega_deg: float,
    gamma_kms: float,
) -> np.ndarray:
    """Line-of-sight radial velocity (km/s) for the photocenter orbit."""
    e_anom = eccentric_anomaly(t_days, period, ecc, t_peri)
    denom = 1.0 - ecc * np.cos(e_anom)
    n_rad = 2.0 * np.pi / period
    xdot = -np.sin(e_anom) / denom * n_rad
    ydot = np.sqrt(1.0 - ecc**2) * np.cos(e_anom) / denom * n_rad
    inc_r = np.radians(inc_deg)
    omega_r = np.radians(omega_deg)
    return gamma_kms + AU_PER_DAY_TO_KM_S * (a0_mas / parallax) * np.sin(inc_r) * (
        np.sin(omega_r) * xdot + np.cos(omega_r) * ydot
    )


def rv_grid_search(
    t_rv_days: np.ndarray,
    v_obs: np.ndarray,
    v_err: np.ndarray,
    *,
    min_period: float = 10.0,
    max_period: float | None = None,
    top_k: int = 3,
) -> list[tuple[float, float, float]]:
    """Vectorized Keplerian RV periodogram (linear in gamma, cos(nu), sin(nu)); returns top_k starts."""
    if len(t_rv_days) < 4:
        return []
    baseline = float(t_rv_days.max() - t_rv_days.min())
    if baseline <= 0.0:
        return []
    if max_period is None:
        max_period = max(3.0 * baseline, 1000.0)

    periods = _period_grid(baseline, min_period, max_period)
    eccs = np.array([0.0, 0.08, 0.18, 0.28, 0.38, 0.48, 0.58, 0.68, 0.76, 0.83, 0.89, 0.93, 0.96, 0.98])
    phases = np.linspace(0.0, 1.0, 32, endpoint=False)

    n_bins = 2048
    u_grid = np.linspace(0.0, 1.0, n_bins + 1)
    x_tab, y_tab = kepler_xy(u_grid[None, :], 1.0, eccs[:, None], 0.0)
    r_tab = np.hypot(x_tab, y_tab)
    cos_tab = x_tab / r_tab
    sin_tab = y_tab / r_tab
    n_ecc, n_ph = len(eccs), len(phases)

    inv_err = 1.0 / v_err
    q = inv_err / float(np.linalg.norm(inv_err))
    y = v_obs * inv_err
    y_perp = y - float(q @ y) * q
    base_chi2 = float(y_perp @ y_perp)

    best_per_period: list[tuple[float, float, float, float]] = []
    for period in periods:
        u = ((t_rv_days[None, :] / period - phases[:, None]) % 1.0) * n_bins
        idx = u.astype(np.intp)
        frac = (u - idx)[None, :, :]
        c_nu = (cos_tab[:, idx] + frac * (cos_tab[:, idx + 1] - cos_tab[:, idx])).reshape(n_ecc * n_ph, -1)
        s_nu = (sin_tab[:, idx] + frac * (sin_tab[:, idx + 1] - sin_tab[:, idx])).reshape(n_ecc * n_ph, -1)

        u1 = c_nu * inv_err
        u2 = s_nu * inv_err
        u1 = u1 - (u1 @ q)[:, None] * q[None, :]
        u2 = u2 - (u2 @ q)[:, None] * q[None, :]

        g11 = np.sum(u1 * u1, axis=-1) + 1e-12
        g22 = np.sum(u2 * u2, axis=-1) + 1e-12
        g12 = np.sum(u1 * u2, axis=-1)
        b1 = u1 @ y_perp
        b2 = u2 @ y_perp
        det = g11 * g22 - g12 * g12 + 1e-24
        beta1 = (g22 * b1 - g12 * b2) / det
        beta2 = (g11 * b2 - g12 * b1) / det
        gain = b1 * beta1 + b2 * beta2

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
            (abs(1.0 / p_cand - 1.0 / prev[1]) * baseline > 0.5) or (abs(np.log(p_cand / prev[1])) > 0.15)
            for prev in chosen
        )
        if is_distinct:
            chosen.append(cand)
            if len(chosen) >= top_k:
                break
    return [(c[1], c[2], c[3]) for c in chosen]


def _rv_design(t_days: np.ndarray, period: float, ecc: float, t_peri: float) -> np.ndarray:
    """3-column linear RV design matrix [1, cos(nu), sin(nu)]."""
    x, y = kepler_xy(t_days, period, ecc, t_peri)
    r = np.hypot(x, y)
    return np.column_stack([np.ones_like(t_days), x / r, y / r])


def fit_rv_orbit(
    df_rv: pd.DataFrame,
    *,
    min_period: float = 1.5,
    max_period: float | None = None,
    rv_clip_sigma: float | None = 4.0,
    top_k: int = 6,
) -> RVOrbitResult:
    """Fit a pure radial-velocity Keplerian orbit via variable projection and MAD-scaled outlier clipping."""
    n_rv_total = len(df_rv)
    if n_rv_total <= 6:
        raise ValueError(f"need more than 6 RV measurements to fit a Keplerian orbit, got {n_rv_total}")

    t_days = df_rv["t"].values.astype(float) * DAYS_PER_YEAR
    v_obs = df_rv["rv"].values.astype(float)
    v_err = df_rv["rv_err"].values.astype(float)
    baseline = float(t_days.max() - t_days.min())
    if baseline <= 0.0:
        raise ValueError("df_rv must span a positive time baseline")
    search_max_p = max_period if max_period is not None else max(3.0 * baseline, 1000.0)

    starts = rv_grid_search(t_days, v_obs, v_err, min_period=min_period, max_period=search_max_p, top_k=top_k)
    if not starts:
        starts = [(min(max(baseline / 2.0, min_period), search_max_p), 0.1, float(t_days[0]))]

    bounds = ([0.8 * min_period, 0.0, -np.inf], [search_max_p * 3.0, 0.98, np.inf])

    def _varpro_res(p: np.ndarray, t_arr: np.ndarray, v_arr: np.ndarray, sig_arr: np.ndarray) -> np.ndarray:
        mat = _rv_design(t_arr, float(p[0]), float(p[1]), float(p[2]))
        coef, _ = linear_fit(mat, v_arr, sig_arr, 0.0)
        return (v_arr - mat @ coef) / sig_arr

    trial_params: list[np.ndarray] = []
    best_sol = None
    for cand in starts:
        trial = least_squares(
            _varpro_res,
            cand,
            args=(t_days, v_obs, v_err),
            bounds=bounds,
            x_scale=[cand[0], 0.1, cand[0]],
        )
        trial_params.append(trial.x.copy())
        if best_sol is None or trial.cost < best_sol.cost:
            best_sol = trial

    assert best_sol is not None
    p = best_sol.x.copy()
    rv_jitter = 0.0

    def _refine_rv(p_in: np.ndarray, j_in: float) -> tuple[np.ndarray, np.ndarray, float]:
        p_cur = p_in.copy()
        j_cur = j_in
        dof = max(len(v_obs) - 6, 1)
        for _ in range(6):
            mat = _rv_design(t_days, float(p_cur[0]), float(p_cur[1]), float(p_cur[2]))
            coef, _ = linear_fit(mat, v_obs, v_err, j_cur)
            new_j = solve_jitter(v_obs - mat @ coef, v_err, dof)
            if abs(new_j - j_cur) < 1e-4:
                j_cur = new_j
                break
            j_cur = new_j
            sig = np.hypot(v_err, j_cur)
            sol = least_squares(
                _varpro_res,
                p_cur,
                args=(t_days, v_obs, sig),
                bounds=bounds,
                x_scale=[p_cur[0], 0.1, p_cur[0]],
            )
            p_cur = sol.x.copy()
        mat = _rv_design(t_days, float(p_cur[0]), float(p_cur[1]), float(p_cur[2]))
        coef, _ = linear_fit(mat, v_obs, v_err, j_cur)
        return p_cur, coef, j_cur

    p, coef, rv_jitter = _refine_rv(p, rv_jitter)

    if rv_clip_sigma is not None and len(v_obs) > 7:
        for _ in range(3):
            mat = _rv_design(t_days, float(p[0]), float(p[1]), float(p[2]))
            resid = v_obs - mat @ coef
            mad_sig = 1.4826 * float(np.median(np.abs(resid - float(np.median(resid)))))
            inlier = np.abs(resid) <= rv_clip_sigma * np.hypot(v_err, mad_sig)
            if bool(np.all(inlier)) or int(np.sum(inlier)) <= 6:
                break
            t_days = t_days[inlier]
            v_obs = v_obs[inlier]
            v_err = v_err[inlier]
            p, coef, rv_jitter = _refine_rv(p, 0.0)

    n_rv = len(v_obs)
    per, ecc, tp = float(p[0]), float(p[1]), float(p[2])
    c0, c1, c2 = float(coef[0]), float(coef[1]), float(coef[2])
    k1 = float(np.hypot(c1, c2))
    omega_deg = float(np.degrees(np.arctan2(-c2, c1)) % 360.0)
    gamma = float(c0 - c1 * ecc)

    sig_final = np.hypot(v_err, rv_jitter)
    p6 = np.array([per, ecc, tp, gamma, k1, np.radians(omega_deg)], dtype=float)

    def _rv_res6(q: np.ndarray) -> np.ndarray:
        x_q, y_q = kepler_xy(t_days, float(q[0]), float(q[1]), float(q[2]))
        r_q = np.hypot(x_q, y_q)
        cos_nu, sin_nu = x_q / r_q, y_q / r_q
        cw, sw = np.cos(q[5]), np.sin(q[5])
        v_mod = q[3] + q[4] * (cos_nu * cw - sin_nu * sw + q[1] * cw)
        return (v_obs - v_mod) / sig_final

    jac6 = np.empty((n_rv, 6), dtype=float)
    for k in range(6):
        step = np.zeros(6, dtype=float)
        h = 1e-6 * max(abs(float(p6[k])), 1e-3)
        if k == 1 and p6[1] + h >= 0.999:
            h = -h
        step[k] = h
        jac6[:, k] = (_rv_res6(p6 + step) - _rv_res6(p6 - step)) / (2.0 * h)
    _, sv, vt = np.linalg.svd(jac6, full_matrices=False)
    keep = sv > 1e-10 * sv[0]
    cov6 = (vt.T * np.where(keep, 1.0 / np.where(keep, sv**2, 1.0), 0.0)) @ vt
    se6 = np.sqrt(np.maximum(0.0, np.diag(cov6)))

    fm_spec = float((per * 86400.0) * (k1**3) * ((1.0 - ecc**2) ** 1.5) / (2.0 * np.pi * GM_SUN_KM3_S2))
    if fm_spec > 0.0 and k1 > 0.0:
        g_fm = np.zeros(6, dtype=float)
        g_fm[0] = fm_spec / per
        g_fm[1] = fm_spec * (-3.0 * ecc / max(1.0 - ecc**2, 1e-12))
        g_fm[4] = 3.0 * fm_spec / k1
        fm_spec_err = float(np.sqrt(max(0.0, float(g_fm @ cov6 @ g_fm))))
    else:
        fm_spec_err = float("nan")

    mat_final = _rv_design(t_days, per, ecc, tp)
    resid_final = v_obs - mat_final @ coef
    ll_const = _profile_neg2ll(np.ones((n_rv, 1), dtype=float), v_obs, v_err)
    ll_best = _profile_neg2ll(mat_final, v_obs, v_err)
    rv_dbic_vs_const = float((ll_const - ll_best) - 5.0 * np.log(n_rv))

    baseline_kept = float(t_days.max() - t_days.min())
    best_alt = float("inf")
    for cand_arr in trial_params:
        p_alt = float(cand_arr[0])
        if abs(1.0 / p_alt - 1.0 / per) * baseline_kept <= 0.5:
            continue
        ll_alt = _profile_neg2ll(_rv_design(t_days, p_alt, float(cand_arr[1]), float(cand_arr[2])), v_obs, v_err)
        if ll_alt < best_alt:
            best_alt = ll_alt
    alias_dbic = float("inf") if not np.isfinite(best_alt) else float(max(0.0, best_alt - ll_best))

    phases = np.sort(((t_days - tp) / per) % 1.0)
    max_phase_gap = float(np.max(np.diff(np.append(phases, phases[0] + 1.0))))
    n_cycles = float(baseline_kept / per)

    return RVOrbitResult(
        period=per,
        period_error=float(se6[0]),
        eccentricity=ecc,
        eccentricity_error=float(se6[1]),
        t_periastron=float(tp % per),
        t_periastron_error=float(se6[2]),
        arg_periastron=omega_deg,
        arg_periastron_error=float(np.degrees(se6[5])),
        semi_amplitude_kms=k1,
        semi_amplitude_kms_error=float(se6[4]),
        gamma_kms=gamma,
        gamma_kms_error=float(se6[3]),
        mass_function_spec=fm_spec,
        mass_function_spec_error=fm_spec_err,
        rv_rms_kms=float(np.std(resid_final)),
        rv_jitter_kms=float(rv_jitter),
        n_rv=n_rv,
        n_rv_total=n_rv_total,
        rv_dbic_vs_const=rv_dbic_vs_const,
        alias_dbic=alias_dbic,
        n_cycles=n_cycles,
        max_phase_gap=max_phase_gap,
    )


def fit_joint_orbit(
    df_astro: pd.DataFrame,
    df_rv: pd.DataFrame,
    *,
    max_period: float | None = None,
    min_period: float = 10.0,
    clip_sigma: float | None = 3.0,
    transit_clip_sigma: float | None = 3.0,
    rv_clip_sigma: float | None = 4.0,
    top_k: int = 6,
    rv_top_k: int = 3,
) -> JointOrbitResult:
    """Jointly fit Gaia DR4 epoch astrometry and epoch radial velocities (with RV-assisted period search)."""
    if len(df_rv) < 1:
        raise ValueError("df_rv must contain at least 1 radial velocity measurement")

    astro = fit_orbit(
        df_astro,
        max_period=max_period,
        min_period=min_period,
        clip_sigma=clip_sigma,
        transit_clip_sigma=transit_clip_sigma,
        top_k=top_k,
    )

    dt = transit_normal_points(df_astro, clip_sigma=clip_sigma)
    w = dt.w.values
    err = dt.err.values
    sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
    t_days = dt.t.values * DAYS_PER_YEAR
    base = single_star_columns(dt)

    t_rv_days = df_rv["t"].values.astype(float) * DAYS_PER_YEAR
    v_obs = df_rv["rv"].values.astype(float)
    v_err = df_rv["rv_err"].values.astype(float)
    n_rv = len(v_obs)
    iv_rv = 1.0 / (v_err**2)

    baseline_days = float(t_days.max() - t_days.min())
    search_max_p = max_period if max_period is not None else max(3.0 * baseline_days, 1000.0)
    rv_starts = rv_grid_search(t_rv_days, v_obs, v_err, min_period=min_period, max_period=search_max_p, top_k=rv_top_k)

    candidate_pool: list[tuple[float, float, float]] = [
        (astro.period, astro.eccentricity, astro.t_periastron),
        *rv_starts,
    ]

    p_max = max(astro.period * 5.0, search_max_p * 3.0)
    lo = [
        0.8 * min_period,
        0.0,
        -np.inf,
        -np.inf,
        -np.inf,
        1e-4,
        -np.inf,
        -np.inf,
        1e-6,
        0.0,
        -np.inf,
        -np.inf,
        -np.inf,
    ]
    hi = [p_max, 0.99, np.inf, np.inf, np.inf, np.inf, np.inf, np.inf, np.inf, np.pi, np.inf, np.inf, np.inf]

    def _model_eval(
        params: np.ndarray,
        base_m: np.ndarray,
        sin_m: np.ndarray,
        cos_m: np.ndarray,
        t_m: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        per, ecc, tp, da, dd, plx, pma, pmd, a0, inc_r, wr, or_, gam = params
        aa, bb, ff, gg = thiele_innes(a0, np.degrees(inc_r), np.degrees(wr), np.degrees(or_))
        xx, yy = kepler_xy(t_m, per, ecc, tp)
        w_mod = base_m @ np.array([da, dd, plx, pma, pmd]) + (bb * xx + gg * yy) * sin_m + (aa * xx + ff * yy) * cos_m
        v_mod = radial_velocity_model(t_rv_days, per, ecc, tp, plx, a0, np.degrees(inc_r), np.degrees(wr), gam)
        return w_mod, v_mod

    def _init_params(per: float, ecc: float, tp: float) -> np.ndarray:
        mat_c = design(dt, per, ecc, tp, base=base, sin_th=sin_th, cos_th=cos_th, t_days=t_days)
        coef_c, _ = linear_fit(mat_c, w, err, 0.0)
        a0_c, inc_c, w_c, o_c = campbell(*coef_c[5:9])
        plx_c = max(float(coef_c[2]), 1e-3)
        a0_c = max(float(a0_c), 1e-5)
        inc_c = float(np.clip(inc_c, 0.5, 179.5))

        best_branch: tuple[float, float, float, float] | None = None
        for shift in (0.0, 180.0):
            w_deg = (float(w_c) + shift) % 360.0
            o_deg = (float(o_c) + shift) % 360.0
            v_pred0 = radial_velocity_model(t_rv_days, per, ecc, tp, plx_c, a0_c, inc_c, w_deg, 0.0)
            gamma0 = float(np.sum(iv_rv * (v_obs - v_pred0)) / np.sum(iv_rv))
            chi2_rv = float(np.sum(((v_obs - (gamma0 + v_pred0)) / v_err) ** 2))
            if best_branch is None or chi2_rv < best_branch[0]:
                best_branch = (chi2_rv, np.radians(w_deg), np.radians(o_deg), gamma0)
        assert best_branch is not None
        _, wr0, or0, g0 = best_branch
        return np.array(
            [
                np.clip(per, lo[0] * 1.001, hi[0] * 0.999),
                np.clip(ecc, 0.0, 0.985),
                tp,
                float(coef_c[0]),
                float(coef_c[1]),
                plx_c,
                float(coef_c[3]),
                float(coef_c[4]),
                a0_c,
                np.radians(inc_c),
                wr0,
                or0,
                g0,
            ],
            dtype=float,
        )

    best_sol = None
    for per_c, ecc_c, tp_c in candidate_pool:
        p_init = _init_params(per_c, ecc_c, tp_c)

        def _trial_res(params: np.ndarray) -> np.ndarray:
            w_mod, v_mod = _model_eval(params, base, sin_th, cos_th, t_days)
            return np.concatenate([(w - w_mod) / err, (v_obs - v_mod) / v_err])

        trial = least_squares(_trial_res, p_init, bounds=(lo, hi), x_scale="jac")
        if best_sol is None or trial.cost < best_sol.cost:
            best_sol = trial

    assert best_sol is not None
    p = best_sol.x
    jitter = 0.0
    rv_jitter = 0.0

    def _refine_joint(
        p_start: np.ndarray,
        j_a0: float,
        j_v0: float,
    ) -> tuple[np.ndarray, float, float, object]:
        p_cur = p_start
        j_a, j_v = j_a0, j_v0
        dof_a = max(len(w) - 12, 1)
        dof_v = max(n_rv - 1, 1)
        sol_cur = None
        for _ in range(6):
            sig_a = np.hypot(err, j_a)
            sig_v = np.hypot(v_err, j_v)

            def residuals(
                params: np.ndarray,
                _sa: np.ndarray = sig_a,
                _sv: np.ndarray = sig_v,
            ) -> np.ndarray:
                w_mod, v_mod = _model_eval(params, base, sin_th, cos_th, t_days)
                return np.concatenate([(w - w_mod) / _sa, (v_obs - v_mod) / _sv])

            sol_cur = least_squares(residuals, p_cur, bounds=(lo, hi), x_scale="jac")
            p_cur = sol_cur.x
            w_mod, v_mod = _model_eval(p_cur, base, sin_th, cos_th, t_days)
            new_j_a = solve_jitter(w - w_mod, err, dof_a)
            new_j_v = solve_jitter(v_obs - v_mod, v_err, dof_v) if n_rv > 2 else 0.0
            if abs(new_j_a - j_a) < 1e-5 and abs(new_j_v - j_v) < 1e-4:
                j_a, j_v = new_j_a, new_j_v
                break
            j_a, j_v = new_j_a, new_j_v
        assert sol_cur is not None
        return p_cur, j_a, j_v, sol_cur

    p, jitter, rv_jitter, sol = _refine_joint(p, jitter, rv_jitter)

    if transit_clip_sigma is not None:
        for _ in range(3):
            w_mod, _ = _model_eval(p, base, sin_th, cos_th, t_days)
            inlier = np.abs(w - w_mod) <= transit_clip_sigma * np.hypot(err, jitter)
            if bool(np.all(inlier)) or int(np.sum(inlier)) <= 12:
                break
            dt = dt.loc[inlier].reset_index(drop=True)
            w = dt.w.values
            err = dt.err.values
            sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
            t_days = dt.t.values * DAYS_PER_YEAR
            base = single_star_columns(dt)
            p, jitter, rv_jitter, sol = _refine_joint(p, jitter, rv_jitter)

    if rv_clip_sigma is not None and len(v_obs) > 4:
        for _ in range(3):
            _, v_mod = _model_eval(p, base, sin_th, cos_th, t_days)
            resid_v = v_obs - v_mod
            mad_sig = 1.4826 * float(np.median(np.abs(resid_v - float(np.median(resid_v)))))
            inlier_rv = np.abs(resid_v) <= rv_clip_sigma * np.hypot(v_err, mad_sig)
            if bool(np.all(inlier_rv)) or int(np.sum(inlier_rv)) < 4:
                break
            t_rv_days = t_rv_days[inlier_rv]
            v_obs = v_obs[inlier_rv]
            v_err = v_err[inlier_rv]
            n_rv = len(v_obs)
            p, jitter, rv_jitter, sol = _refine_joint(p, jitter, 0.0)

    _, sv, vt = np.linalg.svd(sol.jac, full_matrices=False)  # type: ignore[attr-defined]
    keep = sv > 1e-10 * sv[0]
    inv_sv2 = np.where(keep, 1.0 / np.where(keep, sv**2, 1.0), 0.0)
    cov = (vt.T * inv_sv2) @ vt
    se = np.sqrt(np.maximum(0.0, np.diag(cov)))

    per, ecc, tp, _, _, plx, pma, pmd, a0, inc_r, wr, or_, gam = p
    fm_best = float(astrometric_mass_function(a0, plx, per))
    if a0 > 0.0 and plx > 0.0 and per > 0.0:
        g_fm = np.zeros(13, dtype=float)
        g_fm[0] = -2.0 * fm_best / per
        g_fm[5] = -3.0 * fm_best / plx
        g_fm[8] = 3.0 * fm_best / a0
        fm_err = float(np.sqrt(max(0.0, float(g_fm @ cov @ g_fm))))
    else:
        fm_err = float("nan")

    n_transits = len(dt)
    dof_astro = max(n_transits - 12, 1)
    w_mod, v_mod = _model_eval(p, base, sin_th, cos_th, t_days)
    resid_astro = w - w_mod
    resid_rv = v_obs - v_mod

    coef0, resid0 = linear_fit(base, w, err, 0.0)
    chi2_single = float(resid0 @ resid0)
    tuwe_single = float(np.sqrt(chi2_single / (n_transits - 5)))
    single_star_rms_mas = float(np.std(w - base @ coef0))
    chi2_orbit_formal = float(np.sum((resid_astro / err) ** 2))
    tuwe_orbit = float(np.sqrt(chi2_orbit_formal / dof_astro))
    log_n = float(np.log(n_transits))
    dbic = float((chi2_single - chi2_orbit_formal) - 7.0 * log_n)

    accel_mat = acceleration_columns(dt, base=base)
    jerk_mat = jerk_columns(dt, accel=accel_mat)
    mat_orb = design(dt, float(per), float(ecc), float(tp), base=base, sin_th=sin_th, cos_th=cos_th, t_days=t_days)
    neg2ll_single = _profile_neg2ll(base, w, err)
    neg2ll_accel = _profile_neg2ll(accel_mat, w, err)
    neg2ll_jerk = _profile_neg2ll(jerk_mat, w, err)
    neg2ll_orbit = _profile_neg2ll(mat_orb, w, err)
    dbic_vs_single = float((neg2ll_single - neg2ll_orbit) - 7.0 * log_n)
    dbic_vs_accel = float((neg2ll_accel - neg2ll_orbit) - 5.0 * log_n)
    dbic_vs_jerk = float((neg2ll_jerk - neg2ll_orbit) - 3.0 * log_n)

    phases = np.sort(((t_days - tp) / per) % 1.0)
    max_phase_gap = float(np.max(np.diff(np.append(phases, phases[0] + 1.0))))
    n_cycles = float((t_days.max() - t_days.min()) / per)

    k1_kms = float(AU_PER_DAY_TO_KM_S * (2.0 * np.pi * (a0 / plx) / (per * np.sqrt(1.0 - ecc**2))) * np.sin(inc_r))
    ones_rv = np.ones((n_rv, 1), dtype=float)
    neg2ll_rv_const = _profile_neg2ll(ones_rv, v_obs, v_err)
    neg2ll_rv_orb = _profile_neg2ll(ones_rv, v_obs - (v_mod - gam), v_err)
    rv_dbic_vs_const = float(neg2ll_rv_const - neg2ll_rv_orb)

    return JointOrbitResult(
        period=float(per),
        period_error=float(se[0]),
        eccentricity=float(ecc),
        eccentricity_error=float(se[1]),
        t_periastron=float(tp % per),
        t_periastron_error=float(se[2]),
        semi_major_axis=float(a0),
        semi_major_axis_error=float(se[8]),
        inclination=float(np.degrees(inc_r)),
        inclination_error=float(np.degrees(se[9])),
        arg_periastron=float(np.degrees(wr) % 360.0),
        arg_periastron_error=float(np.degrees(se[10])),
        pos_ascending_node=float(np.degrees(or_) % 360.0),
        pos_ascending_node_error=float(np.degrees(se[11])),
        parallax=float(plx),
        parallax_error=float(se[5]),
        pmra=float(pma),
        pmra_error=float(se[6]),
        pmdec=float(pmd),
        pmdec_error=float(se[7]),
        mass_function=fm_best,
        mass_function_error=fm_err,
        jitter=float(jitter),
        rms_mas=float(np.std(resid_astro)),
        single_star_rms_mas=single_star_rms_mas,
        n_transits=n_transits,
        n_ccd_kept=int(dt["n_ccd"].sum()),
        n_ccd_total=len(df_astro),
        tuwe_single=tuwe_single,
        tuwe_orbit=tuwe_orbit,
        dbic=dbic,
        dbic_vs_single=dbic_vs_single,
        dbic_vs_accel=dbic_vs_accel,
        dbic_vs_jerk=dbic_vs_jerk,
        max_phase_gap=max_phase_gap,
        n_cycles=n_cycles,
        significance=float(a0 / se[8]) if se[8] > 0.0 else float("inf"),
        alias_dbic=astro.alias_dbic,
        gamma_kms=float(gam),
        gamma_kms_error=float(se[12]),
        semi_amplitude_kms=k1_kms,
        rv_dbic_vs_const=rv_dbic_vs_const,
        rv_jitter_kms=float(rv_jitter),
        rv_rms_kms=float(np.std(resid_rv)),
        n_rv=n_rv,
    )
