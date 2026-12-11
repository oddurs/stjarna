"use client";

import { useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Columns2,
  Download,
  Printer,
  Rows2,
} from "lucide-react";

interface PaperLayoutShellProps {
  children: React.ReactNode;
}

export function PaperLayoutShell({ children }: PaperLayoutShellProps) {
  const [twoColumn, setTwoColumn] = useState(false);

  return (
    <div className="min-h-screen pb-16">
      {/* Sticky Observatory Toolbar (hidden in print) */}
      <div className="no-print sticky top-0 z-30 border-b border-slate-800/90 bg-[#060911]/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 font-medium text-slate-300 transition-colors hover:text-sky-300"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Catalog</span>
            </Link>
            <span className="text-slate-700">·</span>
            <Link
              href="/methods"
              className="text-slate-400 transition-colors hover:text-sky-300"
            >
              Methods &amp; Calibration
            </Link>
            <span className="text-slate-700">·</span>
            <Link
              href="/submission"
              className="text-slate-400 transition-colors hover:text-sky-300"
            >
              Submission Bundle
            </Link>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Column Layout Toggle */}
            <div
              role="group"
              aria-label="Column layout"
              className="hidden items-center rounded-md border border-slate-800 bg-[#0b111d] p-0.5 lg:inline-flex"
            >
              <button
                type="button"
                onClick={() => setTwoColumn(false)}
                className={`inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium transition-colors ${
                  !twoColumn
                    ? "bg-sky-500/20 text-sky-200"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <Rows2 className="h-3 w-3" />
                <span>Single Column</span>
              </button>
              <button
                type="button"
                onClick={() => setTwoColumn(true)}
                className={`inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium transition-colors ${
                  twoColumn
                    ? "bg-sky-500/20 text-sky-200"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <Columns2 className="h-3 w-3" />
                <span>Journal 2-Column</span>
              </button>
            </div>

            <button
              type="button"
              onClick={() => window.print()}
              className="inline-flex items-center gap-1.5 rounded-md border border-sky-500/45 bg-sky-500/15 px-3 py-1.5 text-xs font-medium text-sky-100 transition-colors hover:bg-sky-500/25"
            >
              <Printer className="h-3.5 w-3.5 text-sky-300" />
              <span>Print / Save as PDF</span>
            </button>

            <a
              href="/api/export/rnaas"
              download="manuscript_rnaas.tex"
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-700/80 bg-[#0b111d] px-2.5 py-1.5 font-mono-num text-xs text-slate-200 transition-colors hover:border-sky-500/50 hover:text-sky-200"
            >
              <Download className="h-3.5 w-3.5 text-slate-400" />
              <span>.tex</span>
            </a>

            <a
              href="/api/export/bibtex"
              download="stjarna_references.bib"
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-700/80 bg-[#0b111d] px-2.5 py-1.5 font-mono-num text-xs text-slate-200 transition-colors hover:border-sky-500/50 hover:text-sky-200"
            >
              <Download className="h-3.5 w-3.5 text-slate-400" />
              <span>.bib</span>
            </a>

            <a
              href="/api/export/publishable-ecsv"
              download="catalog_publishable.ecsv"
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-700/80 bg-[#0b111d] px-2.5 py-1.5 font-mono-num text-xs text-slate-200 transition-colors hover:border-sky-500/50 hover:text-sky-200"
            >
              <Download className="h-3.5 w-3.5 text-slate-400" />
              <span>ECSV</span>
            </a>
          </div>
        </div>
      </div>

      {/* Crisp White Journal Sheet */}
      <div className="mx-auto mt-6 max-w-5xl px-3 sm:px-6 print:mt-0 print:px-0">
        <article
          data-columns={twoColumn ? "two" : "single"}
          className={`paper-sheet font-serif-paper rounded-sm border border-slate-300/80 bg-white px-6 py-10 text-slate-900 shadow-2xl sm:px-12 sm:py-14 ${
            twoColumn ? "paper-two-col" : ""
          }`}
        >
          {children}
        </article>
      </div>

      <style jsx global>{`
        @media (min-width: 1024px) {
          .paper-two-col .paper-prose-columns {
            column-count: 2;
            column-gap: 2.25rem;
          }
          .paper-two-col .paper-span-all {
            column-span: all;
          }
        }
      `}</style>
    </div>
  );
}
