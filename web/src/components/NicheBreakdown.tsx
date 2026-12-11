"use client";

import { useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import type { NicheBreakdown, RejectedCandidate } from "@/lib/types";
import { NICHE_DESCRIPTIONS, fmtNum } from "@/lib/format";

interface NichePipelineSectionProps {
  niches: NicheBreakdown[];
  rejected: RejectedCandidate[];
}

export function NichePipelineSection({
  niches,
  rejected,
}: NichePipelineSectionProps) {
  const [showRejected, setShowRejected] = useState(false);

  const totals = niches.reduce(
    (acc, n) => ({
      total: acc.total + n.total,
      screened: acc.screened + n.screened,
      passed: acc.passed + n.passed,
      rejected: acc.rejected + n.rejected,
      queued: acc.queued + n.queued,
    }),
    { total: 0, screened: 0, passed: 0, rejected: 0, queued: 0 }
  );

  return (
    <section aria-label="Niche pipeline breakdown" className="space-y-4">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-slate-100">
            Niche Pipeline Breakdown
          </h2>
          <p className="text-xs text-slate-400">
            Screening progress across all {niches.length} Gaia DR4 search niches
            ({totals.total} targets total).
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-sm bg-emerald-400" />
            Passed
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-sm bg-rose-400/75" />
            Rejected
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-sm bg-slate-600" />
            Queued
          </span>
        </div>
      </div>

      <div className="overflow-x-auto rounded-xl border border-slate-800/90 bg-[#0b111d]">
        <table className="w-full min-w-[680px] border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-slate-800 bg-[#080d17] text-[11px] font-medium uppercase tracking-wider text-slate-400">
              <th className="px-4 py-3">Niche</th>
              <th className="px-4 py-3 text-right">Total</th>
              <th className="px-4 py-3 text-right">Screened</th>
              <th className="px-4 py-3 text-right">Passed</th>
              <th className="px-4 py-3 text-right">Rejected</th>
              <th className="px-4 py-3 text-right">Queued</th>
              <th className="w-48 px-4 py-3">Pipeline Progress</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {niches.map((n) => {
              const denom = Math.max(n.total, 1);
              const passedPct = (n.passed / denom) * 100;
              const rejectedPct = (n.rejected / denom) * 100;
              const queuedPct = (n.queued / denom) * 100;

              return (
                <tr
                  key={n.name}
                  className="transition-colors hover:bg-slate-900/40"
                >
                  <td className="px-4 py-3">
                    <div className="font-mono-num font-medium text-slate-100">
                      {n.name}
                    </div>
                    <div className="mt-0.5 text-[11px] text-slate-500">
                      {NICHE_DESCRIPTIONS[n.name] ?? "Gaia DR4 search sample"}
                    </div>
                  </td>
                  <td className="font-mono-num px-4 py-3 text-right text-slate-200">
                    {n.total}
                  </td>
                  <td className="font-mono-num px-4 py-3 text-right text-slate-300">
                    {n.screened}
                  </td>
                  <td className="font-mono-num px-4 py-3 text-right font-medium text-emerald-300">
                    {n.passed}
                  </td>
                  <td className="font-mono-num px-4 py-3 text-right text-rose-300/80">
                    {n.rejected}
                  </td>
                  <td className="font-mono-num px-4 py-3 text-right text-slate-400">
                    {n.queued}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex h-2 w-full overflow-hidden rounded-full bg-slate-800">
                      {passedPct > 0 ? (
                        <div
                          style={{ width: `${passedPct}%` }}
                          className="bg-emerald-400"
                          title={`Passed: ${n.passed}`}
                        />
                      ) : null}
                      {rejectedPct > 0 ? (
                        <div
                          style={{ width: `${rejectedPct}%` }}
                          className="bg-rose-400/75"
                          title={`Rejected: ${n.rejected}`}
                        />
                      ) : null}
                      {queuedPct > 0 ? (
                        <div
                          style={{ width: `${queuedPct}%` }}
                          className="bg-slate-600"
                          title={`Queued: ${n.queued}`}
                        />
                      ) : null}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
          <tfoot>
            <tr className="border-t border-slate-700/80 bg-[#080d17] font-mono-num text-xs font-semibold text-slate-100">
              <td className="px-4 py-3 font-sans">Total ({niches.length} niches)</td>
              <td className="px-4 py-3 text-right">{totals.total}</td>
              <td className="px-4 py-3 text-right">{totals.screened}</td>
              <td className="px-4 py-3 text-right text-emerald-300">
                {totals.passed}
              </td>
              <td className="px-4 py-3 text-right text-rose-300/80">
                {totals.rejected}
              </td>
              <td className="px-4 py-3 text-right text-slate-400">
                {totals.queued}
              </td>
              <td className="px-4 py-3 text-[11px] font-normal text-slate-400">
                {((totals.screened / Math.max(totals.total, 1)) * 100).toFixed(
                  1
                )}
                % screened
              </td>
            </tr>
          </tfoot>
        </table>
      </div>

      {/* Collapsible Rejected Candidates Audit Log */}
      <div className="rounded-xl border border-slate-800/90 bg-[#0b111d]">
        <button
          type="button"
          onClick={() => setShowRejected((prev) => !prev)}
          aria-expanded={showRejected}
          className="flex w-full items-center justify-between px-4 py-3 text-left text-xs font-medium text-slate-300 hover:text-slate-100"
        >
          <span>
            Rejected Candidates Audit Log ({rejected.length} screened targets
            filtered by vetting gates)
          </span>
          {showRejected ? (
            <ChevronUp className="h-4 w-4 text-slate-400" />
          ) : (
            <ChevronDown className="h-4 w-4 text-slate-400" />
          )}
        </button>

        {showRejected ? (
          <div className="overflow-x-auto border-t border-slate-800/80">
            <table className="w-full min-w-[720px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 bg-[#080d17] text-[11px] uppercase tracking-wider text-slate-500">
                  <th className="px-4 py-2.5">Source ID</th>
                  <th className="px-4 py-2.5">Niche</th>
                  <th className="px-4 py-2.5 text-right">P (d)</th>
                  <th className="px-4 py-2.5 text-right">a0/err</th>
                  <th className="px-4 py-2.5 text-right">dBIC_s</th>
                  <th className="px-4 py-2.5 text-right">dBIC_j</th>
                  <th className="px-4 py-2.5">Rejection Gates</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {rejected.map((r) => (
                  <tr key={r.source_id} className="hover:bg-slate-900/40">
                    <td className="font-mono-num px-4 py-2 text-slate-200">
                      {r.source_id}
                    </td>
                    <td className="font-mono-num px-4 py-2 text-slate-400">
                      {r.niche}
                    </td>
                    <td className="font-mono-num px-4 py-2 text-right text-slate-300">
                      {fmtNum(r.period, 2)}
                    </td>
                    <td className="font-mono-num px-4 py-2 text-right text-slate-300">
                      {fmtNum(r.significance, 1)}
                    </td>
                    <td className="font-mono-num px-4 py-2 text-right text-slate-300">
                      {fmtNum(r.dbic_vs_single, 1)}
                    </td>
                    <td className="font-mono-num px-4 py-2 text-right text-slate-300">
                      {fmtNum(r.dbic_vs_jerk, 1)}
                    </td>
                    <td className="font-mono-num px-4 py-2 text-[11px] text-rose-300/80">
                      {r.reasons.join(", ")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>
    </section>
  );
}
