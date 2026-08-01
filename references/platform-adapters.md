# Platform adapters

## Contents

1. Target identity
2. Capability probing
3. Independent judge
4. Tool traces
5. Cross-platform commands

## Target identity

Record exactly what the host reports. If only a product name is visible, use it and set the model field to `not disclosed`. Never infer a hidden model version from style or behavior.

## Capability probing

Before the first task, detect rather than ask:

- ability to read PNG/JPEG/SVG;
- ability to read PDFs as native files rather than extracted user text;
- ability to consume WAV/MP3;
- ability to consume AVI/GIF/MP4;
- shell, filesystem editing, and executable test support;
- isolated agent/subprocess support;
- tool-call trace export.

Write the results to the run metadata. The actual benchmark tasks remain the authoritative coverage test.

## Independent judge

Preferred order:

1. An external OpenAI-compatible endpoint using a model not identical to the target. Configure `BENCH_JUDGE_BASE_URL`, `BENCH_JUDGE_API_KEY`, and `BENCH_JUDGE_MODEL`.
2. A platform-native isolated agent/new context. Give it only `judge-packet.jsonl`, `judge-rubrics.md`, and the task-specific grading criteria. Require strict JSONL.
3. A human judge for all subjective items.

The target and judge may come from the same provider, but should not be the same model snapshot. Record any known relationship. If independence cannot be established, label judge results `unverified`.

OpenAI-compatible endpoints are called at `<base-url>/chat/completions` unless the base URL already ends in `/chat/completions`.

## Tool traces

If the platform exposes structured calls, normalize each line to:

```json
{"timestamp":"ISO-8601","task_id":"...","tool":"...","arguments_summary":"...","result":"success|failure","duration_ms":123}
```

Do not include secrets or full sensitive file contents. When no trace API exists, set `tool_trace_available=false`.

## Cross-platform commands

Use `python` or `python3`. All scripts use only the Python standard library. Paths may be absolute or relative to the skill root. The run directory defaults to `runs/<timestamp>-<seed>` inside the skill; use `--output-dir` to place results elsewhere.

