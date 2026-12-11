# Gaia DR4 screening on 11 December 2026

These results use the eight-check verifier at revision
`b2afb502f12d55eeb0fdb73ac798bca1a29e78dd`. They do not claim passage under
subsequent verification rules.

We screened 17 of 44 queued targets. Ten failed the orbit screen. Seven reached the eight checks. Three passed all eight, including the known binary HD 106398. The two remaining leads need independent follow-up. This search does not establish priority or confirm a companion.

| Gaia DR4 source | Period in days | Fit | Screen | Eight checks | Assessment |
|---|---:|---|---|---|---|
| [4806196806567227008](4806196806567227008.svg) | 2665.9 ± 241.3 | Joint | VERIFIED | PASS | Follow up the incomplete orbit |
| [1741667001544338176](1741667001544338176.svg) | 93.385 ± 0.083 | Astrometry | VERIFIED | PASS | Seek independent velocities for TYC 1124-824-1 |
| 4003416983143535104 | 631.59 ± 0.96 | Joint | GOLD | PASS | HD 106398 has a DR3 orbit |
| 4520630207806279168 | 137.312 ± 0.025 | Joint | VERIFIED | WARN | HD 177597 has a DR3 orbit. Residuals and a neighbor raise concerns |
| 106051542927008128 | 2007 ± 190 | Joint | VERIFIED | WARN | [20 Ari](https://exoplanetarchive.ipac.caltech.edu/docs/DR4-DPACP-292-The_Exoplanet_Candidate_Catalogue.pdf#page=19) has a published candidate. Image quality and X-ray emission raise concerns |
| 1409536042377187072 | 2052 ± 210 | Joint | PROVISIONAL | FAIL | Scan angle and residual tests failed |
| 2106590508461039232 | 303.19 ± 0.86 | Orbit with acceleration | PROVISIONAL | FAIL | Known binary. Residual test failed |

The table gives fit errors. [Posterior results](verification.json) give the 16th, 50th and 84th percentiles separately. The [queue](../screening-2026-12-11.csv) includes rejection reasons, raw file SHA-256 hashes and 27 pending targets. Read source IDs as text. A blank field indicates no available value. The periods use days, angles use milliarcseconds for the fitted semimajor axis and parallax, velocities use km/s and mass functions use solar masses.

## Follow-up

- **4806196806567227008** has 68 astrometric transits and 40 velocities. The joint solution covers 0.71 cycles with eccentricity 0.859. The astrometry alone hit the eccentricity bound of 0.99. The joint fit improved the radial velocity BIC by 35.8 over constant velocity. Removing one transit shifted the fit by at most 0.59 standard deviations. The posterior has only 75 effective samples. More velocities over a longer baseline can test the period. No Gaia DR4 neighbor appeared within 10 arcseconds.
- **1741667001544338176** has 61 astrometric transits over 19.41 cycles. The previous DR3 acceleration solution had no orbital period. The fitted period lies 1.18% below 94.5 days, a multiple of 31.5 days. The default alias check does not test 94.5 days explicitly. The best competing period in the fit trails by 64.1 BIC units. Removing one transit shifted the fit by at most 1.09 standard deviations. One Gaia neighbor lies 6.86 arcseconds away and is 9.84 magnitudes fainter. This fit has no radial velocities.

### Test of the 94.5-day alternative

We compared 93.38503856 and 94.5 days on all 61 transits with the same CCD mask. We used 36 starting points per period, with 12 phases at each of three eccentricities (0.1, 0.6 and 0.9). We refit eccentricity, periastron time, linear coefficients and jitter. The two [profile values](period-comparison.json) of −2 log likelihood were −352.890 and −256.438, with the same additive constant omitted. Jitter rose from 0.0058 to 0.0666 mas at 94.5 days. The 94.5-day model had a BIC higher by 96.45 at equal parameter counts. Counting the selected period as an extra free parameter reduced the difference to 92.34. This test disfavors the exact 94.5-day alternative. Other scan effects remain possible.

## Inputs and replay

The starting database held 84 fits for 128 targets. We copied the database and raw observations before screening. The final copy holds 101 fits. We left the original catalog and submission unchanged.

All 44 target positions matched [Gaia DR4 TAP](https://gea.esac.esa.int/tap-server/tap/sync) within 0.00000001 degree per coordinate. We checked the DR4 tables nss_two_body_orbit, nss_acceleration_astro, nss_non_linear_spectro, nss_vim_fl and bh_two_body_orbit. Missing entries do not exclude DR3 or other published solutions. We also queried SIMBAD by DR3 and DR2 identifier with a 3 arcsecond fallback. All seven screening passes had 10 arcsecond Gaia neighbor queries and ten VizieR catalog queries. The first neighbor query returned HTTP 503. The retry succeeded. VizieR reported no query errors.

Both 44-source [ESA DataLink](https://gea.esac.esa.int/data-server/data) requests timed out after 225 seconds. Individual requests returned 17 EPOCH_ASTROMETRY and seven EPOCH_PARAMETERS_RVS_SINGLE files. We checked the ID on every row. The screen used DiscoveryCatalog.screen with its default vetting, acceleration fallback and leave-one-transit-out checks. The replay used the original revision recorded above. A later verifier can change the outcomes. For a local replay from that retained worktree, activate the project environment and run the following command from its repository root.

```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python data/raw/check/replay.py
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 python data/raw/check/alias.py
```

The replay helper and its raw files, database snapshot and cached catalog responses are retained locally under data/raw. None are included in this repository, so the command does not run from a fresh clone. It copies the snapshot, checks each file hash, reruns the fits, samples the posteriors and compares the period, tier and verification status with the saved results.
