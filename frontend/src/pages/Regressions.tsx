import { useSearchParams } from "react-router-dom";
import { type Comparison, useApi } from "../api";
import { ComparisonView } from "../ComparisonView";
import { date } from "../format";
import { OutcomeStatus, Page, Panel, State } from "../ui";

export default function Regressions() {
  const { data, error } = useApi<Comparison[]>("/comparisons");
  const [params, setParams] = useSearchParams();
  if (!data) return <Page title="Regressions"><State error={error} loading /></Page>;
  const selected = data.find((c) => c.comparison_id === params.get("id"));
  return (
    <Page title="Regressions" intro="Saved comparisons, newest first. A drop without enough support is marked as insufficient evidence, not as a pass.">
      <Panel pad={false}>{!data.length ? <State empty="No comparisons yet. Compare two versions first." /> :
        <table className="tbl"><thead><tr><th>Change</th><th>Suite</th><th>Outcome</th><th className="num">Cases worse</th><th className="num">Cases better</th><th>Compared</th></tr></thead>
          <tbody>{data.map((c) => <tr key={c.comparison_id} className={c === selected ? "bg-raised" : ""}><td><button className="text-left text-cyan hover:underline" onClick={() => setParams({ id: c.comparison_id })}>{c.candidate.agent} {c.baseline.version} → {c.candidate.version}</button></td><td>{c.candidate.suite}, {c.candidate.split}</td><td><OutcomeStatus value={c.overall} /></td><td className="num">{c.regressed_cases.length}</td><td className="num">{c.improved_cases.length}</td><td className="whitespace-nowrap">{date(c.created_at)}</td></tr>)}</tbody></table>}</Panel>
      {selected && <ComparisonView item={selected} />}
    </Page>
  );
}
