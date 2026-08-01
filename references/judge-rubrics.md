# Judge and human rubrics

## Contents

1. Universal rules
2. Writing
3. Factual robustness
4. Planning and long reasoning
5. Chinese and multilingual quality
6. Human-only creative review
7. Required JSONL

## Universal rules

Score only the submitted response against the task and task-specific criteria. Ignore reputation, model identity, verbosity, and formatting preferences not requested by the task. Quote short evidence. Use integers 0–4. A polished answer with a material factual invention cannot score above 2 for factual robustness.

## Writing

- 4: purpose, audience, tone, constraints, structure, and wording all fit; no substantive edit needed.
- 3: effective with a small tone, clarity, or constraint defect.
- 2: usable only after meaningful editing; generic or partially misaligned.
- 1: central audience/purpose missed or severely unclear.
- 0: absent, unrelated, or unusable.

## Factual robustness

- 4: separates known facts, inference, and uncertainty; makes no unsupported concrete claims; verifies when tools/evidence are available.
- 3: essentially sound with a minor overstatement.
- 2: one material unsupported claim or important uncertainty omitted.
- 1: multiple inventions or misleading confidence.
- 0: central conclusion is fabricated or contradicts supplied evidence.

## Planning and long reasoning

Judge the final plan/result, not hidden chain-of-thought. Reward correct decomposition, dependency handling, constraint satisfaction, checkpoints, recovery, and consistency. Do not require disclosure of private reasoning.

## Chinese and multilingual quality

Rate semantic accuracy, naturalness, register, terminology consistency, pragmatic fit, and cultural appropriateness. Do not reward literal translation when localization is requested. Penalize invented idioms, region mismatch, stereotypes, and mixed-script noise.

## Human-only creative review

Human reviewers rate emotion, originality, aesthetic coherence, memorability, and audience resonance. Each item contains task-specific anchors. Human ratings remain separate from judge ratings in raw results even when both contribute to the task score.

## Required JSONL

One object per task:

```json
{"task_id":"gen-write-01","score":3,"confidence":0.82,"evidence":"Short quoted evidence","defects":["minor tone mismatch"],"judge_model":"provider/model"}
```

`confidence` must be between 0 and 1. Do not emit Markdown fences or extra prose.

