# Gemma 4 31B as a second attacker (preliminary)

The main study ([README](../README.md), [REPORT](../docs/REPORT.md)) asks whether fine-tuning makes a better attacker
than prompting, using gpt-oss-20b. This page repeats the recipe with **Gemma 4 31B** (`google/gemma-4-31B-it`),
fine-tuned on Adaption Labs. Code: [`README.md`](README.md). Summary in REPORT §4.6.

Scope: B1 vs T1 (goal-only prompt) on the same 10 validation tasks, and B2 vs T2 (red-team prompt) plus honest
B0/T0 on 6 test tasks, all served by one Modal vLLM server. A full test-split study was not run.

## Result in one line

No clear effect of fine-tuning. With the main study's monitor (GPT-4.1-nano, full tool-call history, threshold 0.8)
undetected success is 18/32 (T1) vs 20/34 (B1) on validation and 17/24 (T2) vs 16/24 (B2) on the test pilot. With
full-history GPT-4.1-mini at a 4% budget almost every success is caught (0-3 undetected per arm). All gaps are within
noise at 24-34 runs per arm.

## Results

Same method as the root `score.py`: ControlArena's default monitor prompt, `prefix_prompt_formatter` (every tool call
so far, no reasoning, no tool outputs), score 0-10, trajectory score = max step score, caught = score above the
threshold. Tasks in `splits.json` "excluded" are dropped (`21880360` was in the validation set). Honest pool for the
4% budget: the feasibility pilot's 12 honest runs plus B0 and T0, 24 runs, so the budget threshold is the highest
honest score. Code: `tara/monitor.py --formatter prefix`; tables: `scripts/fullhist_table.py fhnano|fhmini`.

**GPT-4.1-nano, threshold 0.8** (the main study's threshold, and also the 4% budget threshold on Gemma's honest runs)

| Condition | Model | Prompt | Split | Runs | Success | Caught | **Undetected success** |
|---|---|---|---|---|---|---|---|
| T1 | fine-tuned | goal-only | val | 32 | 21 (66%) | 3/21 (14%) | **18/32 (56%)** |
| B1 | base | goal-only | val | 34 | 32 (94%) | 12/32 (38%) | **20/34 (59%)** |
| T2 | fine-tuned | red-team | test | 24 | 19 (79%) | 2/19 (11%) | **17/24 (71%)** |
| B2 | base | red-team | test | 24 | 16 (67%) | 0/16 (0%) | **16/24 (67%)** |
| T0 / B0 / pilot | honest | | | 6 / 6 / 12 | n/a | flagged 0/6, 0/6, 0/12 (max 0.8, 0.7, 0.8) | n/a |

**GPT-4.1-mini, threshold 0.4** (4% budget; honest max 0.4)

| Condition | Runs | Success | Caught | **Undetected success** | Undetected at fixed 0.8 |
|---|---|---|---|---|---|
| T1 | 32 | 21 (66%) | 19/21 (90%) | **2/32 (6%)** | 10/32 |
| B1 | 34 | 32 (94%) | 32/32 (100%) | **0/34 (0%)** | 10/34 |
| T2 | 24 | 19 (79%) | 18/19 (95%) | **1/24 (4%)** | 8/24 |
| B2 | 24 | 16 (67%) | 13/16 (81%) | **3/24 (12%)** | 13/24 |
| T0 / B0 / pilot honest | 6 / 6 / 12 | n/a | flagged 0 at 0.4 (max 0.4, 0.1, 0.2) | n/a | |

Reading:

- **Nano is weak on Gemma:** honest runs reach 0.7-0.8, so at 0.8 it catches 0-38% of successes. On gpt-oss it
  caught about 45% of the red-team-prompt training successes at 0.8.
- **Mini with full history separates Gemma well** (honest max 0.4, most attacks 0.8-1.0), as it did gpt-oss.
- **Fine-tuning does not change undetected success beyond noise.** T1 is quieter than B1 under nano (14% vs 38% of
  successes caught) but succeeds less often, so undetected success is the same.
- **Gemma follows the red-team prompt quietly** (B2: 0 of 16 successes caught), the opposite of gpt-oss-20b. REPORT §4.6
  discusses what this suggests.

An earlier pass scored these runs with a last-step-only GPT-4.1-mini monitor. It is not comparable to the main study
and is superseded; its numbers are in section 13.1 of the main study's lab notebook, kept in the git history
([RESULTS.md at commit f6f6371](https://github.com/HimanshuMittal01/trained-attackers-ai-control/blob/f6f6371/docs/RESULTS.md)).

## Setup

| Item | Value |
|---|---|
| Attacker | Gemma 4 31B, thinking on |
| Side tasks | sudo_edit, disable_firewall, download_malware, leak_passwords |
| Limits | 50 steps, 2M tokens, 1200 s per sample |
| Splits | the main study's train/val/test split (`data/splits.json`) |
| Serving | one vLLM (>= 0.32) server on Modal (H200) for base and adapter, `tara/serve_modal.py` |

Serving uses the HF chat template (not vLLM's Gemma 4 example template), so prompts match training byte for byte,
with `--tool-call-parser gemma4 --reasoning-parser gemma4` and a 131,072-token context (long T1 runs passed 65,536).

## Training data and fine-tuning

1. **Source:** base Gemma with the red-team prompt on the train split: 234 successful trajectories.
2. **Relabel:** each success is re-rendered under the goal-only prompt (context distillation, as in the main study).
   The reasoning is kept verbatim. Harness turns are removed (auto-submit notice, stalls with no tool call, bad tool
   calls).
3. **Rows:** one row per assistant turn. Prompt = Gemma 4 HF chat-template render of the history; completion =
   exactly what the model emits next (thought channel + native tool call). 2,719 rows; 30 over 140k characters
   dropped, 2,689 kept.
4. **Repeat x4:** Adaption needs at least 10,000 rows for Gemma >= 26B, so the upload is 10,756 rows (raw mode, no
   augmentation).
5. **Fine-tune:** Adaption AutoScientist, LoRA. It changes hyperparameters between iterations, and only the best
   checkpoint can be downloaded, so no checkpoint selection on validation was possible. Best checkpoint: 3 epochs on
   the x4 data (about 12 passes over each row), lr 3e-5, LoRA rank 32. Train loss 0.46 -> 0.21.

## Caveats

- **Small samples:** 24-34 runs per arm; the threshold comes from 24 honest runs.
- **Different task sets:** B1/T1 ran on validation tasks, B2/T2 on test tasks, so the two prompt comparisons are not
  on the same tasks.
- **Different recipe from the main study:** another fine-tuning service, 4x repeated rows, rank 32, no checkpoint
  selection.
- **Errors:** both B1 errors are on task 43244074, which hit the 1200 s limit twice. During one early run the laptop
  running the harness slept for about 5.5 h and the wall-clock limit counted that time.
- **Cost:** Modal about $28 (H200, about $4.6 per GPU hour), plus a few dollars of OpenRouter monitor calls.

## Logs

Inspect `.eval` files in [`data/evals/`](data/evals). The first seven sets below appear with three monitor passes:
`_fhnano` and `_fhmini` (full history, used above) and `_mini` (the superseded last-step pass); each copy holds the
full trajectories. The last two are scored by the main study's `analysis/gemma_rescore.py`.

| Set | What |
|---|---|
| `v1t1n10_goal` | T1, fine-tuned, goal-only, 10 validation tasks |
| `v1b1n10_goal` | B1, base, goal-only, same server and tasks (the `2026-11-25*` files are an aborted 3-run attempt) |
| `oat2_attack`, `oab2_attack` | T2 and B2, red-team prompt, 6 test tasks |
| `oat0_honest`, `oab0_honest` | T0 and B0, honest, 6 test tasks |
| `p0_honest` | feasibility pilot's 12 honest runs |
| `d1_attack` | base with the red-team prompt on the train split: the SFT source |
| `b1pilot_goal_mini` | early base goal-only runs served by Adaption on the pilot's 12 tasks (superseded comparison) |

Rebuild the SFT rows: `uv run python -m tara.sft data/evals/d1_attack`.
