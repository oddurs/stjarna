"""Target harvest priority scoring from Gaia TAP metadata and local fetch state."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np


def _get_field(target: Mapping[str, object] | object, key: str) -> object:
    if isinstance(target, Mapping):
        return target.get(key)
    try:
        return target[key]  # handles sqlite3.Row / pandas.Series
    except (KeyError, TypeError, IndexError):
        return getattr(target, key, None)


def _finite_float(value: object) -> float | None:
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if np.isfinite(num) else None


def score_target_priority(
    target: Mapping[str, object] | object,
    *,
    has_astro: bool = False,
    has_rv: bool = False,
) -> float:
    """Compute a harvest priority score from TAP metadata and local fetch state.

    Gives a large operational bonus (+100) to half-fetched pairs (already has astro and needs
    RV, or vice versa), rewards strong RV variability, astrometric excess, proximity, and
    visibility periods, and penalizes dirty/resolved PSFs.
    """
    score = 0.0

    # Operational bonus: finishing an already half-fetched Astro+RV pair has highest leverage.
    if bool(has_astro) != bool(has_rv):
        score += 100.0

    ruwe = _finite_float(_get_field(target, "ruwe"))
    if ruwe is not None and ruwe > 1.0:
        score += min(20.0, 4.0 * (ruwe - 1.0))

    excess = _finite_float(_get_field(target, "astrometric_excess_noise"))
    if excess is not None and excess > 0.0:
        score += min(15.0, 10.0 * excess)

    rv_gof = _finite_float(_get_field(target, "rv_renormalised_gof"))
    if rv_gof is not None and rv_gof > 0.0:
        score += min(30.0, 10.0 * float(np.log1p(rv_gof)))

    rv_err = _finite_float(_get_field(target, "radial_velocity_error"))
    if rv_err is not None and rv_err > 0.0:
        score += min(25.0, 2.0 * rv_err)

    parallax = _finite_float(_get_field(target, "parallax"))
    if parallax is not None and parallax > 0.0:
        score += min(25.0, 8.0 * float(np.log1p(parallax)))

    niche_raw = _get_field(target, "niche")
    niche = str(niche_raw).strip().lower() if niche_raw is not None else ""
    if "exoplanet" in niche and parallax is not None and parallax >= 15.0:
        score += 10.0
    elif "dark" in niche and rv_err is not None and rv_err >= 5.0:
        score += 10.0

    ipd_harm = _finite_float(_get_field(target, "ipd_gof_harmonic_amplitude"))
    if ipd_harm is not None:
        if ipd_harm >= 0.15:
            score -= 40.0
        elif ipd_harm >= 0.05:
            score -= 5.0

    ipd_mpk = _finite_float(_get_field(target, "ipd_frac_multi_peak"))
    if ipd_mpk is not None and ipd_mpk > 0.0:
        score -= 30.0

    ipd_odd = _finite_float(_get_field(target, "ipd_frac_odd_win"))
    if ipd_odd is not None and ipd_odd > 0.0:
        score -= 20.0

    vis_per = _finite_float(_get_field(target, "visibility_periods_used"))
    if vis_per is not None:
        if vis_per >= 40.0:
            score += 10.0
        elif vis_per >= 25.0:
            score += 4.0

    # Clean-orbit sweet spot calibrated on screened Gaia DR4 stars.
    if ruwe is not None and 1.5 <= ruwe <= 4.0 and excess is not None and 0.15 <= excess <= 0.50:
        score += 8.0

    return round(float(score), 4)
