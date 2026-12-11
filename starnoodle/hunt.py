"""Batch orbital screening and false-positive vetting for Gaia DR4 epoch astrometry and RVs."""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from starnoodle import gaia
from starnoodle.gaia import load_epoch_astrometry, load_epoch_rv
from starnoodle.orbit import (
    JointOrbitResult,
    OrbitResult,
    OrbitWithAccelResult,
    fit_joint_orbit,
    fit_orbit,
    fit_orbit_with_acceleration,
    loto_stability,
)

SOLAR_TO_JUPITER_MASS = 1047.348644


def assign_tier(
    result: OrbitResult,
    *,
    passed: bool,
    loto_max_sigma: float | None = None,
    ipd_harmonic: float | None = None,
    rv_confirmed: bool = False,
) -> str:
    """Assign deterministic quality tier: GOLD, VERIFIED, PROVISIONAL, or REJECTED."""
    if not passed:
        return "REJECTED"
    is_dirty_psf = ipd_harmonic is not None and np.isfinite(ipd_harmonic) and float(ipd_harmonic) >= 0.15
    is_loto_sensitive = loto_max_sigma is not None and np.isfinite(loto_max_sigma) and float(loto_max_sigma) > 2.5
    is_aliased = np.isfinite(result.alias_dbic) and float(result.alias_dbic) < 10.0
    if (
        is_dirty_psf
        or is_loto_sensitive
        or is_aliased
        or result.tuwe_orbit > 2.0
        or (result.n_cycles < 0.75 and not rv_confirmed)
    ):
        return "PROVISIONAL"
    psf_gold = ipd_harmonic is None or not np.isfinite(ipd_harmonic) or float(ipd_harmonic) < 0.05
    loto_gold = loto_max_sigma is None or not np.isfinite(loto_max_sigma) or float(loto_max_sigma) <= 1.0
    rv_ok_gold = True
    if isinstance(result, JointOrbitResult):
        rv_ok_gold = rv_confirmed or (result.semi_amplitude_kms < 5.0 and result.rv_dbic_vs_const >= 0.0)
    if (
        psf_gold
        and loto_gold
        and result.tuwe_orbit <= 1.5
        and result.n_cycles >= 1.0
        and result.significance >= 10.0
        and rv_ok_gold
    ):
        return "GOLD"
    return "VERIFIED"


def absolute_g_mag(phot_g_mean_mag: float | None, parallax: float | None) -> float | None:
    """Compute Gaia absolute magnitude M_G = G + 5*log10(parallax/100)."""
    if phot_g_mean_mag is None or parallax is None:
        return None
    if not (np.isfinite(phot_g_mean_mag) and np.isfinite(parallax)) or float(parallax) <= 0.0:
        return None
    return float(phot_g_mean_mag) + 5.0 * float(np.log10(float(parallax) / 100.0))


def is_white_dwarf(mg: float | None, bp_rp: float | None) -> bool:
    """Return True if (M_G, BP-RP) lies on the Gaia white-dwarf cooling sequence."""
    if mg is None or bp_rp is None or not (np.isfinite(mg) and np.isfinite(bp_rp)):
        return False
    return float(mg) > 10.0 + 2.6 * float(bp_rp) and float(bp_rp) < 1.5 and float(mg) > 9.5


def is_mdwarf(mg: float | None, bp_rp: float | None) -> bool:
    """Return True if (M_G, BP-RP) lies on the low-mass M-dwarf main sequence."""
    if mg is None or bp_rp is None or not (np.isfinite(mg) and np.isfinite(bp_rp)):
        return False
    return not is_white_dwarf(mg, bp_rp) and float(mg) > 8.5 and float(bp_rp) > 1.8


def estimate_host_mass(
    *,
    phot_g_mean_mag: float | None = None,
    parallax: float | None = None,
    bp_rp: float | None = None,
    mass_flame: float | None = None,
    mass_gspphot: float | None = None,
    mh_gspphot: float | None = None,
    logg_gspphot: float | None = None,
) -> tuple[float | None, float | None, str]:
    """Estimate host mass (M_sun) with empirical WD, M-dwarf, and halo-giant relations."""
    mg = absolute_g_mag(phot_g_mean_mag, parallax)
    mf = float(mass_flame) if mass_flame is not None and np.isfinite(mass_flame) else None
    mgsp = float(mass_gspphot) if mass_gspphot is not None and np.isfinite(mass_gspphot) else None
    mh = float(mh_gspphot) if mh_gspphot is not None and np.isfinite(mh_gspphot) else None
    logg = float(logg_gspphot) if logg_gspphot is not None and np.isfinite(logg_gspphot) else None

    # 1. White dwarf cooling sequence: always override MS/giant ap_xp masses.
    if is_white_dwarf(mg, bp_rp):
        return 0.60, 0.10, "empirical_wd"

    # 2. M dwarfs: cubic Pecaut & Mamajek / Mann+2019 M_G -> M1 relation when mass_flame is absent or biased.
    if is_mdwarf(mg, bp_rp) and mg is not None:
        if mf is not None and 0.08 <= mf <= 0.70:
            return mf, round(0.08 * mf, 4), "mass_flame"
        x = float(np.clip(mg, 7.5, 16.5)) - 11.0
        log10_m1 = -0.525565 - 0.131881 * x - 0.004846 * (x**2) + 0.001872 * (x**3)
        m1 = float(np.clip(10.0**log10_m1, 0.08, 0.65))
        return m1, round(0.08 * m1, 4), "empirical_mdwarf"

    # 3. Metal-poor halo giant fallback.
    if mh is not None and logg is not None and mh < -1.0 and logg < 3.5:
        if mf is not None and 0.5 <= mf <= 5.0:
            return mf, None, "mass_flame"
        if mgsp is not None and 0.5 <= mgsp <= 5.0:
            return mgsp, None, "mass_gspphot"
        return 0.85, 0.15, "empirical_halo_giant"

    # 4. General FGK/giant star.
    if mf is not None and mf > 0.0:
        return mf, None, "mass_flame"
    if mgsp is not None and mgsp > 0.0:
        return mgsp, None, "mass_gspphot"
    return None, None, "none"


def classify_companion(
    m1: float | None,
    m2: float | None,
    f_m: float,
    ipd_harmonic: float | None = None,
    *,
    is_wd_host: bool = False,
    is_hierarchical_triple: bool = False,
    is_dark_compact: bool = False,
) -> str:
    """Classify a vetted orbital companion from host type, masses, mass function, and PSF cleanliness."""
    if is_dark_compact:
        return "dark_compact_candidate"

    clean_psf = ipd_harmonic is None or not np.isfinite(ipd_harmonic) or float(ipd_harmonic) < 0.1
    m2_f = float(m2) if m2 is not None and np.isfinite(m2) else None
    m1_f = float(m1) if m1 is not None and np.isfinite(m1) else None
    fm_f = float(f_m) if np.isfinite(f_m) else None

    if is_wd_host:
        if m2_f is not None and m2_f >= 0.15:
            return "double_degenerate_wd_candidate"
        if m2_f is not None and m2_f < 0.08:
            return "wd_substellar_candidate"
        return "stellar_or_wd_binary"

    if m2_f is not None:
        if m2_f < 0.0124:
            return "exoplanet_candidate"
        if m2_f < 0.076:
            return "brown_dwarf_candidate"
    elif fm_f is not None:
        if fm_f < 5e-6:
            return "exoplanet_candidate"
        if fm_f < 4e-4:
            return "brown_dwarf_candidate"

    if is_hierarchical_triple:
        return "hierarchical_triple"

    if m2_f is not None and m1_f is not None and m2_f > m1_f and clean_psf:
        return "dark_companion"
    if m2_f is None and fm_f is not None and fm_f >= 3.0 and clean_psf:
        return "dark_companion"
    return "stellar_or_wd_binary"


@dataclass(frozen=True)
class VettingCriteria:
    """Thresholds separating genuine Keplerian orbits from noise, acceleration, jerk, and RV nulls."""

    min_dbic_vs_single: float = 25.0
    min_dbic_vs_accel: float = 20.0
    min_dbic_vs_jerk: float = 20.0
    min_significance: float = 5.0
    max_eccentricity: float = 0.985
    max_tuwe_orbit: float = 3.0
    max_phase_gap: float = 0.65
    min_cycles: float = 0.4
    max_period_rel_err: float = 0.5
    min_rv_dbic: float = -10.0
    rv_confirm_dbic: float = 10.0
    min_dbic_vs_orbit12: float = 25.0


@dataclass(frozen=True)
class HuntCandidate:
    """Screening outcome for a single epoch-astrometry (and optional epoch-RV) target."""

    source_id: int | None
    path: str
    passed: bool
    reasons: tuple[str, ...]
    result: OrbitResult | None
    m1: float | None = None
    m2: float | None = None
    m2_error: float | None = None
    classification: str | None = None
    tier: str = "REJECTED"
    loto_max_sigma: float | None = None
    loto_max_dp_rel: float | None = None
    loto_max_de: float | None = None
    rv_confirmed: bool = False
    elapsed_s: float = 0.0
    error: str | None = None
    metadata: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        row: dict[str, object] = {
            "source_id": self.source_id,
            "path": self.path,
            "passed": self.passed,
            "tier": self.tier,
            "rv_confirmed": self.rv_confirmed,
            "classification": self.classification,
            "loto_max_sigma": self.loto_max_sigma,
            "loto_max_dp_rel": self.loto_max_dp_rel,
            "loto_max_de": self.loto_max_de,
            "reasons": list(self.reasons),
            "elapsed_s": self.elapsed_s,
            "error": self.error,
        }
        if self.metadata:
            row["metadata"] = dict(self.metadata)
        if self.result is not None:
            row.update(self.result.to_dict())
        if self.m1 is not None:
            row["m1"] = self.m1
        if self.m2 is not None:
            row["m2"] = self.m2
            row["m2_error"] = self.m2_error
        return row


def vet_orbit(result: OrbitResult, criteria: VettingCriteria | None = None) -> tuple[bool, tuple[str, ...]]:
    """Vet a fitted OrbitResult (or JointOrbitResult) against astrometric and RV null models."""
    c = criteria or VettingCriteria()
    reasons: list[str] = []

    if not np.isfinite(result.dbic_vs_single) or result.dbic_vs_single < c.min_dbic_vs_single:
        reasons.append(f"dbic_vs_single={result.dbic_vs_single:.1f}<{c.min_dbic_vs_single:g}")
    if not np.isfinite(result.dbic_vs_accel) or result.dbic_vs_accel < c.min_dbic_vs_accel:
        reasons.append(f"dbic_vs_accel={result.dbic_vs_accel:.1f}<{c.min_dbic_vs_accel:g}")
    if not np.isfinite(result.dbic_vs_jerk) or result.dbic_vs_jerk < c.min_dbic_vs_jerk:
        reasons.append(f"dbic_vs_jerk={result.dbic_vs_jerk:.1f}<{c.min_dbic_vs_jerk:g}")
    if not np.isfinite(result.significance) or result.significance < c.min_significance:
        reasons.append(f"a0/err={result.significance:.1f}<{c.min_significance:g}")
    if not np.isfinite(result.eccentricity) or result.eccentricity >= c.max_eccentricity:
        reasons.append(f"e={result.eccentricity:.3f}>={c.max_eccentricity:g}")
    if not np.isfinite(result.tuwe_orbit) or result.tuwe_orbit > c.max_tuwe_orbit:
        reasons.append(f"tuwe_orbit={result.tuwe_orbit:.2f}>{c.max_tuwe_orbit:g}")
    if not np.isfinite(result.max_phase_gap) or result.max_phase_gap > c.max_phase_gap:
        reasons.append(f"phase_gap={result.max_phase_gap:.2f}>{c.max_phase_gap:g}")
    if not np.isfinite(result.n_cycles) or result.n_cycles < c.min_cycles:
        reasons.append(f"n_cycles={result.n_cycles:.2f}<{c.min_cycles:g}")
    rel_p_err = result.period_error / result.period if result.period > 0.0 else float("inf")
    if not np.isfinite(rel_p_err) or rel_p_err > c.max_period_rel_err:
        reasons.append(f"sigma_P/P={rel_p_err:.2f}>{c.max_period_rel_err:g}")
    if isinstance(result, JointOrbitResult) and (
        not np.isfinite(result.rv_dbic_vs_const) or result.rv_dbic_vs_const < c.min_rv_dbic
    ):
        reasons.append(f"rv_dbic={result.rv_dbic_vs_const:.1f}<{c.min_rv_dbic:g}")
    if isinstance(result, OrbitWithAccelResult) and (
        not np.isfinite(result.dbic_vs_orbit12) or result.dbic_vs_orbit12 < c.min_dbic_vs_orbit12
    ):
        reasons.append(f"dbic_14v12={result.dbic_vs_orbit12:.1f}<{c.min_dbic_vs_orbit12:g}")

    return len(reasons) == 0, tuple(reasons)


def _load_manifest(manifest_path: Path | None) -> dict[int, dict[str, object]]:
    if manifest_path is None or not manifest_path.exists():
        return {}
    df = pd.read_csv(manifest_path)
    if "source_id" not in df.columns:
        return {}
    out: dict[int, dict[str, object]] = {}
    for row in df.to_dict(orient="records"):
        sid = row.get("source_id")
        if pd.notna(sid):
            out[int(sid)] = {k: v for k, v in row.items() if k != "source_id" and pd.notna(v)}
    return out


def _discover_csvs(directory: Path) -> list[Path]:
    paths = sorted(directory.glob("*.epoch_astrometry.csv"))
    if paths:
        return paths
    return sorted(
        p for p in directory.glob("*.csv") if p.name != "manifest.csv" and not p.name.endswith(".epoch_rv.csv")
    )


def hunt_directory(
    directory: str | Path,
    *,
    criteria: VettingCriteria | None = None,
    manifest: str | Path | None = None,
    use_rv: bool = False,
    check_triples: bool = True,
    run_loto: bool = False,
    m1_default: float | None = None,
    max_period: float | None = None,
    min_period: float = 10.0,
    clip_sigma: float | None = 3.0,
    transit_clip_sigma: float | None = 3.0,
) -> list[HuntCandidate]:
    """Screen all epoch-astrometry CSVs in a directory (optionally pairing epoch RVs) and return ranked results."""
    root = Path(directory)
    if not root.is_dir():
        raise FileNotFoundError(f"hunt directory not found: {root}")

    manifest_path = Path(manifest) if manifest is not None else root / "manifest.csv"
    meta_by_sid = _load_manifest(manifest_path)
    csv_paths = _discover_csvs(root)
    crit = criteria or VettingCriteria()

    candidates: list[HuntCandidate] = []
    for path in csv_paths:
        stem = path.name.split(".")[0]
        sid = int(stem) if stem.isdigit() else None
        meta = dict(meta_by_sid.get(sid, {})) if sid is not None else {}

        t0 = time.perf_counter()
        try:
            df = load_epoch_astrometry(path)
            df_rv = None
            if use_rv and sid is not None:
                rv_path = root / f"{sid}.epoch_rv.csv"
                if rv_path.exists():
                    loaded_rv = load_epoch_rv(rv_path)
                    if len(loaded_rv) > 0:
                        df_rv = loaded_rv

            if df_rv is not None:
                res: OrbitResult = fit_joint_orbit(
                    df,
                    df_rv,
                    max_period=max_period,
                    min_period=min_period,
                    clip_sigma=clip_sigma,
                    transit_clip_sigma=transit_clip_sigma,
                )
            else:
                res = fit_orbit(
                    df,
                    max_period=max_period,
                    min_period=min_period,
                    clip_sigma=clip_sigma,
                    transit_clip_sigma=transit_clip_sigma,
                )
            elapsed_s = time.perf_counter() - t0
        except Exception as exc:
            elapsed_s = time.perf_counter() - t0
            candidates.append(
                HuntCandidate(
                    source_id=sid,
                    path=str(path),
                    passed=False,
                    reasons=("fit_failed",),
                    result=None,
                    elapsed_s=elapsed_s,
                    error=str(exc),
                    metadata=meta,
                )
            )
            continue

        passed, reasons = vet_orbit(res, crit)

        # Check 14-parameter inner-orbit + outer-acceleration model when 12p fit fails vetting.
        if not passed and check_triples and res.n_transits > 14:
            try:
                t_tr0 = time.perf_counter()
                res14 = fit_orbit_with_acceleration(
                    df,
                    orbit12=res,
                    min_period=min_period,
                    clip_sigma=clip_sigma,
                    transit_clip_sigma=transit_clip_sigma,
                )
                elapsed_s += time.perf_counter() - t_tr0
                passed14, _ = vet_orbit(res14, crit)
                if passed14:
                    res = res14
                    passed = True
                    reasons = ()
            except (ValueError, RuntimeError, np.linalg.LinAlgError):
                pass

        rv_confirmed = isinstance(res, JointOrbitResult) and res.rv_dbic_vs_const >= crit.rv_confirm_dbic
        m1_val = meta.get("m1")
        m1 = float(m1_val) if isinstance(m1_val, (int, float)) else m1_default
        m2 = None
        m2_err = None
        if m1 is not None and np.isfinite(res.mass_function) and res.mass_function >= 0.0:
            m2, m2_err = res.companion_mass(m1)

        ipd_val = meta.get("ipd_gof_harmonic_amplitude")
        ipd_harmonic = float(ipd_val) if isinstance(ipd_val, (int, float)) else None
        if passed:
            if isinstance(res, OrbitWithAccelResult):
                classification = "hierarchical_triple"
            else:
                classification = classify_companion(m1, m2, res.mass_function, ipd_harmonic=ipd_harmonic)
        elif res.eccentricity >= crit.max_eccentricity and res.dbic_vs_jerk >= 50.0 and res.tuwe_orbit <= 1.5:
            classification = "high_e_boundary_candidate"
        else:
            classification = None

        loto_max_sigma = None
        loto_max_dp_rel = None
        loto_max_de = None
        if passed and run_loto:
            loto = loto_stability(
                df,
                res,
                df_rv=df_rv if isinstance(res, JointOrbitResult) else None,
                clip_sigma=clip_sigma,
                transit_clip_sigma=transit_clip_sigma,
            )
            loto_max_sigma = float(loto["max_sigma"])
            loto_max_dp_rel = float(loto["max_dp_rel"])
            loto_max_de = float(loto["max_de"])

        tier = assign_tier(
            res,
            passed=passed,
            loto_max_sigma=loto_max_sigma,
            ipd_harmonic=ipd_harmonic,
            rv_confirmed=rv_confirmed,
        )

        candidates.append(
            HuntCandidate(
                source_id=sid,
                path=str(path),
                passed=passed,
                reasons=reasons,
                result=res,
                m1=m1,
                m2=m2,
                m2_error=m2_err,
                classification=classification,
                tier=tier,
                loto_max_sigma=loto_max_sigma,
                loto_max_dp_rel=loto_max_dp_rel,
                loto_max_de=loto_max_de,
                rv_confirmed=rv_confirmed,
                elapsed_s=elapsed_s,
                metadata=meta,
            )
        )

    def _sort_key(c: HuntCandidate) -> tuple[int, int, float, float]:
        if c.result is None:
            return (2, 0, 0.0, 0.0)
        if c.passed:
            return (0, 0 if c.rv_confirmed else 1, -c.result.dbic_vs_jerk, -c.result.significance)
        return (1, 0, -c.result.dbic_vs_single, -c.result.significance)

    candidates.sort(key=_sort_key)
    return candidates


def _format_m2(m2: float | None, classification: str | None) -> str:
    if m2 is None or not np.isfinite(m2):
        return "-"
    if classification in (
        "exoplanet_candidate",
        "brown_dwarf_candidate",
        "wd_substellar_candidate",
        "exoplanet",
        "brown_dwarf",
    ):
        return f"{m2 * SOLAR_TO_JUPITER_MASS:.2f} Mj"
    return f"{m2:.3g} Ms"


def format_hunt_report(candidates: Sequence[HuntCandidate]) -> str:
    """Format a concise ranked discovery table of passed orbital candidates and rejected false positives."""
    passed = [c for c in candidates if c.passed and c.result is not None]
    rejected = [c for c in candidates if not c.passed]
    n_rv_conf = sum(1 for c in passed if c.rv_confirmed)
    rv_note = f" ({n_rv_conf} RV-confirmed)" if n_rv_conf else ""
    lines = [f"Hunt summary: {len(passed)} passed{rv_note}, {len(rejected)} rejected ({len(candidates)} total)"]

    if passed:
        lines.append("\n=== Passed Orbital Candidates ===")
        lines.append(
            f"{'source_id':20s} {'P (d)':>9s} {'e':>6s} {'a0 (mas)':>9s} {'i (deg)':>7s} "
            f"{'K1 (km/s)':>9s} {'f_M (Msun)':>10s} {'M2':>10s} {'TUWE':>11s} {'dBIC_j':>8s}  class / status"
        )
        for c in passed:
            r = c.result
            assert r is not None
            sid = str(c.source_id) if c.source_id is not None else Path(c.path).name[:20]
            m2_str = _format_m2(c.m2, c.classification)
            tuwe_str = f"{r.tuwe_single:.1f}->{r.tuwe_orbit:.2f}"
            if isinstance(r, JointOrbitResult):
                k1_str = f"{r.semi_amplitude_kms:.2f}"
                rv_status = (
                    f"RV-confirmed ({r.rv_dbic_vs_const:+.1f})"
                    if c.rv_confirmed
                    else f"astro+RV ({r.rv_dbic_vs_const:+.1f})"
                )
            elif isinstance(r, OrbitWithAccelResult):
                k1_str = "-"
                rv_status = f"14p+acc ({r.accel_mag:.2f} mas/yr2, dBIC14={r.dbic_vs_orbit12:+.1f})"
            else:
                k1_str = "-"
                rv_status = "astro-only"
            cls_str = c.classification or "-"
            lines.append(
                f"{sid:20s} {r.period:9.2f} {r.eccentricity:6.3f} {r.semi_major_axis:9.3f} "
                f"{r.inclination:7.1f} {k1_str:>9s} {r.mass_function:10.3g} {m2_str:>10s} "
                f"{tuwe_str:>11s} {r.dbic_vs_jerk:8.1f}  {cls_str} | {rv_status}"
            )

    if rejected:
        lines.append("\n=== Rejected Candidates ===")
        lines.append(
            f"{'source_id':20s} {'P (d)':>9s} {'a0/err':>7s} {'dBIC_s':>8s} {'dBIC_a':>8s} {'dBIC_j':>8s}  reasons"
        )
        for c in rejected:
            sid = str(c.source_id) if c.source_id is not None else Path(c.path).name[:20]
            if c.result is None:
                lines.append(f"{sid:20s} {'-':>9s} {'-':>7s} {'-':>8s} {'-':>8s} {'-':>8s}  fit_failed: {c.error}")
            else:
                r = c.result
                note = f" [{c.classification}]" if c.classification else ""
                lines.append(
                    f"{sid:20s} {r.period:9.2f} {r.significance:7.1f} {r.dbic_vs_single:8.1f} "
                    f"{r.dbic_vs_accel:8.1f} {r.dbic_vs_jerk:8.1f}  {', '.join(c.reasons)}{note}"
                )

    return "\n".join(lines)


def format_hunt_markdown(candidates: Sequence[HuntCandidate], *, title: str = "Gaia DR4 Orbit Hunt Report") -> str:
    """Format a markdown discovery dossier for passed orbital candidates and rejected targets."""
    passed = [c for c in candidates if c.passed and c.result is not None]
    rejected = [c for c in candidates if not c.passed]
    n_rv_conf = sum(1 for c in passed if c.rv_confirmed)
    lines = [
        f"# {title}",
        "",
        f"- **Total screened**: {len(candidates)}",
        f"- **Passed**: {len(passed)} ({n_rv_conf} RV-confirmed)",
        f"- **Rejected**: {len(rejected)}",
        "",
    ]

    if passed:
        lines.extend(
            [
                "## Passed Orbital Candidates",
                "",
                "| Source ID | Class | P (d) | e | a0 (mas) | i (deg) | K1 (km/s) | f_M (M_sun) | M2 | TUWE | dBIC_j | Status |",
                "|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---|",
            ]
        )
        for c in passed:
            r = c.result
            assert r is not None
            sid = f"`{c.source_id}`" if c.source_id is not None else f"`{Path(c.path).name}`"
            m2_str = _format_m2(c.m2, c.classification)
            tuwe_str = f"{r.tuwe_single:.1f} -> {r.tuwe_orbit:.2f}"
            if isinstance(r, JointOrbitResult):
                k1_str = f"{r.semi_amplitude_kms:.2f}"
                status = (
                    f"RV-confirmed ({r.rv_dbic_vs_const:+.1f})"
                    if c.rv_confirmed
                    else f"astro+RV ({r.rv_dbic_vs_const:+.1f})"
                )
            elif isinstance(r, OrbitWithAccelResult):
                k1_str = "-"
                status = f"14p+acc ({r.accel_mag:.2f} mas/yr^2, dBIC14={r.dbic_vs_orbit12:+.1f})"
            else:
                k1_str = "-"
                status = "astro-only"
            lines.append(
                f"| {sid} | {c.classification or '-'} | {r.period:.2f} ± {r.period_error:.2f} | "
                f"{r.eccentricity:.3f} ± {r.eccentricity_error:.3f} | "
                f"{r.semi_major_axis:.3f} ± {r.semi_major_axis_error:.3f} | "
                f"{r.inclination:.1f} ± {r.inclination_error:.1f} | {k1_str} | "
                f"{r.mass_function:.3g} | {m2_str} | {tuwe_str} | {r.dbic_vs_jerk:.1f} | {status} |"
            )
        lines.append("")

    if rejected:
        lines.extend(
            [
                "## Rejected Candidates",
                "",
                "| Source ID | P (d) | a0/err | dBIC_s | dBIC_a | dBIC_j | Reasons |",
                "|---|---:|---:|---:|---:|---:|---|",
            ]
        )
        for c in rejected:
            sid = f"`{c.source_id}`" if c.source_id is not None else f"`{Path(c.path).name}`"
            if c.result is None:
                lines.append(f"| {sid} | - | - | - | - | - | fit_failed: {c.error} |")
            else:
                r = c.result
                note = f" [{c.classification}]" if c.classification else ""
                lines.append(
                    f"| {sid} | {r.period:.2f} | {r.significance:.1f} | {r.dbic_vs_single:.1f} | "
                    f"{r.dbic_vs_accel:.1f} | {r.dbic_vs_jerk:.1f} | {', '.join(c.reasons)}{note} |"
                )
        lines.append("")

    return "\n".join(lines)


def fetch_and_hunt(
    niche: str,
    out_dir: str | Path,
    *,
    limit: int = 10,
    criteria: VettingCriteria | None = None,
    check_triples: bool = True,
    max_period: float | None = None,
    min_period: float = 10.0,
    clip_sigma: float | None = 3.0,
    transit_clip_sigma: float | None = 3.0,
) -> list[HuntCandidate]:
    """Query TAP for a target niche, fetch epoch CSVs with resume/partial tolerance, and run vetted hunt."""
    if niche not in gaia.NICHE_REGISTRY:
        valid = ", ".join(repr(k) for k in gaia.NICHE_REGISTRY)
        raise ValueError(f"unknown hunt niche {niche!r}; expected one of {valid}")
    query_fn = getattr(gaia, gaia.NICHE_REGISTRY[niche].__name__, gaia.NICHE_REGISTRY[niche])
    manifest_df = query_fn(limit=limit)
    fetch_rv = niche in ("unmodeled", "dark", "halo_bh", "accel_upgrade")

    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)
    manifest_path = dest / "manifest.csv"
    manifest_df.to_csv(manifest_path, index=False)

    if len(manifest_df) == 0:
        return []

    source_ids = [int(sid) for sid in manifest_df["source_id"].tolist()]
    gaia.fetch_epoch_astrometry_batch(source_ids, dest_dir=dest, ignore_errors=True)
    if fetch_rv:
        gaia.fetch_epoch_rv_batch(source_ids, dest_dir=dest, ignore_errors=True)

    return hunt_directory(
        dest,
        criteria=criteria,
        manifest=manifest_path,
        use_rv=fetch_rv,
        check_triples=check_triples,
        max_period=max_period,
        min_period=min_period,
        clip_sigma=clip_sigma,
        transit_clip_sigma=transit_clip_sigma,
    )
