# Human annotation

The Human evaluation page collects labels from people, so that the LLM judge can
be checked.

1. Record real model answers on the calibration split, with a judge:

    ```bash
    traceeval run -a configs/agents/knowledge-llm-baseline.yaml --split calibration \
      --judge configs/judges/grounded-answer.yaml
    ```

2. Open **Human evaluation** and enter your name or initials.
3. Read the task, the sources and the answer. Give a score, a pass or fail, and a short reason.
4. After you save, the judge's result appears. You can still correct your label.

The recorded runs in `results/llm` are ready to label. Load them with
`traceeval import results/llm/knowledge-*.json`.

## Keeping labels honest

- The judge's result is hidden until you have saved your own. The server does not send it.
- Answers are mixed, and the agent version is not shown.
- Only output from a real language model is offered, never fixture output.
- Each label stores the reviewer, reason, rubric version, time and source.
- There is no command that creates labels.

A reviewer name is a statement, not proof of identity. With a shared access
token, anyone who can open the dashboard can enter any name.

## How many labels

TraceEval reports agreement as measured from 20 labelled answers. That is a
minimum for a first look. Intervals stay wide until you have a few hundred.
Two reviewers are much better than one, because you also learn how often people
agree with each other.
