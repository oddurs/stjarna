# Discovery run on 12 December 2026

**No new orbits were fitted.** All 27 pending sources from the [previous screen](../screening-2026-12-11.csv) remain queued. No target failed scientific screening. The retained database still has 101 fits for the original 128 targets. A separate resume snapshot adds the six new targets and holds 134 targets, 101 unchanged fits and 33 queued targets.

Three workers requested one source per ESA DataLink call. Six calls returned HTTP 500 after about 60 seconds each. We stopped the run at 12:05:31 UTC with three calls in progress. We have no response for those three calls. The other 18 targets had no epoch request. The [request log](dispositions.csv) records these dispositions. Blank start times indicate that the worker did not save a start time.

A repeat request for 5709158842407863552 and a control request for 4806196806567227008 both reported that the service could not connect to its database. The control had returned data on 11 December. Neither probe counts as a new target. An asynchronous Gaia@AIP query timed out. Its synchronous endpoint returned a maintenance page with HTTP 200. ESA TAP did not expose the same epoch velocity table. [Request details](requests.json) include UTC times, URLs and response hashes. The raw diagnostic pages contain session information and stay outside version control.

## Results beyond the download attempt

The [catalog audit](audit/README.md) checked supplementary DR4 tables, prior
DR3 entries and selected literature. Nineteen pending targets have a published
period field. One period is unconstrained. Nine of ten targets previously
listed with only acceleration also have a model in `nss_multiple_orbits`.
The audit found [six additional targets](audit/shortlist.csv) outside the
original 128 sources and eight benchmarks. These are metadata selections,
not fitted orbital candidates. The checked catalogs contain no matching
orbit for the six. Missing records do not establish novelty.

The [ten-check reassessment](reassessment/README.md) reused the seven prior
screening passes. Three retained PASS, one retained WARN and three received
FAIL. The two previous leads retained PASS. The RV check is N/A for the
93.385-day astrometric lead, so that verdict does not add independent velocity
evidence. The retained 20 Ari fit changed from WARN to FAIL because of weak
RV support and large residuals. None of these checks constitute a new fit.

## Available measurements

ESA TAP returned all 27 source positions, stellar parameter rows and radial velocity summaries. All positions agreed with the previous queue within 0.00000001 degree per coordinate. Seven sources had single-lined spectroscopic orbits and ten had acceleration solutions in the five DR4 tables checked here. Other Gaia tables and prior releases can contain additional solutions.

The last three request log columns give the number of velocity transits, the velocity amplitude after outlier removal and the corresponding mean measurement error in km/s. These summaries do not determine an orbit. Source IDs must be read as text. The queue retains the original screen inputs, including null values. The host mass column uses solar masses.

## Verify or resume

From the repository root, check the file hashes and compare source IDs and positions offline.

```sh
python3 results/run-2026-12-12/validate.py
```

The [retry manifest](retry/manifest.csv) adds [six new leads](audit/shortlist.csv) to the 27 retained targets. None of these six had an epoch request. To load all 33 into an isolated database, run the following command. The CLI stores all targets under the dec12 group. The manifest retains the original group names.

```sh
.venv/bin/python -m starnoodle.cli --db data/raw/run12/queue.db --raw-dir data/raw/run12/retry --ingest dec12:results/run-2026-12-12/retry --status
```

After DataLink recovers, the following command requests the queued observations and runs the default screen with the acceleration fallback and leave-one-transit-out checks. The new targets did not reach posterior sampling or ten-check verification. The separate reassessment above used retained posteriors for the seven earlier fits.

```sh
.venv/bin/python -m starnoodle.cli --db data/raw/run12/queue.db --raw-dir data/raw/run12/retry --harvest --limit 33 --screen --workers 3 --status
```

## Validation and retained inputs

The [baseline](baseline.json) records the 101 previous fit IDs, the 27 pending
IDs, checksums and code revision. Production solver code and thresholds did
not change. The main discovery catalog and submission bundle were not
regenerated. No new diagnostic plot or interface was built in this run.

The offline validator checks four hashes, source identity, coordinates,
request dispositions and provenance for the 33-target retry queue. Loading
that manifest through the CLI produced 33 queued targets and zero fits.
A separate resume snapshot preserved all 101 prior fitted results and data
signatures while adding the six targets. The retained raw files, working
databases and cached service responses remain outside version control.

`OPENBLAS_NUM_THREADS=1 ./scripts/agent check` passed formatting, Ruff, mypy,
the full test suite, TypeScript and the web build. The additional artifact
validator ran successfully, and Ruff passed on `validate.py`.

Observed output:

```text
Ran 103 tests in 168.282s
OK
27 pending IDs and coordinates match. Four SHA-256 checks passed.
33 distinct retry IDs with provenance, including six new targets.
6 HTTP 500 responses, 3 interrupted requests, 18 targets not requested.
```
