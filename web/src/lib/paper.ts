import fs from "node:fs";
import path from "node:path";

export type ExportFormat =
  | "latex"
  | "bibtex"
  | "ecsv"
  | "votable"
  | "provenance"
  | "calibration"
  | "rnaas"
  | "zenodo"
  | "publishable-ecsv"
  | "publishable-votable"
  | "excluded"
  | "checksums";

export interface ExportSpec {
  format: ExportFormat;
  subdir: "paper" | "submission";
  filename: string;
  downloadName: string;
  contentType: string;
}

export const EXPORT_ALLOWLIST: Record<ExportFormat, ExportSpec> = {
  latex: {
    format: "latex",
    subdir: "paper",
    filename: "discoveries_table.tex",
    downloadName: "stjarna_discoveries.tex",
    contentType: "application/x-tex; charset=utf-8",
  },
  bibtex: {
    format: "bibtex",
    subdir: "paper",
    filename: "references.bib",
    downloadName: "stjarna_references.bib",
    contentType: "application/x-bibtex; charset=utf-8",
  },
  ecsv: {
    format: "ecsv",
    subdir: "paper",
    filename: "discoveries.ecsv",
    downloadName: "stjarna_discoveries.ecsv",
    contentType: "text/plain; charset=utf-8",
  },
  votable: {
    format: "votable",
    subdir: "paper",
    filename: "discoveries.vot",
    downloadName: "stjarna_discoveries.vot",
    contentType: "application/x-votable+xml; charset=utf-8",
  },
  provenance: {
    format: "provenance",
    subdir: "paper",
    filename: "provenance.json",
    downloadName: "stjarna_provenance.json",
    contentType: "application/json; charset=utf-8",
  },
  calibration: {
    format: "calibration",
    subdir: "paper",
    filename: "calibration.json",
    downloadName: "stjarna_calibration.json",
    contentType: "application/json; charset=utf-8",
  },
  rnaas: {
    format: "rnaas",
    subdir: "submission",
    filename: "manuscript_rnaas.tex",
    downloadName: "manuscript_rnaas.tex",
    contentType: "application/x-tex; charset=utf-8",
  },
  zenodo: {
    format: "zenodo",
    subdir: "submission",
    filename: ".zenodo.json",
    downloadName: "stjarna_zenodo.json",
    contentType: "application/json; charset=utf-8",
  },
  "publishable-ecsv": {
    format: "publishable-ecsv",
    subdir: "submission",
    filename: "catalog_publishable.ecsv",
    downloadName: "catalog_publishable.ecsv",
    contentType: "text/plain; charset=utf-8",
  },
  "publishable-votable": {
    format: "publishable-votable",
    subdir: "submission",
    filename: "catalog_publishable.vot",
    downloadName: "catalog_publishable.vot",
    contentType: "application/x-votable+xml; charset=utf-8",
  },
  excluded: {
    format: "excluded",
    subdir: "submission",
    filename: "excluded_systems.json",
    downloadName: "excluded_systems.json",
    contentType: "application/json; charset=utf-8",
  },
  checksums: {
    format: "checksums",
    subdir: "submission",
    filename: "SHA256SUMS.txt",
    downloadName: "SHA256SUMS.txt",
    contentType: "text/plain; charset=utf-8",
  },
};

export function isExportFormat(value: string): value is ExportFormat {
  return Object.prototype.hasOwnProperty.call(EXPORT_ALLOWLIST, value);
}

function resolveRepoDir(relSegments: string[]): string {
  const candidates = [
    path.resolve(process.cwd(), "..", ...relSegments),
    path.resolve(process.cwd(), ...relSegments),
  ];
  for (const dir of candidates) {
    if (fs.existsSync(dir)) {
      return dir;
    }
  }
  return candidates[0];
}

export function resolvePaperDir(): string {
  return resolveRepoDir(["results", "paper"]);
}

export function resolveSubmissionDir(): string {
  return resolveRepoDir(["results", "submission"]);
}

export function readPaperArtifact(
  format: ExportFormat
): { spec: ExportSpec; content: string } | null {
  const spec = EXPORT_ALLOWLIST[format];
  const baseDir =
    spec.subdir === "submission" ? resolveSubmissionDir() : resolvePaperDir();
  const targetPath = path.resolve(baseDir, spec.filename);

  if (!targetPath.startsWith(baseDir + path.sep)) {
    return null;
  }
  if (!fs.existsSync(targetPath)) {
    return null;
  }
  return {
    spec,
    content: fs.readFileSync(targetPath, "utf8"),
  };
}

function parsePythonJsonSafe(rawText: string): Record<string, unknown> {
  const sanitized = rawText
    .replace(/"source_id"\s*:\s*(\d+)/g, '"source_id": "$1"')
    .replace(/:\s*(-?Infinity|NaN)\b/g, (_, token: string) => `: "${token}"`);
  return JSON.parse(sanitized) as Record<string, unknown>;
}

export function loadCalibrationJson(): Record<string, unknown> | null {
  const artifact = readPaperArtifact("calibration");
  if (!artifact) return null;
  try {
    return parsePythonJsonSafe(artifact.content);
  } catch {
    return null;
  }
}

export function loadProvenanceJson(): Record<string, unknown> | null {
  const artifact = readPaperArtifact("provenance");
  if (!artifact) return null;
  try {
    return parsePythonJsonSafe(artifact.content);
  } catch {
    return null;
  }
}

export function loadMethodsSummaryMd(): string | null {
  const paperDir = resolvePaperDir();
  const targetPath = path.resolve(paperDir, "methods_summary.md");
  if (!targetPath.startsWith(paperDir + path.sep)) return null;
  if (!fs.existsSync(targetPath)) return null;
  return fs.readFileSync(targetPath, "utf8");
}

export function loadExcludedSystemsJson(): Record<string, unknown> | null {
  const artifact = readPaperArtifact("excluded");
  if (!artifact) return null;
  try {
    return parsePythonJsonSafe(artifact.content);
  } catch {
    return null;
  }
}

export function loadZenodoJson(): Record<string, unknown> | null {
  const artifact = readPaperArtifact("zenodo");
  if (!artifact) return null;
  try {
    return parsePythonJsonSafe(artifact.content);
  } catch {
    return null;
  }
}

export function loadFollowupAuditJson(): Record<string, unknown> | null {
  const rawDir = resolveRepoDir(["data", "raw"]);
  const targetPath = path.resolve(rawDir, "followup_audit.json");
  if (!targetPath.startsWith(rawDir + path.sep)) return null;
  if (!fs.existsSync(targetPath)) return null;
  try {
    return parsePythonJsonSafe(fs.readFileSync(targetPath, "utf8"));
  } catch {
    return null;
  }
}
