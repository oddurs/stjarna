# Other physical tests on 12 December 2026

## A 50-day signal inside slow sky motion

Gaia DR4 6071009669625828224 has a published 50.226 ± 0.049 day
single-lined spectroscopic orbit (SB1). A free astrometric search found
1,935 days but failed three screening checks. The formal significance was
3.6, the improvement over jerk was only 7.7 BIC units and the orbit TUWE was 3.84.

We fixed the SB1 period, eccentricity and periastron time. We then fit four
linear orbit coefficients together with position, proper motion, parallax,
acceleration and jerk on all 107 transit averages. The [BIC improvement](timing.json)
over the same model without the SB1 terms was 188.68. A circular outer orbit
in place of acceleration and jerk improved BIC by 14.15. The best period was
2,550 days on a 900–10,000 day grid with 50-day steps. The observations span
1,880 days. We profiled the jitter on a common sample and counted the extra
period parameter. A circular model restricts the outer shape. The baseline
is too short to claim a measured outer period.

For SB1 plus jerk the ratio of photocentre to primary semimajor axis is
0.840. A single-star host mass of 1.134 solar masses implies a companion mass
of 1.33 solar masses and light fractions of 0.086 or 0.994 depending on
which side of the barycentre contains the photocentre. Varying K₁ alone by
its quoted error gives ratios 0.784–0.905. Changing the slow motion model
also matters. The best circular orbit gives a ratio of 0.776. A third source
of light, blended velocities or a biased inclination would change these
estimates. Eight of 31 RV transits required deblending. These data support
recovery of the known short period but cannot determine the companion type.

## The resolved neighbor of TYC 3143-2169-1

Gaia DR4 links 2077494755035436416 to 2077494755029839616. The neighbor is
3.5805 arcseconds away and 7.7003 magnitudes fainter in G. Its parallax is
3.000 ± 0.198 mas against 3.472 ± 0.065 mas for the target. At the target
distance the [projected separation](wide.json) is about 1,031 AU. A bound
orbit would require semimajor axis greater than half that separation.
By Kepler's third law, 1,576 days would then require more than seven million
solar masses. A three-solar-mass system at that period has a semimajor axis
of 3.82 AU. The resolved neighbor cannot supply this stellar orbit.
It could still contaminate measurements. Six of 27 RV transits required
deblending.

## Sample and replay

The [sample](sample.csv) uses each retained SB1-constrained fit and its host
mass. The light fractions are B(1 ± D), where B is the companion mass
fraction and D is the photocentre-to-primary axis ratio. Values outside
[0, 1] indicate an inadmissible branch. Near cancellation or a poor fit
can make inferred masses unstable. These are exploratory quantities.

The [catalog queries](catalogs.json) cover the 32 retained SB1 fits plus
2015354309202181760, 2077494755035436416 and 2103564828559484544. They use
the [16 Gaia DR4 tables](../../run-2026-12-12/audit/README.md) and stellar
and velocity summaries. The DR3 and SIMBAD cone checks covered the last
three sources and 6071009669625828224. We also checked DR3 variability,
DR3 two-body orbits, SIMBAD aliases and DR4 neighbors for the six eclipse
models. A missing row cannot establish priority.

For the full sample replay, set DB to the retained 101-fit SQLite snapshot.
The snapshot and its referenced epoch CSVs are local. The script reads the
database in read-only mode and uses the archived TAP results.

```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python results/creative-2026-12-12/physics/replay.py "$DB"
```

The [main eclipse test](README.md) runs separately from the included transit
averages. The measurements come from the European Space Agency's
[Gaia mission](https://www.cosmos.esa.int/gaia) and the Gaia Data Processing
and Analysis Consortium. The alias search used SIMBAD at CDS, Strasbourg.
