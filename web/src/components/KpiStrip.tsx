import type { CatalogSummary } from "@/lib/types";

interface KpiStripProps {
  summary: CatalogSummary;
  nssUnmodeledCount: number;
  sb1UpgradedCount: number;
}

export function KpiStrip({
  summary,
  nssUnmodeledCount,
  sb1UpgradedCount,
}: KpiStripProps) {
  const noveltyPct =
    summary.passed > 0
      ? ((summary.unpublishedInSimbad / summary.passed) * 100).toFixed(0)
      : "0";

  return (
    <section
      aria-label="Catalog overview metrics"
      className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5"
    >
      <div className="rounded-lg border border-slate-800/90 bg-[#0b111d] p-4">
        <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
          Catalog Targets
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="font-mono-num text-2xl font-semibold text-slate-100 sm:text-3xl">
            {summary.totalTargets}
          </span>
          <span className="text-xs text-slate-400">
            across {summary.totalNiches} niches
          </span>
        </div>
        <div className="mt-2 text-xs text-slate-500">
          <span className="font-mono-num text-slate-300">
            {summary.queuedTotal}
          </span>{" "}
          queued for DataLink
        </div>
      </div>

      <div className="rounded-lg border border-slate-800/90 bg-[#0b111d] p-4">
        <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
          Screened
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="font-mono-num text-2xl font-semibold text-slate-100 sm:text-3xl">
            {summary.screened}
          </span>
          <span className="font-mono-num text-xs text-slate-400">
            / {summary.totalTargets}
          </span>
        </div>
        <div className="mt-2 text-xs text-slate-500">
          <span className="font-mono-num text-emerald-400">
            {summary.passed}
          </span>{" "}
          passed ·{" "}
          <span className="font-mono-num text-slate-400">
            {summary.rejected}
          </span>{" "}
          rejected
        </div>
      </div>

      <div className="rounded-lg border border-amber-500/25 bg-[#0b111d] p-4">
        <div className="text-[11px] font-medium uppercase tracking-wider text-amber-300/90">
          Vetted Discoveries
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="font-mono-num text-2xl font-semibold text-amber-200 sm:text-3xl">
            {summary.passed}
          </span>
          <span className="text-xs text-slate-400">orbits</span>
        </div>
        <div className="mt-2 flex flex-wrap gap-x-2 gap-y-0.5 font-mono-num text-[11px]">
          <span className="text-amber-300">{summary.tiers.GOLD} GOLD</span>
          <span className="text-slate-600">·</span>
          <span className="text-sky-300">
            {summary.tiers.VERIFIED} VERIFIED
          </span>
          <span className="text-slate-600">·</span>
          <span className="text-violet-300">
            {summary.tiers.PROVISIONAL} PROV
          </span>
        </div>
      </div>

      <div className="rounded-lg border border-slate-800/90 bg-[#0b111d] p-4">
        <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
          Unpublished in SIMBAD
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="font-mono-num text-2xl font-semibold text-emerald-300 sm:text-3xl">
            {summary.unpublishedInSimbad}
          </span>
          <span className="font-mono-num text-xs text-slate-400">
            / {summary.passed} ({noveltyPct}%)
          </span>
        </div>
        <div className="mt-2 text-xs text-slate-500">
          No prior binary classification
        </div>
      </div>

      <div className="col-span-2 rounded-lg border border-slate-800/90 bg-[#0b111d] p-4 sm:col-span-1">
        <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
          Vetting Status
        </div>
        <div className="mt-2 flex items-center gap-2">
          <span className="inline-block h-2 w-2 rounded-full bg-emerald-400" />
          <span className="font-mono-num text-lg font-semibold text-emerald-300 sm:text-xl">
            VERIFIED
          </span>
        </div>
        <div className="mt-2 font-mono-num text-[11px] text-slate-400">
          NSS 0-row: {nssUnmodeledCount} · SB1→Astro: {sb1UpgradedCount}
        </div>
      </div>
    </section>
  );
}
