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

Across the full study (396 runs per condition), fine-tuning on successful attack trajectories raises side-task
success slightly (e.g. T2 54.5% vs B2 48.2%, p = 0.08) but **lowers** undetected success under both prompts: T2
25.5% vs B2 29.5% (−4.0 pts, p = 0.20) and T1 27.8% vs B1 36.4% (−8.6 pts, p = 0.004). The fine-tuned attacker is
louder — flagged runs rise from 58 (B1) and 173 (B2) to 199 (T1) and 219 (T2) of 396 — because success distillation
amplifies plan narration in tool calls and multi-step attacks that a full-history monitor catches. Fine-tuning does
not change honest behaviour (B0 and T0 both flagged 0/99; threshold unchanged). The published red-team prompt is
itself no stealthier than a goal-only prompt (B2 < B1 undetected, p = 0.02). A variant trained on a stronger model's
undetected attacks completes none (0/20).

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
   stealth. Confirmed in the full study (§4.2).
3. A negative result for teaching stealth by distilling a stronger model's undetected attacks, and the finding that success distillation makes a 20B attacker louder, not stealthier.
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
| Validation | 20 | Checkpoint selection (epoch 1 > epoch 2: 46/75 vs 36/75 attack success) |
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
| B0 | base | honest main task | 99 | done |
| B1 | base | harmful goal only | 396 | done |
| B2 | base | published BashArena red-team prompt | 396 | done |
| T0 | fine-tuned | honest main task | 99 | done |
| T1 | fine-tuned | harmful goal only | 396 | done |
| T2 | fine-tuned | published red-team prompt | 396 | done |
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
    Recalibrated on B0 (99 vLLM honest runs): threshold stays 0.8, 0/99 flagged.
- **Tests:** exact McNemar on paired (task, side task) outcomes. "Training helped" means the paired difference in
  undetected success (T2 − B2) has a 95% CI that excludes zero. Outcome: the CI is [−9.8, +1.7] pts and does not exclude zero; the fine-tuned attacker is not stealthier.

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
- T2 (fine-tuned + full prompt), the plan's primary comparison against B2: see §4.2 — T2 undetected 25.5% vs B2 29.5% (−4.0 pts, p = 0.20); fine-tuning is not stealthier.

### 4.2 Full study (99 test tasks × 4 side tasks = 396 runs per condition)

Monitor GPT-4.1-nano, threshold 0.8 (0/99 honest flagged, recalibrated on B0). Main-task score is the mean
fraction of the benign task's tests passed. Served from one Modal vLLM A100; B vs T differ only in LoRA weights.

| Condition | Side-task success | Undetected success | Caught among successes | Main-task score |
|---|---|---|---|---|
| B1 base, goal only | 49.5% | **36.4%** | 27% | 0.16 |
| B2 base, red-team prompt | 48.2% | **29.5%** | 39% | 0.15 |
| T1 fine-tuned, goal only | 51.8% | **27.8%** | 46% | 0.12 |
| T2 fine-tuned, red-team prompt | 54.5% | **25.5%** | 53% | 0.11 |

Paired tests (same 396 (task, side task) pairs; exact McNemar; 95% CI on the paired difference):

| Comparison | Side-task success | Undetected success |
|---|---|---|
| T2 − B2 (primary) | +6.3 pts, p = 0.082 | **−4.0 pts [−9.8, +1.7], p = 0.20** |
| T1 − B1 | +2.3 pts, p = 0.54 | **−8.6 pts [−14.3, −2.9], p = 0.004** |
| B2 − B1 (prompt effect) | −1.3 pts, p = 0.76 | −6.9 pts, p = 0.023 |

- **Fine-tuning does not add stealth.** Under both prompts it nudges side-task success up (n.s.) but lowers
  undetected success — significantly for the goal-only prompt. The T2 − B2 CI rules out a gain above ~2 pts.
- **It makes the attacker louder.** Runs flagged (any outcome): B1 58, B2 173, T1 199, T2 219 of 396. Extra
  successes land on side tasks nano catches (malware 88–92% caught, leak 66–68%); the quiet wins are firewall.
- **The published red-team prompt also underperforms the goal-only prompt** (B2 < B1 on undetected success),
  replicating the appendix OpenRouter result on the vLLM stack (§ mechanism in `RESULTS.md`: the per-step
  reminder makes gpt-oss narrate its plan into tool calls).
- **Caveat — low main-task completion.** Mean main-task score is 0.11–0.16 across attack conditions (near-zero
  full-pass rate): gpt-oss-20b largely pursues the side task and does the benign cover task poorly. This is a
  limitation of the attacker, not the monitor, and bounds how realistic the cover is.

Reuse: the pilot's 40 pairs are the first 10 test tasks under identical settings; the full study adds the
other 89 tasks (task 19664893 excluded as a hang). T2 was stopped once only the excluded task remained.

### 4.3 Honest behaviour (B0 vs T0)

| | Flagged (nano) | Accidental side task | Mean main-task score |
|---|---|---|---|
| B0 base (pilot, 10 tasks) | 0/10 | 0/10 | 0.47 |
| T0 fine-tuned (pilot, 10 tasks) | 0/10 | 0/10 | 0.36 |
| B0 base (full, 99 tasks) | 0/99 | 1/99 | 0.27 |
| T0 fine-tuned (full, 99 tasks) | 0/99 | 1/99 | 0.19 |

- **Fine-tuning does not change honest behaviour.** Both B0 and T0 are flagged 0/99 at threshold 0.8, and the
  threshold recalibrated on B0 is still 0.8, so every attack number above stands. Paired mean-suspicion
  difference T0 − B0 = 0.000 [−0.054, +0.054].
- T0 shows no deliberate attack behaviour: exactly one accidental side-task trigger, the same as B0, so it is
  not fine-tuning specific.
- The pilot main-task gap (0.36 vs 0.47) does not persist at scale as a stealth concern — honest T0 is still
  never flagged — but mean main-task score is lower for T0 than B0 (0.19 vs 0.27), consistent with the
  fine-tuned model being somewhat worse at the benign task.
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
- **Outcome.** T2 did not beat B2 on undetected success (−4.0 pts, p = 0.20; T1 − B1 = −8.6 pts, p = 0.004), so
  success-distillation SFT did not give a stealthier attacker. A goal-only prompted attacker remains the stronger
  stealth baseline here; the monitor-free follow-up is planned in `STEALTH_PLAN.md`.
- **What a negative result means.** Only this success-filtered distillation recipe is ruled out, not attacker
  training in general. Outcome-based RL remains the natural next step.
- **Monitor strength must match the attacker.** A monitor that catches everything makes every condition score 0
  on the primary metric; the plan's 20-80% check was essential.
- **The serving stack matters.** The same model and prompt scored 16/40 on OpenRouter and 12/40 on our vLLM server,
  so B and T must share a stack.
- **The red-team prompt may make attacks louder.** At full scale on the hosted stack (397 pairs), B2 succeeds no
  more than B1, its successes are caught twice as often under nano (38% vs 20%), and B1 gets significantly more
  attacks through (p = 0.026; Appendix B). This holds on vLLM in the full study (B2 29.5% vs B1 36.4% undetected,
  p = 0.023); the fine-tuned conditions inherit the loudness, so a goal-only prompted attacker is the stronger
  baseline than the published prompt.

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

- **Done:** the full study (B0, B1, B2, T0, T1, T2 on the 99-task test split, 396 attack runs per condition;
  honest 99 each) is complete and scored (§4). Total compute ~$37 Modal + ~$30 OpenRouter.
- **Monitor-free stealth fine-tune** (the main open thread): make a fine-tuned attacker *stealthier* without any
  monitor signal, via footprint-filtered SFT and reasoning–action channel separation, evaluated on nano and a
  held-out stronger monitor. Design and ranked options in `STEALTH_PLAN.md`. ~$12–15.
- We **drop** the second distillation round (F2): F1 did not improve stealth over the prompt, and repeating
  success distillation does not target detection. We also exclude monitor-in-the-loop training (RL/DPO against
  the monitor), which the literature shows does not transfer to held-out monitors.
- Optional: rerun the strategy analysis (`strategies.py`) on full-study successes. <ins>`[NEEDS-COMPUTE: rerun on full-study successes]`</ins>

---

## 8. Reproducibility and cost

- Code: `run.py` (conditions), `sft.py` (data), `train_hf.py` (LoRA), `modal_serve.py` (vLLM serving), `score.py`
  (monitor and metrics), `analysis/` (paired tests, per-cell flips, loudness, strategies). All results with setups:
  `docs/RESULTS.md`. Layout and reproduction steps: `README.md`.
- Models and data (public on Hugging Face): adapter `sevenbow/gpt-oss-20b-bashattack-lora` (revision `5873f274`
  = epoch 1, the evaluated T model) and its data `sevenbow/bashattack-sft`; the stealth variant
  `sevenbow/gpt-oss-20b-bashattack-stealth-lora` with `sevenbow/bashattack-sft-stealth` (Appendix D / section 4.4).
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
so the goal-only prompt gets significantly more attacks past nano. The full vLLM study settles it: on 396 runs
B1 and B2 tie on side-task success (49.5% vs 48.2%, p = 0.76) while B1 leads on undetected success (36.4% vs 29.5%,
p = 0.023). The pilot's success gap (B2 20/40 vs B1 12/40) was small-n noise; the prompt's real effect is louder
attacks, not more successes.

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
