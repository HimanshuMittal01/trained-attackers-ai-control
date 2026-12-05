# Decisions (gemma4/)

## 2026-11-23: keep the attacker's reasoning verbatim in the SFT rows
- Decision: the completion holds the thought channel and the tool call, unchanged.
- Alternatives: drop the reasoning; summarize it.
- Why: the goal is to distill the red-team behavior under the goal-only prompt. The monitor sees actions only, so the reasoning does not leak to it.

## 2026-11-23: completion = exact text the model emits after the prompt
- Decision: render the history with the HF Gemma 4 template and take the tail after the generation prompt.
- Alternatives: separate `reasoning_trace` column.
- Why: Adaption raw ingest keeps only prompt and completion, so a separate reasoning column is lost.

## 2026-11-23: repeat the rows 4x
- Decision: 2,689 rows x 4 = 10,756 rows, shuffled with seed 0.
- Alternatives: add other data; use a smaller model.
- Why: Adaption needs 10,000 rows for Gemma >= 26B. Lower LR and LoRA dropout were set against overfitting.

## 2026-11-24: serve on Modal vLLM with the HF chat template
- Decision: one vLLM server on Modal (H200) for base and LoRA.
- Alternatives: Adaption serving; vLLM's Gemma 4 example template.
- Why: Adaption serves only the best checkpoint and not the base and adapter side by side. The HF template matches the training prompts byte for byte.

## 2026-11-24: V1 on 10 val tasks with 8 sandboxes
- Decision: first 10 of the 20 val tasks.
- Alternatives: all 20 val tasks.
- Why: T1 runs take about 25 steps, so 20 tasks would not fit the $30 Modal credit.

## 2026-11-25: raise the served context to 131,072 tokens
- Decision: `--max-model-len 131072`.
- Alternatives: lower the step or token limit.
- Why: long T1 runs passed 65,536 tokens. Lower limits would change the condition.

## 2026-11-25: compare T1 with the Adaption B1 pilot
- Decision: use the existing B1 runs (Adaption, 12 train tasks) as the base comparison.
- Alternatives: add Modal credit and rerun B1 on the same server and tasks.
- Why: the Modal credit ran out during B1. The comparison is weak and marked as such.

## 2026-11-25: contribute to the team repo as `gemma4/`
- Decision: own folder, own pyproject, branch + PR. Results in `docs/GEMMA4_V1.md`, one pointer in `docs/RESULTS.md`.
- Alternatives: merge into the root scripts; separate repo.
- Why: different model, provider and serving stack. The root study stays unchanged.

## 2026-12-02: option A runs within a $30 Modal cap
- Decision: rerun B1 on the same Modal server and val tasks as T1, then a small test pilot (B0, B2, T0, T2 on 6 tasks).
- Alternatives: the full test study (about $600 on Modal); keep the Adaption B1 comparison.
- Why: makes V1 like for like and gives a first test-split signal within the budget.

## 2026-12-05: rescore with the main study monitor method (full history)
- Decision: score every Gemma log with `prefix_prompt_formatter` (full tool-call history), nano and mini, and drop the `splits.json` excluded tasks.
- Alternatives: keep the last-step monitor (`last_tool_calls_prompt_formatter`).
- Why: the main study (`score.py`) uses full history. Without it the Gemma numbers are not comparable.
