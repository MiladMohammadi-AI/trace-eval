# Limitations

## Evaluation

- **Small dataset.** There are 10 to 14 development cases per suite. Only large changes can be detected with confidence.
- **Synthetic tasks.** The cases are cleaner than real requests. A good score here does not predict a good score in production.
- **One author.** The same person designed the agents, cases and evaluators, so they share blind spots.
- **Fixture agents are not language models.** They prove that TraceEval detects regressions. They do not show how models behave.
- **The judge is not reliable for citation rules.** It accepted 9 of 12 held-out violations.
- **No independent human labels exist.** The 24 published labels are AI-assisted, so agreement with people is not measured.
- **Rules match words.** Some checks accept wrong sentences or reject correct paraphrases.
- **Past results are not guarantees.** A passing gate describes the tested cases on the tested version.

## Software

- Only traces are stored, not OTLP metrics or logs.
- OTLP over gRPC needs a Collector.
- SQLite allows one writer, and one evaluation runs at a time.
- Runs are kept until you delete the database. Retention applies to traces only.
- Hosted models use one OpenAI-compatible client, tested only against simulated responses.
- The Docker files have never been run. The maintainer had no Docker, and the CI job that builds the image has not run yet.

## Measurement

- The recorded LLM runs shared a GPU with other programs. Their wall-clock latency mostly shows waiting time, so it is not reported as model speed.
- A model with temperature 0 and a fixed seed can still give different answers on other hardware or versions.
