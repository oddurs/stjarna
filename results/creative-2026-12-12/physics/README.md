# The light centre moves during eclipses of Gaia DR4 4883510895115548928

On 12 December 2026 we tested whether the 1.361488-day eclipses move the
measured position along the 1,776-day orbit. **All 15 position residuals
larger than 0.1 mas fall among the 22 predicted dimmings.** The direction
reverses as the projected orbit changes sign. This supports an unresolved
eclipsing pair orbiting a third star. The geometry and masses remain uncertain.

In the [stricter prediction test](blind.json), we withheld five consecutive
time blocks in turn and searched for the outer orbit again on the remaining
uneclipsed transits. Adding the eclipse displacement reduced pooled RMS
from **0.266 to 0.136 mas**. All five blocks improved, though the last still
had 0.274 mas RMS. The static and drifting blends scored 0.356 and
0.345 mas. An extra sky offset improved the moving eclipse model to
0.128 mas. The eclipse times came from Gaia's full light curve.

The eclipses and the long spectroscopic period were already in Gaia catalogs.
The result here is the link between eclipse phase and the direction and size
of the astrometric residual. The earlier orbit passed screening but failed
verification. Removing one transit changed the fit by up to 2.81 standard
deviations. The earlier scan-angle, residual and other warnings still apply.
This test leaves that verdict unchanged.

## Why this target

The retained database contains 101 fits. Of [32 single-lined spectroscopic
binaries](sample.csv), 20 passed the original orbit screen. Six had an
astrometric period more than a factor of two from the spectroscopic period.
All six failed screening. Five reached the eccentricity limit of 0.99.

We instead looked for [eclipses on a different timescale](eclipses.csv).
Six targets had Gaia DR4 eclipse models. Two passed astrometric screening.
The other screening pass, 1977099276019785984, has four nearby Gaia sources
within 10 arcseconds and a published DR3 orbit. For 4883510895115548928 the
same search returned only the target. An unresolved blend remains possible.

The DR4 single-lined spectroscopic orbit (SB1) has period 1689.8 ± 133.7 days
and eccentricity 0.377 ± 0.096. The [astrometric fit](orbit.json) gives
1775.8 ± 24.8 days and 0.402 ± 0.013. It covers 1.066 cycles with a largest
phase gap of 0.055. The spectroscopic period is about 1,241 eclipse cycles.
The Gaia eclipse table flags disagreement with the RV frequency. The two
measurements could trace different parts of the same system. Three of the
48 RV transits required deblending.

## How the position test works

The [Gaia eclipse model](https://gea.esac.esa.int/archive/documentation/GDR4/Gaia_archive/chap_datamodel/sec_dm_variability/ssec_dm_vari_eclipsing_binary.html)
gives the primary and secondary depths as 0.2540 and 0.0597 mag. We used the
published Gaussian shapes and phases without fitting them to the positions.
For time `t` in Julian years from [J2017.5](https://gea.esac.esa.int/archive/documentation/GDR4/),
the barycentric time in days from JD 2455197.5 TCB is
`365.25 t + 2739.375`. Subtract 2672.8027965241 days and multiply by
0.7344905534752 cycles per day. The fractional part gives the phase.
The largest gap in eclipse phase is 0.0334 cycles.

We formed 102 [transit averages](points.csv) with the repository's default
within-transit CCD filter. The old fit retained 89 transits. We dropped no
whole transits in scoring. For each training set we fit position, proper
motion, parallax and four linear orbit coefficients on transits with predicted
dimming below 0.004 mag. We used the reported errors and retained jitter.
For projected orbital displacement `x` and predicted dimming `d` in magnitudes,
the extra along-scan displacement is `s x (10^(0.4 d) − 1)`. We estimated
the single slope `s` by least squares without weights on all training transits.

[Five contiguous time blocks](predictions.csv) supply one prediction per
transit. Each fit excludes one block. The original nonlinear orbit parameters
and jitter came from the full data set. Gaia's eclipse model uses the same
mission epochs. These are conditional predictions. They cannot establish
independent confirmation.

| Model | Pooled held-out RMS (mas) |
| --- | ---: |
| Orbit alone | 0.2388 |
| Dimming at a fixed sky offset | 0.3341 |
| Dimming from a source with relative proper motion and parallax | 0.3185 |
| Eclipse displacement along the orbit | 0.0635 |
| Eclipse displacement along the orbit plus a fixed sky offset | 0.0574 |
| Eclipse displacement along the orbit plus offset, drift and parallax | 0.0887 |

The fixed model fits two sky offsets multiplied by the dimming factor.
The drifting model adds two proper motions and a parallax difference.
It includes the displacement of the reference orbit with unit coefficient.
The last two models fit the orbital coefficient too. The improvement with
an extra offset leaves room for a blend or a calibration effect.

The single slope improves on the orbit alone in all five blocks, including
the first (0.2383 to 0.0591 mas) and last (0.3379 to 0.0761 mas).
With the published SB1 timing instead, pooled RMS falls from 0.2619 to
0.1089 mas. The slope is 2.697 on all transits and ranges from 2.624 to
2.762 when omitting one transit at a time. Of 15 primary dimmings, 14 have
the predicted sign. All seven secondary dimmings sample just one projected
direction. Only five have the predicted sign.

None of [199 phase shifts](phase_controls.csv) at 0.005-cycle spacing
matched the nominal score. The shift of −0.005 cycles came close at
0.0645 mas. Halving and doubling the frequency while anchoring a primary
minimum near the reference date gave 0.1785 and 0.1490 mas.
The [mask tests](test.json) at 0.001, 0.010 and 0.020 mag gave 0.0604–0.0637 mas.
The shifts are correlated and we selected this target after examining the
sample. The rank is not a false-alarm probability. The photometric model
has reduced χ² of 55.6. Color changes, scan-dependent calibration and
unmodeled motion within the eclipsing pair may affect the slope.

![Observed shifts follow the predicted sign. The lower panel shows the remaining errors.](displacement.svg)

The [figure](figure.py) shows the conditional predictions. The dashed line
marks equal shifts. The lower panel uses a finer vertical scale.

## What the slope implies

Assume the measured SB1 velocity belongs to the single star. Let the
eclipsing pair contribute mass fraction B and uneclipsed G light fraction β.
Treat its internal separation as negligible. If B exceeds β, the photocentre
and the single star orbit on the same side of the barycentre. The axis ratio
D is then `(B − β)/B`. The slope is `(1 − β)/(B − β)`.
We get D = 0.372 by comparing the photocentre semimajor axis from the
uneclipsed data with the velocity-derived axis using the fitted inclination
and parallax. This yields B = 0.613 and β = 0.385. The primary eclipse removes
20.9% of total flux, less than this model assigns to the pair.

The SB1 mass function then gives about 1.96 solar masses for the pair and
1.24 for the other star. Varying only the velocity semi-amplitude by its
quoted error changes these to 1.59–2.39 and 1.10–1.38 respectively.
These are sensitivity tests, not confidence intervals. They reuse the same
orbit and velocity measurements. If the velocity source itself eclipses
and the photocentre orbit reverses, the predicted slope becomes
`1 + 1/D`, about 3.69. Spectra through eclipse can test which source
supplies the measured velocities. No compact companion is required.

## Replay

From the repository root with the project dependencies installed, run

```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python results/creative-2026-12-12/physics/eclipse.py
python results/creative-2026-12-12/physics/figure.py
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python results/creative-2026-12-12/physics/blind.py
```

The [conditional test](eclipse.py) checks the transit file hash and regenerates the
predictions, phase controls and test summary. Each transit has a time in
Julian years, scan angle in radians, dimensionless parallax factor, along-scan
measurement and error in mas, transit ID and CCD count. Read IDs as text.
The [archive records](catalogs.json) preserve query text, UTC times, endpoints,
raw response hashes and returned fields from Gaia and SIMBAD. The four
failed SIMBAD requests returned HTTP 404. The Harvard mirror retries succeeded.

The [training-only orbit search](blind.py) also compares the individual CCD
times. For that comparison, DB must point to the retained 101-fit snapshot
with the original epoch files.

```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python results/creative-2026-12-12/physics/blind.py "$DB"
```

[Other tests and sample replay](other-tests.md) cover the other systems.
