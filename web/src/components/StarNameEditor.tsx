"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Check, Pencil, X } from "lucide-react";

interface StarNameEditorProps {
  sourceId: string;
  initialName: string | null;
}

export function StarNameEditor({
  sourceId,
  initialName,
}: StarNameEditorProps) {
  const router = useRouter();
  const [name, setName] = useState<string | null>(initialName);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(initialName ?? "");
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const submitName = async (nextValue: string | null) => {
    setSaving(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await fetch(`/api/discoveries/${sourceId}/name`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ custom_name: nextValue }),
      });
      const payload = (await res.json()) as {
        custom_name?: string | null;
        error?: string;
      };
      if (!res.ok) {
        throw new Error(payload.error ?? `HTTP ${res.status}`);
      }
      const saved = payload.custom_name ?? null;
      setName(saved);
      setDraft(saved ?? "");
      setEditing(false);
      setStatusMsg(saved ? "Saved" : "Cleared");
      router.refresh();
      window.setTimeout(() => setStatusMsg(null), 2200);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  };

  if (editing) {
    return (
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submitName(draft);
        }}
        className="mt-2 flex flex-wrap items-center gap-2"
      >
        <input
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          maxLength={64}
          placeholder="Custom discovery name (max 64 chars)..."
          aria-label="Custom discovery name"
          autoFocus
          className="w-64 rounded-md border border-sky-500/50 bg-[#080d17] px-2.5 py-1 text-xs text-slate-100 placeholder:text-slate-500 focus:border-sky-400 focus:outline-none sm:w-80"
        />
        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-1 rounded-md border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-1 text-xs font-medium text-emerald-200 hover:bg-emerald-500/25 disabled:opacity-60"
        >
          <Check className="h-3.5 w-3.5" />
          <span>{saving ? "Saving..." : "Save"}</span>
        </button>
        {name ? (
          <button
            type="button"
            disabled={saving}
            onClick={() => void submitName("")}
            className="rounded-md border border-rose-500/35 bg-rose-500/10 px-2.5 py-1 text-xs font-medium text-rose-200 hover:bg-rose-500/20 disabled:opacity-60"
          >
            Clear
          </button>
        ) : null}
        <button
          type="button"
          disabled={saving}
          onClick={() => {
            setDraft(name ?? "");
            setEditing(false);
            setErrorMsg(null);
          }}
          className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-[#0b111d] px-2 py-1 text-xs text-slate-400 hover:text-slate-200"
        >
          <X className="h-3.5 w-3.5" />
          <span>Cancel</span>
        </button>
        {errorMsg ? (
          <span className="font-mono-num text-xs text-rose-300">
            {errorMsg}
          </span>
        ) : null}
      </form>
    );
  }

  return (
    <div className="mt-2 flex flex-wrap items-center gap-2">
      {name ? (
        <span className="rounded-md border border-sky-500/35 bg-sky-500/10 px-2.5 py-0.5 text-sm font-medium text-sky-100">
          {name}
        </span>
      ) : null}
      <button
        type="button"
        onClick={() => {
          setDraft(name ?? "");
          setEditing(true);
          setErrorMsg(null);
        }}
        className="inline-flex items-center gap-1 rounded-md border border-slate-700/80 bg-[#0b111d] px-2.5 py-1 text-xs font-medium text-slate-300 transition-colors hover:border-sky-500/50 hover:text-sky-200"
      >
        <Pencil className="h-3 w-3 text-slate-400" />
        <span>{name ? "Rename" : "Name discovery"}</span>
      </button>
      {statusMsg ? (
        <span className="font-mono-num text-xs text-emerald-300">
          {statusMsg}
        </span>
      ) : null}
    </div>
  );
}
