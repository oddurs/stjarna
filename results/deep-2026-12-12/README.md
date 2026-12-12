# Independent eclipse clocks and a joint motion test

**BH-018 now has a stronger case for an eclipsing pair orbiting a third star.**
Separate infrared and optical searches recover its eclipse cycle without
Gaia timing. Either external template predicts the Gaia position changes
well when the light centre moves along the outer orbit. The work also
identifies a second strong motion candidate, TYC 9353-516-1.
These are candidate interpretations. Component identities and publication
novelty remain unresolved.

This run starts from `c05412d99c137a14a512610c9a65de88689d0ee9` and extends
[the earlier discovery run](../creative-2026-12-12/README.md). It preserves
all 101 retained fits and their original screening results. No production
solver, discovery threshold or published catalog entry changed.

## What changed in the evidence

| Question | Result | Limit |
| --- | --- | --- |
| Does BH-018 require Gaia's eclipse timing? | No. Searches of 253 NEOWISE pairs and 393 ASAS-SN V measurements recover 1.361484 and 1.361492 days. The predicted eclipse times agree within uncertainty inside the overlapping observations. | The chosen period families and Gaussian shapes condition the uncertainties. The optical export's clock scale is unspecified. |
| Does motion survive simultaneous fitting? | Five time-block predictions give RMS 0.3584 mas for an orbit, 0.0708 with Gaia eclipse timing, 0.0675 with ASAS-SN timing, and 0.0711 with NEOWISE timing. | All position measurements still come from Gaia. The infrared fit allows separate responses for the two eclipses. |
| Which source supplies the long-period velocities? | The displacement predicts about 10.2 km/s for the eclipsing pair. The published SB1 orbit gives 16.9 ± 1.6 km/s, favoring a third star as the source of the lines. | Blending can bias the velocities. Individual velocity retrieval failed. |
| Is there a measured light-travel delay? | The geometry predicts a roughly 13-minute half-range. A tied-delay fit improves four blocks, but worsens the last; a free delay predicts worse overall. | The timing inference uses astrometry and the Gaia light-curve template. It is not an independent delay detection. |
| Does the method find another system? | TYC 9353-516-1 improves from 0.1643 to 0.0414 mas with expanded orbital search bounds, across all five blocks. | Its 0.60215-day variability is already known. The new result is the link to outer motion, not discovery of the eclipses. |

![Time-block prediction errors for three systems](predictions.svg)

The [figure](figure.py) shows pooled errors and every block's error on a
common scale. The fits use the same transits within each comparison. Unlike
the earlier experiment, the joint fit uses eclipsed and uneclipsed training
rows together to estimate the orbit, eclipse response and excess noise.
This changes both the reference score and the eclipse-model score.

## Independent light curves

The [photometry report](photometry/README.md) contains the period searches,
clock conversions, competing periods, cross-survey predictions, block
resampling and raw optical response. The secondary-to-primary fractional
flux-loss ratio is 3.35 times higher in the infrared than in optical V.
Its conditional 16th–84th percentile interval is 2.80–3.78.
Deleting individual infrared visits or optical seasons preserves the color
difference. Constant extra light cancels within each band's loss ratio;
variable blends and wavelength-dependent eclipse shapes remain concerns.

## Motion, component models and additional candidates

The [joint-motion report](motion/README.md) compares eclipse motion against
fixed blends, drifting blends and simple scan-angle calibration terms.
Extra sky terms lower the in-sample BIC but predict worse than the simpler
moving model. Every fit records convergence and active parameter bounds.
The report retains the unsuccessful timing models and the weak final block.

The [physical interpretation](physics/README.md) uses the published SB1
covariance, including its strong angle–epoch correlation. Component masses
near 2.0 solar masses for the pair and 1.2 for the other star are conditional
on the line assignment and the light-centre model. The wider sensitivity
ranges include block resampling and doubled SB1 errors, but omit unknown
correlations and systematic line blending. The report gives testable
opposite velocity curves and possible changes in the infrared photocentre.
These are predictions, not additional observations.

The [six-system comparison](controls/README.md) includes two negative or
nearly negative results. It selected TYC 9353-516-1 and
4702006058222771072 for the joint model. The latter improves only three of
five blocks. For TYC 9353-516-1, near cancellation between mass and light
fractions can explain its small 0.205 mas photocentre orbit and large eclipse
response. Its resolved neighbor is too faint to supply the observed dip by
itself. Unresolved blends and incomplete prior literature searches remain.

## Reproduction and checks

All new numerical analyses replay offline from committed data and the earlier
run's committed transit and infrared files. Individual reports give the
commands and data sources. The raw archives and unchanged 101-fit continuation
database are retained locally. The new models remain separate from that
catalog because screening and physical confirmation require further work.

```sh
.venv/bin/python results/deep-2026-12-12/validate.py
```

The full repository check exited 0:

```text
44 files already formatted
All checks passed!
Success: no issues found in 27 source files
Ran 103 tests in 101.990s
OK
Compiled successfully in 3.9s
```

Research scripts also passed Ruff. The integrated worktree reran the
photometry, six-system control, joint-orbit, clock and component analyses
with warnings treated as errors. Their results match the research outputs.
The artifact validator checks input hashes, pooled prediction errors,
parameter counts and BIC arithmetic.

The prediction figure was rendered with `webshot` and inspected. Grid lines
mark a common error scale. Color distinguishes motion models from alternatives;
black points retain each time block's score. No website interface changed.
The project environment supplied Python directly because `uv` is unavailable.
The TESS request timed out and Gaia returned HTTP 500 for individual velocities;
failed requests supply no negative scientific evidence.
