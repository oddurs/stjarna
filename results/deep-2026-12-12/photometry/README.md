# Two independent eclipse clocks for Gaia 4883510895115548928

NEOWISE and ASAS-SN recover a 1.36149-day eclipse cycle from separate period searches. Neither search used Gaia eclipse timing, widths or depths. **The secondary eclipse blocks a much larger share of the primary eclipse's lost light in the infrared.** The ratio is 0.734 in the infrared and 0.219 in optical V. This color difference matters when using infrared timing to predict an optical position shift.

| Measurement | NEOWISE W1 and W2 | ASAS-SN V |
| --- | ---: | ---: |
| Sampling | 253 exposure pairs in 21 visits | 393 observations on 337 observing days |
| Span in days | 3,638.1 | 1,556.8 |
| Best period in days | 1.36148355 | 1.36149216 |
| Period, 16th–84th percentiles | 1.36148118–1.36148569 | 1.36148836–1.36149796 |
| Primary eclipse near the optical midpoint, BJD TCB | 2457607.370895 | 2457607.371395 |
| Primary depth in magnitudes | 0.259 / 0.244 | 0.251 |
| Secondary depth in magnitudes | 0.173 / 0.184 | 0.050 |
| Secondary / primary fractional flux loss | 0.734 (0.694–0.791) | 0.219 (0.198–0.260) |
| Ratio after deleting one visit or optical season | 0.716–0.763 | 0.208–0.234 |

The best periods differ by 0.74 seconds. At the primary eclipse nearest the optical time midpoint, the optical prediction falls **0.72 minutes later**. The 16th–84th percentile interval spans −3.44 to +4.03 minutes. We propagated each resampled epoch and period together to cycle −656 from the template reference eclipse. The observations do not establish a changing period or a light-travel delay.

For each depth D in magnitudes we used fractional loss 1 − 10^(−0.4 D). The infrared summary uses the mean fitted magnitude depth across W1 and W2. The infrared ratio divided by the optical ratio is **3.35 (2.80–3.78)**. Constant extra light within a band divides both fractional losses by the same factor. The ratio therefore reduces sensitivity to constant dilution. Band-dependent eclipse shapes, variable contamination and calibration errors can still affect it. It does not give a unique temperature, mass or identity for the third source.

## Tests across surveys

Using the infrared timing and widths unchanged, we fitted only the optical depths and camera offsets. The optical RMS fell from 0.04989 to 0.02880 mag, close to 0.02833 mag with optical timing free. No other shift on a 1,000-point phase grid did as well. In reverse, the optical template reduced infrared RMS from 0.05703 to 0.02402 mag. Ten of 999 shifted templates did at least as well as the unshifted optical template. These neighboring shifts are correlated. The counts are alignment checks, not false-alarm probabilities.

The [infrared](template.json) and [optical](optical-template.json) templates use BJD TCB 2458500.5 as the phase origin. The reference time is 3,303 days after JD 2455197.5. Gaussian 2 is the primary eclipse. Its predicted epoch nearest that reference falls outside the optical span, so the table compares the clocks inside their overlap.

## Search and uncertainty

The [analysis](timing.py) scans 0.30–4 days uniformly in frequency with step 1/(50 × time span). It subtracts a mean for each infrared visit or optical camera. Each search uses 100 phase bins and scores two five-bin boxes half a cycle apart. A box needs four observations. Its score is the squared positive sum of centered magnitudes divided by its count.

We refined 32 seeds per survey using two periodic Gaussians, allowing eclipse separation from 0.36 to 0.64 cycles and widths from 0.006 to 0.07 cycles. We fitted unweighted depths separately by band and projected out the baseline terms at each iteration. Signed depths allow weak alternatives to include a brightening. Thirty-one infrared and all 32 optical fits converged. The strongest distinct infrared alternative was 0.68074 days, with summed squared residuals 0.2690 versus 0.2343 mag². The optical runner-up was 2.72298 days, with 0.3578 versus 0.3154 mag². The [results](results.json) group frequencies within 0.2 inverse spans for this comparison. The search can miss very asymmetric binaries or other minima.

Each survey had 500 local bootstrap fits at the preferred solution. We resampled complete infrared visits and optical days, retaining the paired measurements within each block. All infrared fits and 499 optical fits converged. The intervals condition on the selected period family and Gaussian model. They exclude clock systematics and uncertainty over aliases. We combined all pairs of independent survey draws for the timing and color comparisons. We also omitted each of five optical seasons in turn, using 60-day gaps as boundaries, and each of 21 infrared visits.

## Data and replay

- The [NEOWISE measurements](../../creative-2026-12-12/eclipse-photometry/measurements.csv) and [IRSA provenance](../../creative-2026-12-12/eclipse-photometry/sources.csv) retain the earlier exposure cuts. This run reads no Gaia template.
- The [ASAS-SN V-band light curve](https://asas-sn.osu.edu/variables/8c61027d-e09e-58a9-be45-63a8d945e1db) identifies ASASSN-V J040221.62-320003.8. The [catalog cross-match](../../creative-2026-12-12/eclipse-photometry/README.md) gives a 0.18 arcsecond separation and the same Gaia DR3 ID. The [ASAS-SN survey](https://academic.oup.com/mnras/article/491/1/13/5579030) uses aperture photometry. Unresolved light is possible. The CSV export returned only a header. We saved the [JSON response](https://asas-sn.osu.edu/variables/8c61027d-e09e-58a9-be45-63a8d945e1db.json) as [asassn.json](asassn.json) on 12 December 2026 at 16:02:23 UTC. All rows report 0.020 mag errors. The script verifies both input hashes. A TESS archive request timed out.
- We treated ASAS-SN HJD as heliocentric UTC, reversed that correction and applied barycentric light time in TCB. NEOWISE uses UTC MJD. Both conversions assume the geocenter. The ASAS-SN export does not specify its clock scale.

Run from the repository root. The command regenerates the templates, [infrared draws](infrared-draws.csv), [optical draws](optical-draws.csv) and numerical summary offline.

```sh
OPENBLAS_NUM_THREADS=1 .venv/bin/python results/deep-2026-12-12/photometry/timing.py
```
