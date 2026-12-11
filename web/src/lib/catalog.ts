import rawData from "@/data/discoveries.generated.json";
import type { CatalogPayload } from "./types";

export function getCatalogData(): CatalogPayload {
  return rawData as unknown as CatalogPayload;
}
