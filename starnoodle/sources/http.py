"""Shared HTTP transport, optional ESA Gaia TAP+ auth, retry/backoff, and service exception."""

from __future__ import annotations

import atexit
import contextlib
import math
import os
import random
import sys
import threading
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import requests

_ORIG_URLOPEN = urlopen
_RETRYABLE_HTTP_CODES = frozenset({429, 500, 502, 503, 504})
GAIA_LOGIN_URL = "https://gea.esac.esa.int/tap-server/login"
_GAIA_AUTH_PREFIX = "https://gea.esac.esa.int/"

_SESSION_LOCK = threading.Lock()
_CACHED_GAIA_SESSION: requests.Session | None = None
_CACHED_GAIA_AUTH_FAILED: bool = False


class GaiaServiceError(RuntimeError):
    """Raised when an ESA Gaia TAP, DataLink, SIMBAD, or VizieR request fails or times out."""

    def __init__(self, message: str, *, transient: bool = True) -> None:
        super().__init__(message)
        self.transient = bool(transient)


def finite_float(value: object) -> float | None:
    """Convert ``value`` to a finite ``float``, or return ``None`` if missing/non-finite."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = value.strip()
        if not text or text in {"---", "null", "nan", "NaN"}:
            return None
        try:
            num = float(text)
        except ValueError:
            return None
        return num if math.isfinite(num) else None
    if isinstance(value, (int, float)):
        num = float(value)
        return num if math.isfinite(num) else None
    try:
        num = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _parse_dotenv(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE pairs from a local .env file without mutating os.environ."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def get_gaia_credentials(*, env_path: Path | str | None = None) -> tuple[str, str] | None:
    """Return ``(GAIA_USER, GAIA_PASSWORD)`` from env or local ``.env``, else ``None``."""
    user = os.environ.get("GAIA_USER", "").strip()
    password = os.environ.get("GAIA_PASSWORD", "").strip()
    if not (user and password):
        dotenv_path = Path(env_path) if env_path is not None else Path(".env")
        parsed = _parse_dotenv(dotenv_path)
        user = user or parsed.get("GAIA_USER", "").strip()
        password = password or parsed.get("GAIA_PASSWORD", "").strip()
    if user and password:
        return (user, password)
    return None


def clear_gaia_session() -> None:
    """Close and clear any process-cached ESA Gaia TAP+ session."""
    global _CACHED_GAIA_SESSION, _CACHED_GAIA_AUTH_FAILED
    with _SESSION_LOCK:
        if _CACHED_GAIA_SESSION is not None:
            with contextlib.suppress(OSError):
                _CACHED_GAIA_SESSION.close()
            _CACHED_GAIA_SESSION = None
        _CACHED_GAIA_AUTH_FAILED = False


atexit.register(clear_gaia_session)


def get_gaia_session(
    *,
    env_path: Path | str | None = None,
    login_url: str = GAIA_LOGIN_URL,
    timeout: float = 15.0,
) -> requests.Session | None:
    """Return a cached authenticated ESA Gaia TAP+ ``requests.Session``, or ``None`` if anonymous.

    Falls back silently to anonymous mode (``None``) when credentials are absent or login fails.
    Never logs or exposes credentials in errors.
    """
    global _CACHED_GAIA_SESSION, _CACHED_GAIA_AUTH_FAILED
    with _SESSION_LOCK:
        if _CACHED_GAIA_SESSION is not None:
            return _CACHED_GAIA_SESSION
        if _CACHED_GAIA_AUTH_FAILED:
            return None

        creds = get_gaia_credentials(env_path=env_path)
        if creds is None:
            return None

        user, password = creds
        session = requests.Session()
        try:
            resp = session.post(
                login_url,
                data={"username": user, "password": password},
                timeout=timeout,
            )
            if 200 <= resp.status_code < 300:
                _CACHED_GAIA_SESSION = session
                return session
            session.close()
            _CACHED_GAIA_AUTH_FAILED = True
            return None
        except (requests.RequestException, OSError, RuntimeError):
            session.close()
            _CACHED_GAIA_AUTH_FAILED = True
            return None


def _active_urlopen():
    """Honor mocks patched onto either starnoodle.sources.http.urlopen or starnoodle.gaia.urlopen."""
    if urlopen is not _ORIG_URLOPEN:
        return urlopen
    gaia_mod = sys.modules.get("starnoodle.gaia")
    if gaia_mod is not None:
        gaia_urlopen = getattr(gaia_mod, "urlopen", _ORIG_URLOPEN)
        if gaia_urlopen is not _ORIG_URLOPEN:
            return gaia_urlopen
    return urlopen


def _fetch_via_session(
    session: requests.Session,
    req: Request,
    *,
    timeout: float,
    retries: int,
    backoff: float,
    label: str,
) -> bytes:
    """Execute ``req`` through an authenticated ``requests.Session`` with retry/backoff."""
    last_err: Exception | None = None
    attempts = max(1, retries)
    method = req.get_method()
    headers = dict(req.header_items())
    raw_data: Any = req.data
    body: bytes | str | None = (
        bytes(raw_data)
        if isinstance(raw_data, (bytes, bytearray, memoryview))
        else (raw_data if isinstance(raw_data, str) or raw_data is None else None)
    )
    for attempt in range(attempts):
        try:
            resp = session.request(
                method,
                req.full_url,
                data=body,
                headers=headers,
                timeout=timeout,
            )
            if resp.status_code >= 400:
                is_retryable = resp.status_code in _RETRYABLE_HTTP_CODES
                err = GaiaServiceError(
                    f"{label} failed with HTTP {resp.status_code}: {resp.reason}",
                    transient=is_retryable,
                )
                last_err = err
                if not is_retryable or attempt + 1 >= attempts:
                    raise err
            else:
                return resp.content
        except GaiaServiceError:
            if attempt + 1 >= attempts:
                raise
        except (requests.RequestException, TimeoutError, OSError) as exc:
            last_err = exc
            if attempt + 1 >= attempts:
                raise GaiaServiceError(
                    f"{label} timed out or unreachable: {exc}",
                    transient=True,
                ) from exc
        delay = backoff * (2**attempt) * random.uniform(0.75, 1.25)
        time.sleep(delay)
    raise GaiaServiceError(f"{label} failed: {last_err}", transient=True)


def http_fetch(
    req: Request,
    *,
    timeout: float,
    retries: int,
    backoff: float,
    label: str,
) -> bytes:
    """Execute an HTTP request with jittered exponential backoff on transient errors."""
    open_fn = _active_urlopen()
    if open_fn is _ORIG_URLOPEN and req.full_url.startswith(_GAIA_AUTH_PREFIX):
        session = get_gaia_session()
        if session is not None:
            return _fetch_via_session(
                session,
                req,
                timeout=timeout,
                retries=retries,
                backoff=backoff,
                label=label,
            )

    last_err: Exception | None = None
    attempts = max(1, retries)
    for attempt in range(attempts):
        try:
            with open_fn(req, timeout=timeout) as resp:
                return resp.read()
        except HTTPError as exc:
            last_err = exc
            is_retryable = exc.code in _RETRYABLE_HTTP_CODES
            if not is_retryable or attempt + 1 >= attempts:
                raise GaiaServiceError(
                    f"{label} failed with HTTP {exc.code}: {exc.reason}",
                    transient=is_retryable,
                ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            last_err = exc
            if attempt + 1 >= attempts:
                raise GaiaServiceError(
                    f"{label} timed out or unreachable: {exc}",
                    transient=True,
                ) from exc
        delay = backoff * (2**attempt) * random.uniform(0.75, 1.25)
        time.sleep(delay)
    raise GaiaServiceError(f"{label} failed: {last_err}", transient=True)


_http_fetch = http_fetch
