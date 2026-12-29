import { Link } from "react-router-dom";
import { useApi } from "../api";
import { AgreementScatter } from "../charts";
import { Code, Page, Panel, State, Stats, Status } from "../ui";

type Data = {
  status: "measured" | "insufficient" | "not_measured"; items: number; judged_items: number; judge_errors: number; labelled_items: number; reviewers: number; minimum_items: number;
  metrics: Record<string, number | null> | null; intervals: Record<string, [number, number] | null>; points: { human: number; judge: number }[]; limitations: string[];
  disagreements: { item_id: string; human_passed: boolean; judge_passed: boolean; justifications: string[]; judge_explanation: string }[];
  judge: { name: string; version: string; hash: string; model: string; pass_mean: number; pass_minimum: number };
};

export default function Calibration() {
  const { data, error } = useApi<Data>("/calibration");
  if (!data) return <Page title="Judge calibration"><State error={error} loading /></Page>;
  const m = data.metrics;
  const show = (v: number | null | undefined) => (v == null ? "Undefined" : v.toFixed(2));
  const range = (k: string) => { const i = data.intervals[k]; return i ? `95% interval ${i[0].toFixed(2)} to ${i[1].toFixed(2)}` : "No interval available"; };
  return (
    <Page title="Judge calibration" intro="How often the LLM judge agrees with people. Until this is measured, treat judge scores as unverified.">
      <Stats items={[{ name: "Answers", value: String(data.items) }, { name: "Judged", value: String(data.judged_items), note: `${data.judge_errors} without a valid judgement` }, { name: "Labelled by people", value: String(data.labelled_items), note: `${data.minimum_items} needed` }, { name: "Reviewers", value: String(data.reviewers) }]} />
      {data.limitations.length > 0 && <Panel><ul className="space-y-1">{data.limitations.map((l) => <li key={l}><Status tone="warn">{l}</Status></li>)}</ul>{data.status !== "measured" && <Link to="/annotate" className="btn mt-4 inline-block">Label answers</Link>}</Panel>}
      {m && <>
        <Stats items={[{ name: "Agreement", value: show(m.agreement_rate), note: range("agreement_rate") }, { name: "Cohen's kappa", value: show(m.cohens_kappa), note: range("cohens_kappa") }, { name: "Precision / recall", value: `${show(m.precision)} / ${show(m.recall)}`, note: "for detecting bad answers" }, { name: "Spearman correlation", value: show(m.spearman), note: `F1 ${show(m.f1)}` }]} />
        <Panel title="Scores"><AgreementScatter data={data.points} /></Panel>
        <Panel title={`Disagreements (${data.disagreements.length})`} pad={false}>{!data.disagreements.length ? <State empty="No disagreements." /> : <table className="tbl"><thead><tr><th>Answer</th><th>Human</th><th>Judge</th></tr></thead><tbody>{data.disagreements.map((d) => <tr key={d.item_id}><td><Code>{d.item_id.split(":")[1]}</Code></td><td><Status tone={d.human_passed ? "good" : "bad"}>{d.human_passed ? "Pass" : "Fail"}</Status><p className="text-muted">{d.justifications.join(" ")}</p></td><td><Status tone={d.judge_passed ? "good" : "bad"}>{d.judge_passed ? "Pass" : "Fail"}</Status><p className="text-muted">{d.judge_explanation}</p></td></tr>)}</tbody></table>}</Panel></>}
      <Panel title="Judge configuration"><p>{data.judge.name} {data.judge.version}, model <Code>{data.judge.model}</Code>, hash <Code>{data.judge.hash}</Code></p><p className="mt-1 text-muted">An answer passes with a mean of at least {data.judge.pass_mean} and no criterion below {data.judge.pass_minimum}.</p></Panel>
    </Page>
  );
}
