import { loadLiveCatalog } from "@/lib/results";
import { CatalogShell } from "@/components/CatalogShell";

export const dynamic = "force-dynamic";

export default function HomePage() {
  const catalog = loadLiveCatalog();
  return <CatalogShell initialCatalog={catalog} />;
}
