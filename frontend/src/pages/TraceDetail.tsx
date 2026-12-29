import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, download, type Trace, useApi } from "../api";
import { count, date, ms, sentence } from "../format";
import { buildTree } from "../tree";
import { Code, Page, Panel, State, Stats, Status } from "../ui";

const COLORS: Record<string, string> = { agent: "#22d3ee", model: "#8b5cf6", tool: "#3b82f6", retrieval: "#ec4899", evaluation: "#64748b", response: "#0891b2", case: "#94a3b8" };
const color = (category: string) => COLORS[category] ?? "#94a3b8";

export default function TraceDetail() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { data, error } = useApi<Trace>(`/traces/${id}`);
  const [selected, setSelected] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  if (!data) return <Page title="Trace"><State error={error} loading /></Page>;
  const rows = buildTree(data.spans);
  const span = data.spans.find((s) => s.span_id === selected) ?? data.spans.find((s) => s.category === "agent") ?? data.spans[0]!;
  const total = Math.max(data.duration_ms, 0.001);
  const remove = async () => {
    if (!window.confirm("Delete this trace permanently?")) return;
    try { await api(`/traces/${id}`, { method: "DELETE" }); navigate("/traces"); } catch (e) { setProblem((e as Error).message); }
  };
  return (
    <Page title={data.root_name ?? "Incomplete trace"} intro={<><Code>{data.trace_id}</Code>, {date(data.start_ns)}{data.run_id && <>, <Link className="text-cyan" to={`/runs/${data.run_id}`}>evaluation run</Link></>}</>}
      actions={<><button className="btn-quiet" onClick={() => download(`/traces/${id}/export`, `trace-${id}.json`).catch((e: Error) => setProblem(e.message))}>Export JSON</button><button className="btn-quiet" onClick={remove}>Delete</button></>}>
      {problem && <State error={problem} />}
      <Stats items={[{ name: "Duration", value: ms(data.duration_ms) }, { name: "Spans", value: count(data.span_count), note: `${data.error_count} with errors` }, { name: "Model / tool calls", value: `${data.model_calls} / ${data.tool_calls}` }, { name: "Tokens in / out", value: data.input_tokens == null ? "Not reported" : `${count(data.input_tokens)} / ${count(data.output_tokens)}`, note: data.model ?? undefined }]} />
      {data.issues.length > 0 && <Panel title="Trace problems"><ul className="space-y-1 text-warn">{data.issues.map((i) => <li key={i}>{i}</li>)}</ul></Panel>}
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <Panel title="Waterfall" pad={false}>
          <div className="flex flex-wrap gap-x-4 gap-y-1 border-b border-line px-4 py-2 text-muted">{[...new Set(data.spans.map((s) => s.category))].map((c) => <span key={c} className="inline-flex items-center gap-1.5"><i className="size-2.5 rounded-sm" style={{ background: color(c) }} />{sentence(c)}</span>)}</div>
          <ol className="min-w-[560px]">{rows.map(({ span: s, depth, orphan }) => {
            const left = ((s.start_ns - data.start_ns) / 1e6 / total) * 100;
            const width = (s.duration_ms / total) * 100;
            return (
              <li key={s.span_id}><button onClick={() => setSelected(s.span_id)} aria-pressed={s.span_id === span.span_id} className={`grid w-full grid-cols-[230px_1fr_72px] 2xl:grid-cols-[280px_1fr_84px] items-center gap-3 border-b border-line/50 px-4 py-1.5 text-left hover:bg-raised ${s.span_id === span.span_id ? "bg-raised" : ""}`}>
                <span className="truncate" style={{ paddingLeft: depth * 16 }} title={s.name}>{s.status === "error" && <span className="mr-1 text-bad" aria-label="Error">✕</span>}{s.name}{orphan && <span className="text-warn"> (parent missing)</span>}</span>
                <span className="relative h-4 rounded-sm bg-ink"><i className="absolute inset-y-0.5 rounded-[3px]" style={{ left: `${Math.min(left, 99.5)}%`, width: `max(3px, ${width}%)`, background: color(s.category), outline: s.status === "error" ? "2px solid #f87171" : undefined }} /></span>
                <span className="num text-muted">{ms(s.duration_ms)}</span>
              </button></li>);
          })}</ol>
        </Panel>
        <Panel title={span.name}>
          <Status tone={span.status === "error" ? "bad" : "good"}>{span.status === "error" ? "Error" : "OK"}</Status>
          {span.status_message && <p className="mt-2 text-bad">{span.status_message}</p>}
          <dl className="mt-4 space-y-3">{Object.entries(span.attributes).map(([k, v]) => <div key={k}><dt className="text-xs text-muted">{k}</dt><dd className="font-mono text-xs break-words whitespace-pre-wrap">{typeof v === "string" ? v : JSON.stringify(v)}</dd></div>)}</dl>
          {span.events.length > 0 && <><h3 className="mt-5 mb-2 font-medium">Events</h3><ul className="space-y-3">{span.events.map((e, i) => <li key={i} className="border-t border-line pt-2"><p className="font-mono text-xs">{e.name}</p>{Object.entries(e.attributes).map(([k, v]) => <p key={k} className="text-xs text-muted break-words">{k.split(".").slice(-2).join(".")}: <span className="text-text">{String(v)}</span></p>)}</li>)}</ul></>}
          <p className="mt-5 text-xs text-muted">Prompts, responses and tool payloads appear only when content capture is enabled.</p>
        </Panel>
      </div>
    </Page>
  );
}
