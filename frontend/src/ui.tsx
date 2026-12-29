import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import type { Outcome, RunSummary } from "./api";
import { kind, sentence } from "./format";

export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
      <g fill="none" strokeLinecap="round" strokeWidth="7">
        <path d="M11 17h42" stroke="#22d3ee" /><path d="M19 31h15" stroke="#8b5cf6" />
        <path d="m26 45 8 8 19-22" stroke="#34d399" strokeLinejoin="round" />
      </g>
    </svg>
  );
}

export function Page({ title, intro, actions, children }: { title: string; intro?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <main className="mx-auto w-full min-w-0 max-w-[1280px] px-5 py-7 md:px-8">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div><h1>{title}</h1>{intro && <p className="mt-1 max-w-[72ch] text-muted">{intro}</p>}</div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </header>
      <div className="space-y-6">{children}</div>
    </main>
  );
}

export function Panel({ title, note, children, pad = true }: { title?: string; note?: ReactNode; children: ReactNode; pad?: boolean }) {
  return (
    <section className="panel overflow-hidden">
      {title && <div className="border-b border-line px-4 py-3"><h2>{title}</h2>{note && <p className="mt-0.5 text-muted">{note}</p>}</div>}
      <div className={pad ? "p-4" : "overflow-x-auto"}>{children}</div>
    </section>
  );
}

export function Stats({ items }: { items: { name: string; value: string; note?: string }[] }) {
  return (
    <dl className="panel grid grid-cols-2 gap-px overflow-hidden bg-line md:grid-cols-4">
      {items.map((item) => (
        <div key={item.name} className="bg-panel p-4">
          <dt className="text-muted">{item.name}</dt>
          <dd className={`mt-1 font-semibold tracking-tight ${item.value.length > 9 ? "text-lg" : "text-2xl"}`}>{item.value}</dd>
          {item.note && <dd className="mt-0.5 text-xs text-muted">{item.note}</dd>}
        </div>
      ))}
    </dl>
  );
}

const TONES = { good: ["✓", "text-good"], bad: ["✕", "text-bad"], warn: ["!", "text-warn"], none: ["–", "text-muted"] } as const;
export type Tone = keyof typeof TONES;

export function Status({ tone, children }: { tone: Tone; children: ReactNode }) {
  const [icon, color] = TONES[tone];
  return <span className={`inline-flex items-center gap-1.5 whitespace-nowrap font-medium ${color}`}><span aria-hidden="true" className="font-mono">{icon}</span>{children}</span>;
}

const OUTCOMES: Record<Outcome, Tone> = {
  improvement: "good", acceptable_variation: "good", warning: "warn", regression: "bad", insufficient_evidence: "warn", invalid_comparison: "none",
};
export const OutcomeStatus = ({ value }: { value: Outcome }) => <Status tone={OUTCOMES[value]}>{sentence(value)}</Status>;

export function State({ error, loading, empty }: { error?: string | null; loading?: boolean; empty?: ReactNode }) {
  if (error) return <div role="alert" className="panel border-bad/50 p-4 text-bad">{error}</div>;
  if (loading) return <div role="status" className="panel p-6 text-muted">Loading…</div>;
  return <div className="p-6 text-muted">{empty}</div>;
}

export const Code = ({ children }: { children: ReactNode }) => <code className="font-mono text-[0.92em] text-text/90 break-all">{children}</code>;
export const TraceLink = ({ id }: { id: string }) => <Link className="font-mono text-cyan hover:underline" to={`/traces/${id}`}>{id.slice(0, 8)}</Link>;

export function RunSelect({ id, name, runs, value, onChange }: { id: string; name: string; runs: RunSummary[]; value: string; onChange: (value: string) => void }) {
  return (
    <label className="block min-w-0 flex-1" htmlFor={id}>
      <span className="mb-1 block text-muted">{name}</span>
      <select id={id} className="field" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Choose a run</option>
        {runs.map((r) => (
          <option key={r.run_id} value={r.run_id}>{`${r.agent.name} ${r.agent.version}, ${r.dataset.split}, ${kind(r.execution_kind).toLowerCase()}, ${r.run_id.slice(-6)}`}</option>
        ))}
      </select>
    </label>
  );
}
