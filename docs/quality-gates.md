# How to prevent AI quality regressions in CI

A quality gate turns an evaluation into an exit code.

```bash
traceeval gate out/candidate.json -b out/baseline.json -c configs/gates/pull-request.yaml
```

| Exit code | Meaning |
|---:|---|
| 0 | All required criteria passed |
| 1 | A required criterion failed |
| 2 | Wrong usage or invalid configuration |
| 3 | Evidence is missing or unreadable |
| 4 | The runs cannot be compared |

Only 0 lets a pipeline continue. Missing evidence never passes.

## Configuration

```yaml
name: pull-request
version: 1.0.0
minimum_cases: 8
on_insufficient: fail        # Or "warn"
criteria:
  - {metric: task_success_rate, type: min, value: 0.90}
  - {metric: task_success_rate, type: max_regression, value: 0.05}
  - {metric: error_rate, type: max, value: 0.02}
  - {metric: estimated_cost_usd, type: max, value: 0}
  - {metric: latency_p95_ms, type: max_regression, value: 0.50, required: false}
```

`min` and `max` look at the candidate alone. `max_regression` compares it with
the baseline: an absolute drop for rates and scores, a relative increase for
latency, tokens and cost. Choose limits before you see the candidate's results.

## Use it in another repository

1. Copy `configs` and `datasets` as a starting point and replace the content.
2. Add a workflow:

    ```yaml
    name: Agent quality
    on: pull_request
    permissions: {contents: read}
    jobs:
      gate:
        runs-on: ubuntu-latest
        steps:
          - uses: actions/checkout@v7
            with: {fetch-depth: 0}
          - uses: actions/setup-python@v7
            with: {python-version: "3.12"}
          - run: pip install "git+https://github.com/MiladMohammadi-AI/trace-eval@main"
          - run: git worktree add ../base "${{ github.event.pull_request.base.sha }}"
          - run: traceeval run -a ../base/configs/agents/my-agent.yaml -o out/baseline.json
          - run: traceeval run -a configs/agents/my-agent.yaml -o out/candidate.json
          - run: traceeval gate out/candidate.json -b out/baseline.json -c ../base/configs/gates/my-gate.yaml
    ```

    Pin a commit instead of `main` for repeatable builds.

3. In the repository settings, add a branch protection rule and make this check **required**.
   Do not add a `paths` filter to a required check: it would never start on other pull requests and would block them.

Without step 3 a failed gate is only a red mark, and the pull request can still
be merged. A gate also cannot stop a deployment that does not depend on it.

The baseline and the gate come from the target branch, so a pull request cannot
lower its own bar. The result table appears in the job summary.
