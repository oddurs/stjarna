# Apply the same diagnostic to all six eclipse systems

Eclipse-dependent orbital motion improves predictions for more than BH-018.
Two other sources merit targeted tests: 4632931233072288896 and
4702006058222771072. These are exploratory results from the same selected
sample. Neither has independent photometry in this analysis.

| Gaia DR4 source | Transits | Orbit RMS | Moving-light RMS | Fixed-blend RMS | Phase rank of moving-light model |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4883510895115548928 | 102 | 0.2581 | 0.1059 | 0.3470 | 1/100 |
| 1977099276019785984 | 100 | 0.1569 | 0.1562 | 0.1580 | 39/100 |
| 1980105753132084480 | 90 | 0.0406 | 0.0437 | 0.0417 | 75/100 |
| 4632931233072288896 | 88 | 0.1076 | 0.0485 | 0.1378 | 2/100 |
| 4702006058222771072 | 88 | 0.1443 | 0.0782 | 0.1386 | 2/100 |
| 997092948579595008 | 68 | 0.1910 | 0.1365 | 0.2106 | 18/100 |

RMS values are milliarcseconds from five contiguous time blocks. We refit
linear parameters on the remaining blocks and predict every withheld
transit. The nonlinear period, eccentricity and periastron time remain fixed
to each published single-lined spectroscopic orbit (SB1). These are conditional
tests. The detailed BH-018 analysis also refits nonlinear parameters and
therefore has different scores.

The 4632931233072288896 model improves in all five blocks. The
4702006058222771072 model improves in four. The 997092948579595008 model
worsens the final block despite its in-sample likelihood improvement.
The original [six-source selection](../../creative-2026-12-12/physics/eclipses.csv)
includes every retained target with a Gaia eclipse template. Two systems
show little or no improvement. This comparison does not estimate a catalog
false-positive rate.

## Model and limits

The reference model has five astrometric and four linear orbit coefficients.
The moving-light extension adds the same four orbit columns multiplied by
`10^(0.4 d) − 1`, where `d` is the photometric dimming. All four added
coefficients are free. This allows a different orientation and scale; it does
not impose the physical single-slope model used for BH-018. The fixed-blend
model instead adds two sky-offset columns multiplied by that factor.
[Scores](scores.json) also include a five-parameter drifting blend and a
three-parameter photometric term with constant and twice-scan-angle components.

We reconstruct the published two-Gaussian template with periodic copies and,
where present, its half-period cosine. The convention follows
[Mowlavi et al., equations 1–3](https://arxiv.org/html/2211.00929#S2.SS2.SSS1).
The brightest phase on a 16,384-point grid defines zero dimming. This permits
broad overlapping eclipses without an arbitrary out-of-eclipse mask.
The [Gaia data model](https://gea.esac.esa.int/archive/documentation/GDR4/Gaia_archive/chap_datamodel/sec_dm_variability/ssec_dm_vari_eclipsing_binary.html)
defines the input fields. Both photometric and spectroscopic models come from
Gaia, and their uncertainties are not propagated in this diagnostic.

Prediction fits use reported transit errors and the original stored jitter.
In-sample BIC comparisons separately profile Gaussian jitter for each model
and count the added coefficients. All comparisons use the same transits.
The 100 phase trials shift the whole photometric template by 0.00–0.99 cycles.
A rank counts the nominal phase plus shifted phases with equal or smaller
prediction RMS. Nearby phases are correlated. A rank is not a false-alarm
probability, and source selection was not blind.

## Replay

[Inputs](inputs.json) retain photometric models, SB1 elements, original jitter,
source IDs and hashes. The six transit CSVs contain all 536 normal points.
The original raw astrometry hashes identify the prior downloads. Run offline:

```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 .venv/bin/python -Werror results/deep-2026-12-12/controls/replay.py
```

Add `--database /path/to/resume.db` to regenerate the transit files from the
retained 101-fit snapshot. Source IDs and transit IDs must retain integer
precision. The script preserves the original fits and thresholds.
