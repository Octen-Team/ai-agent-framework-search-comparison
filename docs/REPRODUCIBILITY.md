# Reproduction guide

Run from the repository root after [installation](../README.md#install-and-run-offline). Set `export PYTHONPATH="$PWD/src"` in the current shell. Use the [environment template](../.env.example) to configure credentials for live cases.

## Live agent matrix

To run the recorded condition set, omit `--live-condition` to include autonomous parallel, autonomous sequential, and required prefetch cases. Omit `--adapters` to include all 16 runtimes. Carry earlier reservations forward only when continuing the same budget.

```bash
.venvs/plain/bin/python scripts/benchmark.py --profile live \
  --date 2026-11-23 --repeat 1 --budget 5 --env-file .env
```

`--already-reserved-usd` subtracts previous reservations from the specified ceiling. The runner divides the available estimate across planned cases. The records preserve usage, blocked cases, and HTTP errors. The [recorded spend](../evidence/project-spend.json) is an estimate.

## Live provider runs

Install the Octen SDK environment and choose the finite API budget for this run. The default provider suite includes Web Search, Broad Search, Premier, Extract, and configuration variants. Provider entitlements determine which endpoints succeed.

```bash
python3 scripts/setup_envs.py octen-sdk
.venvs/octen-sdk/bin/python -m searchbench.cli provider \
  --repeat 2 --sdk --budget 0.50 --env-file .env
.venvs/plain/bin/python -m searchbench.cli provider \
  --only additional --repeat 2 --budget 0.10 --env-file .env
```

Use `--only sdk` for the Octen SDK probe and `--only follow-up` for the focused query. Failing cases can cause a nonzero exit code with their evidence still recorded.

## Analyze saved evidence offline

Run `.venvs/plain/bin/python scripts/analyze.py` to summarize the archived results. `scripts/summarize_live.py` and `scripts/analyze_deep_dive.py` write derived files into their input folders. To keep the distributed evidence intact, pass a working copy with `--input`.

```bash
mkdir -p runs/reanalysis
cp -R evidence/framework-live-current runs/reanalysis/
cp -R evidence/framework-deep-dive runs/reanalysis/
.venvs/plain/bin/python scripts/summarize_live.py --input runs/reanalysis/framework-live-current
.venvs/plain/bin/python scripts/analyze_deep_dive.py --input runs/reanalysis/framework-deep-dive
```

## Deep-dive experiments

See the [tool execution comparison](DEEP_DIVE.md), [runtime diagrams](ARCHITECTURE.md), and [search strategy and evidence analysis](SEARCH_STRATEGY.md). The research task remains pinned to November 23, 2026. The additional research was recorded on November 24, 2026.

The four tool conditions ran once for every framework. The first two compare tool scheduling while both allow a multi-call model response. The failure conditions compare a returned terminal tool error with an exception escaping the shared callable. Every synthetic event is separately tagged in the trace.

```bash
export PYTHONPATH="$PWD/src"
deep_run="runs/deep-dive-$(date +%s)"
mkdir -p "$deep_run"
prior=$(python3 -c 'import json; print(json.load(open("evidence/project-spend.json"))["combined_estimated_reservations_usd"])')

# Repeat with the condition pairs given below.
.venvs/plain/bin/python scripts/benchmark.py --profile live \
  --live-condition agent-parallel --tool-study slow-retry \
  --date 2026-11-23 --env-file .env --budget 5 --already-reserved-usd "$prior" \
  --output "$deep_run/slow-retry"
```

Use `agent-serial-batch / slow-retry`, `agent-parallel / partial-failure`, and `agent-parallel / raised-exception` for the other conditions. Their output labels are `serial-batch`, `partial-failure`, and `raised-exception`. Use the preceding phase's `spend.json` combined estimate as the next `--already-reserved-usd`. A nonzero benchmark exit code can reflect an observed error case, and the script still writes the matrix and spend. Run `scripts/analyze_deep_dive.py --input "$deep_run"` from the plain environment for derived scheduling metrics.

```bash
uv pip install --python .venvs/langgraph/bin/python -r requirements/langgraph-deep-dive.txt
.venvs/langgraph/bin/python scripts/architecture_experiment.py \
  --kind langgraph-resume --date 2026-11-23 --budget 0.25 --output "$deep_run/langgraph-resume"
.venvs/openai-agents/bin/python scripts/architecture_experiment.py \
  --kind agents-manager --date 2026-11-23 --budget 0.35 --output "$deep_run/agents-manager"
.venvs/plain/bin/python scripts/evidence_replay.py \
  --repeat 2 --budget 0.35 --output "$deep_run/evidence-replay"
```

The three standalone budget ceilings sum to $0.95. Confirm that the recorded remaining project allowance covers the chosen ceilings before launching them and carry actual reservations forward. The evidence replay uses actual previously delivered Octen excerpts and new OpenAI responses. It issues zero new Octen requests and is labeled separately from the live agent matrices.
