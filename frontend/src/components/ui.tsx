import type { ReactNode } from "react";
import { useConfig } from "../api/queries";

export function Card({ children }: { children: ReactNode }) {
  return <section className="rounded-xl border border-slate-200 bg-white p-4 sm:p-6">{children}</section>;
}

/** Details that are there when wanted and out of the way otherwise. */
export function Folded({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="rounded-xl border border-slate-200 bg-white">
      <summary className="cursor-pointer p-4 font-semibold sm:px-6">{title}</summary>
      <div className="px-4 pb-4 sm:px-6 sm:pb-6">{children}</div>
    </details>
  );
}

/** The running extraction mode must always be visible. */
export function ModeBadge() {
  const config = useConfig();
  if (!config.data) return null;
  return (
    <span className="rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-800">
      {config.data.extraction_mode === "offline"
        ? "Modus: Offline (Regeln, ohne KI)"
        : `Modus: Ollama (lokale KI, ${config.data.model})`}
    </span>
  );
}

export function PageHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <header className="mb-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{title}</h1>
        <ModeBadge />
      </div>
      {subtitle && <p className="mt-1 text-slate-600">{subtitle}</p>}
    </header>
  );
}

export const primaryButton =
  "rounded-lg bg-blue-700 px-4 py-2 font-medium text-white hover:bg-blue-800 disabled:opacity-50";
export const secondaryButton =
  "rounded-lg border border-slate-300 bg-white px-4 py-2 hover:bg-slate-100 disabled:opacity-50";
export const input = "mt-1 w-full rounded-lg border border-slate-300 px-3 py-2";
