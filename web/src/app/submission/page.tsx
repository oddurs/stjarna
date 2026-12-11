import Link from "next/link";
import { ArrowLeft, CheckCircle2, FileCheck2, ShieldAlert } from "lucide-react";
import {
  loadExcludedSystemsJson,
  loadFollowupAuditJson,
  loadZenodoJson,
  readPaperArtifact,
} from "@/lib/paper";
import { SubmissionActions } from "@/components/SubmissionActions";

export const dynamic = "force-dynamic";

function num(v: unknown, digits = 2): string {
  if (typeof v === "number" && Number.isFinite(v)) return v.toFixed(digits);
  return "—";
}

export default function SubmissionPage() {
  const excludedPayload = loadExcludedSystemsJson();
  const zenodo = loadZenodoJson();
  const followup = loadFollowupAuditJson();
  const rnaasArtifact = readPaperArtifact("rnaas");
  const checksumsArtifact = readPaperArtifact("checksums");

  const nTotalVetted = Number(excludedPayload?.n_total_vetted ?? 0);
  const nPublishable = Number(excludedPayload?.n_publishable ?? 0);
  const nExcluded = Number(excludedPayload?.n_excluded ?? 0);
  const excludedRows = Array.isArray(excludedPayload?.excluded)
    ? (excludedPayload.excluded as Record<string, unknown>[])
    : [];

  const followupTargets =
    followup &&
    typeof followup.targets === "object" &&
    followup.targets !== null
      ? Object.values(
          followup.targets as Record<string, Record<string, unknown>>
        )
      : [];

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Top Navigation */}
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-4">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-400 transition-colors hover:text-sky-300"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Catalog</span>
          </Link>
          <Link
            href="/methods"
            className="text-xs font-medium text-slate-500 transition-colors hover:text-sky-300"
          >
            Methods &amp; Calibration
          </Link>
          <Link
            href="/paper"
            className="text-xs font-medium text-slate-500 transition-colors hover:text-sky-300"
          >
            Paper Preview
          </Link>
        </div>
        {excludedPayload?.generated_at_utc ? (
          <span className="font-mono-num rounded border border-slate-800 bg-[#0b111d] px-2.5 py-1 text-[11px] text-slate-400">
            Bundle generated: {String(excludedPayload.generated_at_utc)}
          </span>
        ) : null}
      </div>

      {/* Header */}
      <header className="mb-8 border-b border-slate-800/90 pb-6">
        <div className="flex items-center gap-2.5">
          <FileCheck2 className="h-4 w-4 text-sky-400" />
          <span className="font-mono-num text-xs font-medium uppercase tracking-[0.2em] text-sky-300">
            Stjarna · Submission Bundle
          </span>
        </div>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-50 sm:text-3xl">
          Publication-Ready Submission Bundle
        </h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-400">
          Strict publishable subset filtered from the vetted Gaia DR4 catalog
          (zero 10-pillar FAILs, zero published astrometric NSS orbits, and zero
          unresolved SB1 eccentricity discrepancies), paired with a compilable
          RNAAS AASTeX6.31 manuscript, Zenodo metadata, and SHA-256 checksums.
        </p>

        <div className="mt-5">
          <SubmissionActions />
        </div>
      </header>

      <main className="space-y-10">
        {/* Publishable vs Excluded KPI Strip */}
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-emerald-500/30 bg-[#0b111d] p-5">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-emerald-300">
                Publishable Sample
              </span>
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="font-mono-num mt-2 text-3xl font-semibold text-slate-50">
              {nPublishable}
            </div>
            <div className="mt-1 text-xs text-slate-400">
              Clean unpublished orbits in{" "}
              <code className="font-mono-num text-slate-300">
                catalog_publishable.ecsv
              </code>
            </div>
          </div>

          <div className="rounded-xl border border-amber-500/30 bg-[#0b111d] p-5">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-amber-300">
                Transparently Excluded
              </span>
              <ShieldAlert className="h-4 w-4 text-amber-300" />
            </div>
            <div className="font-mono-num mt-2 text-3xl font-semibold text-slate-50">
              {nExcluded}
            </div>
            <div className="mt-1 text-xs text-slate-400">
              Held back in{" "}
              <code className="font-mono-num text-slate-300">
                excluded_systems.json
              </code>{" "}
              (of {nTotalVetted} vetted)
            </div>
          </div>

          <div className="rounded-xl border border-slate-800/90 bg-[#0b111d] p-5">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Deposit License &amp; Format
            </div>
            <div className="font-mono-num mt-2 text-2xl font-semibold text-sky-200">
              {String(zenodo?.license ?? "CC-BY-4.0")}
            </div>
            <div className="mt-1 text-xs text-slate-400">
              AASTeX6.31 RNAAS · ECSV · IVOA VOTable 1.4 · Zenodo
            </div>
          </div>
        </section>

        {/* Live Pre-Submission Follow-Up Audit (BH-011 & BH-025) */}
        {followupTargets.length > 0 ? (
          <section className="space-y-3">
            <div>
              <h2 className="text-lg font-semibold tracking-tight text-slate-100">
                Pre-Submission Follow-Up Audit (Dark Compact Candidates)
              </h2>
              <p className="text-xs text-slate-400">
                Live arXiv priority checks, TESS Input Catalog (TIC v8.2),
                LAMOST DR7 spectroscopy, and Gaia DR4 epoch RVs from{" "}
                <code className="font-mono-num text-slate-300">
                  data/raw/followup_audit.json
                </code>
                .
              </p>
            </div>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              {followupTargets.map((t) => {
                const sid = String(t.source_id ?? "");
                const desig = String(t.designation ?? sid);
                const arxiv = (t.arxiv ?? {}) as Record<string, unknown>;
                const tic = (t.tic ?? {}) as Record<string, unknown>;
                const ticNearest = (tic.nearest ?? {}) as Record<
                  string,
                  unknown
                >;
                const lamost = (t.lamost_dr7 ?? {}) as Record<string, unknown>;
                const lamostParams = (lamost.params ?? {}) as Record<
                  string,
                  unknown
                >;
                const rv = (t.gaia_epoch_rv ?? {}) as Record<string, unknown>;
                const mast = (t.mast_tess ?? {}) as Record<string, unknown>;

                return (
                  <div
                    key={sid}
                    className="rounded-xl border border-cyan-500/30 bg-[#0b111d] p-5"
                  >
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
                      <div className="flex items-center gap-2">
                        <span className="rounded border border-sky-400/45 bg-sky-500/15 px-2 py-0.5 font-mono-num text-xs font-semibold text-sky-200">
                          {desig}
                        </span>
                        <Link
                          href={`/star/${sid}`}
                          className="font-mono-num text-sm font-semibold text-slate-100 hover:text-sky-300"
                        >
                          Gaia DR4 {sid}
                        </Link>
                      </div>
                      <span className="rounded border border-emerald-500/35 bg-emerald-500/15 px-2 py-0.5 font-mono-num text-[11px] text-emerald-300">
                        arXiv: {String(arxiv.n_matches ?? 0)} matches
                      </span>
                    </div>

                    <div className="space-y-2 text-xs">
                      <div className="flex justify-between gap-3 border-b border-slate-800/60 py-1">
                        <span className="text-slate-400">TIC v8.2 Match</span>
                        <span className="font-mono-num text-slate-100">
                          {tic.matched
                            ? `TIC ${String(ticNearest.TIC ?? "—")} (T=${String(ticNearest.Tmag ?? "—")} mag)`
                            : "None"}
                        </span>
                      </div>
                      {tic.matched ? (
                        <div className="flex justify-between gap-3 border-b border-slate-800/60 py-1">
                          <span className="text-slate-400">
                            TIC Teff / log g / Mass
                          </span>
                          <span className="font-mono-num text-slate-200">
                            {String(ticNearest.Teff ?? "—")} K /{" "}
                            {String(ticNearest.logg ?? "—")} /{" "}
                            {String(ticNearest.Mass ?? "—")} M☉
                          </span>
                        </div>
                      ) : null}
                      <div className="flex justify-between gap-3 border-b border-slate-800/60 py-1">
                        <span className="text-slate-400">LAMOST DR7</span>
                        <span className="font-mono-num text-slate-200">
                          {lamost.matched
                            ? `ObsID ${String(lamostParams.ObsID ?? "—")} (N=${String(lamost.n_spectra ?? 0)}, snrg=${String(lamostParams.snrg ?? "—")})`
                            : "No archival spectra"}
                        </span>
                      </div>
                      <div className="flex justify-between gap-3 border-b border-slate-800/60 py-1">
                        <span className="text-slate-400">
                          Gaia DR4 Epoch RV
                        </span>
                        <span className="font-mono-num text-emerald-300">
                          {rv.available
                            ? `Downloaded (${String(rv.status ?? "ready")})`
                            : "Unavailable"}
                        </span>
                      </div>
                      <div className="flex justify-between gap-3 py-1">
                        <span className="text-slate-400">
                          MAST TESS Sectors
                        </span>
                        <span className="font-mono-num text-right text-slate-400">
                          {mast.error
                            ? "MAST timeout (logged)"
                            : `${String(mast.n_observations ?? 0)} obs`}
                        </span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        ) : null}

        {/* Excluded Systems Transparency Table */}
        <section className="space-y-3">
          <div>
            <h2 className="text-lg font-semibold tracking-tight text-slate-100">
              Excluded Systems ({excludedRows.length})
            </h2>
            <p className="text-xs text-slate-400">
              Systems withheld from the publishable catalog with explicit,
              machine-readable rejection criteria.
            </p>
          </div>

          <div className="overflow-x-auto rounded-xl border border-slate-800/90 bg-[#0b111d]">
            <table className="w-full min-w-[780px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 bg-[#080d17] text-[11px] font-medium uppercase tracking-wider text-slate-400">
                  <th className="px-4 py-3">Desig</th>
                  <th className="px-4 py-3">Source ID</th>
                  <th className="px-4 py-3">Tier</th>
                  <th className="px-4 py-3">10-Pillar</th>
                  <th className="px-4 py-3">NSS Status</th>
                  <th className="px-4 py-3 text-right">|Δe|</th>
                  <th className="px-4 py-3">Exclusion Reasons</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {excludedRows.map((row) => {
                  const sid = String(row.source_id ?? "");
                  const reasons = Array.isArray(row.exclusion_reasons)
                    ? (row.exclusion_reasons as string[])
                    : [];
                  return (
                    <tr key={sid} className="hover:bg-slate-900/40">
                      <td className="font-mono-num px-4 py-3 font-semibold text-sky-200">
                        {String(row.designation ?? "—")}
                      </td>
                      <td className="font-mono-num px-4 py-3 text-slate-200">
                        <Link
                          href={`/star/${sid}`}
                          className="hover:text-sky-300"
                        >
                          {sid}
                        </Link>
                      </td>
                      <td className="font-mono-num px-4 py-3 text-slate-300">
                        {String(row.tier ?? "—")}
                      </td>
                      <td className="font-mono-num px-4 py-3">
                        <span
                          className={`rounded border px-2 py-0.5 text-[11px] ${
                            row.verification_status === "FAIL"
                              ? "border-rose-500/40 bg-rose-500/15 text-rose-200"
                              : "border-amber-500/35 bg-amber-500/15 text-amber-200"
                          }`}
                        >
                          {String(row.verification_status ?? "—")}
                        </span>
                      </td>
                      <td className="font-mono-num px-4 py-3 text-slate-300">
                        {String(row.publication_status ?? "—")}
                      </td>
                      <td className="font-mono-num px-4 py-3 text-right text-slate-300">
                        {num(row.e_astro_sb1_delta, 3)}
                      </td>
                      <td className="font-mono-num px-4 py-3 text-[11px] text-rose-300/90">
                        {reasons.join("; ")}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>

        {/* RNAAS Manuscript Preview & SHA-256 Checksums */}
        <section className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="rounded-xl border border-slate-800/90 bg-[#0b111d] p-5 lg:col-span-2">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                RNAAS Manuscript Draft Preview (manuscript_rnaas.tex)
              </h2>
              <a
                href="/api/export/rnaas?inline=1"
                target="_blank"
                rel="noopener noreferrer"
                className="font-mono-num text-[11px] text-sky-400 hover:text-sky-300"
              >
                Open raw TeX
              </a>
            </div>
            <pre className="font-mono-num max-h-[460px] overflow-auto rounded-lg border border-slate-800 bg-[#080d17] p-4 text-[11px] leading-relaxed text-slate-300">
              {rnaasArtifact?.content ??
                "manuscript_rnaas.tex has not been generated yet."}
            </pre>
          </div>

          <div className="rounded-xl border border-slate-800/90 bg-[#0b111d] p-5">
            <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Integrity Checksums (SHA256SUMS.txt)
            </h2>
            <pre className="font-mono-num max-h-[460px] overflow-auto rounded-lg border border-slate-800 bg-[#080d17] p-4 text-[11px] leading-relaxed text-emerald-300/90">
              {checksumsArtifact?.content ??
                "SHA256SUMS.txt has not been generated yet."}
            </pre>
          </div>
        </section>
      </main>
    </div>
  );
}
