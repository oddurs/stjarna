"""SB1-seeded 9-parameter linear astrometric inclination, dilution, and dynamical mass recovery."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from starnoodle.solvers.astrometry import (
    _profile_neg2ll,
    design,
    linear_fit,
    single_star_columns,
    solve_jitter,
    transit_normal_points,
)
from starnoodle.solvers.kepler import (
    AU_PER_DAY_TO_KM_S,
    DAYS_PER_YEAR,
    GM_SUN_KM3_S2,
    _campbell_jacobian,
    astrometric_mass_function,
    companion_mass,
)


@dataclass(frozen=True)
class SB1AstrometryResult:
    """Linear 9-parameter astrometric orbit fit holding (P, e, T_p) fixed at a known SB1 orbit."""

    period: float
    eccentricity: float
    t_periastron: float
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
    companion_mass_msun: float | None
    companion_mass_error: float | None
    jitter: float
    rms_mas: float
    n_transits: int
    tuwe_single: float
    tuwe_orbit: float
    dbic_vs_single: float
    significance: float
    dilution_ratio: float | None = None
    m2_dyn_msun: float | None = None

    def to_dict(self) -> dict[str, float | int | None]:
        return asdict(self)


def fit_astrometry_for_sb1(
    df_astro: pd.DataFrame,
    sb1_period: float,
    sb1_ecc: float,
    sb1_t_peri: float,
    *,
    sb1_k1: float | None = None,
    m1: float | None = None,
    clip_sigma: float | None = 3.0,
    transit_clip_sigma: float | None = 3.0,
) -> SB1AstrometryResult:
    """Linear 9-parameter astrometric orbit fit holding (P, e, T_p) fixed at a known SB1 orbit."""
    dt = transit_normal_points(df_astro, clip_sigma=clip_sigma)
    if len(dt) <= 9:
        raise ValueError(f"need more than 9 transits for SB1-seeded astrometry fit, got {len(dt)}")

    w = dt.w.values
    err = dt.err.values
    sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
    t_days = dt.t.values * DAYS_PER_YEAR
    base = single_star_columns(dt)
    mat = design(dt, sb1_period, sb1_ecc, sb1_t_peri, base=base, sin_th=sin_th, cos_th=cos_th, t_days=t_days)

    def _solve_j(m_cur: np.ndarray, w_cur: np.ndarray, e_cur: np.ndarray) -> tuple[np.ndarray, float]:
        dof = len(w_cur) - 9
        j = 0.0
        for _ in range(6):
            c, _ = linear_fit(m_cur, w_cur, e_cur, j)
            nj = solve_jitter(w_cur - m_cur @ c, e_cur, dof)
            if abs(nj - j) < 1e-5:
                j = nj
                break
            j = nj
        c, _ = linear_fit(m_cur, w_cur, e_cur, j)
        return c, j

    coef, jitter = _solve_j(mat, w, err)
    if transit_clip_sigma is not None:
        for _ in range(3):
            inlier = np.abs(w - mat @ coef) <= transit_clip_sigma * np.hypot(err, jitter)
            if bool(np.all(inlier)) or int(np.sum(inlier)) <= 9:
                break
            dt = dt.loc[inlier].reset_index(drop=True)
            w = dt.w.values
            err = dt.err.values
            sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
            t_days = dt.t.values * DAYS_PER_YEAR
            base = single_star_columns(dt)
            mat = design(dt, sb1_period, sb1_ecc, sb1_t_peri, base=base, sin_th=sin_th, cos_th=cos_th, t_days=t_days)
            coef, jitter = _solve_j(mat, w, err)

    n_transits = len(dt)
    sigma = np.hypot(err, jitter)
    a_w = mat / sigma[:, None]
    _, sv, vt = np.linalg.svd(a_w, full_matrices=False)
    keep = sv > 1e-10 * sv[0]
    cov = (vt.T * np.where(keep, 1.0 / np.where(keep, sv**2, 1.0), 0.0)) @ vt

    best, jac_c = _campbell_jacobian(*coef[5:9])
    cov_c = jac_c @ cov[5:9, 5:9] @ jac_c.T
    c_errs = np.sqrt(np.maximum(0.0, np.diag(cov_c)))

    a0 = float(best[0])
    a0_err = float(c_errs[0])
    inc_deg = float(best[1])
    plx = float(coef[2])
    fm_best = float(astrometric_mass_function(a0, plx, sb1_period))
    if a0 > 0.0 and plx > 0.0 and sb1_period > 0.0:
        g_fm = np.zeros(9, dtype=float)
        g_fm[2] = -3.0 * fm_best / plx
        g_fm[5:9] = (3.0 * fm_best / a0) * jac_c[0]
        fm_err = float(np.sqrt(max(0.0, float(g_fm @ cov @ g_fm))))
    else:
        fm_err = float("nan")

    m2_val = None
    m2_err = None
    if m1 is not None and np.isfinite(fm_best) and fm_best >= 0.0:
        m2_val, m2_err = companion_mass(fm_best, float(m1), f_m_err=fm_err if np.isfinite(fm_err) else 0.0)

    dilution_ratio = None
    m2_dyn_msun = None
    if sb1_k1 is not None and sb1_k1 > 0.0 and plx > 0.0 and sb1_period > 0.0:
        sin_i = float(np.sin(np.radians(inc_deg)))
        a1_sini_au = (float(sb1_k1) / AU_PER_DAY_TO_KM_S) * sb1_period * np.sqrt(1.0 - sb1_ecc**2) / (2.0 * np.pi)
        a0_sini_au = (a0 / plx) * sin_i
        if a1_sini_au > 0.0:
            dilution_ratio = float(a0_sini_au / a1_sini_au)
        if m1 is not None and sin_i > 1e-4:
            fm_spec = (
                (sb1_period * 86400.0)
                * (float(sb1_k1) ** 3)
                * ((1.0 - sb1_ecc**2) ** 1.5)
                / (2.0 * np.pi * GM_SUN_KM3_S2)
            )
            m2_dyn_msun = float(companion_mass(fm_spec / (sin_i**3), float(m1)))

    _, r_single = linear_fit(base, w, err, 0.0)
    tuwe_single = float(np.sqrt(float(r_single @ r_single) / (n_transits - 5)))
    _, r_orb = linear_fit(mat, w, err, 0.0)
    tuwe_orbit = float(np.sqrt(float(r_orb @ r_orb) / (n_transits - 9)))
    dbic_vs_single = float((_profile_neg2ll(base, w, err) - _profile_neg2ll(mat, w, err)) - 4.0 * np.log(n_transits))

    return SB1AstrometryResult(
        period=float(sb1_period),
        eccentricity=float(sb1_ecc),
        t_periastron=float(sb1_t_peri % sb1_period),
        semi_major_axis=a0,
        semi_major_axis_error=a0_err,
        inclination=inc_deg,
        inclination_error=float(c_errs[1]),
        arg_periastron=float(best[2]),
        arg_periastron_error=float(c_errs[2]),
        pos_ascending_node=float(best[3]),
        pos_ascending_node_error=float(c_errs[3]),
        parallax=plx,
        parallax_error=float(np.sqrt(max(0.0, float(cov[2, 2])))),
        pmra=float(coef[3]),
        pmra_error=float(np.sqrt(max(0.0, float(cov[3, 3])))),
        pmdec=float(coef[4]),
        pmdec_error=float(np.sqrt(max(0.0, float(cov[4, 4])))),
        mass_function=fm_best,
        mass_function_error=fm_err,
        companion_mass_msun=m2_val,
        companion_mass_error=m2_err,
        jitter=float(jitter),
        rms_mas=float(np.std(w - mat @ coef)),
        n_transits=n_transits,
        tuwe_single=tuwe_single,
        tuwe_orbit=tuwe_orbit,
        dbic_vs_single=dbic_vs_single,
        significance=float(a0 / a0_err) if a0_err > 0.0 else float("inf"),
        dilution_ratio=dilution_ratio,
        m2_dyn_msun=m2_dyn_msun,
    )
