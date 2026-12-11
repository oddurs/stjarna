"""Fast unit tests for starnoodle.sources and the starnoodle.gaia compatibility shim."""

from __future__ import annotations

import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError, URLError

import numpy as np
import pandas as pd

from spike import fit_orbit as legacy
from starnoodle import gaia, sources
from starnoodle.sources import datalink, gaia_tap, http, priority, simbad

_HAS_LOCAL_RAW = Path("data/raw/1457486023639239296.epoch_astrometry.csv").is_file()
_HAS_LOCAL_RV = Path("data/raw/4318465066420528000.epoch_rv.csv").is_file()


class TestSourcesAndGaiaShim(unittest.TestCase):
    def test_subpackage_import_parity_and_niche_registry(self):
        self.assertIs(gaia.GaiaServiceError, http.GaiaServiceError)
        self.assertIs(gaia.load_epoch_astrometry, datalink.load_epoch_astrometry)
        self.assertIs(gaia.load_epoch_rv, datalink.load_epoch_rv)
        self.assertIs(gaia.fetch_epoch_astrometry_batch, datalink.fetch_epoch_astrometry_batch)
        self.assertIs(gaia.tap_query, gaia_tap.tap_query)
        self.assertIs(gaia.verify_unmodeled_batch, gaia_tap.verify_unmodeled_batch)
        self.assertIs(gaia.crossmatch_simbad_batch, simbad.crossmatch_simbad_batch)
        self.assertIs(gaia.score_target_priority, priority.score_target_priority)
        self.assertIs(gaia.NICHE_REGISTRY, sources.NICHE_REGISTRY)
        self.assertEqual(
            set(sources.NICHE_REGISTRY),
            {
                "unmodeled",
                "dark",
                "exoplanet",
                "halo_bh",
                "accel_upgrade",
                "sb1_compact",
                "hunt_wd_companion",
                "hunt_mdwarf_planet",
                "hunt_metal_poor_giant",
                "hunt_unmodeled_rv_astro",
            },
        )

    @unittest.skipUnless(_HAS_LOCAL_RAW, "requires local Gaia DR4 data/raw cache")
    def test_list_local_sources(self):
        local = gaia.list_local_sources()
        self.assertIn(1457486023639239296, local)
        self.assertIn(4318465066420528000, local)
        self.assertGreaterEqual(len(local), 7)

        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(gaia.list_local_sources(tmp), [])
            self.assertEqual(gaia.list_local_sources(Path(tmp) / "missing"), [])

    @unittest.skipUnless(_HAS_LOCAL_RAW, "requires local Gaia DR4 data/raw cache")
    def test_load_matches_legacy_bit_for_bit(self):
        for sid in (1457486023639239296, 4318465066420528000):
            df_new = gaia.load_epoch_astrometry(sid)
            df_old = legacy.load(sid)
            pd.testing.assert_frame_equal(df_new, df_old, check_dtype=False)

    @unittest.skipUnless(_HAS_LOCAL_RAW, "requires local Gaia DR4 data/raw cache")
    def test_load_flags_and_unused_ccds(self):
        df_used = gaia.load_epoch_astrometry(1457486023639239296, only_agis_used=True)
        df_all = gaia.load_epoch_astrometry(1457486023639239296, only_agis_used=False, include_flags=True)
        self.assertGreater(len(df_all), len(df_used))
        for col in ("used_by_agis_al", "ipd_error_al", "transit_proc_flags", "ccd_proc_flags", "blended", "multipeak"):
            self.assertIn(col, df_all.columns)
        self.assertFalse(bool(df_all["used_by_agis_al"].all()))

    def test_load_flat_csv_and_empty_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            flat_csv = tmp_path / "flat.csv"
            flat_csv.write_text(
                "transit_id,obs_time_tcb,obs_time_bary_corr,scan_pos_angle,parallax_factor_al,"
                "centroid_pos_al,centroid_pos_error_al,used_by_agis_al\n"
                "10,236682000000000000,0.0,90.0,0.5,1.2,0.08,true\n"
                "10,236682004860000000,0.0,90.0,0.5,1.3,0.09,false\n"
                "11,236682010000000000,0.0,180.0,-0.2,-0.5,0.07,true\n"
            )
            df = gaia.load_epoch_astrometry(flat_csv)
            self.assertEqual(len(df), 2)
            self.assertAlmostEqual(df["theta"].iloc[0], np.pi / 2.0, places=10)
            df_all = gaia.load_epoch_astrometry(flat_csv, only_agis_used=False, include_flags=True)
            self.assertEqual(len(df_all), 3)

            empty_csv = tmp_path / "empty.csv"
            empty_csv.write_text(
                "transit_id,obs_time_tcb,obs_time_bary_corr,scan_pos_angle,parallax_factor_al,"
                "centroid_pos_al,centroid_pos_error_al,used_by_agis_al\n"
            )
            self.assertTrue(gaia.load_epoch_astrometry(empty_csv).empty)

            with self.assertRaises(FileNotFoundError):
                gaia.load_epoch_astrometry(tmp_path / "does_not_exist.csv")

    @unittest.skipUnless(_HAS_LOCAL_RV, "requires local Gaia DR4 epoch RV cache")
    def test_load_epoch_rv_real_and_missing(self):
        rv_bh3 = gaia.load_epoch_rv(4318465066420528000)
        self.assertEqual(len(rv_bh3), 17)
        self.assertEqual(list(rv_bh3.columns), ["t", "rv", "rv_err", "transit_id"])
        self.assertTrue(rv_bh3["t"].is_monotonic_increasing)

        rv_bh1_valid = gaia.load_epoch_rv(4373465352415301632, only_valid=True)
        rv_bh1_all = gaia.load_epoch_rv(4373465352415301632, only_valid=False)
        self.assertEqual(len(rv_bh1_valid), 24)
        self.assertEqual(len(rv_bh1_all), 31)

        with self.assertRaises(FileNotFoundError):
            gaia.load_epoch_rv(1234567890)

        with tempfile.TemporaryDirectory() as tmp:
            cached = Path(tmp) / "777.epoch_rv.csv"
            cached.write_text("dummy\n")
            with mock.patch("starnoodle.gaia.urlopen", side_effect=AssertionError("should not fetch")):
                out = gaia.fetch_epoch_rv(777, dest_dir=tmp, overwrite=False)
            self.assertEqual(out, cached)

    def test_offline_network_error_handling_and_cache(self):
        with (
            mock.patch("starnoodle.gaia.urlopen", side_effect=URLError("offline")),
            self.assertRaises(gaia.GaiaServiceError),
        ):
            gaia.tap_query("SELECT 1", retries=1)

        http_err = HTTPError(gaia.TAP_URL, 400, "Bad Request", hdrs=None, fp=None)
        with (
            mock.patch("starnoodle.gaia.urlopen", side_effect=http_err),
            self.assertRaises(gaia.GaiaServiceError),
        ):
            gaia.tap_query("SELECT bad", retries=2)

        empty_resp = mock.MagicMock()
        empty_resp.__enter__.return_value.read.return_value = b"period,period_error\n"
        with mock.patch("starnoodle.gaia.urlopen", return_value=empty_resp), self.assertRaises(LookupError):
            gaia.fetch_published_orbit(12345, columns=["period", "period_error"], retries=1)

        bad_zip_resp = mock.MagicMock()
        bad_zip_resp.__enter__.return_value.read.return_value = b"<html>error</html>"
        with tempfile.TemporaryDirectory() as tmp:
            with (
                mock.patch("starnoodle.gaia.urlopen", return_value=bad_zip_resp),
                self.assertRaises(gaia.GaiaServiceError),
            ):
                gaia.fetch_epoch_astrometry(999, dest_dir=tmp, retries=1)

            cached = Path(tmp) / "999.epoch_astrometry.csv"
            cached.write_text("dummy\n")
            with mock.patch("starnoodle.gaia.urlopen", side_effect=AssertionError("should not fetch")):
                out = gaia.fetch_epoch_astrometry(999, dest_dir=tmp, overwrite=False)
            self.assertEqual(out, cached)

            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("EPOCH_ASTROMETRY-Gaia DR4 888.csv", "col\n1\n")
            good_zip_resp = mock.MagicMock()
            good_zip_resp.__enter__.return_value.read.return_value = buf.getvalue()
            with mock.patch("starnoodle.gaia.urlopen", return_value=good_zip_resp):
                out_path = gaia.fetch_epoch_astrometry(888, dest_dir=tmp, retries=1)
            self.assertEqual(out_path.read_text(), "col\n1\n")

    def test_query_unmodeled_candidates_mocked(self):
        gs_df = pd.DataFrame(
            {
                "source_id": [101, 102, 103, 104],
                "ra": [10.0, 20.0, 30.0, 40.0],
                "dec": [-10.0, -20.0, -30.0, -40.0],
                "parallax": [5.0, 6.0, 7.0, 8.0],
                "phot_g_mean_mag": [11.0, 11.5, 10.5, 12.0],
                "ruwe": [2.5, 3.0, 4.0, 2.2],
                "astrometric_excess_noise": [0.3, 0.4, 0.5, 0.25],
                "bp_rp": [0.8, 0.9, 1.0, 1.1],
                "rv_nb_transits": [20, 25, 30, 15],
                "rv_renormalised_gof": [12.0, 25.0, 8.0, 18.0],
                "radial_velocity_error": [1.5, 2.0, 1.0, 1.8],
            }
        )
        nss_df = pd.DataFrame({"source_id": [101]})
        acc_df = pd.DataFrame({"source_id": [104]})
        ap_df = pd.DataFrame(
            {
                "source_id": [102, 103],
                "mass_flame": [1.15, np.nan],
                "mass_gspphot": [1.10, 0.92],
                "teff_gspphot": [5900.0, 5400.0],
            }
        )

        def fake_tap(adql, **_kwargs):
            if "FROM gaiadr4.gaia_source" in adql:
                return gs_df.copy()
            if "FROM gaiadr4.nss_two_body_orbit" in adql:
                return nss_df.copy()
            if "FROM gaiadr4.nss_acceleration_astro" in adql:
                return acc_df.copy()
            if "FROM gaiadr4.ap_xp" in adql:
                return ap_df.copy()
            raise AssertionError(f"unexpected query: {adql}")

        with mock.patch("starnoodle.gaia.tap_query", side_effect=fake_tap):
            out = gaia.query_unmodeled_candidates(source_id_ranges=[(100, 200)], limit=5)

        self.assertEqual(list(out["source_id"]), [102, 103])
        self.assertAlmostEqual(float(out.loc[0, "m1"]), 1.15, places=6)
        self.assertAlmostEqual(float(out.loc[1, "m1"]), 0.92, places=6)

        with mock.patch(
            "starnoodle.gaia.tap_query",
            side_effect=lambda adql, **_: (
                gs_df.iloc[:1].copy() if "gaia_source" in adql else pd.DataFrame({"source_id": [101]})
            ),
        ):
            empty_out = gaia.query_unmodeled_candidates(source_id_ranges=[(100, 200)])
        self.assertTrue(empty_out.empty)
        self.assertIn("m1", empty_out.columns)

    def test_datalink_batch_partial_resilience_and_dark_query(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("EPOCH_ASTROMETRY-Gaia DR4 111.csv", "col\n1\n")
        good_resp = mock.MagicMock()
        good_resp.__enter__.return_value.read.return_value = buf.getvalue()

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("starnoodle.gaia.urlopen", side_effect=[good_resp, URLError("Connection reset")]):
                partial = gaia.fetch_epoch_astrometry_batch(
                    [111, 222], dest_dir=tmp, retries=1, chunk_size=1, ignore_errors=True
                )
            self.assertEqual(set(partial), {111})
            self.assertTrue(partial[111].is_file())

            with (
                mock.patch("starnoodle.gaia.urlopen", side_effect=URLError("Connection reset")),
                self.assertRaises(gaia.GaiaServiceError),
            ):
                gaia.fetch_epoch_astrometry_batch(
                    [111, 222], dest_dir=tmp, retries=1, chunk_size=1, ignore_errors=False
                )

        seen_sql: list[str] = []

        def fake_tap(adql, **_kwargs):
            seen_sql.append(adql)
            return pd.DataFrame()

        with mock.patch("starnoodle.gaia.tap_query", side_effect=fake_tap):
            out = gaia.query_dark_companion_candidates(source_id_ranges=[(100, 200)])
        self.assertTrue(out.empty)
        self.assertTrue(any("radial_velocity_error > 8.0" in q for q in seen_sql))

    def test_query_exoplanet_candidates_mocked(self):
        seen_sql: list[str] = []
        gs_df = pd.DataFrame(
            {
                "source_id": [201, 202],
                "ra": [10.0, 20.0],
                "dec": [5.0, -5.0],
                "parallax": [18.0, 28.5],
                "phot_g_mean_mag": [11.2, 10.8],
                "ruwe": [1.8, 2.1],
                "astrometric_excess_noise": [0.15, 0.22],
                "bp_rp": [1.8, 2.1],
                "rv_nb_transits": [10, 12],
                "rv_renormalised_gof": [1.2, 1.5],
                "radial_velocity_error": [0.9, 1.1],
            }
        )

        def fake_tap(adql, **_kwargs):
            seen_sql.append(adql)
            if "FROM gaiadr4.gaia_source" in adql:
                return gs_df.copy()
            if "FROM gaiadr4.ap_xp" in adql:
                return pd.DataFrame(
                    {
                        "source_id": [201, 202],
                        "mass_flame": [0.65, 0.52],
                        "mass_gspphot": [0.64, 0.50],
                        "teff_gspphot": [4300.0, 3900.0],
                    }
                )
            return pd.DataFrame(columns=["source_id"])

        with mock.patch("starnoodle.gaia.tap_query", side_effect=fake_tap):
            out = gaia.query_exoplanet_candidates(source_id_ranges=[(100, 300)], limit=5)

        self.assertEqual(list(out["source_id"]), [202, 201])
        self.assertAlmostEqual(float(out.loc[0, "m1"]), 0.52, places=6)
        self.assertTrue(any("parallax > 15.0" in q and "ipd_gof_harmonic_amplitude IS NULL" in q for q in seen_sql))

    def test_datalink_multi_mirror_failover(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("EPOCH_ASTROMETRY-Gaia DR4 555.csv", "col\n42\n")
        good_resp = mock.MagicMock()
        good_resp.__enter__.return_value.read.return_value = buf.getvalue()

        called_urls: list[str] = []

        def fake_urlopen(req, **_kwargs):
            called_urls.append(req.full_url)
            if "mirror1" in req.full_url:
                raise URLError("[Errno 104] Connection reset by peer")
            return good_resp

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("starnoodle.gaia.urlopen", side_effect=fake_urlopen):
                out = gaia.fetch_epoch_astrometry(
                    555,
                    dest_dir=tmp,
                    retries=1,
                    datalink_urls=["https://mirror1.example/data", "https://mirror2.example/data"],
                )
            self.assertEqual(out.read_text(), "col\n42\n")
            self.assertEqual(called_urls, ["https://mirror1.example/data", "https://mirror2.example/data"])

    def test_verify_unmodeled_batch_mocked(self):
        with mock.patch("starnoodle.gaia.tap_query", side_effect=AssertionError("no call on empty")):
            self.assertEqual(gaia.verify_unmodeled_batch([]), {})

        def fake_tap(adql, **_kwargs):
            if "nss_two_body_orbit" in adql:
                return pd.DataFrame({"source_id": [1]})
            if "nss_acceleration_astro" in adql:
                return pd.DataFrame({"source_id": [2]})
            if "bh_two_body_orbit" in adql:
                return pd.DataFrame({"source_id": [1, 3]})
            raise AssertionError(f"unexpected query: {adql}")

        with mock.patch("starnoodle.gaia.tap_query", side_effect=fake_tap):
            res = gaia.verify_unmodeled_batch([1, 2, 3, 4])

        self.assertEqual(
            res[1], {"in_nss_two_body": True, "in_nss_accel": False, "in_bh_two_body": True, "unmodeled": False}
        )
        self.assertEqual(
            res[2], {"in_nss_two_body": False, "in_nss_accel": True, "in_bh_two_body": False, "unmodeled": False}
        )
        self.assertEqual(
            res[3], {"in_nss_two_body": False, "in_nss_accel": False, "in_bh_two_body": True, "unmodeled": False}
        )
        self.assertEqual(
            res[4], {"in_nss_two_body": False, "in_nss_accel": False, "in_bh_two_body": False, "unmodeled": True}
        )

    def test_query_halo_bh_candidates_mocked(self):
        seen_sql: list[str] = []
        gs_df = pd.DataFrame(
            {
                "source_id": [301, 302, 303],
                "ra": [10.0, 20.0, 30.0],
                "dec": [-10.0, -20.0, -30.0],
                "parallax": [0.5, 0.8, 0.4],
                "phot_g_mean_mag": [12.0, 12.5, 11.8],
                "ruwe": [2.2, 2.8, 1.9],
                "astrometric_excess_noise": [0.25, 0.35, 0.20],
                "bp_rp": [1.1, 1.3, 0.9],
                "ipd_gof_harmonic_amplitude": [0.02, 0.03, 0.01],
                "rv_nb_transits": [25, 30, 18],
                "rv_renormalised_gof": [25.0, 40.0, 15.0],
                "radial_velocity_error": [5.0, 8.0, 4.0],
            }
        )
        ap_df = pd.DataFrame(
            {
                "source_id": [301, 302],
                "mh_gspphot": [-1.3, -1.6],
                "logg_gspphot": [2.5, 2.2],
                "mass_flame": [0.95, 1.10],
                "mass_gspphot": [0.90, 1.05],
                "teff_gspphot": [4900.0, 4700.0],
            }
        )

        def fake_tap(adql, **_kwargs):
            seen_sql.append(adql)
            if "FROM gaiadr4.gaia_source" in adql:
                return gs_df.copy()
            if "FROM gaiadr4.ap_xp" in adql:
                return ap_df.copy()
            raise AssertionError(f"unexpected query: {adql}")

        ver_map = {
            301: {"in_nss_two_body": False, "in_nss_accel": False, "in_bh_two_body": False, "unmodeled": True},
            302: {"in_nss_two_body": True, "in_nss_accel": False, "in_bh_two_body": False, "unmodeled": False},
        }
        with (
            mock.patch("starnoodle.gaia.tap_query", side_effect=fake_tap),
            mock.patch("starnoodle.gaia.verify_unmodeled_batch", return_value=ver_map),
        ):
            out = gaia.query_halo_bh_candidates(source_id_ranges=[(300, 400)], limit=5)

        self.assertEqual(list(out["source_id"]), [301])
        self.assertAlmostEqual(float(out.loc[0, "mh_gspphot"]), -1.3, places=6)
        self.assertAlmostEqual(float(out.loc[0, "m1"]), 0.95, places=6)
        self.assertTrue(any("ipd_frac_odd_win = 0" in q and "visibility_periods_used >= 25" in q for q in seen_sql))

    def test_crossmatch_simbad_batch_mocked(self):
        with mock.patch("starnoodle.gaia._simbad_tap_query", side_effect=AssertionError("no call on empty")):
            self.assertEqual(gaia.crossmatch_simbad_batch([]), {})

        ident_df = pd.DataFrame(
            {
                "query_id": ["Gaia DR3 501", "Gaia DR3 502"],
                "main_id": ["GALEX J1728", "TYC 8176-619-1"],
                "otype_txt": ["SB*", "*"],
                "sp_type": ["G2V", ""],
            }
        )
        cone_df = pd.DataFrame(
            {
                "main_id": ["BD+45 2833"],
                "otype_txt": ["PM*"],
                "sp_type": ["F8"],
                "ra": [50.0001],
                "dec": [60.0001],
            }
        )

        def fake_simbad(adql, **_kwargs):
            if "FROM ident i JOIN basic b" in adql:
                return ident_df.copy()
            if "CONTAINS(POINT" in adql:
                return cone_df.copy()
            raise AssertionError(f"unexpected query: {adql}")

        with mock.patch("starnoodle.gaia._simbad_tap_query", side_effect=fake_simbad):
            res = gaia.crossmatch_simbad_batch(
                [(501, 10.0, 20.0), (502, 30.0, 40.0), (503, 50.0, 60.0), (504, 70.0, 80.0)]
            )

        self.assertTrue(res[501]["known_binary"])
        self.assertEqual(res[501]["otype"], "SB*")
        self.assertFalse(res[502]["known_binary"])
        self.assertEqual(res[502]["main_id"], "TYC 8176-619-1")
        self.assertFalse(res[503]["known_binary"])
        self.assertEqual(res[503]["main_id"], "BD+45 2833")
        self.assertFalse(res[504]["known_binary"])
        self.assertIsNone(res[504]["main_id"])

    def test_query_accel_upgrade_and_sb1_compact_mocked(self):
        seen_acc: list[str] = []
        acc_df = pd.DataFrame(
            {
                "source_id": [701, 702],
                "accel_significance": [320.0, 210.0],
                "accel_solution_type": ["Acceleration7", "Acceleration9"],
                "acceleration_ra": [0.5, -0.4],
                "acceleration_dec": [-0.3, 0.2],
            }
        )
        gs_acc = pd.DataFrame(
            {
                "source_id": [701, 702],
                "ra": [10.0, 20.0],
                "dec": [-5.0, 5.0],
                "parallax": [8.0, 5.0],
                "phot_g_mean_mag": [10.5, 11.5],
                "ruwe": [2.4, 3.1],
                "astrometric_excess_noise": [0.3, 0.4],
                "bp_rp": [1.0, 1.2],
                "ipd_gof_harmonic_amplitude": [0.02, 0.03],
                "rv_nb_transits": [25, 18],
                "rv_renormalised_gof": [45.0, 20.0],
                "radial_velocity_error": [5.5, 3.2],
            }
        )
        ap_acc = pd.DataFrame(
            {"source_id": [701], "mass_flame": [1.12], "mass_gspphot": [1.10], "teff_gspphot": [5800.0]}
        )

        def fake_tap_acc(adql, **_kwargs):
            seen_acc.append(adql)
            if "FROM gaiadr4.nss_acceleration_astro" in adql:
                return acc_df.copy()
            if "FROM gaiadr4.gaia_source" in adql:
                return gs_acc.copy()
            if "FROM gaiadr4.nss_two_body_orbit" in adql:
                return pd.DataFrame({"source_id": [702]})
            if "FROM gaiadr4.ap_xp" in adql:
                return ap_acc.copy()
            raise AssertionError(f"unexpected query: {adql}")

        with mock.patch("starnoodle.gaia.tap_query", side_effect=fake_tap_acc):
            out_acc = gaia.query_accel_upgrade_candidates(limit=5)
        self.assertEqual(list(out_acc["source_id"]), [701])
        self.assertAlmostEqual(float(out_acc.loc[0, "accel_significance"]), 320.0)
        self.assertAlmostEqual(float(out_acc.loc[0, "m1"]), 1.12)
        self.assertTrue(any("ipd_frac_odd_win = 0" in q for q in seen_acc))

        seen_sb1: list[str] = []
        sb1_df = pd.DataFrame(
            {
                "source_id": [801],
                "sb1_period": [340.0],
                "sb1_eccentricity": [0.25],
                "sb1_t_periastron": [50.0],
                "sb1_k1": [42.0],
                "sb1_mass_function": [2.15],
            }
        )
        gs_sb1 = pd.DataFrame(
            {
                "source_id": [801],
                "ra": [120.0],
                "dec": [15.0],
                "parallax": [1.8],
                "phot_g_mean_mag": [10.2],
                "ruwe": [1.9],
                "astrometric_excess_noise": [0.2],
                "bp_rp": [1.1],
                "ipd_gof_harmonic_amplitude": [0.01],
                "rv_nb_transits": [30],
                "rv_renormalised_gof": [60.0],
                "radial_velocity_error": [15.0],
            }
        )
        ap_sb1 = pd.DataFrame(
            {"source_id": [801], "mass_flame": [1.25], "mass_gspphot": [1.20], "teff_gspphot": [5200.0]}
        )

        def fake_tap_sb1(adql, **_kwargs):
            seen_sb1.append(adql)
            if "FROM gaiadr4.nss_two_body_orbit" in adql:
                return sb1_df.copy()
            if "FROM gaiadr4.gaia_source" in adql:
                return gs_sb1.copy()
            if "FROM gaiadr4.ap_xp" in adql:
                return ap_sb1.copy()
            raise AssertionError(f"unexpected query: {adql}")

        with mock.patch("starnoodle.gaia.tap_query", side_effect=fake_tap_sb1):
            out_sb1 = gaia.query_sb1_compact_candidates(limit=5)
        self.assertEqual(list(out_sb1["source_id"]), [801])
        self.assertAlmostEqual(float(out_sb1.loc[0, "sb1_mass_function"]), 2.15)
        self.assertAlmostEqual(float(out_sb1.loc[0, "sb1_period"]), 340.0)
        self.assertAlmostEqual(float(out_sb1.loc[0, "m1"]), 1.25)
        self.assertTrue(any("solution_type = 'SB1'" in q and "1.036149e-7" in q for q in seen_sb1))


if __name__ == "__main__":
    unittest.main()
