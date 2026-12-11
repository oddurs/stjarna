"""Unit tests for strict publishable filtering, giant/eccentricity guards, and RNAAS/Zenodo submission bundles."""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path

import pandas as pd
from astropy.io.votable import parse as parse_votable
from astropy.table import Table

from starnoodle import DiscoveryCatalog
from starnoodle.export import export_submission_bundle, filter_publishable_discoveries
from starnoodle.solvers.astrometry import OrbitResult
from starnoodle.verify import check_dark_companion_exclusion


def _dummy_orbit(**overrides) -> OrbitResult:
    base = {
        "period": 54.0,
        "period_error": 0.03,
        "eccentricity": 0.08,
        "eccentricity_error": 0.02,
        "t_periastron": 10.0,
        "t_periastron_error": 0.5,
        "semi_major_axis": 0.52,
        "semi_major_axis_error": 0.01,
        "inclination": 115.0,
        "inclination_error": 1.5,
        "arg_periastron": 40.0,
        "arg_periastron_error": 4.0,
        "pos_ascending_node": 100.0,
        "pos_ascending_node_error": 1.5,
        "parallax": 2.5,
        "parallax_error": 0.02,
        "pmra": -5.0,
        "pmra_error": 0.02,
        "pmdec": 3.0,
        "pmdec_error": 0.02,
        "mass_function": 0.55,
        "mass_function_error": 0.03,
        "jitter": 0.01,
        "rms_mas": 0.03,
        "single_star_rms_mas": 0.45,
        "n_transits": 90,
        "n_ccd_kept": 800,
        "n_ccd_total": 810,
        "tuwe_single": 9.0,
        "tuwe_orbit": 1.15,
        "dbic": 500.0,
        "dbic_vs_single": 400.0,
        "dbic_vs_accel": 380.0,
        "dbic_vs_jerk": 370.0,
        "max_phase_gap": 0.07,
        "n_cycles": 35.0,
        "significance": 52.0,
        "alias_dbic": 200.0,
    }
    base.update(overrides)
    return OrbitResult(**base)


def _make_discovery_dict(
    *,
    source_id: int,
    designation: str,
    verification_status: str = "PASS",
    publication_status: str = "SB1_UPGRADED",
    e_astro: float = 0.10,
    e_sb1: float | None = 0.12,
    has_posterior: bool = True,
    has_stellar_params: bool = True,
) -> dict:
    return {
        "source_id": source_id,
        "designation": designation,
        "tier": "VERIFIED",
        "classification": "stellar_or_wd_binary",
        "period": 120.0,
        "eccentricity": e_astro,
        "sb1_eccentricity": e_sb1,
        "posterior": {"ess": 2500.0} if has_posterior else None,
        "stellar_params": {"teff": 5800.0, "logg": 4.3, "m1": 1.0} if has_stellar_params else None,
        "verification": {
            "overall_status": verification_status,
            "n_pass": 8 if verification_status == "PASS" else 7,
            "n_warn": 0 if verification_status == "PASS" else 1,
            "n_fail": 1 if verification_status == "FAIL" else 0,
            "nss_status": {"publication_status": publication_status},
            "dark_exclusion": (
                {"e_astro_sb1_delta": abs(e_astro - e_sb1), "eccentricity_discrepancy": abs(e_astro - e_sb1) > 0.35}
                if e_sb1 is not None
                else None
            ),
            "checks": [],
        },
    }


def _insert_catalog_row(
    cat: DiscoveryCatalog,
    *,
    source_id: int,
    verification_status: str,
    publication_status: str,
    e_astro: float = 0.10,
    e_sb1: float | None = 0.11,
) -> None:
    cat.enqueue(
        "hunt_sb1_compact",
        pd.DataFrame(
            [
                {
                    "source_id": source_id,
                    "ra": 160.0,
                    "dec": 45.0,
                    "parallax": 3.0,
                    "phot_g_mean_mag": 11.2,
                    "m1": 1.05,
                    "sb1_period": 120.0,
                    "sb1_eccentricity": e_sb1,
                }
            ]
        ),
    )
    res_json = {
        "period": 120.1,
        "period_error": 0.08,
        "eccentricity": e_astro,
        "eccentricity_error": 0.02,
        "t_periastron": 30.0,
        "t_periastron_error": 0.5,
        "semi_major_axis": 0.72,
        "semi_major_axis_error": 0.01,
        "inclination": 95.0,
        "inclination_error": 1.1,
        "arg_periastron": 40.0,
        "arg_periastron_error": 3.0,
        "pos_ascending_node": 110.0,
        "pos_ascending_node_error": 2.0,
        "parallax": 3.0,
        "parallax_error": 0.02,
        "pmra": -4.0,
        "pmra_error": 0.02,
        "pmdec": 2.0,
        "pmdec_error": 0.02,
        "mass_function": 0.42,
        "mass_function_error": 0.02,
        "jitter": 0.01,
        "rms_mas": 0.03,
        "single_star_rms_mas": 0.4,
        "n_transits": 80,
        "n_ccd_kept": 700,
        "n_ccd_total": 720,
        "tuwe_single": 8.0,
        "tuwe_orbit": 1.12,
        "dbic": 500.0,
        "dbic_vs_single": 450.0,
        "dbic_vs_accel": 440.0,
        "dbic_vs_jerk": 430.0,
        "max_phase_gap": 0.06,
        "n_cycles": 16.0,
        "significance": 72.0,
        "alias_dbic": 220.0,
        "m2_min": 1.10,
        "m2_min_error": 0.04,
    }
    de = abs(e_astro - e_sb1) if e_sb1 is not None else None
    ver_json = {
        "overall_status": verification_status,
        "n_pass": 8 if verification_status == "PASS" else 7,
        "n_warn": 0 if verification_status == "PASS" else 1,
        "n_fail": 1 if verification_status == "FAIL" else 0,
        "nss_status": {"publication_status": publication_status},
        "dark_exclusion": {
            "is_dark_compact": False,
            "dilution_ratio": 0.72,
            "e_astro_sb1_delta": de,
            "eccentricity_discrepancy": bool(de is not None and de > 0.35),
        },
        "multiwavelength": {
            "sed_interpretation": "clean_photosphere",
            "xray": {"matched": False},
            "variability": {"is_eclipsing_binary": False},
        },
        "checks": [],
    }
    posterior_json = {
        "ess": 2400.0,
        "period": {"median": 120.1, "err_plus": 0.08, "err_minus": 0.08},
        "eccentricity": {"median": e_astro, "err_plus": 0.02, "err_minus": 0.02},
        "semi_major_axis": {"median": 0.72, "err_plus": 0.01, "err_minus": 0.01},
        "inclination": {"median": 95.0, "err_plus": 1.1, "err_minus": 1.1},
        "m2_min": {"median": 1.10, "err_plus": 0.04, "err_minus": 0.04},
    }
    stellar_json = {"teff": 5850.0, "logg": 4.35, "m1": 1.05, "m1_source": "ap_xp"}
    with cat._connect() as conn:
        conn.execute(
            "UPDATE targets SET stellar_params_json = ? WHERE source_id = ?",
            (json.dumps(stellar_json), source_id),
        )
        conn.execute(
            """
            INSERT INTO fits (
                source_id, mode, passed, tier, classification, rv_confirmed,
                loto_max_sigma, loto_max_dp_rel, loto_max_de,
                result_json, reasons_json, posterior_json, verification_json,
                data_signature, fitted_at
            ) VALUES (?, 'astro', 1, 'VERIFIED', 'stellar_or_wd_binary', 0, 0.4, 0.001, 0.01, ?, '[]', ?, ?, 'sig', '2026-12-11T00:00:00Z')
            """,
            (source_id, json.dumps(res_json), json.dumps(posterior_json), json.dumps(ver_json)),
        )


class TestSubmissionBundle(unittest.TestCase):
    def test_giant_logg_guard_and_eccentricity_discrepancy_guard(self):
        orb = _dummy_orbit(eccentricity=0.08)

        # Giant host (logg=2.03 < 3.8) must NOT be flagged dark_compact_candidate
        chk_giant, excl_giant = check_dark_companion_exclusion(
            orb, m1=1.26, m2_dyn=1.91, dilution_ratio=1.05, logg=2.03, e_sb1=0.09
        )
        self.assertEqual(chk_giant.status, "PASS")
        self.assertFalse(excl_giant["is_dark_compact"])
        self.assertEqual(excl_giant["dark_rejection_reason"], "evolved_giant_host")

        # Main-sequence host (logg=4.36 >= 3.8) passes dark exclusion cleanly
        chk_ms, excl_ms = check_dark_companion_exclusion(
            orb, m1=1.07, m2_dyn=1.67, dilution_ratio=0.952, logg=4.36, e_sb1=0.10
        )
        self.assertEqual(chk_ms.status, "PASS")
        self.assertTrue(excl_ms["is_dark_compact"])
        self.assertFalse(excl_ms["eccentricity_discrepancy"])

        # Large |e_astro - e_sb1| > 0.35 triggers WARN and flags eccentricity_discrepancy
        chk_ecc, excl_ecc = check_dark_companion_exclusion(
            orb, m1=0.95, m2_dyn=1.35, dilution_ratio=0.88, logg=4.30, e_sb1=0.76
        )
        self.assertEqual(chk_ecc.status, "WARN")
        self.assertTrue(excl_ecc["eccentricity_discrepancy"])
        self.assertAlmostEqual(excl_ecc["e_astro_sb1_delta"], 0.68, places=2)

    def test_filter_publishable_discoveries_strict_exclusions(self):
        one_yr_alias = _make_discovery_dict(source_id=7, designation="BH-007", verification_status="WARN")
        one_yr_alias["period"] = 364.9
        one_yr_alias["inclination_error"] = 120.0
        one_yr_alias["posterior"] = {"ess": 54.0}
        rows = [
            _make_discovery_dict(source_id=1, designation="BH-001", verification_status="PASS"),
            _make_discovery_dict(source_id=2, designation="BH-002", verification_status="FAIL"),
            _make_discovery_dict(source_id=3, designation="BH-003", publication_status="PUBLISHED_ASTRO"),
            _make_discovery_dict(source_id=4, designation="BH-004", e_astro=0.05, e_sb1=0.78),
            _make_discovery_dict(source_id=5, designation="BH-005", has_posterior=False),
            _make_discovery_dict(source_id=6, designation="BH-006", has_stellar_params=False),
            one_yr_alias,
        ]
        pub, excl = filter_publishable_discoveries(rows)
        self.assertEqual([r["designation"] for r in pub], ["BH-001"])
        self.assertEqual([r["designation"] for r in excl], ["BH-002", "BH-003", "BH-004", "BH-005", "BH-006", "BH-007"])
        for r in excl:
            self.assertTrue(r["exclusion_reasons"], f"missing exclusion_reasons on {r['designation']}")
        self.assertTrue(
            any("one_year_alias_degeneracy_pending_rv" in reason for reason in excl[-1]["exclusion_reasons"])
        )

    def test_export_submission_bundle_rnaas_zenodo_checksums_and_astropy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cat = DiscoveryCatalog(root / "sub.db", data_dir=root)
            _insert_catalog_row(cat, source_id=4001, verification_status="PASS", publication_status="SB1_UPGRADED")
            _insert_catalog_row(cat, source_id=4002, verification_status="FAIL", publication_status="SB1_UPGRADED")
            _insert_catalog_row(cat, source_id=4003, verification_status="PASS", publication_status="PUBLISHED_ASTRO")
            cat.assign_designations()

            out_dir = root / "submission"
            summary = export_submission_bundle(cat, out_dir=out_dir)
            self.assertEqual(summary["n_publishable"], 1)
            self.assertEqual(summary["n_excluded"], 2)

            # 1. RNAAS LaTeX structure & BibTeX citation integrity
            tex = (out_dir / "manuscript_rnaas.tex").read_text(encoding="utf-8")
            bib = (out_dir / "references.bib").read_text(encoding="utf-8")
            self.assertIn(r"\documentclass[RNAAS]{aastex631}", tex)
            self.assertIn(r"\begin{deluxetable*}", tex)
            self.assertIn(r"\bibliography{references}", tex)
            self.assertIn("BH-001", tex)
            self.assertNotIn("4002", tex)
            self.assertNotIn("4003", tex)
            bib_keys = set(re.findall(r"@\w+\{([^,\s]+),", bib))
            for cite_group in re.findall(r"\\cite[tp]?\{([^}]+)\}", tex):
                for key in cite_group.split(","):
                    self.assertIn(key.strip(), bib_keys, f"Undefined BibTeX key {key!r} in manuscript_rnaas.tex")

            # 2. .zenodo.json schema & zero AI attribution
            zenodo = json.loads((out_dir / ".zenodo.json").read_text(encoding="utf-8"))
            self.assertEqual(zenodo["upload_type"], "dataset")
            self.assertEqual(zenodo["license"], "CC-BY-4.0")
            self.assertTrue(zenodo["title"])
            self.assertTrue(zenodo["creators"])
            self.assertTrue(zenodo["keywords"])

            # 3. excluded_systems.json
            excl = json.loads((out_dir / "excluded_systems.json").read_text(encoding="utf-8"))
            self.assertEqual(excl["n_publishable"], 1)
            self.assertEqual(excl["n_excluded"], 2)

            # 4. Astropy round-trip on publishable ECSV & VOTable
            ecsv = Table.read(out_dir / "catalog_publishable.ecsv", format="ascii.ecsv")
            vot = parse_votable(out_dir / "catalog_publishable.vot").get_first_table().to_table()
            self.assertEqual(len(ecsv), 1)
            self.assertEqual(len(vot), 1)
            self.assertEqual(int(ecsv[0]["source_id"]), 4001)
            self.assertEqual(int(vot[0]["source_id"]), 4001)

            # 5. SHA256SUMS.txt matches every listed file byte-for-byte
            checksum_lines = [
                line.strip()
                for line in (out_dir / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertGreaterEqual(len(checksum_lines), 6)
            for line in checksum_lines:
                expected_hex, fname = line.split()
                actual_hex = hashlib.sha256((out_dir / fname).read_bytes()).hexdigest()
                self.assertEqual(actual_hex, expected_hex, f"SHA-256 mismatch for {fname}")

            # 6. Check author/software branding across generated submission bundle
            self.assertEqual(zenodo["creators"][0]["name"], "Oddur Sigurdsson")
            self.assertIn("stjarna", tex)


if __name__ == "__main__":
    unittest.main()
