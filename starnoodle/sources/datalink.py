"""Gaia DR4 epoch astrometry & RV CSV loading and ESA DataLink downloads."""

from __future__ import annotations

import io
import time
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, overload
from urllib.parse import urlencode
from urllib.request import Request

import numpy as np
import pandas as pd

from starnoodle.sources.http import GaiaServiceError, http_fetch

DEFAULT_RAW_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "raw"
DATALINK_URL = "https://gea.esac.esa.int/data-server/data"
DATALINK_MIRRORS: tuple[str, ...] = (DATALINK_URL,)
NS_PER_YEAR = 1e9 * 86400.0 * 365.25
REF_EPOCH_YEARS_AFTER_J2010 = 7.5


@overload
def _parse_tuple(cell: object) -> list[float]: ...


@overload
def _parse_tuple[T](cell: object, cast: Callable[[str], T]) -> list[T]: ...


def _parse_tuple(cell: object, cast: Callable[[str], Any] = float) -> list[Any]:
    """Parse a Gaia DR4 parenthesized array cell like '(1.0, 2.0, NaN)'."""
    text = str(cell).strip()
    if (text.startswith("(") and text.endswith(")")) or (text.startswith("[") and text.endswith("]")):
        text = text[1:-1]
    if not text.strip():
        return []
    return [cast(v.strip()) for v in text.split(",")]


def _parse_bool(value: object) -> bool:
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    return str(value).strip().lower() in {"true", "1", "t"}


def _resolve_csv_path(
    path_or_source_id: str | int | Path,
    raw_dir: Path | str = DEFAULT_RAW_DIR,
    *,
    suffix: str = ".epoch_astrometry.csv",
) -> Path:
    if isinstance(path_or_source_id, Path):
        return path_or_source_id
    text = str(path_or_source_id).strip()
    candidate = Path(text)
    if candidate.exists() or text.endswith(".csv") or "/" in text:
        return candidate
    return Path(raw_dir) / f"{text}{suffix}"


def list_local_sources(raw_dir: Path | str = DEFAULT_RAW_DIR) -> list[int]:
    """Return sorted Gaia source IDs with local epoch astrometry CSVs in raw_dir."""
    directory = Path(raw_dir)
    if not directory.is_dir():
        return []
    source_ids: list[int] = []
    for path in directory.glob("*.epoch_astrometry.csv"):
        stem = path.name.removesuffix(".epoch_astrometry.csv")
        if stem.isdigit():
            source_ids.append(int(stem))
    return sorted(source_ids)


def load_epoch_astrometry(
    path_or_source_id: str | int | Path,
    raw_dir: Path | str = DEFAULT_RAW_DIR,
    *,
    only_agis_used: bool = True,
    include_flags: bool = False,
) -> pd.DataFrame:
    """Load a local Gaia DR4 epoch astrometry CSV into one row per valid AL CCD measurement.

    Returns a DataFrame sorted by ``t`` (barycentric Julian years since J2017.5) with columns:
    ``t``, ``theta`` (rad), ``f_al``, ``w`` (mas), ``err`` (mas), ``transit_id``.
    When ``include_flags=True``, also includes ``used_by_agis_al``, ``ipd_error_al``,
    ``transit_proc_flags``, ``ccd_proc_flags``, ``blended``, and ``multipeak``.
    """
    path = _resolve_csv_path(path_or_source_id, raw_dir=raw_dir)
    if not path.is_file():
        raise FileNotFoundError(f"Epoch astrometry CSV not found: {path}")

    transits = pd.read_csv(path, comment="#")
    base_cols = ["t", "theta", "f_al", "w", "err", "transit_id"]
    flag_cols = [
        "used_by_agis_al",
        "ipd_error_al",
        "transit_proc_flags",
        "ccd_proc_flags",
        "blended",
        "multipeak",
    ]
    out_cols = base_cols + flag_cols if include_flags else base_cols
    if transits.empty:
        return pd.DataFrame(columns=out_cols)

    first_time = transits["obs_time_tcb"].iloc[0]
    is_tuple_format = isinstance(first_time, str) and (
        first_time.strip().startswith("(") or first_time.strip().startswith("[")
    )

    rows: list[tuple] = []
    if is_tuple_format:
        has_ipd = "ipd_error_al" in transits.columns
        has_ccd_flags = "ccd_proc_flags" in transits.columns
        for tr in transits.itertuples(index=False):
            used_vals = _parse_tuple(tr.used_by_agis_al, _parse_bool)
            t_vals = _parse_tuple(tr.obs_time_tcb, float)
            theta_vals = _parse_tuple(tr.scan_pos_angle, float)
            w_vals = _parse_tuple(tr.centroid_pos_al, float)
            err_vals = _parse_tuple(tr.centroid_pos_error_al, float)
            if include_flags:
                ipd_vals = _parse_tuple(tr.ipd_error_al, float) if has_ipd else [np.nan] * len(t_vals)
                ccd_vals = _parse_tuple(tr.ccd_proc_flags, int) if has_ccd_flags else [0] * len(t_vals)
                t_proc = int(getattr(tr, "transit_proc_flags", 0))
                blended = bool(getattr(tr, "blended", False))
                multipeak = bool(getattr(tr, "multipeak", False))
                iterable = zip(used_vals, t_vals, theta_vals, w_vals, err_vals, ipd_vals, ccd_vals, strict=False)
                for used, t_ns, theta_deg, w, err, ipd_err, ccd_flag in iterable:
                    if (not only_agis_used or used) and np.isfinite(w) and np.isfinite(err) and err > 0:
                        t = (t_ns + tr.obs_time_bary_corr) / NS_PER_YEAR - REF_EPOCH_YEARS_AFTER_J2010
                        rows.append(
                            (
                                t,
                                np.radians(theta_deg),
                                float(tr.parallax_factor_al),
                                w,
                                err,
                                int(tr.transit_id),
                                used,
                                ipd_err,
                                t_proc,
                                ccd_flag,
                                blended,
                                multipeak,
                            )
                        )
            else:
                for used, t_ns, theta_deg, w, err in zip(used_vals, t_vals, theta_vals, w_vals, err_vals, strict=False):
                    if (not only_agis_used or used) and np.isfinite(w) and np.isfinite(err) and err > 0:
                        t = (t_ns + tr.obs_time_bary_corr) / NS_PER_YEAR - REF_EPOCH_YEARS_AFTER_J2010
                        rows.append(
                            (
                                t,
                                np.radians(theta_deg),
                                float(tr.parallax_factor_al),
                                w,
                                err,
                                int(tr.transit_id),
                            )
                        )
    else:
        used_series = transits["used_by_agis_al"].map(_parse_bool)
        w_vals = pd.to_numeric(transits["centroid_pos_al"], errors="coerce")
        err_vals = pd.to_numeric(transits["centroid_pos_error_al"], errors="coerce")
        t_vals = pd.to_numeric(transits["obs_time_tcb"], errors="coerce")
        bary_vals = pd.to_numeric(transits["obs_time_bary_corr"], errors="coerce")
        theta_vals = np.radians(pd.to_numeric(transits["scan_pos_angle"], errors="coerce"))
        mask = np.isfinite(w_vals) & np.isfinite(err_vals) & (err_vals > 0) & np.isfinite(t_vals)
        if only_agis_used:
            mask &= used_series
        df_flat = pd.DataFrame(
            {
                "t": (t_vals[mask] + bary_vals[mask]) / NS_PER_YEAR - REF_EPOCH_YEARS_AFTER_J2010,
                "theta": theta_vals[mask],
                "f_al": pd.to_numeric(transits.loc[mask, "parallax_factor_al"], errors="coerce"),
                "w": w_vals[mask],
                "err": err_vals[mask],
                "transit_id": transits.loc[mask, "transit_id"].astype(np.int64),
            }
        )
        if include_flags:
            df_flat["used_by_agis_al"] = used_series[mask].values
            df_flat["ipd_error_al"] = (
                pd.to_numeric(transits.loc[mask, "ipd_error_al"], errors="coerce").values
                if "ipd_error_al" in transits.columns
                else np.nan
            )
            df_flat["transit_proc_flags"] = (
                transits.loc[mask, "transit_proc_flags"].astype(np.int64).values
                if "transit_proc_flags" in transits.columns
                else 0
            )
            df_flat["ccd_proc_flags"] = (
                transits.loc[mask, "ccd_proc_flags"].astype(np.int64).values
                if "ccd_proc_flags" in transits.columns
                else 0
            )
            df_flat["blended"] = (
                transits.loc[mask, "blended"].astype(bool).values if "blended" in transits.columns else False
            )
            df_flat["multipeak"] = (
                transits.loc[mask, "multipeak"].astype(bool).values if "multipeak" in transits.columns else False
            )
        return df_flat.sort_values("t", ignore_index=True)

    return pd.DataFrame(rows, columns=out_cols).sort_values("t", ignore_index=True)


def load_epoch_rv(
    path_or_source_id: str | int | Path,
    raw_dir: Path | str = DEFAULT_RAW_DIR,
    *,
    only_valid: bool = True,
) -> pd.DataFrame:
    """Load a local Gaia DR4 epoch RV CSV (EPOCH_PARAMETERS_RVS_SINGLE) into one row per transit.

    Returns a DataFrame sorted by ``t`` (barycentric Julian years since J2017.5, matching
    ``load_epoch_astrometry``) with columns: ``t``, ``rv`` (km/s), ``rv_err`` (km/s), ``transit_id``.
    """
    path = _resolve_csv_path(path_or_source_id, raw_dir=raw_dir, suffix=".epoch_rv.csv")
    if not path.is_file():
        raise FileNotFoundError(f"Epoch RV CSV not found: {path}")

    df = pd.read_csv(path, comment="#")
    out_cols = ["t", "rv", "rv_err", "transit_id"]
    if df.empty:
        return pd.DataFrame(columns=out_cols)

    t_days = pd.to_numeric(df["obs_time_rv"], errors="coerce")
    rv = pd.to_numeric(df["radial_velocity"], errors="coerce")
    rv_err = pd.to_numeric(df["radial_velocity_error"], errors="coerce")
    mask = np.isfinite(t_days) & np.isfinite(rv) & np.isfinite(rv_err) & (rv_err > 0)
    if only_valid and "rv_validity_flag" in df.columns:
        mask &= df["rv_validity_flag"].map(_parse_bool)

    return pd.DataFrame(
        {
            "t": t_days[mask] / 365.25 - REF_EPOCH_YEARS_AFTER_J2010,
            "rv": rv[mask],
            "rv_err": rv_err[mask],
            "transit_id": df.loc[mask, "transit_id"].astype(np.int64),
        }
    ).sort_values("t", ignore_index=True)


def _fetch_datalink_csv_batch(
    source_ids: Sequence[int | str],
    *,
    retrieval_type: str,
    suffix: str,
    dest_dir: Path | str = DEFAULT_RAW_DIR,
    overwrite: bool = False,
    timeout: float = 180.0,
    data_structure: str = "DATAMODEL_STANDARD",
    retries: int = 2,
    datalink_url: str = DATALINK_URL,
    datalink_urls: Sequence[str] | None = None,
    chunk_size: int = 1,
    pause: float = 0.0,
    ignore_errors: bool = False,
) -> dict[int, Path]:
    """Download Gaia DR4 DataLink CSV products for one or more source IDs."""
    out_dir = Path(dest_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    step = max(1, int(chunk_size))

    if datalink_urls is not None:
        urls = tuple(datalink_urls)
    elif datalink_url != DATALINK_URL:
        urls = (datalink_url,)
    else:
        urls = DATALINK_MIRRORS
    if not urls:
        raise ValueError("datalink_urls must contain at least one URL")

    normalized = [int(sid) for sid in source_ids]
    result: dict[int, Path] = {}
    to_fetch: list[int] = []
    for sid in normalized:
        target_path = out_dir / f"{sid}{suffix}"
        if target_path.is_file() and not overwrite:
            result[sid] = target_path
        elif sid not in to_fetch:
            to_fetch.append(sid)

    if not to_fetch:
        return result

    for idx in range(0, len(to_fetch), step):
        if idx > 0 and pause > 0:
            time.sleep(pause)
        chunk = to_fetch[idx : idx + step]
        body = urlencode(
            {
                "VALID_DATA": "false",
                "ID": ",".join(str(sid) for sid in chunk),
                "RELEASE": "Gaia DR4",
                "DATA_STRUCTURE": data_structure,
                "FORMAT": "csv",
                "RETRIEVAL_TYPE": retrieval_type,
                "USE_ZIP_ALWAYS": "true",
            }
        ).encode()

        last_err: GaiaServiceError | None = None
        for backend_url in urls:
            req = Request(
                backend_url,
                data=body,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "User-Agent": "starnoodle/0.1",
                },
            )
            try:
                raw = http_fetch(
                    req,
                    timeout=timeout,
                    retries=retries,
                    backoff=3.0,
                    label=f"Gaia DR4 DataLink {retrieval_type} ({len(chunk)} source(s))",
                )
                if not zipfile.is_zipfile(io.BytesIO(raw)):
                    snippet = raw[:200].decode("utf-8", errors="replace").strip()
                    raise GaiaServiceError(f"Unexpected non-ZIP DataLink response: {snippet!r}")

                extracted: dict[int, bytes] = {}
                with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                    for member in zf.namelist():
                        if not member.endswith(".csv"):
                            continue
                        matched_sid = next((sid for sid in chunk if str(sid) in member), None)
                        if matched_sid is not None:
                            extracted[matched_sid] = zf.read(member)

                missing = [sid for sid in chunk if sid not in extracted]
                if missing:
                    raise GaiaServiceError(
                        f"DataLink {retrieval_type} bundle did not contain CSVs for source_id(s): {missing}",
                        transient=False,
                    )

                for sid, content in extracted.items():
                    target_path = out_dir / f"{sid}{suffix}"
                    target_path.write_bytes(content)
                    result[sid] = target_path
                last_err = None
                break
            except GaiaServiceError as exc:
                last_err = exc

        if last_err is not None and not ignore_errors:
            raise last_err

    return result


def fetch_epoch_astrometry_batch(
    source_ids: Sequence[int | str],
    *,
    dest_dir: Path | str = DEFAULT_RAW_DIR,
    overwrite: bool = False,
    timeout: float = 120.0,
    data_structure: str = "DATAMODEL_STANDARD",
    retries: int = 2,
    datalink_url: str = DATALINK_URL,
    datalink_urls: Sequence[str] | None = None,
    chunk_size: int = 1,
    pause: float = 0.0,
    ignore_errors: bool = False,
) -> dict[int, Path]:
    """Download Gaia DR4 epoch astrometry CSVs for one or more source IDs via ESA DataLink."""
    return _fetch_datalink_csv_batch(
        source_ids,
        retrieval_type="EPOCH_ASTROMETRY",
        suffix=".epoch_astrometry.csv",
        dest_dir=dest_dir,
        overwrite=overwrite,
        timeout=timeout,
        data_structure=data_structure,
        retries=retries,
        datalink_url=datalink_url,
        datalink_urls=datalink_urls,
        chunk_size=chunk_size,
        pause=pause,
        ignore_errors=ignore_errors,
    )


def fetch_epoch_astrometry(
    source_id: int | str,
    *,
    dest_dir: Path | str = DEFAULT_RAW_DIR,
    overwrite: bool = False,
    timeout: float = 120.0,
    data_structure: str = "DATAMODEL_STANDARD",
    retries: int = 2,
    datalink_url: str = DATALINK_URL,
    datalink_urls: Sequence[str] | None = None,
) -> Path:
    """Download a single Gaia DR4 epoch astrometry CSV into dest_dir via ESA DataLink."""
    sid = int(source_id)
    paths = fetch_epoch_astrometry_batch(
        [sid],
        dest_dir=dest_dir,
        overwrite=overwrite,
        timeout=timeout,
        data_structure=data_structure,
        retries=retries,
        datalink_url=datalink_url,
        datalink_urls=datalink_urls,
    )
    return paths[sid]


def fetch_epoch_rv_batch(
    source_ids: Sequence[int | str],
    *,
    dest_dir: Path | str = DEFAULT_RAW_DIR,
    overwrite: bool = False,
    timeout: float = 120.0,
    data_structure: str = "DATAMODEL_STANDARD",
    retries: int = 2,
    datalink_url: str = DATALINK_URL,
    datalink_urls: Sequence[str] | None = None,
    chunk_size: int = 1,
    pause: float = 0.0,
    ignore_errors: bool = False,
) -> dict[int, Path]:
    """Download Gaia DR4 epoch RV CSVs (EPOCH_PARAMETERS_RVS_SINGLE) via ESA DataLink."""
    return _fetch_datalink_csv_batch(
        source_ids,
        retrieval_type="EPOCH_PARAMETERS_RVS_SINGLE",
        suffix=".epoch_rv.csv",
        dest_dir=dest_dir,
        overwrite=overwrite,
        timeout=timeout,
        data_structure=data_structure,
        retries=retries,
        datalink_url=datalink_url,
        datalink_urls=datalink_urls,
        chunk_size=chunk_size,
        pause=pause,
        ignore_errors=ignore_errors,
    )


def fetch_epoch_rv(
    source_id: int | str,
    *,
    dest_dir: Path | str = DEFAULT_RAW_DIR,
    overwrite: bool = False,
    timeout: float = 90.0,
    data_structure: str = "DATAMODEL_STANDARD",
    retries: int = 2,
    datalink_url: str = DATALINK_URL,
    datalink_urls: Sequence[str] | None = None,
) -> Path:
    """Download a single Gaia DR4 epoch RV CSV into dest_dir via ESA DataLink."""
    sid = int(source_id)
    paths = fetch_epoch_rv_batch(
        [sid],
        dest_dir=dest_dir,
        overwrite=overwrite,
        timeout=timeout,
        data_structure=data_structure,
        retries=retries,
        datalink_url=datalink_url,
        datalink_urls=datalink_urls,
    )
    return paths[sid]
