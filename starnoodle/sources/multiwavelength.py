"""Free public multi-wavelength VizieR follow-up queries (UV, IR, X-ray, variability, archival RV)."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request

import pandas as pd

from starnoodle.sources.http import GaiaServiceError, http_fetch

VIZIER_ASU_URL = "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv"
VIZIER_MIRRORS: tuple[str, ...] = (
    VIZIER_ASU_URL,
    "https://vizier.cds.unistra.fr/viz-bin/asu-tsv",
)


@dataclass(frozen=True)
class VizierCatalogSpec:
    """Metadata for a single VizieR archive table queried during follow-up."""

    key: str
    source: str
    group: str
    radius_arcsec: float
    label: str


MULTIWAVELENGTH_CATALOGS: dict[str, VizierCatalogSpec] = {
    "galex": VizierCatalogSpec("galex", "II/335/galex_ais", "uv", 5.0, "GALEX AIS"),
    "tmass": VizierCatalogSpec("tmass", "II/246/out", "ir", 5.0, "2MASS"),
    "allwise": VizierCatalogSpec("allwise", "II/328/allwise", "ir", 5.0, "AllWISE"),
    "erass1": VizierCatalogSpec("erass1", "J/A+A/682/A34/erass1-m", "xray", 15.0, "eRASS1"),
    "rxs2": VizierCatalogSpec("rxs2", "J/A+A/588/A103/cat2rxs", "xray", 15.0, "2RXS"),
    "tess_eb": VizierCatalogSpec("tess_eb", "J/ApJS/258/16/tess-ebs", "variability", 5.0, "TESS EBs"),
    "asassn": VizierCatalogSpec("asassn", "II/366/catv2021", "variability", 5.0, "ASAS-SN"),
    "sb9": VizierCatalogSpec("sb9", "B/sb9/main", "spectroscopy", 10.0, "SB9"),
    "apogee": VizierCatalogSpec("apogee", "III/286/allstar", "spectroscopy", 5.0, "APOGEE DR17"),
    "lamost": VizierCatalogSpec("lamost", "V/156/dr7lrs", "spectroscopy", 5.0, "LAMOST DR7"),
}


def _finite_float(val: Any) -> float | None:
    if val is None:
        return None
    if isinstance(val, str):
        val = val.strip()
        if not val or val in ("---", "null", "nan", "NaN"):
            return None
    try:
        out = float(val)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _clean_str(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s if s and s != "---" else None


def _first_float(row: Mapping[str, str], keys: Sequence[str]) -> float | None:
    for key in keys:
        if key in row:
            val = _finite_float(row[key])
            if val is not None:
                return val
    return None


def _first_str(row: Mapping[str, str], keys: Sequence[str]) -> str | None:
    for key in keys:
        if key in row:
            val = _clean_str(row[key])
            if val is not None:
                return val
    return None


def _parse_vizier_tsv(text: str) -> list[dict[str, str]]:
    """Parse a VizieR ``asu-tsv`` response into a list of row dicts sorted by ``_r``."""
    data_lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
    if len(data_lines) < 4:
        return []

    headers = [col.strip() for col in data_lines[0].split("\t")]
    # VizieR TSV emits header (0), units (1), dashed ruler (2), then data rows (3+).
    start_idx = 3 if data_lines[2].strip().startswith("-") else 1
    rows: list[dict[str, str]] = []
    for line in data_lines[start_idx:]:
        parts = line.split("\t")
        if len(parts) < len(headers):
            parts.extend([""] * (len(headers) - len(parts)))
        rows.append({headers[i]: parts[i].strip() for i in range(len(headers))})

    rows.sort(key=lambda r: _finite_float(r.get("_r")) or 1e9)
    return rows


def query_vizier_cone(
    catalog_source: str,
    ra_deg: float,
    dec_deg: float,
    *,
    radius_arcsec: float = 5.0,
    max_rows: int = 3,
    timeout: float = 15.0,
    retries: int = 2,
    vizier_url: str = VIZIER_ASU_URL,
) -> list[dict[str, str]]:
    """Run a single VizieR ``asu-tsv`` cone search and return parsed rows sorted by separation."""
    form = urlencode(
        {
            "-source": catalog_source,
            "-c": f"{float(ra_deg):.6f} {float(dec_deg):+.6f}",
            "-c.rs": f"{float(radius_arcsec):.2f}",
            "-out.add": "_r",
            "-out.max": str(max(1, int(max_rows))),
        }
    ).encode("utf-8")
    req = Request(
        vizier_url,
        data=form,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "starnoodle/0.1",
        },
        method="POST",
    )
    payload = http_fetch(
        req,
        timeout=timeout,
        retries=retries,
        backoff=1.0,
        label=f"VizieR {catalog_source}",
    )
    return _parse_vizier_tsv(payload.decode("utf-8", errors="replace"))


def _normalize_sources(
    sources: Sequence[Mapping[str, Any] | tuple[Any, ...]] | pd.DataFrame,
) -> list[tuple[int, float, float, float | None]]:
    if isinstance(sources, pd.DataFrame):
        if sources.empty:
            return []
        records: Sequence[Mapping[str, Any] | tuple[Any, ...]] = sources.to_dict("records")
    else:
        records = sources

    seen: set[int] = set()
    out: list[tuple[int, float, float, float | None]] = []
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
        out.append((sid, ra, dec, g_mag))
    return out


def _round_or_none(val: float | None, ndigits: int = 4) -> float | None:
    return round(val, ndigits) if val is not None else None


def _summarize_target_matches(
    sid: int,
    target_g: float | None,
    matches: Mapping[str, list[dict[str, str]]],
    queried: list[str],
    errors: dict[str, str],
) -> dict[str, Any]:
    """Build a normalized multi-wavelength summary dict for a single target."""
    galex_row = matches.get("galex", [None])[0] if matches.get("galex") else None
    tmass_row = matches.get("tmass", [None])[0] if matches.get("tmass") else None
    wise_row = matches.get("allwise", [None])[0] if matches.get("allwise") else None
    erass_row = matches.get("erass1", [None])[0] if matches.get("erass1") else None
    rxs2_row = matches.get("rxs2", [None])[0] if matches.get("rxs2") else None
    tess_row = matches.get("tess_eb", [None])[0] if matches.get("tess_eb") else None
    asassn_row = matches.get("asassn", [None])[0] if matches.get("asassn") else None
    sb9_row = matches.get("sb9", [None])[0] if matches.get("sb9") else None
    apogee_row = matches.get("apogee", [None])[0] if matches.get("apogee") else None
    lamost_row = matches.get("lamost", [None])[0] if matches.get("lamost") else None

    fuv = _first_float(galex_row, ("FUVmag", "FUV")) if galex_row else None
    e_fuv = _first_float(galex_row, ("e_FUVmag", "e_FUV")) if galex_row else None
    nuv = _first_float(galex_row, ("NUVmag", "NUV")) if galex_row else None
    e_nuv = _first_float(galex_row, ("e_NUVmag", "e_NUV")) if galex_row else None

    j_mag = _first_float(tmass_row, ("Jmag",)) if tmass_row else None
    h_mag = _first_float(tmass_row, ("Hmag",)) if tmass_row else None
    k_mag = _first_float(tmass_row, ("Kmag", "Ksmag")) if tmass_row else None
    if j_mag is None and wise_row:
        j_mag = _first_float(wise_row, ("Jmag",))
    if h_mag is None and wise_row:
        h_mag = _first_float(wise_row, ("Hmag",))
    if k_mag is None and wise_row:
        k_mag = _first_float(wise_row, ("Kmag", "Ksmag"))

    w1 = _first_float(wise_row, ("W1mag",)) if wise_row else None
    w2 = _first_float(wise_row, ("W2mag",)) if wise_row else None
    w3 = _first_float(wise_row, ("W3mag",)) if wise_row else None
    w4 = _first_float(wise_row, ("W4mag",)) if wise_row else None

    j_minus_k = _round_or_none(j_mag - k_mag) if (j_mag is not None and k_mag is not None) else None
    w1_minus_w2 = _round_or_none(w1 - w2) if (w1 is not None and w2 is not None) else None
    w2_minus_w3 = _round_or_none(w2 - w3) if (w2 is not None and w3 is not None) else None
    g_minus_k = _round_or_none(target_g - k_mag) if (target_g is not None and k_mag is not None) else None

    xray_row = erass_row or rxs2_row
    xray_cat = "eRASS1" if erass_row else ("2RXS" if rxs2_row else None)
    xray_flux = (
        _first_float(xray_row, ("MLFlux1", "Flux", "Flux1", "F0.2-2.3", "CRate"))
        if xray_row
        else None
    )

    asassn_type = _first_str(asassn_row, ("Type", "VarType")) if asassn_row else None
    is_eb = bool(tess_row) or bool(
        asassn_type and any(tok in asassn_type.upper() for tok in ("EA", "EB", "EW"))
    )

    matched_cats = [k for k in queried if matches.get(k)]

    return {
        "source_id": sid,
        "target_g": _round_or_none(target_g),
        "uv": {
            "galex_matched": bool(galex_row),
            "sep_arcsec": _round_or_none(_first_float(galex_row, ("_r",))) if galex_row else None,
            "fuv_mag": _round_or_none(fuv),
            "e_fuv_mag": _round_or_none(e_fuv),
            "nuv_mag": _round_or_none(nuv),
            "e_nuv_mag": _round_or_none(e_nuv),
            "fuv_minus_nuv": _round_or_none(fuv - nuv) if (fuv is not None and nuv is not None) else None,
            "nuv_minus_g": _round_or_none(nuv - target_g) if (nuv is not None and target_g is not None) else None,
        },
        "ir": {
            "tmass_matched": bool(tmass_row),
            "tmass_sep_arcsec": _round_or_none(_first_float(tmass_row, ("_r",))) if tmass_row else None,
            "tmass_id": _first_str(tmass_row, ("2MASS",)) if tmass_row else None,
            "j_mag": _round_or_none(j_mag),
            "h_mag": _round_or_none(h_mag),
            "k_mag": _round_or_none(k_mag),
            "tmass_qflg": _first_str(tmass_row, ("Qflg",)) if tmass_row else None,
            "allwise_matched": bool(wise_row),
            "allwise_sep_arcsec": _round_or_none(_first_float(wise_row, ("_r",))) if wise_row else None,
            "allwise_id": _first_str(wise_row, ("AllWISE",)) if wise_row else None,
            "w1_mag": _round_or_none(w1),
            "w2_mag": _round_or_none(w2),
            "w3_mag": _round_or_none(w3),
            "w4_mag": _round_or_none(w4),
            "j_minus_k": j_minus_k,
            "w1_minus_w2": w1_minus_w2,
            "w2_minus_w3": w2_minus_w3,
            "g_minus_k": g_minus_k,
        },
        "xray": {
            "matched": bool(xray_row),
            "erass1_matched": bool(erass_row),
            "rxs2_matched": bool(rxs2_row),
            "catalog": xray_cat,
            "sep_arcsec": _round_or_none(_first_float(xray_row, ("_r",))) if xray_row else None,
            "flux": xray_flux,
        },
        "variability": {
            "tess_eb_matched": bool(tess_row),
            "tess_eb_sep_arcsec": _round_or_none(_first_float(tess_row, ("_r",))) if tess_row else None,
            "tess_eb_period": _round_or_none(_first_float(tess_row, ("Per", "Period"))) if tess_row else None,
            "tess_eb_morph": _round_or_none(_first_float(tess_row, ("Morph",))) if tess_row else None,
            "asassn_matched": bool(asassn_row),
            "asassn_sep_arcsec": _round_or_none(_first_float(asassn_row, ("_r",))) if asassn_row else None,
            "asassn_type": asassn_type,
            "asassn_period": _round_or_none(_first_float(asassn_row, ("Per", "Period"))) if asassn_row else None,
            "asassn_amp": _round_or_none(_first_float(asassn_row, ("Amp",))) if asassn_row else None,
            "is_eclipsing_binary": is_eb,
        },
        "spectroscopy": {
            "sb9_matched": bool(sb9_row),
            "sb9_sep_arcsec": _round_or_none(_first_float(sb9_row, ("_r",))) if sb9_row else None,
            "sb9_seq": _first_str(sb9_row, ("Seq",)) if sb9_row else None,
            "sb9_period": _round_or_none(_first_float(sb9_row, ("Per", "P"))) if sb9_row else None,
            "sb9_k1": _round_or_none(_first_float(sb9_row, ("K1",))) if sb9_row else None,
            "sb9_k2": _round_or_none(_first_float(sb9_row, ("K2",))) if sb9_row else None,
            "apogee_matched": bool(apogee_row),
            "apogee_sep_arcsec": _round_or_none(_first_float(apogee_row, ("_r",))) if apogee_row else None,
            "apogee_teff": _round_or_none(_first_float(apogee_row, ("Teff",)), 1) if apogee_row else None,
            "apogee_logg": _round_or_none(_first_float(apogee_row, ("logg",)), 3) if apogee_row else None,
            "apogee_feh": _round_or_none(_first_float(apogee_row, ("FeH", "[Fe/H]", "M/H")), 3) if apogee_row else None,
            "apogee_rv": _round_or_none(_first_float(apogee_row, ("HRV", "Vhelio", "RV")), 3) if apogee_row else None,
            "lamost_matched": bool(lamost_row),
            "lamost_sep_arcsec": _round_or_none(_first_float(lamost_row, ("_r",))) if lamost_row else None,
            "lamost_obsid": _first_str(lamost_row, ("ObsID",)) if lamost_row else None,
            "lamost_subclass": _first_str(lamost_row, ("SubClass", "Class")) if lamost_row else None,
            "lamost_rv": _round_or_none(_first_float(lamost_row, ("RV", "cz")), 3) if lamost_row else None,
            "lamost_teff": _round_or_none(_first_float(lamost_row, ("Teff",)), 1) if lamost_row else None,
        },
        "catalogs_queried": list(queried),
        "catalogs_matched": matched_cats,
        "errors": dict(errors),
    }


def fetch_multiwavelength_batch(
    sources: Sequence[Mapping[str, Any] | tuple[Any, ...]] | pd.DataFrame,
    *,
    catalogs: Sequence[str] | None = None,
    max_workers: int = 4,
    timeout: float = 15.0,
    retries: int = 2,
    vizier_url: str = VIZIER_ASU_URL,
) -> dict[int, dict[str, Any]]:
    """Query free public VizieR multi-wavelength archives for each target with per-catalog error isolation."""
    targets = _normalize_sources(sources)
    if not targets:
        return {}

    selected_keys = list(MULTIWAVELENGTH_CATALOGS.keys()) if catalogs is None else list(catalogs)
    specs: list[VizierCatalogSpec] = []
    for key in selected_keys:
        if key not in MULTIWAVELENGTH_CATALOGS:
            raise ValueError(f"Unknown multi-wavelength catalog key: {key!r}")
        specs.append(MULTIWAVELENGTH_CATALOGS[key])

    def _query_target(item: tuple[int, float, float, float | None]) -> tuple[int, dict[str, Any]]:
        sid, ra, dec, target_g = item
        matches: dict[str, list[dict[str, str]]] = {}
        errors: dict[str, str] = {}
        for spec in specs:
            try:
                rows = query_vizier_cone(
                    spec.source,
                    ra,
                    dec,
                    radius_arcsec=spec.radius_arcsec,
                    timeout=timeout,
                    retries=retries,
                    vizier_url=vizier_url,
                )
                matches[spec.key] = rows
            except (GaiaServiceError, Exception) as exc:
                matches[spec.key] = []
                errors[spec.key] = str(exc)
        return sid, _summarize_target_matches(sid, target_g, matches, selected_keys, errors)

    out: dict[int, dict[str, Any]] = {}
    workers = max(1, min(int(max_workers), len(targets)))
    if workers == 1:
        for item in targets:
            sid, summary = _query_target(item)
            out[sid] = summary
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for sid, summary in pool.map(_query_target, targets):
                out[sid] = summary
    return out
