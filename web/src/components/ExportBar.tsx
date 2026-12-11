"use client";

import { useState } from "react";
import { Check, Copy, Download, FileCode2, FileText } from "lucide-react";

type CopyKey = "bibtex" | "latex" | null;

export function ExportBar() {
  const [copied, setCopied] = useState<CopyKey>(null);
  const [busy, setBusy] = useState<CopyKey>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const copyExport = async (format: "bibtex" | "latex") => {
    setBusy(format);
    setErrorMsg(null);
    try {
      const res = await fetch(`/api/export/${format}?inline=1`, {
        cache: "no-store",
      });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }
      const text = await res.text();
      await navigator.clipboard.writeText(text);
      setCopied(format);
      window.setTimeout(() => {
        setCopied((prev) => (prev === format ? null : prev));
      }, 2200);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : `Failed to copy ${format}`
      );
    } finally {
      setBusy(null);
    }
  };

  return (
    <section
      aria-label="Academic export and citation tools"
      className="rounded-xl border border-slate-800/90 bg-[#0b111d] px-4 py-3"
    >
      <div className="flex flex-col gap-2.5 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-center gap-2 text-xs">
          <FileText className="h-3.5 w-3.5 text-sky-400" />
          <span className="font-semibold uppercase tracking-wider text-slate-300">
            Publication Export &amp; Citations
          </span>
          {errorMsg ? (
            <span className="font-mono-num text-[11px] text-rose-300">
              ({errorMsg})
            </span>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => copyExport("bibtex")}
            disabled={busy === "bibtex"}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700/80 bg-[#080d17] px-2.5 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-sky-500/50 hover:text-sky-200 disabled:opacity-60"
          >
            {copied === "bibtex" ? (
              <Check className="h-3.5 w-3.5 text-emerald-400" />
            ) : (
              <Copy className="h-3.5 w-3.5 text-slate-400" />
            )}
            <span>{copied === "bibtex" ? "BibTeX Copied" : "Copy BibTeX"}</span>
          </button>

          <button
            type="button"
            onClick={() => copyExport("latex")}
            disabled={busy === "latex"}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700/80 bg-[#080d17] px-2.5 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-sky-500/50 hover:text-sky-200 disabled:opacity-60"
          >
            {copied === "latex" ? (
              <Check className="h-3.5 w-3.5 text-emerald-400" />
            ) : (
              <FileCode2 className="h-3.5 w-3.5 text-slate-400" />
            )}
            <span>
              {copied === "latex" ? "AASTeX Copied" : "Copy AASTeX Table"}
            </span>
          </button>

          <a
            href="/api/export/ecsv"
            download="starnoodle_discoveries.ecsv"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-800 bg-[#080d17] px-2.5 py-1.5 font-mono-num text-xs text-slate-300 transition-colors hover:border-sky-500/50 hover:text-sky-200"
          >
            <Download className="h-3.5 w-3.5 text-slate-400" />
            <span>ECSV</span>
          </a>

          <a
            href="/api/export/votable"
            download="starnoodle_discoveries.vot"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-800 bg-[#080d17] px-2.5 py-1.5 font-mono-num text-xs text-slate-300 transition-colors hover:border-sky-500/50 hover:text-sky-200"
          >
            <Download className="h-3.5 w-3.5 text-slate-400" />
            <span>VOTable</span>
          </a>

          <a
            href="/api/export/provenance"
            download="starnoodle_provenance.json"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-800 bg-[#080d17] px-2.5 py-1.5 font-mono-num text-xs text-slate-300 transition-colors hover:border-sky-500/50 hover:text-sky-200"
          >
            <Download className="h-3.5 w-3.5 text-slate-400" />
            <span>Provenance JSON</span>
          </a>
        </div>
      </div>
    </section>
  );
}
