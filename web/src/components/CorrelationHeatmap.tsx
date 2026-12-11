"use client";

import { useState } from "react";

interface CorrelationHeatmapProps {
  paramNames: string[];
  matrix: number[][];
  ess?: number | null;
  method?: string | null;
}

const PARAM_LABELS: Record<string, string> = {
  period: "P",
  P: "P",
  eccentricity: "e",
  e: "e",
  t_periastron: "T0",
  T0: "T0",
  semi_major_axis: "a0",
  a0: "a0",
  inclination: "i",
  i: "i",
  arg_periastron: "ω",
  omega: "ω",
  pos_ascending_node: "Ω",
  Omega: "Ω",
  parallax: "ϖ",
  pmra: "μ_α*",
  pmdec: "μ_δ",
  jitter: "σ_jit",
  gamma_kms: "γ",
  semi_amplitude_kms: "K1",
  accel_ra: "a_α*",
  accel_dec: "a_δ",
  mass_function: "f(M)",
  m2: "M2",
};

function shortLabel(name: string): string {
  return PARAM_LABELS[name] ?? name;
}

function cellBackground(r: number, isDiag: boolean): string {
  if (isDiag) return "rgba(148, 163, 184, 0.22)";
  const clamped = Math.max(-1, Math.min(1, r));
  const intensity = Math.abs(clamped);
  const alpha = 0.08 + intensity * 0.62;
  if (clamped >= 0) {
    // Positive correlation: warm amber/coral
    return `rgba(245, 158, 11, ${alpha.toFixed(3)})`;
  }
  // Negative correlation: cool sky/blue
  return `rgba(56, 189, 248, ${alpha.toFixed(3)})`;
}

export function CorrelationHeatmap({
  paramNames,
  matrix,
  ess,
  method,
}: CorrelationHeatmapProps) {
  const [hovered, setHovered] = useState<{ i: number; j: number } | null>(null);

  const n = Math.min(paramNames.length, matrix.length);
  if (n === 0) return null;

  const activeVal =
    hovered !== null ? matrix[hovered.i]?.[hovered.j] ?? null : null;

  return (
    <section className="rounded-xl border border-slate-800/90 bg-[#0b111d] p-5">
      <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Parameter Correlation Matrix
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Hover any cell to inspect posterior covariance between fitted
            orbital elements.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-[11px]">
          {method ? (
            <span className="font-mono-num rounded border border-slate-800 bg-[#080d17] px-2 py-0.5 text-slate-300">
              {method}
            </span>
          ) : null}
          {typeof ess === "number" && Number.isFinite(ess) ? (
            <span className="font-mono-num rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-emerald-300">
              ESS {Math.round(ess)}
            </span>
          ) : null}
          <div className="flex items-center gap-1.5 font-mono-num text-[10px] text-slate-400">
            <span className="text-sky-300">-1.0</span>
            <span className="inline-block h-2.5 w-16 rounded-sm bg-gradient-to-r from-sky-400/80 via-slate-800 to-amber-400/80" />
            <span className="text-amber-300">+1.0</span>
          </div>
        </div>
      </div>

      {/* Live Hover Readout */}
      <div className="mb-3 flex h-7 items-center justify-between rounded border border-slate-800/80 bg-[#080d17] px-3 font-mono-num text-xs">
        {hovered !== null && typeof activeVal === "number" ? (
          <>
            <span className="text-slate-300">
              corr({paramNames[hovered.i]}, {paramNames[hovered.j]})
            </span>
            <span
              className={
                hovered.i === hovered.j
                  ? "text-slate-300"
                  : activeVal >= 0
                    ? "text-amber-300"
                    : "text-sky-300"
              }
            >
              {activeVal >= 0 ? "+" : ""}
              {activeVal.toFixed(3)}
            </span>
          </>
        ) : (
          <span className="text-slate-500">
            Hover a matrix cell for exact Pearson correlation coefficient
          </span>
        )}
      </div>

      {/* Responsive Matrix Grid */}
      <div className="overflow-x-auto">
        <table className="border-collapse font-mono-num text-[11px]">
          <thead>
            <tr>
              <th className="p-1.5 text-left text-slate-500" />
              {paramNames.slice(0, n).map((name, j) => (
                <th
                  key={`col-${name}-${j}`}
                  className={`min-w-[44px] px-1.5 py-1 text-center font-medium ${
                    hovered?.j === j ? "text-sky-300" : "text-slate-400"
                  }`}
                  title={name}
                >
                  {shortLabel(name)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {paramNames.slice(0, n).map((rowName, i) => (
              <tr key={`row-${rowName}-${i}`}>
                <th
                  className={`pr-2.5 py-1 text-right font-medium whitespace-nowrap ${
                    hovered?.i === i ? "text-sky-300" : "text-slate-400"
                  }`}
                  title={rowName}
                >
                  {shortLabel(rowName)}
                </th>
                {paramNames.slice(0, n).map((colName, j) => {
                  const val = Number(matrix[i]?.[j] ?? 0);
                  const isDiag = i === j;
                  const isActive = hovered?.i === i && hovered?.j === j;
                  return (
                    <td
                      key={`cell-${i}-${j}`}
                      onMouseEnter={() => setHovered({ i, j })}
                      onMouseLeave={() => setHovered(null)}
                      style={{ backgroundColor: cellBackground(val, isDiag) }}
                      className={`h-8 min-w-[44px] cursor-crosshair border border-slate-900/90 px-1 text-center transition-all ${
                        isActive
                          ? "ring-1 ring-slate-100 text-white font-semibold"
                          : isDiag
                            ? "text-slate-400"
                            : Math.abs(val) > 0.45
                              ? "text-slate-50"
                              : "text-slate-300/80"
                      }`}
                      title={`corr(${rowName}, ${colName}) = ${val.toFixed(3)}`}
                    >
                      {isDiag ? "1.0" : val.toFixed(2)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
