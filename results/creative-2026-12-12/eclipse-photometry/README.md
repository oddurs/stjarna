# The secondary eclipse is deeper in the infrared

Gaia DR4 4883510895115548928 (BH-018) shows both eclipses in independent NEOWISE data at the times predicted by Gaia. The secondary eclipse removes a larger fraction of infrared light than optical light. A model for this system should allow the light fractions to change with wavelength. These data alone cannot identify which component follows the long orbit or establish a triple.

| Eclipse | Gaia G depth | NEOWISE W1 depth | NEOWISE W2 depth | Visits sampling the core |
| --- | ---: | ---: | ---: | ---: |
| Primary | 0.254 | 0.269 | 0.253 | 9 |
| Secondary | 0.060 | 0.158 | 0.169 | 10 |

Depths are magnitudes, conditional on the [Gaia DR4 template](ephemeris.json). We fixed the frequency, phase centers and widths before fitting the infrared data. We fitted a separate baseline for each visit and two common depths in each band by unweighted least squares. The second Gaia Gaussian defines the primary eclipse. In [depths.json](depths.json), rows follow primary, secondary order and columns follow W1, W2 order.

## Checks on the interpretation

- **Eclipse shape.** Within each visit we compared the median inside one Gaussian width of the center to the median at least three widths from both eclipses. We required at least three baseline points. The median secondary dips were 0.151 and 0.147 mag. Across fits with both widths scaled by 0.8 or 1.2 the secondary depths ranged from 0.147 to 0.181 mag.
- **Visit dependence.** Removing each visit in turn gave secondary depths of 0.155–0.161 mag in W1 and 0.164–0.173 mag in W2. Both eclipses appeared in the first 11 and last 10 visits.
- **Timing.** None of 1,999 trials with a random phase shift for each visit matched the observed reduction in total squared error relative to visit baselines. Each shift kept the timing within a visit and the W1/W2 pairing intact. This tests alignment with the specified two-eclipse template. It does not test the 1,776-day fit or the chance of finding a signal across the catalog.

## Identity and prior records

The [query log](sources.csv) records UTC times, row counts, response hashes and URLs. The [ASAS-SN entry](https://vizier.cfa.harvard.edu/viz-bin/asu-tsv?-source=II/366/catv2021&-c=60.59001810%20-32.00108370&-c.rs=10) is J040221.62-320003.8, 0.18 arcseconds from the Gaia position. It carries the same DR3 source ID, TIC 168633307 and APASS 37162045. It lists a detached eclipsing binary candidate with a 1.3615-day period and 0.24 mag amplitude. Nearby infrared counterparts include 2MASS J04022161-3200037 and AllWISE J040221.61-320003.7.

SIMBAD returned one object within 30 arcseconds. Its only listed identifier was the Gaia DR3 ID and its sole linked paper was the [DR3 eclipsing binary catalog](https://www.aanda.org/articles/aa/pdf/forth/aa45330-22.pdf). The DR3 variability table also records eclipses. The 10-arcsecond queries found no DR3 non-single star orbit, SB9, Washington Double Star or TESS eclipsing binary entry.

Of 16 DR4 tables checked, two returned rows. The eclipsing binary table supplied the template and the two-body orbit table listed a single-lined spectroscopic orbit of 1,689.8 ± 133.7 days. The multiple-orbit, variability-induced motion and nonlinear velocity tables returned no rows. Searches by source number, TIC and infrared aliases found no publication establishing this specific eclipse-dependent astrometric signal. Catalog and literature coverage is incomplete. The short eclipses and long spectroscopic period are already public.

## Data and replay

The [NEOWISE single-exposure archive](https://irsa.ipac.caltech.edu/data/WISE/docs/release/NEOWISE/expsup/sec2_3.html) returned 373 rows within three arcseconds. We retained [253 paired measurements](measurements.csv) in 21 visits. The median separation was 0.137 arcseconds. We used the [same exposure cuts](../independent/README.md) and ten-day visit gap as the four-source infrared test, retaining individual measurements to resolve the eclipses. The DR3 cone contained only this source. Unresolved light can still dilute either eclipse.

Astropy converts UTC MJD to barycentric TCB with a geocentric light-time correction. The calculation ignores the displacement of the low-Earth-orbit spacecraft from the geocenter. Phase is the fractional part of (JD − 2455197.5 − reference_time) × frequency. The fits do not propagate ephemeris or template covariance.

Run the first command offline. The second rebuilds the measurements from a cached or newly downloaded table and checks the normalized measurement hash.

```sh
.venv/bin/python results/creative-2026-12-12/eclipse-photometry/eclipse.py
.venv/bin/python results/creative-2026-12-12/eclipse-photometry/eclipse.py --cache data/raw/eb
```

This analysis uses NEOWISE data products from the Jet Propulsion Laboratory and the California Institute of Technology, funded by NASA, through the NASA/IPAC Infrared Science Archive.
