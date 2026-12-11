import fs from "node:fs";
import path from "node:path";
import type {
  CatalogPayload,
  Discovery,
  NicheBreakdown,
  RejectedCandidate,
} from "./types";

const NICHE_ORDER = [
  "hunt_v2",
  "hunt_sb1_compact",
  "hunt_unmodeled_rv_astro",
  "hunt_wd_companion",
  "hunt_mdwarf_planet",
  "hunt_metal_poor_giant",
  "candidates",
  "hunt_accel",
  "hunt_exoplanet",
  "hunt_halo_bh",
  "hunt_dark",
];

const SOURCE_ID_REGEX = /^\d+$/;

function resolveResultsDir(): string {
  const candidates = [
    path.resolve(process.cwd(), "..", "results"),
    path.resolve(process.cwd(), "results"),
  ];
  for (const dir of candidates) {
    if (fs.existsSync(path.join(dir, "discoveries.json"))) {
      return dir;
    }
  }
  return candidates[0];
}

export function isValidSourceId(sourceId: string): boolean {
  return SOURCE_ID_REGEX.test(sourceId);
}

function parsePythonJson(rawText: string): Record<string, unknown> {
  const sanitized = rawText
    // Preserve 64-bit Gaia DR4 source_id integers without IEEE-754 precision loss.
    .replace(/"source_id"\s*:\s*(\d+)/g, '"source_id": "$1"')
    // Convert Python's non-standard JSON Infinity/NaN literals into explicit strings.
    .replace(/:\s*(-?Infinity|NaN)\b/g, (_, token: string) => `: "${token}"`);
  return JSON.parse(sanitized) as Record<string, unknown>;
}

export function loadLiveCatalog(): CatalogPayload {
  const resultsDir = resolveResultsDir();
  const jsonPath = path.join(resultsDir, "discoveries.json");

  if (!fs.existsSync(jsonPath)) {
    throw new Error(`Missing pipeline output: ${jsonPath}`);
  }

  const rawText = fs.readFileSync(jsonPath, "utf8");
  const parsed = parsePythonJson(rawText);

  const rawDiscoveries = Array.isArray(parsed.discoveries)
    ? (parsed.discoveries as Record<string, unknown>[])
    : [];
  const rawRejected = Array.isArray(parsed.rejected)
    ? (parsed.rejected as Record<string, unknown>[])
    : [];
  const rawSummary = (parsed.summary ?? {}) as Record<string, unknown>;
  const queuedMap = (rawSummary.queued ?? {}) as Record<string, number>;
  const rawTiers = (rawSummary.tiers ?? {}) as Record<string, number>;

  const discoveries: Discovery[] = rawDiscoveries.map((item) => {
    const sourceId = String(item.source_id);
    return {
      ...(item as unknown as Discovery),
      source_id: sourceId,
      plot_url: `/api/plots/${sourceId}`,
    };
  });

  const rejected: RejectedCandidate[] = rawRejected.map((item) => ({
    ...(item as unknown as RejectedCandidate),
    source_id: String(item.source_id),
  }));

  const nicheStats = new Map<
    string,
    { name: string; passed: number; rejected: number; queued: number }
  >();

  for (const name of NICHE_ORDER) {
    nicheStats.set(name, {
      name,
      passed: 0,
      rejected: 0,
      queued: Number(queuedMap[name] ?? 0),
    });
  }

  for (const [name, count] of Object.entries(queuedMap)) {
    if (!nicheStats.has(name)) {
      nicheStats.set(name, {
        name,
        passed: 0,
        rejected: 0,
        queued: Number(count ?? 0),
      });
    }
  }

  for (const d of discoveries) {
    const entry = nicheStats.get(d.niche) ?? {
      name: d.niche,
      passed: 0,
      rejected: 0,
      queued: 0,
    };
    entry.passed += 1;
    nicheStats.set(d.niche, entry);
  }

  for (const r of rejected) {
    const entry = nicheStats.get(r.niche) ?? {
      name: r.niche,
      passed: 0,
      rejected: 0,
      queued: 0,
    };
    entry.rejected += 1;
    nicheStats.set(r.niche, entry);
  }

  const niches: NicheBreakdown[] = Array.from(nicheStats.values()).map((n) => {
    const screened = n.passed + n.rejected;
    return {
      ...n,
      screened,
      total: screened + n.queued,
    };
  });

  const queuedTotal = niches.reduce((acc, n) => acc + n.queued, 0);
  const totalTargets = niches.reduce((acc, n) => acc + n.total, 0);
  const unpublishedInSimbad = discoveries.filter(
    (d) => d.simbad_known_binary === false
  ).length;

  const latestFittedAt =
    [...discoveries, ...rejected]
      .map((x) => (x as { fitted_at?: string }).fitted_at)
      .filter((v): v is string => Boolean(v))
      .sort()
      .at(-1) ?? null;

  return {
    latestFittedAt,
    loadedAt: new Date().toISOString(),
    summary: {
      totalTargets,
      totalNiches: niches.length,
      screened: Number(
        rawSummary.screened ?? discoveries.length + rejected.length
      ),
      passed: Number(rawSummary.passed ?? discoveries.length),
      rejected: Number(rawSummary.rejected ?? rejected.length),
      queuedTotal,
      unpublishedInSimbad,
      tiers: {
        GOLD: Number(rawTiers.GOLD ?? 0),
        VERIFIED: Number(rawTiers.VERIFIED ?? 0),
        PROVISIONAL: Number(rawTiers.PROVISIONAL ?? 0),
      },
      queued: queuedMap,
    },
    niches,
    discoveries,
    rejected,
  };
}

export function getLiveDiscoveryById(sourceId: string): Discovery | null {
  if (!isValidSourceId(sourceId)) return null;
  const catalog = loadLiveCatalog();
  return catalog.discoveries.find((d) => d.source_id === sourceId) ?? null;
}

export function readLivePlotSvg(sourceId: string): string | null {
  if (!isValidSourceId(sourceId)) return null;
  const resultsDir = resolveResultsDir();
  const plotsDir = path.resolve(resultsDir, "plots");
  const targetPath = path.resolve(plotsDir, `${sourceId}.svg`);

  // Ensure resolved path remains strictly inside results/plots/.
  if (!targetPath.startsWith(plotsDir + path.sep)) {
    return null;
  }
  if (!fs.existsSync(targetPath)) {
    return null;
  }
  return fs.readFileSync(targetPath, "utf8");
}
