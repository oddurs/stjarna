# Independent infrared test of four Gaia orbit fits

We tested whether each source brightens and fades smoothly at its fitted orbital period or half that period. [NEOWISE](https://irsa.ipac.caltech.edu/data/WISE/docs/release/NEOWISE/expsup/sec2_3.html) supplied 1,528 usable paired infrared exposures from 2013–2024. We reduced them to 86 visits. **None of the eight tests found coherent modulation above its reference threshold.** These measurements cannot confirm an orbit, exclude a companion or constrain an optical signal without a color model.

| Gaia DR4 source | Period (days) | Visits | Semiamplitude at P / P÷2 (millimag) | Nearest visit to periastron (days) | Periastron half-window (days) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1741667001544338176 | 93.385 | 21 | 0.24 / 1.24 | 1.74 | 4.89 |
| 4806196806567227008 | 2665.884 | 21 | 1.67 / 1.37 | 25.15 | 41.25 |
| 5406865785567348480 (BH-006) | 529.855 | 22 | 1.78 / 2.45 | 27.37 | 0.51 |
| 5409048316153889792 (BH-002) | 215.119 | 22 | 1.86 / 2.14 | 1.09 | 1.03 |

**BH-006 has a coverage gap.** Its fitted eccentricity of 0.978 puts the central 180 degrees of true anomaly into about one day per orbit. The visit medians miss that interval by weeks. The half-window is the time from nominal periastron to 90 degrees of true anomaly. For eccentricity e, we used E = arccos(e) and P(E − e sin E)/(2π). The times assume the fitted ephemeris at J2017.5 (MJD 57936.375). We ignored sub-day clock and light-travel corrections. Period and epoch uncertainties accumulate across cycles. In particular, the 0.06-day margin for BH-002 is too small to establish coverage.

## Matching and measurement

[Inputs](inputs.json) give Gaia positions in degrees, fitted periods and errors in days, eccentricities, periastron offsets in days, UTC query times and IRSA Gator URLs. The fitted values come from the December 12 catalog snapshot. Each fit hash covers the stored result JSON. The source IDs refer to the [December 11 leads](../../screening-2026-12-11/README.md) and the [earlier catalog](../../discoveries.md). Direct IRSA TAP attempts timed out. Gator returned 1,788 exposures across the four three-arcsecond searches.

We kept detections within 1.8 arcseconds of the fixed Gaia DR4 position. Both bands required quality A, no artifact or moon flag, positive frame quality, image quality and South Atlantic Anomaly separation, one fitted component and no active deblend. Gaps over ten days separated visits. Each retained [visit](visits.csv) contains at least four exposures. We used the median time and magnitude per band. The largest visit median separation was 0.585 arcseconds. Matching alone cannot resolve blended light.

The Gaia ten-arcsecond field checks found one neighbor for 1741667001544338176 at 6.86 arcseconds, 9.84 G magnitudes fainter, and none for 4806196806567227008. BH-006 has four neighbors, the nearest 7.47 arcseconds away and 3.11 G magnitudes fainter. BH-002 has six, the nearest 3.21 arcseconds away and 7.51 G magnitudes fainter. Optical contrasts do not establish infrared dilution.

## Sensitivity and replay

We averaged the W1 and W2 visit magnitudes with equal weights. We projected out a constant, linear trend and annual sine and cosine from both the measurements and each trial waveform. This limits slow drift and seasonal bias. The approximately six-month cadence still permits aliases. The [tests](tests.csv) report the fitted sine and cosine amplitude in magnitudes. Each threshold is the 99th percentile from 20,000 random sign flips of the detrended residuals, one sign per visit. This diagnostic assumes independent symmetric visit errors. It does not account for all calibration correlations.

We added a sinusoid with a 0.050 magnitude peak-to-peak range to the measured visit series. For each test we tried 72 equally spaced phases at each of 21 periods spanning ±1 fitted period error, then refit at the nominal frequency. All 72 phases cleared the original threshold at every tested period. This sensitivity applies to sustained signals of that size in the combined light. It does not extend to brief eclipses, color changes that cancel between bands or brightening confined to periastron.

From the repository root, run the first command for an offline replay. The second rebuilds the visit medians from cached or newly downloaded IRSA tables.

```sh
.venv/bin/python results/creative-2026-12-12/independent/analyze.py
.venv/bin/python results/creative-2026-12-12/independent/analyze.py --cache data/raw/neowise
```

The input SHA-256 values cover the original response bytes and the normalized measurement rows separately. The replay checks the rows because Gator changes the timestamp in the response header. The row digest uses sorted data lines with single spaces between fields and a newline between rows.

This analysis uses NEOWISE data products from the Jet Propulsion Laboratory and the California Institute of Technology, funded by NASA, through the NASA/IPAC Infrared Science Archive.
