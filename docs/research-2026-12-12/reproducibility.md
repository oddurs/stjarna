# Reproducible inference and release checks

Audited at `79de09ec76b92919db9a02a1928d07807b3ee394` on 12 December 2026.
These are proposed changes. This review does not change runtime behavior.

## Existing strengths and specific gaps

Stjarna already records queries, timestamps, endpoints, release metadata and
citations in [`build_provenance_record`](../../starnoodle/sources/provenance.py).
The recent discovery runs also preserve input hashes, numeric outputs,
failed alternatives and offline replay scripts. Keep those practices.

Queries are optional and default to an empty list. The default provenance record names software version `0.1.0`, Python and the
platform. It does not require a source commit, dependency versions, model
configuration, prior bounds, retained observation IDs or a random seed.
Callers can add metadata, but the record alone cannot guarantee an exact
replay. A hash proves that bytes match; it does not establish that a model
or uncertainty interval is valid.

[`uv.lock`](../../uv.lock) exists. However,
[CI](../../.github/workflows/ci.yml) installs the editable package and
unversioned development tools through pip. The dependency minima in
[`pyproject.toml`](../../pyproject.toml) permit newer versions. CI does not
use the lock file. The web install does use `npm ci` and its committed lock.

CI calls `test:fast`. The full local command calls `test`, which also runs
synthetic recovery and real-data integration tests. Several unit tests skip
when the local Gaia cache is absent. A green hosted check therefore covers
less science than the 103-test local run. Merely changing the CI command
would leave the real-data fixtures unavailable. The task runner also lets
format and lint tools be absent without failing; release checks should
require those tools.

## Adopt a small provenance contract

The [IVOA Provenance Data Model 1.0 recommendation](https://www.ivoa.net/documents/ProvenanceDM/20200411/REC-ProvenanceDM-1.0-20200411.pdf)
links datasets to the processing steps and configurations that produced
them. Apply that structure to the current JSON records. A new service or
full semantic database is not needed. Each result should identify:

- Input dataset hashes, source IDs as strings, release and query dates.
- Input time scales, reference epochs, units, instrument and calibration.
- Source commit and working-tree state, environment lock hash and installed versions.
- Model name, prior distribution and support, search bounds, random seeds and stopping rules.
- Exact retained and excluded observation IDs, with exclusion reasons.
- Parent result hashes, likelihood definition, convergence status and failed attempts.
- Whether each dataset trained, selected or tested the model.

Treat a changed input, mask, model or prior as a new result. Preserve the
previous result. Do not reuse a cached posterior only because the source
ID and nominal orbit are unchanged.

## Proposed acceptance checks

1. **Environment:** declare a supported Python version and resolve both
   runtime and development tools. A clean install must consume the declared
   lock. Record the installed versions and reject missing lint tools.
   Test one later dependency set separately to find upgrade failures.
2. **Every pull request:** run deterministic synthetic solver recovery,
   parameter-bound tests, evidence-state tests and source-format fixtures
   without archive access. Report executed and skipped counts. A missing
   required fixture must fail the science check.
3. **Before a scientific release:** run the full local suite, the committed
   creative/deep artifact validators and the frozen calibration cohort.
   Give CI a small redistributable fixture set with query and hash metadata.
   Use synthetic fixtures where data redistribution is uncertain. Publish
   the remaining local-data check log with the release.
4. **Replay:** reconstruct ten representative results in a clean environment
   with network access disabled. The retained IDs, modes and decisions must
   match exactly. Set numeric tolerances from a documented cross-platform
   baseline before testing a new model; do not widen them after failure.
5. **Change detection:** change one input value, mask, prior or code hash in
   four separate regression cases. Each must invalidate the affected
   cached result. A simulated archive failure must preserve the last valid
   evidence and record a failed refresh.

These checks protect reproducibility. They do not replace the coverage,
false-positive and independent-data checks in the scientific reports.

## Scope of this review

No dependency was installed or benchmark package executed for this review.
The comparison uses primary papers, current upstream source and local code
inspection. The repository environment supplied Python because `uv` is not
installed here. No website interface changed, so browser and layout checks
do not apply. Runtime fixes, locked installation and new CI jobs remain
separate implementation work.
