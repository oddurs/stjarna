"""Fast unit tests for provenance, stellar parameters, posterior sampling, calibration, and paper export."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
from astropy.io.votable import parse as parse_votable
from astropy.table import Table

from starnoodle import DiscoveryCatalog, gaia
from starnoodle.benchmark import SYSTEMATICS_SUMMARY, run_calibration
from starnoodle.export import export_paper_bundle, render_aastex_table
from starnoodle.solvers.astrometry import fit_orbit
from starnoodle.solvers.posterior import (
    PosteriorSummary,
    _weighted_corr_matrix,
    _weighted_quantiles,
    sample_orbit_posterior,
)
from starnoodle.sources.provenance import (
    BIBTEX_ENTRIES,
    GAIA_RELEASE_METADATA,
    QueryRecord,
    build_provenance_record,
    format_bibtex,
)

_HAS_LOCAL_RAW = Path("data/raw/1457486023639239296.epoch_astrometry.csv").is_file()
_HAS_LOCAL_DB = Path("data/discoveries.db").is_file()


class TestAcademicPublicationUnit(unittest.TestCase):
    def test_provenance_and_bibtex_formatting(self):
        self.assertEqual(GAIA_RELEASE_METADATA["release"], "Gaia DR4")
        self.assertIn("gaia_dr4", BIBTEX_ENTRIES)
        self.assertIn("golub_pereyra1973", BIBTEX_ENTRIES)
        self.assertIn("goodman_weare2010", BIBTEX_ENTRIES)

        bib = format_bibtex(["gaia_dr4", "simbad_wenger2000"])
        self.assertIn("@article{gaia_dr4,", bib)
        self.assertIn("@article{simbad_wenger2000,", bib)

        prov = build_provenance_record(
            queries=[QueryRecord(service="gaia_tap", endpoint=gaia.TAP_URL, query="SELECT 1", row_count=1)],
            citation_keys=["gaia_dr4"],
            extra={"test_flag": True},
        )
        self.assertEqual(prov["data_release"]["release"], "Gaia DR4")
        self.assertEqual(len(prov["queries"]), 1)
        self.assertTrue(prov["metadata"]["test_flag"])

    def test_fetch_stellar_parameters_mocked(self):
        with mock.patch("starnoodle.gaia.tap_query", side_effect=AssertionError("no call on empty")):
            self.assertEqual(gaia.fetch_stellar_parameters([]), {})

        gs_df = pd.DataFrame(
            {
                "source_id": [111, 222],
                "ra": [10.0, 20.0],
                "dec": [-5.0, 15.0],
                "parallax": [4.0, 2.5],
                "parallax_error": [0.02, 0.03],
                "pmra": [-10.0, 5.0],
                "pmdec": [8.0, -3.0],
                "phot_g_mean_mag": [11.0, 12.2],
                "bp_rp": [0.9, 1.1],
                "ruwe": [1.8, 2.4],
                "radial_velocity": [-12.0, np.nan],
                "radial_velocity_error": [1.5, np.nan],
            }
        )
        ap_df = pd.DataFrame(
            {
                "source_id": [111, 222],
                "teff_gspphot": [5800.0, 5100.0],
                "logg_gspphot": [4.3, 4.5],
                "mh_gspphot": [-0.1, 0.05],
                "mass_flame": [1.05, np.nan],
                "mass_flame_lower": [1.00, np.nan],
                "mass_flame_upper": [1.10, np.nan],
                "mass_gspphot": [1.02, 0.85],
                "ag_gspphot": [0.1, 0.2],
                "distance_gspphot": [250.0, 400.0],
            }
        )

        def fake_tap(adql, **_kwargs):
            if "FROM gaiadr4.gaia_source" in adql:
                return gs_df.copy()
            if "FROM gaiadr4.ap_xp" in adql:
                return ap_df.copy()
            raise AssertionError(f"unexpected query: {adql}")

        with mock.patch("starnoodle.gaia.tap_query", side_effect=fake_tap):
            out = gaia.fetch_stellar_parameters([111, 222])

        self.assertAlmostEqual(out[111]["m1"], 1.05, places=6)
        self.assertAlmostEqual(out[111]["m1_err"], 0.05, places=6)
        self.assertAlmostEqual(out[222]["m1"], 0.85, places=6)
        self.assertIsNone(out[222]["radial_velocity"])

    def test_weighted_quantiles_and_corr_matrix(self):
        rng = np.random.default_rng(7)
        x = rng.normal(10.0, 2.0, size=5000)
        y = 0.8 * x + rng.normal(0.0, 1.0, size=5000)
        w = np.ones(5000) / 5000.0
        q = _weighted_quantiles(x, w)
        self.assertLessEqual(q["p16"], q["p50"])
        self.assertLessEqual(q["p50"], q["p84"])
        self.assertAlmostEqual(q["p50"], 10.0, delta=0.15)

        corr = _weighted_corr_matrix(np.column_stack([x, y]), w)
        self.assertEqual(len(corr), 2)
        self.assertAlmostEqual(corr[0][0], 1.0, places=4)
        self.assertAlmostEqual(corr[1][1], 1.0, places=4)
        self.assertAlmostEqual(corr[0][1], corr[1][0], places=4)
        self.assertGreater(corr[0][1], 0.7)

    @unittest.skipUnless(_HAS_LOCAL_RAW, "requires local Gaia DR4 data/raw cache")
    def test_posterior_sampler_12p_fast(self):
        df_g4 = gaia.load_epoch_astrometry(1457486023639239296)
        res = fit_orbit(df_g4, max_period=2500.0)
        post = sample_orbit_posterior(df_g4, res, m1=0.644, n_samples=800, seed=0)
        self.assertIsInstance(post, PosteriorSummary)
        self.assertGreater(post.ess, 100.0)
        for key in ("period", "eccentricity", "semi_major_axis", "inclination", "mass_function", "m2"):
            q = post.quantiles[key]
            self.assertLessEqual(q["p16"], q["p50"])
            self.assertLessEqual(q["p50"], q["p84"])
            self.assertGreaterEqual(q["plus"], 0.0)
            self.assertGreaterEqual(q["minus"], 0.0)
        n_p = len(post.param_names)
        self.assertEqual(len(post.correlation_matrix), n_p)
        for i in range(n_p):
            self.assertAlmostEqual(post.correlation_matrix[i][i], 1.0, places=4)

    @unittest.skipUnless(_HAS_LOCAL_DB, "requires local data/discoveries.db cache")
    def test_export_paper_bundle_aastex_bibtex_ecsv_votable_provenance(self):
        # Verify AASTeX asymmetric formatting directly.
        sample_row = {
            "source_id": 5409048316153889792,
            "classification": "stellar_or_wd_binary",
            "period": 215.12,
            "period_error": 0.11,
            "eccentricity": 0.936,
            "eccentricity_error": 0.015,
            "semi_major_axis": 0.674,
            "semi_major_axis_error": 0.034,
            "inclination": 56.5,
            "inclination_error": 2.5,
            "semi_amplitude_kms": 37.1,
            "mass_function": 0.0852,
            "m2": 0.666,
            "m2_error": 0.044,
            "dbic_vs_jerk": 371.4,
            "tier": "GOLD",
            "simbad_id": "TYC 8176-619-1",
            "simbad_known_binary": False,
            "posterior": {
                "quantiles": {
                    "period": {"p16": 215.01, "p50": 215.12, "p84": 215.24, "plus": 0.12, "minus": 0.11},
                }
            },
        }
        tex = render_aastex_table([sample_row])
        self.assertIn("\\begin{deluxetable*}", tex)
        self.assertIn("\\end{deluxetable*}", tex)
        self.assertIn("$215.12^{+0.12}_{-0.11}$", tex)

        # Full export_paper_bundle round-trip against live data/discoveries.db into a temp dir.
        cat = DiscoveryCatalog("data/discoveries.db")
        n_passed = len(cat.query_results(passed_only=True))
        self.assertGreaterEqual(n_passed, 10)
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "paper"
            paths = export_paper_bundle(cat, out_dir, calibration_path="results/paper/calibration.json")
            for key in ("latex", "bibtex", "ecsv", "votable", "provenance", "methods"):
                self.assertTrue(Path(paths[key]).is_file(), f"missing {key}")

            # Astropy ECSV round-trip
            tbl = Table.read(paths["ecsv"], format="ascii.ecsv")
            self.assertEqual(len(tbl), n_passed)
            self.assertIn("source_id", tbl.colnames)
            self.assertEqual(str(tbl["period"].unit), "d")

            # IVOA VOTable 1.4 round-trip
            vot = parse_votable(paths["votable"])
            vtbl = vot.get_first_table().to_table()
            self.assertEqual(len(vtbl), n_passed)

            # BibTeX and Provenance JSON
            bib_txt = Path(paths["bibtex"]).read_text()
            self.assertIn("@article{gaia_dr4,", bib_txt)
            self.assertIn("@article{golub_pereyra1973,", bib_txt)
            prov = json.loads(Path(paths["provenance"]).read_text())
            self.assertEqual(prov["data_release"]["release"], "Gaia DR4")
            self.assertIn("systematics", prov["metadata"])
            self.assertAlmostEqual(
                prov["metadata"]["systematics"]["parallax_sys_sigma_mas"],
                SYSTEMATICS_SUMMARY["parallax_sys_sigma_mas"],
            )

    @unittest.skipUnless(_HAS_LOCAL_RAW, "requires local Gaia DR4 data/raw cache")
    def test_benchmark_systematics_and_mini_calibration(self):
        self.assertAlmostEqual(SYSTEMATICS_SUMMARY["parallax_zero_point_mas"], -0.017, places=4)
        self.assertLess(SYSTEMATICS_SUMMARY["perspective_accel_max_displacement_uas_discoveries"], 1.0)

        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "cal.json"
            with (
                mock.patch("starnoodle.benchmark.run_benchmark_validation", return_value=[]),
                mock.patch(
                    "starnoodle.benchmark._run_null_trial",
                    side_effect=lambda j: {"null_class": j["null_class"], "passed": False, "reasons": ["ok"]},
                ),
                mock.patch(
                    "starnoodle.benchmark._run_injection_trial",
                    side_effect=lambda j: {"period": j["period"], "ecc": j["ecc"], "snr": j["snr"], "recovered": True},
                ),
            ):
                cal = run_calibration(
                    out_path=out_path,
                    n_null_per_class=2,
                    periods=(180.0, 600.0),
                    eccs=(0.30,),
                    snrs=(12.0,),
                    n_inj_seeds=1,
                    workers=1,
                )
            self.assertTrue(out_path.is_file())
            self.assertEqual(cal["far"]["n_null"], 8)
            self.assertEqual(cal["far"]["n_false_positives"], 0)
            self.assertEqual(cal["completeness"]["n_injections"], 2)
            self.assertAlmostEqual(cal["completeness"]["overall"], 1.0)
            self.assertIn("systematics", cal)


if __name__ == "__main__":
    unittest.main()
