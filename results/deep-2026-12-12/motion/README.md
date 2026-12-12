# Eclipse displacement with a simultaneous orbit fit

The 102 [Gaia positions](../../creative-2026-12-12/physics/points.csv) of
4883510895115548928 track the outer orbit more closely when the model lets
the light centre move during eclipses. **Prediction error fell from 0.3584
to 0.0708 mas**. Each of five time blocks improved. Eclipse times and shapes
from other surveys gave comparable errors on these same Gaia positions.
Only the photometric measurements are external.

## What the positions distinguish

We sorted the transits by time. Each fit omitted one consecutive block of
21, 21, 20, 20 or 20 transits. We refit all orbital parameters, position,
proper motion, parallax, eclipse response and excess noise on the remaining
rows. Every transit contributes one prediction. The [previous experiment](../../creative-2026-12-12/physics/)
estimated the orbit on weakly dimmed rows before fitting the response.
Here every training row constrains the orbit and response together.

| Model | Parameters | BIC on all 102 | Held-out RMS (mas) |
| --- | ---: | ---: | ---: |
| Orbit | 13 | 32.2 | 0.3584 |
| Fixed sky offset during dimming | 15 | 34.3 | 0.4560 |
| Drifting blend with relative parallax | 18 | −123.1 | 0.3218 |
| Along-scan shift during dimming | 14 | 34.6 | 0.3882 |
| Scan-angle harmonics during dimming | 18 | 43.4 | 0.4893 |
| Eclipse shift along the orbit | 14 | −303.9 | 0.0708 |
| Separate primary and secondary slopes | 15 | −300.1 | 0.0703 |
| Orbit shift plus sky offset | 16 | −312.8 | 0.1397 |
| Orbit shift plus offset, drift and parallax | 19 | −315.5 | 0.1394 |
| Orbit shift plus scan harmonics | 19 | −299.9 | 0.0881 |

For catalog dimming d in magnitudes, set F = 10^(0.4 d) − 1.
The orbital shift equals s F x, where x is the projected photocentre orbit.
The common slope s is 2.714. Separate slopes give 2.713 and 3.005.
Only seven secondary eclipses exceed 0.004 mag here. They all sample one
projected direction. The small prediction difference gives little reason
to assign distinct slopes.

The fixed blend fits F times two sky offsets. The drifting blend fits
F times five relative astrometric terms and fixes s at one. The along-scan
proxy fits a constant times F. The harmonic proxy adds sine and cosine
of twice and three times the scan angle, all multiplied by F. These proxies
test simple calibration effects. We lack simultaneous color corrections.
Extra sky terms lower BIC but extrapolate poorly in the final block.
More complex blends and color changes remain possible.

The [ASAS-SN optical template](../photometry/optical-template.json)
gives 0.0675 mas RMS with one slope, against 0.3095 for the drifting blend.
The [NEOWISE template](../photometry/template.json) gives 0.0711 mas with
separate slopes. The two slopes absorb band-dependent response differences
between optical and infrared eclipses. A drifting blend with the original
infrared depths gives 0.3260 mas. That comparison also changes the allowed
depth ratio. The fits keep the survey times, widths and depths fixed.
The Gaia template uses mission-wide photometry.

## Uncertainty in the orbit

The common-slope fit gives period 1808.7 days, eccentricity 0.412,
photocentre semimajor axis 2.045 mas and inclination 104.14°.
A [circular block bootstrap](bootstrap.csv) gives 16th to 84th percentiles
of 1770 to 1836 days and 2.58 to 2.83 for the slope. Each of 256 draws
concatenates 21 random groups of five consecutive transits with replacement
and keeps the first 102 rows. Each draw uses the first positive-slope
starting point only. The spread describes local sampling sensitivity with
fixed photometry. It excludes other orbital solutions and model selection.

We also varied the [Gaia eclipse parameters](perturb.csv) one at a time
by their quoted errors. Changing the primary depth moves the slope from
2.56 to 2.88. A positive one-error change to the primary phase improves
BIC by 18.4. The catalog's photometric reduced χ² is 55.6. These tests
do not propagate joint uncertainties in the light curve.

## Does light travel time explain the clock residuals?

**The last block weakens this interpretation.** The geometric delay
improves four blocks but raises the last error from 0.0847 to 0.1053 mas.
A free amplitude raises the last error to 0.1788 mas. These are timing
constraints inferred from sky positions. Direct eclipse timing over
another outer cycle could test the interpretation.

| Clock model | Parameters | Coefficient (s) | BIC | Held-out RMS (mas) |
| --- | ---: | ---: | ---: | ---: |
| Epoch and rate | 16 | 0 | −316.4 | 0.0738 |
| Epoch, rate and quadratic drift | 17 | 0 | −314.7 | 0.1951 |
| Delay tied to geometry | 16 | −792 | −367.3 | 0.0613 |
| Reversed sign | 16 | +688 | −252.7 | 0.1257 |
| Free delay | 17 | −893 | −363.3 | 0.0884 |

The [clock fit](clock.py) adjusts epoch and linear rate in every model.
We subtract the predicted delay before evaluating the Gaia light curve.
For eccentric anomaly E and argument of periastron ω, multiply the
coefficient by (cos E − e) sin ω + √(1 − e²) sin E cos ω.
The coefficient differs from the peak-to-peak delay.

The eclipsing pair has position (1 − s) times the photocentre position
in the two-source model. This gives the coefficient
(1 − s) (a / parallax) sin i × 499.0 seconds for angular semimajor axis a.
We use the branch with ascending node between 0° and 180°. The reverse
case flips the radial direction. Each fit adjusts all orbital and clock
parameters together. [Results](clock.json) include the free amplitude
that predicted less well than the linear clock. The timing test remains
exploratory.

## Two additional systems

We applied the same joint model to two systems selected in the
[broader search](../controls/). Each has 88 transits. We added a start
at each catalog SB1 orbit and let the optimizer vary the orbit.
Both targets failed the earlier screening. These follow-up fits leave
their screening status unchanged.

| Gaia DR4 source | Period (d) | Slope | Orbit RMS (mas) | Eclipse RMS (mas) | Blocks improved |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4632931233072288896 | 1732.1 | 14.58 | 0.1519 | 0.0414 | 5/5 |
| 4702006058222771072 | 1733.5 | 2.69 | 0.1630 | 0.1283 | 3/5 |

The first target has a small photocentre orbit of 0.205 mas. Its large
slope ranges from 12.90 to 16.62 across the five training sets.
In blocks one and two the orbit-only and static alternatives reach
the period and eccentricity limits, respectively. Extending the bounds
to 10,000 days and e = 0.99 gives 0.1643 mas for orbit alone and 0.0414
for the moving eclipse. The second block still reaches e = 0.99 without
the orbital shift. The second target predicts worse in blocks one and
three with an orbital shift. The [control fits](controls.json) include
both the failed predictions and the training parameters.

## Reproduction

Run from the repository root with the project dependencies installed.

```sh
export PYTHONPATH=. OPENBLAS_NUM_THREADS=1
python results/deep-2026-12-12/motion/joint.py
python results/deep-2026-12-12/motion/clock.py
```

The [joint fit](joint.py) solves linear astrometry by weighted least
squares at every trial period, eccentricity, periastron phase, slope and
jitter. Each Gaussian variance equals the reported variance plus squared
jitter. The likelihood includes the log variance. BIC uses −2 log L + k ln N
with k counting all fitted parameters including jitter. Fixed light curves
add no fitted parameters. We use local searches over 800–3500 days and
eccentricity 0.001–0.95 with four initial orbits. Free-slope models add
a negative-slope start. The [comparison](comparison.json) records trial
counts, bounds, all five training fits and held-out residuals in time order.
The clock optimizer starts from the corresponding training fit and tries
three clock settings. These comparisons assume independent transit errors.
They do not correct for selecting the targets or testing several models.
