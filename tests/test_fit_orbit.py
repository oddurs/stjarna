import unittest

import numpy as np
import pandas as pd

from spike import fit_orbit as fo


class TestOrbitMath(unittest.TestCase):
    def test_kepler_xy_satisfies_kepler_equation(self):
        t_days = np.linspace(-5000.0, 5000.0, 200)
        period = 317.4
        t_peri = 42.1
        for ecc in [0.0, 0.25, 0.75, 0.95, 0.99]:
            x, y = fo.kepler_xy(t_days, period, ecc, t_peri)
            # Recover eccentric anomaly E from (x + e, y / sqrt(1 - e^2))
            e_anom = np.arctan2(y / np.sqrt(1.0 - ecc**2), x + ecc)
            mean_obs = (e_anom - ecc * np.sin(e_anom) + np.pi) % (2 * np.pi) - np.pi
            mean_exp = (2 * np.pi * (t_days - t_peri) / period + np.pi) % (2 * np.pi) - np.pi
            diff = (mean_obs - mean_exp + np.pi) % (2 * np.pi) - np.pi
            self.assertLess(np.max(np.abs(diff)), 1e-12, f"failed at e={ecc}")

    def test_campbell_thiele_innes_round_trip(self):
        cases = [
            (2.5, 45.0, 123.0, 37.0),
            (0.3, 121.4, 222.2, 177.0),
            (28.1, 110.3, 78.1, 136.4),
            (1.0, 90.0, 10.0, 20.0),  # edge-on
        ]
        for a0, inc, omega, node in cases:
            ti = fo.thiele_innes(a0, inc, omega, node)
            a0_r, inc_r, omega_r, node_r = fo.campbell(*ti)
            self.assertAlmostEqual(a0_r, a0, places=10)
            self.assertAlmostEqual(inc_r, inc, places=10)
            self.assertAlmostEqual(fo.circ_diff(omega_r, omega, 360.0), 0.0, places=10)
            self.assertAlmostEqual(fo.circ_diff(node_r, node, 180.0), 0.0, places=10)
            self.assertGreaterEqual(node_r, 0.0)
            self.assertLess(node_r, 180.0)
        # Branch cut at node=0 preserves Thiele-Innes constants even if rounded across 0/180.
        ti_cut = fo.thiele_innes(1.0, 90.0, 10.0, 0.0)
        ti_back = fo.thiele_innes(*fo.campbell(*ti_cut))
        np.testing.assert_allclose(ti_back, ti_cut, atol=1e-12)

    def test_campbell_face_on_no_nan(self):
        for inc in [0.0, 180.0]:
            ti = fo.thiele_innes(3.2, inc, 40.0, 25.0)
            a0, inc_r, omega_r, node_r = fo.campbell(*ti)
            self.assertTrue(np.all(np.isfinite([a0, inc_r, omega_r, node_r])))
            self.assertAlmostEqual(a0, 3.2, places=10)
            self.assertAlmostEqual(inc_r, inc, places=6)

    def test_circ_std_and_diff(self):
        self.assertAlmostEqual(fo.circ_std(np.full(100, 15.0)), 0.0, places=5)
        self.assertAlmostEqual(fo.circ_std(np.full(100, 179.9), period=180), 0.0, places=5)
        self.assertAlmostEqual(fo.circ_diff(359.0, 1.0, 360.0), -2.0, places=10)
        self.assertAlmostEqual(fo.circ_diff(179.0, 1.0, 180.0), -2.0, places=10)

    def test_align_omega_node_across_branch_cut(self):
        rng = np.random.default_rng(1)
        node_true = rng.normal(176.0, 3.0, 5000)
        omega_true = rng.normal(215.0, 6.0, 5000)
        # Simulate campbell() wrapping node into [0, 180) and flipping omega by 180 on wrap.
        flipped = (node_true % 360.0) >= 180.0
        node_wrapped = (node_true + 180.0 * flipped) % 360.0
        omega_wrapped = (omega_true + 180.0 * flipped) % 360.0
        omega_aligned, node_aligned = fo.align_omega_node(omega_wrapped, node_wrapped, 176.0)
        self.assertAlmostEqual(fo.circ_std(omega_aligned), fo.circ_std(omega_true), places=5)
        self.assertAlmostEqual(fo.circ_std(node_aligned, 180.0), fo.circ_std(node_true, 180.0), places=5)

    def test_analytic_jacobian_matches_finite_difference(self):
        rng = np.random.default_rng(3)
        n = 50
        d = pd.DataFrame(
            {
                "t": rng.uniform(-2.5, 2.5, n),
                "theta": rng.uniform(-np.pi, np.pi, n),
                "f_al": rng.uniform(-0.8, 0.8, n),
                "w": rng.normal(0.0, 1.0, n),
                "err": rng.uniform(0.05, 0.1, n),
                "transit_id": np.arange(n),
            }
        )
        full = np.array([580.0, 0.45, 60.0, 0.2, -0.1, 13.6, -75.5, 18.0, 0.15, -0.18, 0.11, 0.09])
        base = fo.single_star_columns(d)
        sin_th, cos_th = np.sin(d.theta.values), np.cos(d.theta.values)
        t_days = d.t.values * 365.25
        sigma = d.err.values

        jac_analytic = fo.full_jacobian(base, sin_th, cos_th, t_days, sigma, full)

        def full_resid(p):
            return (
                d.w.values - fo.design(d, *p[:3], base=base, sin_th=sin_th, cos_th=cos_th, t_days=t_days) @ p[3:]
            ) / sigma

        jac_fd = np.empty_like(jac_analytic)
        for k in range(12):
            step = np.zeros(12)
            step[k] = 1e-5 * max(abs(full[k]), 1e-3)
            jac_fd[:, k] = (full_resid(full + step) - full_resid(full - step)) / (2 * step[k])
        np.testing.assert_allclose(jac_analytic, jac_fd, rtol=1e-6, atol=1e-7)

    def test_varpro_jacobian_matches_finite_difference(self):
        rng = np.random.default_rng(11)
        n = 60
        d = pd.DataFrame(
            {
                "t": rng.uniform(-2.5, 2.5, n),
                "theta": rng.uniform(-np.pi, np.pi, n),
                "f_al": rng.uniform(-0.8, 0.8, n),
                "w": rng.normal(0.0, 5.0, n),
                "err": rng.uniform(0.05, 0.1, n),
                "transit_id": np.arange(n),
            }
        )
        base = fo.single_star_columns(d)
        sin_th, cos_th = np.sin(d.theta.values), np.cos(d.theta.values)
        t_days = d.t.values * 365.25
        resid_fn, jac_fn = fo.make_varpro(base, sin_th, cos_th, t_days, d.w.values, d.err.values, 0.03)

        p = np.array([480.0, 0.52, 95.0])
        jac_analytic = jac_fn(p)
        jac_fd = np.empty_like(jac_analytic)
        for k in range(3):
            step = np.zeros(3)
            step[k] = 1e-5 * max(abs(p[k]), 1e-3)
            jac_fd[:, k] = (resid_fn(p + step) - resid_fn(p - step)) / (2 * step[k])
        np.testing.assert_allclose(jac_analytic, jac_fd, rtol=1e-6, atol=1e-6)

    def test_solve_jitter_hits_unit_reduced_chi2(self):
        rng = np.random.default_rng(7)
        err = rng.uniform(0.05, 0.12, size=300)
        true_jit = 0.08
        resid = rng.normal(0.0, np.hypot(err, true_jit))
        dof = 288
        jit = fo.solve_jitter(resid, err, dof)
        red_chi2 = np.sum(resid**2 / (err**2 + jit**2)) / dof
        self.assertAlmostEqual(red_chi2, 1.0, places=6)
        self.assertEqual(fo.solve_jitter(resid * 0.1, err, dof), 0.0)

    def test_transit_normal_points_clips_ccd_glitch(self):
        # 9 CCDs in one transit: 8 near 10.0 mas, 1 glitch at 12.0 mas (25 sigma).
        w = np.array([10.01, 9.99, 10.02, 9.98, 10.00, 12.00, 10.01, 9.99, 10.00])
        d = pd.DataFrame(
            {
                "t": np.linspace(0.0, 1e-6, 9),
                "theta": np.full(9, 0.5),
                "f_al": np.full(9, 0.2),
                "w": w,
                "err": np.full(9, 0.08),
                "transit_id": np.zeros(9, dtype=int),
            }
        )
        dt = fo.transit_normal_points(d, clip_sigma=3.0)
        self.assertEqual(len(dt), 1)
        self.assertEqual(int(dt.n_ccd.iloc[0]), 8)
        self.assertAlmostEqual(dt.w.iloc[0], 10.0, places=3)

    def test_astrometric_mass_function(self):
        # 1 AU semi-major axis at 1 pc (a0=1000 mas, plx=1000 mas), P=1 yr -> f_M = 1 M_sun.
        self.assertAlmostEqual(fo.astrometric_mass_function(1000.0, 1000.0, 365.25), 1.0, places=12)

    def test_synthetic_orbit_recovery(self):
        rng = np.random.default_rng(42)
        n_transits = 70
        ccds_per_transit = 9
        t_tr = np.sort(rng.uniform(-2.5, 2.5, n_transits))
        theta_tr = rng.uniform(-np.pi, np.pi, n_transits)
        f_al_tr = rng.uniform(-0.8, 0.8, n_transits)

        rows = []
        for idx in range(n_transits):
            for ccd in range(ccds_per_transit):
                t = t_tr[idx] + ccd * (4.86 / (86400 * 365.25))
                rows.append((t, theta_tr[idx], f_al_tr[idx], 0.0, 0.08, idx))
        d = pd.DataFrame(rows, columns=["t", "theta", "f_al", "w", "err", "transit_id"])

        true = {
            "period": 420.0,
            "eccentricity": 0.55,
            "t_periastron": 115.0,
            "semi_major_axis": 2.4,
            "inclination": 62.0,
            "arg_periastron": 140.0,
            "pos_ascending_node": 55.0,
            "parallax": 8.5,
            "pmra": -32.0,
            "pmdec": 14.0,
        }
        ti = fo.thiele_innes(
            true["semi_major_axis"],
            true["inclination"],
            true["arg_periastron"],
            true["pos_ascending_node"],
        )
        coef_true = np.array([0.4, -0.3, true["parallax"], true["pmra"], true["pmdec"], *ti])
        mat = fo.design(d, true["period"], true["eccentricity"], true["t_periastron"])
        d["w"] = mat @ coef_true + rng.normal(0.0, d.err.values)

        res = fo.fit(d, max_period=1500.0)
        wrap = {"arg_periastron": 360.0, "pos_ascending_node": 180.0, "t_periastron": true["period"]}
        for key, ref in true.items():
            val, err = res[key]
            diff = fo.circ_diff(val, ref, wrap[key]) if key in wrap else val - ref
            self.assertLess(abs(diff) / err, 3.5, f"{key}: got {val}±{err}, expected {ref}")
        fm_true = fo.astrometric_mass_function(true["semi_major_axis"], true["parallax"], true["period"])
        fm_val, fm_err = res["mass_function"]
        self.assertLess(abs(fm_val - fm_true) / fm_err, 3.5)


if __name__ == "__main__":
    unittest.main()
