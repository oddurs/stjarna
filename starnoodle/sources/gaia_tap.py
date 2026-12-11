"""ESA Gaia DR4 TAP queries, curated benchmarks, NSS verification, and niche discovery queries."""

from __future__ import annotations

import io
import re
import sys
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.parse import urlencode
from urllib.request import Request

import numpy as np
import pandas as pd

from starnoodle.sources.http import GaiaServiceError, finite_float, http_fetch

_SQL_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

TAP_URL = "https://gea.esac.esa.int/tap-server/tap/sync"

ORBIT_ELEMENTS: tuple[str, ...] = (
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
ORBIT_METADATA_COLUMNS: tuple[str, ...] = (
    "solution_type",
    "significance",
    "astrometric_jitter",
)


@dataclass(frozen=True)
class BenchmarkTarget:
    """Curated real Gaia DR4 benchmark target."""

    key: str
    name: str
    source_id: int
    category: str
    table: str = "nss_two_body_orbit"
    where: str = ""
    max_period: float = 3000.0
    m1: float | None = None
    notes: str = ""


BENCHMARKS: dict[str, BenchmarkTarget] = {
    "gaia4": BenchmarkTarget(
        key="gaia4",
        name="Gaia-4",
        source_id=1457486023639239296,
        category="exoplanet",
        table="nss_two_body_orbit",
        where="AND solution_type='Orbital'",
        max_period=2500.0,
        m1=0.644,
        notes="Confirmed ~12 M_Jup astrometric exoplanet; P=581 d, e=0.45, a0=0.264 mas",
    ),
    "exo2748": BenchmarkTarget(
        key="exo2748",
        name="Gaia DR4 2748838035046013696",
        source_id=2748838035046013696,
        category="exoplanet",
        table="nss_two_body_orbit",
        where="AND solution_type='Orbital'",
        max_period=3000.0,
        m1=0.723,
        notes="High-significance (~36 sigma) ~6.4 M_Jup exoplanet candidate; P=1618 d, e=0.074",
    ),
    "bh1": BenchmarkTarget(
        key="bh1",
        name="Gaia BH1",
        source_id=4373465352415301632,
        category="black_hole",
        table="nss_two_body_orbit",
        where="AND solution_type='Orbital'",
        max_period=2000.0,
        m1=0.931,
        notes="Confirmed BH (M2=8.7 M_sun); P=185.3 d, e=0.466, a0=2.70 mas",
    ),
    "bh3": BenchmarkTarget(
        key="bh3",
        name="Gaia BH3 (Gaia-only)",
        source_id=4318465066420528000,
        category="black_hole",
        table="nss_two_body_orbit",
        where="",
        max_period=6000.0,
        m1=0.807,
        notes="Confirmed 31 M_sun BH with P>2x baseline (P=4400 d, e=0.739, a0=28.2 mas)",
    ),
    "bh3-combined": BenchmarkTarget(
        key="bh3-combined",
        name="Gaia BH3 (Gaia+ground RV)",
        source_id=4318465066420528000,
        category="black_hole",
        table="bh_two_body_orbit",
        where="",
        max_period=6000.0,
        m1=0.807,
        notes="Gaia BH3 reference solution combined with ground-based RV",
    ),
    "bh16": BenchmarkTarget(
        key="bh16",
        name="Gaia BH16",
        source_id=4235627310590648832,
        category="black_hole",
        table="nss_two_body_orbit",
        where="AND solution_type='Orbital'",
        max_period=2500.0,
        m1=0.912,
        notes="High-eccentricity confirmed BH (e=0.905, P=925.5 d, M2=7.6 M_sun)",
    ),
    "bh17": BenchmarkTarget(
        key="bh17",
        name="Gaia BH17",
        source_id=4306674419080509312,
        category="black_hole",
        table="nss_two_body_orbit",
        where="AND solution_type='Orbital'",
        max_period=500.0,
        m1=2.176,
        notes="Short-period circular confirmed BH (P=21.65 d, e~0, M2=7.8 M_sun)",
    ),
    "bh18": BenchmarkTarget(
        key="bh18",
        name="Gaia BH18",
        source_id=4631221011454900864,
        category="black_hole",
        table="nss_two_body_orbit",
        where="AND solution_type='Orbital'",
        max_period=4000.0,
        m1=1.012,
        notes="Long-period low-e confirmed BH (P=1902 d, e=0.064, M2=17.2 M_sun)",
    ),
    "bh21": BenchmarkTarget(
        key="bh21",
        name="Gaia BH21",
        source_id=4967649197068254080,
        category="black_hole",
        table="nss_two_body_orbit",
        where="AND solution_type='Orbital'",
        max_period=1500.0,
        m1=0.370,
        notes="Near-circular high-jitter confirmed BH (P=172.8 d, e=0.030, jitter=0.31 mas)",
    ),
}

_DEFAULT_SCAN_RANGES: tuple[tuple[int, int], ...] = tuple(
    (base * 10**16, (base + 1) * 10**16)
    for base in (
        110,
        140,
        175,
        210,
        250,
        290,
        330,
        360,
        400,
        440,
        480,
        510,
        540,
        570,
        610,
        640,
        660,
        675,
        190,
        270,
    )
)


def tap_query(
    adql: str,
    *,
    timeout: float = 30.0,
    retries: int = 3,
    backoff: float = 1.5,
    tap_url: str = TAP_URL,
) -> pd.DataFrame:
    """Run a synchronous ADQL query against the ESA Gaia TAP service and return a DataFrame."""
    params = urlencode({"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": adql})
    req = Request(f"{tap_url}?{params}", headers={"User-Agent": "starnoodle/0.1"})
    payload = http_fetch(req, timeout=timeout, retries=retries, backoff=backoff, label="Gaia TAP query")
    if not payload.strip():
        return pd.DataFrame()
    try:
        return pd.read_csv(io.BytesIO(payload))
    except pd.errors.EmptyDataError:
        return pd.DataFrame()


_ORIG_TAP_QUERY = tap_query


def _active_tap_query():
    if tap_query is not _ORIG_TAP_QUERY:
        return tap_query
    gaia_mod = sys.modules.get("starnoodle.gaia")
    if gaia_mod is not None:
        fn = getattr(gaia_mod, "tap_query", _ORIG_TAP_QUERY)
        if fn is not _ORIG_TAP_QUERY:
            return fn
    return tap_query


def fetch_published_orbit(
    source_id: int | str,
    table: str = "nss_two_body_orbit",
    where: str = "",
    *,
    columns: Sequence[str] | None = None,
    timeout: float = 30.0,
    retries: int = 3,
) -> pd.Series:
    """Fetch published Gaia DR4 orbital elements and metadata for a source from TAP."""
    sid = int(source_id)
    if sid <= 0:
        raise ValueError(f"source_id must be a positive integer, got {source_id!r}")
    if not _SQL_IDENT_RE.fullmatch(table):
        raise ValueError(f"Invalid Gaia TAP table identifier: {table!r}")
    if columns is None:
        selected = [col for elem in ORBIT_ELEMENTS for col in (elem, f"{elem}_error")]
        selected.extend(ORBIT_METADATA_COLUMNS)
    else:
        selected = list(columns)
        if not selected:
            raise ValueError("columns must not be empty")
        for col in selected:
            if not _SQL_IDENT_RE.fullmatch(col):
                raise ValueError(f"Invalid Gaia TAP column identifier: {col!r}")
    col_sql = ",".join(selected)
    adql = f"SELECT {col_sql} FROM gaiadr4.{table} WHERE source_id={sid} {where}".strip()
    df = _active_tap_query()(adql, timeout=timeout, retries=retries)
    if df.empty:
        raise LookupError(f"No row found in gaiadr4.{table} for source_id={sid} {where}".strip())
    return df.iloc[0]


def query_benchmark_catalog(
    *,
    limit_per_category: int = 10,
    timeout: float = 30.0,
    retries: int = 3,
) -> pd.DataFrame:
    """Query ESA Gaia DR4 TAP to assemble a diverse catalog of real benchmark targets."""
    n = int(limit_per_category)
    query_fn = _active_tap_query()
    frames: list[pd.DataFrame] = []

    bh_df = query_fn(
        f"SELECT TOP {n} gaia_black_hole_name AS name, source_id, solution_type, period, "
        "eccentricity, semi_major_axis, parallax, significance, m1, m2, astrometric_jitter "
        "FROM gaiadr4.bh_two_body_orbit "
        "WHERE gaia_black_hole_name IS NOT NULL AND semi_major_axis IS NOT NULL "
        "ORDER BY significance DESC",
        timeout=timeout,
        retries=retries,
    )
    bh_df["category"] = "black_hole"
    frames.append(bh_df)

    exo_df = query_fn(
        f"SELECT TOP {n} o.source_id, o.solution_type, o.period, o.eccentricity, "
        "o.semi_major_axis, o.parallax, o.significance, m.m1, m.m2, o.astrometric_jitter "
        "FROM gaiadr4.nss_two_body_orbit o "
        "JOIN gaiadr4.nss_masses m ON o.source_id = m.source_id "
        "WHERE o.solution_type = 'Orbital' AND m.m2 IS NOT NULL AND m.m2 < 0.02 AND o.significance > 15 "
        "ORDER BY o.significance DESC",
        timeout=timeout,
        retries=retries,
    )
    exo_df["name"] = exo_df["source_id"].map(lambda sid: f"Gaia DR4 {sid}")
    exo_df["category"] = "exoplanet"
    frames.append(exo_df)

    ruwe_df = query_fn(
        f"SELECT TOP {n} source_id, parallax, phot_g_mean_mag, ruwe, astrometric_excess_noise "
        "FROM gaiadr4.gaia_source "
        "WHERE random_index < 200000 AND ruwe > 4.0 AND astrometric_excess_noise > 0.5 "
        "AND parallax > 5.0",
        timeout=timeout,
        retries=retries,
    )
    ruwe_df["name"] = ruwe_df["source_id"].map(lambda sid: f"Gaia DR4 {sid}")
    ruwe_df["category"] = "high_ruwe"
    frames.append(ruwe_df)

    return pd.concat(frames, ignore_index=True, sort=False)


def verify_unmodeled_batch(
    source_ids: Sequence[int | str],
    *,
    timeout: float = 30.0,
    retries: int = 3,
    tap_url: str = TAP_URL,
) -> dict[int, dict[str, bool]]:
    """Batch-check whether Gaia DR4 source IDs are absent from NSS orbit, accel, and BH tables."""
    unique_ids = list(dict.fromkeys(int(sid) for sid in source_ids))
    if not unique_ids:
        return {}

    query_fn = _active_tap_query()
    ids_sql = ",".join(str(sid) for sid in unique_ids)
    tables = (
        ("in_nss_two_body", "gaiadr4.nss_two_body_orbit"),
        ("in_nss_accel", "gaiadr4.nss_acceleration_astro"),
        ("in_bh_two_body", "gaiadr4.bh_two_body_orbit"),
    )
    hits: dict[str, set[int]] = {}
    for key, table_name in tables:
        df = query_fn(
            f"SELECT source_id FROM {table_name} WHERE source_id IN ({ids_sql})",
            timeout=timeout,
            retries=retries,
            tap_url=tap_url,
        )
        hits[key] = set(df["source_id"].astype(int)) if not df.empty else set()

    out: dict[int, dict[str, bool]] = {}
    for sid in unique_ids:
        in_nss = sid in hits["in_nss_two_body"]
        in_acc = sid in hits["in_nss_accel"]
        in_bh = sid in hits["in_bh_two_body"]
        out[sid] = {
            "in_nss_two_body": in_nss,
            "in_nss_accel": in_acc,
            "in_bh_two_body": in_bh,
            "unmodeled": not (in_nss or in_acc or in_bh),
        }
    return out


_ORIG_VERIFY_UNMODELED_BATCH = verify_unmodeled_batch


def _active_verify_unmodeled_batch():
    if verify_unmodeled_batch is not _ORIG_VERIFY_UNMODELED_BATCH:
        return verify_unmodeled_batch
    gaia_mod = sys.modules.get("starnoodle.gaia")
    if gaia_mod is not None:
        fn = getattr(gaia_mod, "verify_unmodeled_batch", _ORIG_VERIFY_UNMODELED_BATCH)
        if fn is not _ORIG_VERIFY_UNMODELED_BATCH:
            return fn
    return verify_unmodeled_batch


def query_unmodeled_candidates(
    *,
    limit: int = 15,
    ruwe_range: tuple[float, float] = (1.5, 5.0),
    min_excess_noise: float = 0.15,
    max_excess_noise: float | None = None,
    max_g_mag: float = 12.5,
    min_parallax: float = 2.0,
    min_good_obs_al: int = 250,
    min_visibility_periods: int = 25,
    min_rv_transits: int | None = 10,
    min_rv_renormalised_gof: float | None = 3.0,
    min_rv_error: float | None = None,
    max_ipd_harmonic: float = 0.05,
    sort_by: str = "rv_renormalised_gof",
    source_id_ranges: Sequence[tuple[int, int]] | None = None,
    timeout: float = 30.0,
    retries: int = 3,
) -> pd.DataFrame:
    """Query clean-PSF, high-RUWE Gaia DR4 stars absent from NSS orbit/accel tables."""
    out_cols = [
        "source_id",
        "ra",
        "dec",
        "parallax",
        "phot_g_mean_mag",
        "ruwe",
        "astrometric_excess_noise",
        "bp_rp",
        "rv_nb_transits",
        "rv_renormalised_gof",
        "radial_velocity_error",
        "m1",
        "teff_gspphot",
    ]
    query_fn = _active_tap_query()
    ranges = list(source_id_ranges) if source_id_ranges is not None else list(_DEFAULT_SCAN_RANGES)
    ruwe_lo, ruwe_hi = ruwe_range
    per_slice_limit = max(20, limit * 2)
    extra_clauses = []
    if max_excess_noise is not None:
        extra_clauses.append(f"AND astrometric_excess_noise <= {float(max_excess_noise)}")
    if min_rv_transits is not None:
        extra_clauses.append(f"AND rv_nb_transits >= {int(min_rv_transits)}")
    if min_rv_renormalised_gof is not None:
        extra_clauses.append(f"AND rv_renormalised_gof > {float(min_rv_renormalised_gof)}")
    if min_rv_error is not None:
        extra_clauses.append(f"AND radial_velocity_error > {float(min_rv_error)}")
    extra_sql = (" " + " ".join(extra_clauses)) if extra_clauses else ""

    def _query_slice(bounds: tuple[int, int]) -> pd.DataFrame:
        lo, hi = bounds
        adql = (
            f"SELECT TOP {per_slice_limit} source_id, ra, dec, parallax, phot_g_mean_mag, ruwe, "
            "astrometric_excess_noise, bp_rp, ipd_gof_harmonic_amplitude, visibility_periods_used, "
            "rv_nb_transits, rv_renormalised_gof, radial_velocity_error "
            "FROM gaiadr4.gaia_source "
            f"WHERE source_id BETWEEN {int(lo)} AND {int(hi)} "
            "AND ipd_frac_multi_peak = 0 "
            "AND ipd_frac_odd_win = 0 "
            f"AND (ipd_gof_harmonic_amplitude < {float(max_ipd_harmonic)} OR ipd_gof_harmonic_amplitude IS NULL) "
            f"AND ruwe BETWEEN {float(ruwe_lo)} AND {float(ruwe_hi)} "
            f"AND astrometric_excess_noise > {float(min_excess_noise)}"
            f"{extra_sql} "
            f"AND phot_g_mean_mag < {float(max_g_mag)} "
            f"AND parallax > {float(min_parallax)} "
            f"AND astrometric_n_good_obs_al > {int(min_good_obs_al)} "
            f"AND visibility_periods_used >= {int(min_visibility_periods)}"
        )
        return query_fn(adql, timeout=timeout, retries=retries)

    if len(ranges) == 1:
        parts = [_query_slice(ranges[0])]
    else:

        def _query_slice_safe(bounds: tuple[int, int]) -> pd.DataFrame | None:
            try:
                return _query_slice(bounds)
            except GaiaServiceError:
                return None

        with ThreadPoolExecutor(max_workers=min(5, len(ranges))) as pool:
            raw_parts = list(pool.map(_query_slice_safe, ranges))
        parts = [p for p in raw_parts if p is not None]
        if not parts:
            raise GaiaServiceError("All Gaia TAP candidate slice queries failed or timed out")

    non_empty = [p for p in parts if not p.empty]
    if not non_empty:
        return pd.DataFrame(columns=out_cols)

    df = pd.concat(non_empty, ignore_index=True).drop_duplicates(subset=["source_id"])
    ids_sql = ",".join(str(int(sid)) for sid in df["source_id"])
    nss = query_fn(
        f"SELECT source_id FROM gaiadr4.nss_two_body_orbit WHERE source_id IN ({ids_sql})",
        timeout=timeout,
        retries=retries,
    )
    acc = query_fn(
        f"SELECT source_id FROM gaiadr4.nss_acceleration_astro WHERE source_id IN ({ids_sql})",
        timeout=timeout,
        retries=retries,
    )
    excluded = set(nss["source_id"].astype(int)) | set(acc["source_id"].astype(int))
    df = df[~df["source_id"].astype(int).isin(excluded)]
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    sort_col = sort_by if sort_by in df.columns else "ruwe"
    df = df.sort_values(sort_col, ascending=False, ignore_index=True).head(limit)

    ids_sql = ",".join(str(int(sid)) for sid in df["source_id"])
    ap = query_fn(
        f"SELECT source_id, mass_flame, mass_gspphot, teff_gspphot FROM gaiadr4.ap_xp WHERE source_id IN ({ids_sql})",
        timeout=timeout,
        retries=retries,
    )
    if not ap.empty:
        ap = ap.drop_duplicates(subset=["source_id"])
        df = df.merge(ap, on="source_id", how="left")
        df["m1"] = df["mass_flame"].fillna(df["mass_gspphot"])
    else:
        df["m1"] = np.nan
        df["teff_gspphot"] = np.nan

    for col in out_cols:
        if col not in df.columns:
            df[col] = np.nan
    return df[out_cols].reset_index(drop=True)


def query_dark_companion_candidates(
    *,
    limit: int = 10,
    ruwe_range: tuple[float, float] = (1.4, 8.0),
    min_excess_noise: float = 0.15,
    max_g_mag: float = 13.0,
    min_parallax: float = 1.0,
    min_good_obs_al: int = 250,
    min_visibility_periods: int = 25,
    min_rv_transits: int = 10,
    min_rv_renormalised_gof: float = 10.0,
    min_rv_error: float = 8.0,
    max_ipd_harmonic: float = 0.05,
    source_id_ranges: Sequence[tuple[int, int]] | None = None,
    timeout: float = 30.0,
    retries: int = 3,
) -> pd.DataFrame:
    """Query clean-PSF unmodeled stars with large RV scatter (dark-companion / compact-object niche)."""
    return query_unmodeled_candidates(
        limit=limit,
        ruwe_range=ruwe_range,
        min_excess_noise=min_excess_noise,
        max_g_mag=max_g_mag,
        min_parallax=min_parallax,
        min_good_obs_al=min_good_obs_al,
        min_visibility_periods=min_visibility_periods,
        min_rv_transits=min_rv_transits,
        min_rv_renormalised_gof=min_rv_renormalised_gof,
        min_rv_error=min_rv_error,
        max_ipd_harmonic=max_ipd_harmonic,
        source_id_ranges=source_id_ranges,
        timeout=timeout,
        retries=retries,
    )


def query_exoplanet_candidates(
    *,
    limit: int = 12,
    ruwe_range: tuple[float, float] = (1.25, 3.0),
    min_excess_noise: float = 0.05,
    max_excess_noise: float = 0.50,
    max_g_mag: float = 13.0,
    min_parallax: float = 15.0,
    min_good_obs_al: int = 250,
    min_visibility_periods: int = 25,
    max_ipd_harmonic: float = 0.05,
    source_id_ranges: Sequence[tuple[int, int]] | None = None,
    timeout: float = 30.0,
    retries: int = 3,
) -> pd.DataFrame:
    """Query nearby (<67 pc) quiet clean-PSF unmodeled M/K/G dwarfs (Gaia-4 exoplanet niche)."""
    return query_unmodeled_candidates(
        limit=limit,
        ruwe_range=ruwe_range,
        min_excess_noise=min_excess_noise,
        max_excess_noise=max_excess_noise,
        max_g_mag=max_g_mag,
        min_parallax=min_parallax,
        min_good_obs_al=min_good_obs_al,
        min_visibility_periods=min_visibility_periods,
        min_rv_transits=None,
        min_rv_renormalised_gof=None,
        min_rv_error=None,
        max_ipd_harmonic=max_ipd_harmonic,
        sort_by="parallax",
        source_id_ranges=source_id_ranges,
        timeout=timeout,
        retries=retries,
    )


def query_halo_bh_candidates(
    *,
    limit: int = 15,
    max_mh: float = -1.0,
    min_bp_rp: float = 0.7,
    min_ruwe: float = 1.4,
    max_g_mag: float = 13.5,
    min_parallax: float = 0.15,
    min_visibility_periods: int = 25,
    min_rv_transits: int = 10,
    min_rv_renormalised_gof: float = 5.0,
    max_ipd_harmonic: float = 0.05,
    source_id_ranges: Sequence[tuple[int, int]] | None = None,
    timeout: float = 30.0,
    retries: int = 2,
) -> pd.DataFrame:
    """Query metal-poor halo giants/subgiants (Gaia-BH3 analog niche) absent from NSS/BH tables."""
    out_cols = [
        "source_id",
        "ra",
        "dec",
        "parallax",
        "phot_g_mean_mag",
        "ruwe",
        "astrometric_excess_noise",
        "bp_rp",
        "ipd_gof_harmonic_amplitude",
        "rv_nb_transits",
        "rv_renormalised_gof",
        "radial_velocity_error",
        "m1",
        "teff_gspphot",
        "logg_gspphot",
        "mh_gspphot",
    ]
    query_fn = _active_tap_query()
    ranges = (
        list(source_id_ranges)
        if source_id_ranges is not None
        else [
            (b * 10**16, (b + 4) * 10**16)
            for b in (5, 45, 85, 125, 165, 205, 245, 285, 325, 365, 410, 450, 490, 530, 570, 610, 645, 670)
        ]
    )
    per_slice_limit = max(60, limit * 5)

    def _query_slice(bounds: tuple[int, int]) -> pd.DataFrame:
        lo, hi = bounds
        adql = (
            f"SELECT TOP {per_slice_limit} source_id, ra, dec, parallax, phot_g_mean_mag, ruwe, "
            "astrometric_excess_noise, bp_rp, ipd_gof_harmonic_amplitude, "
            "rv_nb_transits, rv_renormalised_gof, radial_velocity_error "
            "FROM gaiadr4.gaia_source "
            f"WHERE source_id BETWEEN {int(lo)} AND {int(hi)} "
            "AND ipd_frac_multi_peak = 0 "
            "AND ipd_frac_odd_win = 0 "
            f"AND (ipd_gof_harmonic_amplitude < {float(max_ipd_harmonic)} OR ipd_gof_harmonic_amplitude IS NULL) "
            f"AND ruwe > {float(min_ruwe)} "
            f"AND rv_nb_transits >= {int(min_rv_transits)} "
            f"AND rv_renormalised_gof > {float(min_rv_renormalised_gof)} "
            f"AND phot_g_mean_mag < {float(max_g_mag)} "
            f"AND parallax > {float(min_parallax)} "
            f"AND bp_rp > {float(min_bp_rp)} "
            f"AND visibility_periods_used >= {int(min_visibility_periods)}"
        )
        return query_fn(adql, timeout=timeout, retries=retries)

    if len(ranges) == 1:
        parts = [_query_slice(ranges[0])]
    else:

        def _query_slice_safe(bounds: tuple[int, int]) -> pd.DataFrame | None:
            try:
                return _query_slice(bounds)
            except GaiaServiceError:
                return None

        with ThreadPoolExecutor(max_workers=min(5, len(ranges))) as pool:
            raw_parts = list(pool.map(_query_slice_safe, ranges))
        parts = [p for p in raw_parts if p is not None]
        if not parts:
            raise GaiaServiceError("All Gaia TAP halo BH slice queries failed or timed out")

    non_empty = [p for p in parts if not p.empty]
    if not non_empty:
        return pd.DataFrame(columns=out_cols)

    df_all = pd.concat(non_empty, ignore_index=True).drop_duplicates(subset=["source_id"])
    sids = [int(x) for x in df_all["source_id"]]
    ap_parts: list[pd.DataFrame] = []
    for i in range(0, len(sids), 250):
        ids_sql = ",".join(str(s) for s in sids[i : i + 250])
        ap_parts.append(
            query_fn(
                "SELECT source_id, mass_flame, mass_gspphot, teff_gspphot, logg_gspphot, mh_gspphot "
                f"FROM gaiadr4.ap_xp WHERE source_id IN ({ids_sql}) AND mh_gspphot < {float(max_mh)}",
                timeout=timeout,
                retries=retries,
            )
        )
    ap_non_empty = [p for p in ap_parts if not p.empty]
    if not ap_non_empty:
        return pd.DataFrame(columns=out_cols)

    ap = pd.concat(ap_non_empty, ignore_index=True).drop_duplicates(subset=["source_id"])
    df = df_all.merge(ap, on="source_id", how="inner")
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    ver = _active_verify_unmodeled_batch()(list(df["source_id"]), timeout=timeout, retries=retries)
    df = df[df["source_id"].astype(int).map(lambda sid: ver[sid]["unmodeled"])].copy()
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    df["m1"] = df["mass_flame"].fillna(df["mass_gspphot"])
    df = df.sort_values("rv_renormalised_gof", ascending=False, ignore_index=True).head(limit)
    for col in out_cols:
        if col not in df.columns:
            df[col] = np.nan
    return df[out_cols].reset_index(drop=True)


def query_accel_upgrade_candidates(
    *,
    limit: int = 15,
    min_significance: float = 15.0,
    min_rv_transits: int = 10,
    min_rv_renormalised_gof: float = 5.0,
    max_g_mag: float = 13.5,
    min_parallax: float = 1.0,
    min_visibility_periods: int = 25,
    max_ipd_harmonic: float = 0.05,
    timeout: float = 30.0,
    retries: int = 3,
) -> pd.DataFrame:
    """Query clean-PSF, RV-variable Gaia DR4 acceleration-only stars to upgrade into full orbits."""
    out_cols = [
        "source_id",
        "ra",
        "dec",
        "parallax",
        "phot_g_mean_mag",
        "ruwe",
        "astrometric_excess_noise",
        "bp_rp",
        "ipd_gof_harmonic_amplitude",
        "rv_nb_transits",
        "rv_renormalised_gof",
        "radial_velocity_error",
        "m1",
        "teff_gspphot",
        "accel_significance",
        "accel_solution_type",
        "acceleration_ra",
        "acceleration_dec",
    ]
    query_fn = _active_tap_query()
    pool_size = max(500, int(limit) * 40)
    acc = query_fn(
        f"SELECT TOP {pool_size} source_id, significance AS accel_significance, "
        "solution_type AS accel_solution_type, acceleration_ra, acceleration_dec "
        "FROM gaiadr4.nss_acceleration_astro "
        f"WHERE significance > {float(min_significance)} "
        f"AND visibility_periods_used >= {int(min_visibility_periods)} "
        "ORDER BY significance DESC",
        timeout=timeout,
        retries=retries,
    )
    if acc.empty:
        return pd.DataFrame(columns=out_cols)

    acc = acc.drop_duplicates(subset=["source_id"])
    sids = [int(x) for x in acc["source_id"]]
    gs_parts: list[pd.DataFrame] = []
    for i in range(0, len(sids), 250):
        ids_sql = ",".join(str(s) for s in sids[i : i + 250])
        gs_parts.append(
            query_fn(
                "SELECT source_id, ra, dec, parallax, phot_g_mean_mag, ruwe, "
                "astrometric_excess_noise, bp_rp, ipd_gof_harmonic_amplitude, "
                "rv_nb_transits, rv_renormalised_gof, radial_velocity_error "
                "FROM gaiadr4.gaia_source "
                f"WHERE source_id IN ({ids_sql}) "
                "AND ipd_frac_multi_peak = 0 "
                "AND ipd_frac_odd_win = 0 "
                f"AND (ipd_gof_harmonic_amplitude < {float(max_ipd_harmonic)} OR ipd_gof_harmonic_amplitude IS NULL) "
                f"AND rv_nb_transits >= {int(min_rv_transits)} "
                f"AND rv_renormalised_gof > {float(min_rv_renormalised_gof)} "
                f"AND phot_g_mean_mag < {float(max_g_mag)} "
                f"AND parallax > {float(min_parallax)}",
                timeout=timeout,
                retries=retries,
            )
        )
    gs_non_empty = [p for p in gs_parts if not p.empty]
    if not gs_non_empty:
        return pd.DataFrame(columns=out_cols)

    gs = pd.concat(gs_non_empty, ignore_index=True).drop_duplicates(subset=["source_id"])
    ids_sql = ",".join(str(int(s)) for s in gs["source_id"])
    nss = query_fn(
        f"SELECT source_id FROM gaiadr4.nss_two_body_orbit WHERE source_id IN ({ids_sql})",
        timeout=timeout,
        retries=retries,
    )
    in_nss = set(nss["source_id"].astype(int)) if not nss.empty else set()
    gs = gs[~gs["source_id"].astype(int).isin(in_nss)]
    if gs.empty:
        return pd.DataFrame(columns=out_cols)

    df = gs.merge(acc, on="source_id", how="inner")
    df = df.sort_values("rv_renormalised_gof", ascending=False, ignore_index=True).head(limit)

    ids_sql = ",".join(str(int(s)) for s in df["source_id"])
    ap = query_fn(
        f"SELECT source_id, mass_flame, mass_gspphot, teff_gspphot FROM gaiadr4.ap_xp WHERE source_id IN ({ids_sql})",
        timeout=timeout,
        retries=retries,
    )
    if not ap.empty:
        ap = ap.drop_duplicates(subset=["source_id"])
        df = df.merge(ap, on="source_id", how="left")
        df["m1"] = df["mass_flame"].fillna(df["mass_gspphot"])
    else:
        df["m1"] = np.nan
        df["teff_gspphot"] = np.nan

    for col in out_cols:
        if col not in df.columns:
            df[col] = np.nan
    return df[out_cols].reset_index(drop=True)


def query_sb1_compact_candidates(
    *,
    limit: int = 15,
    min_mass_function: float = 0.3,
    min_parallax: float = 0.5,
    max_g_mag: float = 14.0,
    min_visibility_periods: int = 25,
    max_ipd_harmonic: float = 0.05,
    timeout: float = 30.0,
    retries: int = 3,
) -> pd.DataFrame:
    """Query high-mass-function Gaia DR4 SB1 binaries (compact-object astrometric inclination niche)."""
    out_cols = [
        "source_id",
        "ra",
        "dec",
        "parallax",
        "phot_g_mean_mag",
        "ruwe",
        "astrometric_excess_noise",
        "bp_rp",
        "ipd_gof_harmonic_amplitude",
        "rv_nb_transits",
        "rv_renormalised_gof",
        "radial_velocity_error",
        "m1",
        "teff_gspphot",
        "sb1_period",
        "sb1_eccentricity",
        "sb1_t_periastron",
        "sb1_k1",
        "sb1_mass_function",
    ]
    query_fn = _active_tap_query()
    pool_size = max(400, int(limit) * 30)
    sb1 = query_fn(
        f"SELECT TOP {pool_size} source_id, period AS sb1_period, eccentricity AS sb1_eccentricity, "
        "t_periastron AS sb1_t_periastron, semi_amplitude_primary AS sb1_k1, "
        "(1.036149e-7 * period * POWER(semi_amplitude_primary, 3) "
        "* POWER(1.0 - eccentricity * eccentricity, 1.5)) AS sb1_mass_function "
        "FROM gaiadr4.nss_two_body_orbit "
        "WHERE solution_type = 'SB1' "
        "AND period IS NOT NULL AND semi_amplitude_primary IS NOT NULL AND eccentricity < 0.99 "
        "AND (1.036149e-7 * period * POWER(semi_amplitude_primary, 3) "
        f"* POWER(1.0 - eccentricity * eccentricity, 1.5)) > {float(min_mass_function)}",
        timeout=timeout,
        retries=retries,
    )
    if sb1.empty:
        return pd.DataFrame(columns=out_cols)

    sb1 = sb1.drop_duplicates(subset=["source_id"])
    sids = [int(x) for x in sb1["source_id"]]
    gs_parts: list[pd.DataFrame] = []
    for i in range(0, len(sids), 250):
        ids_sql = ",".join(str(s) for s in sids[i : i + 250])
        gs_parts.append(
            query_fn(
                "SELECT source_id, ra, dec, parallax, phot_g_mean_mag, ruwe, "
                "astrometric_excess_noise, bp_rp, ipd_gof_harmonic_amplitude, "
                "rv_nb_transits, rv_renormalised_gof, radial_velocity_error "
                "FROM gaiadr4.gaia_source "
                f"WHERE source_id IN ({ids_sql}) "
                "AND ipd_frac_multi_peak = 0 "
                "AND ipd_frac_odd_win = 0 "
                f"AND (ipd_gof_harmonic_amplitude < {float(max_ipd_harmonic)} OR ipd_gof_harmonic_amplitude IS NULL) "
                f"AND parallax > {float(min_parallax)} "
                f"AND phot_g_mean_mag < {float(max_g_mag)} "
                f"AND visibility_periods_used >= {int(min_visibility_periods)}",
                timeout=timeout,
                retries=retries,
            )
        )
    gs_non_empty = [p for p in gs_parts if not p.empty]
    if not gs_non_empty:
        return pd.DataFrame(columns=out_cols)

    gs = pd.concat(gs_non_empty, ignore_index=True).drop_duplicates(subset=["source_id"])
    df = gs.merge(sb1, on="source_id", how="inner")
    df = df.sort_values("sb1_mass_function", ascending=False, ignore_index=True).head(limit)

    ids_sql = ",".join(str(int(s)) for s in df["source_id"])
    ap = query_fn(
        f"SELECT source_id, mass_flame, mass_gspphot, teff_gspphot FROM gaiadr4.ap_xp WHERE source_id IN ({ids_sql})",
        timeout=timeout,
        retries=retries,
    )
    if not ap.empty:
        ap = ap.drop_duplicates(subset=["source_id"])
        df = df.merge(ap, on="source_id", how="left")
        df["m1"] = df["mass_flame"].fillna(df["mass_gspphot"])
    else:
        df["m1"] = np.nan
        df["teff_gspphot"] = np.nan

    for col in out_cols:
        if col not in df.columns:
            df[col] = np.nan
    return df[out_cols].reset_index(drop=True)


def _default_slice_ranges() -> tuple[tuple[int, int], ...]:
    """Indexed Gaia DR4 source_id slices (~3e16 wide) sized for fast sync TAP queries."""
    return (
        (600_000_000_000_000_000, 630_000_000_000_000_000),
        (1_900_000_000_000_000_000, 1_930_000_000_000_000_000),
        (3_200_000_000_000_000_000, 3_230_000_000_000_000_000),
        (4_700_000_000_000_000_000, 4_730_000_000_000_000_000),
        (6_100_000_000_000_000_000, 6_130_000_000_000_000_000),
    )


def _attach_ap_xp_params(
    df: pd.DataFrame,
    *,
    query_fn: Callable[..., pd.DataFrame],
    timeout: float,
    retries: int,
    extra_cols: Sequence[str] = (),
) -> pd.DataFrame:
    """Attach Gaia DR4 ap_xp stellar parameters (m1, teff_gspphot, optional extras) to df."""
    if df.empty:
        return df
    sids = [int(s) for s in df["source_id"].drop_duplicates()]
    cols = ["source_id", "mass_flame", "mass_gspphot", "teff_gspphot", *extra_cols]
    cols_sql = ", ".join(dict.fromkeys(cols))
    parts: list[pd.DataFrame] = []
    for i in range(0, len(sids), 250):
        ids_sql = ",".join(str(s) for s in sids[i : i + 250])
        part = query_fn(
            f"SELECT {cols_sql} FROM gaiadr4.ap_xp WHERE source_id IN ({ids_sql})",
            timeout=timeout,
            retries=retries,
        )
        if not part.empty:
            parts.append(part)
    if parts:
        ap = pd.concat(parts, ignore_index=True).drop_duplicates(subset=["source_id"])
        df = df.merge(ap, on="source_id", how="left")
        if "mass_flame" in df.columns and "mass_gspphot" in df.columns:
            df["m1"] = df["mass_flame"].fillna(df["mass_gspphot"])
        elif "mass_flame" in df.columns:
            df["m1"] = df["mass_flame"]
        elif "mass_gspphot" in df.columns:
            df["m1"] = df["mass_gspphot"]
        else:
            df["m1"] = np.nan
    else:
        df["m1"] = np.nan
        if "teff_gspphot" not in df.columns:
            df["teff_gspphot"] = np.nan
    return df


def query_wd_companion_candidates(
    *,
    limit: int = 10,
    min_parallax: float = 20.0,
    min_ruwe: float = 1.35,
    max_bp_rp: float = 1.0,
    max_g_mag: float = 18.0,
    max_ipd_harmonic: float = 0.10,
    min_visibility_periods: int = 20,
    min_good_obs_al: int = 200,
    timeout: float = 30.0,
    retries: int = 3,
) -> pd.DataFrame:
    """Query Gaia DR4 white-dwarf cooling-sequence stars with astrometric wobble."""
    out_cols = [
        "source_id",
        "ra",
        "dec",
        "parallax",
        "phot_g_mean_mag",
        "ruwe",
        "astrometric_excess_noise",
        "bp_rp",
        "ipd_gof_harmonic_amplitude",
        "rv_nb_transits",
        "rv_renormalised_gof",
        "radial_velocity_error",
        "m1",
        "teff_gspphot",
    ]
    query_fn = _active_tap_query()
    verify_fn = _active_verify_unmodeled_batch()
    pool = max(80, int(limit) * 8)

    df = query_fn(
        f"SELECT TOP {pool} source_id, ra, dec, parallax, phot_g_mean_mag, "
        "ruwe, astrometric_excess_noise, bp_rp, ipd_gof_harmonic_amplitude, "
        "ipd_frac_multi_peak, astrometric_n_good_obs_al, "
        "rv_nb_transits, rv_renormalised_gof, radial_velocity_error "
        "FROM gaiadr4.gaia_source "
        f"WHERE parallax > {float(min_parallax)} "
        "AND parallax_over_error > 10.0 "
        f"AND bp_rp < {float(max_bp_rp)} "
        f"AND phot_g_mean_mag BETWEEN 11.5 AND {float(max_g_mag)} "
        f"AND ruwe > {float(min_ruwe)} "
        "AND ipd_frac_multi_peak <= 1",
        timeout=timeout,
        retries=retries,
    )
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    df = df.drop_duplicates(subset=["source_id"]).copy()
    mg = df["phot_g_mean_mag"].astype(float) + 5.0 * np.log10(df["parallax"].astype(float) / 100.0)
    ipd_ok = df["ipd_gof_harmonic_amplitude"].isna() | (
        df["ipd_gof_harmonic_amplitude"].astype(float) < float(max_ipd_harmonic)
    )
    obs_ok = (
        df["astrometric_n_good_obs_al"].isna() | (df["astrometric_n_good_obs_al"].astype(float) >= int(min_good_obs_al))
        if "astrometric_n_good_obs_al" in df.columns
        else True
    )
    df = df[(mg > 10.0 + 2.6 * df["bp_rp"].astype(float)) & (mg > 9.5) & ipd_ok & obs_ok].copy()
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    status = verify_fn(df["source_id"].astype(int).tolist(), timeout=timeout, retries=retries)
    df = df[df["source_id"].astype(int).map(lambda s: not status.get(s, {}).get("in_nss_two_body", False))].copy()
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    df = df.sort_values(["parallax", "ruwe"], ascending=[False, False]).head(limit).reset_index(drop=True)
    df["m1"] = 0.60
    df["teff_gspphot"] = np.nan
    for col in out_cols:
        if col not in df.columns:
            df[col] = np.nan
    return df[out_cols].reset_index(drop=True)


def query_mdwarf_planet_candidates(
    *,
    limit: int = 10,
    min_parallax: float = 35.0,
    min_bp_rp: float = 1.8,
    ruwe_range: tuple[float, float] = (1.25, 4.5),
    max_ipd_harmonic: float = 0.08,
    min_visibility_periods: int = 22,
    min_good_obs_al: int = 200,
    timeout: float = 30.0,
    retries: int = 3,
) -> pd.DataFrame:
    """Query ultra-nearby (<33 pc) clean-PSF M dwarfs for substellar and planetary companions."""
    out_cols = [
        "source_id",
        "ra",
        "dec",
        "parallax",
        "phot_g_mean_mag",
        "ruwe",
        "astrometric_excess_noise",
        "bp_rp",
        "ipd_gof_harmonic_amplitude",
        "rv_nb_transits",
        "rv_renormalised_gof",
        "radial_velocity_error",
        "m1",
        "teff_gspphot",
    ]
    query_fn = _active_tap_query()
    verify_fn = _active_verify_unmodeled_batch()
    ruwe_lo, ruwe_hi = float(ruwe_range[0]), float(ruwe_range[1])
    pool = max(80, int(limit) * 8)

    df = query_fn(
        f"SELECT TOP {pool} source_id, ra, dec, parallax, phot_g_mean_mag, "
        "ruwe, astrometric_excess_noise, bp_rp, ipd_gof_harmonic_amplitude, "
        "astrometric_n_good_obs_al, "
        "rv_nb_transits, rv_renormalised_gof, radial_velocity_error "
        "FROM gaiadr4.gaia_source "
        f"WHERE parallax > {float(min_parallax)} "
        "AND parallax_over_error > 15.0 "
        f"AND bp_rp > {float(min_bp_rp)} "
        "AND phot_g_mean_mag BETWEEN 9.0 AND 15.0 "
        f"AND ruwe BETWEEN {ruwe_lo} AND {ruwe_hi} "
        "AND ipd_frac_multi_peak = 0",
        timeout=timeout,
        retries=retries,
    )
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    df = df.drop_duplicates(subset=["source_id"]).copy()
    mg = df["phot_g_mean_mag"].astype(float) + 5.0 * np.log10(df["parallax"].astype(float) / 100.0)
    is_wd = (mg > 10.0 + 2.6 * df["bp_rp"].astype(float)) & (df["bp_rp"].astype(float) < 1.5)
    ipd_ok = df["ipd_gof_harmonic_amplitude"].isna() | (
        df["ipd_gof_harmonic_amplitude"].astype(float) < float(max_ipd_harmonic)
    )
    obs_ok = (
        df["astrometric_n_good_obs_al"].isna() | (df["astrometric_n_good_obs_al"].astype(float) >= int(min_good_obs_al))
        if "astrometric_n_good_obs_al" in df.columns
        else True
    )
    df = df[(mg > 8.5) & (~is_wd) & ipd_ok & obs_ok].copy()
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    status = verify_fn(df["source_id"].astype(int).tolist(), timeout=timeout, retries=retries)
    df = df[df["source_id"].astype(int).map(lambda s: not status.get(s, {}).get("in_nss_two_body", False))].copy()
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    df = df.sort_values(["parallax", "ruwe"], ascending=[False, False]).head(limit).reset_index(drop=True)
    df = _attach_ap_xp_params(df, query_fn=query_fn, timeout=timeout, retries=retries)
    for col in out_cols:
        if col not in df.columns:
            df[col] = np.nan
    return df[out_cols].reset_index(drop=True)


def query_metal_poor_giant_candidates(
    *,
    limit: int = 10,
    max_mh: float = -1.2,
    max_logg: float = 3.2,
    min_parallax: float = 0.5,
    min_ruwe: float = 1.5,
    max_g_mag: float = 12.5,
    max_ipd_harmonic: float = 0.10,
    min_visibility_periods: int = 25,
    timeout: float = 30.0,
    retries: int = 3,
) -> pd.DataFrame:
    """Query BH3-like metal-poor halo/thick-disk giants with astrometric wobble."""
    out_cols = [
        "source_id",
        "ra",
        "dec",
        "parallax",
        "phot_g_mean_mag",
        "ruwe",
        "astrometric_excess_noise",
        "bp_rp",
        "ipd_gof_harmonic_amplitude",
        "rv_nb_transits",
        "rv_renormalised_gof",
        "radial_velocity_error",
        "m1",
        "teff_gspphot",
        "logg_gspphot",
        "mh_gspphot",
    ]
    query_fn = _active_tap_query()
    verify_fn = _active_verify_unmodeled_batch()
    pool = max(80, int(limit) * 8)

    df = query_fn(
        f"SELECT TOP {pool} source_id, ra, dec, parallax, phot_g_mean_mag, "
        "ruwe, astrometric_excess_noise, bp_rp, ipd_gof_harmonic_amplitude, "
        "rv_nb_transits, rv_renormalised_gof, radial_velocity_error, "
        "teff AS teff_gspphot, logg AS logg_gspphot, mh AS mh_gspphot "
        "FROM gaiadr4.gaia_source "
        f"WHERE mh < {float(max_mh)} "
        f"AND logg < {float(max_logg)} "
        f"AND parallax > {float(min_parallax)} "
        f"AND ruwe > {float(min_ruwe)} "
        f"AND phot_g_mean_mag < {float(max_g_mag)} "
        "AND ipd_frac_multi_peak <= 1",
        timeout=timeout,
        retries=retries,
    )
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    df = df.drop_duplicates(subset=["source_id"]).copy()
    ipd_ok = df["ipd_gof_harmonic_amplitude"].isna() | (
        df["ipd_gof_harmonic_amplitude"].astype(float) < float(max_ipd_harmonic)
    )
    df = df[ipd_ok].copy()
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    status = verify_fn(df["source_id"].astype(int).tolist(), timeout=timeout, retries=retries)
    df = df[df["source_id"].astype(int).map(lambda s: not status.get(s, {}).get("in_nss_two_body", False))].copy()
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    df = df.sort_values(["mh_gspphot", "ruwe"], ascending=[True, False]).head(limit).reset_index(drop=True)
    df = _attach_ap_xp_params(df, query_fn=query_fn, timeout=timeout, retries=retries)
    for col in out_cols:
        if col not in df.columns:
            df[col] = np.nan
    return df[out_cols].reset_index(drop=True)


def query_unmodeled_rv_astro_candidates(
    *,
    limit: int = 10,
    min_rv_renormalised_gof: float = 15.0,
    min_ruwe: float = 1.6,
    min_rv_transits: int = 10,
    min_parallax: float = 2.0,
    max_g_mag: float = 11.5,
    max_ipd_harmonic: float = 0.08,
    min_visibility_periods: int = 25,
    min_good_obs_al: int = 250,
    timeout: float = 30.0,
    retries: int = 3,
) -> pd.DataFrame:
    """Query completely unmodeled high-RV + high-RUWE binaries absent from all NSS orbit tables."""
    out_cols = [
        "source_id",
        "ra",
        "dec",
        "parallax",
        "phot_g_mean_mag",
        "ruwe",
        "astrometric_excess_noise",
        "bp_rp",
        "ipd_gof_harmonic_amplitude",
        "rv_nb_transits",
        "rv_renormalised_gof",
        "radial_velocity_error",
        "m1",
        "teff_gspphot",
    ]
    query_fn = _active_tap_query()
    verify_fn = _active_verify_unmodeled_batch()
    pool = max(80, int(limit) * 8)

    df = query_fn(
        f"SELECT TOP {pool} source_id, ra, dec, parallax, phot_g_mean_mag, "
        "ruwe, astrometric_excess_noise, bp_rp, ipd_gof_harmonic_amplitude, "
        "astrometric_n_good_obs_al, "
        "rv_nb_transits, rv_renormalised_gof, radial_velocity_error "
        "FROM gaiadr4.gaia_source "
        f"WHERE rv_renormalised_gof > {float(min_rv_renormalised_gof)} "
        f"AND ruwe > {float(min_ruwe)} "
        f"AND rv_nb_transits >= {int(min_rv_transits)} "
        f"AND parallax > {float(min_parallax)} "
        f"AND phot_g_mean_mag < {float(max_g_mag)} "
        "AND ipd_frac_multi_peak <= 1",
        timeout=timeout,
        retries=retries,
    )
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    df = df.drop_duplicates(subset=["source_id"]).copy()
    ipd_ok = df["ipd_gof_harmonic_amplitude"].isna() | (
        df["ipd_gof_harmonic_amplitude"].astype(float) < float(max_ipd_harmonic)
    )
    obs_ok = (
        df["astrometric_n_good_obs_al"].isna() | (df["astrometric_n_good_obs_al"].astype(float) >= int(min_good_obs_al))
        if "astrometric_n_good_obs_al" in df.columns
        else True
    )
    df = df[ipd_ok & obs_ok].copy()
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    status = verify_fn(df["source_id"].astype(int).tolist(), timeout=timeout, retries=retries)
    df = df[df["source_id"].astype(int).map(lambda s: status.get(s, {}).get("unmodeled", False))].copy()
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    df = df.sort_values(["rv_renormalised_gof", "ruwe"], ascending=[False, False]).head(limit).reset_index(drop=True)
    df = _attach_ap_xp_params(df, query_fn=query_fn, timeout=timeout, retries=retries)
    for col in out_cols:
        if col not in df.columns:
            df[col] = np.nan
    return df[out_cols].reset_index(drop=True)


NICHE_REGISTRY: dict[str, Callable[..., pd.DataFrame]] = {
    "unmodeled": query_unmodeled_candidates,
    "dark": query_dark_companion_candidates,
    "exoplanet": query_exoplanet_candidates,
    "halo_bh": query_halo_bh_candidates,
    "accel_upgrade": query_accel_upgrade_candidates,
    "sb1_compact": query_sb1_compact_candidates,
    "hunt_wd_companion": query_wd_companion_candidates,
    "hunt_mdwarf_planet": query_mdwarf_planet_candidates,
    "hunt_metal_poor_giant": query_metal_poor_giant_candidates,
    "hunt_unmodeled_rv_astro": query_unmodeled_rv_astro_candidates,
}


STELLAR_PARAMETER_COLUMNS: tuple[str, ...] = (
    "ra",
    "dec",
    "parallax",
    "parallax_error",
    "pmra",
    "pmdec",
    "phot_g_mean_mag",
    "bp_rp",
    "ruwe",
    "radial_velocity",
    "radial_velocity_error",
    "teff_gspphot",
    "logg_gspphot",
    "mh_gspphot",
    "mass_flame",
    "mass_flame_lower",
    "mass_flame_upper",
    "mass_gspphot",
    "ag_gspphot",
    "distance_gspphot",
    "m1",
    "m1_err",
)


def fetch_stellar_parameters(
    source_ids: Sequence[int | str],
    *,
    timeout: float = 30.0,
    retries: int = 3,
    tap_url: str = TAP_URL,
) -> dict[int, dict[str, float | None]]:
    """Fetch publication-grade host stellar parameters from Gaia DR4 gaia_source and ap_xp.

    Returns ``{source_id: {col: float | None, ...}}`` with JSON-safe ``None`` for missing/NaN values.
    """
    unique_ids = list(dict.fromkeys(int(sid) for sid in source_ids))
    if not unique_ids:
        return {}

    query_fn = _active_tap_query()
    gs_cols = (
        "source_id, ra, dec, parallax, parallax_error, pmra, pmdec, "
        "phot_g_mean_mag, bp_rp, ruwe, radial_velocity, radial_velocity_error"
    )
    ap_cols = (
        "source_id, teff_gspphot, logg_gspphot, mh_gspphot, "
        "mass_flame, mass_flame_lower, mass_flame_upper, mass_gspphot, "
        "ag_gspphot, distance_gspphot"
    )

    gs_parts: list[pd.DataFrame] = []
    ap_parts: list[pd.DataFrame] = []
    for i in range(0, len(unique_ids), 250):
        ids_sql = ",".join(str(sid) for sid in unique_ids[i : i + 250])
        gs_parts.append(
            query_fn(
                f"SELECT {gs_cols} FROM gaiadr4.gaia_source WHERE source_id IN ({ids_sql})",
                timeout=timeout,
                retries=retries,
                tap_url=tap_url,
            )
        )
        ap_parts.append(
            query_fn(
                f"SELECT {ap_cols} FROM gaiadr4.ap_xp WHERE source_id IN ({ids_sql})",
                timeout=timeout,
                retries=retries,
                tap_url=tap_url,
            )
        )

    gs_df = (
        pd.concat([p for p in gs_parts if not p.empty], ignore_index=True).drop_duplicates(subset=["source_id"])
        if any(not p.empty for p in gs_parts)
        else pd.DataFrame(columns=["source_id"])
    )
    ap_df = (
        pd.concat([p for p in ap_parts if not p.empty], ignore_index=True).drop_duplicates(subset=["source_id"])
        if any(not p.empty for p in ap_parts)
        else pd.DataFrame(columns=["source_id"])
    )

    merged = gs_df.merge(ap_df, on="source_id", how="outer") if not gs_df.empty or not ap_df.empty else pd.DataFrame()
    by_id: dict[int, dict[str, object]] = {}
    if not merged.empty:
        for row in merged.to_dict(orient="records"):
            by_id[int(row["source_id"])] = row

    out: dict[int, dict[str, float | None]] = {}
    for sid in unique_ids:
        raw = by_id.get(sid, {})
        entry: dict[str, float | None] = {
            col: finite_float(raw.get(col)) for col in STELLAR_PARAMETER_COLUMNS if col not in {"m1", "m1_err"}
        }
        m_flame = entry["mass_flame"]
        m_gsp = entry["mass_gspphot"]
        entry["m1"] = m_flame if m_flame is not None else m_gsp
        lo, hi = entry["mass_flame_lower"], entry["mass_flame_upper"]
        entry["m1_err"] = (0.5 * (hi - lo)) if (lo is not None and hi is not None and hi >= lo) else None
        out[sid] = entry
    return out
