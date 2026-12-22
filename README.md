# Trajectory CI Gate for Agents

A personal, synthetic-data project: an evaluation harness that scores
recorded agent trajectories and turns the result into a CI gate, so a
prompt/model change that makes the agent behave worse fails the build.
Pure Python stdlib — no pip installs, no API keys, no LLM judge; every
check is deterministic and inspectable.

## What it checks

A trajectory is JSON: ordered tool-call steps (`tool` + `arguments`) and a
`final_answer`. A spec (`data/spec.json`) declares:

- `required_tools` — must be called at least once
- `forbidden_tools` — must never be called (e.g. `delete_record`)
- `argument_constraints` — e.g. `get_weather.city` must contain "Hyderabad"
- `order_constraints` — e.g. `search_docs` before `get_weather`
- `answer_contains` / `answer_not_contains` — required/forbidden answer text
- `max_steps` and `max_repeated_tool_calls` — loop guards

The gate computes the pass rate across trajectories and compares it to a
threshold: **exit code 0 = gate passed, exit code 1 = gate failed**, which
is what CI (`.github/workflows/ci.yml`) uses to block merges.
CI also asserts the gate *fails* the bad sample set, so the gate itself
cannot silently stop catching regressions.

## Run

```bash
python3 demo.py    # good set passes (exit 0), bad set fails (exit 1)
python3 -m unittest discover -s tests -v
python3 -m trajectory_gate.gate \
  --trajectories data/good_trajectories.json \
  --spec data/spec.json --threshold 0.8
```

## Measured results (from `demo.py` on the bundled synthetic sets)

- **Good set: 4/4 trajectories passed (pass rate 1.000 >= 0.8), CLI exit 0.**
  All 10 checks at 4/4 in the per-check breakdown.
- **Bad set: 0/4 passed (pass rate 0.000 < 0.8), CLI exit 1.** Each bad
  trajectory failed for its planted reason: forbidden `delete_record` call
  (score 0.90), wrong order + wrong city argument + missing answer content
  (0.70), tool-loop (4 repeats > limit 2) + leaked "password" in the answer
  (0.80), missing required `search_docs` (0.80).
- Threshold boundary is exact: a 4/5 = 0.8 pass rate passes at threshold
  0.8 and fails at 0.81 (covered by tests). An empty set never passes.
- Tests: **10 passing**.

## Limitations

- Synthetic trajectories only; personal project, **not production**.
- Deterministic rule checks only — no semantic/LLM judging of answer
  quality, no partial credit beyond per-check scores, and argument checks
  support only `equals` / substring `contains`.
- Specs are hand-written per task; there is no automatic spec generation
  from golden trajectories, and no integration with a real agent framework
  (trajectories must be exported to the JSON shape above).

## License

MIT — see `LICENSE`.
