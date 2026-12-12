# Prior orbits and follow-up targets on 12 December 2026

## The 27 pending sources

[Prior records](prior.csv) cover all 27 pending sources from the [11 December queue](../../screening-2026-12-11.csv). We reused the [11 December DR3 search](../../audit/dr3_nss.csv) and queried ESA DR4 and SIMBAD on 12 December. The DR3 search used a five-arcsecond radius. The SIMBAD columns use exact DR3 aliases with the same digits as the DR4 identifier. Read identifiers as text.

**Nineteen sources have a published period field.** DR4 supplies 16 and DR3 supplies five, with two in both releases. Periods can be poorly constrained. For example, DR4 reports 50,000 ± 10 billion days for 3031004913818857088. The data do not establish a period for that source.

Nine of the ten sources previously listed with only an acceleration have a model in `gaiadr4.nss_multiple_orbits`. The tenth, 5659933466314188800, has a resolved companion, 5659933470611549568. Other prior evidence includes the following.

- 1524467653527815040 is Gaia-ASOI-07848. Its published alternative model has a period of 1,931 ± 309 days. The exoplanet catalog lists a candidate.
- 2060523518197844608 is HIP 99770, a [known companion host](https://exoplanetarchive.ipac.caltech.edu/cgi-bin/DisplayOverview/nph-DisplayOverview?objname=HIP-99770). DR4 also lists a supplementary acceleration.
- 1550299304833675392 is [DE CVn](https://academic.oup.com/mnras/article/407/4/2362/1000308), a known eclipsing binary with a 0.3641-day period.
- 5329230403402931968 lies 1.43 arcseconds from ASAS-SN J083940.10-475637.9, a Mira variable with a 489.38-day period. Check for pulsation before interpreting a signal as orbital.
- SCR J0739-4311 (5535349835294168320) has a robust velocity range of 163.20 km/s. DR4 `all_source_rvs` reports 32 velocity transits, six deblended, `rv_assumed_sb2=false` and `fraction_double_lined=0`. These summaries cannot determine an orbit or rule out a blend. The nearest other DR3 source lies 4.747 arcseconds from the DR4 position.

## Six additional targets

[The shortlist](shortlist.csv) contains Gaia catalog measurements only. No orbit fit or discovery claim follows from selection. We excluded all 128 starting sources and the benchmark IDs. The two successful source ID ranges were 3.2–3.4 and 3.6–3.9 times 10¹⁸. The queries required RUWE above 1.6, radial velocity goodness of fit above 15, at least ten velocity transits, parallax above 2 mas and G below 11.5. The [query log](queries.csv) includes the image quality and observation cuts. A wider query timed out. The smaller ranges returned 13 rows. Eight survived the first 14 DR4 table checks. SIMBAD flagged one spectroscopic binary and DR3 listed another source in its non-single star catalog. The six remaining targets also had no DR4 planetary transit or eclipsing binary entries.

[Ten-arcsecond searches](cones.csv) cover these six and four queue targets. Columns count VizieR rows from DR3, SB9, WDS, TESS eclipsing binaries, ASAS-SN variables and DR3 eclipsing binaries. The six have no hits in the last five catalogs. Two targets have likely DR3 counterparts with different identifiers. For 3617849350846224128 the closest DR3 source is 3617849350846037376 (BD-08 3588, 0.037 arcseconds). For 1633442965379777920 the closest is 1633442965378058880 (TYC 4212-444-1, 0.035 arcseconds). Neither alternate ID returned a DR3 non-single star record. A blank match distance means the exact identifier was absent. The different-ID distance may refer to the target itself.

## Scope of the DR4 checks

The [ESA archive](https://gea.esac.esa.int/archive/) tables below use the `gaiadr4` schema. We matched `source_id` and checked `source_id_secondary` in both resolved-pair tables.

| Tables | Evidence |
| --- | --- |
| `nss_two_body_orbit`, `nss_two_body_orbit_supp`, `nss_multiple_orbits`, `nss_multiple_orbits_supp` | Two-body and multiple-system models. The prior file preserves the orbital row's solution type, period and error in days, and raw flags. Multiple-system models need not have two measured periods. |
| `nss_acceleration_astro`, `nss_acceleration_astro_supp`, `nss_non_linear_spectro`, `nss_vim_fl` | Acceleration, velocity trends or variability-induced motion. A match alone gives no orbital period. |
| `nss_resolved_pair`, `nss_resolved_pair_supp`, `nss_multiplicity` | Resolved companions or related sources. |
| `rvs_two_body_orbit`, `bh_two_body_orbit`, `gaia_exoplanet_candidates` | Additional velocity orbits, black hole records and planetary candidate IDs. |
| `vari_planetary_transit`, `vari_eclipsing_binary` | Photometric variability checks. We did not convert frequencies into orbital periods. |

The supplementary tables contain solutions omitted from the main tables. For the two previous leads 4806196806567227008 and 1741667001544338176, the 11 checks beyond the five in the [prior report](../../screening-2026-12-11/README.md) returned no rows. As a control, 20 Ari returned Gaia-ASOI-07728 and a supplementary two-body period of 1,848.72 ± 159.12 days.

The query log records UTC, URLs, HTTP status and errors. A failed query gives no evidence of absence. The alias and literature checks were selective. A missing record cannot establish novelty.
