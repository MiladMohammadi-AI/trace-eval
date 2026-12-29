import { useState } from "react";
import { type GateConfig, type GateDecision, post, type RunSummary, useApi } from "../api";
import { date, label, sentence } from "../format";
import { Page, Panel, RunSelect, State, Status, type Tone } from "../ui";

const TONE: Record<string, Tone> = { pass: "good", fail: "bad", warn: "warn", missing: "warn" };
const SOURCE: Record<string, string> = { "github-actions": "GitHub Actions", dashboard: "Dashboard", local: "Command line" };

export default function Gates() {
  const { data, error, reload } = useApi<{ configs: Record<string, GateConfig>; decisions: GateDecision[] }>("/gates");
  const runs = useApi<{ items: RunSummary[] }>("/runs");
  const [gate, setGate] = useState("pull-request");
  const [baseline, setBaseline] = useState("");
  const [candidate, setCandidate] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  if (!data) return <Page title="Quality gates"><State error={error} loading /></Page>;
  const config = data.configs[gate];
  const decision = data.decisions.find((d) => d.gate_id === open) ?? data.decisions[0];
  const apply = async () => {
    setProblem(null);
    try { const made = await post<GateDecision>("/gates", { gate, baseline, candidate }); setOpen(made.gate_id); reload(); } catch (e) { setProblem((e as Error).message); }
  };
  return (
    <Page title="Quality gates" intro="A gate turns a run into a pass or fail for CI. It blocks a merge only if the check is required in your branch protection rules.">
      <div className="grid items-start gap-6 xl:grid-cols-2">
        <Panel title="Apply a gate"><div className="space-y-4">
          <label className="block"><span className="mb-1 block text-muted">Gate</span><select className="field" value={gate} onChange={(e) => setGate(e.target.value)}>{Object.keys(data.configs).map((k) => <option key={k}>{k}</option>)}</select></label>
          <RunSelect id="gate-baseline" name="Baseline" runs={runs.data?.items ?? []} value={baseline} onChange={setBaseline} />
          <RunSelect id="gate-candidate" name="Candidate" runs={runs.data?.items ?? []} value={candidate} onChange={setCandidate} />
          {problem && <State error={problem} />}
          <button className="btn" disabled={!baseline || !candidate} onClick={apply}>Apply gate</button></div></Panel>
        {config && <Panel title={`Thresholds: ${config.name} ${config.version}`} note={`${config.description} Needs at least ${config.minimum_cases} cases.`} pad={false}><table className="tbl"><thead><tr><th>Metric</th><th>Rule</th><th className="num">Limit</th><th>Required</th></tr></thead><tbody>{config.criteria.map((c) => <tr key={c.metric + c.type}><td>{label(c.metric)}</td><td>{sentence(c.type)}</td><td className="num">{c.value}</td><td>{c.required ? "Yes" : "No"}</td></tr>)}</tbody></table></Panel>}
      </div>
      {decision && <Panel title={`${decision.candidate.agent} ${decision.baseline ? `${decision.baseline.version} → ` : ""}${decision.candidate.version}`} note={`${decision.gate.name} ${decision.gate.version}, ${date(decision.created_at)}`} pad={false}>
        <div className="flex flex-wrap items-center gap-4 border-b border-line px-4 py-4"><span className="text-xl"><Status tone={decision.passed ? "good" : "bad"}>{decision.passed ? "Gate passed" : "Gate failed"}</Status></span><span>{decision.summary}</span><span className="text-muted">Exit code {decision.exit_code}</span></div>
        <table className="tbl"><thead><tr><th>Criterion</th><th className="num">Limit</th><th className="num">Measured</th><th>Status</th><th>Evidence</th></tr></thead><tbody>{decision.criteria.map((c) => <tr key={c.id}><td>{label(c.metric)}<br /><span className="text-xs text-muted">{sentence(c.type)}{!c.required && ", not required"}</span></td><td className="num">{c.limit}</td><td className="num">{c.actual == null ? "–" : c.actual.toLocaleString("en", { maximumFractionDigits: 4 })}</td><td><Status tone={TONE[c.status] ?? "none"}>{sentence(c.status)}</Status></td><td className="text-muted">{c.explanation}</td></tr>)}</tbody></table>
        {decision.comparison && decision.comparison.regressed_cases.length > 0 && <p className="border-t border-line px-4 py-3">Cases that got worse: {decision.comparison.regressed_cases.map((c) => c.case_id).join(", ")}</p>}
      </Panel>}
      <Panel title="Decisions" pad={false}>{!data.decisions.length ? <State empty="No gate decisions yet." /> : <table className="tbl"><thead><tr><th>Candidate</th><th>Gate</th><th>Decision</th><th>Source</th><th>Decided</th></tr></thead><tbody>{data.decisions.map((d) => <tr key={d.gate_id}><td><button className="text-left text-cyan hover:underline" onClick={() => setOpen(d.gate_id)}>{d.candidate.agent} {d.candidate.version}</button></td><td>{d.gate.name}</td><td><Status tone={d.passed ? "good" : "bad"}>{d.passed ? "Passed" : `Failed (exit ${d.exit_code})`}</Status></td><td>{SOURCE[d.source] ?? d.source}</td><td className="whitespace-nowrap">{date(d.created_at)}</td></tr>)}</tbody></table>}</Panel>
    </Page>
  );
}
