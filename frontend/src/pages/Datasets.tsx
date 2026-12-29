import { type ChangeEvent, useState } from "react";
import { api, download, useApi } from "../api";
import { Code, Page, Panel, State, Status } from "../ui";

type Summary = { id: string; name: string; version: string; hash: string; cases: number; provenance: string; by_suite: Record<string, Record<string, number>>; split_policy: Record<string, string> };
type Case = { id: string; suite: string; split: string; input?: string; tags?: string[]; reference?: string; withheld?: boolean; [key: string]: unknown };
type Detail = Summary & { case_list: Case[] };

export default function Datasets() {
  const list = useApi<Summary[]>("/datasets");
  const [version, setVersion] = useState("1.0.0");
  const { data, error } = useApi<Detail>(`/datasets/${version}`);
  const [suite, setSuite] = useState("");
  const [split, setSplit] = useState("");
  const [upload, setUpload] = useState<{ text: string; valid: boolean; problems?: string[]; summary?: Summary } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const choose = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setMessage(null);
    try { const text = await file.text(); setUpload({ text, ...(await api<{ valid: boolean; problems?: string[]; summary?: Summary }>("/datasets/validate", { method: "POST", body: text })) }); } catch (e) { setMessage((e as Error).message); }
  };
  const save = async () => {
    if (!upload) return;
    try { const made = await api<Summary>("/datasets/import", { method: "POST", body: upload.text }); setVersion(made.id); setUpload(null); setMessage(`Imported version ${made.version}.`); list.reload(); } catch (e) { setMessage((e as Error).message); }
  };
  const cases = data?.case_list.filter((c) => (!suite || c.suite === suite) && (!split || c.split === split)) ?? [];
  return (
    <Page title="Golden datasets" intro="Versioned test cases. Held-out cases are listed without their content, so nobody tunes against them." actions={<button className="btn-quiet" onClick={() => download(`/datasets/${version}/export`, `golden-${version}.jsonl`).catch((e: Error) => setMessage(e.message))}>Export JSONL</button>}>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Panel title="Version">
          <label className="block"><span className="sr-only">Dataset version</span><select className="field" value={version} onChange={(e) => setVersion(e.target.value)}>{list.data?.map((d) => <option key={d.id} value={d.id}>{d.name} {d.id}, {d.cases} cases</option>)}</select></label>
          {data && <><p className="mt-3"><Status tone="good">Valid</Status> <span className="ml-2 text-muted">Content hash <Code>{data.hash}</Code></span></p><p className="mt-2 text-muted">{data.provenance}</p>
            <table className="mt-3 w-full"><thead className="text-left text-muted"><tr><th className="py-1 font-medium">Suite</th>{["dev", "calibration", "heldout"].map((s) => <th key={s} className="num font-medium">{s}</th>)}</tr></thead><tbody>{Object.entries(data.by_suite).map(([k, v]) => <tr key={k}><td className="py-1">{k}</td>{["dev", "calibration", "heldout"].map((s) => <td key={s} className="num">{v[s] ?? 0}</td>)}</tr>)}</tbody></table></>}
        </Panel>
        <Panel title="Import a version" note="A JSON file with name, version and cases. It is validated before you can save it, and existing versions cannot be replaced.">
          <input type="file" accept="application/json,.json" aria-label="Dataset file" onChange={choose} className="field" />
          {upload && (upload.valid ? <div className="mt-3 space-y-3"><Status tone="good">Valid: {upload.summary?.cases} cases, version {upload.summary?.version}</Status><button className="btn block" onClick={save}>Import version</button></div> : <div className="mt-3"><Status tone="bad">Not valid</Status><ul className="mt-1 list-disc pl-5 text-muted">{upload.problems?.map((p) => <li key={p}>{p}</li>)}</ul></div>)}
          {message && <p role="status" className="mt-3">{message}</p>}
        </Panel>
      </div>
      {!data ? <State error={error} loading /> : <Panel title={`Cases (${cases.length})`} pad={false}>
        <div className="flex gap-3 border-b border-line p-3"><label><span className="sr-only">Suite</span><select className="field" value={suite} onChange={(e) => setSuite(e.target.value)}><option value="">All suites</option>{Object.keys(data.by_suite).map((s) => <option key={s}>{s}</option>)}</select></label><label><span className="sr-only">Split</span><select className="field" value={split} onChange={(e) => setSplit(e.target.value)}><option value="">All splits</option>{Object.keys(data.split_policy).map((s) => <option key={s}>{s}</option>)}</select></label></div>
        <ul className="divide-y divide-line">{cases.map((c) => { const { id, suite: s, split: p, input, tags, withheld, ...expect } = c; return <li key={id}>{withheld ? <div className="flex flex-wrap gap-4 px-4 py-3 text-muted"><Code>{id}</Code><span>{s}, {p}</span><span>Content withheld</span></div> :
          <details><summary className="flex flex-wrap gap-4 px-4 py-3 hover:bg-raised"><Code>{id}</Code><span className="text-muted">{s}, {p}</span><span className="min-w-[200px] flex-1">{input}</span></summary><div className="bg-ink/40 px-4 py-3">{tags && <p className="mb-2 text-muted">{tags.join(", ")}</p>}<pre className="overflow-x-auto font-mono text-xs">{JSON.stringify(expect, null, 2)}</pre></div></details>}</li>; })}</ul></Panel>}
    </Page>
  );
}
