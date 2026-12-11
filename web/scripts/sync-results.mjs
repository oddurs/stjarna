import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(__dirname, "..");
const repoRoot = path.resolve(webRoot, "..");

const resultsJsonPath = path.join(repoRoot, "results", "discoveries.json");
const resultsPlotsDir = path.join(repoRoot, "results", "plots");
const outDataDir = path.join(webRoot, "src", "data");
const outDataPath = path.join(outDataDir, "discoveries.generated.json");
const outPlotsDir = path.join(webRoot, "public", "plots");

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

function parsePythonJson(rawText) {
  const sanitized = rawText
    // Preserve 64-bit Gaia DR4 source_id integers without IEEE-754 precision loss.
    .replace(/"source_id"\s*:\s*(\d+)/g, '"source_id": "$1"')
    // Convert Python's non-standard JSON Infinity/NaN literals into explicit strings.
    .replace(/:\s*(-?Infinity|NaN)\b/g, (_, token) => `: "${token}"`);
  return JSON.parse(sanitized);
}

function main() {
  if (!fs.existsSync(resultsJsonPath)) {
    throw new Error(`Missing pipeline output: ${resultsJsonPath}`);
  }

  const rawText = fs.readFileSync(resultsJsonPath, "utf8");
  const parsed = parsePythonJson(rawText);

  const discoveries = (parsed.discoveries ?? []).map((item) => ({
    ...item,
    source_id: String(item.source_id),
    plot_url: `/plots/${item.source_id}.svg`,
  }));

  const rejected = (parsed.rejected ?? []).map((item) => ({
    ...item,
    source_id: String(item.source_id),
  }));

  const queuedMap = parsed.summary?.queued ?? {};
  const nicheStats = new Map();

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

  const niches = Array.from(nicheStats.values()).map((n) => {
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

  const latestFittedAt = [...discoveries, ...rejected]
    .map((x) => x.fitted_at)
    .filter(Boolean)
    .sort()
    .at(-1) ?? null;

  const payload = {
    latestFittedAt,
    summary: {
      totalTargets,
      totalNiches: niches.length,
      screened: Number(parsed.summary?.screened ?? discoveries.length + rejected.length),
      passed: Number(parsed.summary?.passed ?? discoveries.length),
      rejected: Number(parsed.summary?.rejected ?? rejected.length),
      queuedTotal,
      unpublishedInSimbad,
      tiers: {
        GOLD: Number(parsed.summary?.tiers?.GOLD ?? 0),
        VERIFIED: Number(parsed.summary?.tiers?.VERIFIED ?? 0),
        PROVISIONAL: Number(parsed.summary?.tiers?.PROVISIONAL ?? 0),
      },
      queued: queuedMap,
    },
    niches,
    discoveries,
    rejected,
  };

  fs.mkdirSync(outDataDir, { recursive: true });
  fs.writeFileSync(outDataPath, JSON.stringify(payload, null, 2) + "\n", "utf8");

  fs.mkdirSync(outPlotsDir, { recursive: true });
  for (const existing of fs.readdirSync(outPlotsDir)) {
    if (existing.endsWith(".svg")) {
      fs.unlinkSync(path.join(outPlotsDir, existing));
    }
  }

  let copiedPlots = 0;
  if (fs.existsSync(resultsPlotsDir)) {
    for (const file of fs.readdirSync(resultsPlotsDir)) {
      if (file.endsWith(".svg")) {
        fs.copyFileSync(
          path.join(resultsPlotsDir, file),
          path.join(outPlotsDir, file)
        );
        copiedPlots += 1;
      }
    }
  }

  for (const d of discoveries) {
    const svgPath = path.join(outPlotsDir, `${d.source_id}.svg`);
    if (!fs.existsSync(svgPath)) {
      throw new Error(`Missing synced SVG for discovery ${d.source_id}: ${svgPath}`);
    }
  }

  console.log(
    `[sync-results] synced ${discoveries.length} discoveries, ${rejected.length} rejected, ${niches.length} niches (${totalTargets} total targets), ${copiedPlots} SVG plots.`
  );
}

main();
