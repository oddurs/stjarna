# Which discoveries can Stjarna defend?

Review of `79de09e` on 12 December 2026. External links were checked on that date.

**First separate evidence from coverage.** Stjarna can report a passing velocity check without testing velocities. It can also report an unmodeled source when every catalog request failed. Increasing the search volume first would scale both ambiguities.

## What comparable searches measure

| Effort | Published method | Practice to adopt |
| --- | --- | --- |
| [GaiaUnlimited's DR3 velocity sample](https://gaiaunlimited.readthedocs.io/en/latest/notebooks/constructing_SelectionFunctions.html) | Estimates the fraction of a parent sample that enters a subsample, conditional on observables. | Record counts from the parent query through epoch availability, successful fits, vetting and follow-up. A recovery fraction among downloaded targets describes only that subset. |
| [El-Badry et al.](https://arxiv.org/abs/2411.00088) and [gaiamock](https://github.com/kareemelbadry/gaiamock) | Simulate individual scans, competing models and final cuts. Marginally resolved pairs generate spurious DR3 orbits. [Holl et al.](https://arxiv.org/abs/2212.11971) trace false periods to scan-angle dependence. | Test the full search on real cadence and scan angles with unresolved and marginally resolved neighbors. Recalibrate for DR4 and Stjarna's own cuts. |
| [Gaia BH1](https://arxiv.org/abs/2209.06833) | Follow-up radial velocities (RVs) constrained a minimum companion mass independently. Spectroscopy limited the light from a second star. The joint fit refined the mass. | Show which evidence survives removing the discovery measurements. Test luminous multiples and blends before assigning a dark companion. |

These studies address different questions. A highly recoverable signal can still trace a blend. A secure orbit can already be published.

## What the current pipeline records

### Coverage and novelty

[Velocity consistency](../../starnoodle/verify.py#L783-L792) returns PASS with value N/A when neither joint velocities nor a single-lined spectroscopic orbit (SB1) is available. The [unit test](../../tests/unit/test_verify_engine.py#L223-L235) requires that behavior. In the [seven reassessments](../../results/run-2026-12-12/reassessment/README.md), two had N/A. One of those, 1741667001544338176, passed overall. A published Gaia SB1 comparison also shares a survey with the discovery measurements.

The [batch filter](../../starnoodle/sources/gaia_tap.py#L305-L345) checks three tables. The [publication classifier](../../starnoodle/sources/verify_catalogs.py#L214-L305) checks five and skips nontransient service errors. In an offline probe, replacing its TAP query with a mock raising `GaiaServiceError("HTTP 400", transient=False)` for each call gave five failures and `UNMODELED` for source 1.

The [16-table audit](../../results/run-2026-12-12/audit/README.md) found multiple-orbit entries for nine of ten apparent acceleration-only sources. The tenth has a resolved companion. A catalog row establishes a prior record. The period, its uncertainty, the component and the observable determine whether the record explains the signal.

### Where a second signal can disappear

[Hunt](../../starnoodle/hunt.py#L384-L441) already tries an acceleration extension on some rejected fits. The [catalog residual search](../../starnoodle/catalog.py#L339-L345) requires a passing GOLD or VERIFIED primary. Numerical errors also leave the score empty. The retained 12 December database yielded these counts in read-only mode.

```sql
SELECT mode, passed, count(*), count(residual_2nd_dbic)
FROM fits GROUP BY mode, passed;
```

| Primary outcome | Fits | Stored residual scores |
| --- | ---: | ---: |
| Passed | 38 | 28 |
| Rejected with fit | 60 | 0 |
| Fit error | 3 | 0 |

The [offline scan](../../results/creative-2026-12-12/README.md) found four residual passes among 98 usable fits. All four came from rejections. One recovered a known 50.226-day SB1. The 94-day lead depends on blend-flagged velocities and has a plausible 94.5-day alias. These are selected examples, so the yield cannot predict survey purity.

The [orbit fitter](../../starnoodle/solvers/astrometry.py#L465-L507) defaults to three-sigma clipping within and across transits. [BH-018](../../results/creative-2026-12-12/physics/README.md) retained 89 of 102 transit averages in its old fit. A separate analysis placed all 15 large residuals among 22 predicted dimmings. The overlap with the 13 omitted points is unknown. With [external optical timing](../../results/deep-2026-12-12/README.md), a joint model reduced pooled five-block prediction error from 0.3584 to 0.0675 mas. The positions still come from Gaia.

### Resume and provenance

The [daemon](../../starnoodle/daemon.py#L60-L99) screens before attaching missing stellar data. The [signature](../../starnoodle/catalog.py#L148-L167) uses paths, sizes, modification times, flags and a version literal. It omits stellar inputs and vetting criteria. [Errors retain the signature](../../starnoodle/catalog.py#L373-L390). An [unchanged signature skips the job](../../starnoodle/catalog.py#L778-L790). The [batch write](../../starnoodle/catalog.py#L820-L854) waits for all outcomes and updates a changed fit without clearing prior posterior or verification fields. These paths risk missed retries, lost work on interruption and stale downstream evidence. The review did not establish stale values in the retained database.

## Proposed acceptance tests in priority order

1. **Separate claim, coverage and prior status.** Track each check as pass, warning, failure, unavailable, inapplicable or error. Record the data source and reuse of measurements. Replay the seven cases with both N/A entries excluded from tested counts. A failed required query must produce incomplete coverage. Preserve successful empty results separately. Save release, query, UTC time, response hash and identifiers for each table. Test both pair members, aliases across releases, supplementary orbits and 20 Ari's known alternative solution.
2. **Make each stage resumable.** Preserve [harvest backoff and circuit-breaker tests](../../tests/unit/test_catalog_unit.py#L19). Key fit revisions by input hashes, relevant metadata, criteria and solver version. Link downstream records to that revision. Interrupt after a saved target and resume without repeating it. Retry transient failures within bounds. Retain terminal errors and reasons. Change one stellar input and verify that stale derived quantities disappear from exports until recomputed.
3. **Run a separate residual and eclipse search.** Keep primary verdicts intact. Require a score, explicit exclusion or error for every fit. Save the clipping mask. Compare models on identical transits with training-only refits, time blocks, shifted eclipse phases, scan-angle terms and static or drifting blends. Recover the known SB1 and flag the ambiguous alias. Replay BH-018 and TYC 9353-516-1 as development controls. Reserve unseen systems for evaluation.

### A local release benchmark

Start with the 103 tests discovered at this revision, including [adversarial examples](../../tests/unit/test_verify_engine.py#L340) and [mini-calibration](../../tests/unit/test_academic_publication.py#L210). Freeze the 101-fit manifest, seeds, cut versions and exceptions. The [saved calibration](../../results/paper/calibration.json) recovered 46 of 90 injections. [Recovery](../../starnoodle/benchmark.py#L117-L123) requires vetting, period error below 15% and angular semimajor axis error below 30%. The saved null summary omits fit-success counts. Failed fits currently count as non-passes. Even if all 40 null fits completed, zero passes still permits a 7.22% one-sided 95% upper bound. The [grid](../../starnoodle/benchmark.py#L191-L247) uses one injection cadence and two trials per cell.

Expand across sky position, brightness, crowding, baseline and RV availability. Include annual aliases, eccentric orbits, luminous triples and scan-dependent offsets. Count failures separately. Count a null source once if any branch alerts. Require every eligible branch to finish before certifying the bound; unresolved failures must block the claim or count as possible alerts. Report period and amplitude recovery, interval coverage, false alerts per searched source across all branches, and runtime. Freeze cuts before the held-out run. To support a pooled upper bound below 1% with zero alerts, require at least 299 independent representative nulls under the binomial model. That bound does not transfer to individual strata or estimate contamination among candidates.

Publish **catalog match status** alongside **screened signal**, **candidate after competing models**, and **independently supported interpretation**. Reserve **confirmed** for a named claim with independent evidence that excludes its credible alternatives. Document the literature search separately. A known eclipse can still yield a new motion hypothesis.
