import { useState } from "react";
import { Link } from "react-router-dom";
import { type Outcome, type RunSummary, useApi } from "../api";
import { Trend } from "../charts";
import { count, date, kind, label, metric, ms, usd } from "../format";
import { OutcomeStatus, Page, Panel, State, Stats } from "../ui";

type Data = {
  traces: { traces: number; agent_traces: number; failed: number; input_tokens: number | null; output_tokens: number | null; latency_p50_ms: number | null; latency_p95_ms: number | null };
  evaluations: { runs: number; passed: number; failed: number }; estimated_cost_usd: number | null;
  alerts: { comparison_id: string; agent: string; baseline: string; candidate: string; outcome: Outcome; metrics: string[] }[]; runs: RunSummary[];
};

export default function Overview() {
  const { data, error } = useApi<Data>("/overview");
  const [agent, setAgent] = useState("");
  if (!data) return <Page title="Overview"><State error={error} loading /></Page>;
  if (!data.traces.traces && !data.runs.length)
    return <Page title="Overview"><Panel><State empty={<>Nothing is recorded yet. Send traces to <code>/v1/traces</code> or <Link className="text-cyan" to="/runs">start an evaluation</Link>.</>} /></Panel></Page>;
  const agents = [...new Set(data.runs.map((r) => r.agent.name))];
  const chosen = agent || agents[0];
  const trend = data.runs.filter((r) => r.agent.name === chosen && r.dataset.split === "dev" && r.metrics.task_success_rate?.value != null).reverse()
    .map((r) => ({ name: r.agent.version, value: r.metrics.task_success_rate!.value! * 100 }));
  const t = data.traces;
  return (
    <Page title="Overview" intro="Recorded traces and evaluation results on this server.">
      <Stats items={[
        { name: "Traces", value: count(t.traces), note: `${count(t.agent_traces)} agent executions` },
        { name: "Checks passed", value: count(data.evaluations.passed), note: `in ${count(data.evaluations.runs)} evaluation runs` },
        { name: "Checks failed", value: count(data.evaluations.failed) },
        { name: "Failed traces", value: count(t.failed) },
        { name: "Median trace duration", value: ms(t.latency_p50_ms), note: "all agents and models" },
        { name: "P95 trace duration", value: ms(t.latency_p95_ms), note: "all agents and models" },
        { name: "Tokens in / out", value: t.input_tokens == null ? "Not reported" : `${count(t.input_tokens)} / ${count(t.output_tokens)}`, note: "reported by providers" },
        { name: "Estimated cost", value: usd(data.estimated_cost_usd), note: "local models have no provider charge" },
      ]} />
      <div className="grid gap-6 xl:grid-cols-[3fr_2fr]">
        <Panel title="Task success by version" note="Dev split, oldest run first">
          <label className="mb-3 block max-w-xs"><span className="sr-only">Agent</span><select className="field" value={chosen} onChange={(e) => setAgent(e.target.value)}>{agents.map((a) => <option key={a}>{a}</option>)}</select></label>
          {trend.length ? <Trend data={trend} label={`Task success for ${chosen}: ${trend.map((p) => `${p.name} ${p.value.toFixed(0)}%`).join(", ")}`} /> : <State empty="No dev runs for this agent." />}
        </Panel>
        <Panel title="Needs attention" pad={false}>
          {data.alerts.length ? <ul className="divide-y divide-line">{data.alerts.map((a) => (
            <li key={a.comparison_id}><Link to={`/regressions?id=${a.comparison_id}`} className="block px-4 py-3 hover:bg-raised">
              <OutcomeStatus value={a.outcome} /><p className="mt-1">{a.agent} {a.baseline} → {a.candidate}</p>
              {a.metrics.length > 0 && <p className="text-muted">{a.metrics.map(label).join(", ")}</p>}
            </Link></li>))}</ul> : <State empty="No comparison needs attention." />}
        </Panel>
      </div>
      <Panel title="Recent runs" pad={false}>
        <table className="tbl"><thead><tr><th>Agent</th><th>Suite</th><th>Engine</th><th className="num">Success</th><th className="num">Median latency</th><th>Started</th></tr></thead>
          <tbody>{data.runs.slice(0, 8).map((r) => (
            <tr key={r.run_id}><td><Link className="text-cyan hover:underline" to={`/runs/${r.run_id}`}>{r.agent.name} {r.agent.version}</Link></td><td>{r.dataset.suite}, {r.dataset.split}</td><td>{kind(r.execution_kind)}</td><td className="num">{metric(r.metrics.task_success_rate)}</td><td className="num">{metric(r.metrics.latency_p50_ms)}</td><td className="whitespace-nowrap">{date(r.created_at)}</td></tr>))}</tbody></table>
      </Panel>
    </Page>
  );
}
