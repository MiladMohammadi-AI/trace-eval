import { useState } from "react";
import { type Comparison, post, type RunSummary, useApi } from "../api";
import { ComparisonView } from "../ComparisonView";
import { Page, Panel, RunSelect, State } from "../ui";

export default function Compare() {
  const { data, error } = useApi<{ items: RunSummary[] }>("/runs");
  const [baseline, setBaseline] = useState("");
  const [candidate, setCandidate] = useState("");
  const [result, setResult] = useState<Comparison | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  if (!data) return <Page title="Compare versions"><State error={error} loading /></Page>;
  const compare = async () => {
    setProblem(null);
    try { setResult(await post<Comparison>("/comparisons", { baseline, candidate })); } catch (e) { setProblem((e as Error).message); }
  };
  return (
    <Page title="Compare versions" intro="Compare two runs case by case. Both must use the same dataset, split and evaluators.">
      <Panel><div className="flex flex-wrap items-end gap-4"><RunSelect id="baseline" name="Baseline" runs={data.items} value={baseline} onChange={setBaseline} /><RunSelect id="candidate" name="Candidate" runs={data.items} value={candidate} onChange={setCandidate} /><button className="btn" disabled={!baseline || !candidate} onClick={compare}>Compare</button></div></Panel>
      {problem && <State error={problem} />}
      {result && <ComparisonView item={result} />}
    </Page>
  );
}
