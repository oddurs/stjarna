# How to test eclipse-driven motion

Research and archive checks on 12 December 2026

**Benchmark the existing motion fit before adding a binary-star solver.** Gaia already publishes orbital variability-induced motion (VIMO). Stjarna's useful test is whether independently measured eclipse times predict the direction and size of Gaia's position changes, including stars without a published VIMO solution. An eclipse alone cannot establish a bound triple.

For BH-018, [independent optical and infrared fits](../../results/deep-2026-12-12/photometry/README.md) give a 1.36149-day cycle. With optical timing, held-out position RMS falls from 0.3584 to 0.0675 mas. The [infrared fit](../../results/deep-2026-12-12/motion/README.md) reaches 0.0711 mas with a separate response for each eclipse. Both tests reuse the same 102 Gaia positions. Only seven secondary eclipses exceed the adopted depth threshold and they sample one projected direction.

## A benchmark available now

The query selected rows from the [ESA Gaia DR4 archive](https://gea.esac.esa.int/archive/) for `solution_type='VIMO'` in `gaiadr4.nss_two_body_orbit`. All 200 distinct IDs match [Table 7 of the astrometric processing paper, version 1](https://arxiv.org/html/2612.04623v1#A6.T7). None of the three deep-study IDs appears in this set. The exact IDs checked were `4883510895115548928` (BH-018), `4632931233072288896` (TYC 9353-516-1) and `4702006058222771072`. A blank VIMO result does not exclude published spectroscopic or photometric orbits.

The initial archive join timed out. Four successful batches of 50 exact IDs returned 194 matches in [vari_eclipsing_binary](https://gea.esac.esa.int/archive/documentation/GDR4/Gaia_archive/chap_datamodel/sec_dm_variability/ssec_dm_vari_eclipsing_binary.html).

| Gaia light-curve model | Sources | Implication |
| --- | ---: | --- |
| Two Gaussians | 42 | Start with the [current model](../../results/deep-2026-12-12/motion/joint.py). |
| Two Gaussians plus half-period cosine | 149 | The cosine follows eclipse 1 for 103 and eclipse 2 for 46. Test both. |
| One Gaussian plus half-period cosine | 3 | Do not invent a second eclipse. |
| No eclipse-table row | 6 | Unknown variability class. Exclude from eclipse-specific scoring. |

The [ID list](vimo.csv) preserves decimal source IDs as text when read with a string schema. [Query records](vimo-sources.json) include UTC, URLs, counts and SHA-256 hashes. The Gaia archive's `ref_flux_g` was empty for all 200. The derived value multiplies each `flux_factor_cms_vim` by its published Table 7 mean flux to give `cms_flux_electrons_per_s`. Retain the precision limit of the published integer means. Do not substitute an unrelated median. The six missing matches and the 152 unsupported light-curve shapes are separate categories.

[Gaia DR4 §11.2.4.4.5, equation 11.22](https://gea.esac.esa.int/archive/documentation/GDR4/Data_analysis/chap_cu4nss/sec_cu4nss_astrobin/ssec_cu4nss_astrobin_models.html) scales the variable star's projected orbit by `1 − C/F(t)`, where C is that derived flux. Normalize by the uneclipsed factor `1 − C/F₀`. Stjarna's equivalent multiplier is `1 + s(F₀/F(t) − 1)` with `s = C/(C − F₀)`. This assumes one variable component and an identifiable reference brightness F₀. Gaia's mean flux and a fitted out-of-eclipse flux need not coincide. Near cancellation the normalized slope diverges. Fit the unnormalized displacement there. Gaia filters solutions near unity in its own flux-factor convention, so the catalog undersamples this regime.

## What to borrow

| Project or study | Evidence | Change for Stjarna |
| --- | --- | --- |
| [Czavalinga et al.](https://www.aanda.org/articles/aa/pdf/2023/02/aa45300-22.pdf) | Of 403 Gaia triple candidates, 22 had sufficient TESS timing coverage for analytical light-time models. | Separate eclipse detection, timing curvature and recovery of the outer orbit. |
| [Bashi and Tokovinin](https://arxiv.org/html/2411.17819v1) | A possible background eclipse complicated TIC 158579379. Six CHIRON velocities for TYC 7022-556-1 fit a 2.2079-day orbit. | Test the aperture and recover the inner velocity cycle before assigning lines. |
| [Borkovits et al., preprint §2.4](https://arxiv.org/html/2610.31200v1) | For TIC 343763382, three correlation dips yielded separate velocities for the three stars. | Compare multi-template line fits. Their systems have additional outer eclipses that BH-018 lacks in our evidence. |
| [ellc model](https://doi.org/10.1051/0004-6361/201628579) and [repository](https://github.com/pmaxted/ellc) | Fast detached-binary models use triaxial stellar shapes. Source builds can require Fortran. | Simulate detached eclipses with limb darkening, finite exposures and varying dilution. Keep the outer sky projection separate. |
| [PHOEBE 2.5 contact example](https://phoebe-project.org/docs/2.5/examples/contact_spots.ipynb) and [repository](https://github.com/phoebe-project/phoebe2) | Contact geometry and spots alter flux throughout the cycle. | Test contact and spotted alternatives for [TYC 9353-516-1](../../results/deep-2026-12-12/photometry/prior.json). A Gaussian depth does not measure a stellar radius. |

## Priorities and proposed acceptance tests

These are proposed experiments. No new dependency or threshold entered the discovery pipeline.

1. **Recover published solutions.** Freeze the 42 simple cases before tuning. Report requested, downloaded, usable and failed counts separately. For every usable source, hold out five chronological blocks. Compare orbital displacement against an orbit alone, a drifting blend and scan-angle terms on identical transits. Publish each block's error, period aliases and recovered sky motion. Report failure cases even if the catalog model wins. Add cosine support only after reproducing the catalog flux over a full phase grid, including both phase conventions. Report each model class separately. These selected archive solutions measure agreement with Gaia. They cannot measure survey purity.

2. **Measure false positives before promoting targets.** Inject signals into actual scan times, directions and errors. Include constant stars, eclipses with no motion, static and drifting blends, unrelated eclipses, scan-dependent color shifts and near-cancelling triples. Vary third light, eclipse coverage and outer phase. Refit the entire search including competing periods. Reserve untouched stars for evaluation. As an initial target, require zero promotions among 300 independent null systems per major contaminant class for a one-sided 95% binomial upper bound below 1%. Repeated shuffles of one star do not supply 300 independent systems. Report recovery by coverage and dilution at that threshold.

3. **Challenge the light model.** Keep the default dependency budget at zero additions. In separate pinned environments, generate a small ellc detached grid and PHOEBE contact examples. Save inputs, passbands and output arrays. Measure runtime and replay error before choosing a backend. The [secondary-to-primary flux-loss ratio](../../results/deep-2026-12-12/photometry/README.md) is 3.35 times larger in infrared than V, with a conditional 2.80–3.78 interval. Test whether a common geometry predicts held-out seasons in both bands after allowing band-specific dilution. Include changes in the missing light's location across each stellar disk. Report alternative geometries that fit equally well.

4. **Resolve the velocity and clock ambiguity.** For BH-018, [predictions](../../results/deep-2026-12-12/physics/README.md) give a 10.23 km/s pair amplitude versus 16.89 ± 1.55 km/s from one set of lines. Obtain spectra near both inner quadratures at opposing outer velocity extrema. Use eclipse spectra to identify fading lines. Require consistent opposing outer drifts of the pair barycentre and third component before adopting component masses. Measure eclipse times with documented clocks near both predicted delay extrema. Fit primary and secondary events separately. Predict an untouched season against linear and quadratic clocks. The free-delay fit already predicts worse overall and the geometry-based fit worsens the final block. Keep the roughly 13-minute delay a prediction until independent timing recovers its sign and phase.
