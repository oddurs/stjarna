import Link from "next/link";
import { ArrowLeft, Download, ShieldCheck } from "lucide-react";
import {
  loadCalibrationJson,
  loadMethodsSummaryMd,
  loadProvenanceJson,
} from "@/lib/paper";

export const dynamic = "force-dynamic";

function num(v: unknown, digits = 2): string {
  if (typeof v === "number" && Number.isFinite(v)) return v.toFixed(digits);
  return "—";
}

function signedNum(v: unknown, digits = 2): string {
  if (typeof v === "number" && Number.isFinite(v)) {
    return `${v >= 0 ? "+" : ""}${v.toFixed(digits)}`;
  }
  return "—";
}

function pct(v: unknown): string {
  if (typeof v === "number" && Number.isFinite(v)) {
    return `${(v * 100).toFixed(1)}%`;
  }
  return "—";
}

function completenessColor(rate: number): string {
  if (rate >= 0.85)
    return "bg-emerald-500/25 text-emerald-200 border-emerald-500/40";
  if (rate >= 0.6) return "bg-sky-500/20 text-sky-200 border-sky-500/35";
  if (rate >= 0.3) return "bg-amber-500/20 text-amber-200 border-amber-500/35";
  return "bg-rose-500/15 text-rose-200 border-rose-500/30";
}

function renderMarkdownBlocks(md: string) {
  const lines = md.split(/\r?\n/);
  const blocks: React.ReactNode[] = [];
  let listItems: string[] = [];
  let key = 0;

  const flushList = () => {
    if (listItems.length === 0) return;
    blocks.push(
      <ul
        key={`ul-${key++}`}
        className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-slate-300"
      >
        {listItems.map((item, idx) => (
          <li key={idx}>{item}</li>
        ))}
      </ul>
    );
    listItems = [];
  };

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) {
      flushList();
      continue;
    }
    if (line.startsWith("### ")) {
      flushList();
      blocks.push(
        <h4
          key={`h4-${key++}`}
          className="pt-2 text-sm font-semibold text-slate-100"
        >
          {line.slice(4)}
        </h4>
      );
    } else if (line.startsWith("## ")) {
      flushList();
      blocks.push(
        <h3
          key={`h3-${key++}`}
          className="border-b border-slate-800/80 pt-3 pb-1 text-base font-semibold text-slate-100"
        >
          {line.slice(3)}
        </h3>
      );
    } else if (line.startsWith("# ")) {
      flushList();
      blocks.push(
        <h2 key={`h2-${key++}`} className="text-lg font-semibold text-slate-50">
          {line.slice(2)}
        </h2>
      );
    } else if (line.startsWith("- ") || line.startsWith("* ")) {
      listItems.push(line.slice(2));
    } else {
      flushList();
      blocks.push(
        <p key={`p-${key++}`} className="text-sm leading-relaxed text-slate-300">
          {line}
        </p>
      );
    }
  }
  flushList();
  return blocks;
}

export default function MethodsPage() {
  const calibration = loadCalibrationJson();
  const provenance = loadProvenanceJson();
  const methodsMd = loadMethodsSummaryMd();

  const benchmarks = Array.isArray(calibration?.benchmarks)
    ? (calibration.benchmarks as Record<string, unknown>[])
    : [];

  const far = (calibration?.far ?? null) as Record<string, unknown> | null;
  const farByClass =
    far && typeof far.by_class === "object" && far.by_class !== null
      ? Object.entries(far.by_class as Record<string, Record<string, unknown>>)
      : [];

  const adversarial = (calibration?.adversarial ?? null) as Record<
    string,
    unknown
  > | null;
  const adversarialCases = Array.isArray(adversarial?.cases)
    ? (adversarial.cases as Record<string, unknown>[])
    : [];

  const completeness = (calibration?.completeness ?? null) as Record<
    string,
    unknown
  > | null;
  const completenessCells = Array.isArray(completeness?.cells)
    ? (completeness.cells as Record<string, unknown>[])
    : [];
  const bySnr =
    completeness &&
    typeof completeness.by_snr === "object" &&
    completeness.by_snr !== null
      ? Object.entries(completeness.by_snr as Record<string, number>)
      : [];
  const byPeriod =
    completeness &&
    typeof completeness.by_period_d === "object" &&
    completeness.by_period_d !== null
      ? Object.entries(completeness.by_period_d as Record<string, number>)
      : [];

  const provenanceMeta = (provenance ?? {}) as Record<string, unknown>;
  const dataRelease = (provenanceMeta.data_release ?? null) as Record<
    string,
    unknown
  > | null;
  const systematics = (
    calibration?.systematics ??
    (provenanceMeta.metadata as Record<string, unknown> | undefined)?.systematics ??
    null
  ) as Record<string, unknown> | null;
  const citations =
    provenanceMeta.citations && typeof provenanceMeta.citations === "object"
      ? Object.entries(
          provenanceMeta.citations as Record<string, Record<string, unknown>>
        )
      : [];

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Top Nav */}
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
          <a
            href="/api/export/calibration"
            download="starnoodle_calibration.json"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700/80 bg-[#0b111d] px-3 py-1.5 font-mono-num text-xs text-slate-200 transition-colors hover:border-sky-500/50 hover:text-sky-200"
          >
            <Download className="h-3.5 w-3.5 text-slate-400" />
            <span>calibration.json</span>
          </a>
          <a
            href="/api/export/provenance"
            download="starnoodle_provenance.json"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700/80 bg-[#0b111d] px-3 py-1.5 font-mono-num text-xs text-slate-200 transition-colors hover:border-sky-500/50 hover:text-sky-200"
          >
            <Download className="h-3.5 w-3.5 text-slate-400" />
            <span>provenance.json</span>
          </a>
        </div>
      </div>

      {/* Header */}
      <header className="mb-8 border-b border-slate-800/90 pb-6">
        <div className="flex items-center gap-2.5">
          <ShieldCheck className="h-4 w-4 text-sky-400" />
          <span className="font-mono-num text-xs font-medium uppercase tracking-[0.2em] text-sky-300">
            Validation, Calibration &amp; Provenance
          </span>
        </div>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-50 sm:text-3xl">
          Methods &amp; Calibration
        </h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-400">
          Benchmark z-score validation against published Gaia DR4 NSS orbits,
          empirical false-alarm-rate calibration under null models,
          injection-recovery completeness over real Gaia DR4 scan laws, and
          archival provenance.
        </p>
      </header>

      <main className="space-y-10">
        {/* 1. Gaia DR4 NSS Benchmark Validation */}
        <section className="space-y-3">
          <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <h2 className="text-lg font-semibold tracking-tight text-slate-100">
                Gaia DR4 NSS Benchmark Validation ({benchmarks.length} Orbits)
              </h2>
              <p className="text-xs text-slate-400">
                Pull z-scores between blind starnoodle fits and published Gaia
                DR4 Non-Single-Star orbital solutions.
              </p>
            </div>
            {calibration?.generated_at_utc ? (
              <span className="font-mono-num text-[11px] text-slate-500">
                Calibrated: {String(calibration.generated_at_utc)}
              </span>
            ) : null}
          </div>

          {benchmarks.length === 0 ? (
            <div className="rounded-xl border border-slate-800 bg-[#0b111d] p-6 text-xs text-slate-400">
              Calibration benchmark data is not yet available.
            </div>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-slate-800/90 bg-[#0b111d]">
              <table className="w-full min-w-[780px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 bg-[#080d17] text-[11px] font-medium uppercase tracking-wider text-slate-400">
                    <th className="px-4 py-3">Benchmark</th>
                    <th className="px-4 py-3">Source ID</th>
                    <th className="px-4 py-3 text-right">P (d)</th>
                    <th className="px-4 py-3 text-right">z(P)</th>
                    <th className="px-4 py-3 text-right">z(e)</th>
                    <th className="px-4 py-3 text-right">z(a0)</th>
                    <th className="px-4 py-3 text-right">z(i)</th>
                    <th className="px-4 py-3 text-right">Max |z|</th>
                    <th className="px-4 py-3 text-right">RMS (mas)</th>
                    <th className="px-4 py-3 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {benchmarks.map((b, idx) => {
                    const pulls = (b.pulls ?? {}) as Record<string, unknown>;
                    const maxZ = b.max_pull_sigma;
                    const passed = typeof maxZ === "number" ? maxZ < 3.0 : true;

                    return (
                      <tr
                        key={String(b.source_id ?? b.key ?? idx)}
                        className="hover:bg-slate-900/40"
                      >
                        <td className="font-mono-num px-4 py-3 font-medium text-slate-100">
                          {String(b.name ?? b.key ?? `benchmark-${idx + 1}`)}
                        </td>
                        <td className="font-mono-num px-4 py-3 text-slate-300">
                          {String(b.source_id ?? "—")}
                        </td>
                        <td className="font-mono-num px-4 py-3 text-right text-slate-200">
                          {num(b.period, 2)}
                        </td>
                        <td className="font-mono-num px-4 py-3 text-right text-slate-300">
                          {signedNum(pulls.period, 2)}
                        </td>
                        <td className="font-mono-num px-4 py-3 text-right text-slate-300">
                          {signedNum(pulls.eccentricity, 2)}
                        </td>
                        <td className="font-mono-num px-4 py-3 text-right text-slate-300">
                          {signedNum(pulls.semi_major_axis, 2)}
                        </td>
                        <td className="font-mono-num px-4 py-3 text-right text-slate-300">
                          {signedNum(pulls.inclination, 2)}
                        </td>
                        <td className="font-mono-num px-4 py-3 text-right font-semibold text-emerald-300">
                          {num(maxZ, 2)}σ
                        </td>
                        <td className="font-mono-num px-4 py-3 text-right text-slate-300">
                          {num(b.rms_mas, 3)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <span
                            className={`rounded border px-2 py-0.5 font-mono-num text-[11px] ${
                              passed
                                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                                : "border-amber-500/30 bg-amber-500/10 text-amber-200"
                            }`}
                          >
                            {passed ? "PASS" : "CHECK"}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* 2. Adversarial False-Positive Stress Test */}
        {adversarial ? (
          <section className="space-y-3">
            <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <h2 className="text-lg font-semibold tracking-tight text-slate-100">
                  Adversarial False-Positive Stress Test
                </h2>
                <p className="text-xs text-slate-400">
                  10-pillar verification engine tested against synthetic Gaia DR4
                  failure modes versus real Gaia DR4 NSS benchmark orbits.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2 font-mono-num text-xs">
                <span className="rounded border border-emerald-500/35 bg-emerald-500/15 px-2.5 py-0.5 text-emerald-300">
                  Adversarial FP Pass Rate: {pct(adversarial.fp_pass_rate)} (
                  {String(adversarial.n_rejected ?? 0)}/
                  {String(adversarial.n_adversarial ?? 0)} rejected)
                </span>
                <span className="rounded border border-sky-500/35 bg-sky-500/15 px-2.5 py-0.5 text-sky-200">
                  Real NSS Benchmarks:{" "}
                  {String(adversarial.n_real_benchmarks_passed ?? 0)}/
                  {String(adversarial.n_real_benchmarks ?? 0)} PASS (
                  {pct(adversarial.real_benchmark_pass_rate)})
                </span>
              </div>
            </div>

            <div className="overflow-x-auto rounded-xl border border-slate-800/90 bg-[#0b111d]">
              <table className="w-full min-w-[760px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 bg-[#080d17] text-[11px] font-medium uppercase tracking-wider text-slate-400">
                    <th className="px-4 py-3">Adversarial Case</th>
                    <th className="px-4 py-3">Failure Mode</th>
                    <th className="px-4 py-3 text-right">Fitted P (d)</th>
                    <th className="px-4 py-3 text-right">Fitted a0 (mas)</th>
                    <th className="px-4 py-3">Failed Pillars</th>
                    <th className="px-4 py-3 text-right">Verdict</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {adversarialCases.map((c, idx) => {
                    const failed = Array.isArray(c.failed_pillars)
                      ? (c.failed_pillars as string[])
                      : [];
                    const rejected = Boolean(c.rejected);
                    return (
                      <tr
                        key={String(c.name ?? idx)}
                        className="hover:bg-slate-900/40"
                      >
                        <td className="font-mono-num px-4 py-3 font-medium text-slate-100 whitespace-nowrap">
                          {String(c.name ?? `case-${idx + 1}`)}
                        </td>
                        <td className="px-4 py-3 text-slate-400">
                          {String(c.description ?? "—")}
                        </td>
                        <td className="font-mono-num px-4 py-3 text-right text-slate-200">
                          {num(c.fitted_period_d, 2)}
                        </td>
                        <td className="font-mono-num px-4 py-3 text-right text-slate-200">
                          {num(c.fitted_a0_mas, 3)}
                        </td>
                        <td className="font-mono-num px-4 py-3 text-rose-300/90">
                          {failed.length > 0 ? failed.join(", ") : "—"}
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap">
                          <span
                            className={`rounded border px-2 py-0.5 font-mono-num text-[11px] font-medium ${
                              rejected
                                ? "border-emerald-500/35 bg-emerald-500/15 text-emerald-300"
                                : "border-rose-500/40 bg-rose-500/15 text-rose-200"
                            }`}
                          >
                            {rejected ? "REJECTED (FAIL)" : "LEAKED"}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        ) : null}

        {/* 3. Empirical FAR Calibration */}
        <section className="space-y-3">
          <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <h2 className="text-lg font-semibold tracking-tight text-slate-100">
                Empirical False Alarm Rate (FAR) Calibration
              </h2>
              <p className="text-xs text-slate-400">
                Monte Carlo null-hypothesis trials simulated on real Gaia DR4
                scan-law cadences and screened through identical vetting gates.
              </p>
            </div>
            {far ? (
              <div className="font-mono-num text-xs text-emerald-300">
                Overall: {String(far.n_false_positives ?? 0)} /{" "}
                {String(far.n_null ?? 0)} FP (FAR = {pct(far.empirical_far)},
                95% CL &lt; {pct(far.far_upper_95cl)})
              </div>
            ) : null}
          </div>

          {farByClass.length === 0 ? (
            <div className="rounded-xl border border-slate-800 bg-[#0b111d] p-6 text-xs text-slate-400">
              Empirical FAR table pending calibration run.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {farByClass.map(([clsName, stats]) => {
                const trials = Number(stats.n_trials ?? 0);
                const fp = Number(stats.n_false_positives ?? 0);
                const rate = trials > 0 ? fp / trials : 0;

                return (
                  <div
                    key={clsName}
                    className="rounded-xl border border-slate-800/90 bg-[#0b111d] p-4"
                  >
                    <div className="font-mono-num text-[11px] font-medium uppercase tracking-wider text-slate-400">
                      {clsName.replace(/_/g, " ")}
                    </div>
                    <div className="font-mono-num mt-2 text-2xl font-semibold text-emerald-300">
                      {pct(rate)}
                    </div>
                    <div className="font-mono-num mt-1 text-[11px] text-slate-400">
                      {fp} false positives / {trials} trials
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        {/* 3. Injection-Recovery Completeness */}
        <section className="space-y-4">
          <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <h2 className="text-lg font-semibold tracking-tight text-slate-100">
                Injection-Recovery Completeness
              </h2>
              <p className="text-xs text-slate-400">
                Synthetic Keplerian orbits injected into real Gaia DR4 cadences
                across period, eccentricity, and a0 / σ_AL bins.
              </p>
            </div>
            {completeness ? (
              <div className="font-mono-num text-xs text-sky-300">
                Overall: {String(completeness.n_recovered ?? 0)} /{" "}
                {String(completeness.n_injections ?? 0)} (
                {pct(completeness.overall)})
              </div>
            ) : null}
          </div>

          {/* Summary Pills by SNR and Period */}
          {bySnr.length > 0 || byPeriod.length > 0 ? (
            <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-800/90 bg-[#0b111d] p-4">
                <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Completeness by Signal-to-Noise (a0 / σ_AL)
                </div>
                <div className="grid grid-cols-3 gap-2">
                  {bySnr.map(([snrKey, rate]) => (
                    <div
                      key={snrKey}
                      className="rounded border border-slate-800 bg-[#080d17] p-2.5 text-center"
                    >
                      <div className="font-mono-num text-[11px] text-slate-400">
                        SNR {snrKey}
                      </div>
                      <div className="font-mono-num mt-1 text-base font-semibold text-slate-100">
                        {pct(rate)}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800/90 bg-[#0b111d] p-4">
                <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Completeness by Orbital Period
                </div>
                <div className="grid grid-cols-5 gap-2">
                  {byPeriod.map(([pKey, rate]) => (
                    <div
                      key={pKey}
                      className="rounded border border-slate-800 bg-[#080d17] p-2.5 text-center"
                    >
                      <div className="font-mono-num text-[11px] text-slate-400">
                        {pKey} d
                      </div>
                      <div className="font-mono-num mt-1 text-sm font-semibold text-slate-100">
                        {pct(rate)}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : null}

          {completenessCells.length > 0 ? (
            <div className="overflow-x-auto rounded-xl border border-slate-800/90 bg-[#0b111d]">
              <table className="w-full min-w-[640px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 bg-[#080d17] text-[11px] font-medium uppercase tracking-wider text-slate-400">
                    <th className="px-4 py-2.5">Period P (d)</th>
                    <th className="px-4 py-2.5">Eccentricity e</th>
                    <th className="px-4 py-2.5">a0 / σ_AL</th>
                    <th className="px-4 py-2.5 text-right">Recovered / N</th>
                    <th className="px-4 py-2.5 text-right">Completeness</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {completenessCells.map((c, idx) => {
                    const rate = Number(c.completeness ?? 0);
                    return (
                      <tr key={idx} className="hover:bg-slate-900/40">
                        <td className="font-mono-num px-4 py-2 text-slate-200">
                          {num(c.period_d, 0)}
                        </td>
                        <td className="font-mono-num px-4 py-2 text-slate-200">
                          {num(c.eccentricity, 2)}
                        </td>
                        <td className="font-mono-num px-4 py-2 text-slate-200">
                          {num(c.snr, 1)}
                        </td>
                        <td className="font-mono-num px-4 py-2 text-right text-slate-300">
                          {String(c.n_recovered ?? "—")} /{" "}
                          {String(c.n_trials ?? "—")}
                        </td>
                        <td className="px-4 py-2 text-right">
                          <span
                            className={`inline-block rounded border px-2 py-0.5 font-mono-num text-[11px] ${completenessColor(rate)}`}
                          >
                            {pct(rate)}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : null}
        </section>

        {/* 4. Methodology & Provenance */}
        <section className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="space-y-3 rounded-xl border border-slate-800/90 bg-[#0b111d] p-5 lg:col-span-2">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Methodology Summary
            </h2>
            {methodsMd ? (
              <div className="space-y-3">{renderMarkdownBlocks(methodsMd)}</div>
            ) : (
              <p className="text-xs text-slate-400">
                Methodology summary will appear here once generated.
              </p>
            )}
          </div>

          <div className="space-y-5 rounded-xl border border-slate-800/90 bg-[#0b111d] p-5">
            <div>
              <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
                Archival Provenance
              </h2>
              {dataRelease ? (
                <div className="space-y-2 text-xs">
                  <div className="flex justify-between gap-3 border-b border-slate-800/70 py-1.5">
                    <span className="text-slate-400">Data Release</span>
                    <span className="font-mono-num text-slate-100">
                      {String(dataRelease.release ?? "Gaia DR4")}
                    </span>
                  </div>
                  <div className="flex justify-between gap-3 border-b border-slate-800/70 py-1.5">
                    <span className="text-slate-400">Reference Frame</span>
                    <span className="font-mono-num text-slate-100">
                      {String(dataRelease.reference_frame ?? "—")}
                    </span>
                  </div>
                  <div className="flex justify-between gap-3 border-b border-slate-800/70 py-1.5">
                    <span className="text-slate-400">Epoch / Time Scale</span>
                    <span className="font-mono-num text-slate-100">
                      {String(dataRelease.reference_epoch ?? "—")} /{" "}
                      {String(dataRelease.time_scale ?? "—")}
                    </span>
                  </div>
                  {provenanceMeta.generated_utc ? (
                    <div className="flex justify-between gap-3 border-b border-slate-800/70 py-1.5">
                      <span className="text-slate-400">Generated (UTC)</span>
                      <span className="font-mono-num text-slate-100">
                        {String(provenanceMeta.generated_utc)}
                      </span>
                    </div>
                  ) : null}
                </div>
              ) : null}
            </div>

            {systematics ? (
              <div>
                <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Systematics Budget
                </h3>
                <div className="space-y-1.5 rounded-lg border border-slate-800 bg-[#080d17] p-3 text-xs">
                  <div className="flex justify-between gap-2">
                    <span className="text-slate-400">Parallax ZP σ_sys</span>
                    <span className="font-mono-num text-slate-100">
                      {num(systematics.parallax_sys_sigma_mas, 3)} mas
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-slate-400">Persp. accel (disc.)</span>
                    <span className="font-mono-num text-slate-100">
                      &lt;{" "}
                      {num(
                        systematics.perspective_accel_max_displacement_uas_discoveries,
                        2
                      )}{" "}
                      μas
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-slate-400">Persp. accel (bench.)</span>
                    <span className="font-mono-num text-slate-100">
                      &lt;{" "}
                      {num(
                        systematics.perspective_accel_max_displacement_uas_benchmarks,
                        2
                      )}{" "}
                      μas
                    </span>
                  </div>
                </div>
              </div>
            ) : null}

            {citations.length > 0 ? (
              <div>
                <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Bibliographic References ({citations.length})
                </h3>
                <ul className="space-y-1.5 text-[11px] text-slate-300">
                  {citations.map(([citeKey, entry]) => (
                    <li
                      key={citeKey}
                      className="rounded border border-slate-800/80 bg-[#080d17] px-2.5 py-1.5"
                    >
                      <span className="font-mono-num text-sky-300">
                        {citeKey}
                      </span>
                      {entry.year ? (
                        <span className="font-mono-num text-slate-400">
                          {" "}
                          ({String(entry.year)})
                        </span>
                      ) : null}
                      {entry.title ? (
                        <div className="mt-0.5 text-slate-400">
                          {String(entry.title).replace(/[{}]/g, "")}
                        </div>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        </section>
      </main>
    </div>
  );
}
