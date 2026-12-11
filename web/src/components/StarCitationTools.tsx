"use client";

import { useState } from "react";
import { Check, Copy, FileCode2 } from "lucide-react";

interface StarCitationToolsProps {
  sourceId: string;
  latexRow: string;
}

export function StarCitationTools({
  sourceId,
  latexRow,
}: StarCitationToolsProps) {
  const [copied, setCopied] = useState<"latex" | "bibtex" | null>(null);

  const copyLatex = async () => {
    try {
      await navigator.clipboard.writeText(latexRow);
      setCopied("latex");
      window.setTimeout(() => {
        setCopied((prev) => (prev === "latex" ? null : prev));
      }, 2000);
    } catch {
      // Clipboard unavailable in restricted context
    }
  };

  const copyBibtex = async () => {
    try {
      const res = await fetch("/api/export/bibtex?inline=1", {
        cache: "no-store",
      });
      const text = res.ok
        ? await res.text()
        : `@misc{starnoodle_${sourceId},\n  title = {Gaia DR4 Orbital Solution for Source ${sourceId}},\n  note = {starnoodle Gaia DR4 Discovery Catalog}\n}\n`;
      await navigator.clipboard.writeText(text);
      setCopied("bibtex");
      window.setTimeout(() => {
        setCopied((prev) => (prev === "bibtex" ? null : prev));
      }, 2000);
    } catch {
      // Clipboard unavailable in restricted context
    }
  };

  return (
    <>
      <button
        type="button"
        onClick={copyLatex}
        className="inline-flex items-center gap-1.5 rounded-md border border-slate-700/80 bg-[#0b111d] px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-sky-500/50 hover:text-sky-200"
      >
        {copied === "latex" ? (
          <Check className="h-3.5 w-3.5 text-emerald-400" />
        ) : (
          <FileCode2 className="h-3.5 w-3.5 text-slate-400" />
        )}
        <span>{copied === "latex" ? "LaTeX Copied" : "Copy LaTeX"}</span>
      </button>

      <button
        type="button"
        onClick={copyBibtex}
        className="inline-flex items-center gap-1.5 rounded-md border border-slate-700/80 bg-[#0b111d] px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-sky-500/50 hover:text-sky-200"
      >
        {copied === "bibtex" ? (
          <Check className="h-3.5 w-3.5 text-emerald-400" />
        ) : (
          <Copy className="h-3.5 w-3.5 text-slate-400" />
        )}
        <span>{copied === "bibtex" ? "BibTeX Copied" : "Copy BibTeX"}</span>
      </button>
    </>
  );
}
