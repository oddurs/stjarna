"""Plot all velocities and compare blind searches to a local 94-day refit."""

import csv
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from refit import optimize
from velocity import OUT, SID

from starnoodle.gaia import load_epoch_rv
from starnoodle.solvers.radial_velocity import RVOrbitResult, _rv_design, fit_rv_orbit


def plot(data: pd.DataFrame, flags: np.ndarray, fit: RVOrbitResult) -> None:
    text = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="840" height="496" viewBox="0 0 840 496" font-family="system-ui,sans-serif" fill="#1c2d42">',
        '<rect width="840" height="496" fill="white"/>',
    ]

    def label(x, y, s, size=13, align="start"):
        text.append(f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}">{s}</text>')

    label(75, 32, "TYC 3143-2169-1   /   Gaia DR4 2077494755035436416", 20)
    label(75, 57, "Radial velocity (km/s)   ·   27 transits   ·   Full-sample Keplerian fit, 94.116 days", 14)
    left, right = 75, 800

    def ypos(v):
        return 80 + (20 - v) * 4.5

    for v in range(-50, 21, 10):
        y = ypos(v)
        text.append(f'<path d="M{left} {y} H{right}" stroke="#dce4eb"/>')
        label(63, y + 4, v, 12, "end")
    phase = np.linspace(0, 1, 401)
    t = phase * fit.period + fit.t_periastron
    basis = _rv_design(t, fit.period, fit.eccentricity, fit.t_periastron)
    w = np.radians(fit.arg_periastron)
    model = fit.gamma_kms + fit.semi_amplitude_kms * (
        (basis[:, 1] + fit.eccentricity) * np.cos(w) - basis[:, 2] * np.sin(w)
    )
    points = " ".join(f"{left + p * (right - left):.2f},{ypos(v):.2f}" for p, v in zip(phase, model, strict=True))
    text.append(f'<polyline points="{points}" fill="none" stroke="#596e87" stroke-width="2"/>')
    for i in range(6):
        label(left + i * (right - left) / 5, 416, f"{i / 5:.1f}", 12, "middle")
    label(438, 438, "Phase from periastron", 14, "middle")

    def marker(x, y, k):
        if k == 0:
            text.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4" fill="#006c76"/>')
        else:
            text.append(f'<path d="M{x:.2f} {y - 6:.2f} l6 6 -6 6 -6 -6 Z" fill="#b73711"/>')

    for r, k in zip(data.itertuples(), flags, strict=True):
        x = left + (right - left) * (((r.t * 365.25 - fit.t_periastron) / fit.period) % 1)
        y = ypos(r.rv)
        h = r.rv_err * 4.5
        text.append(f'<path d="M{x:.2f} {y - h:.2f} v{2 * h:.2f}" stroke="#364760" stroke-width="1.5"/>')
        marker(x, y, k)
    for x, k, name in [(83, 0, "Neither blend flag (20)"), (314, 1, "Deblended or reblended (7)")]:
        marker(x, 472, k)
        label(x + 12, 477, name)
    label(590, 477, "Bars show reported errors")
    (OUT / "phase.svg").write_text("\n".join([*text, "</svg>"]) + "\n")


def main(database: str) -> None:
    with sqlite3.connect(f"{Path(database).resolve().as_uri()}?mode=ro", uri=True) as db:
        path = db.execute("select rv_path from targets where source_id=?", (SID,)).fetchone()[0]
    rv = load_epoch_rv(path)
    with open(path) as f:
        raw = {int(r["transit_id"]): r for r in csv.DictReader(f)}
    flags = np.array([(int(raw[int(t)]["radial_velocity_status"]) >> 55) & 3 for t in rv.transit_id])
    full = fit_rv_orbit(rv)
    plot(rv, flags, full)
    summary = {}
    for name, mask in [("exclude_bit56", (flags & 2) == 0), ("exclude_both", flags == 0)]:
        sub = rv.loc[mask]
        blind = fit_rv_orbit(sub)

        def local(f, sub=sub):
            return optimize(sub, [f.period, f.eccentricity, f.t_periastron], velocity=True)

        v94 = local(full)
        alt = local(blind)
        summary[name] = {
            "n": len(sub),
            "blind_days": blind.period,
            "blind_dbic": blind.rv_dbic_vs_const,
            "refit_from_blind_days": alt[0][0],
            "refit_from_94_days": v94[0][0],
            "bic_blind_minus_94": alt[1] - v94[1],
        }
    print(summary)
    (OUT / "blend.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
