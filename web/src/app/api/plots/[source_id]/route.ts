import { NextResponse } from "next/server";
import { isValidSourceId, readLivePlotSvg } from "@/lib/results";

export const dynamic = "force-dynamic";

export async function GET(
  _request: Request,
  context: { params: Promise<{ source_id: string }> }
) {
  const { source_id } = await context.params;

  if (!isValidSourceId(source_id)) {
    return NextResponse.json(
      { error: "Invalid source_id: expected digits only" },
      {
        status: 400,
        headers: {
          "Cache-Control": "no-store",
        },
      }
    );
  }

  const svg = readLivePlotSvg(source_id);
  if (svg === null) {
    return NextResponse.json(
      { error: "Plot SVG not found" },
      {
        status: 404,
        headers: {
          "Cache-Control": "no-store",
        },
      }
    );
  }

  return new NextResponse(svg, {
    status: 200,
    headers: {
      "Content-Type": "image/svg+xml; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}
