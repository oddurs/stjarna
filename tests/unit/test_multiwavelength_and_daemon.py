"""Unit tests for ESA Gaia TAP+ auth, VizieR multi-wavelength client, Pillar 8, and continuous daemon."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from starnoodle.daemon import DaemonConfig, run_daemon
from starnoodle.sources import http, multiwavelength
from starnoodle.verify import check_multiwavelength_sed_var


class TestGaiaAuthHelper(unittest.TestCase):
    def setUp(self) -> None:
        http.clear_gaia_session()

    def tearDown(self) -> None:
        http.clear_gaia_session()

    def test_get_gaia_credentials_dotenv_and_anonymous_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(
                '# comment\nGAIA_USER="astro_user"\nGAIA_PASSWORD=\'s3cr3t_pass\'\n',
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertEqual(http.get_gaia_credentials(env_path=env_file), ("astro_user", "s3cr3t_pass"))
                self.assertIsNone(http.get_gaia_credentials(env_path=Path(tmp) / "missing.env"))

            # Process environment overrides .env
            with mock.patch.dict(os.environ, {"GAIA_USER": "env_u", "GAIA_PASSWORD": "env_p"}, clear=True):
                self.assertEqual(http.get_gaia_credentials(env_path=env_file), ("env_u", "env_p"))

    def test_get_gaia_session_mocked_login_caching_and_no_credential_leak(self):
        secret = "SUPER_SECRET_GAIA_PW_999"
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(f"GAIA_USER=observer\nGAIA_PASSWORD={secret}\n", encoding="utf-8")

            fake_resp = mock.MagicMock()
            fake_resp.status_code = 200
            fake_resp.raise_for_status.return_value = None
            fake_session = mock.MagicMock()
            fake_session.post.return_value = fake_resp

            out_buf, err_buf = io.StringIO(), io.StringIO()
            with (
                mock.patch.dict(os.environ, {}, clear=True),
                mock.patch("requests.Session", return_value=fake_session),
                redirect_stdout(out_buf),
                redirect_stderr(err_buf),
            ):
                s1 = http.get_gaia_session(env_path=env_file)
                s2 = http.get_gaia_session(env_path=env_file)
            self.assertIs(s1, fake_session)
            self.assertIs(s2, fake_session)
            self.assertEqual(fake_session.post.call_count, 1)
            self.assertNotIn(secret, out_buf.getvalue() + err_buf.getvalue())

            # Failed login gracefully falls back to anonymous (None) without leaking secret
            http.clear_gaia_session()
            bad_session = mock.MagicMock()
            bad_session.post.side_effect = RuntimeError("401 unauthorized")
            out_buf2, err_buf2 = io.StringIO(), io.StringIO()
            with (
                mock.patch.dict(os.environ, {}, clear=True),
                mock.patch("requests.Session", return_value=bad_session),
                redirect_stdout(out_buf2),
                redirect_stderr(err_buf2),
            ):
                s_fail = http.get_gaia_session(env_path=env_file)
            self.assertIsNone(s_fail)
            self.assertNotIn(secret, out_buf2.getvalue() + err_buf2.getvalue())


class TestMultiWavelengthAndPillar8(unittest.TestCase):
    def test_fetch_multiwavelength_batch_parsing_and_error_isolation(self):
        def fake_query(catalog_source: str, _ra: float, _dec: float, **_kwargs):
            if catalog_source == "II/246/out":
                return [{"_r": "0.18", "Jmag": "9.72", "Hmag": "9.51", "Kmag": "9.43", "Qflg": "AAA"}]
            if catalog_source == "II/328/allwise":
                return [{"_r": "0.12", "W1mag": "9.38", "W2mag": "9.41", "W3mag": "9.36", "qph": "AAA"}]
            if catalog_source == "II/335/galex_ais":
                raise RuntimeError("simulated GALEX timeout")
            if catalog_source == "V/156/dr7lrs":
                return [{"_r": "0.10", "ObsID": "283808004", "SubClass": "F8"}]
            return []

        with mock.patch("starnoodle.sources.multiwavelength.query_vizier_cone", side_effect=fake_query):
            batch = multiwavelength.fetch_multiwavelength_batch(
                [{"source_id": 843829411442724864, "ra": 162.1, "dec": 56.2, "phot_g_mean_mag": 10.62}],
                catalogs=["galex", "tmass", "allwise", "lamost"],
                max_workers=2,
            )

        rec = batch[843829411442724864]
        self.assertTrue(rec["ir"]["tmass_matched"])
        self.assertTrue(rec["ir"]["allwise_matched"])
        self.assertAlmostEqual(rec["ir"]["j_minus_k"], 0.29, places=2)
        self.assertAlmostEqual(rec["ir"]["w1_minus_w2"], -0.03, places=2)
        self.assertAlmostEqual(rec["ir"]["g_minus_k"], 1.19, places=2)
        self.assertTrue(rec["spectroscopy"]["lamost_matched"])
        # Error in GALEX is isolated and recorded without breaking 2MASS/AllWISE/LAMOST
        self.assertIn("galex", rec["errors"])

    def test_pillar8_pass_warn_fail_and_saturation_guard(self):
        # 1. Missing archive data -> WARN
        chk_none, summary_none = check_multiwavelength_sed_var(None, bp_rp=0.7, classification="dark_compact_candidate")
        self.assertEqual(chk_none.status, "WARN")
        self.assertIsNone(summary_none)

        # 2. Clean dark compact photosphere (BH-011-like) -> PASS
        clean_mw = {
            "uv": {"galex_matched": False, "fuv_minus_nuv": None, "nuv_minus_g": None},
            "ir": {
                "tmass_matched": True,
                "allwise_matched": True,
                "w1_mag": 9.38,
                "w2_mag": 9.41,
                "w1_minus_w2": -0.031,
                "w2_minus_w3": 0.053,
                "g_minus_k": 1.196,
            },
            "xray": {"matched": False},
            "variability": {"is_eclipsing_binary": False},
            "spectroscopy": {"sb9_matched": False},
        }
        chk_clean, sum_clean = check_multiwavelength_sed_var(
            clean_mw, bp_rp=0.695, classification="dark_compact_candidate"
        )
        self.assertEqual(chk_clean.status, "PASS")
        self.assertEqual(sum_clean["sed_interpretation"], "clean_photosphere_dark_consistent")

        # 3. Saturated bright AllWISE star (W1 < 8.0) must NOT false-alarm on W1-W2
        sat_mw = {
            **clean_mw,
            "ir": {
                "tmass_matched": True,
                "allwise_matched": True,
                "w1_mag": 5.2,
                "w2_mag": 4.6,
                "w1_minus_w2": 0.60,
                "w2_minus_w3": -0.60,
                "g_minus_k": 1.10,
            },
        }
        chk_sat, _ = check_multiwavelength_sed_var(sat_mw, bp_rp=0.65, classification="stellar_or_wd_binary")
        self.assertEqual(chk_sat.status, "PASS")

        # 4. Optical-IR blend excess (G-Ks >> expected) -> WARN
        blend_mw = {**clean_mw, "ir": {**clean_mw["ir"], "g_minus_k": 3.21}}
        chk_blend, sum_blend = check_multiwavelength_sed_var(
            blend_mw, bp_rp=1.16, classification="stellar_or_wd_binary"
        )
        self.assertEqual(chk_blend.status, "WARN")
        self.assertEqual(sum_blend["sed_interpretation"], "optical_ir_blend_excess")

        # 5. UV excess -> WARN (hot WD candidate)
        uv_mw = {**clean_mw, "uv": {"galex_matched": True, "fuv_minus_nuv": 0.4, "nuv_minus_g": 2.0}}
        chk_uv, sum_uv = check_multiwavelength_sed_var(uv_mw, bp_rp=0.8, classification="stellar_or_wd_binary")
        self.assertEqual(chk_uv.status, "WARN")
        self.assertEqual(sum_uv["sed_interpretation"], "uv_excess_hot_wd_candidate")

        # 6. X-ray active binary -> WARN
        xray_mw = {**clean_mw, "xray": {"matched": True, "catalog": "eRASS1"}}
        chk_x, sum_x = check_multiwavelength_sed_var(xray_mw, bp_rp=0.7, classification="stellar_or_wd_binary")
        self.assertEqual(chk_x.status, "WARN")
        self.assertEqual(sum_x["sed_interpretation"], "xray_active_binary")

        # 7. Eclipsing binary -> WARN on luminous binary, FAIL on dark compact candidate
        eb_mw = {**clean_mw, "variability": {"is_eclipsing_binary": True}}
        chk_eb_lum, sum_eb_lum = check_multiwavelength_sed_var(
            eb_mw, bp_rp=0.7, classification="stellar_or_wd_binary"
        )
        self.assertEqual(chk_eb_lum.status, "WARN")
        self.assertEqual(sum_eb_lum["sed_interpretation"], "eclipsing_binary_detected")

        chk_eb_dark, sum_eb_dark = check_multiwavelength_sed_var(
            eb_mw, bp_rp=0.7, classification="dark_compact_candidate"
        )
        self.assertEqual(chk_eb_dark.status, "FAIL")
        self.assertEqual(sum_eb_dark["sed_interpretation"], "eclipsing_binary_detected")


class TestDiscoveryDaemon(unittest.TestCase):
    def test_daemon_one_cycle_smoke_and_heartbeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            status_path = root / "results" / "daemon_status.json"
            cfg = DaemonConfig(
                db_path=root / "discoveries.db",
                raw_dir=root / "raw",
                results_dir=root / "results",
                budget_seconds=0.0,
                max_cycles=1,
                sleep_seconds=0.0,
                workers=1,
                fetch_live_metadata=False,
                status_path=status_path,
            )
            summaries = run_daemon(cfg)
            self.assertEqual(len(summaries), 1)
            self.assertTrue(status_path.exists())
            hb = json.loads(status_path.read_text(encoding="utf-8"))
            self.assertEqual(hb["state"], "stopped")
            self.assertEqual(hb["cycle"], 1)
            self.assertIsNone(hb["last_error"])


if __name__ == "__main__":
    unittest.main()
