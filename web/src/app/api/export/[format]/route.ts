import { NextResponse } from "next/server";
import { isExportFormat, readPaperArtifact } from "@/lib/paper";

export const dynamic = "force-dynamic";

export async function GET(
  request: Request,
  context: { params: Promise<{ format: string }> }
) {
  const { format } = await context.params;

  if (!isExportFormat(format)) {
    return NextResponse.json(
      {
        error:
          "Invalid export format. Allowed: latex, bibtex, ecsv, votable, provenance, calibration, rnaas, zenodo, publishable-ecsv, publishable-votable, excluded, checksums.",
      },
      {
        status: 400,
        headers: {
          "Cache-Control": "no-store",
        },
      }
    );
  }

  const artifact = readPaperArtifact(format);
  if (!artifact) {
    return NextResponse.json(
      { error: `Export artifact for '${format}' has not been generated yet.` },
      {
        status: 404,
        headers: {
          "Cache-Control": "no-store",
        },
      }
    );
  }

  const url = new URL(request.url);
  const inline = url.searchParams.get("inline") === "1";

  const headers: Record<string, string> = {
    "Content-Type": artifact.spec.contentType,
    "Cache-Control": "no-store",
  };

  if (!inline) {
    headers["Content-Disposition"] =
      `attachment; filename="${artifact.spec.downloadName}"`;
  }

  return new NextResponse(artifact.content, {
    status: 200,
    headers,
  });
}
