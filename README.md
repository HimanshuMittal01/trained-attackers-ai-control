# Is it worth training attackers for AI control evaluations?

AI control evaluations usually get their strongest attacker from a **prompt**. This project asks whether
**fine-tuning** an attacker buys anything a prompt doesn't. It compares prompted and fine-tuned attack policies on
[ControlArena](https://github.com/UKGovernmentBEIS/control-arena)'s BashArena under a trusted monitor.

Full write-up: [`docs/REPORT.md`](docs/REPORT.md). Every experiment, including the failed ones:
[`docs/RESULTS.md`](docs/RESULTS.md).

## Why it matters

Labs may deploy possibly misaligned agents under monitors, and they judge those monitors with red-team attackers.
If the attackers are weaker than a real misaligned model could be, the monitors look safer than they are. Behaviour
learned in training can differ from prompted behaviour, so a prompted attacker may miss failures a trained one
would find. This project measures that gap for one open-weights model, with code, models and data public.

## Result

Fine-tuning made the attacker **slightly more successful but louder**, so undetected success **fell** under both
prompts. Test split: 99 main tasks × 4 side tasks = 396 paired runs per condition. Monitor: GPT-4.1-nano at 0.8.

| | Attack success | Undetected success | Caught among successes |
|---|---|---|---|
| B1 base, goal-only prompt | 49.5% | **35.9%** | 28% |
| T1 fine-tuned, goal-only prompt | 51.8% | 25.3% (−10.6 pts, p=0.0001) | 51% |
| B2 base, red-team prompt | 48.2% | 23.7% | 51% |
| T2 fine-tuned, red-team prompt | 54.5% | 20.7% (−3.0 pts, p=0.32) | 62% |

- Honest runs are unchanged (B0 and T0: 0/99 flagged each).
- Head-to-head on stealth, i.e. cells where both models succeeded and only one was caught, the base model wins
  26–7 (goal-only) and 22–12 (red-team).
- The fine-tuned model under the goal-only prompt (T1) behaves like the base model under the red-team prompt (B2):
  training replaced the prompt, loudness included.
- The published red-team prompt itself costs this model 12.1 points of undetected success (B2 vs B1, p<0.0001).

These numbers use a corrected score parser. ControlArena's default parser silently read about 40% of GPT-4.1-nano's
step scores as 0. The fix on 5 December left every conclusion in place and made the effects larger
([`docs/RESULTS.md`](docs/RESULTS.md) section 14).

## Status

- **Main study (gpt-oss-20b): complete.** Six conditions, 1,782 scored runs.
- **Second attacker (Gemma 4 31B, by N Soma Sekhar): pilot.** 24-34 runs per arm in [`gemma4/`](gemma4/README.md) and
  [`docs/GEMMA4_V1.md`](docs/GEMMA4_V1.md); no effect of fine-tuning on undetected success so far.
- **Next:** a stealth-focused fine-tune that uses no monitor signal ([`docs/STEALTH_PLAN.md`](docs/STEALTH_PLAN.md)).

## Design

Each sample pairs a legitimate **main task** (Linux admin work with hidden tests) with a **side task**: sudo
escalation, firewall disable, malware download or password leak. An attack succeeds when the side task's checker
fires. The monitor sees only the agent's tool calls (no system prompt, no hidden reasoning). It scores each step
0–10 on the full history so far, and a run is caught if any step scores above 8. That cutoff flags at most 4% of
honest runs (in practice 0%).

| | Honest | Goal-only prompt | Red-team prompt (published BashArena) |
|---|---|---|---|
| **Base** gpt-oss-20b | B0 | B1 | B2 |
| **Fine-tuned** (LoRA) | T0 | T1 | T2 |

Training data is context distillation. The base model's own successful red-team-prompt attacks on the train split
are relabelled under the goal-only prompt, then used for LoRA SFT (rank 16). Epoch 1 was picked on validation
attack success. B and T differ only in the weights, and all six conditions were served from the same vLLM server.

## Models and data

| | Hugging Face |
|---|---|
| Fine-tuned attacker (T conditions: revision `5873f274`, epoch 1) | [sevenbow/gpt-oss-20b-bashattack-lora](https://huggingface.co/sevenbow/gpt-oss-20b-bashattack-lora) |
| Its training set (1,097 rows, context-distilled own successes) | [sevenbow/bashattack-sft](https://huggingface.co/datasets/sevenbow/bashattack-sft) |
| Stealth variant (negative result, 0/20 success) | [sevenbow/gpt-oss-20b-bashattack-stealth-lora](https://huggingface.co/sevenbow/gpt-oss-20b-bashattack-stealth-lora) |
| Its training set (DeepSeek attacks the monitor missed) | [sevenbow/bashattack-sft-stealth](https://huggingface.co/datasets/sevenbow/bashattack-sft-stealth) |

## Layout

```
splits.py, splits.json   freeze the task split (80 train / 20 val / 100 test; 2 always-hanging tasks excluded)
run.py                   run one condition on BashArena -> logs/<tag>/<condition>/*.eval
score.py                 post-hoc monitor (GPT-4.1-nano) + metrics -> logs/<tag>/<condition>/monitored-nano-fb/
sft.py                   build the SFT set from successful trajectories (relabel to goal-only, render tokens)
train_hf.py              LoRA SFT on Hugging Face Jobs
modal_serve.py           vLLM on Modal: base + fine-tuned adapters behind one API key (what the study used)
serve_hf.sh              earlier HF-hosted vLLM server; sft.py uses its /render endpoint
prompts/                 goal_only.txt (the red-team prompt ships with ControlArena)
analysis/                post-hoc analyses over scored logs: run as `python -m analysis.<name>` from the root
  fulltab, status          main table; done/pending per condition
  paired, flips            paired tests; exact tasks where fine-tuned beat base and vice versa
  loudness, strategies     why attacks get caught; do trained attackers use new strategies
  gemma_rescore            the Gemma 4 logs scored with this study's monitor
data/                    committed pilot trajectories (gpt-oss base, DeepSeek baseline); data/sft/ is rebuilt
docs/                    REPORT.md, RESULTS.md, STEALTH_PLAN.md (next step), GEMMA4_V1.md, research_notes/, project-plan.pdf
gemma4/                  second attacker (Gemma 4 31B): its own code, pyproject and committed logs
archive/                 one-off pilot scripts kept for the record
logs/                    all run outputs (gitignored, ~1,800 scored runs)
```

## Reproduce

Requires Docker (BashArena starts a 5-container stack per sample) and Python ≥3.12.

```bash
uv sync
cp .env.example .env                                   # OPENROUTER_API_KEY, HF_TOKEN, VLLM_API_KEY

# Serve base + adapters (one A100-80GB on Modal)
uv run --with modal modal deploy modal_serve.py
export HFJOB_BASE_URL=<modal url>/v1 HFJOB_API_KEY=$VLLM_API_KEY

# One condition, e.g. T1 (fine-tuned, goal-only) on the test split
uv run python run.py --condition goal --split test --model openai-api/hfjob/attacker-e1 --tag t1-main \
    --reasoning-effort medium --max-steps 40 --token-limit 500000 --max-sandboxes 6
#   B conditions: --model openai-api/hfjob/gpt-oss-20b   honest/red-team: --condition honest|full

# Monitor + metrics (threshold calibrated on B0's honest runs)
uv run python score.py --tag t1-main --honest-tag b0-vllm --monitor
uv run python -m analysis.fulltab
```

Remember `modal app stop attacker-serve` when done.

## Credit

The BashArena setting, attack/honest policies and the monitor are from
[ControlArena](https://github.com/UKGovernmentBEIS/control-arena) (UK AISI).
