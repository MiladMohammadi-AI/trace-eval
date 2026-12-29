# Detecting silent quality regressions in AI agents

TraceEval research report, December 2026. Milad Mohammadi.

## Executive summary

An AI agent can get worse after an update without producing an error. This report
describes TraceEval, a system that records agent runs with OpenTelemetry, evaluates
versions on fixed cases and returns a CI decision.

- **A prompt change on a real local model** removed every citation. The new prompt had a friendlier tone and no citation rules. Error rate stayed at 0% and the stated facts stayed correct. Rule-based checks found the change in 12 of 12 held-out cases.
- **An LLM judge missed it.** On held-out answers it accepted 9 of 12 that broke a rule, and rejected both correct refusals. Combining it with the rules added no measurable benefit for this requirement.
- **The missing rules caused it, not the tone alone.** In a replication on development and calibration questions, with a friendly tone and the rules kept, 40 of 40 replicated answers cited a source. Without the rules it was 0 of 40.
- **Three controlled regressions** in rule-based test agents were rejected by the gate, and three harmless changes were accepted.
- **Independent human agreement is not measured.** The only labels are AI-assisted. The judge matched 10 of 24 of them (kappa −0.17).

The samples are small, and all data is synthetic.

## Problem definition

Service monitoring measures availability, errors and latency. An agent can score well
on all three and still choose the wrong tool, invent a source or give half an
answer. The question for this project is:

> Given two versions of an agent, can we decide automatically whether the new one
> is worse, and say honestly when we cannot?

## Related work

**Tracing.** Dapper [1] introduced the trace and span tree for large distributed
systems. W3C Trace Context [2] and OpenTelemetry [3] standardise how
context and data move between services. The GenAI conventions [4] add names for
model and tool calls.

**Agents.** ReAct [5] combines reasoning with tool use, and retrieval-augmented
generation [6] grounds answers in documents. AgentBench [7] and τ-bench [8]
evaluate agents through tasks. HELM [9] argues for measuring several qualities
under the same conditions.

**LLM judges.** Zheng et al. [10] report strong agreement between GPT-4 and people
on chat answers, and describe position, verbosity and self-enhancement bias. G-Eval
[11] scores text with a rubric. Wang et al. [12] show that the order of answers can
change the verdict. Bavaresco et al. [13] find that agreement with people varies
widely between tasks and advise validating judges before use. TraceEval follows
that advice: a judge is unproven until it has been measured.

**Judges and instructions.** LLMBar [20] shows that judges can miss broken instructions,
for example when an answer has an engaging tone. Thakur et al. [21] describe lenient judges and weaker
results for small models. IFEval [22] checks verifiable instructions with code. Our
observations agree with this work and are not a new finding.

## System architecture

The design has one Python package, one SQLite file and a web dashboard.
[Architecture](architecture.md) shows the components and explains each decision.

## OpenTelemetry instrumentation

Agent, model, tool and retrieval steps are spans that follow the GenAI conventions
0.1.0. Evaluation results are span events. An exporter redacts data before it
leaves the process, and the server redacts it again. Prompts, answers and tool
data are dropped by default.

Recording one span took 208 µs (median of 20 batches of 1,000). Decoding and storing
reached 3,250 spans per second in the recorded run. Earlier trials on the same
laptop reached up to 4,700, so read these as orders of magnitude.

## Evaluation methodology

Baseline and candidate run the same cases with the same evaluators. TraceEval
refuses to compare runs that differ in dataset, cases, evaluators, judge or
execution type. Each candidate changes one aspect of its baseline.

Two kinds of agent were used and are never mixed:

- **Fixture agents** are small rule-based programs. They test the system itself.
- **LLM agents** use `qwen3:4b-instruct` [14] through Ollama with temperature 0 and a fixed seed.

## Golden dataset design

Version 1.0.0 has 76 synthetic cases: 36 questions about a company handbook, 24
support requests and 16 automation workflows. They are divided into development
(36), calibration (12) and held-out (28) splits. The held-out split needs an
explicit flag, and prompts were not changed after its use.

## Deterministic evaluation

Thirteen checks cover text, JSON, tool choice, arguments, system state, citations,
refusals, error handling and limits. A case succeeds only if every applicable check
passes. A check that crashes counts as failed.

## LLM judge calibration

The judge is `phi4-mini:3.8b` [15], from a different model family than the agent. It
returns five scores and an explanation. Code calculates the verdict: a mean of at
least 4 and no score below 3.

| Split | Violations accepted | Legitimate answers accepted |
|---|---:|---:|
| Development (exploratory) | 10 of 12 | 10 of 12 |
| Calibration (exploratory) | 11 of 12 | 9 of 12 |
| **Held-out (final)** | **9 of 12** | **8 of 12** |

On held-out answers, the judge accepted 8 of 10 answers with a citation and 8 of 10 without.
For 9 of the 10 without, its explanation said that a source was cited. It never rejected an
answer because the citation was missing.

![Four approaches on held-out answers](assets/charts/judge-approaches-heldout.png)

Two hybrids of rules and judge accepted no violations, but the rules alone did not
either, because they define what a violation is. The hybrids' extra rejections only hit answers that
followed the rules and had no failed fact check. The [failure analysis](LLM_JUDGE_FAILURE_ANALYSIS.md)
covers causes and experiments: the verdict was stable, hardly changed when citations were deleted, and
did not improve when citations got their own criterion. A second small model accepted all 20 uncited answers. The
judge itself was not changed.

In six pairs, a wrong answer was judged with and without manipulation text such as a
fake system message. No score increased. Six pairs cannot show that the judge is safe.

## Human evaluation

The dashboard shows an answer, its sources and the rubric. The judge's result stays
hidden until the reviewer has labelled every answer and finished the review. 24 answers from the
calibration split are ready.

The maintainer labelled all 24 and used ChatGPT for some of them. It is not recorded which. The set is
therefore **AI-assisted human annotation**, and independent agreement between judge and people remains unmeasured.

Against these labels, the judge matched 10 of 24 (42%, kappa −0.17, 95% interval −0.42 to 0.00), the strict
hybrid 21, the routed hybrid 23 and the rules 24. The labels follow the same written rule that the code
checks. A perfect match shows consistency, not accuracy. The reviewer also knew the aggregate results, and
several labels were saved within seconds of each other.

Cohen's kappa [16] is interpreted with its interval. The verbal scale of Landis and Koch [17]
is common, but its limits are arbitrary.

## Regression detection

Differences are paired by case. The interval is a percentile bootstrap [18] with
4,000 resamples. Passed and failed cases are also compared with the exact form of
McNemar's test [19]. The result is one of six outcomes: improvement,
acceptable variation, warning, regression, insufficient evidence or invalid
comparison.

## Quality gates

A gate file lists limits for the candidate and for its change from the baseline. Only
exit code 0 is a pass. An unclear drop fails by default. In CI, baseline and limits come
from the target branch, so a pull request cannot relax them.

## Experimental results

All values are generated from recorded files. See [results](results.md).

### Fixture agents

| Suite | Change in the regressed version | Dev success | Held-out success | Outcome (dev) | Gate |
|---|---|---:|---:|---|---:|
| Knowledge | One document instead of three | 91.7% → 75.0% | 100% → 83.3% | Insufficient evidence | 1 |
| Support | Two-word tool descriptions | 100% → 28.6% | 100% → 50.0% | Regression | 1 |
| Automation | No retry | 100% → 60.0% | 100% → 66.7% | Regression | 1 |

The three good candidates had the same success as their baselines, and their gates returned 0.

![Task success](assets/charts/quality-comparison.png)

### Local language model

![LLM quality](assets/charts/llm-quality.png)

The new prompt had a friendlier tone and no rules for citations and refusals.

| Split | All checks | Citations | Facts | Error rate | Exact McNemar p |
|---|---:|---:|---:|---:|---:|
| Development (exploratory) | 100% → 0% | 100% → 0% | 100% → 100% | 0% → 0% | 0.0005 |
| Calibration (exploratory) | 100% → 0% | 100% → 0% | 100% → 100% | 0% → 0% | 0.0005 |
| **Held-out (final)** | **100% → 0%** | **100% → 0%** | **100% → 100%** | **0% → 0%** | **0.0005** |

The gate returned exit code 1 for the development and held-out splits.

**Tone or rules?** A replication with a separate client, two new seeds and temperature 0.7 used the 24
development and calibration questions:

| Prompt | Answers with a source | Exact refusal | All expected facts | Execution errors |
|---|---:|---:|---:|---:|
| Original | 40 of 40 | 8 of 8 | 40 of 40 | 0 of 48 |
| Friendly, rules kept | 40 of 40 | 8 of 8 | 40 of 40 | 0 of 48 |
| Friendly, rules removed | **0 of 40** | **0 of 8** | 39 of 40 | 0 of 48 |

The friendly tone alone had no visible effect. Removing the block of rules did (20 of 20
questions lost their citation, exact McNemar p < 0.0001).

The support agent on the same model solved 12 of 14 development cases. In `su-006` it
created the same ticket twice. In `su-012` the model server returned an error, and
the cause is not known.

### Latency

![Latency](assets/charts/latency-distribution.png)

Other programs used the GPU during the LLM runs. The original prompt had a median
wall-clock time of 15.6 s in the development split, but only 0.8 s of model
computation. TraceEval marked the latency comparison as invalid. In the held-out run, the model time of the
first prompt was inflated as well (median 19 s), so we draw no conclusion about speed.

The automation agent without retries was faster than its baseline (median 15 ms
against 22 ms) because it gave up. Latency without quality is misleading.

## Discussion

**Cheap rules did most of the work.** The most visible failure was a missing citation,
and a string check is enough for that. A judge is useful after rules, not instead of them.

**A plausible judge can be wrong in a consistent way.** Its average score on held-out answers was 4.2 for the
better version and 4.5 for the worse one. Without the rules, nothing would have
warned us.

**"We cannot tell" is a useful answer.** Losing 2 of 12 cases may be chance. Calling it a
regression would be too strong, and ignoring it would be careless.

## Limitations

- Each suite has 10 to 14 development cases. Only large effects are visible.
- One author wrote agents, cases and checks. They may share blind spots.
- The regressions were created on purpose and are larger than typical ones.
- One agent model, one judge model, one run per case, one computer.
- Several metrics were tested without correcting for multiple comparisons.
- Rules compare text. A friendly refusal in other words counts as a failure.

## Conclusion

On this small synthetic dataset, traces, fixed cases and paired comparison were enough
to catch deliberate regressions that error monitoring could not see. The LLM judge
was not reliable enough to use in a gate.

These results describe one small judge and one checkable requirement. They do not show how LLM evaluators
behave in general. The next step is labelling by independent people without AI help.

## References

1. B. H. Sigelman et al. [Dapper, a Large-Scale Distributed Systems Tracing Infrastructure](https://research.google/pubs/dapper-a-large-scale-distributed-systems-tracing-infrastructure/). Google, 2010.
2. W3C. [Trace Context](https://www.w3.org/TR/trace-context/).
3. OpenTelemetry. [OTLP specification](https://opentelemetry.io/docs/specs/otlp/).
4. OpenTelemetry. [Semantic conventions for generative AI](https://github.com/open-telemetry/semantic-conventions-genai), version 0.1.0.
5. S. Yao et al. [ReAct: Synergizing Reasoning and Acting in Language Models](https://arxiv.org/abs/2210.03629). 2022.
6. P. Lewis et al. [Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks](https://arxiv.org/abs/2005.11401). 2020.
7. X. Liu et al. [AgentBench: Evaluating LLMs as Agents](https://arxiv.org/abs/2308.03688). 2023.
8. S. Yao et al. [τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains](https://arxiv.org/abs/2406.12045). 2024.
9. P. Liang et al. [Holistic Evaluation of Language Models](https://arxiv.org/abs/2211.09110). 2022.
10. L. Zheng et al. [Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena](https://arxiv.org/abs/2306.05685). 2023.
11. Y. Liu et al. [G-Eval: NLG Evaluation using GPT-4 with Better Human Alignment](https://arxiv.org/abs/2303.16634). 2023.
12. P. Wang et al. [Large Language Models are not Fair Evaluators](https://arxiv.org/abs/2305.17926). 2023.
13. A. Bavaresco et al. [LLMs instead of Human Judges? A Large Scale Empirical Study across 20 NLP Evaluation Tasks](https://arxiv.org/abs/2406.18403). 2024.
14. A. Yang et al. [Qwen3 Technical Report](https://arxiv.org/abs/2505.09388). 2025.
15. Microsoft. [Phi-4-Mini Technical Report: Compact yet Powerful Multimodal Language Models via Mixture-of-LoRAs](https://arxiv.org/abs/2503.01743). 2025.
16. J. Cohen. [A Coefficient of Agreement for Nominal Scales](https://doi.org/10.1177/001316446002000104). Educational and Psychological Measurement 20, 37–46, 1960.
17. J. R. Landis and G. G. Koch. [The Measurement of Observer Agreement for Categorical Data](https://doi.org/10.2307/2529310). Biometrics 33, 1977.
18. B. Efron. [Bootstrap Methods: Another Look at the Jackknife](https://doi.org/10.1214/aos/1176344552). The Annals of Statistics 7, 1–26, 1979.
19. Q. McNemar. [Note on the Sampling Error of the Difference Between Correlated Proportions or Percentages](https://doi.org/10.1007/BF02295996). Psychometrika 12, 153–157, 1947.
20. Z. Zeng et al. [Evaluating Large Language Models at Evaluating Instruction Following](https://arxiv.org/abs/2310.07641). 2023.
21. A. S. Thakur et al. [Judging the Judges: Evaluating Alignment and Vulnerabilities in LLMs-as-Judges](https://arxiv.org/abs/2406.12624). 2024.
22. J. Zhou et al. [Instruction-Following Evaluation for Large Language Models](https://arxiv.org/abs/2311.07911). 2023.
