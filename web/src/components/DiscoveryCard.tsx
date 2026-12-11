"use client";

import Link from "next/link";
import { ArrowUpRight, ChevronDown, ChevronUp, ExternalLink } from "lucide-react";
import type { Discovery, DiscoveryTier } from "@/lib/types";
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
} from "@/lib/format";

interface DiscoveryCardProps {
  discovery: Discovery;
  expanded: boolean;
  onToggle: () => void;
}

const TIER_STYLES: Record<
  DiscoveryTier,
  { badge: string; border: string; accent: string }
> = {
  GOLD: {
    badge:
      "border-amber-400/40 bg-amber-500/15 text-amber-200",
    border: "border-amber-500/30 hover:border-amber-400/50",
    accent: "text-amber-300",
  },
  VERIFIED: {
    badge: "border-sky-400/40 bg-sky-500/15 text-sky-200",
    border: "border-slate-800 hover:border-sky-500/40",
    accent: "text-sky-300",
  },
  PROVISIONAL: {
    badge: "border-violet-400/40 bg-violet-500/15 text-violet-200",
    border: "border-slate-800 hover:border-violet-500/40",
    accent: "text-violet-300",
  },
};

function MetricCell({
  label,
  value,
  sub,
}: {
  label: string;
  value: string;
  sub?: string;
}) {
  return (
    <div className="rounded border border-slate-800/80 bg-[#080d17] px-3 py-2">
      <div className="text-[10px] font-medium uppercase tracking-wider text-slate-500">
        {label}
      </div>
      <div className="font-mono-num mt-0.5 text-sm font-medium text-slate-100">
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

function ParamRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-slate-800/60 py-1.5 text-xs last:border-b-0">
      <span className="text-slate-400">{label}</span>
      <span className="font-mono-num text-right text-slate-100">{value}</span>
    </div>
  );
}

export function DiscoveryCard({
  discovery: d,
  expanded,
  onToggle,
}: DiscoveryCardProps) {
  const tierStyle = TIER_STYLES[d.tier];
  const simbad = formatSimbadBadge(d);
  const nss = formatNssBadge(d);
  const sb1 = extractSb1Diagnostics(d);
  const plotApiUrl = `/api/plots/${d.source_id}`;

  return (
    <article
      className={`rounded-xl border bg-[#0b111d] transition-colors ${tierStyle.border}`}
    >
      {/* Header / Summary Trigger */}
      <div
        role="button"
        tabIndex={0}
        onClick={onToggle}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            onToggle();
          }
        }}
        aria-expanded={expanded}
        className="w-full cursor-pointer p-4 text-left sm:p-5"
      >
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              {d.designation ? (
                <span className="inline-flex items-center rounded border border-sky-400/45 bg-sky-500/15 px-2 py-0.5 font-mono-num text-[11px] font-semibold tracking-wide text-sky-200">
                  {d.designation}
                </span>
              ) : null}
              <span
                className={`inline-flex items-center rounded border px-2 py-0.5 font-mono-num text-[11px] font-semibold tracking-wide ${tierStyle.badge}`}
              >
                {d.tier}
              </span>
              <span className="font-mono-num text-base font-semibold tracking-tight text-slate-50 sm:text-lg">
                Gaia DR4 {d.source_id}
              </span>
              {d.custom_name ? (
                <span className="rounded border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 text-xs font-medium text-sky-100">
                  {d.custom_name}
                </span>
              ) : null}
              <span className="rounded border border-slate-700/80 bg-slate-800/60 px-2 py-0.5 font-mono-num text-[11px] text-slate-300">
                {d.niche}
              </span>
              <span
                className={`rounded border px-2 py-0.5 text-[11px] font-medium ${getClassificationBadgeClass(d.classification)}`}
              >
                {formatClassification(d.classification)}
              </span>
              <span className="rounded border border-slate-800 bg-[#080d17] px-2 py-0.5 text-[11px] text-slate-400">
                {formatMode(d.mode)}
              </span>
            </div>

            {/* Vetting & Novelty Badges */}
            <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
              {d.verification ? (
                <span
                  className={`rounded border px-2 py-0.5 font-mono-num font-medium ${
                    d.verification.overall_status === "PASS"
                      ? "border-emerald-500/35 bg-emerald-500/15 text-emerald-300"
                      : d.verification.overall_status === "WARN"
                        ? "border-amber-500/35 bg-amber-500/15 text-amber-200"
                        : "border-rose-500/40 bg-rose-500/15 text-rose-200"
                  }`}
                >
                  {d.verification.n_pass}/
                  {d.verification.n_pass +
                    d.verification.n_warn +
                    d.verification.n_fail}{" "}
                  PASS
                  {d.verification.n_warn > 0
                    ? ` · ${d.verification.n_warn} WARN`
                    : ""}
                  {d.verification.n_fail > 0
                    ? ` · ${d.verification.n_fail} FAIL`
                    : ""}
                </span>
              ) : null}
              <span
                className={`rounded border px-2 py-0.5 font-mono-num ${
                  nss.isUnmodeled
                    ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                    : "border-cyan-500/30 bg-cyan-500/10 text-cyan-200"
                }`}
              >
                {nss.label}
              </span>
              <span
                className={`rounded border px-2 py-0.5 font-mono-num ${
                  simbad.isNew
                    ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                    : "border-slate-700 bg-slate-800/80 text-slate-300"
                }`}
                title={simbad.detail ?? undefined}
              >
                {simbad.label}
                {simbad.detail ? ` · ${simbad.detail}` : ""}
              </span>
              <span className="rounded border border-slate-800 bg-[#080d17] px-2 py-0.5 font-mono-num text-slate-300">
                TUWE {fmtNum(d.tuwe_single, 1)}→{fmtNum(d.tuwe_orbit, 2)}
              </span>
              <span className="rounded border border-slate-800 bg-[#080d17] px-2 py-0.5 font-mono-num text-slate-300">
                dBIC_j {fmtNum(d.dbic_vs_jerk, 1)}
              </span>
              <span className="rounded border border-slate-800 bg-[#080d17] px-2 py-0.5 font-mono-num text-slate-300">
                LOTO {fmtNum(d.loto_max_sigma, 2)}σ
              </span>
              <span className="rounded border border-slate-800 bg-[#080d17] px-2 py-0.5 font-mono-num text-slate-300">
                alias dBIC {fmtAliasDbic(d.alias_dbic)}
              </span>
              {sb1.dilutionRatio !== null ? (
                <span className="rounded border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 font-mono-num text-cyan-200">
                  dilution {fmtNum(sb1.dilutionRatio, 2)}
                </span>
              ) : null}
              {sb1.m2DynMsun !== null ? (
                <span className="rounded border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 font-mono-num text-cyan-200">
                  M2_dyn {fmtMass(sb1.m2DynMsun)} M☉
                </span>
              ) : null}
              {typeof d.residual_2nd_dbic === "number" ? (
                <span className="rounded border border-indigo-500/30 bg-indigo-500/10 px-2 py-0.5 font-mono-num text-indigo-200">
                  2nd-orb dBIC {fmtNum(d.residual_2nd_dbic, 1)}
                </span>
              ) : null}
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-3 self-start text-xs text-slate-400">
            <Link
              href={`/star/${d.source_id}`}
              onClick={(e) => e.stopPropagation()}
              className="inline-flex items-center gap-1 rounded border border-slate-700/80 bg-[#080d17] px-2.5 py-1 font-medium text-sky-300 transition-colors hover:border-sky-500/50 hover:text-sky-200"
            >
              <span>Dossier</span>
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
            <span className="inline-flex items-center gap-1">
              <span>{expanded ? "Hide" : "Inspect"}</span>
              {expanded ? (
                <ChevronUp className="h-4 w-4 text-slate-300" />
              ) : (
                <ChevronDown className="h-4 w-4 text-slate-300" />
              )}
            </span>
          </div>
        </div>

        {/* Headline Orbital Metrics */}
        <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          <MetricCell
            label="Period P"
            value={`${fmtNum(d.period, 2)} d`}
            sub={`± ${fmtNum(d.period_error, 2)} d`}
          />
          <MetricCell
            label="Eccentricity e"
            value={fmtNum(d.eccentricity, 3)}
            sub={`± ${fmtNum(d.eccentricity_error, 3)}`}
          />
          <MetricCell
            label="Photocenter a0"
            value={`${fmtNum(d.semi_major_axis, 3)} mas`}
            sub={`± ${fmtNum(d.semi_major_axis_error, 3)} mas`}
          />
          <MetricCell
            label="Companion M2"
            value={d.m2 !== undefined ? `${fmtMass(d.m2)} M☉` : "—"}
            sub={
              d.m2_error !== undefined
                ? `± ${fmtMass(d.m2_error)} M☉`
                : "No M1 prior"
            }
          />
          <MetricCell
            label="RV Semi-Amp K1"
            value={
              d.semi_amplitude_kms !== undefined
                ? `${fmtNum(d.semi_amplitude_kms, 1)} km/s`
                : "—"
            }
            sub={
              d.n_rv !== undefined
                ? `${d.n_rv} RV epochs`
                : d.mode === "triple"
                  ? `|a|=${fmtNum(d.accel_mag, 2)} mas/yr²`
                  : "Astrometry only"
            }
          />
          <MetricCell
            label="Mass Function f(M)"
            value={`${fmtMassFunction(d.mass_function)} M☉`}
            sub={`i = ${fmtNum(d.inclination, 1)}° ± ${fmtNum(d.inclination_error, 1)}°`}
          />
        </div>
      </div>

      {/* Expanded Diagnostic View */}
      {expanded ? (
        <div className="border-t border-slate-800/90 bg-[#080d17]/70 p-4 sm:p-5">
          {/* Diagnostic SVG Plate */}
          <div className="mb-5">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                Diagnostic Orbit, Phase &amp; Residual Plate
              </h3>
              <div className="flex items-center gap-3">
                <Link
                  href={`/star/${d.source_id}`}
                  className="inline-flex items-center gap-1 font-mono-num text-xs text-sky-300 hover:text-sky-200"
                >
                  <span>Full star page</span>
                  <ArrowUpRight className="h-3.5 w-3.5" />
                </Link>
                <a
                  href={plotApiUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 font-mono-num text-xs text-sky-400 hover:text-sky-300"
                >
                  <span>Open raw SVG</span>
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </div>
            </div>
            <div className="overflow-x-auto rounded-lg border border-slate-700/80 bg-white p-2 shadow-inner sm:p-3">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={plotApiUrl}
                alt={`Diagnostic orbit and residual plot for Gaia DR4 ${d.source_id}`}
                className="mx-auto block h-auto w-full min-w-[640px] max-w-full"
                loading="lazy"
              />
            </div>
          </div>

          {/* Complete Orbital Elements & Vetting Details */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            {/* Panel 1: Orbital Elements */}
            <div className="rounded-lg border border-slate-800 bg-[#0b111d] p-4">
              <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Fitted Orbital Elements
              </h4>
              <ParamRow
                label="Period P"
                value={fmtValErr(d.period, d.period_error, 2, "d")}
              />
              <ParamRow
                label="Eccentricity e"
                value={fmtValErr(d.eccentricity, d.eccentricity_error, 4)}
              />
              <ParamRow
                label="Photocenter a0"
                value={fmtValErr(
                  d.semi_major_axis,
                  d.semi_major_axis_error,
                  4,
                  "mas"
                )}
              />
              <ParamRow
                label="Inclination i"
                value={fmtValErr(d.inclination, d.inclination_error, 2, "°")}
              />
              <ParamRow
                label="Arg. periastron ω"
                value={fmtValErr(
                  d.arg_periastron,
                  d.arg_periastron_error,
                  2,
                  "°"
                )}
              />
              <ParamRow
                label="Asc. node Ω"
                value={fmtValErr(
                  d.pos_ascending_node,
                  d.pos_ascending_node_error,
                  2,
                  "°"
                )}
              />
              <ParamRow
                label="Periastron T0"
                value={fmtValErr(d.t_periastron, d.t_periastron_error, 2, "d")}
              />
            </div>

            {/* Panel 2: Mass, RV & Outer Acceleration */}
            <div className="rounded-lg border border-slate-800 bg-[#0b111d] p-4">
              <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Masses, RV &amp; Dynamics
              </h4>
              <ParamRow
                label="Mass function f(M)"
                value={`${fmtMassFunction(d.mass_function)} ± ${fmtMassFunction(d.mass_function_error)} M☉`}
              />
              <ParamRow
                label="Primary mass M1"
                value={d.m1 !== undefined ? `${fmtNum(d.m1, 3)} M☉` : "—"}
              />
              <ParamRow
                label="Companion mass M2"
                value={
                  d.m2 !== undefined
                    ? `${fmtMass(d.m2)} ± ${fmtMass(d.m2_error)} M☉`
                    : "—"
                }
              />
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
                    value={`${fmtNum(d.accel_mag, 3)} mas/yr²`}
                  />
                  <ParamRow
                    label="a_RA / a_Dec"
                    value={`${fmtNum(d.accel_ra, 3)} / ${fmtNum(d.accel_dec, 3)} mas/yr²`}
                  />
                  <ParamRow
                    label="dBIC vs orbit12"
                    value={fmtNum(d.dbic_vs_orbit12, 1)}
                  />
                </>
              ) : null}
            </div>

            {/* Panel 3: Astrometry & Vetting */}
            <div className="rounded-lg border border-slate-800 bg-[#0b111d] p-4">
              <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Astrometry &amp; Vetting
              </h4>
              <ParamRow
                label="Sky coords (RA, Dec)"
                value={`${fmtNum(d.metadata.ra, 4)}°, ${fmtNum(d.metadata.dec, 4)}°`}
              />
              <ParamRow
                label="Parallax (fit)"
                value={fmtValErr(d.parallax, d.parallax_error, 4, "mas")}
              />
              <ParamRow
                label="Photometry (G / BP−RP)"
                value={`${fmtNum(d.metadata.phot_g_mean_mag, 2)} mag / ${fmtNum(d.metadata.bp_rp, 2)}`}
              />
              <ParamRow
                label="RUWE / Teff"
                value={`${fmtNum(d.metadata.ruwe, 2)} / ${d.metadata.teff_gspphot ? `${Math.round(d.metadata.teff_gspphot)} K` : "—"}`}
              />
              <ParamRow
                label="Transits (CCDs kept)"
                value={`${d.n_transits} (${d.n_ccd_kept}/${d.n_ccd_total})`}
              />
              <ParamRow
                label="RMS (single → orbit)"
                value={`${fmtNum(d.single_star_rms_mas, 3)} → ${fmtNum(d.rms_mas, 3)} mas`}
              />
              <ParamRow
                label="dBIC (s / a / j)"
                value={`${fmtNum(d.dbic_vs_single, 1)} / ${fmtNum(d.dbic_vs_accel, 1)} / ${fmtNum(d.dbic_vs_jerk, 1)}`}
              />
              <ParamRow
                label="Cycles / Max phase gap"
                value={`${fmtNum(d.n_cycles, 2)} / ${fmtNum(d.max_phase_gap, 3)}`}
              />
              <ParamRow
                label="LOTO (σ / ΔP/P / Δe)"
                value={`${fmtNum(d.loto_max_sigma, 2)}σ / ${fmtNum(d.loto_max_dp_rel, 4)} / ${fmtNum(d.loto_max_de, 3)}`}
              />
            </div>
          </div>
        </div>
      ) : null}
    </article>
  );
}
