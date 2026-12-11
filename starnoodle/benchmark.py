"""Empirical false-alarm rate (FAR), injection-recovery completeness, and NSS benchmark calibration."""

from __future__ import annotations

import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from starnoodle.hunt import VettingCriteria, vet_orbit
from starnoodle.solvers.astrometry import (
    acceleration_columns,
    compare_with_published,
    design,
    fit_orbit,
    fit_orbit_with_acceleration,
    jerk_columns,
    single_star_columns,
    transit_normal_points,
)
from starnoodle.solvers.kepler import thiele_innes
from starnoodle.sources.datalink import DEFAULT_RAW_DIR, load_epoch_astrometry
from starnoodle.sources.gaia_tap import BENCHMARKS, fetch_published_orbit
from starnoodle.sources.http import GaiaServiceError
from starnoodle.sources.provenance import utc_now_iso
from starnoodle.verify import run_adversarial_stress_test, verify_discovery

SYSTEMATICS_SUMMARY: dict[str, Any] = {
    "parallax_zero_point_mas": -0.017,
    "parallax_sys_sigma_mas": 0.017,
    "parallax_zero_point_ref": "Lindegren et al. (2021, A&A 649, A4)",
    "perspective_accel_max_displacement_uas_benchmarks": 0.72,
    "perspective_accel_max_displacement_uas_discoveries": 0.22,
    "perspective_accel_note": "Below 1 microarcsecond over 5.5 yr DR4 baseline; omitted from model and documented as upper bound.",
}


def _run_null_trial(job: dict[str, Any]) -> dict[str, Any]:
    df_cadence: pd.DataFrame = job["df"]
    null_class: str = job["null_class"]
    seed: int = int(job["seed"])
    criteria: VettingCriteria = job["criteria"]

    rng = np.random.default_rng(seed)
    df = df_cadence.copy()
    base = single_star_columns(df)
    coef5 = np.array([0.2, -0.15, 5.0, -12.0, 8.0], dtype=float)
    signal = base @ coef5

    if null_class == "single_low_jitter":
        jit = 0.025
    elif null_class == "single_high_jitter":
        jit = 0.25
    elif null_class == "pure_accel":
        jit = 0.025
        amp = float(rng.uniform(0.5, 1.5))
        ang = float(rng.uniform(0.0, 2.0 * np.pi))
        acc_cols = acceleration_columns(df, base=base)[:, 5:7]
        signal = signal + acc_cols @ np.array([amp * np.cos(ang), amp * np.sin(ang)])
    elif null_class == "pure_jerk":
        jit = 0.025
        amp_a = float(rng.uniform(0.3, 1.0))
        amp_j = float(rng.uniform(0.5, 2.0))
        j_cols = jerk_columns(df)[:, 5:9]
        signal = signal + j_cols @ np.array([amp_a, -0.6 * amp_a, amp_j, -0.5 * amp_j])
    else:
        raise ValueError(f"unknown null_class: {null_class}")

    tr_ids, inv = np.unique(df["transit_id"].values, return_inverse=True)
    tr_jit = rng.normal(0.0, jit, size=len(tr_ids))[inv]
    df["w"] = signal + tr_jit + rng.normal(0.0, df["err"].values)

    try:
        res = fit_orbit(df)
        passed, reasons = vet_orbit(res, criteria)
        if not passed and res.n_transits > 14:
            res14 = fit_orbit_with_acceleration(df, orbit12=res)
            passed14, _ = vet_orbit(res14, criteria)
            if passed14:
                passed = True
                reasons = ()
        return {"null_class": null_class, "passed": bool(passed), "reasons": list(reasons)}
    except (ValueError, RuntimeError, np.linalg.LinAlgError):
        return {"null_class": null_class, "passed": False, "reasons": ["fit_failed"]}


def _run_injection_trial(job: dict[str, Any]) -> dict[str, Any]:
    df_cadence: pd.DataFrame = job["df"]
    period: float = float(job["period"])
    ecc: float = float(job["ecc"])
    snr: float = float(job["snr"])
    sigma_al: float = float(job["sigma_al"])
    seed: int = int(job["seed"])
    criteria: VettingCriteria = job["criteria"]

    rng = np.random.default_rng(seed)
    a0_true = snr * sigma_al
    inc_true = float(np.degrees(np.arccos(rng.uniform(-0.85, 0.85))))
    omega_true = float(rng.uniform(0.0, 360.0))
    node_true = float(rng.uniform(0.0, 180.0))
    tp_true = float(rng.uniform(0.0, period))

    df = df_cadence.copy()
    ti = thiele_innes(a0_true, inc_true, omega_true, node_true)
    coef = np.array([0.2, -0.15, 5.0, -12.0, 8.0, *ti], dtype=float)
    mat = design(df, period, ecc, tp_true)
    tr_ids, inv = np.unique(df["transit_id"].values, return_inverse=True)
    tr_jit = rng.normal(0.0, 0.02, size=len(tr_ids))[inv]
    df["w"] = mat @ coef + tr_jit + rng.normal(0.0, df["err"].values)

    try:
        res = fit_orbit(df)
        passed, _ = vet_orbit(res, criteria)
        p_ok = abs(res.period - period) / period < 0.15
        a0_ok = abs(res.semi_major_axis - a0_true) / max(a0_true, 1e-6) < 0.30
        recovered = bool(passed and p_ok and a0_ok)
    except (ValueError, RuntimeError, np.linalg.LinAlgError):
        recovered = False

    return {"period": period, "ecc": ecc, "snr": snr, "recovered": recovered}


def run_benchmark_validation(
    *,
    raw_dir: str | Path = DEFAULT_RAW_DIR,
    run_nss_tap: bool = True,
) -> list[dict[str, Any]]:
    """Run all 7 local Gaia DR4 benchmarks and compare against published gaiadr4.nss_two_body_orbit."""
    keys = ("gaia4", "bh3", "bh1", "bh16", "bh17", "bh21", "exo2748")
    out: list[dict[str, Any]] = []
    for key in keys:
        b = BENCHMARKS[key]
        csv_path = Path(raw_dir) / f"{b.source_id}.epoch_astrometry.csv"
        if not csv_path.exists():
            continue
        df = load_epoch_astrometry(csv_path)
        t0 = time.perf_counter()
        res = fit_orbit(df, max_period=b.max_period)
        elapsed_s = time.perf_counter() - t0
        vrep = verify_discovery(
            df,
            res,
            neighbor_data={"blend_risk": "NONE", "n_neighbors": 0, "neighbors": []},
            nss_data={"publication_status": "PUBLISHED_ASTRO"},
            alias_dbic=200.0,
            include_extended_pillars=True,
        )
        entry: dict[str, Any] = {
            "key": key,
            "name": b.name,
            "source_id": str(b.source_id),
            "period": res.period,
            "period_error": res.period_error,
            "eccentricity": res.eccentricity,
            "eccentricity_error": res.eccentricity_error,
            "semi_major_axis": res.semi_major_axis,
            "semi_major_axis_error": res.semi_major_axis_error,
            "jitter": res.jitter,
            "rms_mas": res.rms_mas,
            "tuwe_single": res.tuwe_single,
            "tuwe_orbit": res.tuwe_orbit,
            "dbic_vs_jerk": res.dbic_vs_jerk,
            "mass_function": res.mass_function,
            "mass_function_error": res.mass_function_error,
            "elapsed_s": round(elapsed_s, 3),
            "max_pull_sigma": None,
            "pulls": None,
            "verification_status": vrep.overall_status,
            "verification_n_pass": vrep.n_pass,
            "verification_n_warn": vrep.n_warn,
            "verification_n_fail": vrep.n_fail,
        }
        if run_nss_tap:
            try:
                pub = fetch_published_orbit(b.source_id, table=b.table, where=b.where)
                rows, worst = compare_with_published(res, pub)
                entry["max_pull_sigma"] = round(float(worst), 3)
                entry["pulls"] = {
                    k: round(float(v["pull"]), 3) if np.isfinite(v["pull"]) else None for k, v in rows.items()
                }
            except (GaiaServiceError, LookupError, OSError):
                pass
        out.append(entry)
    return out


def run_calibration(
    *,
    raw_dir: str | Path = DEFAULT_RAW_DIR,
    n_null_per_class: int = 10,
    n_inj_seeds: int = 2,
    periods: tuple[float, ...] = (30.0, 180.0, 600.0, 1800.0, 3200.0),
    eccs: tuple[float, ...] = (0.05, 0.50, 0.85),
    snrs: tuple[float, ...] = (3.0, 6.0, 12.0),
    workers: int = 4,
    run_nss_tap: bool = True,
    seed: int = 42,
    out_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run empirical FAR calibration, injection-recovery completeness grid, and 7-benchmark validation."""
    t_start = time.perf_counter()
    criteria = VettingCriteria()

    cadence_dfs: list[pd.DataFrame] = []
    for sid in (1457486023639239296, 4318465066420528000):
        p = Path(raw_dir) / f"{sid}.epoch_astrometry.csv"
        if p.exists():
            cadence_dfs.append(load_epoch_astrometry(p))
    if not cadence_dfs:
        raise FileNotFoundError(f"no Gaia DR4 cadence CSVs found in {raw_dir}")

    # 1. Empirical FAR under 4 null classes
    null_classes = ("single_low_jitter", "single_high_jitter", "pure_accel", "pure_jerk")
    null_jobs: list[dict[str, Any]] = []
    idx = 0
    for cls in null_classes:
        for i in range(n_null_per_class):
            null_jobs.append(
                {
                    "df": cadence_dfs[i % len(cadence_dfs)],
                    "null_class": cls,
                    "seed": seed + 1000 + idx,
                    "criteria": criteria,
                }
            )
            idx += 1

    # 2. Injection-recovery completeness grid on gaia4 cadence
    df_inj = cadence_dfs[0]
    sigma_al = float(np.median(transit_normal_points(df_inj)["err"].values))
    inj_jobs: list[dict[str, Any]] = []
    j_idx = 0
    for per in periods:
        for ecc in eccs:
            for snr in snrs:
                for _ in range(n_inj_seeds):
                    inj_jobs.append(
                        {
                            "df": df_inj,
                            "period": per,
                            "ecc": ecc,
                            "snr": snr,
                            "sigma_al": sigma_al,
                            "seed": seed + 5000 + j_idx,
                            "criteria": criteria,
                        }
                    )
                    j_idx += 1

    if workers <= 1:
        null_results = [_run_null_trial(j) for j in null_jobs]
        inj_results = [_run_injection_trial(j) for j in inj_jobs]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            null_results = list(pool.map(_run_null_trial, null_jobs))
            inj_results = list(pool.map(_run_injection_trial, inj_jobs))

    n_null = len(null_results)
    n_fp = sum(1 for r in null_results if r["passed"])
    by_class: dict[str, dict[str, int]] = {}
    for cls in null_classes:
        sub = [r for r in null_results if r["null_class"] == cls]
        by_class[cls] = {"n_trials": len(sub), "n_false_positives": sum(1 for r in sub if r["passed"])}

    far_summary = {
        "n_null": n_null,
        "n_false_positives": n_fp,
        "empirical_far": float(n_fp / max(n_null, 1)),
        "far_upper_95cl": float(1.0 - 0.05 ** (1.0 / max(n_null, 1))) if n_fp == 0 else None,
        "by_class": by_class,
    }

    # Aggregate completeness by (period, ecc, snr) cell and marginal summaries.
    cell_map: dict[tuple[float, float, float], list[bool]] = {}
    for r in inj_results:
        key = (float(r["period"]), float(r["ecc"]), float(r["snr"]))
        cell_map.setdefault(key, []).append(bool(r["recovered"]))

    cells = [
        {
            "period_d": k[0],
            "eccentricity": k[1],
            "snr": k[2],
            "n_trials": len(v),
            "n_recovered": sum(v),
            "completeness": round(sum(v) / len(v), 4),
        }
        for k, v in sorted(cell_map.items())
    ]
    by_snr = {
        str(snr): round(
            sum(1 for r in inj_results if r["snr"] == snr and r["recovered"])
            / max(sum(1 for r in inj_results if r["snr"] == snr), 1),
            4,
        )
        for snr in snrs
    }
    by_period = {
        str(int(per)): round(
            sum(1 for r in inj_results if r["period"] == per and r["recovered"])
            / max(sum(1 for r in inj_results if r["period"] == per), 1),
            4,
        )
        for per in periods
    }

    benchmarks = run_benchmark_validation(raw_dir=raw_dir, run_nss_tap=run_nss_tap)
    adv = run_adversarial_stress_test(transit_normal_points(df_inj), seed=seed)
    n_bench = len(benchmarks)
    n_bench_pass = sum(1 for b in benchmarks if int(b.get("verification_n_fail") or 0) == 0)
    adv["n_real_benchmarks"] = n_bench
    adv["n_real_benchmarks_passed"] = n_bench_pass
    adv["real_benchmark_pass_rate"] = round(n_bench_pass / max(n_bench, 1), 4)

    payload: dict[str, Any] = {
        "generated_at_utc": utc_now_iso(),
        "seed": seed,
        "elapsed_s": round(time.perf_counter() - t_start, 2),
        "sigma_al_mas": round(sigma_al, 4),
        "far": far_summary,
        "completeness": {
            "n_injections": len(inj_results),
            "n_recovered": sum(1 for r in inj_results if r["recovered"]),
            "overall": round(sum(1 for r in inj_results if r["recovered"]) / max(len(inj_results), 1), 4),
            "by_snr": by_snr,
            "by_period_d": by_period,
            "cells": cells,
        },
        "benchmarks": benchmarks,
        "adversarial": adv,
        "systematics": SYSTEMATICS_SUMMARY,
    }

    if out_path is not None:
        dest = Path(out_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(dest)

    return payload
