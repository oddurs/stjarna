"""Fast hybrid Leave-One-Transit-Out (LOTO) stability diagnostics."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from starnoodle.solvers.astrometry import (
    OrbitResult,
    OrbitWithAccelResult,
    acceleration_columns,
    design,
    full_jacobian,
    linear_fit,
    make_varpro,
    single_star_columns,
    transit_normal_points,
)
from starnoodle.solvers.kepler import DAYS_PER_YEAR, campbell, kepler_xy, thiele_innes
from starnoodle.solvers.radial_velocity import JointOrbitResult, radial_velocity_model


def loto_stability(
    df_astro: pd.DataFrame,
    result: OrbitResult,
    *,
    df_rv: pd.DataFrame | None = None,
    clip_sigma: float | None = 3.0,
    transit_clip_sigma: float | None = 3.0,
    top_k_folds: int | None = 12,
) -> dict[str, float | int]:
    """Fast hybrid Leave-One-Transit-Out stability: SMW rank-1 influence screen + warm-start refit on top K folds."""
    dt = transit_normal_points(df_astro, clip_sigma=clip_sigma)
    is_triple = isinstance(result, OrbitWithAccelResult)
    is_joint = isinstance(result, JointOrbitResult) and df_rv is not None and len(df_rv) > 0

    w = dt.w.values
    err = dt.err.values
    sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
    t_days = dt.t.values * DAYS_PER_YEAR
    base = acceleration_columns(dt) if is_triple else single_star_columns(dt)

    mat0 = design(
        dt,
        result.period,
        result.eccentricity,
        result.t_periastron,
        base=base,
        sin_th=sin_th,
        cos_th=cos_th,
        t_days=t_days,
    )
    coef0, _ = linear_fit(mat0, w, err, result.jitter)
    if transit_clip_sigma is not None and len(dt) > result.n_transits:
        inlier = np.abs(w - mat0 @ coef0) <= transit_clip_sigma * np.hypot(err, result.jitter)
        min_keep = 15 if is_triple else 13
        if int(np.sum(inlier)) >= min_keep and not bool(np.all(inlier)):
            dt = dt.loc[inlier].reset_index(drop=True)
            w = dt.w.values
            err = dt.err.values
            sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
            t_days = dt.t.values * DAYS_PER_YEAR
            base = acceleration_columns(dt) if is_triple else single_star_columns(dt)
            mat0 = design(
                dt,
                result.period,
                result.eccentricity,
                result.t_periastron,
                base=base,
                sin_th=sin_th,
                cos_th=cos_th,
                t_days=t_days,
            )
            coef0, _ = linear_fit(mat0, w, err, result.jitter)

    n = len(dt)
    sigma = np.hypot(err, result.jitter)
    full0 = np.concatenate([[result.period, result.eccentricity, result.t_periastron], coef0])
    jac_a = full_jacobian(base, sin_th, cos_th, t_days, sigma, full0)
    _, sv, vt = np.linalg.svd(jac_a, full_matrices=False)
    keep_sv = sv > 1e-10 * sv[0]
    cov_a = (vt.T * np.where(keep_sv, 1.0 / np.where(keep_sv, sv**2, 1.0), 0.0)) @ vt
    jc = jac_a @ cov_a
    h = np.clip(np.sum(jc * jac_a, axis=1), 0.0, 0.99)
    r_w = (w - mat0 @ coef0) / sigma
    dtheta = jc * (r_w / (1.0 - h))[:, None]
    se_a = np.sqrt(np.maximum(np.diag(cov_a), 1e-30))
    n_base = base.shape[1]
    key_cols = [0, 1, 3 + n_base, 4 + n_base, 5 + n_base, 6 + n_base]
    scores = np.max(np.abs(dtheta[:, key_cols]) / se_a[key_cols], axis=1) + 0.5 * h / (1.0 - h)

    fold_indices = np.arange(n) if top_k_folds is None or n <= top_k_folds else np.argsort(scores)[-top_k_folds:]

    p_ref = result.period
    e_ref = result.eccentricity
    a0_ref = result.semi_major_axis
    p_err = max(result.period_error, 1e-12)
    e_err = max(result.eccentricity_error, 1e-12)
    a0_err = max(result.semi_major_axis_error, 1e-12)

    p_lo = max(5.0, 0.25 * p_ref)
    p_hi = max(p_ref * 4.0, 10000.0)
    bounds3 = ([p_lo, 0.0, -np.inf], [p_hi, 0.99, np.inf])
    p0_3 = np.array([p_ref, np.clip(e_ref, 0.0, 0.989), result.t_periastron], dtype=float)

    if isinstance(result, JointOrbitResult) and df_rv is not None and len(df_rv) > 0:
        t_rv_days = df_rv["t"].values.astype(float) * DAYS_PER_YEAR
        v_obs = df_rv["rv"].values.astype(float)
        v_err = df_rv["rv_err"].values.astype(float)
        sig_v = np.hypot(v_err, result.rv_jitter_kms)
        lo13 = [p_lo, 0.0, -np.inf, -np.inf, -np.inf, 1e-4, -np.inf, -np.inf, 1e-6, 0.0, -np.inf, -np.inf, -np.inf]
        hi13 = [p_hi, 0.99, np.inf, np.inf, np.inf, np.inf, np.inf, np.inf, np.inf, np.pi, np.inf, np.inf, np.inf]
        p0_13 = np.asarray(
            [
                p_ref,
                float(np.clip(e_ref, 0.0, 0.989)),
                result.t_periastron,
                float(coef0[0]),
                float(coef0[1]),
                result.parallax,
                result.pmra,
                result.pmdec,
                a0_ref,
                float(np.radians(result.inclination)),
                float(np.radians(result.arg_periastron)),
                float(np.radians(result.pos_ascending_node)),
                result.gamma_kms,
            ],
            dtype=float,
        )

    max_dp_rel = 0.0
    max_de = 0.0
    max_da0_rel = 0.0
    max_dp_sig = 0.0
    max_de_sig = 0.0
    max_da0_sig = 0.0

    mask = np.ones(n, dtype=bool)
    for idx in fold_indices:
        mask[idx] = False
        b_i = base[mask]
        s_i = sin_th[mask]
        c_i = cos_th[mask]
        t_i = t_days[mask]
        w_i = w[mask]
        e_i = err[mask]

        if is_joint:
            sig_a_i = sigma[mask]

            def _res13(
                params: np.ndarray,
                _t: np.ndarray = t_i,
                _b: np.ndarray = b_i,
                _s: np.ndarray = s_i,
                _c: np.ndarray = c_i,
                _w: np.ndarray = w_i,
                _sa: np.ndarray = sig_a_i,
            ) -> np.ndarray:
                per, ecc, tp, da, dd, plx, pma, pmd, a0, inc_r, wr, or_, gam = params
                aa, bb, ff, gg = thiele_innes(a0, np.degrees(inc_r), np.degrees(wr), np.degrees(or_))
                xx, yy = kepler_xy(_t, per, ecc, tp)
                w_mod = _b @ np.array([da, dd, plx, pma, pmd]) + (bb * xx + gg * yy) * _s + (aa * xx + ff * yy) * _c
                v_mod = radial_velocity_model(t_rv_days, per, ecc, tp, plx, a0, np.degrees(inc_r), np.degrees(wr), gam)
                return np.concatenate([(_w - w_mod) / _sa, (v_obs - v_mod) / sig_v])

            sol = least_squares(_res13, p0_13, bounds=(lo13, hi13), x_scale="jac", ftol=1e-4, xtol=1e-4, max_nfev=20)
            p_k, e_k, a0_k = float(sol.x[0]), float(sol.x[1]), float(sol.x[8])
        else:
            res_fn, jac_fn = make_varpro(b_i, s_i, c_i, t_i, w_i, e_i, result.jitter)
            sol = least_squares(
                res_fn,
                p0_3,
                jac=jac_fn,
                bounds=bounds3,
                x_scale=[p_ref, 0.1, p_ref],
                ftol=1e-4,
                xtol=1e-4,
                max_nfev=20,
            )
            p_k, e_k, tp_k = float(sol.x[0]), float(sol.x[1]), float(sol.x[2])
            x_k, y_k = kepler_xy(t_i, p_k, e_k, tp_k)
            mat_k = np.column_stack([b_i, x_k * c_i, x_k * s_i, y_k * c_i, y_k * s_i])
            coef_k, _ = linear_fit(mat_k, w_i, e_i, result.jitter)
            a0_k = float(campbell(*coef_k[n_base : n_base + 4])[0])

        mask[idx] = True

        dp = abs(p_k - p_ref)
        de = abs(e_k - e_ref)
        da0 = abs(a0_k - a0_ref)
        max_dp_rel = max(max_dp_rel, dp / p_ref)
        max_de = max(max_de, de)
        max_da0_rel = max(max_da0_rel, da0 / max(a0_ref, 1e-12))
        max_dp_sig = max(max_dp_sig, dp / p_err)
        max_de_sig = max(max_de_sig, de / e_err)
        max_da0_sig = max(max_da0_sig, da0 / a0_err)

    return {
        "max_dp_rel": float(max_dp_rel),
        "max_de": float(max_de),
        "max_da0_rel": float(max_da0_rel),
        "max_dp_sigma": float(max_dp_sig),
        "max_de_sigma": float(max_de_sig),
        "max_da0_sigma": float(max_da0_sig),
        "max_sigma": float(max(max_dp_sig, max_de_sig, max_da0_sig)),
        "n_folds": len(fold_indices),
    }
