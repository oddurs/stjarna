"""Gaia DR4 verification catalog queries: nearby neighbor crowding and full NSS status."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import numpy as np
import pandas as pd

from starnoodle.sources.gaia_tap import TAP_URL, _active_tap_query
from starnoodle.sources.http import GaiaServiceError

NSS_STATUS_TABLES: tuple[tuple[str, str], ...] = (
    ("nss_two_body_orbit", "gaiadr4.nss_two_body_orbit"),
    ("nss_acceleration_astro", "gaiadr4.nss_acceleration_astro"),
    ("nss_non_linear_spectro", "gaiadr4.nss_non_linear_spectro"),
    ("nss_vim_fl", "gaiadr4.nss_vim_fl"),
    ("bh_two_body_orbit", "gaiadr4.bh_two_body_orbit"),
)

_BLEND_RANK: dict[str, int] = {"NONE": 0, "LOW": 1, "MODERATE": 2, "HIGH": 3}


def _angular_sep_arcsec(ra1_deg: float, dec1_deg: float, ra2_deg: float, dec2_deg: float) -> float:
    """Great-circle angular separation in arcseconds via the haversine formula."""
    ra1 = math.radians(ra1_deg)
    dec1 = math.radians(dec1_deg)
    ra2 = math.radians(ra2_deg)
    dec2 = math.radians(dec2_deg)
    dra = ra2 - ra1
    ddec = dec2 - dec1
    a = math.sin(ddec / 2.0) ** 2 + math.cos(dec1) * math.cos(dec2) * math.sin(dra / 2.0) ** 2
    a = min(1.0, max(0.0, a))
    return math.degrees(2.0 * math.asin(math.sqrt(a))) * 3600.0


def _finite_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        out = float(val)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def classify_blend_risk(neighbors: Sequence[Mapping[str, Any]]) -> str:
    """Classify photometric/astrometric blend risk from nearby Gaia neighbors.

    Tiers match the Pillar 6 verification thresholds:
      - ``HIGH``: ``sep < 1.0"`` (any ``delta_g``), or ``sep < 2.0"`` with ``delta_g < 4.0``
        (or unknown).
      - ``MODERATE``: ``sep < 2.0"`` with ``delta_g >= 4.0``, or ``2.0" <= sep < 5.0"``
        with ``delta_g < 3.0`` (or unknown).
      - ``LOW``: any remaining neighbor within the search cone.
      - ``NONE``: no Gaia DR4 neighbor detected within the search cone.
    """
    if not neighbors:
        return "NONE"

    worst = "LOW"
    for nb in neighbors:
        sep = _finite_float(nb.get("sep_arcsec"))
        if sep is None:
            continue
        dg = _finite_float(nb.get("delta_g"))

        if sep < 1.0 or (sep < 2.0 and (dg is None or dg < 4.0)):
            risk = "HIGH"
        elif sep < 2.0 or (sep < 5.0 and (dg is None or dg < 3.0)):
            risk = "MODERATE"
        else:
            risk = "LOW"

        if _BLEND_RANK[risk] > _BLEND_RANK[worst]:
            worst = risk
            if worst == "HIGH":
                break
    return worst


def _normalize_neighbor_sources(
    sources: Sequence[Mapping[str, Any] | tuple[Any, ...]] | pd.DataFrame,
) -> list[tuple[int, float, float, float | None]]:
    """Normalize input target rows into deduplicated ``(source_id, ra, dec, g_mag)`` tuples."""
    if isinstance(sources, pd.DataFrame):
        if sources.empty:
            return []
        records: Sequence[Mapping[str, Any] | tuple[Any, ...]] = sources.to_dict("records")
    else:
        records = sources

    seen: set[int] = set()
    normalized: list[tuple[int, float, float, float | None]] = []
    for item in records:
        if isinstance(item, Mapping):
            sid = int(item["source_id"])
            ra = float(item["ra"])
            dec = float(item["dec"])
            g_mag = _finite_float(
                item.get("phot_g_mean_mag") if "phot_g_mean_mag" in item else item.get("g_mag")
            )
        else:
            if len(item) < 3:
                raise ValueError("Each source tuple must have at least (source_id, ra, dec)")
            sid = int(item[0])
            ra = float(item[1])
            dec = float(item[2])
            g_mag = _finite_float(item[3]) if len(item) >= 4 else None

        if sid in seen:
            continue
        seen.add(sid)
        normalized.append((sid, ra, dec, g_mag))
    return normalized


def fetch_nearby_neighbors(
    sources: Sequence[Mapping[str, Any] | tuple[Any, ...]] | pd.DataFrame,
    *,
    radius_arcsec: float = 10.0,
    max_workers: int = 2,
    timeout: float = 45.0,
    retries: int = 3,
    tap_url: str = TAP_URL,
) -> dict[int, dict[str, Any]]:
    """Query ``gaiadr4.gaia_source`` for all neighbors within ``radius_arcsec`` of each target.

    Issues one indexed ICRS cone search per target (bounded concurrency via
    ``max_workers``), excludes each target's own ``source_id``, computes exact angular
    separation and ``delta_g = neighbor_g - target_g``, and assigns a ``blend_risk`` tier.
    """
    if radius_arcsec <= 0:
        raise ValueError("radius_arcsec must be positive")
    if max_workers < 1:
        raise ValueError("max_workers must be at least 1")

    targets = _normalize_neighbor_sources(sources)
    if not targets:
        return {}

    query_fn = _active_tap_query()
    radius_deg = float(radius_arcsec) / 3600.0

    def _query_one(item: tuple[int, float, float, float | None]) -> tuple[int, dict[str, Any]]:
        sid, ra0, dec0, target_g = item
        adql = (
            "SELECT source_id, ra, dec, phot_g_mean_mag "
            "FROM gaiadr4.gaia_source "
            f"WHERE 1=CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra0:.8f}, {dec0:.8f}, {radius_deg:.8f}))"
        )
        df = query_fn(adql, timeout=timeout, retries=retries, tap_url=tap_url)

        rows: list[tuple[int, float, float, float | None]] = []
        target_g_lookup: float | None = None
        if not df.empty:
            for row in df.itertuples(index=False):
                row_sid = int(row.source_id)
                row_ra = _finite_float(row.ra)
                row_dec = _finite_float(row.dec)
                row_g = _finite_float(getattr(row, "phot_g_mean_mag", None))
                if row_sid == sid and row_g is not None:
                    target_g_lookup = row_g
                if row_ra is None or row_dec is None:
                    continue
                rows.append((row_sid, row_ra, row_dec, row_g))

        tg = target_g if target_g is not None else target_g_lookup
        seen_neighbors: set[int] = set()
        neighbors: list[dict[str, Any]] = []
        for row_sid, row_ra, row_dec, row_g in rows:
            if row_sid == sid or row_sid in seen_neighbors:
                continue
            sep = _angular_sep_arcsec(ra0, dec0, row_ra, row_dec)
            if sep > radius_arcsec + 1e-6:
                continue
            seen_neighbors.add(row_sid)
            dg = round(row_g - tg, 4) if (row_g is not None and tg is not None) else None
            neighbors.append(
                {
                    "neighbor_source_id": row_sid,
                    "sep_arcsec": round(sep, 4),
                    "neighbor_g": round(row_g, 4) if row_g is not None else None,
                    "delta_g": dg,
                }
            )

        neighbors.sort(key=lambda nb: nb["sep_arcsec"])
        nearest = neighbors[0] if neighbors else None
        return sid, {
            "target_g": round(tg, 4) if tg is not None else None,
            "radius_arcsec": float(radius_arcsec),
            "n_neighbors": len(neighbors),
            "nearest_sep_arcsec": nearest["sep_arcsec"] if nearest else None,
            "nearest_delta_g": nearest["delta_g"] if nearest else None,
            "nearest_neighbor_source_id": nearest["neighbor_source_id"] if nearest else None,
            "nearest_neighbor_g": nearest["neighbor_g"] if nearest else None,
            "blend_risk": classify_blend_risk(neighbors),
            "neighbors": neighbors,
        }

    out: dict[int, dict[str, Any]] = {}
    workers = min(max_workers, len(targets))
    if workers == 1:
        for item in targets:
            sid, record = _query_one(item)
            out[sid] = record
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for sid, record in pool.map(_query_one, targets):
                out[sid] = record

    return out


def _is_astrometric_orbit_solution(solution_type: str) -> bool:
    """Return True if an NSS two-body solution_type includes an astrometric orbit."""
    low = solution_type.strip().lower()
    return "orbital" in low or "astro" in low


def _classify_publication_status(
    *,
    two_body_types: Sequence[str],
    in_bh: bool,
    in_non_linear_spectro: bool,
    in_accel: bool,
    in_vim: bool,
) -> str:
    """Classify a source's Gaia DR4 NSS publication/upgrade status."""
    if in_bh or any(_is_astrometric_orbit_solution(st) for st in two_body_types):
        return "PUBLISHED_ASTRO"
    if two_body_types or in_non_linear_spectro:
        return "SB1_UPGRADED"
    if in_accel:
        return "ACCEL_UPGRADED"
    if in_vim:
        return "VIM_FLAGGED"
    return "UNMODELED"


def fetch_full_nss_status(
    source_ids: Sequence[int | str],
    *,
    timeout: float = 45.0,
    retries: int = 3,
    tap_url: str = TAP_URL,
) -> dict[int, dict[str, Any]]:
    """Query all Gaia DR4 NSS tables for ``source_ids`` and classify publication status.

    Checks ``nss_two_body_orbit``, ``nss_acceleration_astro``, ``nss_non_linear_spectro``,
    ``nss_vim_fl``, and ``bh_two_body_orbit``. Missing or inaccessible tables (non-transient
    TAP HTTP 400/404 errors) are skipped gracefully.
    """
    unique_ids = list(dict.fromkeys(int(sid) for sid in source_ids))
    if not unique_ids:
        return {}

    query_fn = _active_tap_query()
    ids_sql = ",".join(str(sid) for sid in unique_ids)

    table_hits: dict[str, dict[int, list[str]]] = {short: {} for short, _ in NSS_STATUS_TABLES}
    for short_name, full_table in NSS_STATUS_TABLES:
        try:
            df = query_fn(
                f"SELECT source_id, solution_type FROM {full_table} WHERE source_id IN ({ids_sql})",
                timeout=timeout,
                retries=retries,
                tap_url=tap_url,
            )
        except GaiaServiceError as exc:
            if not exc.transient:
                continue
            raise

        if df.empty:
            continue

        has_sol_type = "solution_type" in df.columns
        for row in df.itertuples(index=False):
            sid = int(row.source_id)
            sol_list = table_hits[short_name].setdefault(sid, [])
            if has_sol_type:
                raw_sol = getattr(row, "solution_type", None)
                if raw_sol is not None and not (isinstance(raw_sol, float) and np.isnan(raw_sol)):
                    sol_str = str(raw_sol).strip()
                    if sol_str and sol_str not in sol_list:
                        sol_list.append(sol_str)

    out: dict[int, dict[str, Any]] = {}
    for sid in unique_ids:
        nss_tables: list[str] = []
        solution_types: list[str] = []
        for short_name, _ in NSS_STATUS_TABLES:
            if sid in table_hits[short_name]:
                nss_tables.append(short_name)
                for st in table_hits[short_name][sid]:
                    if st not in solution_types:
                        solution_types.append(st)

        two_body_types = table_hits["nss_two_body_orbit"].get(sid, [])
        in_two_body = sid in table_hits["nss_two_body_orbit"]
        in_accel = sid in table_hits["nss_acceleration_astro"]
        in_nls = sid in table_hits["nss_non_linear_spectro"]
        in_vim = sid in table_hits["nss_vim_fl"]
        in_bh = sid in table_hits["bh_two_body_orbit"]

        # If a two-body table hit had no solution_type column (e.g. minimal mock),
        # treat it as an unknown two-body entry for status classification.
        effective_two_body = two_body_types if two_body_types else (["Unknown"] if in_two_body else [])
        pub_status = _classify_publication_status(
            two_body_types=effective_two_body,
            in_bh=in_bh,
            in_non_linear_spectro=in_nls,
            in_accel=in_accel,
            in_vim=in_vim,
        )

        out[sid] = {
            "nss_tables": nss_tables,
            "nss_solution_types": solution_types,
            "publication_status": pub_status,
            "in_nss_two_body": in_two_body,
            "in_nss_accel": in_accel,
            "in_nss_non_linear_spectro": in_nls,
            "in_nss_vim_fl": in_vim,
            "in_bh_two_body": in_bh,
        }

    return out
