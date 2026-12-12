# Discovery through eclipses, residual motion and independent light curves

The strongest result is an eclipse-dependent astrometric displacement in
**Gaia DR4 4883510895115548928 (BH-018)**. The source has known 1.3615-day
eclipses and a much longer orbit. A model in which an eclipse moves the
combined center of light predicts the direction and size of large astrometric
residuals. This supports an unresolved eclipsing subsystem. It does not yet
establish a new hierarchical system or unique component masses.

The search used the 101 retained fits at revision
`edb6bb085f309e95eded802d46e4e84ebf67025b`. It also queried catalogs and independent
infrared observations. No scientific screening threshold changed.

| Discovery angle | Test and result | What remains unresolved |
| --- | --- | --- |
| Eclipse-dependent motion | For BH-018, five time blocks with the orbit refitted on training observations reduce pooled prediction RMS from 0.266 to 0.136 mas. Every block improves. | One block remains weak. The model does not identify which spectrum belongs to which component. |
| Independent eclipse colors | NEOWISE shows both BH-018 eclipses. The secondary depth is about 0.16–0.17 mag in the infrared, compared with 0.060 mag in Gaia G. | A color difference supports luminous components but does not determine their masses or temperatures. |
| Second periods in rejected fits | Four of 98 usable primary fits pass the residual screen. All four primary fits had been rejected. One recovers a known 50.226-day spectroscopic period. | The strongest new 94-day lead depends on blend-flagged velocities. The 94.5-day alias remains plausible. |
| Smooth brightness changes | Eight fixed-period infrared tests on four earlier candidates show no modulation above the reference thresholds. | Sparse visits can miss brief eclipses and high-eccentricity periastron events. |

## Evidence and interpretation

The [physics report](physics/README.md) connects known short eclipses to the
long-period motion. Its eclipse model comes from published Gaia photometry.
The astrometric test uses 102 transit normal points, including observations
outside the original clipped fit. Timing-fixed validation gives a lower error
than the stricter training-only orbit search. The table above uses the stricter
test. The proposed mechanism survives both tests.

The [independent eclipse analysis](eclipse-photometry/README.md) uses 253 clean
NEOWISE measurement pairs in 21 visits. ASAS-SN already lists the eclipsing
source. Thus the eclipse itself is a rediscovery. Catalog and alias searches
did not establish an earlier report of the eclipse-dependent astrometric
displacement. Those searches are incomplete and do not prove novelty.

The [residual search](residuals/README.md) records all 101 outcomes, simultaneous
two-period fits, deletion tests, blend exclusions and conditional permutations.
The roughly 94-day astrometric and velocity periods for TYC 3143-2169-1 agree
in the full sample. Removing all seven blend-flagged velocities leaves a
94-day and an 8-day solution nearly tied. The original joint fit used the same
velocities, so the new velocity search is not an independent replication.

The [four-source infrared test](independent/README.md) reduces 1,528 usable
exposures to 86 visits. Injected continuous sinusoids with 0.050 mag
peak-to-peak variation pass the reference thresholds at the tested phases and
periods. This is a sensitivity experiment, not a general limit on variability.
BH-006's closest visit median is 27 days from nominal periastron; the fitted
central 180 degrees of true anomaly occupy about one day.

An attempted test of contemporaneous brightness and centroid motion stopped
at the [input audit](coverage.json): all 101 cached astrometry files repeat one
constant `g_mag` value. That field supplies no light curve. A constant field
does not establish a constant star. The eclipse test instead uses the published
photometric model and tests its predictions against the astrometry.

## Reproduction and checks

Each report links its data, scripts, query records and limitations. Source IDs
remain text. The normal points and infrared measurements needed for the new
eclipse tests are included. The full cached Gaia observations and database
remain in the local run archive. The main catalog and submission bundle were
not regenerated because these research models do not constitute verified new
catalog entries.

Run the artifact check from the repository root:

```sh
.venv/bin/python results/creative-2026-12-12/validate.py
```

Add `--database /path/to/resume.db` to compare all original fits, observation
hashes and data signatures with the retained 101-fit database. The scripts in
each report reproduce the numerical results. Live requests can change; their
stored responses and hashes identify the inputs used here.

The repository check exited 0:

```text
44 files already formatted
All checks passed!
Success: no issues found in 27 source files
Ran 103 tests in 142.442s
OK
Compiled successfully in 3.9s
```

The project environment supplied Python directly because `uv` was unavailable.
No dependencies were installed. Research scripts received separate Ruff and
numerical replay checks. No website interface changed. Both scientific SVGs were
rendered with `webshot` and inspected. Grid lines mark coordinates. Colors
and marker shapes distinguish blend flags or eclipse phases. These distinctions
carry data.
