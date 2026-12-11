"""Fast unit tests for SQLite DiscoveryCatalog (harvest, migration, status, SIMBAD, cycle, multi-mode)."""

from __future__ import annotations

import io
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import pandas as pd

from starnoodle import DiscoveryCatalog, cli, gaia


class TestDiscoveryCatalogUnit(unittest.TestCase):
    def test_catalog_harvest_priority_backoff_permanent_and_circuit_breaker(self):
        base_meta = {
            "ruwe": 3.0,
            "astrometric_excess_noise": 0.4,
            "rv_renormalised_gof": 10.0,
            "ipd_gof_harmonic_amplitude": 0.02,
        }
        s_clean = gaia.score_target_priority(base_meta)
        s_half = gaia.score_target_priority(base_meta, has_astro=True, has_rv=False)
        s_dirty = gaia.score_target_priority({**base_meta, "ipd_gof_harmonic_amplitude": 0.50})
        self.assertGreater(s_half - s_clean, 90.0)
        self.assertLess(s_dirty, s_clean - 30.0)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            niche_dir = root / "hunt"
            niche_dir.mkdir()
            (niche_dir / "1001.epoch_astrometry.csv").write_text("dummy\n")

            cat = DiscoveryCatalog(root / "harv.db", data_dir=root)
            cat.enqueue(
                "hunt",
                pd.DataFrame(
                    [
                        {"source_id": 1001, "ruwe": 2.0, "astrometric_excess_noise": 0.2},
                        {"source_id": 1002, "ruwe": 3.8, "astrometric_excess_noise": 0.45},
                        {"source_id": 1003, "ruwe": 3.4, "astrometric_excess_noise": 0.40},
                        {"source_id": 1004, "ruwe": 3.0, "astrometric_excess_noise": 0.35},
                        {"source_id": 1005, "ruwe": 2.6, "astrometric_excess_noise": 0.30},
                        {"source_id": 1006, "ruwe": 2.2, "astrometric_excess_noise": 0.25},
                    ]
                ),
            )
            cat.ingest_directory("hunt", niche_dir)

            order: list[tuple[str, int]] = []

            def fake_rv(sid, *, dest_dir, **_kwargs):
                order.append(("rv", int(sid)))
                p = Path(dest_dir) / f"{int(sid)}.epoch_rv.csv"
                p.write_text("rv\n")
                return p

            def fake_astro(sid, *, dest_dir, **_kwargs):
                sid = int(sid)
                order.append(("astro", sid))
                if sid == 1002:
                    raise gaia.GaiaServiceError("HTTP 404 Not Found", transient=False)
                raise gaia.GaiaServiceError("Errno 104 Connection reset", transient=True)

            with (
                mock.patch("starnoodle.gaia.fetch_epoch_rv", side_effect=fake_rv),
                mock.patch("starnoodle.gaia.fetch_epoch_astrometry", side_effect=fake_astro),
            ):
                stats = cat.harvest(niche="hunt", use_rv=True, pause=0.0, max_consecutive_errors=3)

            self.assertEqual(order[0], ("rv", 1001))
            self.assertEqual([s for _, s in order], [1001, 1002, 1003, 1004, 1005])
            self.assertEqual(stats["rv_fetched"], 1)
            self.assertEqual(stats["permanent_errors"], 1)
            self.assertEqual(stats["transient_errors"], 3)
            self.assertTrue(stats["circuit_broken"])

            with cat._connect() as conn:
                rows = {r["source_id"]: dict(r) for r in conn.execute("SELECT * FROM targets").fetchall()}
            self.assertEqual(rows[1001]["rv_status"], "ready")
            self.assertEqual(rows[1002]["astro_status"], "unavailable")
            self.assertIsNone(rows[1002]["next_retry_after"])
            for sid in (1003, 1004, 1005):
                self.assertEqual(rows[sid]["astro_status"], "pending")
                self.assertIsNotNone(rows[sid]["next_retry_after"])
            self.assertEqual(rows[1006]["fetch_attempts"], 0)

    def test_bounded_harvest_reserves_one_eligible_new_target_before_rv_retries(self) -> None:
        for bounds in ({"limit": 1}, {"budget_seconds": 60}):
            with self.subTest(bounds=bounds), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                cat = DiscoveryCatalog(root / "queue.db", data_dir=root)
                (root / "1.epoch_astrometry.csv").touch()
                (root / "6.epoch_astrometry.csv").touch()
                cat.ingest_directory("hunt", root)
                cat.enqueue("other", pd.DataFrame([{"source_id": 2, "ruwe": 6.0}]))
                cat.enqueue(
                    "hunt",
                    pd.DataFrame(
                        [
                            {"source_id": 3, "ruwe": 5.0},
                            {"source_id": 4, "ruwe": 2.0},
                            {"source_id": 5, "ruwe": 3.0},
                        ]
                    ),
                )
                with cat._connect() as conn:
                    conn.execute("UPDATE targets SET next_retry_after='2999-01-01' WHERE source_id=3")

                with (
                    mock.patch.object(
                        gaia, "fetch_epoch_astrometry", return_value=root / "5.epoch_astrometry.csv"
                    ) as astro,
                    mock.patch.object(
                        gaia, "fetch_epoch_rv", side_effect=gaia.GaiaServiceError("timeout", transient=True)
                    ) as rv,
                ):
                    stats = cat.harvest(niche="hunt", pause=0, max_consecutive_errors=2, **bounds)

                self.assertEqual(stats["astro_fetched"], 1)
                self.assertEqual(astro.call_args.args[0], 5)
                expected_rv = [5] if "limit" in bounds else [5, 1]
                self.assertEqual([call.args[0] for call in rv.call_args_list], expected_rv)
                self.assertEqual(stats["circuit_broken"], "budget_seconds" in bounds)

    def test_catalog_schema_auto_migration_all_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy.db"
            conn = sqlite3.connect(db_path)
            try:
                conn.executescript(
                    """
                    CREATE TABLE targets (
                        source_id INTEGER PRIMARY KEY,
                        niche TEXT NOT NULL,
                        ra REAL, dec REAL, parallax REAL, phot_g_mean_mag REAL, bp_rp REAL,
                        ruwe REAL, astrometric_excess_noise REAL, ipd_gof_harmonic_amplitude REAL,
                        m1 REAL, teff_gspphot REAL, astro_path TEXT, rv_path TEXT,
                        astro_status TEXT NOT NULL DEFAULT 'pending',
                        rv_status TEXT NOT NULL DEFAULT 'pending',
                        fetch_attempts INTEGER NOT NULL DEFAULT 0,
                        last_error TEXT, nss_verified INTEGER, updated_at TEXT NOT NULL
                    );
                    CREATE TABLE fits (
                        source_id INTEGER PRIMARY KEY REFERENCES targets(source_id),
                        mode TEXT NOT NULL, passed INTEGER NOT NULL, tier TEXT NOT NULL,
                        classification TEXT, rv_confirmed INTEGER NOT NULL DEFAULT 0,
                        loto_max_sigma REAL, loto_max_dp_rel REAL, loto_max_de REAL,
                        result_json TEXT, reasons_json TEXT NOT NULL,
                        data_signature TEXT NOT NULL, fitted_at TEXT NOT NULL
                    );
                    INSERT INTO targets (source_id, niche, ruwe, updated_at) VALUES (42, 'old', 2.5, '2026-01-01T00:00:00Z');
                    """
                )
                conn.commit()
            finally:
                conn.close()

            cat = DiscoveryCatalog(db_path, data_dir=tmp)
            with cat._connect() as c:
                t_cols = {r["name"] for r in c.execute("PRAGMA table_info(targets)").fetchall()}
                f_cols = {r["name"] for r in c.execute("PRAGMA table_info(fits)").fetchall()}
                row = c.execute("SELECT priority_score, next_retry_after FROM targets WHERE source_id=42").fetchone()
            for col in (
                "priority_score",
                "next_retry_after",
                "simbad_id",
                "simbad_otype",
                "simbad_sp_type",
                "simbad_known_binary",
                "sb1_period",
                "sb1_eccentricity",
                "sb1_t_periastron",
                "sb1_k1",
                "sb1_mass_function",
            ):
                self.assertIn(col, t_cols)
            for col in ("sb1_metadata_json", "dilution_ratio", "m2_dyn_msun", "residual_2nd_dbic"):
                self.assertIn(col, f_cols)
            self.assertIsNotNone(row["priority_score"])
            self.assertIsNone(row["next_retry_after"])

    def test_catalog_cycle_and_status_mocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "cycle.db"
            cat = DiscoveryCatalog(db_path, data_dir=root)
            cat.enqueue(
                "hunt_sb1_compact",
                pd.DataFrame(
                    [
                        {
                            "source_id": 9001,
                            "ra": 100.0,
                            "dec": 20.0,
                            "m1": 1.2,
                            "sb1_period": 340.0,
                            "sb1_eccentricity": 0.25,
                            "sb1_t_periastron": 50.0,
                            "sb1_k1": 25.0,
                            "sb1_mass_function": 0.5,
                        }
                    ]
                ),
            )
            with (
                mock.patch.object(
                    cat, "harvest", return_value={"astro_fetched": 0, "rv_fetched": 0, "circuit_broken": False}
                ) as m_harv,
                mock.patch.object(
                    cat, "screen", return_value={"fitted": 0, "skipped": 0, "passed": 0, "failed": 0}
                ) as m_scr,
                mock.patch.object(cat, "verify_unmodeled", return_value={}) as m_ver,
                mock.patch.object(cat, "crossmatch_simbad", return_value={}) as m_sim,
            ):
                out = cat.cycle(
                    budget_seconds=10.0,
                    workers=1,
                    md_path=root / "out.md",
                    json_path=root / "out.json",
                )
            m_harv.assert_called_once()
            m_scr.assert_called_once()
            m_ver.assert_called_once()
            m_sim.assert_called_once()
            self.assertIn("harvest", out)
            self.assertTrue((root / "out.md").is_file())
            self.assertTrue((root / "out.json").is_file())

            summ = cat.summary()
            self.assertEqual(summ["totals"]["total"], 1)
            self.assertEqual(summ["totals"]["queued"], 1)
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main(["--db", str(db_path), "--status"])
            self.assertEqual(rc, 0)
            self.assertIn("hunt_sb1_compact", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
