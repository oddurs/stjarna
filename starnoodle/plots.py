"""Publication-grade zero-dependency pure-Python SVG diagnostic plots for Gaia DR4 orbits."""

from __future__ import annotations

from html import escape
from pathlib import Path

import numpy as np
import pandas as pd

from starnoodle.solvers.astrometry import (
    OrbitResult,
    OrbitWithAccelResult,
    acceleration_columns,
    design,
    linear_fit,
    single_star_columns,
    transit_normal_points,
)
from starnoodle.solvers.kepler import DAYS_PER_YEAR, kepler_xy, thiele_innes
from starnoodle.solvers.radial_velocity import JointOrbitResult, radial_velocity_model


def _scale(val: float, lo: float, hi: float, px0: float, px1: float) -> float:
    if hi == lo:
        return 0.5 * (px0 + px1)
    return px0 + (val - lo) / (hi - lo) * (px1 - px0)


def _polyline(points: list[tuple[float, float]], *, stroke: str, width: float = 1.8, dash: str = "") -> str:
    pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<polyline fill="none" stroke="{stroke}" stroke-width="{width}"{dash_attr} points="{pts}" />'


def _axes_box(
    x0: float,
    y0: float,
    w: float,
    h: float,
    *,
    title: str | None,
    xlabel: str | None,
    ylabel: str,
    x_ticks: list[tuple[float, str]],
    y_ticks: list[tuple[float, str]],
    x_lo: float,
    x_hi: float,
    y_lo: float,
    y_hi: float,
    invert_x: bool = False,
    show_x_labels: bool = True,
) -> list[str]:
    els: list[str] = []
    els.append(
        f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:.1f}" height="{h:.1f}" '
        f'fill="#f8fafc" stroke="#94a3b8" stroke-width="1" />'
    )
    if title:
        els.append(
            f'<text x="{x0 + w / 2:.1f}" y="{y0 - 9:.1f}" text-anchor="middle" '
            f'font-size="11.5" font-weight="600" fill="#0f172a">{escape(title)}</text>'
        )
    if xlabel:
        els.append(
            f'<text x="{x0 + w / 2:.1f}" y="{y0 + h + 30:.1f}" text-anchor="middle" '
            f'font-size="10.5" fill="#334155">{escape(xlabel)}</text>'
        )
    els.append(
        f'<text x="{x0 - 42:.1f}" y="{y0 + h / 2:.1f}" text-anchor="middle" '
        f'font-size="10.5" fill="#334155" transform="rotate(-90 {x0 - 42:.1f} {y0 + h / 2:.1f})">{escape(ylabel)}</text>'
    )
    for xv, lbl in x_ticks:
        px = _scale(xv, x_hi, x_lo, x0, x0 + w) if invert_x else _scale(xv, x_lo, x_hi, x0, x0 + w)
        els.append(
            f'<line x1="{px:.1f}" y1="{y0:.1f}" x2="{px:.1f}" y2="{y0 + h:.1f}" stroke="#e2e8f0" stroke-width="1" />'
        )
        if show_x_labels:
            els.append(
                f'<text x="{px:.1f}" y="{y0 + h + 14:.1f}" text-anchor="middle" font-size="9.5" fill="#475569">{escape(lbl)}</text>'
            )
    for yv, lbl in y_ticks:
        py = _scale(yv, y_lo, y_hi, y0 + h, y0)
        els.append(
            f'<line x1="{x0:.1f}" y1="{py:.1f}" x2="{x0 + w:.1f}" y2="{py:.1f}" stroke="#e2e8f0" stroke-width="1" />'
        )
        els.append(
            f'<text x="{x0 - 6:.1f}" y="{py + 3.2:.1f}" text-anchor="end" font-size="9.5" fill="#475569">{escape(lbl)}</text>'
        )
    return els


def _nice_ticks(lo: float, hi: float, n: int = 5) -> list[tuple[float, str]]:
    vals = np.linspace(lo, hi, n)
    span = abs(hi - lo)
    fmt = "{:.2f}" if span < 2.0 else ("{:.1f}" if span < 20.0 else "{:.0f}")
    return [(float(v), fmt.format(v)) for v in vals]


def _residual_subpanel(
    x0: float,
    y0: float,
    w: float,
    h: float,
    phases: np.ndarray,
    z_vals: np.ndarray,
    *,
    xlabel: str,
    color: str,
) -> list[str]:
    z_lim = max(3.8, min(8.0, float(np.max(np.abs(z_vals))) * 1.18)) if len(z_vals) > 0 else 4.0
    ticks_y = [(-3.0, "-3"), (0.0, "0"), (3.0, "+3")]
    els = _axes_box(
        x0,
        y0,
        w,
        h,
        title=None,
        xlabel=xlabel,
        ylabel="(O-C)/sigma",
        x_ticks=[(0.0, "0.0"), (0.25, "0.25"), (0.5, "0.5"), (0.75, "0.75"), (1.0, "1.0")],
        y_ticks=ticks_y,
        x_lo=0.0,
        x_hi=1.0,
        y_lo=-z_lim,
        y_hi=z_lim,
    )
    # 1-sigma shaded band and 3-sigma dashed limits
    y_p1 = _scale(1.0, -z_lim, z_lim, y0 + h, y0)
    y_m1 = _scale(-1.0, -z_lim, z_lim, y0 + h, y0)
    els.append(
        f'<rect x="{x0:.1f}" y="{y_p1:.2f}" width="{w:.1f}" height="{y_m1 - y_p1:.2f}" fill="#e2e8f0" opacity="0.45" />'
    )
    y_zero = _scale(0.0, -z_lim, z_lim, y0 + h, y0)
    els.append(
        f'<line x1="{x0:.1f}" y1="{y_zero:.2f}" x2="{x0 + w:.1f}" y2="{y_zero:.2f}" stroke="#64748b" stroke-width="1" />'
    )
    for lvl in (-3.0, 3.0):
        yl = _scale(lvl, -z_lim, z_lim, y0 + h, y0)
        els.append(
            f'<line x1="{x0:.1f}" y1="{yl:.2f}" x2="{x0 + w:.1f}" y2="{yl:.2f}" '
            f'stroke="#dc2626" stroke-width="0.9" stroke-dasharray="3,3" opacity="0.7" />'
        )
    for ph, zv in zip(phases, z_vals, strict=True):
        px = _scale(float(ph), 0.0, 1.0, x0, x0 + w)
        zc = float(np.clip(zv, -z_lim * 0.96, z_lim * 0.96))
        py = _scale(zc, -z_lim, z_lim, y0 + h, y0)
        els.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="2.2" fill="{color}" />')
    return els


def render_discovery_svg(
    df_astro: pd.DataFrame,
    result: OrbitResult,
    *,
    source_id: int | str,
    title: str | None = None,
    designation: str | None = None,
    custom_name: str | None = None,
    df_rv: pd.DataFrame | None = None,
    clip_sigma: float | None = 3.0,
    transit_clip_sigma: float | None = 3.0,
) -> str:
    """Render a publication-grade 2-panel (or 3-panel with RV) SVG with normalized sigma residual strips."""
    has_rv = df_rv is not None and len(df_rv) > 0
    n_panels = 3 if has_rv else 2
    panel_w = 310.0
    main_h = 190.0
    sub_gap = 12.0
    sub_h = 72.0
    full_h = main_h + sub_gap + sub_h
    gap = 68.0
    margin_l, margin_r, margin_t, margin_b = 58.0, 26.0, 62.0, 46.0
    total_w = margin_l + n_panels * panel_w + (n_panels - 1) * gap + margin_r
    total_h = margin_t + full_h + margin_b

    if title:
        header = title
    else:
        hdr_parts = [p for p in (designation, custom_name, f"Gaia DR4 {source_id}") if p]
        header = " · ".join(hdr_parts)
    sub_parts = [
        f"P={result.period:.2f} +/- {result.period_error:.2f} d",
        f"e={result.eccentricity:.3f}",
        f"a0={result.semi_major_axis:.3f} mas",
        f"i={result.inclination:.1f} deg",
        f"Tp={result.t_periastron:.1f} d",
        f"TUWE {result.tuwe_single:.1f}->{result.tuwe_orbit:.2f}",
        f"dBIC_j={result.dbic_vs_jerk:.1f}",
    ]
    if isinstance(result, JointOrbitResult):
        sub_parts.append(f"K1={result.semi_amplitude_kms:.1f} km s^-1")
    if isinstance(result, OrbitWithAccelResult):
        sub_parts.append(f"acc={result.accel_mag:.2f} mas yr^-2")
    subtitle = " | ".join(sub_parts)

    svg: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{int(total_w)}" height="{int(total_h)}" '
        f'viewBox="0 0 {int(total_w)} {int(total_h)}" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif">',
        f'<rect width="{int(total_w)}" height="{int(total_h)}" fill="#ffffff" />',
        f'<text x="{margin_l:.1f}" y="22" font-size="14.5" font-weight="700" fill="#0f172a">{escape(header)}</text>',
        f'<text x="{margin_l:.1f}" y="40" font-size="10.5" fill="#475569">{escape(subtitle)}</text>',
    ]

    # --- Panel 1: Sky-plane Keplerian ellipse (dRA* vs dDec in mas) ---
    p1_x = margin_l
    p1_y = margin_t
    aa, bb, ff, gg = thiele_innes(
        result.semi_major_axis, result.inclination, result.arg_periastron, result.pos_ascending_node
    )
    phase_grid = np.linspace(0.0, 1.0, 241)
    t_grid = result.t_periastron + phase_grid * result.period
    xg, yg = kepler_xy(t_grid, result.period, result.eccentricity, result.t_periastron)
    ra_mas = bb * xg + gg * yg
    dec_mas = aa * xg + ff * yg
    lim = max(float(np.max(np.abs(ra_mas))), float(np.max(np.abs(dec_mas))), 1e-3) * 1.25

    svg.extend(
        _axes_box(
            p1_x,
            p1_y,
            panel_w,
            full_h,
            title="Sky-Plane Photocenter Orbit",
            xlabel="Delta alpha* (mas, East left)",
            ylabel="Delta delta (mas, North up)",
            x_ticks=_nice_ticks(-lim, lim, 5),
            y_ticks=_nice_ticks(-lim, lim, 5),
            x_lo=-lim,
            x_hi=lim,
            y_lo=-lim,
            y_hi=lim,
            invert_x=True,
        )
    )
    cx = _scale(0.0, lim, -lim, p1_x, p1_x + panel_w)
    cy = _scale(0.0, -lim, lim, p1_y + full_h, p1_y)
    svg.append(
        f'<line x1="{cx - 4:.1f}" y1="{cy:.1f}" x2="{cx + 4:.1f}" y2="{cy:.1f}" stroke="#64748b" stroke-width="1.2" />'
    )
    svg.append(
        f'<line x1="{cx:.1f}" y1="{cy - 4:.1f}" x2="{cx:.1f}" y2="{cy + 4:.1f}" stroke="#64748b" stroke-width="1.2" />'
    )

    ell_pts = [
        (_scale(float(r), lim, -lim, p1_x, p1_x + panel_w), _scale(float(d), -lim, lim, p1_y + full_h, p1_y))
        for r, d in zip(ra_mas, dec_mas, strict=True)
    ]
    svg.append(_polyline(ell_pts, stroke="#2563eb", width=2.0))
    px0, py0 = ell_pts[0]
    svg.append(f'<circle cx="{px0:.2f}" cy="{py0:.2f}" r="4.5" fill="#dc2626" stroke="#ffffff" stroke-width="1" />')
    svg.append(
        f'<text x="{px0 + 6:.1f}" y="{py0 - 5:.1f}" font-size="9.5" font-weight="600" fill="#dc2626">peri</text>'
    )

    if isinstance(result, OrbitWithAccelResult) and result.accel_mag > 0.0:
        vec_scale = 0.55 * lim / result.accel_mag
        ax_end = _scale(result.accel_ra * vec_scale, lim, -lim, p1_x, p1_x + panel_w)
        ay_end = _scale(result.accel_dec * vec_scale, -lim, lim, p1_y + full_h, p1_y)
        svg.append(
            f'<line x1="{cx:.2f}" y1="{cy:.2f}" x2="{ax_end:.2f}" y2="{ay_end:.2f}" stroke="#d97706" stroke-width="2.2" />'
        )
        svg.append(f'<circle cx="{ax_end:.2f}" cy="{ay_end:.2f}" r="3.2" fill="#d97706" />')
        svg.append(f'<text x="{ax_end + 5:.1f}" y="{ay_end - 4:.1f}" font-size="9.5" fill="#b45309">outer acc</text>')

    # --- Panel 2: Phase-folded along-scan orbital signal + normalized sigma residual strip ---
    p2_x = p1_x + panel_w + gap
    p2_y = margin_t
    dt = transit_normal_points(df_astro, clip_sigma=clip_sigma)
    is_triple = isinstance(result, OrbitWithAccelResult)
    base = acceleration_columns(dt) if is_triple else single_star_columns(dt)
    w = dt.w.values
    err = dt.err.values
    sin_th, cos_th = np.sin(dt.theta.values), np.cos(dt.theta.values)
    t_days = dt.t.values * DAYS_PER_YEAR
    mat = design(
        dt,
        result.period,
        result.eccentricity,
        result.t_periastron,
        base=base,
        sin_th=sin_th,
        cos_th=cos_th,
        t_days=t_days,
    )
    coef, _ = linear_fit(mat, w, err, result.jitter)
    n_base = base.shape[1]
    w_single = base @ coef[:n_base]
    w_orb_obs = w - w_single
    w_orb_mod = mat[:, n_base:] @ coef[n_base:]
    resid = w_orb_obs - w_orb_mod
    sigma = np.hypot(err, result.jitter)
    if transit_clip_sigma is not None and len(dt) > result.n_transits:
        keep = np.abs(resid) <= transit_clip_sigma * sigma
        if int(np.sum(keep)) >= 12:
            t_days, w_orb_obs, w_orb_mod, resid, sigma = (
                t_days[keep],
                w_orb_obs[keep],
                w_orb_mod[keep],
                resid[keep],
                sigma[keep],
            )
    phases = ((t_days - result.t_periastron) / result.period) % 1.0
    z_astro = resid / np.maximum(sigma, 1e-12)
    y_span = max(float(np.max(np.abs(w_orb_obs))), float(np.max(np.abs(w_orb_mod))), 1e-3) * 1.25

    svg.extend(
        _axes_box(
            p2_x,
            p2_y,
            panel_w,
            main_h,
            title="Along-Scan Orbital Signal (mas)",
            xlabel=None,
            ylabel="w_orb (mas)",
            x_ticks=[(0.0, "0.0"), (0.25, "0.25"), (0.5, "0.5"), (0.75, "0.75"), (1.0, "1.0")],
            y_ticks=_nice_ticks(-y_span, y_span, 5),
            x_lo=0.0,
            x_hi=1.0,
            y_lo=-y_span,
            y_hi=y_span,
            show_x_labels=False,
        )
    )
    zero_y2 = _scale(0.0, -y_span, y_span, p2_y + main_h, p2_y)
    svg.append(
        f'<line x1="{p2_x:.1f}" y1="{zero_y2:.1f}" x2="{p2_x + panel_w:.1f}" y2="{zero_y2:.1f}" stroke="#cbd5e1" stroke-dasharray="4,3" />'
    )
    # Periastron epoch marker at phase = 0
    svg.append(
        f'<line x1="{p2_x:.1f}" y1="{p2_y:.1f}" x2="{p2_x:.1f}" y2="{p2_y + main_h:.1f}" stroke="#dc2626" stroke-width="1.2" opacity="0.55" />'
    )
    for ph, yo, ym, sg in zip(phases, w_orb_obs, w_orb_mod, sigma, strict=True):
        px = _scale(float(ph), 0.0, 1.0, p2_x, p2_x + panel_w)
        py_o = _scale(float(yo), -y_span, y_span, p2_y + main_h, p2_y)
        py_m = _scale(float(ym), -y_span, y_span, p2_y + main_h, p2_y)
        py_hi = _scale(float(yo + sg), -y_span, y_span, p2_y + main_h, p2_y)
        py_lo = _scale(float(yo - sg), -y_span, y_span, p2_y + main_h, p2_y)
        svg.append(
            f'<line x1="{px:.2f}" y1="{py_lo:.2f}" x2="{px:.2f}" y2="{py_hi:.2f}" stroke="#94a3b8" stroke-width="1" />'
        )
        svg.append(
            f'<line x1="{px:.2f}" y1="{py_o:.2f}" x2="{px:.2f}" y2="{py_m:.2f}" stroke="#cbd5e1" stroke-width="0.9" />'
        )
        svg.append(f'<circle cx="{px:.2f}" cy="{py_m:.2f}" r="2.1" fill="#2563eb" opacity="0.65" />')
        svg.append(f'<circle cx="{px:.2f}" cy="{py_o:.2f}" r="2.5" fill="#0f172a" />')

    svg.extend(
        _residual_subpanel(
            p2_x,
            p2_y + main_h + sub_gap,
            panel_w,
            sub_h,
            phases,
            z_astro,
            xlabel="Orbital Phase (phi = 0 at periastron)",
            color="#2563eb",
        )
    )

    # --- Panel 3 (optional): Phase-folded Radial Velocity + normalized sigma residual strip ---
    if has_rv:
        assert df_rv is not None
        p3_x = p2_x + panel_w + gap
        p3_y = margin_t
        t_rv_days = df_rv["t"].values.astype(float) * DAYS_PER_YEAR
        v_obs = df_rv["rv"].values.astype(float)
        v_err = df_rv["rv_err"].values.astype(float)
        gamma = result.gamma_kms if isinstance(result, JointOrbitResult) else float(np.median(v_obs))
        rv_jit = result.rv_jitter_kms if isinstance(result, JointOrbitResult) else 0.0
        v_mod_grid = radial_velocity_model(
            t_grid,
            result.period,
            result.eccentricity,
            result.t_periastron,
            result.parallax,
            result.semi_major_axis,
            result.inclination,
            result.arg_periastron,
            gamma,
        )
        v_mod_obs = radial_velocity_model(
            t_rv_days,
            result.period,
            result.eccentricity,
            result.t_periastron,
            result.parallax,
            result.semi_major_axis,
            result.inclination,
            result.arg_periastron,
            gamma,
        )
        rv_lo = min(float(np.min(v_obs - v_err)), float(np.min(v_mod_grid)))
        rv_hi = max(float(np.max(v_obs + v_err)), float(np.max(v_mod_grid)))
        pad = max(0.15 * (rv_hi - rv_lo), 1.0)
        rv_lo -= pad
        rv_hi += pad

        rv_title = (
            f"Radial Velocity (K1={result.semi_amplitude_kms:.1f}, g={gamma:.1f} km s^-1)"
            if isinstance(result, JointOrbitResult)
            else "Phase-Folded Radial Velocity (km s^-1)"
        )
        svg.extend(
            _axes_box(
                p3_x,
                p3_y,
                panel_w,
                main_h,
                title=rv_title,
                xlabel=None,
                ylabel="RV (km s^-1)",
                x_ticks=[(0.0, "0.0"), (0.25, "0.25"), (0.5, "0.5"), (0.75, "0.75"), (1.0, "1.0")],
                y_ticks=_nice_ticks(rv_lo, rv_hi, 5),
                x_lo=0.0,
                x_hi=1.0,
                y_lo=rv_lo,
                y_hi=rv_hi,
                show_x_labels=False,
            )
        )
        rv_curve = [
            (_scale(float(ph), 0.0, 1.0, p3_x, p3_x + panel_w), _scale(float(vm), rv_lo, rv_hi, p3_y + main_h, p3_y))
            for ph, vm in zip(phase_grid, v_mod_grid, strict=True)
        ]
        svg.append(_polyline(rv_curve, stroke="#059669", width=2.0))
        rv_phases = ((t_rv_days - result.t_periastron) / result.period) % 1.0
        for ph, vo, ve in zip(rv_phases, v_obs, v_err, strict=True):
            px = _scale(float(ph), 0.0, 1.0, p3_x, p3_x + panel_w)
            py = _scale(float(vo), rv_lo, rv_hi, p3_y + main_h, p3_y)
            py_hi = _scale(float(vo + ve), rv_lo, rv_hi, p3_y + main_h, p3_y)
            py_lo = _scale(float(vo - ve), rv_lo, rv_hi, p3_y + main_h, p3_y)
            svg.append(
                f'<line x1="{px:.2f}" y1="{py_lo:.2f}" x2="{px:.2f}" y2="{py_hi:.2f}" stroke="#64748b" stroke-width="1.1" />'
            )
            svg.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="2.8" fill="#0f172a" />')

        z_rv = (v_obs - v_mod_obs) / np.maximum(np.hypot(v_err, rv_jit), 1e-12)
        svg.extend(
            _residual_subpanel(
                p3_x,
                p3_y + main_h + sub_gap,
                panel_w,
                sub_h,
                rv_phases,
                z_rv,
                xlabel="Orbital Phase (phi = 0 at periastron)",
                color="#059669",
            )
        )

    svg.append("</svg>")
    return "\n".join(svg) + "\n"


def save_discovery_svg(
    df_astro: pd.DataFrame,
    result: OrbitResult,
    out_path: str | Path,
    *,
    source_id: int | str,
    title: str | None = None,
    designation: str | None = None,
    custom_name: str | None = None,
    df_rv: pd.DataFrame | None = None,
    clip_sigma: float | None = 3.0,
    transit_clip_sigma: float | None = 3.0,
) -> Path:
    """Render and save a diagnostic SVG plot to out_path."""
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    content = render_discovery_svg(
        df_astro,
        result,
        source_id=source_id,
        title=title,
        designation=designation,
        custom_name=custom_name,
        df_rv=df_rv,
        clip_sigma=clip_sigma,
        transit_clip_sigma=transit_clip_sigma,
    )
    dest.write_text(content, encoding="utf-8")
    return dest
