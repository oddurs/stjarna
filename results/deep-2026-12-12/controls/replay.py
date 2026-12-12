"""Compare eclipse-dependent motion across the six retained eclipse systems."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd

from starnoodle.gaia import load_epoch_astrometry
from starnoodle.solvers.astrometry import _profile_neg2ll, design, linear_fit, transit_normal_points

ROOT = Path(__file__).resolve().parent
PRIOR = ROOT.parents[1] / "creative-2026-12-12" / "physics"


def export(database: Path) -> None:
    tables = json.loads((PRIOR / "catalogs.json").read_text())
    specifications = {r["source_id"]: r for r in tables["nss_two_body_orbit"]["rows"]}
    inputs = []
    with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)) as db:
        for model in tables["geometric"]["rows"]:
            sid = model["source_id"]
            row = db.execute(
                "SELECT astro_path, result_json, passed FROM targets JOIN fits USING(source_id) WHERE source_id=?",
                (sid,),
            ).fetchone()
            path = Path(row[0])
            points = transit_normal_points(load_epoch_astrometry(path)).sort_values("t").reset_index(drop=True)
            destination = ROOT / f"{sid}.csv"
            points.to_csv(destination, index=False)
            inputs.append(
                {
                    "source_id": sid,
                    "model": model,
                    "sb1": specifications[sid],
                    "screening_pass": bool(row[2]),
                    "jitter_mas": json.loads(row[1])["jitter"],
                    "epoch_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "points_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
                }
            )
    (ROOT / "inputs.json").write_text(json.dumps(inputs, indent=2, allow_nan=False) + "\n")


def waveform(phase: np.ndarray, model: dict) -> np.ndarray:
    result = np.zeros(len(phase))
    for j in (1, 2):
        prefix = f"geom_model_gaussian{j}_"
        center, sigma, depth = (float(model[prefix + k]) for k in ("phase", "sigma", "depth"))
        for shift in (-2, -1, 0, 1, 2):
            result += depth * np.exp(-0.5 * ((phase - center + shift) / sigma) ** 2)
    amplitude = model.get("geom_model_cosine_half_period_amplitude")
    if amplitude:
        result += float(amplitude) * np.cos(4 * np.pi * (phase - float(model["geom_model_cosine_half_period_phase"])))
    return result


def score(matrix: np.ndarray, y: np.ndarray, err: np.ndarray, jitter: float) -> dict:
    held = np.empty(len(y))
    blocks = []
    indices = np.arange(len(y))
    for number, block in enumerate(np.array_split(indices, 5), 1):
        train = ~np.isin(indices, block)
        coefficients, _ = linear_fit(matrix[train], y[train], err[train], jitter)
        held[block] = y[block] - matrix[block] @ coefficients
        blocks.append({"block": number, "n": len(block), "rms_mas": float(np.sqrt(np.mean(held[block] ** 2)))})
    return {"held_rms_mas": float(np.sqrt(np.mean(held**2))), "blocks": blocks}


def analyze(source: dict) -> dict:
    path = ROOT / f"{source['source_id']}.csv"
    if hashlib.sha256(path.read_bytes()).hexdigest() != source["points_sha256"]:
        raise ValueError(f"Changed transit file: {path.name}")
    data = pd.read_csv(path)
    spec, model = source["sb1"], source["model"]
    matrix = design(data, *[float(spec[k]) for k in ("period", "eccentricity", "t_periastron")])
    phase = ((data.t.values * 365.25 + 2739.375 - float(model["reference_time"])) * float(model["frequency"])) % 1
    # Use the brightest point of the periodic model as the flux reference.
    zero = float(waveform(np.arange(16384) / 16384, model).min())
    y, err, jitter = data.w.values, data.err.values, source["jitter_mas"]
    baseline = score(matrix, y, err, jitter)
    baseline_bic = _profile_neg2ll(matrix, y, err) + (matrix.shape[1] + 1) * np.log(len(y))
    scan = np.column_stack([np.ones(len(y)), np.cos(2 * data.theta.values), np.sin(2 * data.theta.values)])
    profiles = []
    nominal = {}
    for offset in np.arange(100) / 100:
        factor = 10 ** (0.4 * (waveform((phase + offset) % 1, model) - zero)) - 1
        extras = {
            "moving": matrix[:, 5:] * factor[:, None],
            "static": matrix[:, :2] * factor[:, None],
            "drifting": matrix[:, :5] * factor[:, None],
            "scan": scan * factor[:, None],
        }
        scores = {}
        for name, terms in extras.items():
            trial = np.column_stack([matrix, terms])
            result = score(trial, y, err, jitter)
            scores[name] = result["held_rms_mas"]
            if offset == 0:
                bic = _profile_neg2ll(trial, y, err) + (trial.shape[1] + 1) * np.log(len(y))
                result.update(extra_linear_parameters=terms.shape[1], dbic_vs_orbit=float(baseline_bic - bic))
                nominal[name] = result
        profiles.append(dict(offset=float(offset), **scores))
    frame = pd.DataFrame(profiles)
    frame.to_csv(ROOT / f"{source['source_id']}-phases.csv", index=False)
    for name, result in nominal.items():
        result["nonzero_offsets_as_good"] = int(sum(frame[name].values[1:] <= result["held_rms_mas"]))
    return {
        "source_id": source["source_id"],
        "n": len(y),
        "screening_pass": source["screening_pass"],
        "timing": "fixed published SB1",
        "eclipse_period_days": 1 / float(model["frequency"]),
        "sb1_period_days": float(spec["period"]),
        "baseline": baseline,
        "models": nominal,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, help="Export transit averages before replay")
    args = parser.parse_args()
    if args.database:
        export(args.database)
    inputs = json.loads((ROOT / "inputs.json").read_text())
    results = [analyze(source) for source in inputs]
    (ROOT / "scores.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    for result in results:
        values = result["models"]
        print(
            result["source_id"],
            result["n"],
            "orbit",
            round(result["baseline"]["held_rms_mas"], 4),
            {k: round(v["held_rms_mas"], 4) for k, v in values.items()},
            "moving phase rank",
            1 + values["moving"]["nonzero_offsets_as_good"],
        )


if __name__ == "__main__":
    main()
