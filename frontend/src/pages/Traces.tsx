import { useSearchParams } from "react-router-dom";
import { type TraceSummary, useApi } from "../api";
import { count, date, ms } from "../format";
import { Page, Panel, State, Status, TraceLink } from "../ui";

const SIZE = 25;

export default function Traces() {
  const [params, setParams] = useSearchParams();
  const offset = Number(params.get("offset") ?? 0);
  const query = new URLSearchParams(params);
  query.set("limit", String(SIZE));
  const { data, error } = useApi<{ total: number; items: TraceSummary[] }>(`/traces?${query}`);
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    if (key !== "offset") next.delete("offset");
    setParams(next, { replace: true });
  };
  return (
    <Page title="Traces" intro="Every recorded agent execution. Open one to see its spans.">
      <div className="flex flex-wrap gap-3">
        <label className="min-w-[240px] flex-1"><span className="mb-1 block text-muted">Search</span><input className="field" type="search" placeholder="Trace ID, agent, model or case" value={params.get("search") ?? ""} onChange={(e) => set("search", e.target.value)} /></label>
        <label><span className="mb-1 block text-muted">Status</span><select className="field" value={params.get("status") ?? ""} onChange={(e) => set("status", e.target.value)}><option value="">Any</option><option value="ok">OK</option><option value="error">Error</option></select></label>
        <label><span className="mb-1 block text-muted">Slower than (ms)</span><input className="field" type="number" min="0" value={params.get("min_duration_ms") ?? ""} onChange={(e) => set("min_duration_ms", e.target.value)} /></label>
      </div>
      {!data ? <State error={error} loading /> : (
        <Panel pad={false}>
          {error && <State error={error} />}
          {!data.items.length ? <State empty="No traces match these filters." /> : (
            <table className="tbl"><thead><tr><th>Trace</th><th>Name</th><th>Agent</th><th>Status</th><th className="num">Duration</th><th className="num">Spans</th><th className="num">Tool calls</th><th className="num">Tokens</th><th>Started</th></tr></thead>
              <tbody>{data.items.map((t) => (
                <tr key={t.trace_id}><td><TraceLink id={t.trace_id} /></td><td>{t.root_name ?? "Incomplete trace"}</td><td className="whitespace-nowrap">{t.agent ? `${t.agent} ${t.agent_version ?? ""}` : "–"}</td>
                  <td><Status tone={t.status === "error" ? "bad" : t.error_count ? "warn" : "good"}>{t.status === "error" ? "Error" : t.error_count ? "OK, with span errors" : "OK"}</Status></td>
                  <td className="num">{ms(t.duration_ms)}</td><td className="num">{t.span_count}</td><td className="num">{t.tool_calls}</td><td className="num">{t.input_tokens == null ? "–" : count(t.input_tokens + (t.output_tokens ?? 0))}</td><td className="whitespace-nowrap">{date(t.start_ns)}</td></tr>))}</tbody></table>)}
          <div className="flex items-center justify-between border-t border-line px-4 py-3">
            <p className="text-muted">{data.total ? `${offset + 1}–${Math.min(offset + SIZE, data.total)} of ${count(data.total)}` : "0 traces"}</p>
            <div className="flex gap-2"><button className="btn-quiet" disabled={!offset} onClick={() => set("offset", String(Math.max(0, offset - SIZE) || ""))}>Previous</button><button className="btn-quiet" disabled={offset + SIZE >= data.total} onClick={() => set("offset", String(offset + SIZE))}>Next</button></div>
          </div>
        </Panel>)}
    </Page>
  );
}
