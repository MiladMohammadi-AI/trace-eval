import { type FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { post, type RunSummary, useApi } from "../api";
import { date, kind, metric } from "../format";
import { Page, Panel, State, Status } from "../ui";

type Agent = { id: string; name: string; version: string; suite: string; description: string; execution_kind: string; model: string };
type Active = { run_id: string; agent: string; status: string; done: number; total: number; error?: string };

export default function Runs() {
  const { data, error, reload } = useApi<{ items: RunSummary[]; active: Active[] }>("/runs");
  const agents = useApi<Agent[]>("/agents");
  const datasets = useApi<{ id: string; version: string }[]>("/datasets");
  const evaluators = useApi<{ id: string }[]>("/evaluators");
  const [agent, setAgent] = useState("");
  const [dataset, setDataset] = useState("1.0.0");
  const [split, setSplit] = useState("dev");
  const [repeats, setRepeats] = useState(1);
  const [excluded, setExcluded] = useState<string[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const running = data?.active.some((a) => a.status === "running") ?? false;
  useEffect(() => { if (!running) return; const timer = setInterval(reload, 1500); return () => clearInterval(timer); }, [running, reload]);
  const chosen = agents.data?.find((a) => a.id === agent);
  const start = async (event: FormEvent) => {
    event.preventDefault();
    setProblem(null);
    const all = evaluators.data?.map((e) => e.id) ?? [];
    try {
      await post("/runs", { agent, dataset, split, repeats, evaluators: excluded.length ? all.filter((e) => !excluded.includes(e)) : null });
      reload();
    } catch (e) { setProblem((e as Error).message); }
  };
  return (
    <Page title="Evaluation runs" intro="Each run records its agent, prompt, dataset and evaluator versions.">
      <Panel title="Start an evaluation" note="Held-out cases can only be run from the command line.">
        <form onSubmit={start} className="space-y-4">
          <div className="grid gap-4 md:grid-cols-[2fr_1fr_1fr_1fr]">
            <label><span className="mb-1 block text-muted">Agent version</span><select className="field" required value={agent} onChange={(e) => setAgent(e.target.value)}><option value="">Choose an agent</option>{agents.data?.map((a) => <option key={a.id} value={a.id}>{a.name} {a.version} ({kind(a.execution_kind).toLowerCase()})</option>)}</select></label>
            <label><span className="mb-1 block text-muted">Dataset</span><select className="field" value={dataset} onChange={(e) => setDataset(e.target.value)}>{datasets.data?.map((d) => <option key={d.id} value={d.id}>{d.id}</option>)}</select></label>
            <label><span className="mb-1 block text-muted">Split</span><select className="field" value={split} onChange={(e) => setSplit(e.target.value)}><option value="dev">dev</option><option value="calibration">calibration</option></select></label>
            <label><span className="mb-1 block text-muted">Repeats</span><input className="field" type="number" min={1} max={10} value={repeats} onChange={(e) => setRepeats(Number(e.target.value))} /></label>
          </div>
          {chosen && <p className="text-muted">{chosen.description}</p>}
          <details><summary className="text-muted">Evaluators ({(evaluators.data?.length ?? 0) - excluded.length} selected)</summary>
            <div className="mt-2 flex flex-wrap gap-x-5 gap-y-2">{evaluators.data?.map((e) => <label key={e.id} className="inline-flex items-center gap-2"><input type="checkbox" className="accent-cyan" checked={!excluded.includes(e.id)} onChange={() => setExcluded((x) => (x.includes(e.id) ? x.filter((i) => i !== e.id) : [...x, e.id]))} />{e.id}</label>)}</div></details>
          {(problem || agents.error) && <State error={problem ?? agents.error} />}
          <button className="btn" disabled={running || !agent}>{running ? "Evaluation running…" : "Start evaluation"}</button>
        </form>
      </Panel>
      {data?.active.map((a) => <div key={a.run_id} className="panel flex flex-wrap items-center gap-4 px-4 py-3"><Status tone={a.status === "running" ? "none" : "bad"}>{a.status === "running" ? "Running" : a.status === "failed" ? "Failed" : "Interrupted"}</Status><span>{a.agent}</span>{a.status === "running" && a.total > 0 && <><progress className="h-2 flex-1 accent-cyan" value={a.done} max={a.total} /><span className="tabular-nums">{a.done} of {a.total}</span></>}{a.error && <span className="text-muted">{a.error}</span>}</div>)}
      {!data ? <State error={error} loading /> : (
        <Panel title="Completed runs" pad={false}>{!data.items.length ? <State empty="No runs yet. Start one above." /> :
          <table className="tbl"><thead><tr><th>Agent</th><th>Suite</th><th>Model</th><th className="num">Cases</th><th className="num">Success</th><th className="num">P95 latency</th><th className="num">Judge pass</th><th>Started</th></tr></thead>
            <tbody>{data.items.map((r) => <tr key={r.run_id}><td><Link className="text-cyan hover:underline" to={`/runs/${r.run_id}`}>{r.agent.name} {r.agent.version}</Link></td><td>{r.dataset.suite}, {r.dataset.split}</td><td>{r.model}<br /><span className="text-xs text-muted">{kind(r.execution_kind)}</span></td><td className="num">{r.dataset.case_ids.length}{r.repeats > 1 && ` × ${r.repeats}`}</td><td className="num">{metric(r.metrics.task_success_rate)}</td><td className="num">{metric(r.metrics.latency_p95_ms)}</td><td className="num">{r.has_judge ? metric(r.metrics.judge_pass_rate) : "Not judged"}</td><td className="whitespace-nowrap">{date(r.created_at)}</td></tr>)}</tbody></table>}</Panel>)}
    </Page>
  );
}
