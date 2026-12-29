import { useEffect } from "react";
import { useApi } from "../api";
import { count, date } from "../format";
import { Page, Panel, State, Status } from "../ui";

type Data = { version: string; uptime_s: number; database: { status: string; size_bytes: number }; ingestion: { batches: number; accepted: number; duplicates: number; rejected: number; last_at: number | null }; evaluation: { busy: boolean }; ollama: { available: boolean; models: string[] }; privacy: { capture_content: boolean; retention_days: number; authentication: boolean } };

export default function Health() {
  const { data, error, reload } = useApi<Data>("/health");
  useEffect(() => { const timer = setInterval(reload, 10000); return () => clearInterval(timer); }, [reload]);
  if (!data) return <Page title="Health"><State error={error} loading /></Page>;
  const i = data.ingestion;
  return (
    <Page title="Health" intro={`TraceEval ${data.version}. Refreshes every 10 seconds.`}>
      {error && <State error={`Last refresh failed: ${error}`} />}
      <Panel title="Services" pad={false}><table className="tbl"><tbody>
        <tr><td>API</td><td><Status tone="good">Available</Status></td><td className="text-muted">Up for {Math.floor(data.uptime_s / 60)} minutes</td></tr>
        <tr><td>Database</td><td><Status tone="good">Available</Status></td><td className="text-muted">{(data.database.size_bytes / 1e6).toFixed(1)} MB</td></tr>
        <tr><td>Evaluation runner</td><td><Status tone="good">{data.evaluation.busy ? "Running" : "Ready"}</Status></td><td className="text-muted">Runs one evaluation at a time</td></tr>
        <tr><td>Local models (Ollama)</td><td><Status tone={data.ollama.available ? "good" : "none"}>{data.ollama.available ? "Available" : "Not running"}</Status></td><td className="text-muted">{data.ollama.available ? data.ollama.models.join(", ") : "Optional. Fixture agents work without it."}</td></tr>
      </tbody></table></Panel>
      <Panel title="Telemetry ingestion" pad={false}><table className="tbl"><tbody>{([["Batches", i.batches], ["Spans stored", i.accepted], ["Duplicates ignored", i.duplicates], ["Rejected", i.rejected]] as const).map(([k, v]) => <tr key={k}><td>{k}</td><td className="num">{count(v)}</td></tr>)}<tr><td>Last batch</td><td className="num">{i.last_at ? date(i.last_at * 1e9) : "None yet"}</td></tr></tbody></table></Panel>
      <Panel title="Privacy settings" pad={false}><table className="tbl"><tbody>
        <tr><td>Prompt and response capture</td><td>{data.privacy.capture_content ? <Status tone="warn">On</Status> : <Status tone="good">Off</Status>}</td></tr>
        <tr><td>Retention</td><td>{data.privacy.retention_days > 0 ? `Traces older than ${data.privacy.retention_days} days are deleted at startup` : "Traces are kept until deleted"}</td></tr>
        <tr><td>Access token</td><td>{data.privacy.authentication ? <Status tone="good">Required</Status> : "Not required on this machine"}</td></tr></tbody></table></Panel>
    </Page>
  );
}
