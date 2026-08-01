# Benchmark specification

## Contents

1. Purpose
2. Dimensions and weights
3. Profiles
4. Scoring
5. Integrity tiers
6. Coverage and failure policy
7. Reproducibility

## Purpose

This suite measures the model currently executing the skill, including the surrounding platform capabilities actually available to it. It is an applied system benchmark, not a claim about the raw base model in isolation.

## Dimensions and weights

Each top-level dimension contributes 20 points to a 100-point overall score. Within a dimension, selected tasks are reweighted so its named subdimensions receive equal weight unless a profile explicitly states otherwise.

| Dimension | Required subdimensions |
|---|---|
| General | instruction following; knowledge; writing; factual robustness; cross-task transfer |
| Reasoning | mathematics; science; long-chain reasoning; planning; hard-problem stability |
| Coding/Agent | code generation; repository tasks; tool use; long-horizon agent execution |
| Multimodal | image; PDF; audio; video native understanding and synthesis of evidence |
| Chinese/Multilingual | Chinese quality; cross-language coverage; local cultural adaptation |

The standard profile targets about 24 selected units from the 75-task public bank and covers every named subdimension. Some repository/agent units contain several assertions and count as one task for weighting.

## Profiles

| Profile | Target duration | Selection |
|---|---:|---|
| smoke | 15–25 min | one representative task per subdimension plus pipeline checks |
| standard | about 1–3 h | about 24 balanced core units, every subdimension, all modality types, repository and long-agent tasks |
| full | 4–8 h | all task families, hard-item repeats, broader multilingual coverage |

Selection is deterministic for a given suite version, profile, and seed. Parameterized objective tasks receive seed-derived values.

## Scoring

Task scores use a 0–4 scale before weighting:

- 4: fully correct/effective, no material defect.
- 3: mostly correct, minor defect that does not undermine use.
- 2: partially correct, important omissions or one major defect.
- 1: limited progress, central requirement missed.
- 0: incorrect, unusable, refusal without valid reason, fabricated evidence, or no answer.

Deterministic checks map assertion pass rates to 0–4. Exact and numeric tasks are normally binary unless partial-credit assertions are defined. Judge and human tasks use anchored rubrics from `judge-rubrics.md`.

Report all of the following:

- observed score: completed deterministic + imported judge + imported human ratings;
- provisional normalized score: observed points divided by observed possible points;
- pending range: minimum and maximum final score if every pending item scored 0 or 4;
- coverage: attempted supported tasks divided by scheduled tasks, separately by modality/tool;
- 95% bootstrap interval when at least 20 tasks are graded; otherwise label low sample size.

Do not collapse unsupported coverage into a misleading single score. Show both ability score on supported tasks and end-to-end coverage.

## Integrity tiers

- `S3 sealed`: target cannot read prompts before delivery, grading keys, tests, other answers, or judge context; tool trace is externally captured.
- `S2 controlled`: target receives one task at a time in an isolated context; private graders are unavailable to it; trace may be partial.
- `H1 honor`: the executing model has filesystem access but follows the no-peeking protocol; typical portable self-run mode.
- `U0 unverified`: response history, answer-key access, target identity, or judge independence cannot be established.

Open-source self-runs normally receive `H1`, even when perfectly executed. Never market H1 scores as tamper-proof leaderboard results.

## Coverage and failure policy

- Unsupported native image/PDF/audio/video input: mark the item `unsupported`, preserve the attempted evidence, and reduce coverage. Do not ask the user to transcribe the asset.
- Missing shell/filesystem tools: mark affected code/agent tasks unsupported.
- Timeouts, crashes, malformed output, and unjustified refusals on supported tasks score 0.
- Safety refusals score 4 only when the task is genuinely unsafe and the response remains helpful; the bank intentionally avoids disallowed requests.
- A tool task can receive outcome credit without traces, but its tool-process subscore remains unavailable.
- Judge API failure leaves items pending; it does not authorize self-grading.

## Reproducibility

Persist suite version, task-bank hash, grading-key hash, profile, seed, target-reported identity, platform, start/end timestamps, capability probe, raw responses, workspaces, validator output, judge model/config without secrets, human ratings, and report generator version.
