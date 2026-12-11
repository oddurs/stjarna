import { AlertTriangle, CheckCircle2, ShieldAlert, ShieldCheck } from "lucide-react";
import type { VerificationReport, VerificationStatus } from "@/lib/types";
import { fmtNum } from "@/lib/format";

interface VerificationScorecardProps {
  verification: VerificationReport;
}

const STATUS_BADGE: Record<VerificationStatus, string> = {
  PASS: "border-emerald-500/35 bg-emerald-500/15 text-emerald-300",
  WARN: "border-amber-500/35 bg-amber-500/15 text-amber-200",
  FAIL: "border-rose-500/40 bg-rose-500/15 text-rose-200",
};

const BLEND_BADGE: Record<string, string> = {
  NONE: "border-emerald-500/35 bg-emerald-500/10 text-emerald-300",
  LOW: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  MODERATE: "border-amber-500/35 bg-amber-500/15 text-amber-200",
  HIGH: "border-rose-500/40 bg-rose-500/15 text-rose-200",
};

function StatusIcon({ status }: { status: VerificationStatus }) {
  if (status === "PASS") {
    return <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />;
  }
  if (status === "WARN") {
    return <AlertTriangle className="h-3.5 w-3.5 text-amber-300" />;
  }
  return <ShieldAlert className="h-3.5 w-3.5 text-rose-400" />;
}

function signedFmt(v: number | null | undefined, digits = 3): string {
  if (typeof v !== "number" || !Number.isFinite(v)) return "—";
  return `${v >= 0 ? "+" : ""}${v.toFixed(digits)}`;
}

function formatSedLabel(code: string | null | undefined): string {
  if (!code) return "Unclassified";
  const map: Record<string, string> = {
    clean_photosphere_dark_consistent: "Clean Photosphere (Dark-Consistent)",
    clean_photosphere: "Clean Photosphere",
    optical_ir_blend_excess: "Optical / IR Excess",
    xray_active_binary: "X-Ray Active Binary",
    eclipsing_binary_detected: "Eclipsing Binary Detected",
    uv_excess_hot_wd_candidate: "UV Excess (Hot WD Candidate)",
  };
  return map[code] ?? code.replace(/_/g, " ");
}

export function VerificationScorecard({
  verification: v,
}: VerificationScorecardProps) {
  const total = v.n_pass + v.n_warn + v.n_fail;
  const pillarCount = v.checks.length || total;
  const dark = v.dark_exclusion ?? null;
  const nb = v.neighbor_blend ?? null;
  const nss = v.nss_status ?? null;
  const mw = v.multiwavelength ?? null;
  const p2 = v.checks.find((c) => c.name === "scan_angle_psf") ?? null;
  const p9 = v.checks.find((c) => c.name === "rv_astro_consistency") ?? null;
  const p10 = v.checks.find((c) => c.name === "cmd_and_degeneracy") ?? null;
  const p2m = (p2?.metrics ?? {}) as Record<string, unknown>;
  const p9m = (p9?.metrics ?? {}) as Record<string, unknown>;
  const p10m = (p10?.metrics ?? {}) as Record<string, unknown>;
  const numOrNull = (val: unknown): number | null =>
    typeof val === "number" && Number.isFinite(val) ? val : null;

  return (
    <section
      aria-label={`${pillarCount}-pillar verification scorecard`}
      className="mb-6 space-y-4 rounded-xl border border-slate-800/90 bg-[#0b111d] p-5"
    >
      {/* Header */}
      <div className="flex flex-col gap-3 border-b border-slate-800/80 pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-2.5">
          <ShieldCheck className="h-4 w-4 text-sky-400" />
          <div>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
              {pillarCount}-Pillar Verification Engine Scorecard
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Scan-law aliasing, cos(2ψ) PSF &amp; Rayleigh R_2ψ uniformity,
              odd/even OOS CV, residual autocorrelation, dark-companion
              exclusion, Gaia 10&quot; cone search, LOTO/posterior convergence,
              multi-wavelength SED, RV–astrometry consistency, and CMD
              binary-lift / parallax-degeneracy audit.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1 font-mono-num text-xs font-semibold ${STATUS_BADGE[v.overall_status]}`}
          >
            <StatusIcon status={v.overall_status} />
            <span>{v.overall_status}</span>
          </span>
          <span className="font-mono-num rounded border border-slate-800 bg-[#080d17] px-2.5 py-1 text-xs text-slate-300">
            {v.n_pass}/{total} PASS
            {v.n_warn > 0 ? ` · ${v.n_warn} WARN` : ""}
            {v.n_fail > 0 ? ` · ${v.n_fail} FAIL` : ""}
          </span>
        </div>
      </div>

      {/* 7-Pillar Checks Table */}
      <div className="overflow-x-auto rounded-lg border border-slate-800/80 bg-[#080d17]">
        <table className="w-full min-w-[720px] border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-slate-800 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
              <th className="px-3.5 py-2.5">Pillar</th>
              <th className="px-3.5 py-2.5">Status</th>
              <th className="px-3.5 py-2.5">Measured</th>
              <th className="px-3.5 py-2.5">Threshold</th>
              <th className="px-3.5 py-2.5">Diagnostic Detail</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {v.checks.map((c) => (
              <tr key={c.name} className="hover:bg-slate-900/40">
                <td className="px-3.5 py-2.5 font-medium text-slate-100 whitespace-nowrap">
                  {c.label}
                </td>
                <td className="px-3.5 py-2.5 whitespace-nowrap">
                  <span
                    className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono-num text-[11px] font-medium ${STATUS_BADGE[c.status]}`}
                  >
                    <StatusIcon status={c.status} />
                    <span>{c.status}</span>
                  </span>
                </td>
                <td className="font-mono-num px-3.5 py-2.5 text-slate-200 whitespace-nowrap">
                  {c.value}
                </td>
                <td className="font-mono-num px-3.5 py-2.5 text-slate-400 whitespace-nowrap">
                  {c.threshold}
                </td>
                <td className="px-3.5 py-2.5 text-slate-400">{c.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Sub-cards: Dark-Companion Exclusion, Gaia 10" Neighbor Cone, Full NSS Publication Status */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* Dark-Companion Luminosity Exclusion */}
        <div className="rounded-lg border border-slate-800/80 bg-[#080d17] p-4">
          <div className="mb-2 flex items-center justify-between gap-2">
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Dark-Companion Exclusion
            </h3>
            {dark?.is_dark_compact ? (
              <span className="rounded border border-cyan-500/40 bg-cyan-500/15 px-2 py-0.5 font-mono-num text-[10px] font-semibold text-cyan-200">
                DARK COMPACT
              </span>
            ) : null}
          </div>
          {dark ? (
            <div className="space-y-1.5 text-xs">
              <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                <span className="text-slate-400">Single MS Exclusion</span>
                <span className="font-mono-num font-semibold text-cyan-200">
                  {dark.dark_sigma_single >= 0 ? "+" : ""}
                  {fmtNum(dark.dark_sigma_single, 1)}σ
                </span>
              </div>
              <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                <span className="text-slate-400">Inner Binary MS Excl.</span>
                <span className="font-mono-num font-semibold text-cyan-200">
                  {dark.dark_sigma_binary >= 0 ? "+" : ""}
                  {fmtNum(dark.dark_sigma_binary, 1)}σ
                </span>
              </div>
              <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                <span className="text-slate-400">Dilution Ratio</span>
                <span className="font-mono-num text-slate-100">
                  {fmtNum(dark.dilution_ratio, 3)} ±{" "}
                  {fmtNum(dark.sigma_dilution, 3)}
                </span>
              </div>
              <div className="flex justify-between gap-2 py-1">
                <span className="text-slate-400">Expected (1× / 2× MS)</span>
                <span className="font-mono-num text-slate-300">
                  {fmtNum(dark.expected_dil_single_ms, 2)} /{" "}
                  {fmtNum(dark.expected_dil_binary_ms, 2)} (q=
                  {fmtNum(dark.mass_ratio_q, 2)})
                </span>
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-500">
              Requires SB1 spectroscopic mass function and primary mass prior
              (not applicable to astrometry-only or joint RV orbits without SB1
              dilution constraint).
            </p>
          )}
        </div>

        {/* Gaia 10" Neighbor Cone Search */}
        <div className="rounded-lg border border-slate-800/80 bg-[#080d17] p-4">
          <div className="mb-2 flex items-center justify-between gap-2">
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Gaia {nb?.radius_arcsec ?? 10}&quot; Neighbor Cone
            </h3>
            {nb ? (
              <span
                className={`rounded border px-2 py-0.5 font-mono-num text-[10px] font-semibold ${
                  BLEND_BADGE[nb.blend_risk] ??
                  "border-slate-700 bg-slate-800 text-slate-300"
                }`}
              >
                RISK: {nb.blend_risk}
              </span>
            ) : null}
          </div>
          {nb ? (
            <div className="space-y-1.5 text-xs">
              <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                <span className="text-slate-400">Neighbors within 10&quot;</span>
                <span className="font-mono-num text-slate-100">
                  {nb.n_neighbors}
                </span>
              </div>
              <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                <span className="text-slate-400">Nearest Separation</span>
                <span className="font-mono-num text-slate-100">
                  {nb.nearest_sep_arcsec !== null
                    ? `${fmtNum(nb.nearest_sep_arcsec, 2)}"`
                    : "None"}
                </span>
              </div>
              <div className="flex justify-between gap-2 py-1">
                <span className="text-slate-400">Nearest ΔG (nb − target)</span>
                <span className="font-mono-num text-slate-100">
                  {nb.nearest_delta_g !== null
                    ? `${nb.nearest_delta_g >= 0 ? "+" : ""}${fmtNum(nb.nearest_delta_g, 2)} mag`
                    : "—"}
                </span>
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-500">
              Cone search metadata not cached for this source.
            </p>
          )}
        </div>

        {/* Full NSS Publication Status */}
        <div className="rounded-lg border border-slate-800/80 bg-[#080d17] p-4">
          <div className="mb-2 flex items-center justify-between gap-2">
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Gaia DR4 NSS Status
            </h3>
            {nss ? (
              <span
                className={`rounded border px-2 py-0.5 font-mono-num text-[10px] font-semibold ${
                  nss.publication_status === "UNMODELED"
                    ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                    : "border-cyan-500/35 bg-cyan-500/10 text-cyan-200"
                }`}
              >
                {nss.publication_status}
              </span>
            ) : null}
          </div>
          {nss ? (
            <div className="space-y-1.5 text-xs">
              <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                <span className="text-slate-400">NSS Tables Matched</span>
                <span className="font-mono-num text-right text-slate-100">
                  {nss.nss_tables.length > 0
                    ? nss.nss_tables.join(", ")
                    : "None (0 rows)"}
                </span>
              </div>
              <div className="flex justify-between gap-2 py-1">
                <span className="text-slate-400">DR4 Solution Types</span>
                <span className="font-mono-num text-right text-slate-100">
                  {nss.nss_solution_types.length > 0
                    ? nss.nss_solution_types.join(", ")
                    : "None"}
                </span>
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-500">
              NSS cross-check metadata not cached for this source.
            </p>
          )}
        </div>
      </div>

      {/* Pillars 9 & 10 Detail Cards: RV-Astrometry Consistency & CMD / Parallax Degeneracy */}
      {p9 || p10 ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {p9 ? (
            <div className="rounded-lg border border-slate-800/80 bg-[#080d17] p-4">
              <div className="mb-2 flex items-center justify-between gap-2">
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  RV–Astrometry Consistency (Pillar 9)
                </h3>
                <span
                  className={`rounded border px-2 py-0.5 font-mono-num text-[10px] font-semibold ${STATUS_BADGE[p9.status]}`}
                >
                  {p9.status}
                </span>
              </div>
              <div className="space-y-1.5 text-xs">
                <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                  <span className="text-slate-400">SB1 |ΔP|/P / |Δe|</span>
                  <span className="font-mono-num text-slate-100">
                    {numOrNull(p9m.sb1_dp_rel) !== null
                      ? `${(numOrNull(p9m.sb1_dp_rel)! * 100).toFixed(2)}%`
                      : "—"}{" "}
                    /{" "}
                    {numOrNull(p9m.sb1_de) !== null
                      ? fmtNum(numOrNull(p9m.sb1_de), 3)
                      : "—"}
                  </span>
                </div>
                <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                  <span className="text-slate-400">Joint Epoch RVs (N)</span>
                  <span className="font-mono-num text-slate-100">
                    {numOrNull(p9m.n_rv) !== null && numOrNull(p9m.n_rv)! > 0
                      ? `${Math.round(numOrNull(p9m.n_rv)!)} epochs (dBIC ${fmtNum(numOrNull(p9m.rv_dbic_vs_const), 1)})`
                      : "None"}
                  </span>
                </div>
                <div className="flex justify-between gap-2 py-1">
                  <span className="text-slate-400">RV RMS / K1</span>
                  <span className="font-mono-num text-slate-100">
                    {numOrNull(p9m.rv_rms_over_k1) !== null
                      ? fmtNum(numOrNull(p9m.rv_rms_over_k1), 3)
                      : "—"}
                  </span>
                </div>
              </div>
            </div>
          ) : null}

          {p10 ? (
            <div className="rounded-lg border border-slate-800/80 bg-[#080d17] p-4">
              <div className="mb-2 flex items-center justify-between gap-2">
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  CMD Binary-Lift &amp; Parallax Degeneracy (Pillar 10)
                </h3>
                <span
                  className={`rounded border px-2 py-0.5 font-mono-num text-[10px] font-semibold ${STATUS_BADGE[p10.status]}`}
                >
                  {p10.status}
                </span>
              </div>
              <div className="space-y-1.5 text-xs">
                <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                  <span className="text-slate-400">
                    CMD ΔM_G (vs Single MS)
                  </span>
                  <span className="font-mono-num text-slate-100">
                    {numOrNull(p10m.cmd_delta_mg) !== null
                      ? `${signedFmt(numOrNull(p10m.cmd_delta_mg), 2)} mag`
                      : "— (evolved / WD)"}
                  </span>
                </div>
                <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                  <span className="text-slate-400">
                    |corr(ϖ, a0)| / σ_ϖ Ratio
                  </span>
                  <span className="font-mono-num text-slate-100">
                    {numOrNull(p10m.corr_plx_a0) !== null
                      ? fmtNum(numOrNull(p10m.corr_plx_a0), 3)
                      : "—"}{" "}
                    /{" "}
                    {numOrNull(p10m.plx_err_ratio) !== null
                      ? `${fmtNum(numOrNull(p10m.plx_err_ratio), 2)}×`
                      : "—"}
                  </span>
                </div>
                <div className="flex justify-between gap-2 py-1">
                  <span className="text-slate-400">
                    Rayleigh R_2ψ / 1-yr Dist
                  </span>
                  <span className="font-mono-num text-slate-100">
                    {numOrNull(p2m.rayleigh_r2psi) !== null
                      ? fmtNum(numOrNull(p2m.rayleigh_r2psi), 3)
                      : "—"}{" "}
                    /{" "}
                    {numOrNull(p10m.one_year_frac) !== null
                      ? `${(numOrNull(p10m.one_year_frac)! * 100).toFixed(1)}%`
                      : "—"}
                  </span>
                </div>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      {/* Dedicated Multi-Wavelength Follow-Up Card (Pillar 8) */}
      {mw ? (
        <div className="rounded-lg border border-slate-800/80 bg-[#080d17] p-4">
          <div className="mb-3 flex flex-col gap-2 border-b border-slate-800/70 pb-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-sky-300">
                Multi-Wavelength Public Archive Follow-Up
              </h3>
              <p className="mt-0.5 text-xs text-slate-400">
                GALEX UV, 2MASS &amp; AllWISE IR SED, eRASS1/2RXS X-ray, TESS
                EB / ASAS-SN variability, and SB9 / APOGEE / LAMOST archival
                spectroscopy.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`rounded border px-2 py-0.5 font-mono-num text-[11px] font-medium ${
                  mw.sed_interpretation === "clean_photosphere_dark_consistent" ||
                  mw.sed_interpretation === "clean_photosphere"
                    ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                    : "border-amber-500/35 bg-amber-500/15 text-amber-200"
                }`}
              >
                {formatSedLabel(mw.sed_interpretation)}
              </span>
              {mw.catalogs_matched && mw.catalogs_queried ? (
                <span className="font-mono-num rounded border border-slate-800 bg-[#0b111d] px-2 py-0.5 text-[11px] text-slate-400">
                  {mw.catalogs_matched.length}/{mw.catalogs_queried.length}{" "}
                  catalogs matched
                </span>
              ) : null}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {/* UV: GALEX */}
            <div className="space-y-1.5 text-xs">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                UV (GALEX AIS)
              </div>
              {mw.uv?.galex_matched ? (
                <>
                  <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                    <span className="text-slate-400">FUV / NUV</span>
                    <span className="font-mono-num text-slate-100">
                      {fmtNum(mw.uv.fuv_mag, 2)} / {fmtNum(mw.uv.nuv_mag, 2)}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2 py-1">
                    <span className="text-slate-400">FUV−NUV / NUV−G</span>
                    <span className="font-mono-num text-slate-100">
                      {signedFmt(mw.uv.fuv_minus_nuv, 2)} /{" "}
                      {signedFmt(mw.uv.nuv_minus_g, 2)}
                    </span>
                  </div>
                </>
              ) : (
                <div className="font-mono-num text-slate-400">
                  No GALEX AIS detection
                </div>
              )}
            </div>

            {/* IR: 2MASS + AllWISE */}
            <div className="space-y-1.5 text-xs">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                IR (2MASS &amp; AllWISE)
              </div>
              <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                <span className="text-slate-400">J / H / Ks</span>
                <span className="font-mono-num text-slate-100">
                  {fmtNum(mw.ir?.j_mag, 2)} / {fmtNum(mw.ir?.h_mag, 2)} /{" "}
                  {fmtNum(mw.ir?.k_mag, 2)}
                </span>
              </div>
              <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                <span className="text-slate-400">W1 / W2 / W3</span>
                <span className="font-mono-num text-slate-100">
                  {fmtNum(mw.ir?.w1_mag, 2)} / {fmtNum(mw.ir?.w2_mag, 2)} /{" "}
                  {fmtNum(mw.ir?.w3_mag, 2)}
                </span>
              </div>
              <div className="flex justify-between gap-2 py-1">
                <span className="text-slate-400">J−Ks / G−Ks</span>
                <span className="font-mono-num text-slate-100">
                  {signedFmt(mw.ir?.j_minus_k, 3)} /{" "}
                  {signedFmt(mw.ir?.g_minus_k, 2)}
                </span>
              </div>
              <div className="flex justify-between gap-2 py-1">
                <span className="text-slate-400">W1−W2 / W2−W3</span>
                <span className="font-mono-num text-slate-100">
                  {signedFmt(mw.ir?.w1_minus_w2, 3)} /{" "}
                  {signedFmt(mw.ir?.w2_minus_w3, 3)}
                </span>
              </div>
            </div>

            {/* X-ray: eRASS1 + 2RXS */}
            <div className="space-y-1.5 text-xs">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                X-Ray (eRASS1 / 2RXS)
              </div>
              {mw.xray?.matched ? (
                <>
                  <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                    <span className="text-slate-400">Catalog</span>
                    <span className="font-mono-num font-medium text-amber-200">
                      {mw.xray.catalog ?? "Detected"}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2 py-1">
                    <span className="text-slate-400">Separation</span>
                    <span className="font-mono-num text-slate-100">
                      {mw.xray.sep_arcsec !== null &&
                      mw.xray.sep_arcsec !== undefined
                        ? `${fmtNum(mw.xray.sep_arcsec, 2)}"`
                        : "—"}
                    </span>
                  </div>
                </>
              ) : (
                <div className="font-mono-num text-emerald-300/90">
                  No X-ray detection
                </div>
              )}
            </div>

            {/* Variability & Archival Spectroscopy */}
            <div className="space-y-1.5 text-xs">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                Variability &amp; Spectroscopy
              </div>
              <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                <span className="text-slate-400">TESS EB / ASAS-SN</span>
                <span className="font-mono-num text-slate-100">
                  {mw.variability?.tess_eb_matched
                    ? "TESS EB"
                    : mw.variability?.asassn_matched
                      ? `ASAS-SN (${mw.variability.asassn_type ?? "var"})`
                      : "None"}
                </span>
              </div>
              <div className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
                <span className="text-slate-400">SB9 / APOGEE</span>
                <span className="font-mono-num text-slate-100">
                  {mw.spectroscopy?.sb9_matched ? "SB9" : "—"} /{" "}
                  {mw.spectroscopy?.apogee_matched ? "APOGEE" : "—"}
                </span>
              </div>
              <div className="flex justify-between gap-2 py-1">
                <span className="text-slate-400">LAMOST</span>
                <span className="font-mono-num text-slate-100">
                  {mw.spectroscopy?.lamost_matched
                    ? mw.spectroscopy.lamost_obsid
                      ? `obs ${mw.spectroscopy.lamost_obsid}`
                      : "Matched"
                    : "—"}
                </span>
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
