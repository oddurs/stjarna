"""Shared synthetic dataset generator for integration tests."""

from __future__ import annotations

import numpy as np
import pandas as pd

from starnoodle import thiele_innes
from starnoodle.orbit import DAYS_PER_YEAR, design


def make_synthetic_dataset(
    *,
    seed: int,
    true: dict[str, float],
    n_transits: int = 80,
    ccds_per_transit: int = 9,
    baseline_years: float = 5.0,
    ccd_err_mas: float = 0.08,
    transit_jitter_mas: float = 0.0,
    ccd_glitches: int = 0,
    bad_transits: int = 0,
) -> pd.DataFrame:
    """Generate synthetic Gaia-like epoch astrometry for a Keplerian orbit."""
    rng = np.random.default_rng(seed)
    half = baseline_years / 2.0
    t_tr = np.sort(rng.uniform(-half, half, n_transits))
    theta_tr = rng.uniform(-np.pi, np.pi, n_transits)
    f_al_tr = rng.uniform(-0.85, 0.85, n_transits)

    rows = []
    for idx in range(n_transits):
        for ccd in range(ccds_per_transit):
            t = t_tr[idx] + ccd * (4.86 / (86400.0 * DAYS_PER_YEAR))
            rows.append((t, theta_tr[idx], f_al_tr[idx], 0.0, ccd_err_mas, idx))
    df = pd.DataFrame(rows, columns=["t", "theta", "f_al", "w", "err", "transit_id"])

    ti = thiele_innes(
        true["semi_major_axis"],
        true["inclination"],
        true["arg_periastron"],
        true["pos_ascending_node"],
    )
    coef_true = np.array([0.4, -0.3, true["parallax"], true["pmra"], true["pmdec"], *ti])
    mat = design(df, true["period"], true["eccentricity"], true["t_periastron"])
    noise = rng.normal(0.0, df.err.values)
    if transit_jitter_mas > 0.0:
        tr_noise = rng.normal(0.0, transit_jitter_mas, n_transits)
        noise = noise + tr_noise[df["transit_id"].values]
    w = mat @ coef_true + noise

    if ccd_glitches > 0:
        glitch_idx = rng.choice(len(df), size=ccd_glitches, replace=False)
        w[glitch_idx] += rng.choice([-1.0, 1.0], size=ccd_glitches) * rng.uniform(1.5, 4.0, size=ccd_glitches)

    if bad_transits > 0:
        bad_tids = rng.choice(n_transits, size=bad_transits, replace=False)
        for tid in bad_tids:
            mask = df["transit_id"].values == tid
            w[mask] += rng.choice([-1.0, 1.0]) * 0.8

    df["w"] = w
    return df
