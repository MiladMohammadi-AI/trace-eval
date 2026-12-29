import type { Comparison } from "./api";
import { PairedBars } from "./charts";
import { label } from "./format";
import { Code, OutcomeStatus, Panel, Status } from "./ui";

const RATES = ["task_success_rate", "mean_score", "tool_selection_accuracy", "structured_output_validity", "citation_accuracy", "error_rate"];
const signed = (v: number, relative: boolean) => (relative ? `${v > 0 ? "+" : ""}${(v * 100).toFixed(1)}%` : `${v > 0 ? "+" : ""}${v.toFixed(3)}`);
const number = (v: number | null) => (v == null ? "–" : v.toLocaleString("en", { maximumFractionDigits: 3 }));

const pValue = (p: number) => (p < 0.001 ? "< 0.001" : `= ${p.toFixed(3)}`);

export function ComparisonView({ item }: { item: Comparison }) {
  const pairs = (names: string[], scale: number) => item.metrics.filter((m) => names.includes(m.metric) && m.baseline != null).map((m) => ({ name: label(m.metric), baseline: m.baseline! * scale, candidate: m.candidate == null ? null : m.candidate * scale }));
  const quality = pairs(RATES, 100);
  const latency = pairs(["latency_p50_ms", "latency_p95_ms"], 1);
  return (
    <div className="space-y-6">
      <div className="panel flex flex-wrap items-center justify-between gap-4 p-4">
        <div><p className="text-lg font-semibold">{item.candidate.agent} {item.baseline.version} → {item.candidate.version}</p><p className="text-muted">{item.candidate.suite}, {item.candidate.split} split{item.success_test && `. ${item.success_test.lost} cases lost, ${item.success_test.gained} gained, exact McNemar p ${pValue(item.success_test.p_value)}`}</p></div>
        <OutcomeStatus value={item.overall} />
      </div>
      {!item.valid && <Panel title="These runs cannot be compared"><ul className="list-disc pl-5">{item.invalid_reasons.map((r) => <li key={r}>{r}</li>)}</ul></Panel>}
      {item.notes.map((n) => <p key={n} className="text-muted">{n}</p>)}
      {item.valid && <>
        <div className={`grid gap-6 ${quality.length && latency.length ? "xl:grid-cols-2" : ""}`}>
          {quality.length > 0 && <Panel title="Quality"><PairedBars data={quality} unit="%" label="Quality metrics for baseline and candidate" /></Panel>}
          {latency.length > 0 && <Panel title="Latency in ms"><PairedBars data={latency} unit="ms" label="Latency for baseline and candidate" /></Panel>}
        </div>
        <Panel title="Evidence" note="A positive change means the candidate is worse. Intervals are 95% paired bootstrap intervals." pad={false}>
          <table className="tbl"><thead><tr><th>Metric</th><th className="num">Baseline</th><th className="num">Candidate</th><th className="num">Change</th><th className="num">Interval</th><th>Outcome</th></tr></thead>
            <tbody>{item.metrics.map((m) => <tr key={m.metric}><td>{label(m.metric)}</td><td className="num">{number(m.baseline)}</td><td className="num">{number(m.candidate)}</td><td className="num">{m.worsening == null ? "–" : signed(m.worsening, m.relative)}</td><td className="num whitespace-nowrap">{m.interval ? `${signed(m.interval[0], m.relative)} to ${signed(m.interval[1], m.relative)}` : "–"}</td><td><OutcomeStatus value={m.outcome} /><p className="text-xs text-muted">{m.explanation}</p></td></tr>)}</tbody></table>
        </Panel>
        {item.regressed_cases.length > 0 && <Panel title="Cases that got worse"><ul className="space-y-1.5">{item.regressed_cases.map((c) => <li key={c.case_id}><Status tone="bad"><Code>{c.case_id}</Code></Status> <span className="text-muted">{c.failed_checks.join(", ")}</span></li>)}</ul></Panel>}
      </>}
      {item.config_changes.length > 0 && <Panel title="Configuration changes" pad={false}><table className="tbl"><thead><tr><th>Setting</th><th>Baseline</th><th>Candidate</th></tr></thead><tbody>{item.config_changes.map((c) => <tr key={c.path}><td><Code>{c.path}</Code></td><td className="max-w-md break-words whitespace-pre-wrap">{c.baseline == null ? "Not set" : String(c.baseline)}</td><td className="max-w-md break-words whitespace-pre-wrap">{c.candidate == null ? "Not set" : String(c.candidate)}</td></tr>)}</tbody></table></Panel>}
    </div>
  );
}
