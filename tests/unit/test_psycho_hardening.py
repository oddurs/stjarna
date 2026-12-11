"""Unit tests for Python psycho-pass hardening: numerical guards, ADQL validation, RA wrap-around, and atomic writes."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from starnoodle.export import _atomic_write_text
from starnoodle.solvers.kepler import astrometric_mass_function, companion_mass
from starnoodle.sources import gaia_tap, http, simbad


class TestPsychoHardening(unittest.TestCase):
    def test_kepler_mass_function_and_companion_mass_invalid_inputs(self):
        # Valid scalar baseline
        fm = astrometric_mass_function(a0_mas=1.0, plx_mas=5.0, period_days=365.25)
        self.assertTrue(np.isfinite(fm) and fm > 0.0)

        # Invalid scalar inputs raise ValueError
        for kwargs in (
            {"a0_mas": 1.0, "plx_mas": 0.0, "period_days": 100.0},
            {"a0_mas": 1.0, "plx_mas": -2.0, "period_days": 100.0},
            {"a0_mas": 1.0, "plx_mas": 5.0, "period_days": 0.0},
            {"a0_mas": 1.0, "plx_mas": 5.0, "period_days": -10.0},
            {"a0_mas": -0.5, "plx_mas": 5.0, "period_days": 100.0},
            {"a0_mas": np.nan, "plx_mas": 5.0, "period_days": 100.0},
            {"a0_mas": 1.0, "plx_mas": np.inf, "period_days": 100.0},
        ):
            with self.assertRaises(ValueError):
                astrometric_mass_function(**kwargs)

        # Array inputs return NaN on invalid elements and finite values on valid elements
        arr_fm = astrometric_mass_function(
            a0_mas=np.array([1.0, 1.0, -1.0, np.nan]),
            plx_mas=np.array([5.0, 0.0, 5.0, 5.0]),
            period_days=np.array([365.25, 365.25, 365.25, 365.25]),
        )
        self.assertTrue(np.isfinite(arr_fm[0]))
        self.assertTrue(np.isnan(arr_fm[1]))
        self.assertTrue(np.isnan(arr_fm[2]))
        self.assertTrue(np.isnan(arr_fm[3]))

        # companion_mass rejects NaN/inf inputs
        for kwargs in (
            {"f_m": np.nan, "m1": 1.0},
            {"f_m": np.inf, "m1": 1.0},
            {"f_m": 0.5, "m1": np.nan},
            {"f_m": 0.5, "m1": 1.0, "f_m_err": np.nan},
            {"f_m": 0.5, "m1": 1.0, "m1_err": np.inf},
        ):
            with self.assertRaises(ValueError):
                companion_mass(**kwargs)

    def test_gaia_tap_adql_validation_and_empty_csv_handling(self):
        # Reject non-positive source_id and SQL injection identifiers
        with self.assertRaises(ValueError):
            gaia_tap.fetch_published_orbit(0)
        with self.assertRaises(ValueError):
            gaia_tap.fetch_published_orbit(-42)
        with self.assertRaises(ValueError):
            gaia_tap.fetch_published_orbit(12345, table="nss_two_body_orbit; DROP TABLE users")
        with self.assertRaises(ValueError):
            gaia_tap.fetch_published_orbit(12345, columns=("period", "1=1; --"))

        # Blank/whitespace TAP response returns empty DataFrame cleanly
        with mock.patch("starnoodle.sources.gaia_tap.http_fetch", return_value=b"   \n\n"):
            df = gaia_tap.tap_query("SELECT TOP 1 source_id FROM gaiadr4.gaia_source")
        self.assertIsInstance(df, pd.DataFrame)
        self.assertTrue(df.empty)

    def test_simbad_ra_meridian_wrap_around_and_coord_validation(self):
        # Target at RA=359.999 deg, Dec=0.0 deg; SIMBAD hit at RA=0.001 deg, Dec=0.0 deg (~7.2" away)
        cone_df = pd.DataFrame(
            [
                {
                    "main_id": "HD 999999",
                    "otype_txt": "SB*",
                    "sp_type": "G2V",
                    "ra": 0.001,
                    "dec": 0.0,
                }
            ]
        )

        def fake_simbad_tap(adql: str, **_kwargs) -> pd.DataFrame:
            if "CIRCLE(" in adql:
                return cone_df.copy()
            return pd.DataFrame(columns=["source_id", "main_id", "otype_txt", "sp_type"])

        with mock.patch("starnoodle.sources.simbad._simbad_tap_query", side_effect=fake_simbad_tap):
            out = simbad.crossmatch_simbad_batch(
                [{"source_id": 555001, "ra": 359.999, "dec": 0.0}],
                radius_arcsec=10.0,
            )

        self.assertIn(555001, out)
        self.assertEqual(out[555001]["main_id"], "HD 999999")
        self.assertTrue(out[555001]["known_binary"])

        # Non-finite or out-of-range coordinates must never reach ADQL CIRCLE(...)
        with mock.patch("starnoodle.sources.simbad._simbad_tap_query", return_value=pd.DataFrame()) as mock_q:
            out_bad = simbad.crossmatch_simbad_batch(
                [
                    {"source_id": 555002, "ra": float("nan"), "dec": 0.0},
                    {"source_id": 555003, "ra": 400.0, "dec": 95.0},
                ],
                radius_arcsec=5.0,
            )
        for call in mock_q.call_args_list:
            self.assertNotIn("CIRCLE(", call.args[0])
        self.assertIsNone(out_bad[555002]["main_id"])
        self.assertIsNone(out_bad[555003]["main_id"])

        with self.assertRaises(ValueError):
            simbad.crossmatch_simbad_batch([{"source_id": 1, "ra": 10.0, "dec": 0.0}], radius_arcsec=-1.0)

    def test_finite_float_and_atomic_write_text(self):
        self.assertEqual(http.finite_float("3.14"), 3.14)
        self.assertEqual(http.finite_float(0), 0.0)
        for bad in (None, "", "nan", "inf", "-inf", float("nan"), float("inf"), "not-a-number"):
            self.assertIsNone(http.finite_float(bad))

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "nested" / "payload.json"
            _atomic_write_text(target, '{"v": 1}\n')
            self.assertEqual(target.read_text(encoding="utf-8"), '{"v": 1}\n')
            _atomic_write_text(target, '{"v": 2}\n')
            self.assertEqual(target.read_text(encoding="utf-8"), '{"v": 2}\n')
            # No leftover temp files in parent directory
            self.assertEqual([p.name for p in target.parent.iterdir()], ["payload.json"])


if __name__ == "__main__":
    unittest.main()
