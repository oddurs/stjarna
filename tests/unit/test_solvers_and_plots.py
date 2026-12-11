"""Fast unit tests for starnoodle.solvers, classification, tiering, CLI errors, and SVG plots."""

from __future__ import annotations

import unittest
import xml.etree.ElementTree as ET
from dataclasses import replace

import numpy as np
import pandas as pd

from starnoodle import (
    HuntCandidate,
    JointOrbitResult,
    OrbitResult,
    OrbitWithAccelResult,
    assign_tier,
    classify_companion,
    cli,
    companion_mass,
    fit_orbit,
    format_hunt_markdown,
    orbit,
    render_discovery_svg,
    solvers,
    vet_orbit,
)
from starnoodle.solvers import astrometry, kepler, loto, radial_velocity, sb1_seeded


def _dummy_orbit_result(**overrides) -> OrbitResult:
    defaults = {
        "period": 400.0,
        "period_error": 1.5,
        "eccentricity": 0.35,
        "eccentricity_error": 0.02,
        "t_periastron": 50.0,
        "t_periastron_error": 2.0,
        "semi_major_axis": 1.5,
        "semi_major_axis_error": 0.05,
        "inclination": 60.0,
        "inclination_error": 1.5,
        "arg_periastron": 110.0,
        "arg_periastron_error": 3.0,
        "pos_ascending_node": 75.0,
        "pos_ascending_node_error": 2.0,
        "parallax": 8.0,
        "parallax_error": 0.01,
        "pmra": -20.0,
        "pmra_error": 0.01,
        "pmdec": 15.0,
        "pmdec_error": 0.01,
        "mass_function": 0.0055,
        "mass_function_error": 0.0005,
        "jitter": 0.015,
        "rms_mas": 0.03,
        "single_star_rms_mas": 0.8,
        "n_transits": 80,
        "n_ccd_kept": 700,
        "n_ccd_total": 720,
        "tuwe_single": 15.0,
        "tuwe_orbit": 1.1,
        "dbic": 1200.0,
        "dbic_vs_single": 300.0,
        "dbic_vs_accel": 290.0,
        "dbic_vs_jerk": 280.0,
        "max_phase_gap": 0.1,
        "n_cycles": 4.5,
        "significance": 30.0,
        "alias_dbic": 150.0,
    }
    defaults.update(overrides)
    return OrbitResult(**defaults)


class TestSolversAndPlotsUnit(unittest.TestCase):
    def test_solvers_subpackage_import_parity(self):
        self.assertIs(orbit.companion_mass, kepler.companion_mass)
        self.assertIs(orbit.campbell, kepler.campbell)
        self.assertIs(orbit.fit_orbit, astrometry.fit_orbit)
        self.assertIs(orbit.fit_orbit_with_acceleration, astrometry.fit_orbit_with_acceleration)
        self.assertIs(orbit.screen_residual_orbit, astrometry.screen_residual_orbit)
        self.assertIs(orbit.fit_joint_orbit, radial_velocity.fit_joint_orbit)
        self.assertIs(orbit.fit_rv_orbit, radial_velocity.fit_rv_orbit)
        self.assertIs(orbit.fit_astrometry_for_sb1, sb1_seeded.fit_astrometry_for_sb1)
        self.assertIs(orbit.loto_stability, loto.loto_stability)
        self.assertIs(solvers.OrbitResult, orbit.OrbitResult)

    def test_companion_mass_algebraic_accuracy_across_regimes(self):
        cases = [
            (2.85e-6, 0.644),
            (1.0e-3, 1.0),
            (0.25, 1.0),
            (1.0, 1.0),
            (33.0, 0.8),
            (1e-9, 1.2),
        ]
        for f_m, m1 in cases:
            m2 = companion_mass(f_m, m1)
            self.assertIsInstance(m2, float)
            lhs = m2**3 / (m1 + m2) ** 2
            self.assertAlmostEqual(lhs / f_m, 1.0, places=12, msg=f"failed for f_m={f_m}, m1={m1}")
        self.assertAlmostEqual(companion_mass(0.25, 1.0), 1.0, places=12)

    def test_companion_mass_uncertainty_propagation_matches_finite_difference(self):
        f_m, f_m_err = 3.5, 0.12
        m1, m1_err = 0.9, 0.05
        m2, m2_err = companion_mass(f_m, m1, f_m_err=f_m_err, m1_err=m1_err)

        eps_f = 1e-6 * f_m
        eps_m = 1e-6 * m1
        dm2_dfm = (companion_mass(f_m + eps_f, m1) - companion_mass(f_m - eps_f, m1)) / (2.0 * eps_f)
        dm2_dm1 = (companion_mass(f_m, m1 + eps_m) - companion_mass(f_m, m1 - eps_m)) / (2.0 * eps_m)
        expected_err = float(np.hypot(dm2_dfm * f_m_err, dm2_dm1 * m1_err))
        self.assertAlmostEqual(m2_err, expected_err, places=10)

        m2_f, err_f = companion_mass(f_m, m1, f_m_err=f_m_err)
        m2_m, err_m = companion_mass(f_m, m1, m1_err=m1_err)
        self.assertAlmostEqual(m2_f, m2, places=12)
        self.assertAlmostEqual(m2_m, m2, places=12)
        self.assertAlmostEqual(err_f, abs(dm2_dfm) * f_m_err, places=10)
        self.assertAlmostEqual(err_m, abs(dm2_dm1) * m1_err, places=10)

    def test_companion_mass_edge_cases_and_validation(self):
        self.assertEqual(companion_mass(0.0, 1.0), 0.0)
        self.assertEqual(companion_mass(0.0, 0.0), 0.0)
        self.assertEqual(companion_mass(0.0, 0.0, f_m_err=0.1), (0.0, 0.1))
        self.assertEqual(companion_mass(0.0, 1.0, f_m_err=0.0), (0.0, 0.0))
        m2_zero, err_inf = companion_mass(0.0, 1.0, f_m_err=0.1)
        self.assertEqual(m2_zero, 0.0)
        self.assertTrue(np.isinf(err_inf))

        m2, err = companion_mass(5.0, 0.0, f_m_err=0.3, m1_err=0.4)
        self.assertAlmostEqual(m2, 5.0, places=12)
        self.assertAlmostEqual(err, float(np.hypot(0.3, 0.8)), places=12)

        for bad_kwargs in [
            {"f_m": -1.0, "m1": 1.0},
            {"f_m": 1.0, "m1": -0.1},
            {"f_m": 1.0, "m1": 1.0, "f_m_err": -0.1},
            {"f_m": 1.0, "m1": 1.0, "m1_err": -0.1},
        ]:
            with self.assertRaises(ValueError):
                companion_mass(**bad_kwargs)

    def test_classify_companion_assign_tier_and_vet_edge_cases(self):
        self.assertEqual(classify_companion(1.0, 0.005, 1e-6), "exoplanet_candidate")
        self.assertEqual(classify_companion(1.0, 0.04, 1e-4), "brown_dwarf_candidate")
        self.assertEqual(classify_companion(0.9, 8.5, 6.0, ipd_harmonic=0.02), "dark_companion")
        self.assertEqual(classify_companion(0.9, 8.5, 6.0, ipd_harmonic=0.45), "stellar_or_wd_binary")
        self.assertEqual(classify_companion(1.2, 0.65, 0.08, ipd_harmonic=0.03), "stellar_or_wd_binary")
        self.assertEqual(classify_companion(None, None, 1e-6), "exoplanet_candidate")
        self.assertEqual(classify_companion(None, None, 1e-4), "brown_dwarf_candidate")
        self.assertEqual(classify_companion(None, None, 5.0), "dark_companion")
        self.assertEqual(classify_companion(None, None, 0.05), "stellar_or_wd_binary")

        res = _dummy_orbit_result()
        self.assertEqual(assign_tier(res, passed=True, loto_max_sigma=0.5), "GOLD")
        self.assertEqual(assign_tier(res, passed=False), "REJECTED")
        self.assertEqual(assign_tier(res, passed=True, ipd_harmonic=0.40), "PROVISIONAL")
        self.assertEqual(assign_tier(res, passed=True, loto_max_sigma=3.0), "PROVISIONAL")
        self.assertEqual(assign_tier(replace(res, alias_dbic=5.0), passed=True, loto_max_sigma=0.5), "PROVISIONAL")
        self.assertEqual(assign_tier(replace(res, significance=7.0), passed=True, loto_max_sigma=0.5), "VERIFIED")

        j_bad = JointOrbitResult(
            **res.to_dict(),
            gamma_kms=-20.0,
            gamma_kms_error=0.5,
            rv_jitter_kms=1.0,
            rv_rms_kms=2.0,
            n_rv=20,
            semi_amplitude_kms=25.0,
            rv_dbic_vs_const=-15.0,
        )
        ok, reasons = vet_orbit(j_bad)
        self.assertFalse(ok)
        self.assertTrue(any("rv_dbic" in r for r in reasons))

        rejected_cand = HuntCandidate(
            source_id=999,
            path="/tmp/999.epoch_astrometry.csv",
            passed=False,
            reasons=("fit_failed",),
            result=None,
            error="too few transits",
        )
        md_rej = format_hunt_markdown([rejected_cand])
        self.assertIn("## Rejected Candidates", md_rej)
        self.assertIn("fit_failed: too few transits", md_rej)

    def test_too_few_transits_and_cli_unknown_target_raise(self):
        df = pd.DataFrame(
            {
                "t": np.linspace(-1.0, 1.0, 12),
                "theta": np.zeros(12),
                "f_al": np.zeros(12),
                "w": np.zeros(12),
                "err": np.full(12, 0.08),
                "transit_id": np.arange(12),
            }
        )
        with self.assertRaises(ValueError):
            fit_orbit(df)
        with self.assertRaises(ValueError):
            cli.main(["not-a-real-target", "--no-tap"])

    def test_render_discovery_svg_xml_for_12p_joint_and_triple(self):
        rng = np.random.default_rng(77)
        n = 30
        df = pd.DataFrame(
            {
                "t": np.sort(rng.uniform(-2.0, 2.0, n)),
                "theta": rng.uniform(-np.pi, np.pi, n),
                "f_al": rng.uniform(-0.8, 0.8, n),
                "w": rng.normal(0.0, 1.0, n),
                "err": np.full(n, 0.08),
                "transit_id": np.arange(n),
            }
        )
        df_rv = pd.DataFrame(
            {
                "t": np.sort(rng.uniform(-2.0, 2.0, 12)),
                "rv": rng.normal(-20.0, 10.0, 12),
                "rv_err": np.full(12, 1.5),
                "transit_id": np.arange(12),
            }
        )

        res12 = _dummy_orbit_result()
        svg12 = render_discovery_svg(df, res12, source_id=1001)
        self.assertEqual(ET.fromstring(svg12).attrib["width"], "772")
        ellipse = ET.fromstring(svg12).find("{*}polyline")
        self.assertIsNotNone(ellipse)
        ra_pixels = [float(point.split(",")[0]) for point in ellipse.attrib["points"].split()]
        self.assertGreater(max(ra_pixels) - min(ra_pixels), 1.0)

        res_j = JointOrbitResult(
            **res12.to_dict(),
            gamma_kms=-20.0,
            gamma_kms_error=0.5,
            rv_jitter_kms=1.0,
            rv_rms_kms=2.0,
            n_rv=12,
            semi_amplitude_kms=25.0,
            rv_dbic_vs_const=42.0,
        )
        svg_j = render_discovery_svg(df, res_j, source_id=1002, df_rv=df_rv)
        self.assertEqual(ET.fromstring(svg_j).attrib["width"], "1150")
        self.assertIn("K1=", svg_j)

        res14 = OrbitWithAccelResult(
            **res12.to_dict(),
            accel_ra=0.30,
            accel_ra_error=0.02,
            accel_dec=-0.20,
            accel_dec_error=0.02,
            accel_mag=0.36,
            dbic_vs_orbit12=120.0,
        )
        svg14 = render_discovery_svg(df, res14, source_id=1003)
        self.assertEqual(ET.fromstring(svg14).attrib["width"], "772")


if __name__ == "__main__":
    unittest.main()
