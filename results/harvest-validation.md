# Bounded harvest validation

The local queue contained 44 targets awaiting both astrometry and radial velocities (RV). Priority scores placed 56 RV requests ahead of the first new target. A small target limit or repeated RV timeouts could stop the harvest before any new target received astrometry.

## Scope

When RV is enabled and the caller supplies a target limit or time budget, the first slot goes to the highest-priority eligible target with both products pending and zero fetch attempts. Niche and retry filters apply first. The remaining slots keep the previous priority order. Unbounded harvests and astrometry-only harvests keep their previous order.

The reservation ends when no eligible unattempted targets remain. A successful download still depends on the archive. The change leaves scientific thresholds unchanged.

## Checks

I ran the catalog tests before and after the change.

```sh
python -m unittest discover -s tests/unit -p test_catalog_unit.py
```

With simulated RV timeouts, the new regression failed for both `limit=1` and `budget_seconds=60`. Each case reported `AssertionError: 0 != 1` for the count of astrometry downloads.

```text
Ran 4 tests in 0.022s

FAILED (failures=2)
```

After the change, each case fetched astrometry for one eligible new target.

```text
Ran 4 tests in 0.021s

OK
```

I ran `scripts/agent check` with local copies of the benchmark CSV files. The command exited with status 0. Selected output follows.

```text
44 files already formatted
All checks passed!
Success: no issues found in 27 source files
Ran 99 tests in 100.470s

OK (skipped=1)
✓ Compiled successfully in 9.0s
✓ Generating static pages (3/3)
```

The paper export test required a local catalog. I copied the database from a read-only connection and reran the skipped test in the worktree.

```sh
sqlite3 -readonly "$HOME/Code/starnoodle/data/discoveries.db" ".backup data/discoveries.db"
python -m unittest discover -s tests/unit -p test_academic_publication.py -k test_export_paper_bundle -v
```

```text
test_export_paper_bundle_aastex_bibtex_ecsv_votable_provenance (test_academic_publication.TestAcademicPublicationUnit.test_export_paper_bundle_aastex_bibtex_ecsv_votable_provenance) ... ok

Ran 1 test in 0.114s

OK
```

`git diff --check` exited with status 0 and printed no output. These checks tested scheduling and used local data. They established no new discoveries.
