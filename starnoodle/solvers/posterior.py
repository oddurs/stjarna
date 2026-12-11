"""Asymmetric Bayesian posterior sampling and correlation matrices for fitted Gaia DR4 orbits.

Uses 3D marginalized Student-t importance sampling (with exact conditional linear draws)
for 12-parameter and 14-parameter astrometric orbits, and Goodman & Weare (2010)
affine-invariant ensemble MCMC for 13-parameter joint astrometry + RV orbits.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy.special import gammaln

from starnoodle.solvers.astrometry import (
    OrbitResult,
    OrbitWithAccelResult,
    acceleration_columns,
    design,
    full_jacobian,
    linear_fit,
    single_star_columns,
    transit_normal_points,
)
from starnoodle.solvers.kepler import (
    DAYS_PER_YEAR,
    align_omega_node,
    astrometric_mass_function,
    campbell,
    companion_mass,
    kepler_xy,
    thiele_innes,
)
from starnoodle.solvers.radial_velocity import JointOrbitResult, radial_velocity_model


@dataclass(frozen=True)
class PosteriorSummary:
    """Asymmetric 16th/50th/84th credible intervals, ESS, and parameter correlation matrix."""

    method: str
    ess: float
    acceptance_rate: float
    n_draws: int
    quantiles: dict[str, dict[str, float]]
    param_names: list[str]
    correlation_matrix: list[list[float]]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _weighted_quantiles(values: np.ndarray, weights: np.ndarray) -> dict[str, float]:
    order = np.argsort(values)
    v = values[order]
    w = weights[order]
    cdf = np.cumsum(w)
    cdf /= cdf[-1]
    p16, p50, p84 = np.interp([0.158655, 0.5, 0.841345], cdf, v)
    return {
        "p16": float(p16),
        "p50": float(p50),
        "p84": float(p84),
        "plus": float(p84 - p50),
        "minus": float(p50 - p16),
    }


def _weighted_corr_matrix(samples: np.ndarray, weights: np.ndarray) -> list[list[float]]:
    w = weights / np.sum(weights)
    mean = np.sum(samples * w[:, None], axis=0)
    centered = samples - mean[None, :]
    cov = (centered * w[:, None]).T @ centered
    std = np.sqrt(np.maximum(np.diag(cov), 1e-30))
    corr = cov / np.outer(std, std)
    corr = np.clip(corr, -1.0, 1.0)
    np.fill_diagonal(corr, 1.0)
    return [[round(float(x), 4) for x in row] for row in corr]


def _sokal_ess(chain: np.ndarray) -> float:
    """Estimate effective sample size from a (n_steps, n_walkers, n_dim) MCMC chain."""
    n_steps, n_walkers, n_dim = chain.shape
    if n_steps < 4:
        return float(n_steps * n_walkers)
    ess_list: list[float] = []
    for d in range(n_dim):
        x = chain[:, :, d]
        mean = float(np.mean(x))
        xc = x - mean
        var = float(np.mean(xc**2))
        if var <= 1e-30:
            continue
        max_lag = min(n_steps // 2, 50)
        tau = 1.0
        for lag in range(1, max_lag):
            ac = float(np.mean(xc[:-lag] * xc[lag:])) / var
            if ac <= 0.0:
                break
            tau += 2.0 * ac
        ess_list.append((n_steps * n_walkers) / max(tau, 1.0))
    return float(min(ess_list)) if ess_list else float(n_steps * n_walkers)


def _goodman_weare_mcmc(
    log_prob_fn,
    init_pos: np.ndarray,
    *,
    n_steps: int,
    burn: int,
    a: float = 2.0,
    rng: np.random.Generator,
) -> tuple[np.ndarray, float, float]:
    """Vectorized Goodman & Weare (2010) affine-invariant stretch-move ensemble sampler."""
    n_walkers, n_dim = init_pos.shape
    half = n_walkers // 2
    pos = init_pos.copy()
    lp = np.array([log_prob_fn(pos[i]) for i in range(n_walkers)], dtype=float)
    chain = np.empty((n_steps, n_walkers, n_dim), dtype=float)
    n_accept = 0
    n_total = 0

    for step in range(n_steps):
        for batch in (0, 1):
            active = np.arange(0, half) if batch == 0 else np.arange(half, n_walkers)
            comp = np.arange(half, n_walkers) if batch == 0 else np.arange(0, half)
            partners = comp[rng.integers(0, len(comp), size=len(active))]
            u = rng.random(len(active))
            z = ((a - 1.0) * u + 1.0) ** 2 / a
            proposals = pos[partners] + z[:, None] * (pos[active] - pos[partners])
            lp_prop = np.array([log_prob_fn(proposals[k]) for k in range(len(active))], dtype=float)
            log_alpha = (n_dim - 1) * np.log(z) + lp_prop - lp[active]
            accept = np.isfinite(lp_prop) & (np.log(rng.random(len(active))) < log_alpha)
            for k, idx in enumerate(active):
                if accept[k]:
                    pos[idx] = proposals[k]
                    lp[idx] = lp_prop[k]
            n_accept += int(np.sum(accept))
            n_total += len(active)
        chain[step] = pos

    post_chain = chain[burn:]
    ess = _sokal_ess(post_chain)
    acc_rate = float(n_accept / max(n_total, 1))
    return post_chain.reshape(-1, n_dim), ess, acc_rate


def _summarize_draws(
    *,
    method: str,
    ess: float,
    acceptance_rate: float,
    param_draws: dict[str, np.ndarray],
    weights: np.ndarray,
    ref_node: float,
    ref_omega: float,
    ref_period: float,
) -> PosteriorSummary:
    # Unwrap angular and periastron draws cleanly around the reference solution.
    if "arg_periastron" in param_draws and "pos_ascending_node" in param_draws:
        w_al, n_al = align_omega_node(param_draws["arg_periastron"], param_draws["pos_ascending_node"], ref_node)
        param_draws["arg_periastron"] = ref_omega + ((w_al - ref_omega + 180.0) % 360.0 - 180.0)
        param_draws["pos_ascending_node"] = ref_node + ((n_al - ref_node + 90.0) % 180.0 - 90.0)
    if "t_periastron" in param_draws:
        tp = param_draws["t_periastron"]
        tp_ref = float(np.average(tp, weights=weights))
        param_draws["t_periastron"] = tp_ref + ((tp - tp_ref + 0.5 * ref_period) % ref_period - 0.5 * ref_period)

    param_names = list(param_draws.keys())
    quantiles = {k: _weighted_quantiles(param_draws[k], weights) for k in param_names}
    # Wrap angle medians back into canonical [0, 360) / [0, 180) display ranges while preserving +hi/-lo.
    if "arg_periastron" in quantiles:
        q = quantiles["arg_periastron"]
        p50 = q["p50"] % 360.0
        quantiles["arg_periastron"] = {
            "p16": p50 - q["minus"],
            "p50": p50,
            "p84": p50 + q["plus"],
            "plus": q["plus"],
            "minus": q["minus"],
        }
    if "pos_ascending_node" in quantiles:
        q = quantiles["pos_ascending_node"]
        mod = 360.0 if method == "goodman_weare_mcmc" else 180.0
        p50 = q["p50"] % mod
        quantiles["pos_ascending_node"] = {
            "p16": p50 - q["minus"],
            "p50": p50,
            "p84": p50 + q["plus"],
            "plus": q["plus"],
            "minus": q["minus"],
        }

    mat = np.column_stack([param_draws[k] for k in param_names])
    corr = _weighted_corr_matrix(mat, weights)
    return PosteriorSummary(
        method=method,
        ess=float(ess),
        acceptance_rate=float(acceptance_rate),
        n_draws=len(weights),
        quantiles=quantiles,
        param_names=param_names,
        correlation_matrix=corr,
    )


def _sample_marginalized_is(
    dt: pd.DataFrame,
    result: OrbitResult,
    *,
    m1: float | None,
    n_samples: int,
    rng: np.random.Generator,
) -> PosteriorSummary:
    """3D marginalized Student-t(df=5) importance sampling over (P, e, T_p) + exact conditional linear draws."""
    is_triple = isinstance(result, OrbitWithAccelResult)
    w = dt.w.values
    err = dt.err.values
    sigma = np.hypot(err, result.jitter)
    sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
    t_days = dt.t.values * DAYS_PER_YEAR
    base = acceleration_columns(dt) if is_triple else single_star_columns(dt)
    n_base = base.shape[1]
    n_lin = n_base + 4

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
    full0 = np.concatenate([[result.period, result.eccentricity, result.t_periastron], coef0])
    jac = full_jacobian(base, sin_th, cos_th, t_days, sigma, full0)
    _, sv, vt = np.linalg.svd(jac, full_matrices=False)
    keep = sv > 1e-10 * sv[0]
    cov = (vt.T * np.where(keep, 1.0 / np.where(keep, sv**2, 1.0), 0.0)) @ vt

    mu3 = np.array([result.period, result.eccentricity, result.t_periastron], dtype=float)
    base_cov3 = 0.5 * (cov[:3, :3] + cov[:3, :3].T)
    chol3: np.ndarray | None = None
    for eps in (1e-12, 1e-10, 1e-8, 1e-6, 1e-4):
        try:
            chol3 = np.linalg.cholesky(base_cov3 + np.diag([eps, eps, eps]))
            break
        except np.linalg.LinAlgError:
            continue
    if chol3 is None:
        raise RuntimeError("covariance submatrix is not positive definite")
    log_det_cov3 = 2.0 * float(np.sum(np.log(np.diag(chol3))))

    df_t = 5.0
    g_draws = rng.standard_normal((n_samples, 3))
    chi2_draws = rng.chisquare(df_t, size=n_samples)
    props = mu3[None, :] + (g_draws @ chol3.T) / np.sqrt(chi2_draws / df_t)[:, None]
    valid = (props[:, 0] > 2.0) & (props[:, 1] >= 0.0) & (props[:, 1] < 0.995)
    props = props[valid]
    if len(props) < 50:
        raise RuntimeError("too few valid Student-t proposals in importance sampler")

    diff = props - mu3[None, :]
    z_mahal = np.linalg.solve(chol3, diff.T)
    quad = np.sum(z_mahal**2, axis=0)
    log_q = (
        gammaln(0.5 * (df_t + 3.0))
        - gammaln(0.5 * df_t)
        - 1.5 * np.log(df_t * np.pi)
        - 0.5 * log_det_cov3
        - 0.5 * (df_t + 3.0) * np.log1p(quad / df_t)
    )

    y_w = w / sigma
    base_w = base / sigma[:, None]
    c_w = cos_th / sigma
    s_w = sin_th / sigma

    def _eval_marginalized_3d(
        per_i: float, ecc_i: float, tp_i: float
    ) -> tuple[float, np.ndarray | None, np.ndarray | None]:
        if per_i <= 2.0 or ecc_i < 0.0 or ecc_i >= 0.995:
            return -np.inf, None, None
        x, yk = kepler_xy(t_days, per_i, ecc_i, tp_i)
        m_w = np.column_stack([base_w, x * c_w, x * s_w, yk * c_w, yk * s_w])
        gram = m_w.T @ m_w
        gram[np.arange(n_lin), np.arange(n_lin)] += 1e-12
        try:
            chol_g = np.linalg.cholesky(gram)
        except np.linalg.LinAlgError:
            return -np.inf, None, None
        rhs = m_w.T @ y_w
        mu_l = np.linalg.solve(chol_g.T, np.linalg.solve(chol_g, rhs))
        resid = y_w - m_w @ mu_l
        log_det_g = 2.0 * float(np.sum(np.log(np.diag(chol_g))))
        return -0.5 * float(resid @ resid) - 0.5 * log_det_g, mu_l, chol_g

    n_valid = len(props)
    log_p = np.full(n_valid, -np.inf, dtype=float)
    lin_draws = np.empty((n_valid, n_lin), dtype=float)
    z_lin = rng.standard_normal((n_valid, n_lin))

    for i in range(n_valid):
        lp, mu_l, chol_g = _eval_marginalized_3d(float(props[i, 0]), float(props[i, 1]), float(props[i, 2]))
        if mu_l is None or chol_g is None:
            continue
        log_p[i] = lp
        lin_draws[i] = mu_l + np.linalg.solve(chol_g.T, z_lin[i])

    ok = np.isfinite(log_p) & (lin_draws[:, 2] > 0.0)
    props = props[ok]
    lin_draws = lin_draws[ok]
    log_w = log_p[ok] - log_q[ok]
    log_w -= float(np.max(log_w))
    weights = np.exp(log_w)
    weights /= float(np.sum(weights))
    ess = float(1.0 / np.sum(weights**2))
    method = "marginalized_student_t_is"
    acc_rate = 1.0

    # Fall back to 3D marginalized Goodman-Weare MCMC when strongly non-Gaussian tails depress IS ESS.
    if ess < 200.0:
        n_walk = 24
        init3 = np.empty((n_walk, 3), dtype=float)
        init3[0] = mu3
        for k in range(1, n_walk):
            for _ in range(50):
                cand = mu3 + 0.15 * (chol3 @ rng.standard_normal(3))
                if cand[0] > 2.0 and 0.0 <= cand[1] < 0.995:
                    init3[k] = cand
                    break
            else:
                init3[k] = mu3

        def _log_prob_3d(theta3: np.ndarray) -> float:
            lp_val, _, _ = _eval_marginalized_3d(float(theta3[0]), float(theta3[1]), float(theta3[2]))
            return lp_val

        chain3, ess, acc_rate = _goodman_weare_mcmc(_log_prob_3d, init3, n_steps=200, burn=60, rng=rng)
        n_m = len(chain3)
        z_m = rng.standard_normal((n_m, n_lin))
        lin_m = np.empty((n_m, n_lin), dtype=float)
        keep_m = np.zeros(n_m, dtype=bool)
        for i in range(n_m):
            lp_val, mu_l, chol_g = _eval_marginalized_3d(float(chain3[i, 0]), float(chain3[i, 1]), float(chain3[i, 2]))
            if mu_l is None or chol_g is None or not np.isfinite(lp_val):
                continue
            draw_l = mu_l + np.linalg.solve(chol_g.T, z_m[i])
            if draw_l[2] > 0.0:
                lin_m[i] = draw_l
                keep_m[i] = True
        if int(np.sum(keep_m)) >= 50:
            props = chain3[keep_m]
            lin_draws = lin_m[keep_m]
            weights = np.full(len(props), 1.0 / len(props), dtype=float)
            method = "marginalized_goodman_weare_mcmc"

    ti = lin_draws[:, n_base : n_base + 4]
    a0, inc, omega, node = campbell(ti[:, 0], ti[:, 1], ti[:, 2], ti[:, 3])
    plx = lin_draws[:, 2]
    per_arr = props[:, 0]
    fm = astrometric_mass_function(a0, plx, per_arr)

    draws: dict[str, np.ndarray] = {
        "period": per_arr,
        "eccentricity": props[:, 1],
        "t_periastron": props[:, 2],
        "semi_major_axis": a0,
        "inclination": inc,
        "arg_periastron": omega,
        "pos_ascending_node": node,
        "parallax": plx,
        "mass_function": fm,
    }
    if is_triple:
        draws["accel_mag"] = np.hypot(lin_draws[:, 5], lin_draws[:, 6])
    if m1 is not None and m1 > 0.0:
        draws["m2"] = np.array([companion_mass(max(float(f), 0.0), float(m1)) for f in fm], dtype=float)

    return _summarize_draws(
        method=method,
        ess=ess,
        acceptance_rate=acc_rate,
        param_draws=draws,
        weights=weights,
        ref_node=result.pos_ascending_node,
        ref_omega=result.arg_periastron,
        ref_period=result.period,
    )


def _sample_joint_mcmc(
    dt: pd.DataFrame,
    df_rv: pd.DataFrame,
    result: JointOrbitResult,
    *,
    m1: float | None,
    n_walkers: int,
    n_steps: int,
    burn: int,
    rv_clip_sigma: float | None,
    rng: np.random.Generator,
) -> PosteriorSummary:
    """Goodman & Weare (2010) affine-invariant ensemble MCMC for 13-parameter joint astrometry+RV orbits."""
    w = dt.w.values
    err = dt.err.values
    sig_a = np.hypot(err, result.jitter)
    sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
    t_days = dt.t.values * DAYS_PER_YEAR
    base = single_star_columns(dt)

    t_rv_days = df_rv["t"].values.astype(float) * DAYS_PER_YEAR
    v_obs = df_rv["rv"].values.astype(float)
    v_err = df_rv["rv_err"].values.astype(float)
    if rv_clip_sigma is not None and len(v_obs) > result.n_rv:
        v_mod0 = radial_velocity_model(
            t_rv_days,
            result.period,
            result.eccentricity,
            result.t_periastron,
            result.parallax,
            result.semi_major_axis,
            result.inclination,
            result.arg_periastron,
            result.gamma_kms,
        )
        resid_v = v_obs - v_mod0
        mad_sig = 1.4826 * float(np.median(np.abs(resid_v - float(np.median(resid_v)))))
        inlier_rv = np.abs(resid_v) <= rv_clip_sigma * np.hypot(v_err, mad_sig)
        if int(np.sum(inlier_rv)) >= 4:
            t_rv_days, v_obs, v_err = t_rv_days[inlier_rv], v_obs[inlier_rv], v_err[inlier_rv]
    sig_v = np.hypot(v_err, result.rv_jitter_kms)

    # Reconstruct 13-parameter MAP vector and local covariance for tight walker initialization.
    aa0, bb0, ff0, gg0 = thiele_innes(
        result.semi_major_axis, result.inclination, result.arg_periastron, result.pos_ascending_node
    )
    x0, y0 = kepler_xy(t_days, result.period, result.eccentricity, result.t_periastron)
    w_orb0 = (bb0 * x0 + gg0 * y0) * sin_th + (aa0 * x0 + ff0 * y0) * cos_th
    c5, _ = linear_fit(base, w - w_orb0, err, result.jitter)

    p_map = np.array(
        [
            result.period,
            np.clip(result.eccentricity, 1e-4, 0.994),
            result.t_periastron,
            float(c5[0]),
            float(c5[1]),
            result.parallax,
            result.pmra,
            result.pmdec,
            result.semi_major_axis,
            np.radians(result.inclination),
            np.radians(result.arg_periastron),
            np.radians(result.pos_ascending_node),
            result.gamma_kms,
        ],
        dtype=float,
    )

    def _resid13(p: np.ndarray) -> np.ndarray:
        per, ecc, tp, da, dd, plx, pma, pmd, a0, inc_r, wr, or_, gam = p
        aa, bb, ff, gg = thiele_innes(a0, np.degrees(inc_r), np.degrees(wr), np.degrees(or_))
        xx, yy = kepler_xy(t_days, per, ecc, tp)
        w_mod = base @ np.array([da, dd, plx, pma, pmd]) + (bb * xx + gg * yy) * sin_th + (aa * xx + ff * yy) * cos_th
        v_mod = radial_velocity_model(t_rv_days, per, ecc, tp, plx, a0, np.degrees(inc_r), np.degrees(wr), gam)
        return np.concatenate([(w - w_mod) / sig_a, (v_obs - v_mod) / sig_v])

    jac13 = np.empty((len(w) + len(v_obs), 13), dtype=float)
    for k in range(13):
        step = np.zeros(13, dtype=float)
        h = 1e-6 * max(abs(float(p_map[k])), 1e-3)
        if k == 1 and p_map[1] + h >= 0.998:
            h = -h
        step[k] = h
        jac13[:, k] = (_resid13(p_map + step) - _resid13(p_map - step)) / (2.0 * h)
    _, sv, vt = np.linalg.svd(jac13, full_matrices=False)
    keep = sv > 1e-10 * sv[0]
    cov13 = (vt.T * np.where(keep, 1.0 / np.where(keep, sv**2, 1.0), 0.0)) @ vt
    cov13 = 0.5 * (cov13 + cov13.T) + np.eye(13) * 1e-14
    chol13 = np.linalg.cholesky(cov13)

    p_hi = max(result.period * 5.0, 20000.0)

    def log_prob(p: np.ndarray) -> float:
        per, ecc, _, _, _, plx, _, _, a0, inc_r, _, _, _ = p
        if not (2.0 < per < p_hi and 0.0 <= ecc < 0.995 and plx > 1e-4 and a0 > 1e-6 and 0.0 < inc_r < np.pi):
            return -np.inf
        r = _resid13(p)
        return -0.5 * float(r @ r)

    nw = max(int(n_walkers), 28)
    if nw % 2 == 1:
        nw += 1
    init_pos = np.empty((nw, 13), dtype=float)
    for i in range(nw):
        for _ in range(50):
            cand = p_map + 0.25 * (chol13 @ rng.standard_normal(13))
            if np.isfinite(log_prob(cand)):
                init_pos[i] = cand
                break
        else:
            init_pos[i] = p_map

    flat, ess, acc_rate = _goodman_weare_mcmc(log_prob, init_pos, n_steps=n_steps, burn=burn, rng=rng)
    weights = np.full(len(flat), 1.0 / len(flat), dtype=float)

    per_arr = flat[:, 0]
    plx_arr = flat[:, 5]
    a0_arr = flat[:, 8]
    fm = astrometric_mass_function(a0_arr, plx_arr, per_arr)

    draws: dict[str, np.ndarray] = {
        "period": per_arr,
        "eccentricity": flat[:, 1],
        "t_periastron": flat[:, 2],
        "semi_major_axis": a0_arr,
        "inclination": np.degrees(flat[:, 9]),
        "arg_periastron": np.degrees(flat[:, 10]) % 360.0,
        "pos_ascending_node": np.degrees(flat[:, 11]) % 360.0,
        "parallax": plx_arr,
        "gamma_kms": flat[:, 12],
        "mass_function": fm,
    }
    if m1 is not None and m1 > 0.0:
        draws["m2"] = np.array([companion_mass(max(float(f), 0.0), float(m1)) for f in fm], dtype=float)

    return _summarize_draws(
        method="goodman_weare_mcmc",
        ess=ess,
        acceptance_rate=acc_rate,
        param_draws=draws,
        weights=weights,
        ref_node=result.pos_ascending_node,
        ref_omega=result.arg_periastron,
        ref_period=result.period,
    )


def sample_orbit_posterior(
    df_astro: pd.DataFrame,
    result: OrbitResult,
    *,
    df_rv: pd.DataFrame | None = None,
    m1: float | None = None,
    clip_sigma: float | None = 3.0,
    transit_clip_sigma: float | None = 3.0,
    rv_clip_sigma: float | None = 4.0,
    n_samples: int = 4000,
    n_walkers: int = 32,
    n_steps: int = 300,
    burn: int = 100,
    seed: int = 0,
) -> PosteriorSummary:
    """Compute asymmetric 16th/50th/84th posterior credible intervals, ESS, and correlation matrix."""
    rng = np.random.default_rng(seed)
    dt = transit_normal_points(df_astro, clip_sigma=clip_sigma)
    is_triple = isinstance(result, OrbitWithAccelResult)
    base = acceleration_columns(dt) if is_triple else single_star_columns(dt)
    w = dt.w.values
    err = dt.err.values
    sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
    t_days = dt.t.values * DAYS_PER_YEAR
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

    if isinstance(result, JointOrbitResult) and df_rv is not None and len(df_rv) > 0:
        return _sample_joint_mcmc(
            dt,
            df_rv,
            result,
            m1=m1,
            n_walkers=n_walkers,
            n_steps=n_steps,
            burn=burn,
            rv_clip_sigma=rv_clip_sigma,
            rng=rng,
        )

    return _sample_marginalized_is(dt, result, m1=m1, n_samples=n_samples, rng=rng)
