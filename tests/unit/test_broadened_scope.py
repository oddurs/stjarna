"""Unit tests for broadened discovery niches, WD/M-dwarf host-mass relations, and companion classifications."""

from __future__ import annotations

import unittest
from unittest import mock

import pandas as pd

from starnoodle.hunt import classify_companion, estimate_host_mass, is_mdwarf, is_white_dwarf
from starnoodle.sources import gaia_tap


class TestBroadenedDiscoveryScope(unittest.TestCase):
    def test_new_niche_registry_queries_mocked(self):
        cases = [
            (
                "hunt_wd_companion",
                "bp_rp <",
                {
                    "source_id": 1001,
                    "ra": 150.0,
                    "dec": -20.0,
                    "parallax": 25.0,
                    "phot_g_mean_mag": 15.0,
                    "bp_rp": 0.3,
                    "ruwe": 2.2,
                    "astrometric_excess_noise": 0.3,
                    "ipd_gof_harmonic_amplitude": 0.02,
                    "ipd_frac_multi_peak": 0,
                },
            ),
            (
                "hunt_mdwarf_planet",
                "bp_rp",
                {
                    "source_id": 1002,
                    "ra": 150.0,
                    "dec": -20.0,
                    "parallax": 60.0,
                    "phot_g_mean_mag": 12.5,
                    "bp_rp": 2.8,
                    "ruwe": 1.8,
                    "astrometric_excess_noise": 0.2,
                    "ipd_gof_harmonic_amplitude": 0.02,
                    "ipd_frac_multi_peak": 0,
                },
            ),
            (
                "hunt_metal_poor_giant",
                "mh_gspphot",
                {
                    "source_id": 1003,
                    "ra": 150.0,
                    "dec": -20.0,
                    "parallax": 1.5,
                    "phot_g_mean_mag": 11.0,
                    "bp_rp": 1.1,
                    "ruwe": 2.5,
                    "astrometric_excess_noise": 0.4,
                    "ipd_gof_harmonic_amplitude": 0.02,
                    "ipd_frac_multi_peak": 0,
                    "mh_gspphot": -1.6,
                    "logg_gspphot": 2.1,
                },
            ),
            (
                "hunt_unmodeled_rv_astro",
                "rv_renormalised_gof",
                {
                    "source_id": 1004,
                    "ra": 150.0,
                    "dec": -20.0,
                    "parallax": 5.0,
                    "phot_g_mean_mag": 9.5,
                    "bp_rp": 0.8,
                    "ruwe": 3.5,
                    "astrometric_excess_noise": 0.5,
                    "ipd_gof_harmonic_amplitude": 0.02,
                    "ipd_frac_multi_peak": 0,
                    "rv_renormalised_gof": 25.0,
                    "rv_nb_transits": 18,
                },
            ),
        ]
        for key, expected_token, row in cases:
            captured_adql: list[str] = []

            def fake_tap(adql: str, _row=row, _cap=captured_adql, **_kwargs) -> pd.DataFrame:
                _cap.append(adql)
                return pd.DataFrame([_row])

            with (
                mock.patch("starnoodle.sources.gaia_tap.tap_query", side_effect=fake_tap),
                mock.patch(
                    "starnoodle.sources.gaia_tap.verify_unmodeled_batch",
                    return_value={row["source_id"]: {"in_nss_two_body": False, "unmodeled": True}},
                ),
            ):
                self.assertIn(key, gaia_tap.NICHE_REGISTRY)
                fn = gaia_tap.NICHE_REGISTRY[key]
                df = fn(limit=5)
                self.assertIsInstance(df, pd.DataFrame)
                self.assertEqual(len(df), 1, f"{key} returned empty DataFrame")
                self.assertIn(expected_token, " ".join(captured_adql))

    def test_estimate_host_mass_wd_mdwarf_halo_giant_and_fgk(self):
        # 1. White dwarf: G=14.5, plx=20.0 -> M_G=11.0, bp_rp=0.2; overrides biased mass_flame
        self.assertTrue(is_white_dwarf(11.0, 0.2))
        self.assertFalse(is_mdwarf(11.0, 0.2))
        m1, m1_err, src = estimate_host_mass(phot_g_mean_mag=14.5, parallax=20.0, bp_rp=0.2, mass_flame=1.15)
        self.assertAlmostEqual(m1, 0.60, places=3)
        self.assertAlmostEqual(m1_err, 0.10, places=3)
        self.assertEqual(src, "empirical_wd")

        # Hot subdwarf guard: M_G=8.0, bp_rp=-0.3 is NOT a white dwarf
        self.assertFalse(is_white_dwarf(8.0, -0.3))

        # 2. M dwarf: G=10.5, plx=200.0 -> M_G=12.0, bp_rp=2.8 -> ~0.219 M_sun
        self.assertTrue(is_mdwarf(12.0, 2.8))
        self.assertFalse(is_white_dwarf(12.0, 2.8))
        m1_md, m1_md_err, src_md = estimate_host_mass(phot_g_mean_mag=10.5, parallax=200.0, bp_rp=2.8)
        self.assertAlmostEqual(m1_md, 0.219, delta=0.015)
        self.assertAlmostEqual(m1_md_err, 0.08 * m1_md, delta=0.002)
        self.assertEqual(src_md, "empirical_mdwarf")

        # Monotonicity across M_G = 8.6 .. 16.5
        masses = []
        for mg in (8.6, 10.0, 12.0, 14.0, 15.5, 16.5):
            # plx=100 mas => M_G == G
            val, _, s = estimate_host_mass(phot_g_mean_mag=mg, parallax=100.0, bp_rp=2.8)
            self.assertEqual(s, "empirical_mdwarf")
            masses.append(val)
        self.assertEqual(masses, sorted(masses, reverse=True))
        self.assertGreater(masses[0], 0.50)
        self.assertLess(masses[-1], 0.10)

        # Valid M-dwarf mass_flame in [0.08, 0.70] is respected
        m1_mf, _, src_mf = estimate_host_mass(phot_g_mean_mag=12.0, parallax=100.0, bp_rp=2.8, mass_flame=0.25)
        self.assertAlmostEqual(m1_mf, 0.25, places=4)
        self.assertEqual(src_mf, "mass_flame")

        # 3. Metal-poor halo giant fallback when ap_xp masses missing
        m1_hg, m1_hg_err, src_hg = estimate_host_mass(
            phot_g_mean_mag=11.0, parallax=1.0, bp_rp=1.1, mh_gspphot=-1.8, logg_gspphot=2.2
        )
        self.assertAlmostEqual(m1_hg, 0.85, places=3)
        self.assertAlmostEqual(m1_hg_err, 0.15, places=3)
        self.assertEqual(src_hg, "empirical_halo_giant")

        # 4. General FGK star uses mass_flame / mass_gspphot
        m1_fgk, _, src_fgk = estimate_host_mass(phot_g_mean_mag=9.5, parallax=10.0, bp_rp=0.7, mass_flame=1.08)
        self.assertAlmostEqual(m1_fgk, 1.08, places=4)
        self.assertEqual(src_fgk, "mass_flame")

    def test_broadened_companion_classifications_and_priorities(self):
        # White-dwarf host regimes
        self.assertEqual(
            classify_companion(0.60, 0.55, 0.12, ipd_harmonic=0.02, is_wd_host=True),
            "double_degenerate_wd_candidate",
        )
        self.assertEqual(
            classify_companion(0.60, 0.03, 1e-4, ipd_harmonic=0.02, is_wd_host=True),
            "wd_substellar_candidate",
        )
        self.assertEqual(
            classify_companion(0.60, 0.11, 0.005, ipd_harmonic=0.02, is_wd_host=True),
            "stellar_or_wd_binary",
        )

        # Non-WD substellar regimes
        self.assertEqual(classify_companion(0.22, 0.005, 1e-6, ipd_harmonic=0.01), "exoplanet_candidate")
        self.assertEqual(classify_companion(0.22, 0.04, 1e-4, ipd_harmonic=0.01), "brown_dwarf_candidate")

        # Priority ordering: confirmed dark_compact_candidate > WD host > substellar > hierarchical_triple
        self.assertEqual(
            classify_companion(1.07, 1.67, 0.38, ipd_harmonic=0.02, is_dark_compact=True, is_hierarchical_triple=True),
            "dark_compact_candidate",
        )
        self.assertEqual(
            classify_companion(1.0, 0.5, 0.05, ipd_harmonic=0.02, is_hierarchical_triple=True),
            "hierarchical_triple",
        )


if __name__ == "__main__":
    unittest.main()
