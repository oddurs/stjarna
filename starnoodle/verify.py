"""Seven-pillar verification engine for Gaia DR4 astrometric and joint orbits."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.stats import kurtosis, shapiro

from starnoodle.solvers.astrometry import (
    DAYS_PER_YEAR,
    OrbitResult,
    OrbitWithAccelResult,
    acceleration_columns,
    design,
    fit_orbit,
    linear_fit,
    single_star_columns,
    transit_normal_points,
)
from starnoodle.solvers.kepler import thiele_innes
from starnoodle.solvers.radial_velocity import JointOrbitResult

# Gaia scanning-law precession (63.0 d) harmonics and Earth-orbit aliases.
STRICT_ALIAS_PERIODS = (31.5, 63.0)
WARN_ALIAS_PERIODS = (31.5, 63.0, 126.0, 189.0, 182.625, 365.25)

# Empirical Pecaut & Mamajek (2013/2022) single-star main-sequence CMD locus.
_MS_BPRP = np.array([0.00, 0.25, 0.50, 0.70, 0.85, 1.00, 1.25, 1.50, 1.80, 2.10, 2.40, 2.75, 3.10, 3.50], dtype=float)
_MS_MG = np.array([1.45, 2.35, 3.25, 4.10, 4.75, 5.45, 6.45, 7.35, 8.40, 9.45, 10.55, 11.70, 12.80, 14.00], dtype=float)


@dataclass
class VerificationCheck:
    """Single verification pillar outcome."""

    name: str
    label: str
    status: str  # PASS | WARN | FAIL
    value: float | str | None
    threshold: str
    detail: str
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class VerificationReport:
    """Structured 7-pillar verification scorecard for a candidate discovery."""

    overall_status: str  # PASS | WARN | FAIL
    n_pass: int
    n_warn: int
    n_fail: int
    checks: list[VerificationCheck]
    dark_exclusion: dict[str, Any] | None = None
    neighbor_blend: dict[str, Any] | None = None
    nss_status: dict[str, Any] | None = None
    multiwavelength: dict[str, Any] | None = None
    companion_class: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall_status": self.overall_status,
            "n_pass": self.n_pass,
            "n_warn": self.n_warn,
            "n_fail": self.n_fail,
            "checks": [c.to_dict() for c in self.checks],
            "dark_exclusion": self.dark_exclusion,
            "neighbor_blend": self.neighbor_blend,
            "nss_status": self.nss_status,
            "multiwavelength": self.multiwavelength,
            "companion_class": self.companion_class,
        }


def _max_phase_gap(t_yr: np.ndarray, period_d: float) -> float:
    if len(t_yr) < 2 or period_d <= 0:
        return 1.0
    phases = np.sort(((t_yr * DAYS_PER_YEAR) % period_d) / period_d)
    gaps = np.diff(np.concatenate([phases, [phases[0] + 1.0]]))
    return float(np.max(gaps))


def _model_matrices(dt: pd.DataFrame, result: OrbitResult) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    is_triple = isinstance(result, OrbitWithAccelResult)
    base = acceleration_columns(dt) if is_triple else single_star_columns(dt)
    w = dt["w"].values.astype(float)
    err = dt["err"].values.astype(float)
    sig = np.hypot(err, max(float(result.jitter), 0.0))
    mat_orb = design(dt, result.period, result.eccentricity, result.t_periastron, base=base)
    return base, mat_orb, w, sig


def check_scan_law_alias(
    period: float,
    phase_gap: float | None,
    *,
    rv_confirmed: bool = False,
    sb1_period: float | None = None,
) -> VerificationCheck:
    """Pillar 1: Gaia 63 d precession harmonics, 0.5/1 yr aliases, and phase coverage."""
    strict_dists = {p: abs(period - p) / p for p in STRICT_ALIAS_PERIODS}
    warn_dists = {p: abs(period - p) / p for p in WARN_ALIAS_PERIODS}
    nearest_p, min_frac = min(warn_dists.items(), key=lambda kv: kv[1])
    min_strict_p, min_strict_frac = min(strict_dists.items(), key=lambda kv: kv[1])
    gap = float(phase_gap) if phase_gap is not None and np.isfinite(phase_gap) else 0.0

    sb1_match = sb1_period is not None and sb1_period > 0 and abs(period - sb1_period) / sb1_period < 0.02
    externally_confirmed = bool(rv_confirmed or sb1_match)

    if (min_strict_frac < 0.01 and not externally_confirmed) or gap > 0.65:
        status = "FAIL"
    elif min_frac < 0.03 or gap > 0.50:
        status = "WARN"
    else:
        status = "PASS"

    detail = f"Nearest alias {nearest_p:g} d ({100.0 * min_frac:.1f}% away); max phase gap {gap:.2f}" + (
        " [RV/SB1 confirmed]" if externally_confirmed else ""
    )
    return VerificationCheck(
        name="scan_law_alias",
        label="Scan-Law Alias & Phase Coverage",
        status=status,
        value=round(min_frac, 4),
        threshold=">=1% from 31.5/63d, gap <=0.65",
        detail=detail,
        metrics={
            "min_alias_frac": round(min_frac, 5),
            "nearest_alias_d": float(nearest_p),
            "min_strict_alias_frac": round(min_strict_frac, 5),
            "nearest_strict_alias_d": float(min_strict_p),
            "max_phase_gap": round(gap, 4),
            "externally_confirmed": externally_confirmed,
        },
    )


def check_scan_angle_psf(
    dt: pd.DataFrame,
    result: OrbitResult,
    *,
    ipd_harmonic: float | None = None,
) -> VerificationCheck:
    """Pillar 2: Scan-angle cos(2*psi)/sin(2*psi) PSF-ellipticity and blend test."""
    base, mat_orb, w, sig = _model_matrices(dt, result)
    err = dt["err"].values.astype(float)
    coef_orb, _ = linear_fit(mat_orb, w, err, result.jitter)
    model_orb = mat_orb @ coef_orb
    resid = w - model_orb
    orb_signal = model_orb - base @ coef_orb[: base.shape[1]]

    psi = dt["theta"].values.astype(float)
    scan2 = np.column_stack([np.cos(2.0 * psi), np.sin(2.0 * psi)])

    # Weighted regression of residuals on [cos(2*psi), sin(2*psi)].
    rw = resid / sig
    s2w = scan2 / sig[:, None]
    coef_r, *_ = np.linalg.lstsq(s2w, rw, rcond=None)
    chi2_res0 = float(rw @ rw)
    chi2_res2 = float(np.sum((rw - s2w @ coef_r) ** 2))
    dchi2_res_scan2 = max(0.0, chi2_res0 - chi2_res2)

    # Fraction of orbital signal explainable by pure scan-angle 2*psi modulation.
    ow = orb_signal / sig
    coef_o, *_ = np.linalg.lstsq(s2w, ow, rcond=None)
    denom_o = float(ow @ ow)
    r2_orb_scan2 = float(np.clip(1.0 - np.sum((ow - s2w @ coef_o) ** 2) / max(denom_o, 1e-12), 0.0, 1.0))

    # BIC comparison: Keplerian orbit (7 extra params) vs [base, cos(2*psi), sin(2*psi)] (2 extra params).
    m_blend = np.column_stack([base, scan2])
    coef_blend, _ = linear_fit(m_blend, w, err, result.jitter)
    chi2_blend = float(np.sum(((w - m_blend @ coef_blend) / sig) ** 2))
    n = len(w)
    dbic_vs_scan2 = (chi2_blend - chi2_res0) - 5.0 * float(np.log(max(n, 2)))

    # Rayleigh scan-angle uniformity R_{2*psi} = |(1/N) * sum exp(i * 2 * psi_k)|.
    rayleigh_r2psi = float(np.abs(np.mean(np.exp(2j * psi)))) if len(psi) > 0 else 0.0

    ipd_val = float(ipd_harmonic) if ipd_harmonic is not None and np.isfinite(ipd_harmonic) else None
    if dbic_vs_scan2 < 15.0 or dchi2_res_scan2 > 15.0 or rayleigh_r2psi >= 0.85:
        status = "FAIL"
    elif (
        dchi2_res_scan2 > 9.0
        or r2_orb_scan2 > 0.40
        or rayleigh_r2psi >= 0.70
        or (ipd_val is not None and ipd_val >= 0.10)
    ):
        status = "WARN"
    else:
        status = "PASS"

    detail = (
        f"dBIC(orb vs cos2psi)={dbic_vs_scan2:+.1f}, "
        f"dchi2_res={dchi2_res_scan2:.1f}, R2_orb={r2_orb_scan2:.2f}, R2psi={rayleigh_r2psi:.3f}"
        + (f", ipd_harm={ipd_val:.3f}" if ipd_val is not None else "")
    )
    return VerificationCheck(
        name="scan_angle_psf",
        label="Scan-Angle PSF Ellipticity & Coverage",
        status=status,
        value=round(dbic_vs_scan2, 2),
        threshold="dBIC >= 15, dchi2_res <= 15, R2psi < 0.85",
        detail=detail,
        metrics={
            "dbic_vs_scan2": round(dbic_vs_scan2, 3),
            "dchi2_res_scan2": round(dchi2_res_scan2, 3),
            "r2_orb_scan2": round(r2_orb_scan2, 4),
            "rayleigh_r2psi": round(rayleigh_r2psi, 4),
            "ipd_harmonic": round(ipd_val, 4) if ipd_val is not None else None,
        },
    )


def _varpro_train_and_eval(
    train: pd.DataFrame,
    test: pd.DataFrame,
    result: OrbitResult,
) -> tuple[float, float, np.ndarray, np.ndarray]:
    """Warm-start variable-projection fit on train fold; evaluate against base null on test fold."""
    is_triple = isinstance(result, OrbitWithAccelResult)
    base_tr = acceleration_columns(train) if is_triple else single_star_columns(train)
    base_te = acceleration_columns(test) if is_triple else single_star_columns(test)

    w_tr = train["w"].values.astype(float)
    err_tr = train["err"].values.astype(float)
    sig_tr = np.hypot(err_tr, max(float(result.jitter), 0.0))

    w_te = test["w"].values.astype(float)
    err_te = test["err"].values.astype(float)
    sig_te = np.hypot(err_te, max(float(result.jitter), 0.0))

    # Null model fit on train, evaluated on test.
    coef_null, _ = linear_fit(base_tr, w_tr, err_tr, result.jitter)
    res_null_te = w_te - base_te @ coef_null
    chi2_null_te = float(np.sum((res_null_te / sig_te) ** 2))

    # Warm-start Keplerian nonlinear fit on train fold.
    p0 = float(result.period)
    e0 = float(np.clip(result.eccentricity, 0.0, 0.985))
    tp0 = float(result.t_periastron)
    p_lo = max(2.0, 0.7 * p0)
    p_hi = max(p_lo + 1.0, 1.3 * p0)

    sin_tr, cos_tr = np.sin(train["theta"].values), np.cos(train["theta"].values)
    t_tr_d = train["t"].values * DAYS_PER_YEAR

    def _res_fn(x: np.ndarray) -> np.ndarray:
        mat = design(
            train, float(x[0]), float(x[1]), float(x[2]), base=base_tr, sin_th=sin_tr, cos_th=cos_tr, t_days=t_tr_d
        )
        coef, _ = linear_fit(mat, w_tr, err_tr, result.jitter)
        return (w_tr - mat @ coef) / sig_tr

    try:
        opt = least_squares(
            _res_fn,
            x0=np.array([p0, e0, tp0], dtype=float),
            bounds=([p_lo, 0.0, tp0 - 0.6 * p0], [p_hi, 0.99, tp0 + 0.6 * p0]),
            max_nfev=60,
        )
        pf, ef, tpf = float(opt.x[0]), float(opt.x[1]), float(opt.x[2])
    except (ValueError, RuntimeError, np.linalg.LinAlgError):
        pf, ef, tpf = p0, e0, tp0

    mat_tr = design(train, pf, ef, tpf, base=base_tr, sin_th=sin_tr, cos_th=cos_tr, t_days=t_tr_d)
    coef_orb, _ = linear_fit(mat_tr, w_tr, err_tr, result.jitter)
    mat_te = design(test, pf, ef, tpf, base=base_te)
    res_orb_te = w_te - mat_te @ coef_orb
    chi2_orb_te = float(np.sum((res_orb_te / sig_te) ** 2))
    return chi2_null_te, chi2_orb_te, res_null_te, res_orb_te


def check_oos_cv(dt: pd.DataFrame, result: OrbitResult) -> VerificationCheck:
    """Pillar 3: Out-of-sample odd/even transit cross-validation."""
    dt_sorted = dt.sort_values("t").reset_index(drop=True)
    if len(dt_sorted) < 24:
        return VerificationCheck(
            name="oos_cv",
            label="Odd/Even Out-of-Sample CV",
            status="WARN",
            value=None,
            threshold="oos_dchi2 >= 20, rms_ratio <= 0.85",
            detail=f"Only {len(dt_sorted)} transits; odd/even CV under-sampled",
            metrics={"n_transits": len(dt_sorted)},
        )

    even = dt_sorted.iloc[0::2].reset_index(drop=True)
    odd = dt_sorted.iloc[1::2].reset_index(drop=True)

    c_null_1, c_orb_1, r_null_1, r_orb_1 = _varpro_train_and_eval(even, odd, result)
    c_null_2, c_orb_2, r_null_2, r_orb_2 = _varpro_train_and_eval(odd, even, result)

    oos_dchi2 = (c_null_1 - c_orb_1) + (c_null_2 - c_orb_2)
    rms_null = float(np.sqrt(np.mean(np.concatenate([r_null_1, r_null_2]) ** 2)))
    rms_orb = float(np.sqrt(np.mean(np.concatenate([r_orb_1, r_orb_2]) ** 2)))
    oos_rms_ratio = rms_orb / max(rms_null, 1e-12)

    if oos_dchi2 >= 20.0 and oos_rms_ratio <= 0.85:
        status = "PASS"
    elif oos_dchi2 >= 5.0 and oos_rms_ratio <= 0.95:
        status = "WARN"
    else:
        status = "FAIL"

    return VerificationCheck(
        name="oos_cv",
        label="Odd/Even Out-of-Sample CV",
        status=status,
        value=round(oos_dchi2, 1),
        threshold="oos_dchi2 >= 20, rms_ratio <= 0.85",
        detail=f"Held-out dchi2={oos_dchi2:+.1f}, OOS RMS ratio={oos_rms_ratio:.3f}",
        metrics={
            "oos_dchi2": round(oos_dchi2, 2),
            "oos_rms_ratio": round(oos_rms_ratio, 4),
            "oos_rms_null_mas": round(rms_null, 4),
            "oos_rms_orb_mas": round(rms_orb, 4),
        },
    )


def check_residual_diagnostics(dt: pd.DataFrame, result: OrbitResult) -> VerificationCheck:
    """Pillar 4: Residual normality (Shapiro-Wilk, kurtosis) and Durbin-Watson autocorrelation."""
    dt_sorted = dt.sort_values("t").reset_index(drop=True)
    _, mat_orb, w, sig = _model_matrices(dt_sorted, result)
    err = dt_sorted["err"].values.astype(float)
    coef_orb, _ = linear_fit(mat_orb, w, err, result.jitter)
    z = (w - mat_orb @ coef_orb) / sig

    sw_p = float(shapiro(z).pvalue) if 3 <= len(z) <= 5000 else 1.0
    kurt = float(kurtosis(z, fisher=True)) if len(z) >= 4 else 0.0
    denom = float(np.sum(z**2))
    dw = float(np.sum(np.diff(z) ** 2) / max(denom, 1e-12)) if len(z) >= 3 else 2.0
    if len(z) >= 3 and np.std(z[:-1]) > 1e-12 and np.std(z[1:]) > 1e-12:
        lag1 = float(np.corrcoef(z[:-1], z[1:])[0, 1])
    else:
        lag1 = 0.0

    if dw < 1.30 or dw > 2.75 or lag1 > 0.35:
        status = "FAIL"
    elif dw < 1.50 or dw > 2.60 or sw_p < 0.01 or abs(kurt) > 3.0:
        status = "WARN"
    else:
        status = "PASS"

    return VerificationCheck(
        name="residual_diagnostics",
        label="Residual Normality & Autocorrelation",
        status=status,
        value=round(dw, 3),
        threshold="1.30 <= DW <= 2.75, lag1 <= 0.35",
        detail=f"DW={dw:.2f}, lag1={lag1:+.2f}, Shapiro p={sw_p:.3f}, kurt={kurt:+.2f}",
        metrics={
            "durbin_watson": round(dw, 4),
            "lag1_autocorr": round(lag1, 4),
            "shapiro_p": round(sw_p, 5),
            "excess_kurtosis": round(kurt, 4),
        },
    )


def compute_dark_companion_exclusion(
    result: OrbitResult,
    *,
    m1: float | None = None,
    m2_dyn: float | None = None,
    dilution_ratio: float | None = None,
    logg: float | None = None,
    e_sb1: float | None = None,
) -> dict[str, Any] | None:
    """Compute MS single-star and equal-mass inner-binary luminosity exclusion sigmas from SB1 dilution."""
    if (
        dilution_ratio is None
        or m1 is None
        or m2_dyn is None
        or not (np.isfinite(dilution_ratio) and np.isfinite(m1) and np.isfinite(m2_dyn))
        or m1 <= 0.0
        or m2_dyn <= 0.0
        or dilution_ratio <= 0.0
    ):
        return None

    rel_a0 = float(result.semi_major_axis_error) / max(float(result.semi_major_axis), 1e-9)
    rel_plx = float(result.parallax_error) / max(float(result.parallax), 1e-9)
    sigma_dil = float(dilution_ratio) * float(np.hypot(rel_a0, rel_plx))

    q = float(m2_dyn) / float(m1)
    alpha = 3.5
    l_single = q**alpha
    dil_single = abs(1.0 - l_single / q) / (1.0 + l_single)
    l_binary = 2.0 * (0.5 * q) ** alpha
    dil_binary = abs(1.0 - l_binary / q) / (1.0 + l_binary)

    dark_sigma_single = (float(dilution_ratio) - dil_single) / max(sigma_dil, 1e-9)
    dark_sigma_binary = (float(dilution_ratio) - dil_binary) / max(sigma_dil, 1e-9)

    logg_f = _opt_float(logg)
    evolved_giant_host = bool(logg_f is not None and logg_f < 3.8)
    e_sb1_f = _opt_float(e_sb1)
    e_astro_sb1_delta = abs(float(result.eccentricity) - e_sb1_f) if e_sb1_f is not None else None
    eccentricity_discrepancy = bool(e_astro_sb1_delta is not None and e_astro_sb1_delta > 0.35)

    dark_rejection_reason: str | None = None
    if evolved_giant_host:
        dark_rejection_reason = "evolved_giant_host"
    elif eccentricity_discrepancy:
        dark_rejection_reason = "eccentricity_discrepancy_pending_rv"

    is_dark_compact = bool(
        (m2_dyn > m1 or result.mass_function >= 0.35)
        and float(dilution_ratio) >= 0.85
        and dark_sigma_single >= 5.0
        and dark_sigma_binary >= 3.0
        and not evolved_giant_host
        and not eccentricity_discrepancy
    )

    return {
        "dilution_ratio": round(float(dilution_ratio), 4),
        "sigma_dilution": round(sigma_dil, 4),
        "mass_ratio_q": round(q, 4),
        "expected_dil_single_ms": round(dil_single, 4),
        "expected_dil_binary_ms": round(dil_binary, 4),
        "dark_sigma_single": round(dark_sigma_single, 2),
        "dark_sigma_binary": round(dark_sigma_binary, 2),
        "logg_gspphot": round(logg_f, 3) if logg_f is not None else None,
        "evolved_giant_host": evolved_giant_host,
        "e_astro_sb1_delta": round(e_astro_sb1_delta, 4) if e_astro_sb1_delta is not None else None,
        "eccentricity_discrepancy": eccentricity_discrepancy,
        "dark_rejection_reason": dark_rejection_reason,
        "is_dark_compact": is_dark_compact,
    }


def check_dark_companion_exclusion(
    result: OrbitResult,
    *,
    m1: float | None = None,
    m2_dyn: float | None = None,
    dilution_ratio: float | None = None,
    logg: float | None = None,
    e_sb1: float | None = None,
) -> tuple[VerificationCheck, dict[str, Any] | None]:
    """Pillar 5: Dark-companion luminosity exclusion via astrometric/SB1 photocentric dilution."""
    excl = compute_dark_companion_exclusion(
        result,
        m1=m1,
        m2_dyn=m2_dyn,
        dilution_ratio=dilution_ratio,
        logg=logg,
        e_sb1=e_sb1,
    )
    if excl is None:
        return (
            VerificationCheck(
                name="dark_companion_exclusion",
                label="Photometric Dilution & Dark Exclusion",
                status="PASS",
                value="N/A",
                threshold="single >= 5s, binary >= 3s, dil >= 0.85, logg >= 3.8",
                detail="No SB1 dilution ratio available; mass inferred from astrometry/RV",
                metrics={},
            ),
            None,
        )

    s1 = excl["dark_sigma_single"]
    s2 = excl["dark_sigma_binary"]
    status = "WARN" if excl["eccentricity_discrepancy"] else "PASS"
    if excl["is_dark_compact"]:
        detail = (
            f"Dark compact candidate: dil={excl['dilution_ratio']:.3f}+/-{excl['sigma_dilution']:.3f} "
            f"excludes MS star at {s1:+.1f}s and equal-mass MS binary at {s2:+.1f}s"
        )
    elif excl["evolved_giant_host"]:
        detail = (
            f"Evolved giant host (logg={excl['logg_gspphot']:.2f} < 3.8): "
            f"dil={excl['dilution_ratio']:.3f} consistent with MS companion outshone by giant"
        )
    elif excl["eccentricity_discrepancy"]:
        detail = (
            f"Unresolved eccentricity discrepancy |e_astro - e_sb1|={excl['e_astro_sb1_delta']:.3f} > 0.35 "
            f"(dil={excl['dilution_ratio']:.3f}; held pending epoch-RV confirmation)"
        )
    else:
        detail = (
            f"dil={excl['dilution_ratio']:.3f}+/-{excl['sigma_dilution']:.3f} "
            f"(single MS {s1:+.1f}s, binary MS {s2:+.1f}s; consistent with luminous/triple companion)"
        )
    return (
        VerificationCheck(
            name="dark_companion_exclusion",
            label="Photometric Dilution & Dark Exclusion",
            status=status,
            value=round(s1, 2),
            threshold="single >= 5s, binary >= 3s, dil >= 0.85, logg >= 3.8",
            detail=detail,
            metrics=excl,
        ),
        excl,
    )


def _classify_neighbor_risk(neighbors: list[dict[str, Any]]) -> str:
    risk = "NONE"
    for nb in neighbors:
        sep = nb.get("sep_arcsec")
        dg = nb.get("delta_g")
        if sep is None or not np.isfinite(sep):
            continue
        sep_f = float(sep)
        dg_f = float(dg) if dg is not None and np.isfinite(dg) else 99.0
        if sep_f < 1.0 or (sep_f < 2.0 and dg_f < 4.0):
            return "HIGH"
        if (2.0 <= sep_f < 5.0 and dg_f < 3.0) or (sep_f < 2.0 and dg_f >= 4.0):
            risk = "MODERATE"
        elif risk == "NONE":
            risk = "LOW"
    return risk


def check_neighbor_and_nss(
    neighbor_data: dict[str, Any] | None = None,
    nss_data: dict[str, Any] | None = None,
) -> tuple[VerificationCheck, dict[str, Any] | None, dict[str, Any] | None]:
    """Pillar 6: Gaia 10-arcsec neighbor blend risk and full DR4 NSS publication status."""
    nb_out = dict(neighbor_data) if isinstance(neighbor_data, dict) else None
    nss_out = dict(nss_data) if isinstance(nss_data, dict) else None

    if nb_out is None:
        risk = "UNKNOWN"
        status = "WARN"
        nb_detail = "Neighbor cone search not yet cached"
    else:
        neighbors = nb_out.get("neighbors") or []
        risk = str(nb_out.get("blend_risk") or _classify_neighbor_risk(neighbors)).upper()
        nb_out["blend_risk"] = risk
        if risk == "HIGH":
            status = "FAIL"
        elif risk == "MODERATE":
            status = "WARN"
        else:
            status = "PASS"
        n_nb = int(nb_out.get("n_neighbors", len(neighbors)))
        nearest = nb_out.get("nearest_sep_arcsec")
        dg = nb_out.get("nearest_delta_g")
        if n_nb == 0 or nearest is None:
            nb_detail = '0 Gaia neighbors within 10"'
        else:
            dg_str = f"dG={float(dg):+.2f}" if dg is not None else "dG=n/a"
            nb_detail = f'{n_nb} neighbor(s) <10" (nearest {float(nearest):.2f}", {dg_str}, risk={risk})'

    pub_status = str(nss_out.get("publication_status", "UNKNOWN")) if nss_out else "UNKNOWN"
    if pub_status == "VIM_FLAGGED" and status == "PASS":
        status = "WARN"

    return (
        VerificationCheck(
            name="neighbor_and_nss",
            label="Gaia Neighbor Blend & NSS Status",
            status=status,
            value=risk,
            threshold='No neighbor <2" (dG<4) or <1"',
            detail=f"{nb_detail}; NSS={pub_status}",
            metrics={
                "blend_risk": risk,
                "publication_status": pub_status,
                "n_neighbors": int(nb_out.get("n_neighbors", len(nb_out.get("neighbors") or []))) if nb_out else None,
                "nearest_sep_arcsec": nb_out.get("nearest_sep_arcsec") if nb_out else None,
                "nearest_delta_g": nb_out.get("nearest_delta_g") if nb_out else None,
            },
        ),
        nb_out,
        nss_out,
    )


def check_loto_and_posterior(
    loto_max_sigma: float | None,
    alias_dbic: float | None,
    *,
    ess: float | None = None,
) -> VerificationCheck:
    """Pillar 7: Leave-one-transit-out stability, periodogram alias clearance, and posterior ESS."""
    loto = float(loto_max_sigma) if loto_max_sigma is not None and np.isfinite(loto_max_sigma) else None
    alias = float(alias_dbic) if alias_dbic is not None and np.isfinite(alias_dbic) else None
    ess_f = float(ess) if ess is not None and np.isfinite(ess) else None

    if (
        (loto is not None and loto > 2.5)
        or (ess_f is not None and ess_f < 20.0)
        or (alias is not None and alias < 10.0)
    ):
        status = "FAIL"
    elif (loto is not None and loto > 1.5) or (ess_f is not None and ess_f < 50.0):
        status = "WARN"
    else:
        status = "PASS"

    parts = []
    if loto is not None:
        parts.append(f"LOTO={loto:.2f}s")
    if alias is not None:
        parts.append(f"alias_dBIC={alias:+.1f}")
    if ess_f is not None:
        parts.append(f"ESS={ess_f:.1f}")
    detail = ", ".join(parts) if parts else "No LOTO/ESS diagnostics supplied"

    return VerificationCheck(
        name="loto_and_posterior",
        label="LOTO Stability & Posterior Convergence",
        status=status,
        value=round(loto, 3) if loto is not None else None,
        threshold="LOTO <= 2.5s, alias_dBIC >= 10, ESS >= 20",
        detail=detail,
        metrics={
            "loto_max_sigma": round(loto, 4) if loto is not None else None,
            "alias_dbic": round(alias, 2) if alias is not None else None,
            "ess": round(ess_f, 1) if ess_f is not None else None,
        },
    )


def _opt_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if np.isfinite(f) else None


def check_multiwavelength_sed_var(
    mw_data: dict[str, Any] | None = None,
    *,
    bp_rp: float | None = None,
    classification: str | None = None,
) -> tuple[VerificationCheck, dict[str, Any] | None]:
    """Pillar 8: Multi-wavelength UV/IR SED excess, X-ray, eclipsing binary, and archival RV check."""
    if not isinstance(mw_data, dict):
        return (
            VerificationCheck(
                name="multiwavelength_sed_var",
                label="Multi-Wavelength SED & Variability",
                status="WARN",
                value="no_data",
                threshold="No EB on dark cand; no UV/IR/X-ray anomaly",
                detail="No multi-wavelength archive data cached",
                metrics={},
            ),
            None,
        )

    uv = mw_data.get("uv") or {}
    ir = mw_data.get("ir") or {}
    xray = mw_data.get("xray") or {}
    var = mw_data.get("variability") or {}
    spec = mw_data.get("spectroscopy") or {}

    bp_rp_f = _opt_float(bp_rp if bp_rp is not None else mw_data.get("bp_rp"))
    w1_mag = _opt_float(ir.get("w1_mag"))
    w2_mag = _opt_float(ir.get("w2_mag"))
    w1_w2 = _opt_float(ir.get("w1_minus_w2"))
    w2_w3 = _opt_float(ir.get("w2_minus_w3"))
    g_k = _opt_float(ir.get("g_minus_k"))
    j_k = _opt_float(ir.get("j_minus_k"))

    # AllWISE saturation guard: W1 < 8.0 or W2 < 7.0 saturates on naked-eye stars.
    wise_unsaturated = w1_mag is not None and w2_mag is not None and w1_mag >= 8.0 and w2_mag >= 7.0
    ir_excess = bool(
        wise_unsaturated and ((w1_w2 is not None and w1_w2 > 0.20) or (w2_w3 is not None and w2_w3 > 0.50))
    )

    excess_gk: float | None = None
    optical_ir_blend = False
    if g_k is not None and bp_rp_f is not None and 0.3 <= bp_rp_f <= 2.0:
        expected_gk = 1.85 * bp_rp_f - 0.05
        excess_gk = g_k - expected_gk
        optical_ir_blend = excess_gk > 0.60

    galex_matched = bool(uv.get("galex_matched"))
    fuv_nuv = _opt_float(uv.get("fuv_minus_nuv"))
    nuv_g = _opt_float(uv.get("nuv_minus_g"))
    uv_excess = bool(
        galex_matched
        and (
            (fuv_nuv is not None and fuv_nuv < 1.0)
            or (nuv_g is not None and bp_rp_f is not None and bp_rp_f > 0.6 and nuv_g < 2.5)
        )
    )

    xray_detected = bool(xray.get("matched"))
    is_eb = bool(var.get("is_eclipsing_binary"))
    sb9_matched = bool(spec.get("sb9_matched"))

    if is_eb and classification == "dark_compact_candidate":
        status = "FAIL"
    elif is_eb or xray_detected or ir_excess or optical_ir_blend or uv_excess:
        status = "WARN"
    else:
        status = "PASS"

    if is_eb:
        sed_interp = "eclipsing_binary_detected"
    elif uv_excess:
        sed_interp = "uv_excess_hot_wd_candidate"
    elif optical_ir_blend or ir_excess:
        sed_interp = "optical_ir_blend_excess"
    elif xray_detected:
        sed_interp = "xray_active_binary"
    elif classification == "dark_compact_candidate":
        sed_interp = "clean_photosphere_dark_consistent"
    else:
        sed_interp = "clean_photosphere"

    mw_out = dict(mw_data)
    mw_out["sed_interpretation"] = sed_interp
    mw_out["flags"] = {
        "wise_unsaturated": wise_unsaturated,
        "ir_excess": ir_excess,
        "optical_ir_blend": optical_ir_blend,
        "excess_gk": round(excess_gk, 3) if excess_gk is not None else None,
        "uv_excess": uv_excess,
        "xray_detected": xray_detected,
        "is_eclipsing_binary": is_eb,
        "sb9_matched": sb9_matched,
    }

    parts = [sed_interp]
    if j_k is not None:
        parts.append(f"J-Ks={j_k:+.2f}")
    if w1_w2 is not None:
        parts.append(f"W1-W2={w1_w2:+.3f}" + ("" if wise_unsaturated else " (sat)"))
    if excess_gk is not None:
        parts.append(f"d(G-Ks)={excess_gk:+.2f}")
    if xray_detected:
        parts.append(f"X-ray={xray.get('catalog') or 'yes'}")
    if is_eb:
        parts.append(f"EB={var.get('asassn_type') or 'TESS'}")
    if sb9_matched:
        parts.append("SB9")

    return (
        VerificationCheck(
            name="multiwavelength_sed_var",
            label="Multi-Wavelength SED & Variability",
            status=status,
            value=sed_interp,
            threshold="No EB on dark cand; no UV/IR/X-ray anomaly",
            detail="; ".join(parts),
            metrics=mw_out["flags"],
        ),
        mw_out,
    )


def _worst_status(*statuses: str) -> str:
    rank = {"PASS": 0, "WARN": 1, "FAIL": 2}
    return max(statuses, key=lambda s: rank.get(s, 0))


def check_rv_astro_consistency(
    result: OrbitResult,
    *,
    sb1_period: float | None = None,
    sb1_ecc: float | None = None,
    sb1_omega_deg: float | None = None,
) -> VerificationCheck:
    """Pillar 9: Cross-check astrometric elements against Gaia SB1 and/or epoch radial velocities."""
    p_sb1 = _opt_float(sb1_period)
    e_sb1 = _opt_float(sb1_ecc)
    w_sb1 = _opt_float(sb1_omega_deg)
    has_sb1 = p_sb1 is not None and p_sb1 > 0.0
    has_rv = isinstance(result, JointOrbitResult) and result.n_rv > 0

    if not has_sb1 and not has_rv:
        return VerificationCheck(
            name="rv_astro_consistency",
            label="RV & SB1 Orbit Consistency",
            status="PASS",
            value="N/A",
            threshold="|de| <= 0.35, dP/P <= 15%, rv_dBIC >= 0",
            detail="Astrometry-only orbit; no RV or SB1 cross-check available",
            metrics={},
        )

    statuses: list[str] = ["PASS"]
    parts: list[str] = []
    metrics: dict[str, Any] = {}
    val_out: float | str = "OK"

    if has_sb1 and p_sb1 is not None:
        dp_rel = abs(float(result.period) - p_sb1) / p_sb1
        metrics["sb1_dp_rel"] = round(dp_rel, 5)
        de_val: float | None = None
        if e_sb1 is not None:
            de_val = abs(float(result.eccentricity) - e_sb1)
            metrics["sb1_de"] = round(de_val, 4)
            val_out = round(de_val, 4)
        else:
            val_out = round(dp_rel, 4)
        if w_sb1 is not None and float(result.eccentricity) > 0.15:
            diff_w = abs(float(result.arg_periastron) - w_sb1) % 180.0
            domega = min(diff_w, 180.0 - diff_w)
            metrics["sb1_domega_deg"] = round(domega, 2)

        if dp_rel > 0.15 or (de_val is not None and de_val > 0.35):
            statuses.append("FAIL")
        elif dp_rel > 0.05 or (de_val is not None and de_val > 0.20):
            statuses.append("WARN")

        sb1_str = f"SB1 dP/P={100.0 * dp_rel:.2f}%"
        if de_val is not None:
            sb1_str += f", |de|={de_val:.3f}"
        parts.append(sb1_str)

    if isinstance(result, JointOrbitResult) and result.n_rv > 0:
        rv_dbic = float(result.rv_dbic_vs_const)
        k1 = float(result.semi_amplitude_kms)
        rv_rms = float(result.rv_rms_kms)
        rv_ratio = rv_rms / k1 if k1 > 1e-9 else float("inf")
        metrics["rv_dbic_vs_const"] = round(rv_dbic, 2)
        metrics["rv_rms_over_k1"] = round(rv_ratio, 4) if np.isfinite(rv_ratio) else None
        metrics["n_rv"] = int(result.n_rv)
        if not has_sb1:
            val_out = round(rv_ratio, 3) if np.isfinite(rv_ratio) else round(rv_dbic, 1)

        if rv_dbic < 0.0 or (rv_ratio > 1.0 and rv_dbic < 10.0):
            statuses.append("FAIL")
        elif rv_ratio > 0.50 or rv_dbic < 10.0:
            statuses.append("WARN")
        parts.append(f"RV(n={result.n_rv}) dBIC={rv_dbic:+.1f}, rms/K1={rv_ratio:.2f}")

    status = _worst_status(*statuses)
    return VerificationCheck(
        name="rv_astro_consistency",
        label="RV & SB1 Orbit Consistency",
        status=status,
        value=val_out,
        threshold="|de| <= 0.35, dP/P <= 15%, rv_dBIC >= 0",
        detail="; ".join(parts),
        metrics=metrics,
    )


def check_cmd_and_degeneracy(
    result: OrbitResult,
    *,
    phot_g_mean_mag: float | None = None,
    parallax_gaia: float | None = None,
    parallax_error_gaia: float | None = None,
    bp_rp: float | None = None,
    ag_gspphot: float | None = None,
    ebpminrp_gspphot: float | None = None,
    logg: float | None = None,
    posterior: dict[str, Any] | None = None,
    ess: float | None = None,
) -> VerificationCheck:
    """Pillar 10: CMD binary-sequence lift and parallax-orbit degeneracy check."""
    statuses: list[str] = ["PASS"]
    parts: list[str] = []
    metrics: dict[str, Any] = {}

    # Sub-check A: CMD binary-sequence lift against Pecaut & Mamajek single-star MS locus.
    g_mag = _opt_float(phot_g_mean_mag)
    plx_g = _opt_float(parallax_gaia if parallax_gaia is not None else result.parallax)
    bprp = _opt_float(bp_rp)
    ag = _opt_float(ag_gspphot) or 0.0
    ebr_raw = _opt_float(ebpminrp_gspphot)
    ebr = ebr_raw if ebr_raw is not None else (ag / 1.89)
    logg_f = _opt_float(logg)

    delta_mg: float | None = None
    if g_mag is not None and plx_g is not None and plx_g > 0.0 and bprp is not None:
        mg0 = g_mag + 5.0 * float(np.log10(plx_g / 100.0)) - ag
        bprp0 = bprp - ebr
        is_wd = mg0 > 10.0 + 2.6 * bprp0 and bprp0 < 1.5 and mg0 > 9.5
        if not is_wd and 0.0 <= bprp0 <= 3.5 and (logg_f is None or logg_f >= 3.8):
            mg_ms = float(np.interp(bprp0, _MS_BPRP, _MS_MG))
            delta_mg = mg0 - mg_ms
            metrics["cmd_delta_mg"] = round(delta_mg, 3)
            metrics["cmd_bp_rp0"] = round(bprp0, 3)
            metrics["cmd_mg0"] = round(mg0, 3)
            if logg_f is not None and logg_f >= 4.25 and delta_mg < -0.55:
                statuses.append("WARN")
            parts.append(f"dM_G={delta_mg:+.2f} mag")

    # Sub-check B: Parallax-orbit degeneracy (posterior correlation, sigma inflation, 1-yr alias).
    corr_plx_a0: float | None = None
    if isinstance(posterior, dict):
        pnames = posterior.get("param_names")
        cmat = posterior.get("correlation_matrix")
        if isinstance(pnames, list) and isinstance(cmat, list) and "parallax" in pnames and "semi_major_axis" in pnames:
            i_p = pnames.index("parallax")
            i_a = pnames.index("semi_major_axis")
            if i_p < len(cmat) and i_a < len(cmat[i_p]):
                c_val = _opt_float(cmat[i_p][i_a])
                if c_val is not None:
                    corr_plx_a0 = abs(c_val)
                    metrics["corr_plx_a0"] = round(corr_plx_a0, 4)

    plx_err_g = _opt_float(parallax_error_gaia)
    plx_err_ratio: float | None = None
    if plx_err_g is not None and plx_err_g > 0.0 and np.isfinite(result.parallax_error):
        plx_err_ratio = float(result.parallax_error) / plx_err_g
        metrics["plx_err_ratio"] = round(plx_err_ratio, 3)

    yr_frac = abs(float(result.period) - 365.25) / 365.25
    inc_err = float(result.inclination_error) if np.isfinite(result.inclination_error) else 0.0
    is_astro_only = not (isinstance(result, JointOrbitResult) and result.n_rv > 0)
    ess_f = _opt_float(ess)
    metrics["one_year_frac"] = round(yr_frac, 4)

    one_yr_degenerate = (
        is_astro_only
        and yr_frac < 0.02
        and (
            inc_err > 45.0
            or (plx_err_ratio is not None and plx_err_ratio > 3.5)
            or (ess_f is not None and ess_f < 100.0)
        )
    )
    if (
        (corr_plx_a0 is not None and corr_plx_a0 > 0.85)
        or (plx_err_ratio is not None and plx_err_ratio > 5.0)
        or one_yr_degenerate
    ):
        statuses.append("FAIL")
    elif (
        (corr_plx_a0 is not None and corr_plx_a0 > 0.70)
        or (plx_err_ratio is not None and plx_err_ratio > 3.5)
        or (is_astro_only and yr_frac < 0.02)
    ):
        statuses.append("WARN")

    if corr_plx_a0 is not None:
        parts.append(f"|corr(plx,a0)|={corr_plx_a0:.2f}")
    if plx_err_ratio is not None:
        parts.append(f"sig_plx_ratio={plx_err_ratio:.2f}x")
    if is_astro_only and yr_frac < 0.02:
        parts.append(f"1yr_dist={100.0 * yr_frac:.2f}% (sig_i={inc_err:.1f}deg)")

    status = _worst_status(*statuses)
    val_out: float | str = (
        round(plx_err_ratio, 2)
        if plx_err_ratio is not None
        else (
            round(corr_plx_a0, 3) if corr_plx_a0 is not None else (round(delta_mg, 2) if delta_mg is not None else "OK")
        )
    )
    return VerificationCheck(
        name="cmd_and_degeneracy",
        label="CMD Binary-Lift & Parallax Degeneracy",
        status=status,
        value=val_out,
        threshold="|corr| <= 0.85, sig_plx_ratio <= 5x, no 1yr degen",
        detail="; ".join(parts) if parts else "No CMD or parallax-orbit degeneracy detected",
        metrics=metrics,
    )


def verify_discovery(
    df_astro: pd.DataFrame,
    result: OrbitResult,
    *,
    clip_sigma: float = 3.0,
    transit_clip_sigma: float | None = None,
    ipd_harmonic: float | None = None,
    rv_confirmed: bool = False,
    sb1_period: float | None = None,
    sb1_omega_deg: float | None = None,
    m1: float | None = None,
    m2_dyn: float | None = None,
    dilution_ratio: float | None = None,
    loto_max_sigma: float | None = None,
    alias_dbic: float | None = None,
    ess: float | None = None,
    neighbor_data: dict[str, Any] | None = None,
    nss_data: dict[str, Any] | None = None,
    multiwavelength_data: dict[str, Any] | None = None,
    bp_rp: float | None = None,
    logg: float | None = None,
    e_sb1: float | None = None,
    phot_g_mean_mag: float | None = None,
    parallax_gaia: float | None = None,
    parallax_error_gaia: float | None = None,
    ag_gspphot: float | None = None,
    ebpminrp_gspphot: float | None = None,
    posterior: dict[str, Any] | None = None,
    include_multiwavelength: bool = False,
    include_extended_pillars: bool = False,
    base_classification: str | None = None,
) -> VerificationReport:
    """Run 7, 8, or all 10 verification pillars on an astrometric/triple/joint orbit fit."""
    if {"t", "w", "err", "theta"}.issubset(df_astro.columns) and "transit_id" not in df_astro.columns:
        dt = df_astro.copy()
    else:
        dt = transit_normal_points(df_astro, clip_sigma=clip_sigma)

    gap = _max_phase_gap(dt["t"].values.astype(float), result.period)
    c1 = check_scan_law_alias(result.period, gap, rv_confirmed=rv_confirmed, sb1_period=sb1_period)
    c2 = check_scan_angle_psf(dt, result, ipd_harmonic=ipd_harmonic)
    c3 = check_oos_cv(dt, result)
    c4 = check_residual_diagnostics(dt, result)
    c5, dark_excl = check_dark_companion_exclusion(
        result,
        m1=m1,
        m2_dyn=m2_dyn,
        dilution_ratio=dilution_ratio,
        logg=logg,
        e_sb1=e_sb1,
    )
    c6, nb_out, nss_out = check_neighbor_and_nss(neighbor_data=neighbor_data, nss_data=nss_data)
    c7 = check_loto_and_posterior(loto_max_sigma, alias_dbic, ess=ess)

    comp_class = base_classification
    if dark_excl is not None:
        if dark_excl.get("is_dark_compact"):
            comp_class = "dark_compact_candidate"
        elif comp_class in ("dark_compact_candidate", "dark_companion"):
            comp_class = "stellar_or_wd_binary"

    checks = [c1, c2, c3, c4, c5, c6, c7]
    mw_out: dict[str, Any] | None = None
    if multiwavelength_data is not None or include_multiwavelength:
        c8, mw_out = check_multiwavelength_sed_var(
            multiwavelength_data,
            bp_rp=bp_rp,
            classification=comp_class,
        )
        checks.append(c8)

    if include_extended_pillars or include_multiwavelength:
        c9 = check_rv_astro_consistency(
            result,
            sb1_period=sb1_period,
            sb1_ecc=e_sb1,
            sb1_omega_deg=sb1_omega_deg,
        )
        c10 = check_cmd_and_degeneracy(
            result,
            phot_g_mean_mag=phot_g_mean_mag,
            parallax_gaia=parallax_gaia,
            parallax_error_gaia=parallax_error_gaia,
            bp_rp=bp_rp,
            ag_gspphot=ag_gspphot,
            ebpminrp_gspphot=ebpminrp_gspphot,
            logg=logg,
            posterior=posterior,
            ess=ess,
        )
        checks.extend([c9, c10])

    n_pass = sum(1 for c in checks if c.status == "PASS")
    n_warn = sum(1 for c in checks if c.status == "WARN")
    n_fail = sum(1 for c in checks if c.status == "FAIL")
    overall = "FAIL" if n_fail > 0 else ("WARN" if n_warn > 0 else "PASS")

    return VerificationReport(
        overall_status=overall,
        n_pass=n_pass,
        n_warn=n_warn,
        n_fail=n_fail,
        checks=checks,
        dark_exclusion=dark_excl,
        neighbor_blend=nb_out,
        nss_status=nss_out,
        multiwavelength=mw_out,
        companion_class=comp_class,
    )


def generate_adversarial_datasets(
    dt_template: pd.DataFrame,
    *,
    seed: int = 202607,
) -> dict[str, tuple[pd.DataFrame, str]]:
    """Build 6 synthetic adversarial false-positive transit tables on a real Gaia cadence."""
    rng = np.random.default_rng(seed)
    t = dt_template["t"].values.astype(float)
    theta = dt_template["theta"].values.astype(float)
    err = np.full(len(dt_template), 0.04, dtype=float)
    base_cols = single_star_columns(dt_template)
    true_base = np.array([0.0, 0.0, 3.0, 5.0, -4.0], dtype=float)
    w_base = base_cols @ true_base

    def _make_df(w_vals: np.ndarray, *, custom_theta: np.ndarray | None = None) -> pd.DataFrame:
        out = dt_template.copy()
        if custom_theta is not None:
            out["theta"] = custom_theta
        out["w"] = w_vals
        out["err"] = err
        return out

    # 1. Pure scan-angle cos(2*psi) elliptical-PSF blend artifact.
    w_cos2 = w_base + 0.45 * np.cos(2.0 * theta) + 0.25 * np.sin(2.0 * theta) + rng.normal(0.0, err)

    # 2. Pure Gaia 63.0-day precession-period systematic alias.
    phase63 = 2.0 * np.pi * (t * DAYS_PER_YEAR) / 63.0
    w_prec = (
        w_base + 0.40 * np.cos(phase63) * np.cos(theta) + 0.35 * np.sin(phase63) * np.sin(theta) + rng.normal(0.0, err)
    )

    # 3. Single-epoch catastrophic outlier glitch on a single star.
    w_glitch = w_base + rng.normal(0.0, err)
    w_glitch[len(w_glitch) // 2] += 1.2

    # 4. Unmodeled secular acceleration drift on top of an inner binary (forces correlated residuals in 12p fit).
    ph_in = 2.0 * np.pi * (t * DAYS_PER_YEAR) / 350.0
    w_drift = (
        w_base
        + 0.35 * np.cos(ph_in) * np.cos(theta)
        + 0.35 * np.sin(ph_in) * np.sin(theta)
        + 0.18 * (t**2) * np.cos(theta)
        - 0.14 * (t**2) * np.sin(theta)
        + rng.normal(0.0, err)
    )

    # 5. 1-year parallax-orbit alias (P = 365.25 d, e = 0.05, nearly face-on i = 172 deg).
    ti_1yr = thiele_innes(0.45, 172.0, 40.0, 80.0)
    mat_1yr = design(dt_template, 365.25, 0.05, 100.0, base=base_cols)
    w_1yr = mat_1yr @ np.concatenate([true_base, ti_1yr]) + rng.normal(0.0, err)

    # 6. One-sided scan-angle coverage (all transits confined within [-12 deg, +12 deg], R_2psi ~ 0.96).
    theta_1d = rng.uniform(np.radians(-12.0), np.radians(12.0), size=len(dt_template))
    dt_1d_tmp = _make_df(w_base, custom_theta=theta_1d)
    base_1d = single_star_columns(dt_1d_tmp)
    ti_1d = thiele_innes(0.40, 65.0, 30.0, 75.0)
    mat_1d = design(dt_1d_tmp, 220.0, 0.25, 50.0, base=base_1d)
    w_1d = mat_1d @ np.concatenate([true_base, ti_1d]) + rng.normal(0.0, err)

    return {
        "cos2psi_psf_blend": (_make_df(w_cos2), "Elliptical PSF / unresolved blend cos(2*psi) artifact"),
        "precession_63d_alias": (_make_df(w_prec), "Gaia 63.0 d scanning-law precession alias"),
        "single_epoch_glitch": (_make_df(w_glitch), "Single-transit catastrophic astrometric glitch"),
        "unmodeled_secular_drift": (_make_df(w_drift), "Unmodeled quadratic+cubic secular acceleration drift"),
        "one_year_parallax_alias": (_make_df(w_1yr), "1-year parallactic-orbit degeneracy (P=365.25 d, face-on)"),
        "one_sided_scan_angle": (
            _make_df(w_1d, custom_theta=theta_1d),
            "One-sided scan-angle coverage (R_2psi >= 0.85)",
        ),
    }


def run_adversarial_stress_test(
    dt_template: pd.DataFrame,
    *,
    seed: int = 202607,
) -> dict[str, Any]:
    """Fit and verify all 6 synthetic adversarial false positives; all 6 must FAIL."""
    datasets = generate_adversarial_datasets(dt_template, seed=seed)
    cases: list[dict[str, Any]] = []
    n_rejected = 0
    for name, (dt_adv, desc) in datasets.items():
        res = fit_orbit(dt_adv, min_period=15.0, max_period=2500.0)
        rep = verify_discovery(
            dt_adv,
            res,
            neighbor_data={"blend_risk": "NONE", "n_neighbors": 0, "neighbors": []},
            nss_data={"publication_status": "UNMODELED"},
            parallax_error_gaia=0.015,
            alias_dbic=100.0,
            include_extended_pillars=True,
        )
        failed_pillars = [c.name for c in rep.checks if c.status == "FAIL"]
        rejected = rep.overall_status == "FAIL"
        if rejected:
            n_rejected += 1
        cases.append(
            {
                "name": name,
                "description": desc,
                "fitted_period_d": round(float(res.period), 2),
                "fitted_a0_mas": round(float(res.semi_major_axis), 3),
                "overall_status": rep.overall_status,
                "rejected": rejected,
                "failed_pillars": failed_pillars,
                "n_pass": rep.n_pass,
                "n_warn": rep.n_warn,
                "n_fail": rep.n_fail,
            }
        )
    return {
        "n_adversarial": len(cases),
        "n_rejected": n_rejected,
        "fp_pass_rate": round(1.0 - n_rejected / max(len(cases), 1), 4),
        "cases": cases,
    }
