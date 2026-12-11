"""Keplerian orbital mechanics, Campbell/Thiele-Innes transforms, and mass-function solvers."""

from __future__ import annotations

from typing import overload

import numpy as np
from scipy.optimize import brentq

DAYS_PER_YEAR = 365.25
AU_PER_DAY_TO_KM_S = 149597870.7 / 86400.0
GM_SUN_KM3_S2 = 1.3271244e11
ELEMENTS = (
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
)


def eccentric_anomaly(t_days: np.ndarray, period: float, ecc: float | np.ndarray, t_peri: float) -> np.ndarray:
    """Solve Kepler's equation E - e*sin(E) = M via Halley's method on wrapped M."""
    mean = (2.0 * np.pi * (t_days - t_peri) / period + np.pi) % (2.0 * np.pi) - np.pi
    e_anom = mean + ecc * np.sin(mean) + 0.5 * ecc**2 * np.sin(2.0 * mean)
    for _ in range(25):
        s, c = np.sin(e_anom), np.cos(e_anom)
        f = e_anom - ecc * s - mean
        fp = 1.0 - ecc * c
        step = f / (fp - 0.5 * f * ecc * s / fp)
        e_anom -= step
        if float(np.max(np.abs(step))) < 1e-13:
            break
    return e_anom


def kepler_xy(
    t_days: np.ndarray, period: float, ecc: float | np.ndarray, t_peri: float
) -> tuple[np.ndarray, np.ndarray]:
    """Unit elliptical coordinates (X, Y)."""
    e_anom = eccentric_anomaly(t_days, period, ecc, t_peri)
    return np.cos(e_anom) - ecc, np.sqrt(1.0 - ecc**2) * np.sin(e_anom)


def kepler_xy_derivs(
    t_days: np.ndarray, period: float, ecc: float, t_peri: float
) -> tuple[
    np.ndarray,
    np.ndarray,
    tuple[np.ndarray, np.ndarray],
    tuple[np.ndarray, np.ndarray],
    tuple[np.ndarray, np.ndarray],
]:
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


def campbell(a, b, f, g):
    """Thiele-Innes constants to (a0 mas, inclination deg, omega deg, Omega deg), Omega in [0, 180)."""
    u = (a * a + b * b + f * f + g * g) / 2.0
    v = a * g - b * f
    a0 = np.sqrt(u + np.sqrt(np.maximum(0.0, (u + v) * (u - v))))
    w_plus_o = np.arctan2(b - f, a + g)
    w_minus_o = np.arctan2(-b - f, a - g)
    omega, node = (w_plus_o + w_minus_o) / 2.0, (w_plus_o - w_minus_o) / 2.0
    flip = (node % (2.0 * np.pi)) >= np.pi
    node, omega = (node + np.pi * flip) % (2.0 * np.pi), (omega + np.pi * flip) % (2.0 * np.pi)
    inc = np.arccos(np.clip(v / np.maximum(a0**2, 1e-30), -1.0, 1.0))
    return a0, np.degrees(inc), np.degrees(omega), np.degrees(node)


def thiele_innes(a0: float, inc: float, omega: float, node: float) -> tuple[float, float, float, float]:
    """Campbell elements (a0 mas, inc deg, omega deg, Omega deg) to Thiele-Innes (A, B, F, G)."""
    i, w, o = np.radians([inc, omega, node])
    return (
        float(a0 * (np.cos(w) * np.cos(o) - np.sin(w) * np.sin(o) * np.cos(i))),
        float(a0 * (np.cos(w) * np.sin(o) + np.sin(w) * np.cos(o) * np.cos(i))),
        float(a0 * (-np.sin(w) * np.cos(o) - np.cos(w) * np.sin(o) * np.cos(i))),
        float(a0 * (-np.sin(w) * np.sin(o) + np.cos(w) * np.cos(o) * np.cos(i))),
    )


def circ_diff(a, b, period: float):
    """Signed circular difference a - b wrapped to [-period/2, period/2)."""
    return (a - b + period / 2.0) % period - period / 2.0


def circ_std(deg: np.ndarray, period: float = 360.0) -> float:
    """Circular standard deviation in degrees for angles modulo period."""
    ang = np.radians(deg) * 360.0 / period
    resultant = np.clip(np.hypot(np.mean(np.sin(ang)), np.mean(np.cos(ang))), 1e-15, 1.0)
    return float(np.degrees(np.sqrt(-2.0 * np.log(resultant))) * period / 360.0)


def align_omega_node(omega, node, ref_node):
    """Shift (omega, node) by 180 deg together when node crosses the 0/180 astrometric branch cut."""
    flip = np.abs(circ_diff(node, ref_node, 360.0)) > 90.0
    return (omega + 180.0 * flip) % 360.0, (node + 180.0 * flip) % 360.0


def _campbell_jacobian(a: float, b: float, f: float, g: float) -> tuple[np.ndarray, np.ndarray]:
    """Return Campbell elements (a0, inc, omega, node) and their 4x4 Jacobian w.r.t. (A, B, F, G)."""
    vals = np.array(campbell(a, b, f, g), dtype=float)
    abfg = np.array([a, b, f, g], dtype=float)
    eps = 1e-7 * max(float(vals[0]), 1e-6)
    jac = np.empty((4, 4), dtype=float)
    for k in range(4):
        step = np.zeros(4, dtype=float)
        step[k] = eps
        plus = np.array(campbell(*(abfg + step)), dtype=float)
        minus = np.array(campbell(*(abfg - step)), dtype=float)
        plus[2], plus[3] = align_omega_node(plus[2], plus[3], vals[3])
        minus[2], minus[3] = align_omega_node(minus[2], minus[3], vals[3])
        diff = plus - minus
        diff[2] = circ_diff(plus[2], minus[2], 360.0)
        diff[3] = circ_diff(plus[3], minus[3], 180.0)
        jac[:, k] = diff / (2.0 * eps)
    return vals, jac


def astrometric_mass_function(a0_mas, plx_mas, period_days):
    """Astrometric mass function f_M = (a0 / plx)^3 / (P / yr)^2 in solar masses."""
    a0_arr = np.asarray(a0_mas, dtype=float)
    plx_arr = np.asarray(plx_mas, dtype=float)
    per_arr = np.asarray(period_days, dtype=float)
    is_scalar = a0_arr.ndim == 0 and plx_arr.ndim == 0 and per_arr.ndim == 0
    valid = (
        np.isfinite(a0_arr)
        & np.isfinite(plx_arr)
        & np.isfinite(per_arr)
        & (a0_arr >= 0.0)
        & (plx_arr > 0.0)
        & (per_arr > 0.0)
    )
    if is_scalar and not bool(valid):
        raise ValueError("a0_mas must be >= 0 and plx_mas, period_days must be finite and > 0")
    safe_plx = np.where(valid, plx_arr, 1.0)
    safe_per = np.where(valid, per_arr, 1.0)
    safe_a0 = np.where(valid, a0_arr, 0.0)
    res = np.where(valid, (safe_a0 / safe_plx) ** 3 / (safe_per / DAYS_PER_YEAR) ** 2, np.nan)
    return float(res) if is_scalar else res


@overload
def companion_mass(f_m: float, m1: float, f_m_err: None = None, m1_err: None = None) -> float: ...


@overload
def companion_mass(
    f_m: float, m1: float, f_m_err: float | None = ..., m1_err: float | None = ...
) -> tuple[float, float]: ...


def companion_mass(
    f_m: float,
    m1: float,
    f_m_err: float | None = None,
    m1_err: float | None = None,
) -> float | tuple[float, float]:
    """Solve M2^3 / (M1 + M2)^2 = f_M for dark companion mass M2 (in M_sun).

    When f_m_err or m1_err is provided, returns (m2, m2_err) via exact implicit differentiation.
    Otherwise returns m2 as a float.
    """
    if not (np.isfinite(f_m) and np.isfinite(m1)):
        raise ValueError("f_m and m1 must be finite")
    if f_m < 0.0 or m1 < 0.0:
        raise ValueError("f_m and m1 must be non-negative")
    if f_m_err is not None and (not np.isfinite(f_m_err) or f_m_err < 0.0):
        raise ValueError("f_m_err must be finite and non-negative")
    if m1_err is not None and (not np.isfinite(m1_err) or m1_err < 0.0):
        raise ValueError("m1_err must be finite and non-negative")

    want_err = f_m_err is not None or m1_err is not None
    if f_m == 0.0:
        if not want_err:
            return 0.0
        if m1 == 0.0:
            return 0.0, float(f_m_err or 0.0)
        return 0.0, float("inf") if (f_m_err or 0.0) > 0.0 else 0.0

    if m1 == 0.0:
        m2 = float(f_m)
    else:
        lo = max(f_m, (f_m * m1**2) ** (1.0 / 3.0))
        hi = max(lo * 2.0, f_m + 2.0 * m1)
        while hi**3 - f_m * (m1 + hi) ** 2 < 0.0:
            hi *= 2.0
        m2 = float(brentq(lambda x: x**3 - f_m * (m1 + x) ** 2, lo, hi, xtol=1e-15, rtol=1e-14))

    if not want_err:
        return m2

    denom = 3.0 * m1 + m2
    dm2_dfm = (m2 / f_m) * (m1 + m2) / denom
    dm2_dm1 = (2.0 * m2) / denom
    err = float(np.hypot(dm2_dfm * (f_m_err or 0.0), dm2_dm1 * (m1_err or 0.0)))
    return m2, err
