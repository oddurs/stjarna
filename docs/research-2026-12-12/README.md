# A research strategy for reliable discoveries

**Make each claim testable before increasing the search volume.** The next
release should distinguish missing evidence from a passed test, retain
competing orbital solutions and measure recovery across the full search.
The most useful new direction is a calibrated eclipse-motion search with
independent light curves.

This review follows the [deep discovery run](../../results/deep-2026-12-12/README.md)
merged in [PR 11](https://github.com/oddurs/stjarna/pull/11). It audits
`79de09ec76b92919db9a02a1928d07807b3ee394` on 12 December 2026.
The work below is a proposed implementation sequence. The review adds
research and benchmark metadata. It does not repair the runtime gaps,
change candidate tiers or establish a new confirmed system.

## What the comparison changed

| Evidence | Consequence | Detailed review |
| --- | --- | --- |
| Gaia already publishes an orbital variability-induced motion model (VIMO). Its 200 catalog entries provide a real comparison sample. | Do not present the motion equation as new. Test the value of independent eclipse timing and signals outside the published selection. | [Eclipse models and benchmark](eclipse.md) |
| orbitize! has a DR4 along-scan forward model; orvara and The Joker address different data and inference problems. | Cross-check predictions on identical measurements. Adapt nuisance-parameter treatment and broad alias searches. Do not assume their likelihoods are interchangeable. | [Orbit inference](inference.md) |
| Stjarna leaves periodic posterior parameters unrestricted and initializes sampling around one solution. | A narrow interval is conditional on the local solution. Define proper priors and test alternate modes before assigning global probabilities. | [Orbit inference](inference.md) |
| Missing RV evidence can count as PASS. Five failed catalog queries can produce UNMODELED. | Separate scientific outcomes from coverage and service errors. A failed request cannot establish absence. | [Discovery validation](validation.md) |
| All four residual passes in the recent offline scan came from rejected primary fits. | Make residual and eclipse searches explicit branches with their own calibration. Keep the primary verdict. | [Discovery validation](validation.md) |
| The lock file exists, but CI ignores it and runs only the fast suite. | Reproduce the environment and run deterministic science fixtures on every change. Publish the full release check. | [Reproducibility](reproducibility.md) |

The deep run supports two motion candidates. BH-018 has independent optical
and infrared eclipse timing. TYC 9353-516-1 has strong time-block prediction
improvement. Neither has resolved component identities or complete novelty
evidence. The weaker third system and weak or negative comparisons remain useful tests.

## Implementation sequence

Each row is a separate branch and pull request. Dependencies refer to the
work-package IDs below. Thresholds are proposed acceptance criteria, not
measured performance. Freeze them before the evaluation sample is opened.

| ID and priority | Change and dependencies | Completion evidence |
| --- | --- | --- |
| R1 — first | Separate tested, unavailable, inapplicable and error states in verification and prior-catalog coverage. | Replay the seven reassessments. Both untested RV checks leave tested counts. All-five-query failure yields incomplete coverage. Successful empty responses remain distinct. Catalog, CLI and exports preserve the same states. |
| R2 — first | Define proper posterior priors, retain exact observation masks and preserve RV-distinct node branches. Compare fixed predictions before changing inference. | Full rotations map to one prior state; joint half-turn branches remain distinct. State period bounds, isotropic orientation prior and noise priors. Repeated parameterizations agree within declared Monte Carlo error. Compare dark-companion predictions with orbitize! under matched inputs. |
| R3 — first | Version fit inputs and downstream evidence; checkpoint each target. R1 defines evidence states. | An interrupted run resumes after the last saved target. Changed data, stellar metadata, criteria or model invalidate dependent results. Transient failures retry within limits. Failed refreshes preserve prior valid evidence. |
| R4 — next | Add residual and eclipse search branches with complete outcome accounting. Use R1 and R3. | Each usable primary has a score, exclusion or error. Recover the known residual SB1. Keep the 8-day/94-day alternatives visible. Reproduce the deep controls on identical transits without changing their primary tiers. |
| R5 — next | Support complete Gaia eclipse shapes and a physical comparison model. Use R2 and R4. | Reproduce Gaussian and ellipsoidal terms, fit synthetic multi-band light curves and compare VIMO predictions with published parameters and recovered reference fluxes. Include mass/light cancellation and blended-line cases. |
| R6 — release gate | Calibrate all search branches on frozen positive, null and injection cohorts. Use R1–R5 and the R7 environment and manifest. | Report recovery, false alerts per searched source, interval coverage, failed fits and runtime by cadence and source properties. Run broad mode tests and unseen time-block predictions. Publish complete denominators and uncertainty. |
| R7 — starts with R1 | Lock the execution environment and record complete provenance. Extend CI as each work package lands. | Clean offline replay, explicit skipped counts, mandatory tools, deterministic science fixtures and a full release log. Every published result points to data, configuration and code hashes. |

R1 and R2 are the first implementation units. R3 prevents corrected results
from leaving stale evidence in exports. R4 and R5 then expand discovery
capability. R6 decides whether that expansion is reliable enough to release.

## A benchmark that can reject the method

Keep development and evaluation sources disjoint. Use a deterministic split
of the archived VIMO IDs before fitting them. Balance eclipse morphology,
brightness, period and sky coverage where the available sample permits.
Record missing epochs and reference fluxes. A published VIMO is a positive
comparison label, not independent truth or a complete population sample.

Use BH-018, TYC 9353-516-1, the weaker 4702006058222771072 case, all remaining deep controls (including the weak 997092948579595008 case)
and the ambiguous residual RV source for development.
They have already influenced model choices. They cannot serve as unseen
validation. Add held-out catalog systems, real-cadence nulls and injections
that pass through the same metadata, clipping, search and export paths.

The existing calibration recovered 46 of 90 injections and accepted zero
of 40 nulls. The saved summary does not expose how many null fits failed. Treating
all 40 as completed, representative trials gives a 7.22% one-sided 95%
upper bound under a binomial model. It does not establish a sub-percent false-alert rate.
A proposed release target is an upper bound below 1% across the combined
search. With zero false alerts, that requires at least 299 independent,
representative null trials. This is a pooled minimum. The eclipse branch
proposes 300 independent null systems per major contaminant class, as
specified in [eclipse.md](eclipse.md). Count a source once if any branch
alerts. Require every eligible branch to finish. Unresolved fits block the
bound or count as possible alerts; a crash is not a clean null. Report each
stress class separately. Neither
this bound nor recovery among available epochs estimates candidate purity
or the completeness of the parent sky sample.

Require recovery as well as low false alerts. On paired, frozen injections,
propose a one-sided 95% lower confidence bound on the recovery change above
−5 percentage points versus the existing primary search. Prespecify the
comparison overall and in each major cadence class, with multiplicity
control. Increase the trial count if that precision is unavailable. For
new branches, retain the named known-signal recovery tests and set a
class-specific recovery floor on development injections before evaluating
untouched sources. A benchmark without that floor cannot certify a new
branch. Zero alerts alone is never a release pass.

For uncertainty calibration, use the 1,000-draw experiment specified in
[inference.md](inference.md). For physical mismatch, inject scan-dependent
blends, eccentric short arcs, luminous triples, correlated errors and
unmodeled eclipse shapes. Count a fit failure as a recorded outcome.
Choose broad priors and cuts on development data. Freeze them before the
final experiment. If performance misses a target, retain the result and
revise the model on a new development cycle.

## What to adopt, adapt and defer

Keep Stjarna's fast variable-projection search, transit bookkeeping and
small runtime dependency set. Use external solvers as optional reference
environments first. A package enters production only after a matched-data
experiment shows a scientific benefit, acceptable runtime and maintainable
installation. Record its version and license before integration.

Use orbitize! for a forward-model comparison, The Joker for sparse RV
aliases, and orvara for lessons about nuisance parameters and catalog
covariance. Use ellc for fast physical eclipse experiments. Reserve PHOEBE
for finalists whose geometry, surface effects or passbands need more detail.
Use GaiaUnlimited's selection accounting and gaiamock's simulation approach
to design experiments; recalibrate both to the actual DR4 inputs and cuts.
The linked reviews document the sources and limits of each comparison.

Defer a wholesale sampler replacement, a population-rate claim and a large
new catalog release. The current data do not justify those steps before
R1–R6. More sampler steps alone cannot repair an improper target or reveal
modes that the initialization never reaches.

## Evidence needed for the leading physical claims

For BH-018, obtain time-resolved spectra that separate the possible line
sources. Compare the observed velocities with the opposing component
predictions from the deep run. Measure new eclipse epochs in a stated time
system to test the predicted light-travel delay without reusing the Gaia
centroids that suggested it. Resolve the optical/infrared shape differences
with physical multi-band models and blend checks.

For TYC 9353-516-1, use independent timing and component velocities to test
the inferred near cancellation of mass and light fractions. A tiny
photocentre orbit does not imply a tiny physical orbit in this regime.
Complete source-ID, alternate-name, component and period searches before
making a novelty claim. A known eclipsing binary can still contain an
unpublished motion signal.

A release is successful when its claims survive these stated tests and its
limits are visible. Confirmation still depends on observations that the
current archive does not provide.

## Review verification

The full repository check exited 0 on the research branch:

```text
44 files already formatted
All checks passed!
Success: no issues found in 27 source files
Ran 103 tests in 102.690s
OK
```

The web type check and production build passed. Both retained discovery-run
validators passed against the 101-fit continuation database. The new
benchmark has 200 unique exact IDs, 194 eclipse matches and six absent
matches. Its output hash and all six archived source-response hashes
matched. All 57 local research links resolved. Independent reviews checked
the code references, null-rate arithmetic and acceptance criteria.

The reports distinguish source inspection from executed comparisons.
External solvers were not installed or run. The proposed calibration and
follow-up observations remain future work. No website interface changed.
Raw research responses and the check log are retained in the local
`2026-12-12-research` run archive.
