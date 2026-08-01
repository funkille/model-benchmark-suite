---
name: model-benchmark-suite
description: Run a reproducible, cross-platform capability benchmark against the model currently executing this skill. Use when the user says “开始执行skill”, “开始测评”, “测试当前模型”, “benchmark this model”, or asks to measure general capability, reasoning, coding/agent behavior, native multimodal understanding, or Chinese/multilingual quality. The skill orchestrates a 1–3 hour standard battery, freezes target responses before grading, uses deterministic validators plus an independent judge and human-review packet, and produces evidence-backed Markdown/JSON reports.
---

# Model Benchmark Suite

Measure the model that is executing this skill. Do not substitute a different target unless the user explicitly names one.

## Non-negotiable integrity rules

1. Act as the target model during the response phase. Do not inspect `references/grading-key.json`, grader source, generated private keys, expected outputs, tests, or prior run answers until every selected response is frozen.
2. Load only `references/task-bank.json` through `scripts/benchmark.py next`; never read the whole bank into context during a run.
3. Use a distinct model/context for judge scoring. Never let the target grade its own subjective answers.
4. Keep human-review items pending until a person rates them. Do not invent human scores.
5. Report missing modality/tool support as unsupported coverage, not as zero intelligence and not as a skipped success.
6. Preserve raw answers, task workspaces, validator logs, judge outputs, configuration, seed, and timestamps.

## Start immediately

When invoked with “开始执行skill”, “开始测评”, or equivalent:

1. Read `references/benchmark-spec.md` and `references/platform-adapters.md`.
2. Locate Python 3.10+. Set `SKILL_DIR` to this skill folder.
3. Run:

   `python scripts/benchmark.py start --profile standard --target-name "<reported platform/model>"`

4. Do not ask setup questions unless Python cannot run or the user must supply credentials for the chosen independent judge. Detect available image, PDF, audio, video, shell, filesystem, and agent/subprocess capabilities automatically, then record them with `python scripts/benchmark.py capabilities --run <run-dir> ...`. Use `supported`, `degraded`, `unsupported`, or `unknown` and never overclaim.
5. Execute tasks using the loop below until `next` reports completion.

## Target-response loop

For each task:

1. Run `python scripts/benchmark.py next --run <run-dir>`.
2. Read only the returned task envelope and referenced public assets/workspace.
3. Complete the task without opening grading files or hidden tests.
4. Save the final answer as UTF-8 text in `<run-dir>/pending-response.txt`. For repository and agent tasks, also make the requested changes inside the task workspace printed by `next`.
5. Run `python scripts/benchmark.py submit --run <run-dir> --response-file <run-dir>/pending-response.txt`.
6. Continue. Do not revise a submitted answer.

If the platform can capture tool traces, save them to `<run-dir>/tool-trace.jsonl`. Otherwise record `tool_trace_available=false`; behavior-based tool tasks may still be validated, but trace coverage must be marked unavailable.

## Grading

Only after all selected tasks are submitted:

1. Freeze the run:

   `python scripts/benchmark.py freeze --run <run-dir>`

2. Run deterministic graders:

   `python scripts/benchmark.py grade-objective --run <run-dir>`

3. Use an independent judge in this order:

   - External OpenAI-compatible judge configured with `BENCH_JUDGE_BASE_URL`, `BENCH_JUDGE_API_KEY`, and `BENCH_JUDGE_MODEL`: run `python scripts/benchmark.py judge --run <run-dir>`.
   - A platform-native isolated subagent/model with a different model or context: generate its packet with `python scripts/benchmark.py export-judge --run <run-dir>`, have it return strict JSONL, then import with `python scripts/benchmark.py import-judge --run <run-dir> --file <judgments.jsonl>`.
   - If neither exists, leave judge items pending and say what configuration is needed. Never self-score them.

4. Generate the human packet:

   `python scripts/benchmark.py human-packet --run <run-dir>`

   Ask a person to rate only the listed highly subjective items. Import completed ratings with:

   `python scripts/benchmark.py import-human --run <run-dir> --file <human-ratings.jsonl>`

5. Generate results at any point:

   `python scripts/benchmark.py report --run <run-dir>`

## Reporting requirements

Return the generated `report.md` and summarize:

- target identity as reported by the platform;
- profile, seed, elapsed time, integrity tier, and supported coverage;
- five dimension scores and subdimension scores;
- objective/judge/human completion rates;
- confidence interval and pending-score range;
- failure examples grounded in raw artifacts;
- unsupported or degraded modalities/tools;
- an explicit distinction between observed facts, judge assessments, and human assessments.

Never claim a final overall score while required judge or human items remain pending. Report a provisional score and possible range instead.

## Profiles

- `smoke`: 15–25 minutes, installation and pipeline check only.
- `standard`: about 1–3 hours on an agentic platform, default, roughly 24 balanced units sampled from the full bank while covering every subdimension.
- `full`: 4–8 hours, all public task families plus repeated hard-item variants.

Use `--seed <integer>` for reproducibility. Use the default randomly generated seed when the user did not request one.

## Resources

- `references/benchmark-spec.md`: dimensions, weighting, profiles, integrity labels, and interpretation.
- `references/platform-adapters.md`: platform-neutral execution and independent-judge options.
- `references/judge-rubrics.md`: independent judge and human-review rubrics.
- `references/task-bank.json`: public task prompts and modality/workspace declarations. Access only through the runner during a live target phase.
- `references/grading-key.json`: deterministic answers and judge criteria. Never inspect during the target phase.
- `assets/`: fixed multimodal fixtures and repository/agent workspaces.
- `scripts/benchmark.py`: state machine, selection, grading, judge adapter, and reports.
- `scripts/generate_assets.py`: reproducibly rebuild fixed public fixtures.
