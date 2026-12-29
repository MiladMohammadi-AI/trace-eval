import { useState } from "react";
import { useParams } from "react-router-dom";
import { type Run, useApi } from "../api";
import { date, kind, label, metric, ms } from "../format";
import { Code, Page, Panel, State, Status, TraceLink } from "../ui";

export default function RunDetail() {
  const { id = "" } = useParams();
  const { data, error } = useApi<Run>(`/runs/${id}`);
  const [failedOnly, setFailedOnly] = useState(false);
  if (!data) return <Page title="Evaluation run"><State error={error} loading /></Page>;
  const cases = data.cases.filter((c) => !failedOnly || !c.success);
  return (
    <Page title={`${data.agent.name} ${data.agent.version}`} intro={`${data.agent.description} ${data.dataset.suite}, ${data.dataset.split} split, ${date(data.created_at)}.`}>
      {data.judge_withheld && <Panel><Status tone="warn">The LLM judge's results are hidden until a reviewer has finished labelling these answers.</Status></Panel>}
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Panel title="Metrics" pad={false}><table className="tbl"><tbody>{Object.entries(data.metrics).filter(([, m]) => m.samples || m.missing).map(([k, m]) => <tr key={k}><td>{label(k)}</td><td className="num">{metric(m)}</td><td className="num text-muted">{m.samples} samples{m.missing > 0 && `, ${m.missing} missing`}</td></tr>)}</tbody></table></Panel>
        <Panel title="Versions" pad={false}><table className="tbl"><tbody>
          {([["Run", data.run_id], ["Engine", kind(data.execution_kind)], ["Model", data.agent.config.model.id], ["Model weights", data.agent.model_digest ?? "Not reported"], ["Agent configuration", data.agent.hash], ...Object.entries(data.agent.components).map(([k, v]) => [`Component: ${k}`, v]), ["Dataset", `${data.dataset.name} ${data.dataset.version} (${data.dataset.hash})`], ["Processor", String(data.environment.processor)], ["Python", String(data.environment.python)]] as [string, string][]).map(([k, v]) => <tr key={k}><td className="text-muted">{k}</td><td><Code>{v}</Code></td></tr>)}
        </tbody></table></Panel>
      </div>
      <Panel title="Cases" pad={false}>
        <label className="flex items-center gap-2 border-b border-line px-4 py-2.5"><input type="checkbox" className="accent-cyan" checked={failedOnly} onChange={(e) => setFailedOnly(e.target.checked)} />Failed cases only</label>
        {!cases.length && <State empty="No failed cases." />}
        <ul className="divide-y divide-line">{cases.map((c) => (
          <li key={`${c.case_id}-${c.repeat}`}><details><summary className="flex flex-wrap items-center gap-4 px-4 py-3 hover:bg-raised"><Status tone={c.success ? "good" : "bad"}>{c.success ? "Pass" : "Fail"}</Status><Code>{c.case_id}</Code><span className="min-w-[200px] flex-1">{c.input}</span><span className="tabular-nums text-muted">{ms(c.result.latency_ms)}</span></summary>
            <div className="grid gap-5 bg-ink/40 px-4 py-4 lg:grid-cols-2">
              <div><h3 className="mb-1 font-medium">Response</h3><p className="break-words whitespace-pre-wrap">{c.result.error ?? c.result.output}</p>
                {c.result.tool_calls.length > 0 && <p className="mt-3 text-muted">Tools: {c.result.tool_calls.map((t) => `${t.name} (${t.status}${t.attempts > 1 ? `, ${t.attempts} attempts` : ""})`).join(", ")}</p>}
                {c.result.documents.length > 0 && <p className="mt-3 text-muted">Retrieved: {c.result.documents.join(", ")}</p>}
                {c.result.trace_id && <p className="mt-3 text-muted">Trace: <TraceLink id={c.result.trace_id} /></p>}
                {c.judge && <div className="mt-4 border-t border-line pt-3"><h3 className="font-medium">LLM judge ({c.judge.model})</h3>{c.judge.status === "ok" ? <><p><Status tone={c.judge.passed ? "good" : "bad"}>{c.judge.passed ? "Pass" : "Fail"}</Status> with a mean of {c.judge.mean_score?.toFixed(1)} out of 5</p><p className="mt-1 text-muted">{c.judge.explanation}</p></> : <p className="text-warn">{c.judge.error}</p>}</div>}</div>
              <div><h3 className="mb-1 font-medium">Checks</h3><ul className="space-y-2">{c.evaluations.map((e) => <li key={e.evaluator}><Status tone={e.passed ? "good" : "bad"}>{e.evaluator}</Status><p className="text-muted">{e.explanation}</p></li>)}</ul></div>
            </div></details></li>))}</ul>
      </Panel>
    </Page>
  );
}
