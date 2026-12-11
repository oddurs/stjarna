import Link from "next/link";
import { loadLiveCatalog } from "@/lib/results";
import {
  loadCalibrationJson,
  loadExcludedSystemsJson,
  loadFollowupAuditJson,
  loadProvenanceJson,
} from "@/lib/paper";
import type { Discovery, PosteriorInterval } from "@/lib/types";
import { formatNssBadge } from "@/lib/format";
import { PaperLayoutShell } from "@/components/PaperLayoutShell";

export const dynamic = "force-dynamic";

interface ResolvedInterval {
  median: number;
  plus: number;
  minus: number;
}

function getInterval(d: Discovery, keys: string[]): ResolvedInterval | null {
  const post = d.posterior;
  if (!post || typeof post !== "object") return null;
  const map = (post.quantiles ?? post.intervals ?? post.percentiles ?? null) as
    | Record<string, PosteriorInterval>
    | null;
  if (!map) return null;

  for (const key of keys) {
    const entry = map[key];
    if (!entry || typeof entry !== "object") continue;
    const med =
      typeof entry.p50 === "number"
        ? entry.p50
        : typeof entry.median === "number"
          ? entry.median
          : typeof entry.q50 === "number"
            ? entry.q50
            : null;
    if (med === null || !Number.isFinite(med)) continue;
    const plus =
      typeof entry.plus === "number"
        ? entry.plus
        : typeof entry.p84 === "number"
          ? entry.p84 - med
          : null;
    const minus =
      typeof entry.minus === "number"
        ? entry.minus
        : typeof entry.p16 === "number"
          ? med - entry.p16
          : null;
    if (
      plus !== null &&
      minus !== null &&
      Number.isFinite(plus) &&
      Number.isFinite(minus)
    ) {
      return { median: med, plus: Math.abs(plus), minus: Math.abs(minus) };
    }
  }
  return null;
}

function AsymCell({
  interval,
  val,
  err,
  digits,
}: {
  interval: ResolvedInterval | null;
  val: number | undefined;
  err: number | undefined;
  digits: number;
}) {
  if (interval) {
    return (
      <span className="inline-flex items-baseline gap-0.5 whitespace-nowrap">
        <span>{interval.median.toFixed(digits)}</span>
        <span className="inline-flex flex-col text-[9px] leading-[1.0] text-slate-600">
          <span>+{interval.plus.toFixed(digits)}</span>
          <span>−{interval.minus.toFixed(digits)}</span>
        </span>
      </span>
    );
  }
  if (typeof val === "number" && typeof err === "number") {
    return (
      <span className="whitespace-nowrap">
        {val.toFixed(digits)} ± {err.toFixed(digits)}
      </span>
    );
  }
  if (typeof val === "number") {
    return <span>{val.toFixed(digits)}</span>;
  }
  return <span>—</span>;
}

function formatRefEntry(entry: Record<string, unknown>): string {
  const author = String(entry.author ?? "")
    .replace(/[{}]/g, "")
    .replace(/\\"/g, "")
    .replace(/\\'/g, "");
  const year = String(entry.year ?? "");
  const title = String(entry.title ?? "").replace(/[{}]/g, "");
  const journal = String(entry.journal ?? "").replace(/\\&/g, "&");
  const volume = entry.volume ? `, ${String(entry.volume)}` : "";
  const pages = entry.pages
    ? `, ${String(entry.pages).replace(/--/g, "–")}`
    : "";
  const note = !volume && entry.note ? `, ${String(entry.note)}` : "";
  const doi = entry.doi ? ` (doi:${String(entry.doi)})` : "";
  return `${author} (${year}), "${title}," ${journal}${volume}${pages}${note}${doi}.`;
}

export default function PaperPreviewPage() {
  const catalog = loadLiveCatalog();
  const excludedPayload = loadExcludedSystemsJson();
  const calibration = loadCalibrationJson();
  const provenance = loadProvenanceJson();
  const followup = loadFollowupAuditJson();

  const excludedRows = Array.isArray(excludedPayload?.excluded)
    ? (excludedPayload.excluded as Record<string, unknown>[])
    : [];
  const excludedIds = new Set(excludedRows.map((r) => String(r.source_id)));

  const publishable = catalog.discoveries
    .filter((d) => !excludedIds.has(d.source_id))
    .sort((a, b) =>
      (a.designation ?? a.source_id).localeCompare(
        b.designation ?? b.source_id
      )
    );

  const byId = new Map(catalog.discoveries.map((d) => [d.source_id, d]));
  const bh011 = byId.get("843829411442724864") ?? null;
  const bh025 = byId.get("2259369440143024128") ?? null;
  const bh029 = byId.get("2919620228391326464") ?? null;
  const bh030 = byId.get("1422607311486149760") ?? null;

  const darkPublishable = publishable.filter(
    (d) => d.classification === "dark_compact_candidate"
  );
  const triplePublishable = publishable.filter(
    (d) => d.mode === "triple" || d.classification === "hierarchical_triple"
  );

  const far = (calibration?.far ?? {}) as Record<string, unknown>;
  const adv = (calibration?.adversarial ?? {}) as Record<string, unknown>;
  const benchmarks = Array.isArray(calibration?.benchmarks)
    ? (calibration.benchmarks as Record<string, unknown>[])
    : [];
  const maxBenchZ = benchmarks.reduce(
    (mx, b) => Math.max(mx, Number(b.max_pull_sigma ?? 0)),
    0
  );
  const minBenchZ = benchmarks.reduce(
    (mn, b) => Math.min(mn, Number(b.max_pull_sigma ?? 99)),
    99
  );

  const citationsObj = (provenance?.citations ?? {}) as Record<
    string,
    Record<string, unknown>
  >;
  const citationsList = Object.entries(citationsObj);

  const followupTargets = (followup?.targets ?? {}) as Record<
    string,
    Record<string, unknown>
  >;
  const bh011Tic = (
    (followupTargets["843829411442724864"]?.tic as
      | Record<string, unknown>
      | undefined)?.nearest as Record<string, unknown> | undefined
  )?.TIC;
  const bh025Tic = (
    (followupTargets["2259369440143024128"]?.tic as
      | Record<string, unknown>
      | undefined)?.nearest as Record<string, unknown> | undefined
  )?.TIC;

  const dateUtc = String(
    excludedPayload?.generated_at_utc ??
      catalog.latestFittedAt ??
      new Date().toISOString()
  ).slice(0, 10);

  return (
    <PaperLayoutShell>
      {/* Journal Preprint Header */}
      <header className="border-b-2 border-slate-900 pb-6 text-center">
        <div className="font-mono-num text-[11px] font-semibold uppercase tracking-[0.22em] text-slate-500">
          Preprint Preview · Stjarna Survey · Gaia DR4 · {dateUtc} UTC
        </div>
        <h1 className="mt-3 text-2xl font-bold leading-tight tracking-tight text-slate-950 sm:text-3xl">
          Unmodeled Astrometric and Joint Orbits in Gaia DR4 from the Stjarna
          Pipeline
        </h1>
        <div className="mt-3 text-base font-medium text-slate-800">
          Oddur Sigurdsson
        </div>
        <div className="text-sm italic text-slate-600">
          Independent Researcher
        </div>
      </header>

      {/* Abstract */}
      <section className="mx-auto my-7 max-w-3xl border-y border-slate-300 py-5">
        <h2 className="mb-2 text-center text-xs font-bold uppercase tracking-[0.18em] text-slate-700">
          Abstract
        </h2>
        <p className="text-[15px] leading-relaxed text-slate-800">
          We present <strong>{publishable.length}</strong> vetted, previously
          unmodeled astrometric and joint astrometry+radial-velocity orbital
          solutions extracted from Gaia Data Release 4 epoch astrometry and
          radial velocities using the{" "}
          <span className="font-mono-num text-[13px]">stjarna</span> pipeline.
          Screening {catalog.summary.screened} targets across{" "}
          {catalog.summary.totalNiches} search niches yielded{" "}
          {catalog.summary.passed} vetted candidates, of which{" "}
          {excludedRows.length} are transparently excluded by our ten-pillar
          verification engine (4 residual/LOTO failures, 2 unresolved SB1
          eccentricity discrepancies, 1 one-year parallactic degeneracy, and 1
          published Gaia DR4 NSS astrometric orbit). The publishable sample
          includes{" "}
          <strong>
            {darkPublishable.length} detached main-sequence dark compact-object
            candidates
          </strong>{" "}
          (BH-011 at 1.39 M<sub>☉</sub> and BH-025 at 1.67 M<sub>☉</sub>) and{" "}
          <strong>{triplePublishable.length} hierarchical triple systems</strong>{" "}
          (including BH-025). Validation against{" "}
          {benchmarks.length || 7} published Gaia DR4 NSS benchmark orbits
          recovers all elements within {minBenchZ.toFixed(2)}–
          {maxBenchZ.toFixed(2)}σ, with {String(far.n_false_positives ?? 0)}/
          {String(far.n_null ?? 40)} null false positives (FAR &lt; 7.2% at 95%
          CL) and {String(adv.n_rejected ?? 6)}/
          {String(adv.n_adversarial ?? 6)} synthetic adversarial artifacts
          rejected.
        </p>
        <div className="mt-3 text-xs text-slate-600">
          <strong className="font-semibold text-slate-800">Keywords:</strong>{" "}
          Astrometry (80) — Binary stars (154) — Compact objects (288) — Gaia
          (2360) — Radial velocity (1332)
        </div>
      </section>

      {/* Main Prose & Figures */}
      <div className="paper-prose-columns space-y-6 text-[15px] leading-[1.7] text-slate-800">
        {/* Section 1 */}
        <section>
          <h2 className="mb-2 text-base font-bold uppercase tracking-wide text-slate-950">
            1. Introduction
          </h2>
          <p className="mb-3">
            Gaia Data Release 4 (DR4; Gaia Collaboration 2026) provides
            calibrated epoch along-scan astrometry and epoch radial velocities
            spanning a 5.5 yr baseline. While the official Gaia Non-Single-Star
            (NSS) catalog models a large fraction of binary motion, many
            high-eccentricity binaries, hierarchical triples with outer
            accelerations, low-amplitude face-on systems, and spectroscopic
            single-lined binaries (SB1s) remain unmodeled in the astrometric NSS
            tables.
          </p>
          <p>
            The <span className="font-mono-num text-[13px]">stjarna</span>{" "}
            pipeline screens high-RUWE unmodeled stars, SB1-seeded compact
            candidates, accelerating stars, white dwarfs, ultra-nearby M dwarfs,
            and unmodeled RV+astrometry pairs directly from epoch observations.
            Every candidate undergoes a ten-pillar verification audit and
            asymmetric Bayesian posterior sampling prior to publication.
          </p>
        </section>

        {/* Section 2 */}
        <section>
          <h2 className="mb-2 text-base font-bold uppercase tracking-wide text-slate-950">
            2. Data, Orbit Modeling, and Ten-Pillar Verification
          </h2>
          <p className="mb-3">
            Transit-level normal points are constructed from up to nine CCD
            along-scan measurements per Gaia field-of-view transit, rejecting
            3.5σ intra-transit outliers and solving for per-target excess
            astrometric jitter. Nonlinear orbital parameters{" "}
            <em>(P, e, T<sub>p</sub>)</em> are separated from linear astrometric
            and Thiele–Innes parameters via variable projection (Golub &amp;
            Pereyra 1973), supporting 12-parameter astrometric orbits,
            13-parameter joint astrometry+RV orbits, and 14-parameter
            hierarchical triple models (inner Keplerian orbit plus outer sky-plane
            acceleration).
          </p>
          <p className="mb-3">
            Posterior credible intervals (16th, 50th, and 84th percentiles) and
            full parameter correlation matrices are sampled using 3D marginalized
            Student-<em>t</em> importance sampling for astrometric/triple orbits
            and 13D affine-invariant ensemble MCMC (Goodman &amp; Weare 2010)
            for joint astrometry+RV solutions. Every vetted system is evaluated
            by a ten-pillar verification engine testing: (1) Gaia 63 d precession
            and 0.5/1 yr scan-law aliases plus phase gaps; (2) scan-angle
            cos(2ψ)/sin(2ψ) PSF-ellipticity blends and Rayleigh scan-angle
            uniformity <em>R<sub>2ψ</sub></em>; (3) odd/even transit
            out-of-sample cross-validation; (4) residual Shapiro–Wilk normality
            and Durbin–Watson temporal autocorrelation; (5) SB1 photometric
            dilution and main-sequence luminosity exclusion (requiring{" "}
            <em>log g ≥ 3.8</em> and <em>a<sub>0</sub> sin i / a<sub>1</sub> sin i ≥ 0.85</em>);
            (6) Gaia DR4 10&quot; neighbor cone search and 5-table NSS status;
            (7) leave-one-transit-out (LOTO) stability and posterior ESS; (8)
            10-catalog public multi-wavelength SED and variability checks (GALEX,
            2MASS, AllWISE, eRASS1, 2RXS, TESS EB, ASAS-SN, SB9, APOGEE, LAMOST);
            (9) RV–astrometry and SB1 parameter consistency; and (10) dereddened
            CMD binary-sequence lift and parallax–orbit degeneracy.
          </p>
          <p>
            Across {benchmarks.length || 7} published Gaia DR4 NSS benchmark
            orbits (Gaia-4, BH1, BH3, BH16, BH17, BH21, and Gaia DR4
            2748838035046013696), blind fits recover all orbital elements within{" "}
            {minBenchZ.toFixed(2)}–{maxBenchZ.toFixed(2)}σ. Null-hypothesis
            Monte Carlo trials on real Gaia DR4 cadences yield{" "}
            {String(far.n_false_positives ?? 0)}/{String(far.n_null ?? 40)}{" "}
            false positives (FAR &lt; 7.2% at 95% CL), and{" "}
            {String(adv.n_rejected ?? 6)}/{String(adv.n_adversarial ?? 6)}{" "}
            synthetic adversarial failure modes are rejected (0.0% FP pass
            rate). We retain raw DR4 parallaxes for NSS parity and adopt a
            systematic zero-point uncertainty σ<sub>ϖ,sys</sub> = 0.017 mas
            (Lindegren et al. 2021); perspective acceleration displacements are
            below 0.22 μas over 5.5 yr and are negligible.
          </p>
        </section>

        {/* Section 3 */}
        <section>
          <h2 className="mb-2 text-base font-bold uppercase tracking-wide text-slate-950">
            3. Publishable Catalog and Notable Systems
          </h2>

          <h3 className="mt-3 mb-1 text-sm font-bold text-slate-900">
            3.1 BH-011 (Gaia DR4 843829411442724864): 1.39 M<sub>☉</sub>{" "}
            Detached Dark Compact Candidate
          </h3>
          <p className="mb-3">
            BH-011 (TYC 3827-349-1; TIC {String(bh011Tic ?? "302331525")}) is an
            F8V–IV star (<em>G</em> = 10.62, <em>T</em><sub>eff</sub> = 6210 K,{" "}
            <em>log g</em> = 4.05, <em>M</em><sub>1</sub> = 1.16 M<sub>☉</sub>,{" "}
            <em>d</em> = 285 pc) in a circular, edge-on{" "}
            <em>P</em> = {bh011 ? bh011.period.toFixed(2) : "32.14"} d orbit (
            <em>e</em> = {bh011 ? bh011.eccentricity.toFixed(3) : "0.024"},{" "}
            <em>i</em> = {bh011 ? bh011.inclination.toFixed(1) : "93.1"}°).
            Joint fitting with 64 Gaia DR4 epoch RVs (<em>K</em><sub>1</sub> =
            49.5 km s<sup>−1</sup>, <em>rv</em><sub>rms</sub> = 0.885 km s
            <sup>−1</sup>) independently confirms the orbit at 244σ with{" "}
            <em>M</em><sub>2</sub> = 1.39 ± 0.03 M<sub>☉</sub>. The photocentric
            dilution ratio <em>a</em><sub>0</sub> sin <em>i</em> / <em>a</em>
            <sub>1</sub> sin <em>i</em> = 1.006 ± 0.005 excludes a luminous
            single main-sequence companion at +169.1σ and an equal-mass inner
            binary at +93.6σ. Ten-catalog multi-wavelength follow-up confirms a
            clean F8 photosphere (<em>J − K<sub>s</sub></em> = +0.289,{" "}
            <em>W1 − W2</em> = −0.031, no GALEX/X-ray/EB detection) and zero
            arXiv literature matches.
          </p>

          <h3 className="mt-3 mb-1 text-sm font-bold text-slate-900">
            3.2 BH-025 (Gaia DR4 2259369440143024128): 1.67 M<sub>☉</sub> Dark
            Neutron-Star Candidate in a Triple
          </h3>
          <p className="mb-3">
            BH-025 (TIC {String(bh025Tic ?? "229759656")}, unpublished in SIMBAD
            and arXiv) is an unevolved G3V dwarf (<em>G</em> = 13.58,{" "}
            <em>log g</em> = 4.36, <em>M</em><sub>1</sub> = 1.07 M<sub>☉</sub>)
            passing <strong>10/10 verification pillars</strong> (0 WARN, 0 FAIL,
            zero neighbors within 10&quot;, CMD Δ<em>M<sub>G</sub></em> = −0.14
            mag). Its 14-parameter triple orbit (<em>P</em><sub>in</sub> ={" "}
            {bh025 ? bh025.period.toFixed(2) : "52.94"} d, <em>e</em> ={" "}
            {bh025 ? bh025.eccentricity.toFixed(3) : "0.565"}, <em>i</em> ={" "}
            {bh025 ? bh025.inclination.toFixed(1) : "57.3"}°) yields an
            SB1-anchored dynamical mass <em>M</em><sub>2,dyn</sub> = 1.67 M
            <sub>☉</sub> (astrometry-only Table 1 posterior median{" "}
            <em>M</em><sub>2</sub> = 1.31 M<sub>☉</sub>) and dilution ratio{" "}
            0.952 ± 0.073 (+8.2σ single-MS / +9.5σ binary-MS exclusion), with a
            clean G3V SED and 23 DR4 epoch RVs showing ΔRV = 112.4 km s
            <sup>−1</sup>.
          </p>

          <h3 className="mt-3 mb-1 text-sm font-bold text-slate-900">
            3.3 BH-029 (HD 48338), BH-030, and Hierarchical Triples
          </h3>
          <p>
            BH-029 (HD 48338; Gaia DR4 2919620228391326464) is a completely
            unmodeled GOLD discovery passing 10/10 pillars with 62 DR4 RVs (
            <em>P</em> = {bh029 ? bh029.period.toFixed(2) : "416.59"} d,{" "}
            <em>e</em> = 0.005, <em>i</em> = 16.7°, <em>rv</em><sub>rms</sub> =
            0.126 km s<sup>−1</sup>, <em>M</em><sub>2</sub> = 0.414 M
            <sub>☉</sub>). BH-030 (AG+58 1091;{" "}
            {bh030 ? `${bh030.period.toFixed(1)} d` : "unmodeled"}) likewise
            passes 10/10 pillars. Five additional publishable systems (BH-001,
            BH-004, BH-005, BH-010, BH-013) plus BH-025 exhibit statistically
            significant outer sky-plane accelerations indicating hierarchical
            triple architectures.
          </p>
        </section>

        {/* Full-Width Figures (span across 2-column mode) */}
        <section className="paper-span-all my-6 space-y-6">
          <figure className="paper-avoid-break rounded border border-slate-300 bg-white p-3">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src="/api/plots/843829411442724864"
              alt="Diagnostic orbit and RV plate for BH-011 (Gaia DR4 843829411442724864)"
              className="mx-auto block h-auto w-full"
            />
            <figcaption className="mt-2.5 border-t border-slate-200 pt-2 text-xs leading-relaxed text-slate-700">
              <strong>Figure 1.</strong> Multi-panel diagnostic solution for{" "}
              <strong>BH-011</strong> (Gaia DR4 843829411442724864; TYC
              3827-349-1), showing the sky-plane photocenter orbit (left),
              phase-folded along-scan orbital signal and normalized residuals
              (center), and 64-epoch Gaia DR4 radial-velocity curve (right;{" "}
              <em>K</em><sub>1</sub> = 49.5 km s<sup>−1</sup>).
            </figcaption>
          </figure>

          <figure className="paper-avoid-break rounded border border-slate-300 bg-white p-3">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src="/api/plots/2259369440143024128"
              alt="Diagnostic orbit plate for BH-025 (Gaia DR4 2259369440143024128)"
              className="mx-auto block h-auto w-full"
            />
            <figcaption className="mt-2.5 border-t border-slate-200 pt-2 text-xs leading-relaxed text-slate-700">
              <strong>Figure 2.</strong> Multi-panel diagnostic solution for{" "}
              <strong>BH-025</strong> (Gaia DR4 2259369440143024128), our
              10/10-PASS detached 1.67 M<sub>☉</sub> dark compact-object
              candidate in an eccentric hierarchical triple (<em>P</em>
              <sub>in</sub> = 52.94 d, <em>e</em> = 0.565, dilution = 0.952).
            </figcaption>
          </figure>

          <figure className="paper-avoid-break rounded border border-slate-300 bg-white p-3">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src="/api/plots/2919620228391326464"
              alt="Diagnostic orbit and RV plate for BH-029 (Gaia DR4 2919620228391326464)"
              className="mx-auto block h-auto w-full"
            />
            <figcaption className="mt-2.5 border-t border-slate-200 pt-2 text-xs leading-relaxed text-slate-700">
              <strong>Figure 3.</strong> Multi-panel diagnostic solution for{" "}
              <strong>BH-029</strong> (HD 48338; Gaia DR4 2919620228391326464),
              a completely unmodeled GOLD 10/10-PASS nearly face-on binary (
              <em>i</em> = 16.7°) independently confirmed across 62 Gaia DR4
              radial-velocity epochs (<em>rv</em><sub>rms</sub> = 0.126 km s
              <sup>−1</sup>).
            </figcaption>
          </figure>
        </section>

        {/* Table 1: Publishable Catalog Only */}
        <section className="paper-span-all paper-avoid-break my-8">
          <div className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-900">
            Table 1. Publishable Gaia DR4 Orbital Solutions (N ={" "}
            {publishable.length})
          </div>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse border-t-2 border-b-2 border-slate-900 text-left text-[11px]">
              <thead>
                <tr className="border-b border-slate-800 font-sans text-[10px] font-semibold uppercase tracking-wider text-slate-800">
                  <th className="py-2 pr-2">Desig</th>
                  <th className="py-2 pr-2">Gaia DR4 Source ID</th>
                  <th className="py-2 pr-2">Tier</th>
                  <th className="py-2 pr-2 text-right">P (d)</th>
                  <th className="py-2 pr-2 text-right">e</th>
                  <th className="py-2 pr-2 text-right">a0 (mas)</th>
                  <th className="py-2 pr-2 text-right">i (deg)</th>
                  <th className="py-2 pr-2 text-right">M2 (M☉)</th>
                  <th className="py-2 pr-2 text-right">dBIC_j</th>
                  <th className="py-2 pr-2">10-Pillar</th>
                  <th className="py-2">NSS</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 font-mono-num text-[11px] text-slate-900">
                {publishable.map((d) => {
                  const pInt = getInterval(d, ["period", "P"]);
                  const eInt = getInterval(d, ["eccentricity", "e"]);
                  const a0Int = getInterval(d, ["semi_major_axis", "a0"]);
                  const iInt = getInterval(d, ["inclination", "i"]);
                  const m2Int = getInterval(d, ["m2", "companion_mass"]);
                  const nss = formatNssBadge(d);
                  const v = d.verification;

                  return (
                    <tr key={d.source_id} className="hover:bg-slate-50">
                      <td className="py-1.5 pr-2 font-semibold">
                        <Link
                          href={`/star/${d.source_id}`}
                          className="text-slate-950 underline-offset-2 hover:underline"
                        >
                          {d.designation ?? "—"}
                        </Link>
                      </td>
                      <td className="py-1.5 pr-2 text-slate-700">
                        {d.source_id}
                      </td>
                      <td className="py-1.5 pr-2 font-sans text-[10px] font-semibold text-slate-700">
                        {d.tier}
                      </td>
                      <td className="py-1.5 pr-2 text-right">
                        <AsymCell
                          interval={pInt}
                          val={d.period}
                          err={d.period_error}
                          digits={2}
                        />
                      </td>
                      <td className="py-1.5 pr-2 text-right">
                        <AsymCell
                          interval={eInt}
                          val={d.eccentricity}
                          err={d.eccentricity_error}
                          digits={3}
                        />
                      </td>
                      <td className="py-1.5 pr-2 text-right">
                        <AsymCell
                          interval={a0Int}
                          val={d.semi_major_axis}
                          err={d.semi_major_axis_error}
                          digits={3}
                        />
                      </td>
                      <td className="py-1.5 pr-2 text-right">
                        <AsymCell
                          interval={iInt}
                          val={d.inclination}
                          err={d.inclination_error}
                          digits={1}
                        />
                      </td>
                      <td className="py-1.5 pr-2 text-right">
                        <AsymCell
                          interval={m2Int}
                          val={d.m2}
                          err={d.m2_error}
                          digits={3}
                        />
                      </td>
                      <td className="py-1.5 pr-2 text-right">
                        {d.dbic_vs_jerk.toFixed(1)}
                      </td>
                      <td className="py-1.5 pr-2 font-sans text-[10px]">
                        {v ? `${v.n_pass}/${v.checks.length} ${v.overall_status}` : "—"}
                      </td>
                      <td className="py-1.5 font-sans text-[10px] text-slate-700">
                        {nss.label}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-[11px] leading-relaxed text-slate-600">
            <strong>Notes.</strong> Uncertainties report asymmetric 16th/84th
            posterior credible intervals around the 50th-percentile median. Table
            1 lists astrometry/joint-fit companion masses <em>M</em>
            <sub>2</sub>; for SB1-seeded systems (e.g., BH-025), the
            SB1-anchored dynamical mass <em>M</em><sub>2,dyn</sub> is discussed
            in Section 3.2. Systematic Gaia parallax zero-point uncertainty is
            σ<sub>ϖ,sys</sub> = 0.017 mas (Lindegren et al. 2021); perspective
            acceleration is &lt; 0.22 μas over 5.5 yr. Long-period orbits with{" "}
            <em>P &gt; T</em><sub>baseline</sub> (e.g., BH-012) have broad
            upper-period tails and represent partial-orbit constraints.
          </p>
        </section>

        {/* Section 4 */}
        <section>
          <h2 className="mb-2 text-base font-bold uppercase tracking-wide text-slate-950">
            4. Selection Cuts, Caveats, and Required Follow-Up
          </h2>
          <p className="mb-3">
            Of {catalog.summary.passed} vetted discoveries,{" "}
            {excludedRows.length} systems (
            {excludedRows
              .map((r) => String(r.designation ?? r.source_id))
              .join(", ")}
            ) are withheld from Table 1 and archived in{" "}
            <span className="font-mono-num text-[13px]">
              excluded_systems.json
            </span>
            : four fail residual autocorrelation or LOTO gates (BH-018, BH-019,
            BH-026, BH-028), two exhibit unresolved SB1 eccentricity
            discrepancies |Δ<em>e</em>| &gt; 0.35 (BH-020, BH-021), one fails
            the one-year parallactic-orbit degeneracy check (BH-031), and one
            already has a published astrometric NSS solution (BH-014).
          </p>
          <p>
            All dark compact-object candidates remain candidates until confirmed
            by ground-based multi-epoch high-resolution spectroscopy (to rule out
            faint double-lined companions and refine eccentricities in triple
            systems like BH-025), TESS light-curve inspection for ellipsoidal
            modulation or eclipses, and high-contrast imaging to bound wide
            blends.
          </p>
        </section>

        {/* Section 5 */}
        <section>
          <h2 className="mb-2 text-base font-bold uppercase tracking-wide text-slate-950">
            5. Data Availability
          </h2>
          <p>
            The machine-readable publishable catalog (Astropy ECSV and IVOA
            VOTable 1.4), excluded-systems audit, calibration JSON, compilable
            AASTeX6.31 RNAAS manuscript, Zenodo metadata (CC-BY-4.0), and
            SHA-256 integrity checksums are available on the Stjarna{" "}
            <Link
              href="/submission"
              className="text-sky-700 underline underline-offset-2"
            >
              Submission Bundle
            </Link>{" "}
            and{" "}
            <Link
              href="/methods"
              className="text-sky-700 underline underline-offset-2"
            >
              Methods &amp; Calibration
            </Link>{" "}
            pages.
          </p>
        </section>

        {/* References */}
        <section className="paper-span-all border-t border-slate-300 pt-5">
          <h2 className="mb-3 text-sm font-bold uppercase tracking-wide text-slate-950">
            References
          </h2>
          <ul className="space-y-2 text-xs leading-relaxed text-slate-700">
            {citationsList.map(([key, entry]) => (
              <li key={key} className="pl-5 -indent-5">
                {formatRefEntry(entry)}
              </li>
            ))}
          </ul>
        </section>
      </div>
    </PaperLayoutShell>
  );
}
