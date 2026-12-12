# Which star supplies the long-period velocities?

For Gaia DR4 4883510895115548928 (BH-018), **the velocities favor a third
star moving opposite the eclipsing pair**. The eclipse displacement predicts
a 10.23 km/s velocity semi-amplitude for the pair's centre of mass. Gaia
reports 16.89 ± 1.55 km/s for its single-lined spectroscopic orbit (SB1).
The two orbit shapes agree within the catalog errors. The amplitude
difference matters if the measured lines trace one component reliably.
Blended lines remain a major uncertainty.

## A test with spectra and eclipse times

The [moving model](../motion/comparison.json) gives an outer period of
1,808.7 days, eccentricity 0.412, inclination 104.14°, angular semimajor
axis 2.045 mas and parallax 2.194 mas. Let x be the position of the
uneclipsed light centre relative to the barycentre. Removing fraction f
of the light at position y shifts the light centre by
`(x − y) f / (1 − f)`. The measured multiplier of `x f / (1 − f)` is
s = 2.714. Therefore **y = (1 − s)x**. This locates the missing light
opposite the light centre in the outer orbit.

Treat the inner binary as a point on the outer scale. Its predicted outer
semimajor axis is (s − 1) times the photocentre axis, or 1.597 AU. This
calculation needs no stellar mass estimate. A velocity semi-amplitude of
17.26 km/s for the eclipsing pair instead would require s = 3.89.

The table gives nominal velocities relative to the system velocity under
the third-star interpretation. Spectra spanning the 1.3615-day eclipsing
cycle at each outer phase can separate the inner velocities from their
centre-of-mass drift.

| Days after outer periastron | Third star (km/s) | Pair centre (km/s) |
| ---: | ---: | ---: |
| 297 | +15.14 | −8.97 |
| 1,645 | −19.37 | +11.48 |

The [light-travel time](https://academic.oup.com/mnras/article/461/3/2896/2608660)
coefficient is 773 seconds, the projected pair axis divided by the speed
of light. Eccentricity and orientation reduce the half-range to 767 seconds.
The sign should oppose the third star's displacement. The
[simultaneous clock fit](../motion/clock.json) updates the geometry and
gives a coefficient of −792 seconds in its sign convention. These
calculations share astrometry. Timing data from another observing campaign
could test the prediction. A fitted epoch and period can absorb much of
the signal during a short campaign.

## Uncertainty and competing interpretations

The [Gaia DR4 SB1 record](archive.json) has 47 good velocity observations
out of 48. A single request for individual velocities returned HTTP 500.
We used the published six-parameter covariance. The
[ESA table definition](https://gea.esac.esa.int/archive/documentation/GDR4/Gaia_archive/chap_datamodel/sec_dm_non--single_stars/ssec_dm_nss_two_body_orbit.html)
specifies the upper triangle in column-major order for bit index 127.
The correlation of periastron angle with epoch is 0.925. We retained it.

We marginalized the systemic velocity and conditioned the velocity
semi-amplitude on period, eccentricity, argument of periastron modulo
180° and periastron time relative to J2017.5. The nominal squared
Mahalanobis distance in these four coordinates is 2.39. The conditional
semi-amplitude is 17.26 ± 1.35 km/s. Both figures use a local Gaussian
approximation. The catalog goodness-of-fit statistic is 5.06.

Each of the [256 block resamples](../motion/bootstrap.csv) carries its
own orbit and displacement slope. We weighted each fit by the Gaussian
likelihood of its four shared coordinates. For each fit we used the
midpoints of 128 equal-probability bins of the conditional velocity
distribution. The table gives weighted 2.5th–97.5th percentiles.
The last column doubles all SB1 standard errors, keeping the correlations.
These sensitivity ranges exclude unknown correlations across Gaia
products, template uncertainty and systematic velocity bias. They are
not calibrated confidence intervals or probabilities of a triple.

| Quantity | Nominal fit | Catalog errors | Doubled errors |
| --- | ---: | ---: | ---: |
| Third star minus pair semi-amplitude (km/s) | 7.03 | 3.85–10.20 | 1.50–12.61 |
| Pair delay half-range (seconds) | 767 | 583–866 | 609–865 |
| Pair fraction of G light | 0.411 | 0.341–0.471 | 0.269–0.512 |
| Pair mass (solar masses) | 2.03 | 1.35–2.85 | 0.89–3.80 |
| Third star mass (solar masses) | 1.20 | 0.77–1.62 | 0.68–1.83 |

The [14 one-parameter template changes](../motion/perturb.csv) give pair
semi-amplitudes of 9.32–11.23 km/s. Adding sky offset, drift or scan terms
gives 9.93–10.67 km/s. A stronger concern is spectral blending. If the
measured velocity were a linear combination with 10% weight on the pair,
the true third-star amplitude would rise to 20.31 km/s and the inferred
pair mass to 2.94 solar masses. This example omits the internal line shifts
of the eclipsing stars. The actual spectral weights are unknown.

## Light and mass checks

For two orbiting light sources the
[photocentre relation](https://www.aanda.org/articles/aa/pdf/2020/08/aa38496-20.pdf#page=4)
gives the signed G axis as (B − β) times the relative axis. Here B is the
pair's mass fraction and β its light fraction. The third-star and pair
velocity amplitudes set B = 0.628 and the relative axis of 4.29 AU.
The inferred β is 0.411. The two-body mass function then gives the
conditional masses above. The Gaia `nss_masses` row instead uses
`SB1_M1` with a FLAME estimate of 0.979 solar masses and reports a
companion lower value of 1.429 solar masses. That estimate reuses the
SB1 orbit and unresolved stellar light. It supplies no independent mass
measurement.

If different stars lose light at the two minima against a common
baseline, the pair must supply at least the sum of the fractional losses.
For each eclipse we used `1 − 10^(−0.4 depth)`. The
[new independent fits](../photometry/results.json) use the ASAS-SN and
NEOWISE light curves. The [earlier infrared fit](../../creative-2026-12-12/eclipse-photometry/depths.json)
fixed the Gaia template on the same NEOWISE exposures. This changes the
W1 light floor from 0.355 to 0.360. The two infrared analyses share data.

For a color sensitivity test, assume the same fraction of each star is
occulted in every band. Split the nominal G fraction β between the two
stars subject to the G flux losses. Multiply each star's share by its
band-to-G loss ratio and sum. This ignores wavelength-dependent limb
darkening, surface brightness structure, passband-dependent blends
and template errors.

| Band | Minimum fraction from depths | Model pair light fraction | Signed photocentre axis (mas) |
| --- | ---: | ---: | ---: |
| Gaia G | 0.262 | 0.411 | +2.04 |
| ASAS-SN V | 0.251 | 0.377–0.399 | +2.16 to +2.36 |
| NEOWISE W1 | 0.360 | 0.511–0.770 | −1.34 to +1.10 |
| NEOWISE W2 | 0.357 | 0.501–0.791 | −1.54 to +1.20 |

The infrared ranges allow cancellation and reversal of the photocentre
orbit. These are conditional predictions at the nominal geometry. The
photometry alone cannot locate the missing light on the sky.

## Catalog scope and replay

The [query log and returned fields](archive.json) include response hashes,
times and the velocity retrieval error. The DR4 schema search found no
separate `nss_eclipsing_binary` table. The two-body table returned only the
SB1 row for BH-018. The search found no third-light field under the names
queried and no `vari_compact_companion` entry.

Two [other eclipse sources](../../creative-2026-12-12/physics/catalogs.json)
also have catalog masses based on `SB1_M1`. TYC 9353-516-1
(4632931233072288896) has a listed neighbor 8.39 G magnitudes fainter.
Even complete removal of that neighbor's light would lose only 0.044%
of combined flux, far below the 16.16% primary dip. ASASSN-V J002150.83-704642.5
(4702006058222771072) has no other DR4 source within 10 arcseconds.
Unresolved blends remain possible for both.

Using the [moving fits](../motion/controls.json), each system's own SB1
covariance and the same third-star assumption gives the following checks.

| Source | SB1 shape distance squared | Conditional SB1 K (km/s) | Predicted pair K (km/s) | G light floor | Pair G light fraction |
| --- | ---: | ---: | ---: | ---: | ---: |
| TYC 9353-516-1 | 2.73 | 15.77 ± 1.01 | 10.12 | 0.290 | 0.580 |
| ASASSN-V J002150.83-704642.5 | 0.57 | 14.18 ± 1.54 | 11.88 | 0.203 | 0.274 |

TYC 9353-516-1 illustrates near cancellation. The inferred pair mass
fraction of 0.609 nearly matches its light fraction of 0.580. Their
difference times the 7.12 mas relative axis gives a photocentre orbit of
only 0.205 mas. This explains how the displacement multiplier can reach
14.58. The predicted pair velocity amplitude ranges from 9.23 to 11.54
km/s in the five training fits. ASASSN-V J002150.83-704642.5 has a much
smaller velocity gap. Neither control has the full uncertainty analysis
of BH-018. Both failed the earlier screening threshold for residual scatter.
The eclipse-light floors assume separate stellar occultations and can
mislead for contact binaries with continuously changing surface brightness.

Run the [calculation](components.py) from the repository root to reproduce
[the numerical results and input hashes](components.json) offline.

```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python results/deep-2026-12-12/physics/components.py
```
