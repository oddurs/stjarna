"use client";

import { useState } from "react";
import Link from "next/link";
import { RefreshCw } from "lucide-react";
import type { CatalogPayload } from "@/lib/types";
import { KpiStrip } from "./KpiStrip";
import { ExportBar } from "./ExportBar";
import { DiscoveryExplorer } from "./DiscoveryExplorer";
import { NichePipelineSection } from "./NicheBreakdown";

interface CatalogShellProps {
  initialCatalog: CatalogPayload;
}

export function CatalogShell({ initialCatalog }: CatalogShellProps) {
  const [catalog, setCatalog] = useState<CatalogPayload>(initialCatalog);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState<string | null>(null);

  const nssUnmodeledCount = catalog.discoveries.filter(
    (d) => d.nss_verified
  ).length;
  const sb1UpgradedCount = catalog.discoveries.length - nssUnmodeledCount;

  const handleRefresh = async () => {
    setRefreshing(true);
    setRefreshError(null);
    try {
      const res = await fetch("/api/discoveries", { cache: "no-store" });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }
      const next = (await res.json()) as CatalogPayload;
      setCatalog(next);
    } catch (err) {
      setRefreshError(
        err instanceof Error ? err.message : "Failed to refresh data"
      );
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Observatory Header */}
      <header className="mb-8 border-b border-slate-800/90 pb-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <div className="flex items-center gap-2.5">
              <span className="inline-block h-2.5 w-2.5 rounded-full bg-sky-400 shadow-[0_0_10px_rgba(56,189,248,0.75)]" />
              <span className="font-mono-num text-xs font-medium uppercase tracking-[0.2em] text-sky-300">
                Gaia DR4 Orbital Catalog
              </span>
            </div>
            <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-50 sm:text-3xl">
              Stjarna
            </h1>
            <p className="mt-1 max-w-2xl text-sm text-slate-400">
              Verified astrometric, joint-RV, and hierarchical-triple orbital
              discoveries vetted with TUWE, dBIC against acceleration/jerk
              models, leave-one-transit-out stability, and NSS/SIMBAD
              cross-checks.
            </p>
          </div>
          <div className="flex flex-col items-start gap-2 text-xs text-slate-400 sm:items-end">
            <div className="flex flex-wrap items-center gap-2">
              <nav aria-label="Primary navigation" className="flex flex-wrap items-center gap-1.5">
                <Link
                  href="/"
                  className="rounded border border-sky-500/40 bg-sky-500/10 px-2.5 py-1 text-[11px] font-medium text-sky-200"
                >
                  Catalog
                </Link>
                <Link
                  href="/methods"
                  className="rounded border border-slate-700/80 bg-[#0b111d] px-2.5 py-1 text-[11px] font-medium text-slate-300 transition-colors hover:border-sky-500/50 hover:text-sky-200"
                >
                  Methods &amp; Calibration
                </Link>
                <Link
                  href="/paper"
                  className="rounded border border-slate-700/80 bg-[#0b111d] px-2.5 py-1 text-[11px] font-medium text-slate-300 transition-colors hover:border-sky-500/50 hover:text-sky-200"
                >
                  Paper Preview
                </Link>
                <Link
                  href="/submission"
                  className="rounded border border-slate-700/80 bg-[#0b111d] px-2.5 py-1 text-[11px] font-medium text-slate-300 transition-colors hover:border-sky-500/50 hover:text-sky-200"
                >
                  Submission Bundle
                </Link>
              </nav>
              <span className="font-mono-num rounded border border-slate-800 bg-[#0b111d] px-2.5 py-1 text-[11px] text-slate-300">
                Latest fit: {catalog.latestFittedAt ?? "—"}
              </span>
              <button
                type="button"
                onClick={handleRefresh}
                disabled={refreshing}
                className="inline-flex items-center gap-1.5 rounded border border-slate-700/80 bg-[#0b111d] px-2.5 py-1 text-[11px] font-medium text-slate-300 transition-colors hover:border-sky-500/50 hover:text-sky-200 disabled:opacity-60"
              >
                <RefreshCw
                  className={`h-3 w-3 ${refreshing ? "animate-spin" : ""}`}
                />
                <span>{refreshing ? "Refreshing..." : "Refresh Data"}</span>
              </button>
            </div>
            <span className="font-mono-num text-[11px] text-slate-500">
              Live feed: /api/discoveries
              {refreshError ? ` · error: ${refreshError}` : ""}
            </span>
          </div>
        </div>
      </header>

      <main className="space-y-8">
        <KpiStrip
          summary={catalog.summary}
          nssUnmodeledCount={nssUnmodeledCount}
          sb1UpgradedCount={sb1UpgradedCount}
        />

        <ExportBar />

        <DiscoveryExplorer discoveries={catalog.discoveries} />

        <NichePipelineSection
          niches={catalog.niches}
          rejected={catalog.rejected}
        />
      </main>

      <footer className="mt-14 border-t border-slate-800/80 pt-6 text-xs text-slate-500">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <span>
            Stjarna · Gaia DR4 Epoch Astrometry &amp; Radial-Velocity Discovery
            Engine
          </span>
          <span className="font-mono-num">
            {catalog.summary.passed} vetted / {catalog.summary.screened}{" "}
            screened / {catalog.summary.totalTargets} targets
          </span>
        </div>
      </footer>
    </div>
  );
}
