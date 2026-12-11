import { execFile } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { promisify } from "node:util";
import { NextResponse } from "next/server";
import { getLiveDiscoveryById, isValidSourceId } from "@/lib/results";

export const dynamic = "force-dynamic";

const execFileAsync = promisify(execFile);

function resolveRepoRoot(): string {
  const candidates = [
    path.resolve(process.cwd(), ".."),
    path.resolve(process.cwd()),
  ];
  for (const dir of candidates) {
    if (fs.existsSync(path.join(dir, "data", "discoveries.db"))) {
      return dir;
    }
  }
  return candidates[0];
}

export async function PATCH(
  request: Request,
  context: { params: Promise<{ source_id: string }> }
) {
  const { source_id } = await context.params;

  if (!isValidSourceId(source_id)) {
    return NextResponse.json(
      { error: "Invalid source_id: expected digits only" },
      { status: 400, headers: { "Cache-Control": "no-store" } }
    );
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      { error: "Invalid JSON body" },
      { status: 400, headers: { "Cache-Control": "no-store" } }
    );
  }

  if (
    typeof body !== "object" ||
    body === null ||
    !("custom_name" in body)
  ) {
    return NextResponse.json(
      { error: "Missing 'custom_name' field (string or null)" },
      { status: 400, headers: { "Cache-Control": "no-store" } }
    );
  }

  const rawName = (body as { custom_name: unknown }).custom_name;
  if (rawName !== null && typeof rawName !== "string") {
    return NextResponse.json(
      { error: "'custom_name' must be a string or null" },
      { status: 400, headers: { "Cache-Control": "no-store" } }
    );
  }

  // Strip ASCII control characters and surrounding whitespace; empty clears to null.
  const cleanName =
    rawName === null
      ? ""
      : rawName.replace(/[\x00-\x1f\x7f]/g, "").trim();

  if (cleanName.length > 64) {
    return NextResponse.json(
      { error: "'custom_name' exceeds maximum length of 64 characters" },
      { status: 400, headers: { "Cache-Control": "no-store" } }
    );
  }

  const existing = getLiveDiscoveryById(source_id);
  if (!existing) {
    return NextResponse.json(
      { error: `Unknown discovery source_id: ${source_id}` },
      { status: 404, headers: { "Cache-Control": "no-store" } }
    );
  }

  const repoRoot = resolveRepoRoot();
  const venvPython = path.join(repoRoot, ".venv", "bin", "python");
  const pythonBin = fs.existsSync(venvPython) ? venvPython : "python3";

  try {
    await execFileAsync(
      pythonBin,
      [
        "-m",
        "starnoodle.cli",
        "--db",
        "data/discoveries.db",
        "--name",
        source_id,
        cleanName,
        "--json-out",
        "results/discoveries.json",
      ],
      {
        cwd: repoRoot,
        timeout: 20_000,
      }
    );
  } catch (err) {
    const stderr =
      typeof err === "object" && err !== null && "stderr" in err
        ? String((err as { stderr: unknown }).stderr)
        : "";
    if (stderr.includes("KeyError")) {
      return NextResponse.json(
        { error: `Unknown discovery source_id: ${source_id}` },
        { status: 404, headers: { "Cache-Control": "no-store" } }
      );
    }
    return NextResponse.json(
      { error: "Failed to persist custom name" },
      { status: 500, headers: { "Cache-Control": "no-store" } }
    );
  }

  const updated = getLiveDiscoveryById(source_id);
  return NextResponse.json(
    {
      source_id,
      designation: updated?.designation ?? existing.designation ?? null,
      custom_name: updated?.custom_name ?? (cleanName || null),
    },
    { status: 200, headers: { "Cache-Control": "no-store" } }
  );
}
