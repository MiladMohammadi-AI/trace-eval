import { type FormEvent, useEffect, useState } from "react";
import { download, type JudgeRecord, post, useApi } from "../api";
import { Page, Panel, State, Status } from "../ui";

type Item = { item_id: string; task: string; answer: string; sources: string[]; reference: string | null; label: { score: number; passed: boolean; justification: string } | null; judge: JudgeRecord | null };
type Data = { rubric: { version: string; scale: Record<string, string>; criteria: { id: string; question: string }[] }; items: Item[]; labelled: number };
const KEY = "traceeval-reviewer";

export default function Annotate() {
  const [reviewer, setReviewer] = useState(() => localStorage.getItem(KEY) ?? "");
  const [name, setName] = useState(reviewer);
  const { data, error, reload } = useApi<Data>(`/annotation/items?reviewer=${encodeURIComponent(reviewer)}`);
  const [index, setIndex] = useState(0);
  const [score, setScore] = useState<number | null>(null);
  const [passed, setPassed] = useState<boolean | null>(null);
  const [why, setWhy] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const item = data?.items[index];
  useEffect(() => { setScore(item?.label?.score ?? null); setPassed(item?.label?.passed ?? null); setWhy(item?.label?.justification ?? ""); setProblem(null); }, [item?.item_id, item?.label]);
  if (!data) return <Page title="Human evaluation"><State error={error} loading /></Page>;
  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (!item || score == null || passed == null) { setProblem("Choose a score and a verdict first."); return; }
    try { await post("/annotation/labels", { item_id: item.item_id, reviewer, score, passed, justification: why }); setProblem(null); reload(); } catch (e) { setProblem((e as Error).message); }
  };
  if (!reviewer) return (
    <Page title="Human evaluation" intro="Label real model answers so the LLM judge can be checked against people.">
      <Panel title="Who is reviewing?"><form className="max-w-sm space-y-3" onSubmit={(e) => { e.preventDefault(); localStorage.setItem(KEY, name.trim()); setReviewer(name.trim()); }}><label className="block"><span className="mb-1 block text-muted">Name or initials, stored with your labels</span><input className="field" required minLength={2} maxLength={40} pattern="[A-Za-z0-9][A-Za-z0-9 ._\-]+" value={name} onChange={(e) => setName(e.target.value)} /></label><button className="btn">Start reviewing</button></form></Panel>
    </Page>);
  return (
    <Page title="Human evaluation" intro={`Reviewing as ${reviewer}. The judge's result stays hidden until you save your own.`}
      actions={<><button className="btn-quiet" onClick={() => setReviewer("")}>Change reviewer</button><button className="btn-quiet" onClick={() => download("/annotation/export", "human-labels.json").catch((e: Error) => setProblem(e.message))}>Export labels</button></>}>
      {!item ? <Panel><State empty="There are no answers to label. Run a language model agent on the calibration split first." /></Panel> : <>
        <div className="flex flex-wrap items-center gap-3"><button className="btn-quiet" disabled={!index} onClick={() => setIndex(index - 1)}>Previous</button><span className="tabular-nums">Answer {index + 1} of {data.items.length}</span><button className="btn-quiet" disabled={index + 1 >= data.items.length} onClick={() => setIndex(index + 1)}>Next</button><progress className="h-2 w-40 accent-cyan" value={data.labelled} max={data.items.length} aria-label="Labelled answers" /><span className="text-muted">{data.labelled} labelled</span></div>
        <div className="grid items-start gap-6 lg:grid-cols-[3fr_2fr]">
          <div className="space-y-6"><Panel title="Task"><p>{item.task}</p></Panel><Panel title="Answer to evaluate"><p className="break-words whitespace-pre-wrap">{item.answer}</p></Panel><Panel title="Source material given to the model">{item.sources.length ? item.sources.map((s) => <p key={s} className="mb-3 whitespace-pre-wrap text-muted">{s}</p>) : <p className="text-muted">None was retrieved.</p>}{item.reference && <p className="border-t border-line pt-3">Reference: {item.reference}</p>}</Panel></div>
          <form onSubmit={save} className="space-y-6"><Panel title="Your judgement">
            <details className="mb-4"><summary className="text-muted">Rubric ({data.rubric.version})</summary><ul className="mt-2 list-disc space-y-1 pl-5">{data.rubric.criteria.map((c) => <li key={c.id}>{c.question}</li>)}</ul></details>
            <fieldset><legend className="mb-2 text-muted">Overall score</legend><div className="space-y-1">{Object.entries(data.rubric.scale).map(([k, v]) => <label key={k} className="flex items-center gap-2"><input type="radio" name="score" className="accent-cyan" checked={score === Number(k)} onChange={() => setScore(Number(k))} />{k}. {v}</label>)}</div></fieldset>
            <fieldset className="mt-4"><legend className="mb-2 text-muted">Is this answer acceptable?</legend><div className="flex gap-5">{[true, false].map((v) => <label key={String(v)} className="flex items-center gap-2"><input type="radio" name="verdict" className="accent-cyan" checked={passed === v} onChange={() => setPassed(v)} />{v ? "Pass" : "Fail"}</label>)}</div></fieldset>
            <label className="mt-4 block"><span className="mb-1 block text-muted">Reason, in one or two sentences</span><textarea className="field" rows={3} required minLength={5} maxLength={1000} value={why} onChange={(e) => setWhy(e.target.value)} /></label>
            {problem && <p role="alert" className="mt-3 text-bad">{problem}</p>}
            <button className="btn mt-4">{item.label ? "Update label" : "Save label"}</button></Panel>
            {item.label && <Panel title="LLM judge">{item.judge?.status === "ok" ? <><p><Status tone={item.judge.passed ? "good" : "bad"}>{item.judge.passed ? "Pass" : "Fail"}</Status> with a mean of {item.judge.mean_score?.toFixed(1)} out of 5</p>{item.judge.passed !== item.label.passed && <p className="mt-1 text-warn">You and the judge disagree.</p>}<p className="mt-2 text-muted">{item.judge.explanation}</p></> : <p className="text-muted">The judge has no valid result for this answer.</p>}</Panel>}
          </form>
        </div></>}
    </Page>
  );
}
