# Prior catalog checks on 11 December 2026

This audit uses the catalog at revision `b2afb502f12d55eeb0fdb73ac798bca1a29e78dd`. The starting catalog held 84 fitted targets and 44 pending targets. This audit covers the 31 fits that passed screening and all 44 pending targets. The sample labels record the starting state. No fit or catalog entry changed in this audit.

## Screening and verification

| Screening tier | Verification PASS | WARN | FAIL |
| --- | ---: | ---: | ---: |
| GOLD | 3 | 5 | 0 |
| VERIFIED | 7 | 7 | 1 |
| PROVISIONAL | 2 | 3 | 3 |
| Total | 12 | 15 | 4 |

Every row in the 31 cached epoch astrometry files and nine available radial velocity files carried the expected source ID. The cached Gaia DR4 checks classified 18 sources as single-lined spectroscopic binaries with a new fit, two as published astrometric orbits, one as an acceleration solution with a new fit and ten as unmodeled. These checks establish consistency with the local data. They cannot establish priority.

## Prior orbits

Gaia DR3 lists orbits for nine of the 31 passing fits. Three of the ten sources marked unmodeled in DR4 have DR3 orbits.

| Source | DR3 period in days | Local best fit in days | Interpretation |
| --- | ---: | ---: | --- |
| BH-012, KO UMa | 1.852201 | 2228.50 | DR3 lists a spectroscopic orbit. The long astrometric signal covers only part of a cycle. |
| BH-029, HD 48338 | 412.203 | 416.59 | DR3 lists a similar spectroscopic period and an acceleration solution. |
| BH-030, AG+58 1091 | 89.756 | 89.54 | DR3 lists a joint astrometric and spectroscopic orbit. |

The [starting dossier](https://github.com/oddurs/stjarna/blob/b2afb502f12d55eeb0fdb73ac798bca1a29e78dd/results/discoveries.md) labels BH-012 as new. The [submission table](https://github.com/oddurs/stjarna/blob/b2afb502f12d55eeb0fdb73ac798bca1a29e78dd/results/submission/manuscript_rnaas.tex) gives a posterior median of 21,524 days for the long signal. The large difference from the best fit shows that the period is poorly constrained. KO UMa is also a [known pulsator](https://doi.org/10.1086/429876). Check the short radial velocity signal against pulsation before interpreting the two periods as distinct companions.

BH-002 and BH-006 had radial velocity support, passed verification and had no orbit in the DR3 search, cached DR4 tables or cached SB9 checks. SIMBAD lists BH-002 as TYC 8176-619-1. The exact DR3 identifier search returned no SIMBAD entry for BH-006. Their fitted eccentricities of 0.936 and 0.978 make independent radial velocities near periastron especially useful. Neither search establishes novelty.

## Pending targets

Of 44 targets, eight had a DR3 orbit and 16 more had a DR3 acceleration or velocity trend. These prior detections matter when evaluating new fits.

- HD 297613 (5406412133949551744) has a DR3 acceleration and a linear velocity trend. HD 97072 (3531960553367496832) has a DR3 acceleration. Both merit a search for a full orbit.
- HD 107022 (6143989925688152320) has a DR3 acceleration. SIMBAD lists a spectroscopic binary.
- [p Eri A](https://simbad.harvard.edu/simbad/sim-id?Ident=Gaia+DR3+4911306239828325632) and [p Eri B](https://simbad.harvard.edu/simbad/sim-id?Ident=Gaia+DR3+4911306239828325760) are components of WDS J01398-5612. Model the known pair before assigning a signal to a planet.

## Evidence and limits

[DR3 results](dr3_nss.csv) include a replay URL and UTC time for each query. Each query searched the 17 tables in [VizieR I/357](https://vizier.cfa.harvard.edu/viz-bin/VizieR?-source=I/357) within five arcseconds of the cached DR4 coordinates. A source can have several rows. Every match had the same numerical identifier and lay within 0.39 arcseconds. An empty table field means no match. An empty period can also mean an acceleration or trend.

[SIMBAD results](dr3_simbad.csv) use exact DR3 aliases with the same numeric identifiers as the DR4 targets. The [SIMBAD TAP](https://simbad.harvard.edu/simbad/sim-tap) query joined ident.oidref to basic.oid and selected ident.id, main_id, otype, ra and dec. A blank entry means no exact alias match. Source identifiers can change between releases. Proper motion can move a source outside a fixed search radius. A missing match or generic stellar type cannot exclude an earlier detection.

## Follow-up on seven fits from the starting queue

The local periods below are rounded screening estimates. The [DR3 search](dr3_nss.csv) and [SIMBAD aliases](dr3_simbad.csv) use the original pending labels. These seven targets are part of the 44 pending targets above.

| Gaia source ID | Local period in days | Prior evidence |
| --- | ---: | --- |
| 4806196806567227008 | 2665.884 | No DR3 non-single star match or exact SIMBAD alias. The field has one DR3 source within 10 arcseconds. |
| 1409536042377187072 | 2051.820 | TYC 3507-2088-1 has a DR3 seven-parameter acceleration solution without a period. |
| 1741667001544338176 | 93.385 | TYC 1124-824-1 has a DR3 nine-parameter acceleration solution without a period. A search for its numeric identifier and Tycho alias found no published period. |
| 4003416983143535104 | 631.587 | HD 106398 has a DR3 joint orbit of 637.719 days. |
| 106051542927008128 | 2006.598 | The [Gaia DR4 exoplanet candidate catalog, page 19](https://exoplanetarchive.ipac.caltech.edu/docs/DR4-DPACP-292-The_Exoplanet_Candidate_Catalogue.pdf#page=19) already reports a candidate near 1850 days around 20 Ari. |
| 4520630207806279168 | 137.312 | HD 177597 has a DR3 joint orbit of 137.248 days. |
| 2106590508461039232 | 303.190 | ROTSE1 J185620.49+440136.0 has a DR3 astrometric orbit of 314.934 days and a spectroscopic solution of 0.530599 days. |

[Additional archive checks](candidate_archives.csv) cover only 4806196806567227008, 1409536042377187072 and 4003416983143535104. The 10-arcsecond searches returned no rows in SB9, the Washington Double Star Catalog, the TESS eclipsing binary catalog or the ASAS-SN variable catalog. The Gaia DR3 eclipsing binary catalog returned one neighbor of TYC 3507-2088-1. Source 1409536046673303552 lies 7.291 arcseconds away and is 6.64 magnitudes fainter in G. The three targets have matching numeric identifiers in the DR3 source catalog.

A similar period warrants comparison with the published orbit. A missing period warrants follow-up. Neither result alone establishes a new companion.
