import { NextResponse } from "next/server";
import { loadLiveCatalog } from "@/lib/results";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const catalog = loadLiveCatalog();
    return NextResponse.json(catalog, {
      status: 200,
      headers: {
        "Cache-Control": "no-store",
      },
    });
  } catch (err) {
    const message =
      err instanceof Error ? err.message : "Failed to load discoveries";
    return NextResponse.json(
      { error: message },
      {
        status: 500,
        headers: {
          "Cache-Control": "no-store",
        },
      }
    );
  }
}
