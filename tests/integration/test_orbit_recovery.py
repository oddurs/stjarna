"""Integration tests for synthetic orbit recovery, vetting nulls, joint RV, pure RV, SB1, and 2-orbit screens."""

from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout

import numpy as np
import pandas as pd

from starnoodle import (
    JointOrbitResult,
    OrbitResult,
    OrbitWithAccelResult,
    RVOrbitResult,
    SB1AstrometryResult,
    VettingCriteria,
    acceleration_columns,
    astrometric_mass_function,
    cli,
    fit_astrometry_for_sb1,
    fit_joint_orbit,
    fit_orbit,
    fit_orbit_with_acceleration,
    fit_rv_orbit,
    gaia,
    jerk_columns,
    radial_velocity_model,
    rv_grid_search,
    screen_residual_orbit,
    thiele_innes,
    vet_orbit,
)
from starnoodle.orbit import DAYS_PER_YEAR, circ_diff, design, single_star_columns
from tests.integration.helpers import make_synthetic_dataset


class TestSyntheticOrbitRecovery(unittest.TestCase):
    def _assert_elements_recovered(
        self,
        res: OrbitResult,
        true: dict[str, float],
        *,
        sigma_limit: float = 4.5,
        skip_keys: set[str] | None = None,
    ) -> None:
        skip = skip_keys or set()
        wrap = {"arg_periastron": 360.0, "pos_ascending_node": 180.0, "t_periastron": true["period"]}
        node_diff = circ_diff(res.pos_ascending_node, true["pos_ascending_node"], 360.0)
        omega_val = (res.arg_periastron + 180.0) % 360.0 if abs(node_diff) > 90.0 else res.arg_periastron
        for key, ref in true.items():
            if key in skip:
                continue
            val, err = res.element(key)
            cmp_val = omega_val if key == "arg_periastron" else val
            diff = circ_diff(cmp_val, ref, wrap[key]) if key in wrap else cmp_val - ref
            self.assertTrue(np.isfinite(val) and np.isfinite(err) and err > 0.0, f"{key}: bad {val}+-{err}")
            self.assertLess(
                abs(diff) / err,
                sigma_limit,
                f"{key}: got {val:.4f}+-{err:.4f}, expected {ref:.4f} (pull={diff / err:.2f})",
            )
        fm_true = astrometric_mass_function(true["semi_major_axis"], true["parallax"], true["period"])
        self.assertLess(abs(res.mass_function - fm_true) / res.mass_function_error, sigma_limit)

    def test_near_circular_orbit(self):
        true = {
            "period": 310.0,
            "eccentricity": 0.02,
            "t_periastron": 85.0,
            "semi_major_axis": 2.2,
            "inclination": 52.0,
            "arg_periastron": 110.0,
            "pos_ascending_node": 73.0,
            "parallax": 6.5,
            "pmra": -18.0,
            "pmdec": 9.5,
        }
        df = make_synthetic_dataset(seed=101, true=true, n_transits=85)
        res = fit_orbit(df, max_period=1200.0)
        self.assertIsInstance(res, OrbitResult)
        self.assertLess(abs(res.eccentricity - true["eccentricity"]), 0.03)
        self._assert_elements_recovered(res, true, skip_keys={"t_periastron", "arg_periastron"})
        self.assertGreater(res.significance, 100.0)
        self.assertGreater(res.dbic, 1000.0)
        self.assertLess(res.tuwe_orbit, res.tuwe_single)

    def test_high_eccentricity_orbit(self):
        true = {
            "period": 640.0,
            "eccentricity": 0.92,
            "t_periastron": 140.0,
            "semi_major_axis": 5.5,
            "inclination": 68.0,
            "arg_periastron": 235.0,
            "pos_ascending_node": 112.0,
            "parallax": 4.2,
            "pmra": 11.0,
            "pmdec": -27.0,
        }
        df = make_synthetic_dataset(seed=202, true=true, n_transits=95)
        res = fit_orbit(df, max_period=2000.0)
        self._assert_elements_recovered(res, true)
        self.assertAlmostEqual(res.eccentricity, 0.92, delta=0.02)

    def test_short_period_orbit(self):
        true = {
            "period": 45.3,
            "eccentricity": 0.25,
            "t_periastron": 12.4,
            "semi_major_axis": 1.6,
            "inclination": 48.0,
            "arg_periastron": 75.0,
            "pos_ascending_node": 130.0,
            "parallax": 9.0,
            "pmra": -40.0,
            "pmdec": 22.0,
        }
        df = make_synthetic_dataset(seed=303, true=true, n_transits=90)
        res = fit_orbit(df, max_period=1500.0)
        self._assert_elements_recovered(res, true)
        self.assertAlmostEqual(res.period, 45.3, delta=0.05)

    def test_very_short_period_orbit(self):
        true = {
            "period": 21.7,
            "eccentricity": 0.08,
            "t_periastron": 5.2,
            "semi_major_axis": 1.4,
            "inclination": 58.0,
            "arg_periastron": 195.0,
            "pos_ascending_node": 42.0,
            "parallax": 7.5,
            "pmra": 15.0,
            "pmdec": -12.0,
        }
        df = make_synthetic_dataset(seed=304, true=true, n_transits=95)
        res = fit_orbit(df, max_period=500.0, min_period=10.0)
        self._assert_elements_recovered(res, true)

    def test_long_period_exceeding_1p5x_baseline(self):
        true = {
            "period": 3200.0,
            "eccentricity": 0.55,
            "t_periastron": 400.0,
            "semi_major_axis": 18.0,
            "inclination": 115.0,
            "arg_periastron": 90.0,
            "pos_ascending_node": 60.0,
            "parallax": 2.5,
            "pmra": -20.0,
            "pmdec": -10.0,
        }
        df = make_synthetic_dataset(seed=404, true=true, n_transits=80, baseline_years=5.0)
        res = fit_orbit(df)
        self._assert_elements_recovered(res, true)
        self.assertAlmostEqual(res.period, 3200.0, delta=80.0)

    def test_ccd_glitches_and_outlier_transits(self):
        true = {
            "period": 480.0,
            "eccentricity": 0.40,
            "t_periastron": 210.0,
            "semi_major_axis": 2.8,
            "inclination": 72.0,
            "arg_periastron": 155.0,
            "pos_ascending_node": 95.0,
            "parallax": 10.0,
            "pmra": -25.0,
            "pmdec": 16.0,
        }
        df = make_synthetic_dataset(
            seed=505,
            true=true,
            n_transits=85,
            transit_jitter_mas=0.02,
            ccd_glitches=12,
            bad_transits=2,
        )
        res = fit_orbit(df, max_period=1500.0, clip_sigma=3.0, transit_clip_sigma=3.0)
        self._assert_elements_recovered(res, true)
        self.assertLess(res.n_ccd_kept, res.n_ccd_total)
        self.assertLess(res.n_transits, 85)
        self.assertLess(res.jitter, 0.05)

    def test_node_near_0_180_branch_cut(self):
        for node_true in (0.15, 179.85):
            true = {
                "period": 390.0,
                "eccentricity": 0.45,
                "t_periastron": 130.0,
                "semi_major_axis": 2.5,
                "inclination": 60.0,
                "arg_periastron": 210.0,
                "pos_ascending_node": node_true,
                "parallax": 8.0,
                "pmra": 12.0,
                "pmdec": -19.0,
            }
            df = make_synthetic_dataset(seed=606 if node_true < 1.0 else 607, true=true, n_transits=80)
            res = fit_orbit(df, max_period=1500.0)
            self._assert_elements_recovered(res, true)
            self.assertGreaterEqual(res.pos_ascending_node, 0.0)
            self.assertLess(res.pos_ascending_node, 180.0)
            self.assertLess(res.pos_ascending_node_error, 2.0)
            self.assertLess(res.arg_periastron_error, 3.0)


class TestVettingNullsAndMultiOrbit(unittest.TestCase):
    def _make_cadence(self, seed: int, n_transits: int = 80, baseline_years: float = 5.0) -> pd.DataFrame:
        rng = np.random.default_rng(seed)
        half = baseline_years / 2.0
        t_tr = np.sort(rng.uniform(-half, half, n_transits))
        theta_tr = rng.uniform(-np.pi, np.pi, n_transits)
        f_al_tr = rng.uniform(-0.85, 0.85, n_transits)
        rows = []
        for idx in range(n_transits):
            for ccd in range(9):
                t = t_tr[idx] + ccd * (4.86 / (86400.0 * DAYS_PER_YEAR))
                rows.append((t, theta_tr[idx], f_al_tr[idx], 0.0, 0.08, idx))
        return pd.DataFrame(rows, columns=["t", "theta", "f_al", "w", "err", "transit_id"])

    def test_pure_noise_and_high_jitter_rejected(self):
        rng = np.random.default_rng(801)
        df = self._make_cadence(801)
        base = single_star_columns(df)
        c5 = np.array([0.2, -0.1, 8.0, -25.0, 14.0])
        tr_jit = rng.normal(0.0, 0.30, 80)
        df["w"] = base @ c5 + rng.normal(0.0, df.err.values) + tr_jit[df["transit_id"].values]

        res = fit_orbit(df, max_period=1500.0)
        passed, reasons = vet_orbit(res)
        self.assertFalse(passed)
        self.assertLess(res.dbic_vs_single, 25.0)
        self.assertTrue(any("dbic_vs_single" in r for r in reasons))

    def test_pure_acceleration_rejected(self):
        rng = np.random.default_rng(802)
        df = self._make_cadence(802)
        acc_mat = acceleration_columns(df)
        c7 = np.array([0.2, -0.1, 8.0, -25.0, 14.0, 1.4, -0.9])
        df["w"] = acc_mat @ c7 + rng.normal(0.0, df.err.values)

        res = fit_orbit(df, max_period=3000.0)
        passed, reasons = vet_orbit(res)
        self.assertFalse(passed)
        self.assertGreater(res.dbic_vs_single, 25.0)
        self.assertLess(res.dbic_vs_accel, 20.0)
        self.assertTrue(any("dbic_vs_accel" in r for r in reasons))

    def test_pure_jerk_rejected(self):
        rng = np.random.default_rng(803)
        df = self._make_cadence(803)
        jerk_mat = jerk_columns(df)
        c9 = np.array([0.2, -0.1, 8.0, -25.0, 14.0, 1.2, -0.8, 1.5, -1.1])
        df["w"] = jerk_mat @ c9 + rng.normal(0.0, df.err.values)

        res = fit_orbit(df, max_period=3000.0)
        passed, reasons = vet_orbit(res)
        self.assertFalse(passed)
        self.assertGreater(res.dbic_vs_accel, 20.0)
        self.assertLess(res.dbic_vs_jerk, 20.0)
        self.assertTrue(any("dbic_vs_jerk" in r for r in reasons))

    def test_true_orbit_passes_vetting(self):
        true = {
            "period": 410.0,
            "eccentricity": 0.42,
            "t_periastron": 120.0,
            "semi_major_axis": 2.2,
            "inclination": 65.0,
            "arg_periastron": 135.0,
            "pos_ascending_node": 50.0,
            "parallax": 7.0,
            "pmra": -15.0,
            "pmdec": 20.0,
        }
        df = make_synthetic_dataset(seed=804, true=true, n_transits=80)
        res = fit_orbit(df, max_period=1500.0)
        passed, reasons = vet_orbit(res, VettingCriteria())
        self.assertTrue(passed, f"unexpected rejection: {reasons}")
        self.assertEqual(reasons, ())
        self.assertGreater(res.dbic_vs_single, 100.0)
        self.assertGreater(res.dbic_vs_accel, 100.0)
        self.assertGreater(res.dbic_vs_jerk, 100.0)
        self.assertGreater(res.n_cycles, 3.0)
        self.assertLess(res.max_phase_gap, 0.3)

    def test_orbit_with_acceleration_recovers_triple_and_not_clean_binary(self):
        true = {
            "period": 380.0,
            "eccentricity": 0.25,
            "t_periastron": 90.0,
            "semi_major_axis": 1.2,
            "inclination": 58.0,
            "arg_periastron": 115.0,
            "pos_ascending_node": 65.0,
            "parallax": 6.0,
            "pmra": -18.0,
            "pmdec": 12.0,
        }
        df = make_synthetic_dataset(seed=881, true=true, n_transits=85)
        acc_ra_true, acc_dec_true = 0.45, -0.35
        t = df["t"].values
        df["w"] = df["w"].values + 0.5 * (t**2) * (
            acc_ra_true * np.sin(df["theta"].values) + acc_dec_true * np.cos(df["theta"].values)
        )

        orb14 = fit_orbit_with_acceleration(df)
        self.assertIsInstance(orb14, OrbitWithAccelResult)
        self.assertAlmostEqual(orb14.period, true["period"], delta=5.0)
        self.assertAlmostEqual(orb14.accel_ra, acc_ra_true, delta=0.05)
        self.assertAlmostEqual(orb14.accel_dec, acc_dec_true, delta=0.05)
        self.assertGreater(orb14.dbic_vs_orbit12, 50.0)
        ok, reasons = vet_orbit(orb14)
        self.assertTrue(ok, f"expected 14p triple to pass vetting, got {reasons}")

        df_g4 = gaia.load_epoch_astrometry(1457486023639239296)
        orb14_g4 = fit_orbit_with_acceleration(df_g4)
        self.assertLess(orb14_g4.dbic_vs_orbit12, 0.0)

    def test_screen_residual_orbit_two_orbit_vs_single_orbit(self):
        true1 = {
            "period": 620.0,
            "eccentricity": 0.25,
            "t_periastron": 120.0,
            "semi_major_axis": 1.2,
            "inclination": 55.0,
            "arg_periastron": 90.0,
            "pos_ascending_node": 40.0,
            "parallax": 8.0,
            "pmra": -20.0,
            "pmdec": 15.0,
        }
        df = make_synthetic_dataset(seed=1103, true=true1, n_transits=95, ccd_err_mas=0.05)
        ti2 = thiele_innes(0.22, 65.0, 200.0, 110.0)
        mat2 = design(df, 115.0, 0.10, 30.0)
        df["w"] = df["w"].values + mat2[:, 5:9] @ np.array(ti2)

        orb1 = fit_orbit(df, max_period=1500.0)
        self.assertAlmostEqual(orb1.period, 620.0, delta=10.0)
        orb2, dbic_2nd = screen_residual_orbit(df, orb1, max_period=1000.0)
        self.assertAlmostEqual(orb2.period, 115.0, delta=3.0)
        self.assertAlmostEqual(orb2.semi_major_axis, 0.22, delta=0.05)
        self.assertGreater(dbic_2nd, 25.0)

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--screen-residuals", "gaia4", "--json"])
        self.assertEqual(rc, 0)
        res_g4 = json.loads(buf.getvalue())
        self.assertLess(res_g4["dbic_2nd_vs_1st"], 0.0)


class TestRVJointAndSB1Integration(unittest.TestCase):
    def test_joint_fit_breaks_180_deg_node_ambiguity(self):
        true = {
            "period": 460.0,
            "eccentricity": 0.48,
            "t_periastron": 110.0,
            "semi_major_axis": 4.5,
            "inclination": 64.0,
            "arg_periastron": 125.0,
            "pos_ascending_node": 235.0,
            "parallax": 3.5,
            "pmra": -14.0,
            "pmdec": 18.0,
        }
        gamma_true = -42.5
        df_astro = make_synthetic_dataset(seed=901, true=true, n_transits=80)

        rng = np.random.default_rng(902)
        t_rv_yr = np.sort(rng.uniform(-2.4, 2.4, 25))
        rv_err = np.full(25, 0.8)
        v_true = radial_velocity_model(
            t_rv_yr * DAYS_PER_YEAR,
            true["period"],
            true["eccentricity"],
            true["t_periastron"],
            true["parallax"],
            true["semi_major_axis"],
            true["inclination"],
            true["arg_periastron"],
            gamma_true,
        )
        df_rv = pd.DataFrame(
            {"t": t_rv_yr, "rv": v_true + rng.normal(0.0, rv_err), "rv_err": rv_err, "transit_id": np.arange(25)}
        )

        astro_only = fit_orbit(df_astro, max_period=1500.0)
        self.assertAlmostEqual(astro_only.pos_ascending_node, 55.0, delta=3.0)

        joint = fit_joint_orbit(df_astro, df_rv, max_period=1500.0)
        self.assertIsInstance(joint, JointOrbitResult)
        self.assertAlmostEqual(joint.pos_ascending_node, 235.0, delta=3.0)
        self.assertAlmostEqual(circ_diff(joint.arg_periastron, 125.0, 360.0), 0.0, delta=3.0)
        self.assertAlmostEqual(joint.gamma_kms, gamma_true, delta=1.5)
        self.assertEqual(joint.n_rv, 25)

        with self.assertRaises(ValueError):
            fit_joint_orbit(df_astro, df_rv.iloc[:0])

    def test_rv_assisted_search_recovers_weak_astrometry_orbit(self):
        true = {
            "period": 310.0,
            "eccentricity": 0.82,
            "t_periastron": 85.0,
            "semi_major_axis": 0.04,
            "inclination": 64.0,
            "arg_periastron": 125.0,
            "pos_ascending_node": 235.0,
            "parallax": 0.15,
            "pmra": -10.0,
            "pmdec": 8.0,
        }
        gamma_true = 18.5
        df_astro = make_synthetic_dataset(seed=951, true=true, n_transits=65, ccd_err_mas=0.12)

        rng = np.random.default_rng(952)
        t_rv_yr = np.sort(rng.uniform(-2.4, 2.4, 28))
        rv_err = np.full(28, 1.2)
        v_true = radial_velocity_model(
            t_rv_yr * DAYS_PER_YEAR,
            true["period"],
            true["eccentricity"],
            true["t_periastron"],
            true["parallax"],
            true["semi_major_axis"],
            true["inclination"],
            true["arg_periastron"],
            gamma_true,
        )
        df_rv = pd.DataFrame(
            {"t": t_rv_yr, "rv": v_true + rng.normal(0.0, rv_err), "rv_err": rv_err, "transit_id": np.arange(28)}
        )

        starts = rv_grid_search(t_rv_yr * DAYS_PER_YEAR, df_rv["rv"].values, rv_err, max_period=1500.0, top_k=3)
        self.assertTrue(any(abs(p - true["period"]) / true["period"] < 0.05 for p, _, _ in starts))

        astro_only = fit_orbit(df_astro, max_period=1500.0)
        astro_failed = (abs(astro_only.period - true["period"]) / true["period"] > 0.05) or (
            astro_only.eccentricity >= 0.98
        )
        self.assertTrue(astro_failed)

        joint = fit_joint_orbit(df_astro, df_rv, max_period=1500.0)
        self.assertAlmostEqual(joint.period, true["period"], delta=5.0)
        self.assertAlmostEqual(joint.eccentricity, true["eccentricity"], delta=0.10)
        self.assertAlmostEqual(joint.gamma_kms, gamma_true, delta=2.0)
        self.assertGreater(joint.rv_dbic_vs_const, 20.0)

    def test_alias_dbic_and_rv_clip_sigma_glitch(self):
        df_g4 = gaia.load_epoch_astrometry(1457486023639239296)
        res_g4 = fit_orbit(df_g4, max_period=2500.0)
        self.assertGreater(res_g4.alias_dbic, 50.0)

        df_bh3 = gaia.load_epoch_astrometry(4318465066420528000)
        rv_bh3 = gaia.load_epoch_rv(4318465066420528000).copy()
        rv_bh3.loc[rv_bh3.index[3], "rv"] += 55.0

        res_clipped = fit_joint_orbit(df_bh3, rv_bh3, max_period=6000.0, rv_clip_sigma=4.0)
        self.assertEqual(res_clipped.n_rv, 16)
        self.assertLess(res_clipped.rv_rms_kms, 3.0)
        self.assertGreater(res_clipped.rv_dbic_vs_const, 80.0)

    def test_fit_rv_orbit_synthetic_glitch_and_real_bh3(self):
        rng = np.random.default_rng(1101)
        t_yr = np.sort(rng.uniform(-2.4, 2.4, 35))
        rv_err = np.full(35, 1.5)
        p_true, e_true, tp_true, w_true, gam_true = 185.0, 0.35, 42.0, 110.0, -15.0
        v_true = radial_velocity_model(t_yr * DAYS_PER_YEAR, p_true, e_true, tp_true, 1.0, 0.75, 70.0, w_true, gam_true)
        v_obs = v_true + rng.normal(0.0, rv_err)
        v_obs[7] += 55.0

        df_rv = pd.DataFrame({"t": t_yr, "rv": v_obs, "rv_err": rv_err, "transit_id": np.arange(35)})
        res = fit_rv_orbit(df_rv, max_period=1000.0, rv_clip_sigma=4.0)
        self.assertIsInstance(res, RVOrbitResult)
        self.assertEqual(res.n_rv_total, 35)
        self.assertEqual(res.n_rv, 34)
        self.assertAlmostEqual(res.period, p_true, delta=1.5)
        self.assertAlmostEqual(res.eccentricity, e_true, delta=0.06)
        self.assertAlmostEqual(res.gamma_kms, gam_true, delta=1.5)
        self.assertGreater(res.rv_dbic_vs_const, 50.0)
        self.assertGreater(res.alias_dbic, 10.0)
        self.assertGreater(res.mass_function_spec, 0.0)

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--rv-only", "bh3", "--json"])
        self.assertEqual(rc, 0)
        bh3_rv = json.loads(buf.getvalue())
        self.assertAlmostEqual(bh3_rv["semi_amplitude_kms"], 57.6, delta=2.0)
        self.assertGreater(bh3_rv["mass_function_spec"], 20.0)
        self.assertGreater(bh3_rv["rv_dbic_vs_const"], 80.0)

    def test_fit_astrometry_for_sb1_low_snr_and_dilution(self):
        true = {
            "period": 340.0,
            "eccentricity": 0.35,
            "t_periastron": 75.0,
            "semi_major_axis": 0.15,
            "inclination": 62.0,
            "arg_periastron": 130.0,
            "pos_ascending_node": 55.0,
            "parallax": 2.0,
            "pmra": -12.0,
            "pmdec": 9.0,
        }
        df = make_synthetic_dataset(seed=1102, true=true, n_transits=85, ccd_err_mas=0.06)
        res = fit_astrometry_for_sb1(df, true["period"], true["eccentricity"], true["t_periastron"], m1=1.0)
        self.assertIsInstance(res, SB1AstrometryResult)
        self.assertAlmostEqual(res.semi_major_axis, true["semi_major_axis"], delta=0.03)
        self.assertAlmostEqual(res.inclination, true["inclination"], delta=8.0)
        self.assertGreater(res.significance, 8.0)
        self.assertGreater(res.dbic_vs_single, 40.0)
        self.assertIsNotNone(res.companion_mass_msun)

        # Real Gaia BH1 seeded with published (P, e, T_p) + K1 -> dilution_ratio ~ 1.0 (dark BH).
        df_bh1 = gaia.load_epoch_astrometry(4373465352415301632)
        res_bh1 = fit_astrometry_for_sb1(df_bh1, 185.3343, 0.4658, 8.3382, sb1_k1=70.6, m1=0.931)
        self.assertAlmostEqual(res_bh1.semi_major_axis, 2.70, delta=0.10)
        self.assertAlmostEqual(res_bh1.inclination, 125.5, delta=3.0)
        self.assertGreater(res_bh1.companion_mass_msun, 9.0)
        self.assertIsNotNone(res_bh1.dilution_ratio)
        self.assertAlmostEqual(res_bh1.dilution_ratio, 1.0, delta=0.15)
        self.assertIsNotNone(res_bh1.m2_dyn_msun)


if __name__ == "__main__":
    unittest.main()
