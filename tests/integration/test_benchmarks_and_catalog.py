"""Integration tests on real Gaia DR4 CSVs: CLI, hunt, LOTO, multi-mode DiscoveryCatalog, and SVG export."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import pandas as pd

from starnoodle import (
    ELEMENTS,
    DiscoveryCatalog,
    HuntCandidate,
    JointOrbitResult,
    assign_tier,
    cli,
    compare_with_published,
    fit_joint_orbit,
    fit_orbit,
    format_hunt_report,
    gaia,
    hunt_directory,
    loto_stability,
    published_orbit_residual,
)


class TestRealBenchmarksAndCli(unittest.TestCase):
    def test_cli_json_offline_gaia4_and_bh3(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["gaia4", "bh3", "--no-tap", "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(len(payload), 2)

        g4, bh3 = payload
        self.assertEqual(g4["target"], "gaia4")
        self.assertAlmostEqual(g4["period"], 579.7, delta=5.0)
        self.assertAlmostEqual(g4["jitter"], 0.022, delta=0.005)
        self.assertAlmostEqual(g4["companion_mass"], 0.0107, delta=0.002)

        self.assertEqual(bh3["target"], "bh3")
        self.assertAlmostEqual(bh3["period"], 4400.0, delta=300.0)
        self.assertAlmostEqual(bh3["jitter"], 0.0275, delta=0.005)
        self.assertGreater(bh3["companion_mass"], 30.0)

    def test_cli_csv_path_and_custom_m1(self):
        csv_path = gaia.DEFAULT_RAW_DIR / "1457486023639239296.epoch_astrometry.csv"
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main([str(csv_path), "--no-tap", "--m1", "0.70", "--m1-err", "0.05", "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(len(payload), 1)
        self.assertIn("companion_mass", payload[0])
        self.assertGreater(payload[0]["companion_mass_error"], 0.0)

    def test_compare_with_published_and_residual(self):
        df = gaia.load_epoch_astrometry(1457486023639239296)
        res = fit_orbit(df, max_period=2500.0)
        pub = {k: res.element(k)[0] for k in ELEMENTS}
        for k in ELEMENTS:
            pub[f"{k}_error"] = res.element(k)[1]
        rows, max_pull = compare_with_published(res, pub)
        self.assertEqual(set(rows), set(ELEMENTS))
        self.assertAlmostEqual(max_pull, 0.0, places=10)
        rms = published_orbit_residual(df, pub)
        self.assertAlmostEqual(rms, res.rms_mas, delta=0.005)
        self.assertEqual(set(res.elements_dict()), set(ELEMENTS) | {"mass_function"})
        self.assertIn("mass_function", res.to_dict())

    def test_cli_joint_rv_bh3_offline(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["bh3", "--rv", "--no-tap", "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(len(payload), 1)
        bh3 = payload[0]
        self.assertEqual(bh3["n_rv"], 17)
        self.assertAlmostEqual(bh3["gamma_kms"], -357.1, delta=2.0)
        self.assertAlmostEqual(bh3["pos_ascending_node"], 136.2, delta=1.0)
        self.assertGreater(bh3["companion_mass"], 32.0)
        self.assertAlmostEqual(bh3["semi_amplitude_kms"], 57.5, delta=2.0)
        self.assertGreater(bh3["rv_dbic_vs_const"], 50.0)

    def test_loto_stability_real_12p_and_joint(self):
        df_g4 = gaia.load_epoch_astrometry(1457486023639239296)
        res_g4 = fit_orbit(df_g4, max_period=2500.0)
        loto_g4 = loto_stability(df_g4, res_g4)
        self.assertLess(loto_g4["max_sigma"], 1.5)
        self.assertEqual(loto_g4["n_folds"], 12)
        self.assertEqual(assign_tier(res_g4, passed=True, loto_max_sigma=loto_g4["max_sigma"]), "GOLD")

        df_bh3 = gaia.load_epoch_astrometry(4318465066420528000)
        rv_bh3 = gaia.load_epoch_rv(4318465066420528000)
        res_bh3 = fit_joint_orbit(df_bh3, rv_bh3, max_period=6000.0)
        loto_bh3 = loto_stability(df_bh3, res_bh3, df_rv=rv_bh3)
        self.assertLess(loto_bh3["max_sigma"], 1.5)
        self.assertEqual(
            assign_tier(res_bh3, passed=True, loto_max_sigma=loto_bh3["max_sigma"], rv_confirmed=True), "VERIFIED"
        )


class TestHuntAndCatalogIntegration(unittest.TestCase):
    def test_hunt_directory_with_manifest_and_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = gaia.DEFAULT_RAW_DIR / "1457486023639239296.epoch_astrometry.csv"
            (root / "1457486023639239296.epoch_astrometry.csv").write_bytes(src.read_bytes())
            (root / "999999.epoch_astrometry.csv").write_text(
                "transit_id,obs_time_tcb,obs_time_bary_corr,scan_pos_angle,parallax_factor_al,"
                "centroid_pos_al,centroid_pos_error_al,used_by_agis_al\n"
                "1,236682000000000000,0.0,90.0,0.5,1.2,0.08,true\n"
            )
            (root / "manifest.csv").write_text("source_id,m1\n1457486023639239296,0.644\n")

            cands = hunt_directory(root)
            self.assertEqual(len(cands), 2)
            self.assertIsInstance(cands[0], HuntCandidate)
            self.assertTrue(cands[0].passed)
            self.assertEqual(cands[0].source_id, 1457486023639239296)
            self.assertAlmostEqual(cands[0].m2, 0.0107, delta=0.002)
            self.assertFalse(cands[1].passed)
            self.assertEqual(cands[1].reasons, ("fit_failed",))
            report = format_hunt_report(cands)
            self.assertIn("1 passed, 1 rejected", report)

        with self.assertRaises(FileNotFoundError):
            hunt_directory("/nonexistent/starnoodle/dir")

    def test_cli_hunt_benchmarks_and_hunt_v2_report(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--hunt", str(gaia.DEFAULT_RAW_DIR), "--json"])
        self.assertEqual(rc, 0)
        rows = json.loads(buf.getvalue())
        self.assertEqual(len(rows), 7)
        self.assertTrue(all(r["passed"] for r in rows))

        cands = hunt_directory(gaia.DEFAULT_RAW_DIR, use_rv=True)
        by_sid = {c.source_id: c for c in cands}
        self.assertTrue(by_sid[4318465066420528000].rv_confirmed)
        self.assertTrue(by_sid[4373465352415301632].rv_confirmed)
        self.assertFalse(by_sid[1457486023639239296].rv_confirmed)
        self.assertIsInstance(by_sid[1457486023639239296].result, JointOrbitResult)

        hunt_v2 = gaia.DEFAULT_RAW_DIR / "hunt_v2"
        with tempfile.TemporaryDirectory() as tmp:
            report_path = Path(tmp) / "dossier.md"
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = cli.main(["--hunt", str(hunt_v2), "--rv", "--report", str(report_path)])
            self.assertEqual(rc2, 0)
            md = report_path.read_text()
            for sid in ("5409048316153889792", "5406865785567348480", "1906892022602372480", "2106240558825758336"):
                self.assertIn(sid, md)
            self.assertIn("hierarchical_triple", md)

    def test_cli_fetch_hunt_exoplanet_and_halo_bh_mocked(self):
        exo_df = pd.DataFrame(
            {
                "source_id": [1457486023639239296],
                "ra": [100.0],
                "dec": [20.0],
                "parallax": [13.6],
                "phot_g_mean_mag": [11.5],
                "ruwe": [2.0],
                "astrometric_excess_noise": [0.12],
                "bp_rp": [1.5],
                "m1": [0.644],
            }
        )
        src_g4 = gaia.DEFAULT_RAW_DIR / "1457486023639239296.epoch_astrometry.csv"
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "exo"
            report_path = Path(tmp) / "exo.md"

            def fake_astro(sids, *, dest_dir, **_kwargs):
                dest = Path(dest_dir)
                dest.mkdir(parents=True, exist_ok=True)
                target = dest / f"{int(sids[0])}.epoch_astrometry.csv"
                target.write_bytes(src_g4.read_bytes())
                return {int(sids[0]): target}

            with (
                mock.patch("starnoodle.gaia.query_exoplanet_candidates", return_value=exo_df),
                mock.patch("starnoodle.gaia.fetch_epoch_astrometry_batch", side_effect=fake_astro),
            ):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = cli.main(
                        [
                            "--fetch-hunt",
                            "exoplanet",
                            "--out-dir",
                            str(out_dir),
                            "--limit",
                            "1",
                            "--report",
                            str(report_path),
                        ]
                    )
            self.assertEqual(rc, 0)
            self.assertTrue((out_dir / "manifest.csv").is_file())
            self.assertIn("exoplanet", report_path.read_text())

        halo_df = pd.DataFrame(
            {
                "source_id": [4318465066420528000],
                "ra": [294.8],
                "dec": [14.9],
                "parallax": [1.66],
                "phot_g_mean_mag": [11.2],
                "ruwe": [4.0],
                "astrometric_excess_noise": [0.5],
                "bp_rp": [1.2],
                "m1": [0.807],
                "mh_gspphot": [-2.2],
            }
        )
        src_bh3_a = gaia.DEFAULT_RAW_DIR / "4318465066420528000.epoch_astrometry.csv"
        src_bh3_r = gaia.DEFAULT_RAW_DIR / "4318465066420528000.epoch_rv.csv"
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "halo"
            report_path = Path(tmp) / "halo.md"

            def fake_bh3_a(sids, *, dest_dir, **_kwargs):
                dest = Path(dest_dir)
                dest.mkdir(parents=True, exist_ok=True)
                t = dest / f"{int(sids[0])}.epoch_astrometry.csv"
                t.write_bytes(src_bh3_a.read_bytes())
                return {int(sids[0]): t}

            def fake_bh3_r(sids, *, dest_dir, **_kwargs):
                dest = Path(dest_dir)
                dest.mkdir(parents=True, exist_ok=True)
                t = dest / f"{int(sids[0])}.epoch_rv.csv"
                t.write_bytes(src_bh3_r.read_bytes())
                return {int(sids[0]): t}

            with (
                mock.patch("starnoodle.gaia.query_halo_bh_candidates", return_value=halo_df),
                mock.patch("starnoodle.gaia.fetch_epoch_astrometry_batch", side_effect=fake_bh3_a),
                mock.patch("starnoodle.gaia.fetch_epoch_rv_batch", side_effect=fake_bh3_r),
            ):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = cli.main(
                        [
                            "--fetch-hunt",
                            "halo_bh",
                            "--out-dir",
                            str(out_dir),
                            "--limit",
                            "1",
                            "--report",
                            str(report_path),
                        ]
                    )
            self.assertEqual(rc, 0)
            self.assertIn("dark_companion", report_path.read_text())

    def test_catalog_multimode_idempotency_rv_only_sb1_and_svg_export(self):
        src_g4_a = gaia.DEFAULT_RAW_DIR / "1457486023639239296.epoch_astrometry.csv"
        src_g4_r = gaia.DEFAULT_RAW_DIR / "1457486023639239296.epoch_rv.csv"
        src_bh3_r = gaia.DEFAULT_RAW_DIR / "4318465066420528000.epoch_rv.csv"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / "niche"
            data_dir.mkdir()
            # 1) Gaia-4 astro-only initially; 2) BH3 RV-only (no astro CSV!)
            (data_dir / "1457486023639239296.epoch_astrometry.csv").write_bytes(src_g4_a.read_bytes())
            (data_dir / "4318465066420528000.epoch_rv.csv").write_bytes(src_bh3_r.read_bytes())
            (data_dir / "manifest.csv").write_text(
                "source_id,ra,dec,m1,ipd_gof_harmonic_amplitude\n"
                "1457486023639239296,100.0,20.0,0.644,0.01\n"
                "4318465066420528000,294.8,14.9,0.807,0.01\n"
            )

            cat = DiscoveryCatalog(root / "test.db", data_dir=root)
            self.assertEqual(cat.ingest_directory("test", data_dir), 2)

            s1 = cat.screen(workers=1, use_rv=True, check_triples=True, run_loto=True)
            self.assertEqual((s1["fitted"], s1["skipped"]), (2, 0))
            by_sid = {r["source_id"]: r for r in cat.query_results()}
            self.assertEqual(by_sid[1457486023639239296]["mode"], "astro")
            self.assertEqual(by_sid[1457486023639239296]["tier"], "GOLD")
            self.assertIsNotNone(by_sid[1457486023639239296]["residual_2nd_dbic"])
            # Pure-RV dispatch when only RV CSV is present!
            self.assertEqual(by_sid[4318465066420528000]["mode"], "rv_only")

            # Idempotency: second screen skips both.
            s2 = cat.screen(workers=1, use_rv=True, check_triples=True, run_loto=True)
            self.assertEqual((s2["fitted"], s2["skipped"]), (0, 2))

            # Adding sibling .epoch_rv.csv for Gaia-4 triggers automatic joint refit.
            (data_dir / "1457486023639239296.epoch_rv.csv").write_bytes(src_g4_r.read_bytes())
            s3 = cat.screen(workers=1, use_rv=True, check_triples=True, run_loto=True)
            self.assertEqual((s3["fitted"], s3["skipped"]), (1, 1))
            by_sid3 = {r["source_id"]: r for r in cat.query_results()}
            self.assertEqual(by_sid3[1457486023639239296]["mode"], "joint")

            # Mocked verify_unmodeled + crossmatch_simbad + export_report with SVGs.
            with mock.patch(
                "starnoodle.gaia.verify_unmodeled_batch",
                return_value={1457486023639239296: {"unmodeled": True}, 4318465066420528000: {"unmodeled": False}},
            ):
                cat.verify_unmodeled()
            with mock.patch(
                "starnoodle.gaia.crossmatch_simbad_batch",
                return_value={
                    1457486023639239296: {
                        "main_id": "TYC 1234-5",
                        "otype": "*",
                        "sp_type": "K2V",
                        "known_binary": False,
                    },
                    4318465066420528000: {"main_id": "Gaia BH3", "otype": "SB*", "sp_type": "G", "known_binary": True},
                },
            ):
                cat.crossmatch_simbad()

            md_path = root / "out.md"
            json_path = root / "out.json"
            plots_dir = root / "plots"
            cat.export_report(md_path=md_path, json_path=json_path, plots_dir=plots_dir)
            md = md_path.read_text()
            self.assertIn("NEW (SIMBAD: TYC 1234-5, *)", md)
            self.assertIn("[svg](plots/1457486023639239296.svg)", md)
            ET.parse(plots_dir / "1457486023639239296.svg")
            exported = json.loads(json_path.read_text())
            self.assertGreaterEqual(exported["summary"]["passed"], 1)

    def test_catalog_parallel_workers_parity(self):
        sids = [1457486023639239296, 4318465066420528000]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / "bench"
            data_dir.mkdir()
            for sid in sids:
                src = gaia.DEFAULT_RAW_DIR / f"{sid}.epoch_astrometry.csv"
                (data_dir / f"{sid}.epoch_astrometry.csv").write_bytes(src.read_bytes())

            cat1 = DiscoveryCatalog(root / "w1.db", data_dir=root)
            cat1.ingest_directory("bench", data_dir)
            cat1.screen(workers=1, use_rv=False, check_triples=False, run_loto=True)

            cat2 = DiscoveryCatalog(root / "w2.db", data_dir=root)
            cat2.ingest_directory("bench", data_dir)
            cat2.screen(workers=2, use_rv=False, check_triples=False, run_loto=True)

            r1 = {r["source_id"]: r for r in cat1.query_results()}
            r2 = {r["source_id"]: r for r in cat2.query_results()}
            self.assertEqual(set(r1), set(r2))
            for sid in sids:
                self.assertEqual(r1[sid]["passed"], r2[sid]["passed"])
                self.assertEqual(r1[sid]["tier"], r2[sid]["tier"])
                self.assertAlmostEqual(r1[sid]["period"], r2[sid]["period"], places=6)
                self.assertAlmostEqual(r1[sid]["eccentricity"], r2[sid]["eccentricity"], places=6)
                self.assertAlmostEqual(r1[sid]["loto_max_sigma"], r2[sid]["loto_max_sigma"], places=6)


if __name__ == "__main__":
    unittest.main()
