"""Data provenance tracking, Gaia DR4 release metadata, and BibTeX citation registry."""

from __future__ import annotations

import platform
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

GAIA_RELEASE_METADATA: dict[str, str] = {
    "release": "Gaia DR4",
    "reference_epoch": "J2017.5",
    "reference_frame": "Gaia-CRF4 (ICRS)",
    "time_scale": "TCB (barycentric)",
    "archive_url": "https://gea.esac.esa.int/archive/",
    "tap_endpoint": "https://gea.esac.esa.int/tap-server/tap/sync",
    "datalink_endpoint": "https://gea.esac.esa.int/data-server/data",
    "simbad_tap_endpoint": "https://simbad.harvard.edu/simbad/sim-tap/sync",
}

BIBTEX_ENTRIES: dict[str, dict[str, str]] = {
    "gaia_mission2016": {
        "entry_type": "article",
        "author": "{Gaia Collaboration} and Prusti, T. and de Bruijne, J. H. J. and Brown, A. G. A. and others",
        "title": "{The Gaia mission}",
        "journal": "Astronomy \\& Astrophysics",
        "year": "2016",
        "volume": "595",
        "pages": "A1",
        "doi": "10.1051/0004-6361/201629272",
    },
    "gaia_dr4": {
        "entry_type": "article",
        "author": "{Gaia Collaboration} and Vallenari, A. and Brown, A. G. A. and Prusti, T. and others",
        "title": "{Gaia Data Release 4: Summary of the content and survey properties}",
        "journal": "Astronomy \\& Astrophysics",
        "year": "2026",
        "note": "ESA Gaia Archive DR4",
    },
    "gaia_nss": {
        "entry_type": "article",
        "author": "{Gaia Collaboration} and Arenou, F. and Babusiaux, C. and Barstow, M. A. and others",
        "title": "{Gaia Data Release 3: Stellar multiplicity, a teaser for the hidden treasure}",
        "journal": "Astronomy \\& Astrophysics",
        "year": "2023",
        "volume": "674",
        "pages": "A34",
        "doi": "10.1051/0004-6361/202243782",
    },
    "simbad_wenger2000": {
        "entry_type": "article",
        "author": "Wenger, M. and Ochsenbein, F. and Egret, D. and Dubois, P. and Bonnarel, F. and Borde, S. and Genova, F. and Jasniewicz, G. and Lalo{\\\"e}, S. and Lesteven, S. and Monier, R.",
        "title": "{The SIMBAD astronomical database: The CDS reference database for astronomical objects}",
        "journal": "Astronomy \\& Astrophysics Supplement Series",
        "year": "2000",
        "volume": "143",
        "pages": "9--22",
        "doi": "10.1051/aas:2000332",
    },
    "lindegren2021": {
        "entry_type": "article",
        "author": "Lindegren, L. and Bastian, U. and Biermann, M. and Bombrun, A. and de Torres, A. and Gerlach, E. and Geyer, R. and Hern{\\'a}ndez, J. and Hilger, T. and Hobbs, D. and Klioner, S. A. and Lammers, U. and McMillan, P. J. and Ramos-Lerate, M. and Steidelm{\\\"u}ller, H. and Stephenson, C. A. and van Leeuwen, F.",
        "title": "{Gaia Early Data Release 3: Parallax bias versus magnitude, colour, and position}",
        "journal": "Astronomy \\& Astrophysics",
        "year": "2021",
        "volume": "649",
        "pages": "A4",
        "doi": "10.1051/0004-6361/202039653",
    },
    "golub_pereyra1973": {
        "entry_type": "article",
        "author": "Golub, G. H. and Pereyra, V.",
        "title": "{The Differentiation of Pseudo-Inverses and Nonlinear Least Squares Problems Whose Variables Separate}",
        "journal": "SIAM Journal on Numerical Analysis",
        "year": "1973",
        "volume": "10",
        "number": "2",
        "pages": "413--432",
        "doi": "10.1137/0710036",
    },
    "goodman_weare2010": {
        "entry_type": "article",
        "author": "Goodman, J. and Weare, J.",
        "title": "{Ensemble samplers with affine invariance}",
        "journal": "Communications in Applied Mathematics and Computational Science",
        "year": "2010",
        "volume": "5",
        "number": "1",
        "pages": "65--80",
        "doi": "10.2140/camcos.2010.5.65",
    },
    "astropy2022": {
        "entry_type": "article",
        "author": "{Astropy Collaboration} and Price-Whelan, A. M. and Lim, P. L. and Earl, N. and others",
        "title": "{The Astropy Project: Sustaining and Growing a Community-oriented Open-source Project and the Latest Major Release (v5.0) of the Core Package}",
        "journal": "The Astrophysical Journal",
        "year": "2022",
        "volume": "935",
        "number": "2",
        "pages": "167",
        "doi": "10.3847/1538-4357/ac7c74",
    },
}


@dataclass
class QueryRecord:
    """Single recorded remote archive query for reproducibility."""

    service: str
    endpoint: str
    query: str
    timestamp_utc: str = field(default_factory=lambda: utc_now_iso())
    row_count: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "service": self.service,
            "endpoint": self.endpoint,
            "query": self.query,
            "timestamp_utc": self.timestamp_utc,
            "row_count": self.row_count,
        }


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 Z format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def format_bibtex(keys: Iterable[str] | None = None) -> str:
    """Format selected (or all) structured BibTeX entries into a valid .bib string."""
    selected = list(BIBTEX_ENTRIES.keys()) if keys is None else list(keys)
    blocks: list[str] = []
    for key in selected:
        if key not in BIBTEX_ENTRIES:
            raise KeyError(f"Unknown BibTeX citation key: {key!r}")
        entry = BIBTEX_ENTRIES[key]
        entry_type = entry["entry_type"]
        lines = [f"@{entry_type}{{{key},"]
        for field_name, value in entry.items():
            if field_name == "entry_type":
                continue
            lines.append(f"  {field_name} = {{{value}}},")
        lines.append("}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def build_provenance_record(
    *,
    queries: Iterable[QueryRecord | Mapping[str, Any]] | None = None,
    endpoints: Mapping[str, str] | None = None,
    citation_keys: Iterable[str] | None = None,
    software_version: str = "0.1.0",
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a JSON-serializable academic provenance record for archival publication."""
    query_list: list[dict[str, Any]] = []
    if queries is not None:
        for item in queries:
            if isinstance(item, QueryRecord):
                query_list.append(item.to_dict())
            else:
                query_list.append(dict(item))

    resolved_endpoints = {
        "gaia_tap": GAIA_RELEASE_METADATA["tap_endpoint"],
        "gaia_datalink": GAIA_RELEASE_METADATA["datalink_endpoint"],
        "simbad_tap": GAIA_RELEASE_METADATA["simbad_tap_endpoint"],
    }
    if endpoints:
        resolved_endpoints.update(endpoints)

    keys = list(BIBTEX_ENTRIES.keys()) if citation_keys is None else list(citation_keys)
    record: dict[str, Any] = {
        "schema_version": "1.0",
        "generated_utc": utc_now_iso(),
        "software": {
            "name": "starnoodle",
            "version": software_version,
            "python": sys.version.split()[0],
            "platform": platform.platform(),
        },
        "data_release": dict(GAIA_RELEASE_METADATA),
        "endpoints": resolved_endpoints,
        "queries": query_list,
        "citations": {key: dict(BIBTEX_ENTRIES[key]) for key in keys if key in BIBTEX_ENTRIES},
    }
    if extra:
        record["metadata"] = dict(extra)
    return record
