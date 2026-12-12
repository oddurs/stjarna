# Search for a second period in Gaia DR4 astrometry

**Four short periods passed the residual screen. All four came from rejected primary fits.** The strongest lead is TYC 3143-2169-1. Gaia astrometry and velocities each favor about 94 days, but the velocity result depends on measurements affected by blending. No source here has a confirmed additional companion.

We used the cached observations for 101 catalog rows. Three rows lacked a primary solution. Of the remaining 98, only 28 had a saved residual score. We reproduced all 28 scores and ran the same search for the other 70 sources. Twenty residual fits improved BIC by at least 25 over the single-star model. Only four passed all default orbit cuts. None came from the 38 accepted primary fits. The two highest saved scores, for 6569742852554137088 and 2106240558825758336, both hit the eccentricity bound of 0.99 and failed the comparison with a jerk model.

## Four signals to check

The [screen](screen.csv) subtracts the cached orbital terms before fitting a second orbit. The [refit](refit.json) fits both periods together to the original astrometric transits. Errors are local estimates from the projected Jacobian. The deletion range omits each transit in turn and refits both orbits from the full solution.

| Gaia DR4 source ID | Residual period (d) | Simultaneous short period (d) | Deletion range (d) | Long period coverage | Interpretation |
| --- | ---: | ---: | ---: | ---: | --- |
| 2077494755035436416 | 94.406 | 94.249 ± 0.090 | 94.212–94.293 | 1.20 cycles | Check the velocity maximum with spatially resolved spectroscopy |
| 2015354309202181760 | 166.764 | 166.582 ± 0.311 | 166.489–166.820 | 0.41 cycles | Short period survives a cubic trend. The second orbit beats that trend by only 3.01 BIC units |
| 2103564828559484544 | 26.367 | 26.375 ± 0.009 | 26.371–26.378 | 0.27 cycles | The velocity search prefers 2.25 days with little separation from an alias |
| 6071009669625828224 | 50.293 | 50.187 ± 0.024 | 50.179–50.194 | 0.30 cycles | Recovers the known 50.226-day spectroscopic binary. The long period is poorly constrained |

The three long periods with less than one cycle change substantially as the model changes. The two-orbit fit can absorb curvature without measuring a physical outer orbit. The four residual passes are exploratory. They do not replace the original tiers or establish publication novelty.

## Why the 94-day lead needs follow-up

The original joint fit failed with an orbital unit weight error of 6.74. In the new astrometric fit, two periods of 1,576.12 and 94.249 days improve BIC by 333.29 over the long orbit alone and by 437.74 over a short orbit with a cubic trend. The latter comparison used 25 starting points. All 99 single-transit deletions retained the short period. None of the 107 raw astrometric rows carried the blended or multipeak flag. A resolved neighbor complicates the interpretation.

A separate velocity search used the default period grid without an astrometric seed. All 27 valid velocities contributed. The fit gives 94.116 ± 0.203 days, semi-amplitude 24.01 ± 2.03 km/s, 15.1 cycles and maximum phase gap 0.269. BIC improved by 50.32 over constant velocity. The nearest competing grid solution outside the alias exclusion interval trailed by 22.41 BIC units. The velocity predicted from the short photocenter orbit correlates with the measurements at −0.908 for one node choice. The 180-degree node ambiguity reverses this sign. The cached primary used the same Gaia velocities, so the blind velocity fit does not provide independent confirmation.

![Velocity measurements folded at the full-sample period](phase.svg)

Each single-velocity deletion gave 94.027–94.184 days. Removing the six deblended transits gave 93.923 days and a BIC improvement of 37.73 over constant velocity. Removing the one reblended transit (+13.47 km/s, outlier status 8) as well left 20 measurements. **Both positive velocities are among the seven flagged transits.** The blind search then selected 8.044 days. A local fit initialized at the full-sample solution found 93.640 days and beat the 8-day fit by just 0.17 BIC units. See the [subset comparison](blend.json) and the [ESA status bit definitions](https://gea.esac.esa.int/archive/documentation/GDR4/Gaia_archive/chap_datamodel/sec_dm_spectroscopy/ssec_dm_rvs_epoch_parameters_single.html) for bits 55 and 56.

We tested the exact 94.5-day alternative, three times 31.5 days, with eccentricity, phase, linear coefficients and jitter refitted. The astrometry also refit the long orbit. The increase in −2 log likelihood was 7.55 for astrometry and 8.49 for velocities. Allowing for one extra free period parameter reduces the BIC differences to 2.96 and 5.20. The alias remains plausible. The profile grid uses local likelihood optimization, which differs slightly from the default velocity solver.

## Controls and scope

- [Astrometric permutations](nulls.csv) shuffled standardized residuals after fitting each cached primary at its fixed orbital elements. We preserved observation times and scan geometry, restored the error scale and repeated the residual search. None of 16 trials per source passed. The maximum BIC improvement was 5.30.
- [Velocity trials](velocity.csv) include the original data, status subsets, all 27 deletions and 127 permutations of velocity and error together at fixed times. One permutation exceeded 50.32 BIC units, giving the observation rank 2 of 128. Default clipping retained 25 velocities in that trial. Ten of the 127 shuffled searches clipped at least one velocity, so sample sizes varied.
- These controls condition on selected sources. They do not account for searching 98 systems, correlated errors or systematic blending. The rank is not a survey false-alarm probability.

## Reproduction

Use the project environment and the archived 12 December database with 101 fitted catalog rows and accessible raw observation paths. Set `DB` to the database path. Run from the repository root. The scripts open SQLite read-only and regenerate files in this directory. [Screen results](screen.csv) record each astrometry SHA-256. The [refit file](refit.json) records both velocity hashes. Read source IDs as text.

```sh
export OPENBLAS_NUM_THREADS=1 PYTHONPATH=.
D=results/creative-2026-12-12/residuals
for stage in screen refit nulls velocity phase; do
    .venv/bin/python "$D/$stage.py" "$DB" || exit 1
done
```

The screen uses the repository defaults with a 10-day minimum grid period, 3σ CCD and transit clipping and the unchanged orbit criteria. The simultaneous comparison uses all normal points after CCD clipping. It alternates nonlinear orbital fits with a jitter likelihood profile, solving the linear coefficients at each step. It counts fitted coefficients, orbital parameters and jitter in BIC. The fits are local. They start from the cached primary and residual solutions. The short-orbit plus jerk comparison for the 94-day lead also starts at 94.25 and 94.5 days with three eccentricities and four phases each. The fixed alias check uses the same eccentricities and phases. Single-transit deletions start at the simultaneous solution. These checks can miss other minima.
