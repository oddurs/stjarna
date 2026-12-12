# When can we trust an orbit?

**Define a finite probability model before comparing samplers.** Keep the
fast search for finding candidates. Treat reported intervals as local to
the fitted solution until tests show that they cover competing periods,
noise uncertainty and the relevant source of light.

This review covers Stjarna at `79de09e` on 12 December 2026. Paper dates
below identify preprint versions. The linked upstream commits fix the source
snapshots. We reviewed code and published experiments. The benchmark
targets below are proposals. We have not run the external solvers.

## Which comparisons answer which question?

| Project | Published method and current evidence | Decision for Stjarna |
| --- | --- | --- |
| orbitize! | [Blunt et al., October 2019](https://arxiv.org/abs/1910.01756) compare Kepler solvers and describe rejection sampling (OFTI) and parallel-tempered MCMC for directly imaged systems. The later [DR4 model at f569658](https://github.com/sblunt/orbitize/blob/f569658d603405fe86e1bc4875a336772fdc43f3/orbitize/gaia.py#L434-L500) predicts Gaia along-scan positions. The [BH3 example](https://orbitize.readthedocs.io/en/latest/tutorials/Gaia_DR4_BH3.html) combines 558 prerelease CCD measurements into 63 transits and samples excess noise. | **Adopt** a fixed-parameter cross-check of the forward model. Compare identical transits before comparing posterior intervals. A stellar barycentric orbit matches a photocentre orbit only under appropriate light assumptions. Use a dark companion first. |
| orvara | [Brandt et al., September 2021](https://arxiv.org/abs/2105.11671) integrate out parallax, barycentric proper motion and instrument velocity offsets. They compare synthetic catalog quantities with the Hipparcos–Gaia Catalog of Accelerations (HGCA). [Source at 764dae8](https://github.com/t-brandt/orvara/blob/764dae85c90c030431ebf5c722ce32e3729b28ba/README.rst#L76-L140) also describes converting Gaia DR3 acceleration and jerk solutions into HGCA format. | **Adapt** the treatment of linear nuisance parameters and correlated catalog constraints. Match reference epochs and observing windows. A catalog acceleration comparison cannot validate individual DR4 centroids. Avoid multiplying a catalog likelihood by a likelihood for the same underlying measurements without modeling their dependence. |
| The Joker | [Price-Whelan et al., March 2017](https://arxiv.org/abs/1610.07602) test sparse simulated radial velocities (RVs), underestimated errors and APOGEE data. Their [sampler at f3f5f15](https://github.com/adrn/thejoker/blob/f3f5f1525f325e10969372786d409f9dc8045a72/thejoker/thejoker.py#L93-L145) evaluates marginalized likelihoods over prior draws. [Their tutorial](https://thejoker.readthedocs.io/en/latest/examples/4-Continue-sampling-mcmc.html) switches to local MCMC when samples concentrate in one mode. | **Adapt** the broad RV search as a check on aliases. Record the prior budget and accepted draws. A narrow likelihood can exhaust the budget. Avoid treating one surviving draw as proof of a unique orbit or applying a single-lined two-body model to blended velocities without a sensitivity test. |

## What the current code establishes

The [recovery tests](../../tests/integration/test_orbit_recovery.py) exercise
near-circular and eccentric orbits, long periods, RV outliers, dilution and
node ambiguity. The [posterior test](../../tests/unit/test_academic_publication.py#L126-L142)
checks effective sample size (ESS), ordered intervals and the correlation
diagonal for one astrometric case. These checks cannot measure coverage
across repeated observations.

[Astrometry](../../starnoodle/solvers/astrometry.py#L366-L425) distinguishes
jitter that sets reduced χ² to one from a profile likelihood that includes
the log variance. The [posterior](../../starnoodle/solvers/posterior.py#L208-L358)
fixes fitted jitter and proposes period, eccentricity and periastron time
around one optimum. Its linear marginalization includes the Gram determinant.
The low-ESS fallback starts near the same optimum. The
[joint sampler](../../starnoodle/solvers/posterior.py#L395-L597)
also fixes both jitters and initializes locally. The posterior code
reconstructs clipping decisions from residuals. Equal row counts alone
cannot establish identical membership.

### Why the probability target needs finite support

The [astrometric evaluator](../../starnoodle/solvers/posterior.py#L282-L299)
checks period and eccentricity but leaves periastron time T unrestricted.
The [joint log density](../../starnoodle/solvers/posterior.py#L464-L493)
also leaves ω and Ω unrestricted. The [Kepler solver](../../starnoodle/solvers/kepler.py#L27-L49)
reduces mean anomaly modulo 2π. At any allowed period P, T and T + nP give
identical likelihoods for every integer n. Each cycle carries the same
positive integral. Summing those copies diverges. The same issue holds for
full rotations of either angle. A finite local run may never leave one
cycle and may give useful conditional intervals. A tight proposal, high ESS
or wrapping after sampling cannot normalize the underlying density.
Astrometry also lacks an upper period limit. The joint density has no
isotropic sin i prior factor.

A separate [summary step](../../starnoodle/solvers/posterior.py#L149-L170)
aligns nodes modulo 180° even for joint draws. A simultaneous half-turn
of ω and Ω preserves sky position but reverses the orbital RV.
Preserve those distinct branches when velocities constrain the node.

**Regression fixture.** We evaluated the existing Kepler and RV functions
at days 0 through 396 in steps of 11. Set P = 94 days, T = 9 days,
e = 0.35, i = 65°, ω = 40°, Ω = 25°, axis and parallax both 2 mas,
and systemic RV zero. Adding three periods and both full rotations
changed positions by less than 10⁻¹³ mas and velocities by less than
10⁻¹¹ km/s. Turning both angles by 180° instead changed positions by
less than 10⁻¹³ mas and reversed every velocity. Require the first pair
to map to one prior state. Require the second pair to remain distinguishable
in joint predictions and summaries.

[RV scoring](../../starnoodle/solvers/radial_velocity.py#L583-L618) deserves
a separate label. The joint fit's RV gain profiles a constant against the
residual after subtracting the fitted velocity curve. The same velocities
helped determine that curve. The [RV-only fit](../../starnoodle/solvers/radial_velocity.py#L313-L337)
subtracts a five-parameter penalty. Adding the first gain to an astrometric
score would not yield a joint Bayesian information criterion (BIC).

## Proposed implementation order and acceptance tests

1. **Lock the prediction and likelihood conventions.** Save retained transit
   and RV IDs, units, time scale, reference epoch, uncertainties and flags.
   On Gaia BH3 (4318465066420528000), supply identical transit averages and
   physical parameters to both forward models. Include a synthetic
   high-eccentricity case and both node branches. Require maximum along-scan
   disagreement below 0.001 mas and below 1% of each row's uncertainty.
   Audit unit and sign conventions before changing priors. Separately compare
   transit aggregation. The prerelease example's row count is no acceptance
   target for a different data release.

2. **Specify priors and noise.** Use phase at a reference epoch in one
   cycle, bounded angles and a declared finite period range. Test uniform
   versus log-uniform period priors and a population-appropriate eccentricity
   prior against a uniform one. For isotropic orientations use uniform
   cos i. Account for the change of variables when sampling linear orbit
   coefficients. Sample separate astrometric and RV jitters with proper
   priors. Test correlated transit errors using a specified covariance
   matrix and its log determinant. Require parameterizations of the same
   model to agree within twice their combined Monte Carlo standard error
   on prespecified predictive means. Record prior-sensitive classifications.

3. **Keep alternate periods.** Save distinct local solutions before
   summarizing the orbit. Compare independent dispersed runs with a broad
   RV reference search under matched priors. For the
   [20 unflagged TYC 3143-2169-1 velocities](../../results/creative-2026-12-12/residuals/),
   require recovery of both 8.044 and 93.640 days on that subset. Their
   local BIC difference was only 0.17. Report mode-specific predictions.
   Require a justified relative probability estimate before publishing
   weights. Otherwise label the modes unresolved. For MCMC use independent
   ensembles and [rank and tail diagnostics](https://arxiv.org/abs/1903.08008).
   Proposed minima are four independent runs, rank-normalized split R̂
   below 1.01 and bulk and tail ESS above 400 for reported quantities.
   Coupled walkers do not count as independent runs. Good mixing within
   one solution cannot exclude another.

4. **Measure calibration and prediction separately.** Use
   [simulation-based calibration](https://arxiv.org/abs/1804.06788)
   on 1,000 prior-predictive draws with frozen observing schedules.
   Inspect rank distributions. Require nominal 68% and 95% coverage of
   period, eccentricity and derived mass within simultaneous 95% binomial
   bounds adjusted for six comparisons. Count failed fits separately and
   withhold a pass if any remain unresolved. Then stress-test short arcs,
   nearly edge-on orbits, scan aliases, correlated noise and eclipses
   outside the assumed model. [Ferrer-Chávez et al., March 2021](https://arxiv.org/abs/2103.12877)
   found inclination-dependent eccentricity bias in short imaging arcs.
   Measure the effect anew for Gaia cadences. Publish bias and failure rates
   before and after screening.

5. **Test physical claims on withheld epochs.** Compare models on identical
   rows with BIC = −2 log L + k ln N. Count each fitted parameter once,
   including each jitter. For a single-instrument dark companion this
   gives 13 joint orbital and astrometric terms including systemic velocity,
   plus two jitters. Refit every term in five time blocks and report
   predictive log scores and RMS by block. In the
   [102-transit eclipse study](../../results/deep-2026-12-12/motion/),
   a free delay improved BIC over a linear clock but worsened pooled RMS
   from 0.0738 to 0.0884 mas. A delay tied to geometry reached 0.0613 mas
   yet worsened the final block. Keep that failure visible. Require new
   eclipse timings before claiming a measured light-travel delay.
