"""Refit the outer orbit on training data for each chronological test block."""

import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd
from eclipse import ROOT, SID, phases, rms

from starnoodle.gaia import load_epoch_astrometry
from starnoodle.solvers.astrometry import design, fit_orbit, linear_fit

CUTOFF = 0.004


def ccd_factors(db_path: Path, meta: dict, data: pd.DataFrame, model: dict) -> tuple:
    """Average the eclipse factor over retained CCD timestamps per transit."""
    with closing(sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)) as db:
        path = Path(db.execute("SELECT astro_path FROM targets WHERE source_id=?", (SID,)).fetchone()[0])
    assert hashlib.sha256(path.read_bytes()).hexdigest() == meta["epoch_sha256"]
    raw = load_epoch_astrometry(path)
    group = raw.groupby("transit_id")
    keep = np.abs(raw.w - group["w"].transform("median")) <= 3 * raw.err
    kept = raw.loc[keep | (keep.groupby(raw.transit_id).transform("sum") < 2)]
    assert np.array_equal(data.n_ccd.values, kept.groupby("transit_id").size().loc[data.transit_id].values)
    iv = 1 / kept.err**2
    _, _, factor, _ = phases(kept, model, 0.0)
    average = (factor * iv).groupby(kept.transit_id).sum() / iv.groupby(kept.transit_id).sum()
    return average.loc[data.transit_id].values, float(max(group.t.max() - group.t.min()) * 365.25 * 86400)


def main() -> None:
    meta = json.loads((ROOT / "orbit.json").read_text())
    assert meta["source_id"] == SID
    points = ROOT / "points.csv"
    assert hashlib.sha256(points.read_bytes()).hexdigest() == meta["points_sha256"]
    data = pd.read_csv(points).sort_values("t").reset_index(drop=True)
    model = next(
        r for r in json.loads((ROOT / "catalogs.json").read_text())["geometric"]["rows"] if r["source_id"] == SID
    )
    _, depth, factor, _ = phases(data, model, 0.0)
    report = {"source_id": SID, "points_sha256": meta["points_sha256"], "cutoff_mag": CUTOFF, "blocks": []}
    averaged = None
    if len(sys.argv) > 1:
        averaged, span = ccd_factors(Path(sys.argv[1]), meta, data, model)
        report["ccd"] = {
            "epoch_sha256": meta["epoch_sha256"],
            "max_span_s": span,
            "max_abs_factor_change": float(max(abs(factor - averaged))),
            "mask_changes": int(np.sum((depth < CUTOFF) != (averaged < 10 ** (0.4 * CUTOFF) - 1))),
        }
    idx = np.arange(len(data))
    held = {}
    for block, ix in enumerate(np.array_split(idx, 5), 1):
        train = ~np.isin(idx, ix)
        clean = train & (depth < CUTOFF)
        orbit = fit_orbit(data.loc[clean], clip_sigma=None, transit_clip_sigma=None)
        matrix = design(data, orbit.period, orbit.eccentricity, orbit.t_periastron)
        coef, _ = linear_fit(matrix[clean], data.w.values[clean], data.err.values[clean], orbit.jitter)
        proj = matrix[:, 5:] @ coef[5:]
        y = data.w.values - matrix @ coef
        x = proj * factor
        slope = float((x[train] @ y[train]) / (x[train] @ x[train]))
        drift = matrix[:, :5] * factor[:, None]
        errors = {"orbit_only": y, "eclipse": y - x * slope}
        if averaged is not None:
            # Keep the trained slope fixed to isolate sensitivity to exposure timing.
            errors["ccd_average"] = y - averaged * proj * slope
        for name, terms, target in (
            ("static", drift[:, :2], y),
            ("drifting", drift, y - x),
            ("static_plus_orbit", np.column_stack((drift[:, :2], x)), y),
            ("drifting_plus_orbit", np.column_stack((drift, x)), y),
        ):
            beta = np.linalg.lstsq(terms[train], target[train], rcond=None)[0]
            errors[name] = target - terms @ beta
        for key, values in errors.items():
            held.setdefault(key, []).extend(values[ix])
        report["blocks"].append(
            {
                "block": block,
                "n": len(ix),
                "n_orbit_training": int(sum(clean)),
                "period_d": orbit.period,
                "eccentricity": orbit.eccentricity,
                "periastron_d": orbit.t_periastron,
                "jitter_mas": orbit.jitter,
                "train_slope": slope,
                "held_out_rms_mas": {key: rms(values[ix]) for key, values in errors.items()},
            }
        )
    report["held_out_rms_mas"] = {key: rms(np.array(values)) for key, values in held.items()}
    output = "blind.json" if averaged is not None else "blind_transits.json"
    (ROOT / output).write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(output, report["held_out_rms_mas"])


if __name__ == "__main__":
    main()
