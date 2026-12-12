# Ten checks on the seven screening passes from 11 December

On 12 December 2026, three fits passed, one raised warnings and three failed.
The only overall change was 20 Ari, which went from WARN to FAIL.
All 56 results from the first eight checks stayed the same.
These are repeat assessments of [earlier fits](../../screening-2026-12-11/README.md).
They add no new targets to the search.

| Gaia DR4 source | Eight checks | Ten checks | RV consistency | Main evidence |
| --- | --- | --- | --- | --- |
| 4806196806567227008 | PASS | PASS | PASS | 40 velocities, ΔBIC +35.80, residual RMS/K₁ 0.262 |
| 1741667001544338176 | PASS | PASS | N/A | The retained astrometric fit has no velocity test |
| 4003416983143535104 | PASS | PASS | PASS | HD 106398 has a known orbit |
| 4520630207806279168 | WARN | WARN | PASS | Residuals depart from normality. A neighbor lies 1.99 arcseconds away |
| 106051542927008128 | WARN | FAIL | FAIL | 20 Ari has weak RV support, a scan-angle warning and an X-ray match |
| 1409536042377187072 | FAIL | FAIL | WARN | Scan-angle and residual checks failed. RV residual RMS/K₁ is 0.873 |
| 2106590508461039232 | FAIL | FAIL | N/A | Residuals failed. The acceleration fit excluded the available velocities |

The verifier records PASS with value N/A when the fit has neither joint velocities
nor an SB1 orbit for comparison. Neither N/A row has independent RV support
from that check. For 20 Ari the RV residual RMS is 1.332 times the fitted velocity
semi-amplitude. The RV improvement over constant
velocity is only 6.36 BIC units. The combination of RMS/K₁ above 1 and ΔBIC
below 10 triggers FAIL. This verdict concerns the retained fit.

## Earlier leads

- **4806196806567227008** retains its 2665.9-day joint fit. The absolute posterior
  correlation between parallax and orbital semimajor axis is 0.0585.
  The observations cover only 0.71 cycles. The posterior has 74.7 effective
  samples. More velocity measurements across a longer baseline remain important.
- **1741667001544338176** retains its 93.385-day astrometric fit.
  The absolute correlation is 0.6019. The source lies 0.618 magnitudes above
  the reference main sequence. Its surface gravity estimate of 4.1516 in log g
  falls below the 4.25 cutoff for a brightness warning. The
  [94.5-day comparison](../../screening-2026-12-11/period-comparison.json)
  tests one specific scan alias. The target manifest lists 32 RV transits.
  On 12 December, one [DataLink](https://gea.esac.esa.int/data-server/data)
  request for epoch velocities returned HTTP 500. The server error leaves
  the velocity evidence unresolved.

All seven fits passed the color–magnitude and parallax degeneracy check.
The main-sequence comparison excluded the two low-gravity hosts
4003416983143535104 and 4520630207806279168. Their parallax tests still ran.

## Inputs and validation

The [verification record](verification.json) gives input values, query text,
posterior methods, per-check outcomes and diagnostics for every warning and
failure. The run used `DiscoveryCatalog.verify_all` at
`aec4f0ee50e6fb6367249137c33fe03bc098ad10` on a copy of the retained
verification snapshot. It preserved the fitted host masses and orbits.
Five joint fits used Goodman–Weare MCMC posteriors. The astrometric and
acceleration fits used marginalized Student-t importance sampling.

Both [Gaia DR4 TAP](https://gea.esac.esa.int/tap-server/tap/sync) queries
returned all seven rows on 12 December. The run used parallax, parallax
uncertainty, G magnitude and BP−RP from gaia_source, plus extinction, reddening
and surface gravity from ap_xp. It used the 11 December Gaia neighbor and
non-single-star queries and VizieR responses from the original run.
The initial neighbor request returned HTTP 503. The retry succeeded.
The saved VizieR responses record no query errors. A missing match in the
five previously queried Gaia tables does not establish novelty. The separate
catalog audit determines which prior solutions need review.

The replay compared the inputs with the [observation hashes](../../screening-2026-12-11.csv)
and [earlier verification record](../../screening-2026-12-11/verification.json).
It checked each posterior method, effective sample size and period quantiles.
The local database, catalog responses and epoch files remain outside the repository.

```text
13 observation hashes, 7 fit periods, 7 posteriors and 56 earlier statuses matched
{'PASS': 3, 'WARN': 1, 'FAIL': 3}
```
