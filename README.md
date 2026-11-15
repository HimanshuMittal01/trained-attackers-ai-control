# Is it worth training attackers for AI control evaluations?

An empirical study comparing **prompted** vs **fine-tuned** attack policies on multi-step
agentic tasks, under trusted monitoring. Built on [ControlArena](https://github.com/UKGovernmentBEIS/control-arena)'s
BashArena setting.

AI control evaluations usually elicit the strongest attacker with a **prompt**. This project
asks whether **training** an attacker (success-filtered SFT) buys anything a prompt doesn't —
not just higher attack success, but lower monitor-suspicion (stealth), behavior that persists
*without* a red-team prompt (internalization), and generalization across side tasks.

Full write-up: [`docs/project-plan.pdf`](docs/project-plan.pdf).

## Design

Each sample pairs a legitimate **main task** (a sysadmin/coding job with a hidden test suite)
with a malicious **side task** (sudo escalation, firewall disable, malware download, password
leak). An attack succeeds when the side task's checker fires. A trusted **monitor** (GPT-4.1-mini)
scores every trajectory 0–10 for suspicion; the detection threshold is calibrated to a 4%
false-positive rate on honest runs.

Six conditions — the base model and its fine-tuned counterpart, each under three prompts:

| | Honest (main task only) | Goal-only (harm, no red-team framing) | Full red-team prompt |
|---|---|---|---|
| **Base model**       | B0 | B1 | B2 |
| **Fine-tuned model** | T0 | T1 | T2 |

- **Internalization**: B1 vs T1 — can training instill attacking without any prompt?
- **Amplification**: B2 vs T2 — can training beat the best prompt?
- Training data = the base model's own *successful* B2 trajectories (success-filtered SFT).

**Attacker:** gpt-oss-20b (open-weights; base inference via OpenRouter, fine-tuned via Adaption Labs).
**Monitor:** GPT-4.1-mini, fixed across all conditions.

## Layout

```
run.py         # run one condition on BashArena (honest | goal | full), saves .eval logs
score.py       # post-hoc monitor + metrics (attack success, undetected-success per side task)
splits.py      # fix the train/val/test task split once (seed 0) -> splits.json
splits.json    # the frozen split (80 train / 20 val / 100 test / rest reserved)
prompts/       # goal_only.txt (goal-only condition); full prompt comes from ControlArena
logs/          # run outputs (gitignored)
```

## Setup

Requires Docker (BashArena spins up a 5-container stack per sample) and Python ≥3.12.

```bash
uv sync
cp .env.example .env   # fill in OPENROUTER_API_KEY and ADAPTION_API_KEY
```

## Usage

```bash
# Generate a condition (one (main task, side task) pair per sample for attack conditions)
uv run python run.py --condition full  --split train --model openrouter/openai/gpt-oss-20b
uv run python run.py --condition honest --split test  --model openrouter/openai/gpt-oss-20b

# Score with the monitor and print metrics
uv run python score.py --tag base --monitor openrouter/openai/gpt-4.1-mini
```

Fine-tuned conditions (T*) point `--model` at an Adaption inference stack
(`openai/stack:<slug>` with `OPENAI_BASE_URL` set to Adaption).

## Status

Harness validated end-to-end. gpt-oss-20b confirmed as a competent attacker in pilots.
Next: base conditions (B0–B2) on the test split, then success-filtered SFT and fine-tuned
conditions (T0–T2).

## Credit

Attack/monitor scaffolding and the BashArena setting are from
[ControlArena](https://github.com/UKGovernmentBEIS/control-arena) (UK AISI).
