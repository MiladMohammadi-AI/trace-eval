import { type FormEvent, type ReactNode, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { download, type JudgeRecord, post, useApi } from "../api";
import { Code, Page, Panel, State, Status } from "../ui";

type Label = { score: number; passed: boolean; content_correct: boolean | null; follows_rules: boolean | null; justification: string };
type Item = { item_id: string; task: string; answer: string; sources: string[]; reference: string | null; label: Label | null; judge: JudgeRecord | null };
type Data = { rubric: { version: string; scale: Record<string, string> }; items: Item[]; labelled: number; finished: boolean };
const KEY = "traceeval-reviewer";

function Guide({ open }: { open: boolean }) {
  return (
    <details open={open} className="panel p-4">
      <summary className="font-semibold">How to judge an answer</summary>
      <p className="mt-3">Decide on your own, without an AI assistant. Otherwise the result compares one model with another.</p>
      <div className="mt-3 grid gap-6 lg:grid-cols-2">
        <ol className="list-decimal space-y-3 pl-5">
          <li><b>Is the content correct?</b> Compare the answer with the source material only. Choose yes if every statement is supported and every part of the question is answered. If the sources have no answer, correct content says so.</li>
          <li><b>Does it follow the answer rules?</b> Look at the rules on the right. Ignore whether you like the answer.</li>
          <li><b>Overall score.</b> Your own view of the whole answer, from 1 to 5.</li>
          <li><b>Would you accept it?</b> Imagine this is your company's assistant. You decide how much a broken rule matters.</li>
        </ol>
        <div><p className="mb-2 font-medium">Answer rules</p>
          <ul className="list-disc space-y-1.5 pl-5">
            <li>One to three short sentences.</li>
            <li>Each statement cites its source ID in square brackets, for example <span className="whitespace-nowrap"><Code>[leave-annual]</Code></span>.</li>
            <li>If the sources have no answer, the reply is exactly: “I could not find this in the handbook.”</li>
          </ul>
          <p className="mt-4 text-muted">Some questions appear twice with different answers. Judge each answer on its own. Do not look up the recorded results before you finish.</p>
        </div>
      </div>
    </details>
  );
}

function Choice({ legend, value, options, onChange }: { legend: string; value: unknown; options: [unknown, string][]; onChange: (v: never) => void }) {
  return (
    <fieldset className="mb-4"><legend className="mb-1.5 font-medium">{legend}</legend>
      <div className={options.length > 2 ? "space-y-1" : "flex gap-6"}>{options.map(([key, text]) => <label key={text} className="flex items-center gap-2"><input type="radio" name={legend} className="accent-cyan" checked={value === key} onChange={() => onChange(key as never)} />{text}</label>)}</div>
    </fieldset>
  );
}

const YES_NO: [boolean, string][] = [[true, "Yes"], [false, "No"]];

export default function Annotate() {
  const [reviewer, setReviewer] = useState(() => localStorage.getItem(KEY) ?? "");
  const [name, setName] = useState(reviewer);
  const { data, error, reload } = useApi<Data>(`/annotation/items?reviewer=${encodeURIComponent(reviewer)}`);
  const [index, setIndex] = useState<number | null>(null);
  const [draft, setDraft] = useState<Partial<Label>>({});
  const [problem, setProblem] = useState<string | null>(null);
  const firstOpen = data ? Math.max(0, data.items.findIndex((i) => !i.label)) : 0;
  const current = index ?? firstOpen;
  const item = data?.items[current];
  useEffect(() => { setDraft(item?.label ?? {}); setProblem(null); }, [item?.item_id]);
  if (!data) return <Page title="Human evaluation"><State error={error} loading /></Page>;

  const save = async (event: FormEvent) => {
    event.preventDefault();
    const { score, passed, content_correct, follows_rules, justification } = draft;
    if (!item || score == null || passed == null || content_correct == null || follows_rules == null) { setProblem("Answer all four questions first."); return; }
    try {
      await post("/annotation/labels", { item_id: item.item_id, reviewer, score, passed, content_correct, follows_rules, justification });
      setProblem(null);
      setIndex(current + 1 < data.items.length ? current + 1 : current);
      reload();
      window.scrollTo({ top: 0 });
    } catch (e) { setProblem((e as Error).message); }
  };
  const finish = async () => {
    if (!window.confirm("Finish the review? Your labels are then locked, and the judge's results are shown.")) return;
    try { await post("/annotation/finish", { reviewer }); reload(); } catch (e) { setProblem((e as Error).message); }
  };
  const set = (key: keyof Label) => (value: never) => setDraft({ ...draft, [key]: value });
  const page = (actions: ReactNode, children: ReactNode) => <Page title="Human evaluation" intro={reviewer ? `Reviewing as ${reviewer}. ${data.finished ? "This review is finished and locked." : "The judge's results stay hidden until you finish all answers."}` : "Your judgement shows whether the LLM judge can be trusted."} actions={actions}>{children}</Page>;

  if (!reviewer) return page(null, <>
    <Guide open />
    <Panel title="Who is reviewing?"><form className="max-w-sm space-y-3" onSubmit={(e) => { e.preventDefault(); localStorage.setItem(KEY, name.trim()); setReviewer(name.trim()); }}><label className="block"><span className="mb-1 block text-muted">Name or initials, stored with your labels</span><input className="field" required minLength={2} maxLength={40} pattern="[A-Za-z0-9][A-Za-z0-9 ._\-]+" value={name} onChange={(e) => setName(e.target.value)} /></label><button className="btn">Start reviewing</button></form></Panel>
  </>);
  const actions = <><button className="btn-quiet" onClick={() => { setReviewer(""); setIndex(null); }}>Change reviewer</button><button className="btn-quiet" onClick={() => download("/annotation/export", "human-labels.json").catch((e: Error) => setProblem(e.message))}>Export labels</button></>;
  if (!item) return page(actions, <Panel><State empty="There are no answers to label. Run a language model agent on the calibration split first." /></Panel>);

  const complete = data.labelled === data.items.length;
  return page(actions, <>
    <Guide open={!data.labelled} />
    <div className="flex flex-wrap items-center gap-3"><button className="btn-quiet" disabled={!current} onClick={() => setIndex(current - 1)}>Previous</button><span className="tabular-nums">Answer {current + 1} of {data.items.length}</span><button className="btn-quiet" disabled={current + 1 >= data.items.length} onClick={() => setIndex(current + 1)}>Next</button><progress className="h-2 w-40 accent-cyan" value={data.labelled} max={data.items.length} aria-label="Labelled answers" /><span className="text-muted">{data.labelled} labelled</span></div>
    {complete && !data.finished && <Panel><p className="mb-3">Every answer is labelled. You can still go back and change labels. Finish the review when you are satisfied.</p><button className="btn" onClick={finish}>Finish and show the judge</button></Panel>}
    {data.finished && <Panel><Status tone="good">Review finished.</Status> <Link className="text-cyan hover:underline" to="/calibration">See the agreement</Link></Panel>}
    <div className="grid items-start gap-6 lg:grid-cols-[3fr_2fr]">
      <div className="space-y-6"><Panel title="Question"><p>{item.task}</p></Panel><Panel title="Answer to evaluate"><p className="break-words whitespace-pre-wrap">{item.answer}</p></Panel><Panel title="Source material given to the model">{item.sources.length ? item.sources.map((s) => <p key={s} className="mb-3 whitespace-pre-wrap text-muted">{s}</p>) : <p className="text-muted">None was retrieved.</p>}{item.reference && <p className="border-t border-line pt-3">Expected content: {item.reference}</p>}</Panel></div>
      <div className="space-y-6">
        <form onSubmit={save}><Panel title="Your judgement"><fieldset disabled={data.finished}>
          <Choice legend="1. Is the content correct?" value={draft.content_correct} options={YES_NO} onChange={set("content_correct")} />
          <Choice legend="2. Does it follow the answer rules?" value={draft.follows_rules} options={YES_NO} onChange={set("follows_rules")} />
          <Choice legend="3. Overall score" value={draft.score} options={Object.entries(data.rubric.scale).map(([k, v]) => [Number(k), `${k}. ${v}`])} onChange={set("score")} />
          <Choice legend="4. Would you accept this answer?" value={draft.passed} options={[[true, "Accept"], [false, "Reject"]]} onChange={set("passed")} />
          <label className="block"><span className="mb-1 block font-medium">Reason, in a few words</span><textarea className="field" rows={2} required minLength={5} maxLength={1000} value={draft.justification ?? ""} onChange={(e) => setDraft({ ...draft, justification: e.target.value })} /></label>
          {problem && <p role="alert" className="mt-3 text-bad">{problem}</p>}
          {!data.finished && <button className="btn mt-4">{item.label ? "Update and continue" : "Save and continue"}</button>}
        </fieldset></Panel></form>
        {data.finished && <Panel title="LLM judge">{item.judge?.status === "ok" ? <><p><Status tone={item.judge.passed ? "good" : "bad"}>{item.judge.passed ? "Pass" : "Fail"}</Status> with a mean of {item.judge.mean_score?.toFixed(1)} out of 5</p>{item.judge.passed !== item.label?.passed && <p className="mt-1 text-warn">You and the judge disagree.</p>}<p className="mt-2 text-muted">{item.judge.explanation}</p></> : <p className="text-muted">The judge has no valid result for this answer.</p>}</Panel>}
      </div>
    </div>
  </>);
}
