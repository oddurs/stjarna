"use client";

import { useMemo, useState } from "react";
import { ArrowDownWideNarrow, ArrowUpNarrowWide, Search } from "lucide-react";
import type { Discovery, DiscoveryTier } from "@/lib/types";
import { formatClassification } from "@/lib/format";
import { DiscoveryCard } from "./DiscoveryCard";

type TierFilter = "ALL" | DiscoveryTier;
type SortKey = "default" | "period" | "eccentricity" | "m2" | "dbic_j" | "loto";

const TIER_RANK: Record<DiscoveryTier, number> = {
  GOLD: 0,
  VERIFIED: 1,
  PROVISIONAL: 2,
};

interface DiscoveryExplorerProps {
  discoveries: Discovery[];
}

export function DiscoveryExplorer({ discoveries }: DiscoveryExplorerProps) {
  const [tierFilter, setTierFilter] = useState<TierFilter>("ALL");
  const [nicheFilter, setNicheFilter] = useState<string>("ALL");
  const [classFilter, setClassFilter] = useState<string>("ALL");
  const [query, setQuery] = useState<string>("");
  const [sortKey, setSortKey] = useState<SortKey>("default");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [expandedIds, setExpandedIds] = useState<Set<string>>(() => {
    const first = discoveries[0]?.source_id;
    return first ? new Set([first]) : new Set();
  });

  const activeNiches = useMemo(() => {
    const set = new Set<string>();
    for (const d of discoveries) set.add(d.niche);
    return Array.from(set);
  }, [discoveries]);

  const activeClasses = useMemo(() => {
    const set = new Set<string>();
    for (const d of discoveries) set.add(d.classification);
    return Array.from(set);
  }, [discoveries]);

  const tierCounts = useMemo(() => {
    const counts: Record<TierFilter, number> = {
      ALL: discoveries.length,
      GOLD: 0,
      VERIFIED: 0,
      PROVISIONAL: 0,
    };
    for (const d of discoveries) {
      counts[d.tier] = (counts[d.tier] ?? 0) + 1;
    }
    return counts;
  }, [discoveries]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = discoveries.filter((d) => {
      if (tierFilter !== "ALL" && d.tier !== tierFilter) return false;
      if (nicheFilter !== "ALL" && d.niche !== nicheFilter) return false;
      if (classFilter !== "ALL" && d.classification !== classFilter) return false;
      if (q) {
        const haystack = [
          d.designation ?? "",
          d.custom_name ?? "",
          d.source_id,
          d.simbad_id ?? "",
          d.classification,
          d.niche,
          d.mode,
          d.tier,
        ]
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(q)) return false;
      }
      return true;
    });

    const sorted = [...list].sort((a, b) => {
      if (sortKey === "default") {
        const rankDiff = TIER_RANK[a.tier] - TIER_RANK[b.tier];
        if (rankDiff !== 0) return rankDiff;
        return b.dbic_vs_jerk - a.dbic_vs_jerk;
      }

      const dir = sortDir === "asc" ? 1 : -1;
      const getVal = (item: Discovery): number => {
        switch (sortKey) {
          case "period":
            return item.period;
          case "eccentricity":
            return item.eccentricity;
          case "m2":
            return item.m2 ?? -1;
          case "dbic_j":
            return item.dbic_vs_jerk;
          case "loto":
            return item.loto_max_sigma ?? Number.POSITIVE_INFINITY;
          default:
            return 0;
        }
      };

      const va = getVal(a);
      const vb = getVal(b);
      return (va - vb) * dir;
    });

    return sorted;
  }, [discoveries, tierFilter, nicheFilter, classFilter, query, sortKey, sortDir]);

  const toggleId = (id: string) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const allExpanded =
    filtered.length > 0 && filtered.every((d) => expandedIds.has(d.source_id));

  const toggleAll = () => {
    if (allExpanded) {
      setExpandedIds(new Set());
    } else {
      setExpandedIds(new Set(filtered.map((d) => d.source_id)));
    }
  };

  return (
    <section aria-label="Interactive discovery explorer" className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-slate-100">
            Vetted Orbital Discoveries
          </h2>
          <p className="text-xs text-slate-400">
            Click any source to inspect full orbital elements, vetting metrics,
            and multi-panel diagnostic plots.
          </p>
        </div>
        <button
          type="button"
          onClick={toggleAll}
          className="self-start rounded-md border border-slate-700/80 bg-[#0b111d] px-3 py-1.5 text-xs font-medium text-slate-300 transition-colors hover:border-slate-600 hover:text-slate-100 sm:self-auto"
        >
          {allExpanded ? "Collapse all plots" : "Expand all plots"}
        </button>
      </div>

      {/* Filter & Sort Controls */}
      <div className="rounded-xl border border-slate-800/90 bg-[#0b111d] p-3.5 sm:p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          {/* Tier Pills */}
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-[11px] font-medium uppercase tracking-wider text-slate-500">
              Tier
            </span>
            {(["ALL", "GOLD", "VERIFIED", "PROVISIONAL"] as TierFilter[]).map(
              (tier) => {
                const active = tierFilter === tier;
                return (
                  <button
                    key={tier}
                    type="button"
                    onClick={() => setTierFilter(tier)}
                    className={`rounded-md border px-2.5 py-1 font-mono-num text-xs transition-colors ${
                      active
                        ? "border-sky-400/60 bg-sky-500/15 text-sky-200"
                        : "border-slate-800 bg-[#080d17] text-slate-400 hover:border-slate-700 hover:text-slate-200"
                    }`}
                  >
                    {tier} ({tierCounts[tier]})
                  </button>
                );
              }
            )}
          </div>

          {/* Niche Pills */}
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-[11px] font-medium uppercase tracking-wider text-slate-500">
              Niche
            </span>
            {["ALL", ...activeNiches].map((niche) => {
              const active = nicheFilter === niche;
              return (
                <button
                  key={niche}
                  type="button"
                  onClick={() => setNicheFilter(niche)}
                  className={`rounded-md border px-2.5 py-1 font-mono-num text-xs transition-colors ${
                    active
                      ? "border-sky-400/60 bg-sky-500/15 text-sky-200"
                      : "border-slate-800 bg-[#080d17] text-slate-400 hover:border-slate-700 hover:text-slate-200"
                  }`}
                >
                  {niche}
                </button>
              );
            })}
          </div>
        </div>

        {/* Companion Class Pills */}
        <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-slate-800/70 pt-3">
          <span className="mr-1 text-[11px] font-medium uppercase tracking-wider text-slate-500">
            Class
          </span>
          {["ALL", ...activeClasses].map((cls) => {
            const active = classFilter === cls;
            return (
              <button
                key={cls}
                type="button"
                onClick={() => setClassFilter(cls)}
                className={`rounded-md border px-2.5 py-1 text-xs transition-colors ${
                  active
                    ? "border-sky-400/60 bg-sky-500/15 text-sky-200"
                    : "border-slate-800 bg-[#080d17] text-slate-400 hover:border-slate-700 hover:text-slate-200"
                }`}
              >
                {cls === "ALL" ? "ALL" : formatClassification(cls)}
              </button>
            );
          })}
        </div>

        {/* Search & Sort Row */}
        <div className="mt-3 flex flex-col gap-2.5 border-t border-slate-800/80 pt-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1 sm:max-w-md">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search BH-001, Source ID, custom name, SIMBAD, or class..."
              aria-label="Search discoveries"
              className="w-full rounded-md border border-slate-800 bg-[#080d17] py-1.5 pr-3 pl-8 text-xs text-slate-100 placeholder:text-slate-500 focus:border-sky-500/60 focus:outline-none"
            />
          </div>

          <div className="flex items-center gap-2">
            <label
              htmlFor="sort-select"
              className="text-[11px] font-medium uppercase tracking-wider text-slate-500"
            >
              Sort
            </label>
            <select
              id="sort-select"
              value={sortKey}
              onChange={(e) => {
                const next = e.target.value as SortKey;
                setSortKey(next);
                setSortDir(next === "loto" ? "asc" : "desc");
              }}
              className="rounded-md border border-slate-800 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-200 focus:border-sky-500/60 focus:outline-none"
            >
              <option value="default">Tier &amp; dBIC_j</option>
              <option value="period">Period (P)</option>
              <option value="eccentricity">Eccentricity (e)</option>
              <option value="m2">Companion Mass (M2)</option>
              <option value="dbic_j">dBIC_j (vs jerk)</option>
              <option value="loto">LOTO σ</option>
            </select>
            {sortKey !== "default" ? (
              <button
                type="button"
                onClick={() =>
                  setSortDir((prev) => (prev === "asc" ? "desc" : "asc"))
                }
                title={`Sort ${sortDir === "asc" ? "ascending" : "descending"}`}
                className="inline-flex items-center gap-1 rounded-md border border-slate-800 bg-[#080d17] px-2.5 py-1.5 text-xs text-slate-300 hover:border-slate-700 hover:text-slate-100"
              >
                {sortDir === "asc" ? (
                  <>
                    <ArrowUpNarrowWide className="h-3.5 w-3.5" />
                    <span>Asc</span>
                  </>
                ) : (
                  <>
                    <ArrowDownWideNarrow className="h-3.5 w-3.5" />
                    <span>Desc</span>
                  </>
                )}
              </button>
            ) : null}
          </div>
        </div>
      </div>

      {/* Results Count */}
      <div className="flex items-center justify-between text-xs text-slate-400">
        <span>
          Showing{" "}
          <span className="font-mono-num text-slate-200">{filtered.length}</span>{" "}
          of{" "}
          <span className="font-mono-num text-slate-200">
            {discoveries.length}
          </span>{" "}
          vetted discoveries
        </span>
      </div>

      {/* Cards List */}
      {filtered.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-[#0b111d] p-8 text-center text-sm text-slate-400">
          No discoveries match the current filters.
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map((d) => (
            <DiscoveryCard
              key={d.source_id}
              discovery={d}
              expanded={expandedIds.has(d.source_id)}
              onToggle={() => toggleId(d.source_id)}
            />
          ))}
        </div>
      )}
    </section>
  );
}
