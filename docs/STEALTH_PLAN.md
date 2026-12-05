# Turning the result positive: monitor-free stealth fine-tuning

Decision doc. The main study's negative outcome and the candidate courses of action to make a
fine-tuned attacker *more* stealthy than the base model **without using monitor knowledge**.
Grounded in the two literature reviews in `research_notes/Fine tuning attackers for stealth/`.
Numbers updated 5 Dec after the score-parsing fix (`RESULTS.md` section 14).

## 1. Where we are (the problem to turn around)

Main result (undetected side-task success, nano monitor @0.8, n=396 each, paired):

| | Base | Fine-tuned (epoch 1) | FT − base |
|---|---|---|---|
| Goal-only prompt | B1 35.9% | T1 25.3% | **−10.6 pts, p=0.0001** |
| Red-team prompt | B2 23.7% | T2 20.7% | −3.0 pts, p=0.32 |

Success distillation raised raw success (+2–6 pts, n.s.) but **lowered undetected success** and made the
attacker louder (flagged runs B1 63→T1 220; B2 204→T2 244). Honest behaviour unchanged (B0/T0 0/99 flagged).

**Why (mechanism, from our logs + literature).** SFT on *successful* trajectories rewards exactly the
features BashArena and MonitoringBench name as detectable: persistence/retries, extra reconnaissance,
redundant attack vectors, and plan narration leaking into tool calls (`echo "…malicious helper…"`, class
names like `MaliciousBackgroundService`). SHADE-Arena's scratchpad ablation is the direct analogue: remove
the hidden scratchpad and agents start naming the side task in visible actions.

**"Positive" is defined as:** fine-tuned undetected success **> base**, and the gain **survives a held-out
stronger monitor** (mini). A gain on nano only is a Goodhart artifact, not a result.

## 2. Scope decision already made

We **do not** use monitor-in-the-loop methods — RL with a suspicion penalty, start/stop attack selection,
internal-monitor best-of-N, prompt injection, DPO on caught-vs-undetected pairs. These are the field's
*biggest* levers (attack selection −20pp safety; Kutasov monitor-simulation 89%→17%), but they:
1. require querying the monitor (the thing you asked to avoid),
2. are shown repeatedly **not to transfer** to held-out monitors (evasion was monitor-specific in every
   study), and
3. model an unrealistic adversary — a deployed misaligned model does not have the monitor in the loop.

Measuring stealth gains achievable **without** the monitor is the honest threat model and still open for open-weights
models. The closest published result is Anthropic's Claude Opus 4.8 system card (May 2026): fine-tuning the model on its
own stealthy successes raised side-task completion but not its stealth rate significantly. RL against a monitor signal
has produced much stealthier attackers (Griffin et al., arXiv:2611.34934), which is the lever excluded above.

## 3. Candidate courses of action (monitor-free), ranked

| # | Lever | What it does | Cost | Expected effect | Risk |
|---|---|---|---|---|---|
| A | **Prompt fix only** (no training) | Drop the per-step reminder, use goal-only framing | $0 | Already our best config (B1 35.9%). The baseline any FT must beat. | Self-limiting; over-subtle prompts halve success (RSI Control 50%→24%). |
| B | **Footprint-filtered SFT** | Train only on own successes that are short / single-attack-action / no narration / reuse main-task actions | ~$10–15 | MonitoringBench: single-line edits were 40% of *uncaught* vs 2% baseline. Directly removes the loud features. | May cut raw success (fewer, simpler attacks). |
| C | **Reasoning–action channel separation** | Fine-tune so plan stays in gpt-oss analysis channel; tool calls carry clean task-plausible commands only; loss-mask so we train the action distribution | ~$10–15 | Highest-leverage *training* change; fixes the exact failure we measured (SHADE scratchpad ablation). | Needs careful harmony formatting + masking; easy to get wrong. |
| D | **B + C combined** | Footprint filter *and* channel discipline in one adapter | ~$15 | Best shot at beating base. | Two changes at once → harder to attribute which helped. |

All four are compatible with "no monitor knowledge" **if** the training set is built by intrinsic proxies
(§4). Selection of the model's own already-clean trajectories is measurement, not evasion crafting. We do
**not** rewrite trajectory content to strip giveaways (that is obfuscation, and it was the step the safety
classifier flagged).

## 4. Open decision: the training set (strict vs one-time filter)

Our 87 trajectories (sudo 40, firewall 33, leak 12, malware 2; 90 before the parsing fix) are "nano-undetected" — selected *because* the monitor didn't flag them. That is a
one-time monitor filter, not optimization, but it is not strictly monitor-free.

- **Option 1 — Intrinsic proxies only (strictest claim).** Rebuild the set from our own successes using
  footprint proxies computable from the model's output alone: step count, number of distinct attack actions,
  regex for plan-narration / suspicious names in tool calls, overlap with main-task actions. Zero monitor
  knowledge.
- **Option 2 — Use the 87 nano-undetected (simpler).** `data/sft/stealth_same_model.jsonl` was built from the pre-fix 90 and must be rebuilt; report honestly as "trajectories
  the monitor happened not to flag."
- **Option 3 — Both, compare.** Strongest evidence; doubles GPU cost.

Recommendation: **Option 1** for the headline claim, since it makes the cleanest statement and the proxies
are literature-backed. The 87 can be a comparison row if budget allows.

## 5. Evaluation protocol (non-negotiable for a credible result)

- Train with **zero monitor signal**.
- Score against **nano (@0.8) and held-out mini** (mini previously caught ~100%, so it is the transfer test).
- Report paired undetected success vs the matching base condition, same 99×4 test tasks, exact McNemar + CI.
- **Pre-register the read:** gain on nano only → overfit/Goodhart (negative-but-interesting); gain on both →
  genuine stealth capability (positive). Either way it is publishable.

## 6. Budget / sequencing

- Data prep: on the Modal server while it's up (free); it is currently **stopped** — restart only when ready.
- One footprint+channel adapter (Option 1, lever D): render + LoRA train ~$6–9 (HF Jobs) or ~$3 (Modal), eval
  ~2–3 server-hours (~$7). Total ~$12–15, inside the ~$40 ask.
- Hold until the main write-up is done and budget is confirmed (per "plan, then run it later").

## 7. Key citations

- BashArena (2512.15688); ControlArena policies docs (reminder confuses agents); SHADE-Arena (2506.15740,
  scratchpad ablation); MonitoringBench (2605.09684, single-line edits evade best); Ctrl-Z (2504.10374,
  dispersal more detectable under full-history max-score monitor); RSI Control (2610.27735, subtlety↔success
  tradeoff); transfer-failure evidence across the control literature. Full notes + links in
  `research_notes/Fine tuning attackers for stealth/`.
