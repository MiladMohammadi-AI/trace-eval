import { type RunSummary, useApi } from "../api";
import { SingleBars } from "../charts";
import { count, kind, metric, ms } from "../format";
import { Page, Panel, State } from "../ui";

type Data = { runs: RunSummary[]; tools: { tool: string; calls: number; errors: number; p50_ms: number; p95_ms: number }[]; prices: { version: string; note: string; prices: Record<string, { input_per_million: number; output_per_million: number }> } };

export default function Resources() {
  const { data, error } = useApi<Data>("/resources");
  if (!data) return <Page title="Cost and resources"><State error={error} loading /></Page>;
  const tokens = data.runs.filter((r) => r.metrics.output_tokens?.value != null).slice(0, 12).map((r) => ({ name: `${r.agent.version} ${r.dataset.suite} ${r.dataset.split}`, value: r.metrics.output_tokens!.value! }));
  return (
    <Page title="Cost and resources" intro="Token counts come from the model provider. When a provider does not report them, they are shown as not available.">
      <div className="grid items-start gap-6 xl:grid-cols-2">
        <Panel title="Output tokens per run">{tokens.length ? <SingleBars data={tokens} unit="tokens" label="Output tokens per run" /> : <State empty="No run has reported token usage." />}</Panel>
        <Panel title="Tool execution" pad={false}>{!data.tools.length ? <State empty="No tool calls are recorded." /> : <table className="tbl"><thead><tr><th>Tool</th><th className="num">Calls</th><th className="num">Errors</th><th className="num">Median</th><th className="num">P95</th></tr></thead><tbody>{data.tools.map((t) => <tr key={t.tool}><td>{t.tool}</td><td className="num">{count(t.calls)}</td><td className="num">{t.errors}</td><td className="num">{ms(t.p50_ms)}</td><td className="num">{ms(t.p95_ms)}</td></tr>)}</tbody></table>}</Panel>
      </div>
      <Panel title="Usage by run" pad={false}><table className="tbl"><thead><tr><th>Agent</th><th>Engine</th><th className="num">Input tokens</th><th className="num">Output tokens</th><th className="num">Model calls</th><th className="num">Tool calls</th><th className="num">First token</th><th className="num">Estimated cost</th></tr></thead><tbody>{data.runs.map((r) => <tr key={r.run_id}><td>{r.agent.name} {r.agent.version}</td><td>{kind(r.execution_kind)}</td>{["input_tokens", "output_tokens", "model_calls", "tool_calls", "time_to_first_token_p50_ms", "estimated_cost_usd"].map((k) => <td key={k} className="num">{metric(r.metrics[k])}</td>)}</tr>)}</tbody></table></Panel>
      <Panel title={`Price list ${data.prices.version}`} note={data.prices.note} pad={false}><table className="tbl"><thead><tr><th>Model</th><th className="num">Input, USD per million</th><th className="num">Output, USD per million</th></tr></thead><tbody>{Object.entries(data.prices.prices).map(([k, p]) => <tr key={k}><td>{k}</td><td className="num">{p.input_per_million}</td><td className="num">{p.output_per_million}</td></tr>)}</tbody></table></Panel>
      <p className="text-muted">Estimated cost uses this price list. Actual billed cost is not available, because no connected provider reports it.</p>
    </Page>
  );
}
