"""Unit tests for survey designations (BH-xxx), custom discovery naming, and export round-trips."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd
from astropy.io.votable import parse as parse_votable
from astropy.table import Table

from starnoodle import DiscoveryCatalog
from starnoodle.export import export_paper_bundle


def _insert_vetted_fit(
    cat: DiscoveryCatalog,
    *,
    source_id: int,
    tier: str,
    verification_status: str,
    dbic_vs_jerk: float,
    period: float = 120.0,
    simbad_name: str | None = None,
) -> None:
    """Insert a minimal vetted discovery row directly into targets + fits for fast unit testing."""
    cat.enqueue(
        "hunt",
        pd.DataFrame(
            [{"source_id": source_id, "ra": 120.0, "dec": -15.0, "parallax": 5.0, "phot_g_mean_mag": 10.5, "m1": 1.0}]
        ),
    )
    result_payload = {
        "period": period,
        "period_error": 0.1,
        "eccentricity": 0.12,
        "eccentricity_error": 0.02,
        "t_periastron": 50.0,
        "t_periastron_error": 1.0,
        "semi_major_axis": 0.85,
        "semi_major_axis_error": 0.01,
        "inclination": 75.0,
        "inclination_error": 1.2,
        "arg_periastron": 40.0,
        "arg_periastron_error": 3.0,
        "pos_ascending_node": 110.0,
        "pos_ascending_node_error": 2.0,
        "parallax": 5.0,
        "parallax_error": 0.02,
        "pmra": -5.0,
        "pmra_error": 0.02,
        "pmdec": 3.0,
        "pmdec_error": 0.02,
        "mass_function": 0.15,
        "mass_function_error": 0.01,
        "jitter": 0.01,
        "rms_mas": 0.04,
        "single_star_rms_mas": 0.5,
        "n_transits": 80,
        "n_ccd_kept": 700,
        "n_ccd_total": 720,
        "tuwe_single": 10.0,
        "tuwe_orbit": 1.15,
        "dbic": dbic_vs_jerk + 50.0,
        "dbic_vs_single": dbic_vs_jerk + 20.0,
        "dbic_vs_accel": dbic_vs_jerk + 10.0,
        "dbic_vs_jerk": dbic_vs_jerk,
        "max_phase_gap": 0.08,
        "n_cycles": 15.0,
        "significance": 85.0,
        "alias_dbic": 200.0,
        "m2_min": 0.9,
        "m2_min_error": 0.04,
    }
    verification_payload = {
        "overall_status": verification_status,
        "n_pass": 7 if verification_status == "PASS" else 6,
        "n_warn": 1 if verification_status == "WARN" else 0,
        "n_fail": 1 if verification_status == "FAIL" else 0,
        "checks": [],
    }
    with cat._connect() as conn:
        if simbad_name is not None:
            conn.execute(
                "UPDATE targets SET simbad_id = ?, simbad_otype = 'Star' WHERE source_id = ?",
                (simbad_name, source_id),
            )
        conn.execute(
            """
            INSERT INTO fits (
                source_id, mode, passed, tier, classification, rv_confirmed,
                loto_max_sigma, loto_max_dp_rel, loto_max_de,
                result_json, reasons_json, verification_json, data_signature, fitted_at
            ) VALUES (?, 'astro', 1, ?, 'stellar_or_wd_binary', 0, 0.4, 0.001, 0.01, ?, '[]', ?, 'sig', '2026-12-11T00:00:00Z')
            """,
            (source_id, tier, json.dumps(result_payload), json.dumps(verification_payload)),
        )


class TestDesignationsAndNaming(unittest.TestCase):
    def test_assign_designations_ordering_idempotency_and_stability(self):
        with tempfile.TemporaryDirectory() as tmp:
            cat = DiscoveryCatalog(Path(tmp) / "desig.db", data_dir=Path(tmp))
            _insert_vetted_fit(cat, source_id=1001, tier="VERIFIED", verification_status="PASS", dbic_vs_jerk=900.0)
            _insert_vetted_fit(cat, source_id=1002, tier="GOLD", verification_status="WARN", dbic_vs_jerk=400.0)
            _insert_vetted_fit(cat, source_id=1003, tier="GOLD", verification_status="PASS", dbic_vs_jerk=300.0)

            first = cat.assign_designations()
            self.assertEqual(first, {1003: "BH-001", 1002: "BH-002", 1001: "BH-003"})

            # Strictly idempotent on repeated call
            second = cat.assign_designations()
            self.assertEqual(second, first)

            # Adding a higher-ranked GOLD/PASS discovery later must NEVER renumber existing BH-001..BH-003
            _insert_vetted_fit(cat, source_id=1004, tier="GOLD", verification_status="PASS", dbic_vs_jerk=9999.0)
            third = cat.assign_designations()
            self.assertEqual(third[1003], "BH-001")
            self.assertEqual(third[1002], "BH-002")
            self.assertEqual(third[1001], "BH-003")
            self.assertEqual(third[1004], "BH-004")

            with self.assertRaises(ValueError):
                cat.assign_designations(prefix="BH-BAD!")

    def test_set_custom_name_validation_update_and_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            cat = DiscoveryCatalog(Path(tmp) / "names.db", data_dir=Path(tmp))
            _insert_vetted_fit(cat, source_id=2001, tier="GOLD", verification_status="PASS", dbic_vs_jerk=500.0)
            cat.assign_designations()

            # Set with leading/trailing whitespace
            res = cat.set_custom_name(2001, "  Noodle Prime  ")
            self.assertEqual(res, {"source_id": 2001, "designation": "BH-001", "custom_name": "Noodle Prime"})

            # Update and override designation
            res2 = cat.set_custom_name(2001, "Alpha Noodle", designation="BH-777")
            self.assertEqual(res2, {"source_id": 2001, "designation": "BH-777", "custom_name": "Alpha Noodle"})

            # Empty string clears custom_name to None while keeping designation intact
            res3 = cat.set_custom_name(2001, "   ")
            self.assertEqual(res3, {"source_id": 2001, "designation": "BH-777", "custom_name": None})

            # Explicit None clears custom_name
            cat.set_custom_name(2001, "Temp Name")
            res4 = cat.set_custom_name(2001, None)
            self.assertIsNone(res4["custom_name"])

            # Validation failures
            with self.assertRaises(ValueError):
                cat.set_custom_name(2001, "x" * 65)
            with self.assertRaises(ValueError):
                cat.set_custom_name(2001, "Bad\nName")
            with self.assertRaises(ValueError):
                cat.set_custom_name(2001, "Bell\x07Name")
            with self.assertRaises(KeyError):
                cat.set_custom_name(999999999, "Ghost")

    def test_designation_and_custom_name_roundtrip_in_paper_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cat = DiscoveryCatalog(root / "export.db", data_dir=root)
            _insert_vetted_fit(
                cat,
                source_id=3001,
                tier="GOLD",
                verification_status="PASS",
                dbic_vs_jerk=600.0,
                simbad_name="HD 47579",
            )
            _insert_vetted_fit(
                cat,
                source_id=3002,
                tier="VERIFIED",
                verification_status="WARN",
                dbic_vs_jerk=350.0,
            )
            cat.assign_designations()
            cat.set_custom_name(3001, "Vega's Cousin")

            json_path = root / "discoveries.json"
            md_path = root / "discoveries.md"
            cat.export_report(json_path=json_path, md_path=md_path)

            payload = json.loads(json_path.read_text(encoding="utf-8"))
            by_id = {int(d["source_id"]): d for d in payload["discoveries"]}
            self.assertEqual(by_id[3001]["designation"], "BH-001")
            self.assertEqual(by_id[3001]["custom_name"], "Vega's Cousin")
            self.assertEqual(by_id[3002]["designation"], "BH-002")
            self.assertIsNone(by_id[3002]["custom_name"])

            paper_dir = root / "paper"
            export_paper_bundle(cat, paper_dir)

            ecsv = Table.read(paper_dir / "discoveries.ecsv", format="ascii.ecsv")
            ecsv_by_id = {int(row["source_id"]): row for row in ecsv}
            self.assertEqual(str(ecsv_by_id[3001]["designation"]), "BH-001")
            self.assertEqual(str(ecsv_by_id[3001]["custom_name"]), "Vega's Cousin")
            self.assertEqual(str(ecsv_by_id[3002]["designation"]), "BH-002")

            vot = parse_votable(paper_dir / "discoveries.vot").get_first_table().to_table()
            vot_by_id = {int(row["source_id"]): row for row in vot}
            self.assertEqual(str(vot_by_id[3001]["designation"]), "BH-001")
            self.assertEqual(str(vot_by_id[3001]["custom_name"]), "Vega's Cousin")
            self.assertEqual(str(vot_by_id[3002]["designation"]), "BH-002")

            tex = (paper_dir / "discoveries_table.tex").read_text(encoding="utf-8")
            self.assertIn("BH-001", tex)
            self.assertIn("BH-002", tex)
            self.assertIn("Vega's Cousin", tex)


if __name__ == "__main__":
    unittest.main()
