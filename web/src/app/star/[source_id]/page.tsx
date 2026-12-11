import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { getLiveDiscoveryById } from "@/lib/results";
import type {
  Discovery,
  DiscoveryTier,
  PosteriorInterval,
} from "@/lib/types";
import {
  extractSb1Diagnostics,
  fmtAliasDbic,
  fmtMass,
  fmtMassFunction,
  fmtNum,
  fmtValErr,
  formatClassification,
  formatMode,
  formatNssBadge,
  formatSimbadBadge,
  getClassificationBadgeClass,
  getSimbadUrl,
} from "@/lib/format";
import { CorrelationHeatmap } from "@/components/CorrelationHeatmap";
import { StarCitationTools } from "@/components/StarCitationTools";
import { StarNameEditor } from "@/components/StarNameEditor";
import { VerificationScorecard } from "@/components/VerificationScorecard";

export const dynamic = "force-dynamic";

const TIER_STYLES: Record<DiscoveryTier, string> = {
  GOLD: "border-amber-400/40 bg-amber-500/15 text-amber-200",
  VERIFIED: "border-sky-400/40 bg-sky-500/15 text-sky-200",
  PROVISIONAL: "border-violet-400/40 bg-violet-500/15 text-violet-200",
};

interface ResolvedInterval {
  median: number;
  plus: number;
  minus: number;
}

function getPosteriorInterval(
  d: Discovery,
  keys: string[]
): ResolvedInterval | null {
  const post = d.posterior;
  if (!post || typeof post !== "object") return null;
  const map = (post.quantiles ?? post.intervals ?? post.percentiles ?? null) as Record<
    string,
    PosteriorInterval
  > | null;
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
        : typeof entry.hi === "number"
          ? entry.hi
          : typeof entry.p84 === "number"
            ? entry.p84 - med
            : typeof entry.q84 === "number"
              ? entry.q84 - med
              : null;
    const minus =
      typeof entry.minus === "number"
        ? entry.minus
        : typeof entry.lo === "number"
          ? entry.lo
          : typeof entry.p16 === "number"
            ? med - entry.p16
            : typeof entry.q16 === "number"
              ? med - entry.q16
              : null;

    if (
      plus !== null &&
      minus !== null &&
      Number.isFinite(plus) &&
      Number.isFinite(minus)
    ) {
      return {
        median: med,
        plus: Math.abs(plus),
        minus: Math.abs(minus),
      };
    }
  }
  return null;
}

function AsymmetricValue({
  interval,
  fallback,
  digits = 2,
  unit = "",
}: {
  interval: ResolvedInterval | null;
  fallback: string;
  digits?: number;
  unit?: string;
}) {
  if (!interval) return <>{fallback}</>;
  return (
    <span className="inline-flex items-baseline gap-1">
      <span>{interval.median.toFixed(digits)}</span>
      <span className="inline-flex flex-col text-[10px] leading-[1.05] text-slate-300">
        <span>+{interval.plus.toFixed(digits)}</span>
        <span>−{interval.minus.toFixed(digits)}</span>
      </span>
      {unit ? <span className="text-slate-300">{unit}</span> : null}
    </span>
  );
}

function ParamRow({
  label,
  value,
}: {
  label: string;
  value: React.ReactNode;
}) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-slate-800/70 py-2 text-xs last:border-b-0">
      <span className="text-slate-400">{label}</span>
      <span className="font-mono-num text-right text-slate-100">{value}</span>
    </div>
  );
}

function MetricBox({
  label,
  value,
  sub,
}: {
  label: string;
  value: React.ReactNode;
  sub?: string;
}) {
  return (
    <div className="rounded-lg border border-slate-800/90 bg-[#0b111d] p-3.5">
      <div className="text-[10px] font-medium uppercase tracking-wider text-slate-500">
        {label}
      </div>
      <div className="font-mono-num mt-1 text-lg font-semibold text-slate-100">
        {value}
      </div>
      {sub ? (
        <div className="font-mono-num mt-0.5 text-[11px] text-slate-400">
          {sub}
        </div>
      ) : null}
    </div>
  );
}

function formatLatexTerm(
  interval: ResolvedInterval | null,
  val: number | undefined,
  err: number | undefined,
  digits: number
): string {
  if (interval) {
    return `$${interval.median.toFixed(digits)}^{+${interval.plus.toFixed(digits)}}_{-${interval.minus.toFixed(digits)}}$`;
  }
  if (typeof val === "number" && typeof err === "number") {
    return `$${val.toFixed(digits)} \\pm ${err.toFixed(digits)}$`;
  }
  if (typeof val === "number") return `$${val.toFixed(digits)}$`;
  return `\\nodata`;
}

function buildStarLatexRow(d: Discovery): string {
  const pInt = getPosteriorInterval(d, ["period", "P"]);
  const eInt = getPosteriorInterval(d, ["eccentricity", "e"]);
  const a0Int = getPosteriorInterval(d, ["semi_major_axis", "a0"]);
  const iInt = getPosteriorInterval(d, ["inclination", "i"]);
  const m2Int = getPosteriorInterval(d, ["m2", "companion_mass"]);

  const cols = [
    `Gaia DR4 ${d.source_id}`,
    d.tier,
    formatLatexTerm(pInt, d.period, d.period_error, 2),
    formatLatexTerm(eInt, d.eccentricity, d.eccentricity_error, 3),
    formatLatexTerm(a0Int, d.semi_major_axis, d.semi_major_axis_error, 3),
    formatLatexTerm(iInt, d.inclination, d.inclination_error, 1),
    formatLatexTerm(m2Int, d.m2, d.m2_error, 3),
    `$${d.dbic_vs_jerk.toFixed(1)}$`,
  ];
  return `${cols.join(" & ")} \\\\`;
}

export default async function StarDetailPage(context: {
  params: Promise<{ source_id: string }>;
}) {
  const { source_id } = await context.params;
  const d = getLiveDiscoveryById(source_id);

  if (!d) {
    notFound();
  }

  const simbad = formatSimbadBadge(d);
  const simbadLink = getSimbadUrl(d);
  const nss = formatNssBadge(d);
  const sb1 = extractSb1Diagnostics(d);
  const plotApiUrl = `/api/plots/${d.source_id}`;

  const pInt = getPosteriorInterval(d, ["period", "P"]);
  const eInt = getPosteriorInterval(d, ["eccentricity", "e"]);
  const a0Int = getPosteriorInterval(d, ["semi_major_axis", "a0"]);
  const iInt = getPosteriorInterval(d, ["inclination", "i"]);
  const wInt = getPosteriorInterval(d, ["arg_periastron", "omega"]);
  const WInt = getPosteriorInterval(d, ["pos_ascending_node", "Omega"]);
  const t0Int = getPosteriorInterval(d, ["t_periastron", "T0"]);
  const m2Int = getPosteriorInterval(d, ["m2", "companion_mass"]);

  const post = d.posterior ?? null;
  const corrNames =
    post?.param_names ?? post?.parameters ?? post?.names ?? [];
  const corrMatrix = post?.corr_matrix ?? post?.correlation_matrix ?? [];
  const postEss =
    typeof post?.ess === "number"
      ? post.ess
      : typeof post?.ess_min === "number"
        ? post.ess_min
        : null;
  const postMethod = post?.method ?? post?.sampler ?? null;

  const sp = d.stellar_params ?? null;
  const hostG = sp?.phot_g_mean_mag ?? d.metadata.phot_g_mean_mag;
  const hostBpRp = sp?.bp_rp ?? d.metadata.bp_rp;
  const hostTeff = sp?.teff_gspphot ?? d.metadata.teff_gspphot;
  const hostLogg = sp?.logg_gspphot ?? null;
  const hostMh = sp?.mh_gspphot ?? null;
  const hostM1 = sp?.mass_flame ?? sp?.mass_gspphot ?? d.m1 ?? d.metadata.m1;
  const hostAg = sp?.ag_gspphot ?? null;
  const hostDist = sp?.distance_gspphot ?? null;
  const hostRuwe = sp?.ruwe ?? d.metadata.ruwe;
  const hostRv = sp?.radial_velocity ?? null;
  const hostRvErr = sp?.radial_velocity_error ?? null;

  const latexRow = buildStarLatexRow(d);

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Breadcrumb & Citation Actions */}
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-4">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-400 transition-colors hover:text-sky-300"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Back to Discovery Catalog</span>
          </Link>
          <Link
            href="/methods"
            className="text-xs font-medium text-slate-500 transition-colors hover:text-sky-300"
          >
            Methods &amp; Calibration
          </Link>
          <Link
            href="/paper"
            className="text-xs font-medium text-slate-500 transition-colors hover:text-sky-300"
          >
            Paper Preview
          </Link>
          <Link
            href="/submission"
            className="text-xs font-medium text-slate-500 transition-colors hover:text-sky-300"
          >
            Submission Bundle
          </Link>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StarCitationTools sourceId={d.source_id} latexRow={latexRow} />
          <a
            href={simbadLink.url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700/80 bg-[#0b111d] px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-sky-500/50 hover:text-sky-200"
          >
            <span>{simbadLink.label}</span>
            <ExternalLink className="h-3.5 w-3.5 text-slate-400" />
          </a>
          <a
            href={plotApiUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700/80 bg-[#0b111d] px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-sky-500/50 hover:text-sky-200"
          >
            <span>Open Raw SVG</span>
            <ExternalLink className="h-3.5 w-3.5 text-slate-400" />
          </a>
        </div>
      </div>

      {/* Star Header */}
      <header className="mb-6 border-b border-slate-800/90 pb-6">
        <div className="flex flex-wrap items-center gap-2.5">
          {d.designation ? (
            <span className="inline-flex items-center rounded border border-sky-400/45 bg-sky-500/15 px-2.5 py-0.5 font-mono-num text-xs font-semibold tracking-wide text-sky-200">
              {d.designation}
            </span>
          ) : null}
          <span
            className={`inline-flex items-center rounded border px-2.5 py-0.5 font-mono-num text-xs font-semibold tracking-wide ${TIER_STYLES[d.tier]}`}
          >
            {d.tier}
          </span>
          <span className="rounded border border-slate-700/80 bg-slate-800/60 px-2 py-0.5 font-mono-num text-xs text-slate-300">
            {d.niche}
          </span>
          <span
            className={`rounded border px-2 py-0.5 text-xs font-medium ${getClassificationBadgeClass(d.classification)}`}
          >
            {formatClassification(d.classification)}
          </span>
          <span className="rounded border border-slate-800 bg-[#0b111d] px-2 py-0.5 text-xs text-slate-400">
            {formatMode(d.mode)}
          </span>
          {postEss !== null ? (
            <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-mono-num text-xs text-emerald-300">
              Posterior ESS {Math.round(postEss)}
            </span>
          ) : null}
        </div>

        <h1 className="font-mono-num mt-3 text-2xl font-semibold tracking-tight text-slate-50 sm:text-3xl">
          Gaia DR4 {d.source_id}
        </h1>

        <StarNameEditor
          sourceId={d.source_id}
          initialName={d.custom_name ?? null}
        />

        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
          <span
            className={`rounded border px-2.5 py-0.5 font-mono-num ${
              nss.isUnmodeled
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-cyan-500/30 bg-cyan-500/10 text-cyan-200"
            }`}
          >
            {nss.label}
          </span>
          <span
            className={`rounded border px-2.5 py-0.5 font-mono-num ${
              simbad.isNew
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-slate-700 bg-slate-800/80 text-slate-300"
            }`}
          >
            {simbad.label}
            {simbad.detail ? ` · ${simbad.detail}` : ""}
          </span>
          <span className="rounded border border-slate-800 bg-[#0b111d] px-2.5 py-0.5 font-mono-num text-slate-300">
            TUWE {fmtNum(d.tuwe_single, 1)}→{fmtNum(d.tuwe_orbit, 2)}
          </span>
          <span className="rounded border border-slate-800 bg-[#0b111d] px-2.5 py-0.5 font-mono-num text-slate-300">
            dBIC_j {fmtNum(d.dbic_vs_jerk, 1)}
          </span>
          <span className="rounded border border-slate-800 bg-[#0b111d] px-2.5 py-0.5 font-mono-num text-slate-300">
            LOTO {fmtNum(d.loto_max_sigma, 2)}σ
          </span>
          <span className="rounded border border-slate-800 bg-[#0b111d] px-2.5 py-0.5 font-mono-num text-slate-300">
            alias dBIC {fmtAliasDbic(d.alias_dbic)}
          </span>
          {typeof d.residual_2nd_dbic === "number" ? (
            <span className="rounded border border-indigo-500/30 bg-indigo-500/10 px-2.5 py-0.5 font-mono-num text-indigo-200">
              2nd-orb dBIC {fmtNum(d.residual_2nd_dbic, 1)}
            </span>
          ) : null}
          <span className="font-mono-num ml-auto text-[11px] text-slate-500">
            Fitted: {d.fitted_at}
          </span>
        </div>
      </header>

      {/* Headline Metrics */}
      <section className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <MetricBox
          label="Period P"
          value={`${fmtNum(pInt?.median ?? d.period, 2)} d`}
          sub={
            pInt
              ? `+${pInt.plus.toFixed(2)} / −${pInt.minus.toFixed(2)} d`
              : `± ${fmtNum(d.period_error, 2)} d`
          }
        />
        <MetricBox
          label="Eccentricity e"
          value={fmtNum(eInt?.median ?? d.eccentricity, 3)}
          sub={
            eInt
              ? `+${eInt.plus.toFixed(3)} / −${eInt.minus.toFixed(3)}`
              : `± ${fmtNum(d.eccentricity_error, 3)}`
          }
        />
        <MetricBox
          label="Photocenter a0"
          value={`${fmtNum(a0Int?.median ?? d.semi_major_axis, 3)} mas`}
          sub={
            a0Int
              ? `+${a0Int.plus.toFixed(3)} / −${a0Int.minus.toFixed(3)} mas`
              : `± ${fmtNum(d.semi_major_axis_error, 3)} mas`
          }
        />
        <MetricBox
          label="Inclination i"
          value={`${fmtNum(iInt?.median ?? d.inclination, 1)}°`}
          sub={
            iInt
              ? `+${iInt.plus.toFixed(1)}° / −${iInt.minus.toFixed(1)}°`
              : `± ${fmtNum(d.inclination_error, 1)}°`
          }
        />
        <MetricBox
          label="Companion M2"
          value={
            m2Int
              ? `${fmtMass(m2Int.median)} M☉`
              : d.m2 !== undefined
                ? `${fmtMass(d.m2)} M☉`
                : "—"
          }
          sub={
            m2Int
              ? `+${fmtMass(m2Int.plus)} / −${fmtMass(m2Int.minus)} M☉`
              : d.m2_error !== undefined
                ? `± ${fmtMass(d.m2_error)} M☉ (astro)`
                : "No M1 prior"
          }
        />
        <MetricBox
          label="Mass Function f(M)"
          value={`${fmtMassFunction(d.mass_function)} M☉`}
          sub={
            d.semi_amplitude_kms !== undefined
              ? `K1 = ${fmtNum(d.semi_amplitude_kms, 1)} km/s`
              : `a0/err = ${fmtNum(d.significance, 1)}`
          }
        />
      </section>

      {/* Full-Width Diagnostic SVG Plate */}
      <section className="mb-6">
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Multi-Panel Diagnostic Orbit, Phase &amp; Residual Plate
          </h2>
          <span className="font-mono-num text-[11px] text-slate-500">
            {plotApiUrl}
          </span>
        </div>
        <div className="overflow-x-auto rounded-xl border border-slate-700/80 bg-white p-3 shadow-inner sm:p-4">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={plotApiUrl}
            alt={`Diagnostic orbit and residual plot for Gaia DR4 ${d.source_id}`}
            className="mx-auto block h-auto w-full min-w-[680px] max-w-full"
          />
        </div>
      </section>

      {/* 7-Pillar Verification Engine Scorecard */}
      {d.verification ? (
        <VerificationScorecard verification={d.verification} />
      ) : null}

      {/* SB1-Seeded Diagnostics (when present) */}
      {sb1.hasSb1 ? (
        <section className="mb-6 rounded-xl border border-cyan-500/30 bg-[#0b111d] p-5">
          <div className="mb-3">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
              SB1-Seeded Astrometric Diagnostics
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Joint spectroscopic-astrometric flux dilution and dynamical mass
              consistency check.
            </p>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-lg border border-slate-800 bg-[#080d17] p-3.5">
              <div className="text-[10px] font-medium uppercase tracking-wider text-slate-500">
                Dilution Ratio (a0·sin i / a1·sin i)
              </div>
              <div className="font-mono-num mt-1 text-lg font-semibold text-cyan-200">
                {sb1.dilutionRatio !== null
                  ? fmtNum(sb1.dilutionRatio, 3)
                  : "—"}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-400">
                {sb1.dilutionRatio !== null
                  ? sb1.dilutionRatio >= 0.8
                    ? "Consistent with faint/dark companion"
                    : "Photocenter diluted by luminous companion"
                  : "Not computed"}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-[#080d17] p-3.5">
              <div className="text-[10px] font-medium uppercase tracking-wider text-slate-500">
                Dynamical M2 (SB1 + i)
              </div>
              <div className="font-mono-num mt-1 text-lg font-semibold text-slate-100">
                {sb1.m2DynMsun !== null ? `${fmtMass(sb1.m2DynMsun)} M☉` : "—"}
              </div>
              <div className="font-mono-num mt-0.5 text-[11px] text-slate-400">
                vs M2 (astro):{" "}
                {d.m2 !== undefined ? `${fmtMass(d.m2)} M☉` : "—"}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-[#080d17] p-3.5">
              <div className="text-[10px] font-medium uppercase tracking-wider text-slate-500">
                SB1 Seed Period / e
              </div>
              <div className="font-mono-num mt-1 text-lg font-semibold text-slate-100">
                {sb1.sb1Period !== null ? `${fmtNum(sb1.sb1Period, 2)} d` : "—"}
              </div>
              <div className="font-mono-num mt-0.5 text-[11px] text-slate-400">
                e ={" "}
                {sb1.sb1Eccentricity !== null
                  ? fmtNum(sb1.sb1Eccentricity, 3)
                  : "—"}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-[#080d17] p-3.5">
              <div className="text-[10px] font-medium uppercase tracking-wider text-slate-500">
                SB1 K1 / f(M)_spec
              </div>
              <div className="font-mono-num mt-1 text-lg font-semibold text-slate-100">
                {sb1.sb1K1 !== null ? `${fmtNum(sb1.sb1K1, 2)} km/s` : "—"}
              </div>
              <div className="font-mono-num mt-0.5 text-[11px] text-slate-400">
                f(M) ={" "}
                {sb1.sb1MassFunction !== null
                  ? `${fmtMassFunction(sb1.sb1MassFunction)} M☉`
                  : "—"}
              </div>
            </div>
          </div>
        </section>
      ) : null}

      {/* Full Parameter Tables + Host Astrophysics */}
      <section className="mb-6 grid grid-cols-1 gap-4 lg:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-xl border border-slate-800/90 bg-[#0b111d] p-5">
          <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
            Fitted Orbital Elements
          </h2>
          <ParamRow
            label="Period P"
            value={
              <AsymmetricValue
                interval={pInt}
                fallback={fmtValErr(d.period, d.period_error, 3, "d")}
                digits={3}
                unit="d"
              />
            }
          />
          <ParamRow
            label="Eccentricity e"
            value={
              <AsymmetricValue
                interval={eInt}
                fallback={fmtValErr(d.eccentricity, d.eccentricity_error, 4)}
                digits={4}
              />
            }
          />
          <ParamRow
            label="Photocenter a0"
            value={
              <AsymmetricValue
                interval={a0Int}
                fallback={fmtValErr(
                  d.semi_major_axis,
                  d.semi_major_axis_error,
                  4,
                  "mas"
                )}
                digits={4}
                unit="mas"
              />
            }
          />
          <ParamRow
            label="Inclination i"
            value={
              <AsymmetricValue
                interval={iInt}
                fallback={fmtValErr(d.inclination, d.inclination_error, 2, "°")}
                digits={2}
                unit="°"
              />
            }
          />
          <ParamRow
            label="Arg. periastron ω"
            value={
              <AsymmetricValue
                interval={wInt}
                fallback={fmtValErr(
                  d.arg_periastron,
                  d.arg_periastron_error,
                  2,
                  "°"
                )}
                digits={2}
                unit="°"
              />
            }
          />
          <ParamRow
            label="Asc. node Ω"
            value={
              <AsymmetricValue
                interval={WInt}
                fallback={fmtValErr(
                  d.pos_ascending_node,
                  d.pos_ascending_node_error,
                  2,
                  "°"
                )}
                digits={2}
                unit="°"
              />
            }
          />
          <ParamRow
            label="Periastron T0"
            value={
              <AsymmetricValue
                interval={t0Int}
                fallback={fmtValErr(d.t_periastron, d.t_periastron_error, 2, "d")}
                digits={2}
                unit="d"
              />
            }
          />
          <ParamRow
            label="Parallax (fit)"
            value={fmtValErr(d.parallax, d.parallax_error, 4, "mas")}
          />
        </div>

        <div className="rounded-xl border border-slate-800/90 bg-[#0b111d] p-5">
          <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
            Masses, RV &amp; Dynamics
          </h2>
          <ParamRow
            label="Mass function f(M)"
            value={`${fmtMassFunction(d.mass_function)} ± ${fmtMassFunction(d.mass_function_error)} M☉`}
          />
          <ParamRow
            label="Primary mass M1"
            value={hostM1 !== undefined && hostM1 !== null ? `${fmtNum(hostM1, 3)} M☉` : "—"}
          />
          <ParamRow
            label="Companion M2 (astro)"
            value={
              <AsymmetricValue
                interval={m2Int}
                fallback={
                  d.m2 !== undefined
                    ? `${fmtMass(d.m2)} ± ${fmtMass(d.m2_error)} M☉`
                    : "—"
                }
                digits={3}
                unit="M☉"
              />
            }
          />
          {sb1.m2DynMsun !== null ? (
            <ParamRow
              label="Companion M2 (dyn)"
              value={`${fmtMass(sb1.m2DynMsun)} M☉`}
            />
          ) : null}
          <ParamRow
            label="RV semi-amplitude K1"
            value={
              d.semi_amplitude_kms !== undefined
                ? `${fmtNum(d.semi_amplitude_kms, 2)} km/s`
                : "—"
            }
          />
          <ParamRow
            label="Systemic velocity γ"
            value={
              d.gamma_kms !== undefined
                ? fmtValErr(d.gamma_kms, d.gamma_kms_error, 2, "km/s")
                : "—"
            }
          />
          {d.rv_confirmed ? (
            <ParamRow
              label="RV dBIC / RMS"
              value={`${fmtNum(d.rv_dbic_vs_const, 1)} / ${fmtNum(d.rv_rms_kms, 2)} km/s (N=${d.n_rv})`}
            />
          ) : null}
          {d.accel_mag !== undefined ? (
            <>
              <ParamRow
                label="Outer accel |a|"
                value={`${fmtNum(d.accel_mag, 4)} mas/yr²`}
              />
              <ParamRow
                label="a_RA* / a_Dec"
                value={`${fmtNum(d.accel_ra, 3)} / ${fmtNum(d.accel_dec, 3)}`}
              />
              <ParamRow
                label="dBIC vs 12p orbit"
                value={fmtNum(d.dbic_vs_orbit12, 1)}
              />
            </>
          ) : null}
        </div>

        <div className="rounded-xl border border-slate-800/90 bg-[#0b111d] p-5">
          <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
            Host Astrophysics
          </h2>
          <ParamRow
            label="G magnitude"
            value={hostG !== undefined && hostG !== null ? `${fmtNum(hostG, 2)} mag` : "—"}
          />
          <ParamRow
            label="Color BP − RP"
            value={hostBpRp !== undefined && hostBpRp !== null ? `${fmtNum(hostBpRp, 3)} mag` : "—"}
          />
          <ParamRow
            label="Teff (GSP-Phot)"
            value={
              hostTeff !== undefined && hostTeff !== null
                ? `${Math.round(hostTeff)} K`
                : "—"
            }
          />
          <ParamRow
            label="log g (GSP-Phot)"
            value={hostLogg !== null ? `${fmtNum(hostLogg, 2)} dex` : "—"}
          />
          <ParamRow
            label="[M/H] (GSP-Phot)"
            value={hostMh !== null ? `${fmtNum(hostMh, 2)} dex` : "—"}
          />
          <ParamRow
            label="Host Mass M1"
            value={
              hostM1 !== undefined && hostM1 !== null
                ? `${fmtNum(hostM1, 3)} M☉`
                : "—"
            }
          />
          <ParamRow
            label="Extinction A_G"
            value={hostAg !== null ? `${fmtNum(hostAg, 3)} mag` : "—"}
          />
          <ParamRow
            label="Distance / RUWE"
            value={`${hostDist !== null ? `${Math.round(hostDist)} pc` : "—"} / ${fmtNum(hostRuwe, 2)}`}
          />
          {hostRv !== null ? (
            <ParamRow
              label="Gaia DR4 RV"
              value={fmtValErr(hostRv, hostRvErr ?? undefined, 2, "km/s")}
            />
          ) : null}
        </div>

        <div className="rounded-xl border border-slate-800/90 bg-[#0b111d] p-5">
          <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
            Vetting &amp; Stability
          </h2>
          <ParamRow
            label="TUWE (single → orbit)"
            value={`${fmtNum(d.tuwe_single, 2)} → ${fmtNum(d.tuwe_orbit, 2)}`}
          />
          <ParamRow
            label="RMS (single → orbit)"
            value={`${fmtNum(d.single_star_rms_mas, 3)} → ${fmtNum(d.rms_mas, 3)} mas`}
          />
          <ParamRow
            label="dBIC (s / a / j)"
            value={`${fmtNum(d.dbic_vs_single, 1)} / ${fmtNum(d.dbic_vs_accel, 1)} / ${fmtNum(d.dbic_vs_jerk, 1)}`}
          />
          <ParamRow label="Alias dBIC" value={fmtAliasDbic(d.alias_dbic)} />
          <ParamRow
            label="LOTO max σ"
            value={`${fmtNum(d.loto_max_sigma, 3)}σ`}
          />
          <ParamRow
            label="LOTO ΔP/P / Δe"
            value={`${fmtNum(d.loto_max_dp_rel, 5)} / ${fmtNum(d.loto_max_de, 4)}`}
          />
          {typeof d.residual_2nd_dbic === "number" ? (
            <ParamRow
              label="Residual 2nd-orb dBIC"
              value={fmtNum(d.residual_2nd_dbic, 1)}
            />
          ) : null}
          <ParamRow
            label="Cycles / Max phase gap"
            value={`${fmtNum(d.n_cycles, 2)} / ${fmtNum(d.max_phase_gap, 3)}`}
          />
          <ParamRow
            label="Transits (CCDs)"
            value={`${d.n_transits} (${d.n_ccd_kept}/${d.n_ccd_total})`}
          />
        </div>
      </section>

      {/* Interactive Parameter Correlation Matrix Heatmap */}
      {corrNames.length > 0 && corrMatrix.length > 0 ? (
        <CorrelationHeatmap
          paramNames={corrNames}
          matrix={corrMatrix}
          ess={postEss}
          method={postMethod}
        />
      ) : null}
    </div>
  );
}
