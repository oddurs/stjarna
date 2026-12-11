"""Unit tests for the 7-pillar verification engine (starnoodle/verify.py) and verify_catalogs.py."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from starnoodle import gaia
from starnoodle.solvers.astrometry import OrbitResult, fit_orbit, transit_normal_points
from starnoodle.sources import verify_catalogs
from starnoodle.verify import (
    VerificationReport,
    check_dark_companion_exclusion,
    check_loto_and_posterior,
    check_neighbor_and_nss,
    check_scan_law_alias,
    run_adversarial_stress_test,
    verify_discovery,
)


def _dummy_result(**overrides) -> OrbitResult:
    base = {
        "period": 32.145,
        "period_error": 0.004,
        "eccentricity": 0.024,
        "eccentricity_error": 0.02,
        "t_periastron": 7.3,
        "t_periastron_error": 0.5,
        "semi_major_axis": 0.496,
        "semi_major_axis_error": 0.006,
        "inclination": 93.1,
        "inclination_error": 1.0,
        "arg_periastron": 40.0,
        "arg_periastron_error": 5.0,
        "pos_ascending_node": 110.0,
        "pos_ascending_node_error": 1.0,
        "parallax": 3.37,
        "parallax_error": 0.012,
        "pmra": -10.0,
        "pmra_error": 0.01,
        "pmdec": 5.0,
        "pmdec_error": 0.01,
        "mass_function": 0.412,
        "mass_function_error": 0.015,
        "jitter": 0.01,
        "rms_mas": 0.03,
        "single_star_rms_mas": 0.4,
        "n_transits": 150,
        "n_ccd_kept": 1300,
        "n_ccd_total": 1350,
        "tuwe_single": 9.6,
        "tuwe_orbit": 1.28,
        "dbic": 1500.0,
        "dbic_vs_single": 500.0,
        "dbic_vs_accel": 498.0,
        "dbic_vs_jerk": 497.0,
        "max_phase_gap": 0.05,
        "n_cycles": 60.0,
        "significance": 88.0,
        "alias_dbic": 437.0,
    }
    base.update(overrides)
    return OrbitResult(**base)


_HAS_LOCAL_RAW = Path("data/raw/1457486023639239296.epoch_astrometry.csv").is_file()


class TestVerificationEngine(unittest.TestCase):
    def test_pillar1_scan_law_alias_pass_warn_fail_and_sb1_override(self):
        self.assertEqual(check_scan_law_alias(63.02, 0.08).status, "FAIL")
        self.assertEqual(check_scan_law_alias(63.02, 0.08, sb1_period=63.0).status, "WARN")
        self.assertEqual(check_scan_law_alias(365.0, 0.10).status, "WARN")
        self.assertEqual(check_scan_law_alias(215.0, 0.70).status, "FAIL")
        self.assertEqual(check_scan_law_alias(215.12, 0.08).status, "PASS")

    def test_pillar5_dark_companion_exclusion_and_luminous_binary(self):
        res = _dummy_result()
        chk_dark, excl_dark = check_dark_companion_exclusion(res, m1=1.16, m2_dyn=1.376, dilution_ratio=1.006)
        self.assertEqual(chk_dark.status, "PASS")
        self.assertIsNotNone(excl_dark)
        self.assertTrue(excl_dark["is_dark_compact"])
        self.assertGreater(excl_dark["dark_sigma_single"], 50.0)
        self.assertGreater(excl_dark["dark_sigma_binary"], 30.0)

        chk_lum, excl_lum = check_dark_companion_exclusion(res, m1=1.03, m2_dyn=1.23, dilution_ratio=0.45)
        self.assertEqual(chk_lum.status, "PASS")
        self.assertFalse(excl_lum["is_dark_compact"])

        # Dilution ratio below 0.85 indicates significant secondary light even at high formal sigma
        chk_mid, excl_mid = check_dark_companion_exclusion(res, m1=1.16, m2_dyn=1.376, dilution_ratio=0.70)
        self.assertEqual(chk_mid.status, "PASS")
        self.assertFalse(excl_mid["is_dark_compact"])

    def test_pillar6_neighbor_blend_risk_and_nss_catalog_mocked(self):
        # Close bright neighbor -> HIGH -> FAIL
        c_hi, _, _ = check_neighbor_and_nss(
            neighbor_data={
                "n_neighbors": 1,
                "nearest_sep_arcsec": 1.4,
                "nearest_delta_g": 2.0,
                "neighbors": [{"sep_arcsec": 1.4, "delta_g": 2.0}],
            },
            nss_data={"publication_status": "UNMODELED"},
        )
        self.assertEqual(c_hi.status, "FAIL")

        # Very close faint neighbor (< 1") -> HIGH -> FAIL
        self.assertEqual(verify_catalogs.classify_blend_risk([{"sep_arcsec": 0.8, "delta_g": 8.0}]), "HIGH")

        # Moderate neighbor (3.35", brighter dG=-1.62) -> WARN
        c_mod, _, _ = check_neighbor_and_nss(
            neighbor_data={
                "n_neighbors": 1,
                "nearest_sep_arcsec": 3.35,
                "nearest_delta_g": -1.62,
                "neighbors": [{"sep_arcsec": 3.35, "delta_g": -1.62}],
            },
            nss_data={"publication_status": "UNMODELED"},
        )
        self.assertEqual(c_mod.status, "WARN")

        # Distant faint neighbor (2.16", +10.07 mag) -> LOW -> PASS
        c_low, _, _ = check_neighbor_and_nss(
            neighbor_data={
                "n_neighbors": 1,
                "nearest_sep_arcsec": 2.16,
                "nearest_delta_g": 10.07,
                "neighbors": [{"sep_arcsec": 2.16, "delta_g": 10.07}],
            },
            nss_data={"publication_status": "SB1_UPGRADED"},
        )
        self.assertEqual(c_low.status, "PASS")

        # VIM_FLAGGED escalates PASS to WARN
        c_vim, _, _ = check_neighbor_and_nss(
            neighbor_data={"blend_risk": "NONE", "n_neighbors": 0, "neighbors": []},
            nss_data={"publication_status": "VIM_FLAGGED"},
        )
        self.assertEqual(c_vim.status, "WARN")

        # Mocked fetch_full_nss_status
        def fake_tap(adql, **_kwargs):
            if "nss_two_body_orbit" in adql:
                return pd.DataFrame({"source_id": [10], "solution_type": ["SB1"]})
            return pd.DataFrame(columns=["source_id"])

        with mock.patch("starnoodle.gaia.tap_query", side_effect=fake_tap):
            nss_map = verify_catalogs.fetch_full_nss_status([10, 20])
        self.assertEqual(nss_map[10]["publication_status"], "SB1_UPGRADED")
        self.assertEqual(nss_map[20]["publication_status"], "UNMODELED")

    def test_pillar7_loto_and_posterior(self):
        self.assertEqual(check_loto_and_posterior(0.5, 150.0, ess=200.0).status, "PASS")
        self.assertEqual(check_loto_and_posterior(1.8, 150.0, ess=200.0).status, "WARN")
        self.assertEqual(check_loto_and_posterior(0.5, 150.0, ess=35.0).status, "WARN")
        self.assertEqual(check_loto_and_posterior(2.8, 150.0, ess=200.0).status, "FAIL")
        self.assertEqual(check_loto_and_posterior(0.5, 5.0, ess=200.0).status, "FAIL")
        self.assertEqual(check_loto_and_posterior(0.5, 150.0, ess=15.0).status, "FAIL")

    @unittest.skipUnless(_HAS_LOCAL_RAW, "requires local Gaia DR4 data/raw cache")
    def test_clean_gaia4_orbit_passes_all_7_pillars(self):
        df_g4 = gaia.load_epoch_astrometry(1457486023639239296)
        res_g4 = fit_orbit(df_g4, max_period=2500.0)
        rep = verify_discovery(
            df_g4,
            res_g4,
            ipd_harmonic=0.02,
            loto_max_sigma=0.71,
            alias_dbic=res_g4.alias_dbic,
            ess=2500.0,
            neighbor_data={"blend_risk": "NONE", "n_neighbors": 0, "neighbors": []},
            nss_data={"publication_status": "PUBLISHED_ASTRO"},
        )
        self.assertIsInstance(rep, VerificationReport)
        self.assertEqual(rep.overall_status, "PASS")
        self.assertEqual(rep.n_pass, 7)
        self.assertEqual(rep.n_fail, 0)

    @unittest.skipUnless(_HAS_LOCAL_RAW, "requires local Gaia DR4 data/raw cache")
    def test_adversarial_false_positives_all_fail(self):
        df_g4 = gaia.load_epoch_astrometry(1457486023639239296)
        dt_template = transit_normal_points(df_g4, clip_sigma=3.0)
        stress = run_adversarial_stress_test(dt_template, seed=202607)
        self.assertEqual(stress["n_adversarial"], 4)
        self.assertEqual(stress["n_rejected"], 4)
        self.assertEqual(stress["fp_pass_rate"], 0.0)
        by_name = {c["name"]: c for c in stress["cases"]}
        self.assertIn("scan_angle_psf", by_name["cos2psi_psf_blend"]["failed_pillars"])
        self.assertIn("scan_law_alias", by_name["precession_63d_alias"]["failed_pillars"])
        self.assertIn("oos_cv", by_name["single_epoch_glitch"]["failed_pillars"])
        self.assertIn("residual_diagnostics", by_name["unmodeled_secular_drift"]["failed_pillars"])


if __name__ == "__main__":
    unittest.main()
