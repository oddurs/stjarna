import type { Discovery, NumericOrSpecial } from "./types";

export function fmtNum(val: number | null | undefined, digits = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return val.toFixed(digits);
}

export function fmtValErr(
  val: number | null | undefined,
  err: number | null | undefined,
  digits = 2,
  unit = ""
): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  const suffix = unit ? ` ${unit}` : "";
  if (err === null || err === undefined || Number.isNaN(err)) {
    return `${val.toFixed(digits)}${suffix}`;
  }
  return `${val.toFixed(digits)} ± ${err.toFixed(digits)}${suffix}`;
}

export function fmtMass(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  if (val < 0.1) return val.toFixed(4);
  if (val < 1) return val.toFixed(3);
  return val.toFixed(2);
}

export function fmtMassFunction(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  if (val < 0.001) return val.toExponential(2);
  if (val < 0.01) return val.toFixed(5);
  return val.toFixed(4);
}

export function fmtAliasDbic(val: NumericOrSpecial): string {
  if (val === "Infinity") return "∞";
  if (val === "-Infinity") return "-∞";
  if (val === "NaN" || val === null || val === undefined) return "—";
  return val.toFixed(1);
}

export function formatClassification(cls: string): string {
  const map: Record<string, string> = {
    stellar_or_wd_binary: "Stellar / WD Binary",
    hierarchical_triple: "Hierarchical Triple",
    dark_companion: "Dark Companion",
    dark_compact_candidate: "Dark Compact Candidate",
    double_degenerate_wd_candidate: "Double-Degenerate WD",
    wd_substellar_candidate: "WD Substellar",
    exoplanet_candidate: "Exoplanet Candidate",
    brown_dwarf_candidate: "Brown Dwarf Candidate",
  };
  return map[cls] ?? cls.replace(/_/g, " ");
}

export function getClassificationBadgeClass(cls: string): string {
  const map: Record<string, string> = {
    dark_compact_candidate:
      "border-cyan-400/45 bg-cyan-500/15 text-cyan-200",
    double_degenerate_wd_candidate:
      "border-indigo-400/45 bg-indigo-500/15 text-indigo-200",
    wd_substellar_candidate:
      "border-fuchsia-400/45 bg-fuchsia-500/15 text-fuchsia-200",
    exoplanet_candidate:
      "border-emerald-400/45 bg-emerald-500/15 text-emerald-200",
    brown_dwarf_candidate:
      "border-orange-400/45 bg-orange-500/15 text-orange-200",
    hierarchical_triple:
      "border-violet-400/40 bg-violet-500/15 text-violet-200",
  };
  return map[cls] ?? "border-slate-800 bg-[#080d17] text-slate-300";
}

export function formatMode(mode: string): string {
  const map: Record<string, string> = {
    joint: "Joint Astro+RV",
    triple: "Orbit + Accel (Triple)",
    astro: "Astrometry",
  };
  return map[mode] ?? mode;
}

export function formatSimbadBadge(d: Discovery): {
  label: string;
  isNew: boolean;
  detail: string | null;
} {
  const cleanId = d.simbad_id ? d.simbad_id.replace(/\s+/g, " ").trim() : "";
  const otype = d.simbad_otype ? d.simbad_otype.trim() : "";
  const sp = d.simbad_sp_type ? d.simbad_sp_type.trim() : "";

  if (d.simbad_known_binary) {
    const meta = [otype, sp].filter(Boolean).join(", ");
    return {
      label: cleanId ? `SIMBAD: ${cleanId}` : "SIMBAD: Known Binary",
      isNew: false,
      detail: meta || null,
    };
  }

  const detail = cleanId
    ? `${cleanId}${otype ? ` (${otype})` : ""}${sp ? ` · ${sp}` : ""}`
    : "No SIMBAD match";

  return {
    label: "SIMBAD: NEW",
    isNew: true,
    detail,
  };
}

export function formatNssBadge(d: Discovery): {
  label: string;
  isUnmodeled: boolean;
} {
  const pub = d.verification?.nss_status?.publication_status;
  if (pub) {
    const map: Record<string, { label: string; isUnmodeled: boolean }> = {
      UNMODELED: { label: "UNMODELED", isUnmodeled: true },
      SB1_UPGRADED: { label: "SB1→ASTRO", isUnmodeled: false },
      ACCEL_UPGRADED: { label: "ACCEL→ORBIT", isUnmodeled: false },
      PUBLISHED_ASTRO: { label: "PUBLISHED ASTRO", isUnmodeled: false },
      VIM_FLAGGED: { label: "VIM FLAGGED", isUnmodeled: false },
    };
    if (map[pub]) return map[pub];
  }
  if (d.nss_verified) {
    return { label: "UNMODELED", isUnmodeled: true };
  }
  return { label: "SB1→ASTRO", isUnmodeled: false };
}

export function getSimbadUrl(d: Discovery): { url: string; label: string } {
  const cleanId = d.simbad_id ? d.simbad_id.replace(/\s+/g, " ").trim() : "";
  if (cleanId) {
    return {
      url: `https://simbad.harvard.edu/simbad/sim-id?Ident=${encodeURIComponent(cleanId)}`,
      label: `SIMBAD: ${cleanId}`,
    };
  }
  const ra = d.metadata?.ra;
  const dec = d.metadata?.dec;
  if (typeof ra === "number" && typeof dec === "number") {
    const sign = dec >= 0 ? "+" : "";
    return {
      url: `https://simbad.harvard.edu/simbad/sim-coo?Coord=${encodeURIComponent(`${ra.toFixed(6)} ${sign}${dec.toFixed(6)}`)}&Radius=10&Radius.unit=arcsec`,
      label: "SIMBAD: Sky Cone (10\")",
    };
  }
  return {
    url: `https://simbad.harvard.edu/simbad/sim-id?Ident=${encodeURIComponent(`Gaia DR3 ${d.source_id}`)}`,
    label: "SIMBAD Lookup",
  };
}

export function extractSb1Diagnostics(d: Discovery): {
  hasSb1: boolean;
  dilutionRatio: number | null;
  m2DynMsun: number | null;
  sb1Period: number | null;
  sb1Eccentricity: number | null;
  sb1K1: number | null;
  sb1MassFunction: number | null;
  a0Sini: number | null;
  a1Sini: number | null;
  sb1Inclination: number | null;
} {
  const sb1 = d.sb1_metadata ?? null;
  const meta = d.metadata;

  const numOrNull = (v: unknown): number | null =>
    typeof v === "number" && Number.isFinite(v) ? v : null;

  const dilutionRatio =
    numOrNull(d.dilution_ratio) ?? numOrNull(sb1?.dilution_ratio);
  const m2DynMsun = numOrNull(d.m2_dyn_msun) ?? numOrNull(sb1?.m2_dyn_msun);
  const sb1Period =
    numOrNull(sb1?.sb1_period) ??
    numOrNull(sb1?.period) ??
    numOrNull(meta?.sb1_period);
  const sb1Eccentricity =
    numOrNull(sb1?.sb1_eccentricity) ??
    numOrNull(sb1?.eccentricity) ??
    numOrNull(meta?.sb1_eccentricity);
  const sb1K1 =
    numOrNull(sb1?.sb1_k1) ??
    numOrNull(sb1?.k1) ??
    numOrNull(sb1?.semi_amplitude_kms) ??
    numOrNull(meta?.sb1_k1);
  const sb1MassFunction =
    numOrNull(sb1?.sb1_mass_function) ??
    numOrNull(sb1?.mass_function) ??
    numOrNull(meta?.sb1_mass_function);
  const a0Sini = numOrNull(sb1?.a0_sini);
  const a1Sini = numOrNull(sb1?.a1_sini);
  const sb1Inclination = numOrNull(sb1?.inclination);

  const hasSb1 =
    dilutionRatio !== null ||
    m2DynMsun !== null ||
    sb1Period !== null ||
    sb1 !== null;

  return {
    hasSb1,
    dilutionRatio,
    m2DynMsun,
    sb1Period,
    sb1Eccentricity,
    sb1K1,
    sb1MassFunction,
    a0Sini,
    a1Sini,
    sb1Inclination,
  };
}

export const NICHE_DESCRIPTIONS: Record<string, string> = {
  hunt_v2: "High-RUWE unmodeled stars with epoch astrometry and RV",
  hunt_sb1_compact: "NSS SB1 targets upgraded with full astrometric orbits",
  hunt_unmodeled_rv_astro: "Completely unmodeled high-RV + high-RUWE joint binaries",
  hunt_wd_companion: "Gaia DR4 white-dwarf cooling sequence companions",
  hunt_mdwarf_planet: "Ultra-nearby (<33 pc) spotless-PSF M-dwarf planet search",
  hunt_metal_poor_giant: "BH3-like metal-poor halo/thick-disk giant search",
  candidates: "Initial blind Gaia DR4 epoch-astrometry candidate set",
  hunt_accel: "Long-period accelerating stars queued for DataLink",
  hunt_exoplanet: "Low-mass companion and brown-dwarf search sample",
  hunt_halo_bh: "Metal-poor halo dark-companion search sample",
  hunt_dark: "High-mass-function dark remnant search sample",
};
