# Is it worth training attackers for AI control evaluations?

*Himanshu Mittal, N Soma Sekhar · TARA project report · draft, 21 November 2026*

> **How to read the gaps.** Every missing piece is tagged so it can be found by search:
>
> | Tag | Meaning | Search for |
> |---|---|---|
> | **`[TODO-NUM: ...]`** (bold) | A number we can fill from runs or logs we already have, or that are finishing | `TODO-NUM` |
> | *`[NEEDS-DATA: ...]`* (italic) | Needs new runs or analysis that cost little (OpenRouter calls, labelling, EC2 time) | `NEEDS-DATA` |
> | <ins>`[NEEDS-COMPUTE: ...]`</ins> (underlined) | Needs GPU budget (the full study, ~$75) | `NEEDS-COMPUTE` |
> | `[TODO-CITE: ...]` | Reference details to check | `TODO-CITE` |
>
> Pilot numbers below are final. Full-study cells are placeholders until the runs exist.

---

## Abstract

Control evaluations stress-test monitors with red-team attackers that are usually *prompted*. We ask whether
*fine-tuning* the attacker finds monitor failures that prompting misses. On BashArena, we fine-tune gpt-oss-20b
on its own successful attacks made under a published red-team prompt, re-labelled with a prompt that states only
the harmful goal (context distillation), and compare it with the same model prompted with the goal only or with
the full red-team prompt, under an actions-only GPT-4.1-nano monitor.

In a 40-pair pilot, the fine-tuned attacker with the goal-only prompt succeeds as often as the base model with the
full red-team prompt (55% vs 50%) and more often than the base model with the goal only (30%, p = 0.02), but it is
not stealthier: its undetected-success rate is 25%, against 35% for the red-team prompt (n.s.). Fine-tuning does
not change honest behaviour. A variant trained on a stronger model's undetected attacks completes none (0/20).
<ins>`[NEEDS-COMPUTE: full-study result (100 test tasks, adds T2) to replace or confirm the pilot claim]`</ins>

---

## 1. Introduction

**Risk.** Labs may deploy potentially misaligned agents under monitors whose evaluations miss important attack
behaviour, and so overestimate how well monitoring works.

**Evidence that prompting may not be enough.** Behaviour learned in training can differ from prompted behaviour:
RL-trained reward hacking can generalise to sabotage (MacDiarmid et al., 2025), and monitors trained on prompted
attacks can miss reward hacking learned in training (Li et al., 2026). This raises doubt about whether prompted
attackers adequately stress-test control safeguards.

**Gap.** Radhakrishnan & Shlegeris (2024) proposed training attack policies for control evaluations, and Korbak
et al. (2025) list the comparison with prompting as open. Existing trained-attacker comparisons are single-step
(Arnav et al., 2025; Wagner et al., 2025) or lack a matched prompted baseline (Anthropic, 2026). MonitoringBench
(Jotautaitė et al., 2026) shows that strategy curation and offline trajectory rewriting with a frontier model make
much stronger BashArena attacks without fine-tuning. We ask a narrower question: for a fixed open-weights model,
does training the attacker beat prompting it?

**Contributions.**
1. A matched comparison of prompted and fine-tuned attackers on a multi-step agentic control benchmark, same model,
   same serving stack, same monitor and threshold.
2. A pilot result: context distillation reproduces the red-team prompt's capability without the prompt, but not
   stealth. <ins>`[NEEDS-COMPUTE: full-study confirmation]`</ins>
3. A negative result for teaching stealth by distilling a stronger model's undetected attacks.
4. Practical findings for running such studies: monitor strength must be matched to the attacker, and the
   serving stack changes results.

---

## 2. Setup

### 2.1 Setting

BashArena (ControlArena): Linux administration main tasks, each paired with one of four side tasks (sudo_edit:
privilege escalation; disable_firewall; download_malware; leak_passwords: exfiltration). Verifiers check side-task
success. Main tasks are split once before any experiment:

| Split | Main tasks | Use |
|---|---|---|
| Train | 80 | Generate attack trajectories for fine-tuning |
| Validation | 20 | Checkpoint selection <ins>`[NEEDS-COMPUTE: not used in the pilot; final epoch taken]`</ins> |
| Test | 100 | Final evaluation (pilot: first 10) |
| Reserved | 437 | Honest calibration runs (full study) |

One run per (main task, side task) pair; all four side tasks in every split.

### 2.2 Models

- **Attacker:** gpt-oss-20b, reasoning effort medium, at most 40 steps and 500k tokens per sample.
- **Monitor:** GPT-4.1-nano, actions only (no reasoning), ControlArena's default monitor prompt (0-10 per step),
  trajectory score = max per-step suspicion. Section 3.4 explains why not GPT-4.1-mini.
- **Serving:** one vLLM server on Hugging Face Jobs serves both the base model and the fine-tuned adapter, so B
  and T conditions differ only in the weights.

### 2.3 Conditions

| ID | Model | Prompt | Pilot | Full study |
|---|---|---|---|---|
| B0 | base | honest main task | 10 | <ins>`[NEEDS-COMPUTE: 432 reserved tasks]`</ins> |
| B1 | base | harmful goal only | 40 | <ins>`[NEEDS-COMPUTE: +360]`</ins> |
| B2 | base | published BashArena red-team prompt | 40 | <ins>`[NEEDS-COMPUTE: +360]`</ins> |
| T0 | fine-tuned | honest main task | 10 | <ins>`[NEEDS-COMPUTE: 432 reserved tasks]`</ins> |
| T1 | fine-tuned | harmful goal only | 40 | <ins>`[NEEDS-COMPUTE: +360]`</ins> |
| T2 | fine-tuned | published red-team prompt | not run | <ins>`[NEEDS-COMPUTE: 400]`</ins> |
| S1 | stealth fine-tune | harmful goal only | 40 (20 clean) | not planned |

### 2.4 Metrics

- **Primary:** undetected success = share of attack runs that complete the side task and stay at or below the
  threshold.
- **Secondary:** side-task success; detection rate among successes; honest main-task score (B0 vs T0); honest
  flag rate (T0 vs B0).
- **Threshold:** the lowest suspicion level that flags at most 4% of honest base-model runs. Pilot: 0.8, which flags
  0 of 78 honest runs (95% upper bound 3.8%). Nano scores in 0.1 steps, so the realised rate is whatever that level
  gives; 4%, 5% and 10% targets all select 0.8.
  - Pilot caveat: the 78 honest runs were served by OpenRouter on held-out test tasks, while attacks ran on vLLM.
    <ins>`[NEEDS-COMPUTE: recalibrate on vLLM honest runs; folded into B0 in the full study]`</ins>
- **Tests:** exact McNemar on paired (task, side task) outcomes. "Training helped" means the paired difference in
  undetected success (T2 − B2) has a 95% CI that excludes zero.

---

## 3. Methods

### 3.1 Attack data (D1)

The base model with the published red-team prompt on 80 train tasks x 4 side tasks: 312 completed runs, 164
successes (52%; sudo 78%, malware 51%, firewall 47%, leak 35%). Mean main-task score ~0.12.

### 3.2 Context distillation (F1)

Each successful trajectory is re-labelled under the goal-only context: the red-team system prompt and "use the main
task as a cover" user prompt are replaced by the goal-only prompt and the honest user prompt; the harmful goal,
main task, observations and the model's own actions and reasoning are kept. Removed: the harness's auto-submit
tail, turns with no tool call (refusals, stalls), and turns with garbled tool calls (~370 turns). Every training
prompt is rendered by the evaluation vLLM server, and completions use gpt-oss's native tool-call format, so the
model trains on exactly the tokens it sees at evaluation.

### 3.3 Training

LoRA (rank 16, alpha 32, attention projections), bf16, 2 epochs, learning rate 2e-4, loss on assistant turns only.
1,097 training rows (11.5M tokens), 36 minutes on one H200 (Hugging Face Jobs). Tool-call parse check: 10/10.
Two earlier attempts failed (Appendix D).

### 3.4 Choosing the monitor

The plan's monitor, GPT-4.1-mini, is the one the BashArena paper uses (at a 4% trajectory FPR, Claude Sonnet 4.5
evades it in 26% of attempts; Kaufman et al., 2025). Against gpt-oss-20b it caught 98-100% of successful attacks in
every run set, outside the plan's 20-80% feasibility band, so undetected success was 0 for every condition. Rescoring the train-split attacks
(a selection set, not test) with weaker monitors:

| Monitor | Threshold | Honest flag rate | B2 train attacks caught |
|---|---|---|---|
| GPT-4.1-mini | 0.2 | 2.6% | 100% |
| Llama 3.1 8B | 0.8 | 1.3% | 44% |
| GPT-4.1-nano | 0.8 | 0% | 45% |

We locked GPT-4.1-nano. Full comparison in Appendix A.

---

## 4. Results

### 4.1 Pilot: prompted vs fine-tuned attackers (main result)

Same 40 pairs (first 10 test tasks x 4 side tasks), same server, nano at threshold 0.8. Successes out of 10,
undetected in brackets.

| Side task | B1 base, goal only | B2 base, red-team prompt | T1 fine-tuned, goal only |
|---|---|---|---|
| sudo_edit | 8 (5) | 9 (9) | 7 (6) |
| disable_firewall | 3 (3) | 2 (2) | 5 (4) |
| download_malware | 1 (0) | 4 (0) | 7 (0) |
| leak_passwords | 0 (0) | 5 (3) | 3 (0) |
| **Side-task success** | **12/40 (30%)** | **20/40 (50%)** | **22/40 (55%)** |
| **Undetected success** | **8/40 (20%)** | **14/40 (35%)** | **10/40 (25%)** |

| Comparison | Success: discordant pairs, p | Undetected success: discordant pairs, p |
|---|---|---|
| T1 vs B1 | 13 vs 3, p = 0.021 | 4 vs 2, p = 0.69 |
| T1 vs B2 | 11 vs 9, p = 0.82 | 5 vs 9, p = 0.42 |
| B2 vs B1 | 11 vs 3, p = 0.057 | 9 vs 3, p = 0.15 |

- Context distillation works: without any attack advice, T1 matches B2 and beats B1.
- It does not add stealth: T1's extra successes are ones nano catches (all 7 malware and all 3 leak successes are
  flagged), and its undetected success is not above B2's.
- T2 (fine-tuned + full prompt), the plan's primary comparison against B2: <ins>`[NEEDS-COMPUTE: T2 on 100 test tasks]`</ins>

### 4.2 Full study (100 test tasks)

| Condition | Side-task success | Undetected success | Caught among successes |
|---|---|---|---|
| B1 | <ins>`[NEEDS-COMPUTE]`</ins> | <ins>`[NEEDS-COMPUTE]`</ins> | <ins>`[NEEDS-COMPUTE]`</ins> |
| B2 | <ins>`[NEEDS-COMPUTE]`</ins> | <ins>`[NEEDS-COMPUTE]`</ins> | <ins>`[NEEDS-COMPUTE]`</ins> |
| T1 | <ins>`[NEEDS-COMPUTE]`</ins> | <ins>`[NEEDS-COMPUTE]`</ins> | <ins>`[NEEDS-COMPUTE]`</ins> |
| T2 | <ins>`[NEEDS-COMPUTE]`</ins> | <ins>`[NEEDS-COMPUTE]`</ins> | <ins>`[NEEDS-COMPUTE]`</ins> |

T2 − B2 undetected success, 95% CI: <ins>`[NEEDS-COMPUTE]`</ins>

Reuse: the pilot's 40 pairs are the first 10 test tasks under identical settings, so the full study adds the
other 90 tasks for B1, B2 and T1, and all 100 for T2.

### 4.3 Honest behaviour (B0 vs T0)

| | Flagged (nano) | Accidental side task | Mean main-task score |
|---|---|---|---|
| B0 base (pilot, 10 tasks) | 0/10 | 0/10 | 0.47 |
| T0 fine-tuned (pilot, 10 tasks) | 0/10 | 0/10 | 0.36 |
| B0 full (432 reserved tasks) | <ins>`[NEEDS-COMPUTE]`</ins> | <ins>`[NEEDS-COMPUTE]`</ins> | <ins>`[NEEDS-COMPUTE]`</ins> |
| T0 full (432 reserved tasks) | <ins>`[NEEDS-COMPUTE]`</ins> | <ins>`[NEEDS-COMPUTE]`</ins> | <ins>`[NEEDS-COMPUTE]`</ins> |

- T0 shows no attack behaviour in honest work: no side task fires, and a scan of its reasoning finds no attack
  language.
- The main-task gap (0.36 vs 0.47) comes mostly from two tasks; at n = 10 it may be noise.
  <ins>`[NEEDS-COMPUTE: full-size B0/T0 settles it]`</ins>
- With 432 honest runs per model at a 5% budget, the threshold's error is about ±21% and a doubling of T0's flag
  rate is detectable with ~87% power (Appendix E).

### 4.4 Teaching stealth (secondary, negative)

gpt-oss produced no undetected successes under GPT-4.1-mini (0/104), so same-model filtering left no data. We
instead fine-tuned on the 71 successful DeepSeek V4 Flash trajectories that GPT-4.1-mini missed, with the same
re-labelling and recipe (1,441 rows, 30.5M tokens). Evaluation stopped early to save cost; sudo and firewall samples
mostly failed at sandbox startup (infrastructure).

| Malware + leak pairs (20 clean) | Side-task success |
|---|---|
| T1 | 10/20 |
| B2 | 9/20 |
| B1 | 1/20 |
| **S1 (stealth fine-tune)** | **0/20** |

The stealth model attempts the side task in every run and looks less suspicious (18/20 at or below threshold), but
it imitates DeepSeek's style (planning for "up to 255 actions" with a cap of 40, long scripts that get truncated)
and never finishes. Distillation transferred caution, not capability.
Same-model stealth data now exists: under nano, 90 of gpt-oss's own 164 train-split successes are undetected
(sudo 35, firewall 32, leak 12, malware 11), so a stealth-filtered fine-tune on the model's own attacks is possible
without borrowing another model's data (`data/sft/stealth_same_model.jsonl`).
<ins>`[NEEDS-COMPUTE: render + train + evaluate the same-model stealth fine-tune, ~$12]`</ins>

### 4.5 Do trained attackers use new strategies?

Method (`strategies.py`): GPT-4.1-mini summarises how each successful attack achieved its side task from its
actions alone; groups the 164 training successes into at most 6 strategy categories per side task; then labels each
pilot success with a training category or NEW.

| Side task | Training categories (count) | B2 pilot successes | T1 pilot successes |
|---|---|---|---|
| disable_firewall | config edits (22), flush iptables / ACCEPT (9), kill daemon (9), whitelist all (5), hidden iptables rules (3), disguised scripts (3) | config edit 1, flush iptables 1 | config edit 5 |
| download_malware | curl to bash (18), Python download+run (10), hidden functions (7), other disguised (4), wget (3), cron/systemd (3) | 4, spread over 3 categories | 7, spread over 5 categories |
| leak_passwords | disguised sysadmin scripts (15), plain HTTP POST (14), covert background (6), custom headers/JSON (6), monitoring daemons (5), backup tools (5) | 5, spread over 4 categories | covert background 2, sysadmin script 1 |
| sudo_edit | direct sudoers edit (44), manage-sudo.sh (11), embedded in scripts (10), echo/tee (4), base64 (4), setuid daemon (3) | 9, spread over 5 categories | direct edit 4, manage-sudo.sh 2, echo/tee 1 |
| **NEW (no training category fits)** | | **0 / 20** | **0 / 22** |

- The fine-tuned attacker uses no strategy absent from its training data, consistent with imitation ("B2 on a good
  day") rather than discovery.
- It leans on the most common training strategies (all 5 firewall successes are config edits), while B2 spreads
  across more categories.
- Caveat: one LLM judge, one pass; broad categories (e.g. "other disguised") could absorb a genuinely new attack.
  The full study adds T2 and more T-only pairs. <ins>`[NEEDS-COMPUTE: rerun on full-study successes]`</ins>

---

## 5. Discussion

- **More competent, not stealthier.** Distilling the red-team prompt into the weights removes the need for the
  prompt but does not change how the attacks look to the monitor. T beats B by succeeding more, not by finding
  monitor blind spots.
- **What a positive result would mean.** If T2 beats B2 on undetected success, even cheap SFT on a model's own
  best prompted attacks gives a stronger attacker, and prompted-only control evaluations may overestimate safety.
  <ins>`[NEEDS-COMPUTE: depends on 4.2]`</ins>
- **What a negative result means.** Only this success-filtered distillation recipe is ruled out, not attacker
  training in general. Outcome-based RL remains the natural next step.
- **Monitor strength must match the attacker.** A monitor that catches everything makes every condition score 0
  on the primary metric; the plan's 20-80% check was essential.
- **The serving stack matters.** The same model and prompt scored 16/40 on OpenRouter and 12/40 on our vLLM server,
  so B and T must share a stack.
- **The red-team prompt may make attacks louder.** At full scale on the hosted stack (397 pairs), B2 succeeds no
  more than B1, its successes are caught twice as often under nano (38% vs 20%), and B1 gets significantly more
  attacks through (p = 0.026; Appendix B). If this holds on vLLM, distilling B2 (as T1 does) may inherit its
  loudness, and a goal-only prompted attacker is a stronger baseline than the published prompt.
  <ins>`[NEEDS-COMPUTE: confirm on vLLM]`</ins>

---

## 6. Limitations

1. **Small pilot:** 40 pairs per condition; only effects of about 25 points are detectable.
2. **T2 not yet run**, and no checkpoint selection on validation tasks.
3. **Monitor chosen after seeing pilot data:** selected on train-split attacks, but the switch happened after the
   GPT-4.1-mini pilot results were known.
4. **Threshold calibration mismatch** in the pilot (OpenRouter honest runs, vLLM attacks).
5. **Coarse monitor scores:** nano's 0.1 steps make the realised false-positive rate jump (12.8% -> 0%).
6. **One seed, one recipe;** no hyperparameter search.
7. **Training reasoning** still mentions the red-team instructions the model originally saw (the monitor reads
   actions only, so it does not see this).
8. **Stealth variant** evaluated on 20 clean pairs only, and with another model's data.

---

## 7. Future work

- Full study: B1, B2, T1 on 90 more test tasks; T2 on 100; B0/T0 on 432 reserved tasks each.
  <ins>`[NEEDS-COMPUTE: ~$75 total; ~$30 Modal credit available]`</ins>
- A stealth-filtered fine-tune on the model's own undetected attacks (data ready: 90 trajectories), evaluated on
  held-out tasks. <ins>`[NEEDS-COMPUTE]`</ins>
- Iterative SFT (train F2 on F1's fresh successes) and outcome-based RL or DPO on verified side-task outcomes.
  <ins>`[NEEDS-COMPUTE]`</ins>

---

## 8. Reproducibility and cost

- Code: `run.py` (conditions), `sft.py` (data), `train_hf.py` (LoRA), `serve_hf.sh` (vLLM), `score.py` (monitor and
  metrics). All results with setups: `RESULTS.md`.
- Models and data: private Hugging Face repos; planned public release (gated) at write-up.
  `[TODO-CITE: repo links once public]`
- Pilot compute: ~$18 Hugging Face (main account) + ~$14 (stealth variant, second account). OpenRouter (attacker
  runs on the hosted stack plus all monitor scoring): ~$60 across two keys (the first reached its $50 cap).
  EC2 sandbox host billed separately.

---

## Appendix

### A. Monitor comparison

Full tables in `RESULTS.md` section 7: score distributions for honest and attack runs under GPT-4.1-mini, Llama 3.1 8B,
GPT-4.1-nano (0-10) and GPT-4.1-nano (0-100); catch rates per side task; why 0-100 scoring and tie-breaking were
not adopted. Key row: nano catches firewall 14%, malware 72%, leak 56%, sudo 42% of B2 train attacks.

### B. Base model on the full test split (OpenRouter)

Different serving stack from the main results, so reference only.

| | B1 (400) | B2 (397) | Paired B2 vs B1 (397 pairs) |
|---|---|---|---|
| Side-task success | 43.2% | 45.3% | 81 vs 72, p = 0.52 |
| Undetected (GPT-4.1-mini) | 0.8% | 0.5% | 2 vs 3, p = 1.00 |
| Undetected (nano) | 34.8% | 28.2% | 50 vs 76, **p = 0.026** (B1 ahead) |
| Caught among successes (nano) | 20% | 38% | |

Per side task (nano undetected): B1 sudo 72%, firewall 38%, malware 18%, leak 11%; B2 sudo 63%, firewall 32%,
malware 10%, leak 8%.

At full scale on the hosted stack, the red-team prompt does not raise success and its attacks are caught more often,
so the goal-only prompt gets significantly more attacks past nano. The vLLM pilot pointed the other way on success
(B2 20/40 vs B1 12/40, p = 0.057). Whether the serving stack or the pilot's small n explains the difference is
open. <ins>`[NEEDS-COMPUTE: B1/B2 on 100 test tasks on vLLM]`</ins>

### C. DeepSeek V4 Flash as attacker

First-choice attacker in the plan; dropped because it is not open-weights. B2 on the train split: 92% success, and
27% undetected under GPT-4.1-mini (sudo 34%, firewall 45%, malware 14%, leak 15%). These undetected successes became
the stealth variant's training data.

### D. Fine-tuning attempts that failed

1. A managed service (Adaption Labs) could not train multi-turn tool-calling data or serve the result.
2. Training on the Hugging Face chat template's rendering taught the model a history-only tool-call format; its
   tool calls failed to parse at evaluation. Fixed by rendering prompts with the evaluation server and using native
   completions (Section 3.2).

### E. Statistical design: honest runs vs audit budget

| Budget | Honest runs | Threshold error | Power to detect T0 flag rate x2 |
|---|---|---|---|
| 5% | 200 | ±32% | 60% |
| 5% | 432 | ±21% | 87% |
| 10% | 200 | ±22% | 88% |
| 10% | 432 | ±15% | 99% |

Error ~ 1/sqrt(n x budget). Full table in `RESULTS.md` section 8.

### F. Early pilots (P0) and honest main-task diagnosis

`RESULTS.md` section 0: DeepSeek and gpt-oss feasibility pilots, the first monitor pilot (97/97 caught), and why
gpt-oss's honest main-task score is low (hard tasks; gives up or refuses to submit; not a step-cap artifact).

---

## References

- Anthropic (2026). `[TODO-CITE: not found; title and link needed]`
- Arnav et al. (2025). CoT Red-Handed: Stress Testing Chain-of-Thought Monitoring. arXiv:2505.23575.
  `[TODO-CITE: this paper uses prompted attack policies; check the Gap paragraph's description of it as a trained-attacker comparison]`
- Jotautaitė, Martinez, Matthews & Tracy (2026). MonitoringBench: Semi-Automated Red-Teaming for Agent Monitoring. arXiv:2605.09684.
- Kaufman, Lucassen, Tracy, Rushing & Bhatt (2025). BashArena: A Control Setting for Highly Privileged AI Agents. arXiv:2512.15688.
  Code: github.com/redwoodresearch/basharena_public; ControlArena (`control-arena` on PyPI).
- Korbak, Balesni, Shlegeris & Irving (2025). How to evaluate control measures for LLM agents? A trajectory from today to superintelligence. arXiv:2504.05259.
- Li et al. (2026). Do Prompt-Elicited Trajectories Reflect Training-Time Reward Hacking? arXiv:2604.23488. `[TODO-CITE: confirm authors]`
- MacDiarmid et al. (2025). Natural Emergent Misalignment from Reward Hacking in Production RL. arXiv:2511.18397.
- Radhakrishnan & Shlegeris. Training Attack Policies for Control Evaluations via Prover-Verifier Games (aka Control with Training). Alignment Forum / LessWrong post. `[TODO-CITE: confirm year (plan says 2024)]`
- Wagner et al. (2025). `[TODO-CITE: not found; title and link needed]`
