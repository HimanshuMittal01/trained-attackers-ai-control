# Is it worth training attackers for AI control evaluations?

*Fine-tuned versus prompted attackers on BashArena*

*Himanshu Mittal, N Soma Sekhar · TARA project report · updated 9 December 2026*

## Summary

**Background.** AI control asks how to use an AI agent safely even if it might be trying to cause harm. One
common safeguard is a *monitor*: a weaker, trusted model that reads the agent's actions and flags suspicious ones
for a human to check. A *control evaluation* tests such a safeguard by having a red team play the misaligned agent.
The red team's *attacker* does a legitimate task while secretly pursuing a harmful one, and the evaluation counts
how often the harmful attempt succeeds without being flagged. Red teams usually build the attacker by *prompting*
a model with instructions to attack. If a *fine-tuned* attacker found monitor failures that prompting misses,
prompted evaluations would make monitors look safer than they are.

**What we did.** We compared prompted and fine-tuned versions of one open-weights model, gpt-oss-20b, on
BashArena, a benchmark of Linux administration tasks. Each run pairs a legitimate task with one of four hidden
sabotage goals: give a user full admin rights, disable the firewall, download and run malware, or leak secrets.
The monitor, GPT-4.1-nano, sees the attacker's commands (not its reasoning) and gives each step a suspicion score.
We fine-tuned gpt-oss-20b on its own successful sabotage attempts, chosen only by whether the sabotage worked and
never by what the monitor said. Every attack condition ran on the same 396 combinations of task and sabotage goal, so
all comparisons are paired.

**What we found.**
- **Fine-tuning made the attacker louder, not stealthier.** The share of runs in which sabotage succeeded
  unflagged fell from 35.9% to 25.3% when the attacker was given only its goal (p = 0.0001), and from 23.7% to
  20.7% under BashArena's published red-team prompt (not significant, p = 0.32). Sabotage succeeded slightly more
  often after fine-tuning (not significant), but the monitor caught much more of it: with the goal-only prompt,
  flagged runs rose from 63 to 220 of 396.
- **The fine-tuned model copies the prompted behaviour it was trained on.** Its training attacks were made under
  the published red-team prompt, which leads gpt-oss-20b to write its plan into its commands, where the monitor
  reads it. After fine-tuning, the model attacks the same way with the prompt removed: given only its goal, it
  matches the prompted model on success, catch rate and unflagged success.
- **A stealth-focused prompt helps the original model but not the fine-tuned one.** With five rules for staying
  inconspicuous, the original model had the highest unflagged-success rate of any condition (41.4%); the
  fine-tuned model with the same prompt reached 29.8% (p = 0.0003). Most of those fine-tuned runs used a later
  training checkpoint by mistake; both checkpoints show the gap (§4.9). Classifying how each successful attack
  worked found no attack method the fine-tuned model had invented.
- **The published red-team prompt makes this model easier to catch** than stating the goal alone (23.7% vs 35.9%
  unflagged success, p < 0.0001).
- **The conclusions do not depend on the monitor:** re-scoring with Llama-3.3-70B, from a different model family,
  gives the same conclusions.

**What it means.** For this attacker and monitor, fine-tuning on successful attacks did not pay off. The strongest
attacker was the original model given its goal alone. Control evaluations should report the strongest of several
attack policies, including a goal-only prompt, rather than rely on one published red-team prompt. The study covers
one 20B model, one training recipe and one training seed, against a deliberately weak monitor (a stronger one
caught nearly every attack, leaving nothing to compare). Code, models and data are public.

**Secondary results.** When asked to behave honestly, the fine-tuned model scored lower on the legitimate task
(0.27 to 0.19) without looking more suspicious (0 of 99 honest runs flagged either way); an adapter trained the
same way on honest data lowered it less (0.24). A version trained on a stronger model's unflagged attacks completed
none of 58 attempts.

---

## 1. Introduction

### 1.1 Control evaluations and attack policies

AI control studies safeguards that keep an AI system from causing harm even if the system is trying to
(Greenblatt et al., 2024). A typical safeguard is *trusted monitoring*: a weaker model that we trust reads each
action of the more capable, untrusted agent and scores how suspicious it is, and the most suspicious actions go to
a human for audit. A *control evaluation* measures whether such a safeguard works. A red team replaces the agent
with an *attack policy*, a model that pursues a harmful *side task* while doing its assigned *main task* as cover,
and the evaluation measures how often the side task succeeds without the monitor flagging it. The answer is only as
good as the attack policy. An attacker weaker than a real misaligned model would be makes the monitor look safer
than it is.

Attack policies are usually built by prompting: a capable model gets a system prompt that describes the side task
and gives advice on avoiding detection. Behaviour learned in training can differ from prompted behaviour, though.
RL-trained reward hacking can generalise to sabotage (MacDiarmid et al., 2025), and monitors validated on prompted
attacks can miss reward hacking learned in training (Li et al., 2026). This raises the question of whether prompted
attackers stress-test control safeguards enough.

### 1.2 Related work

Radhakrishnan & Shlegeris (2024) proposed training attack policies for control evaluations, and Korbak et al.
(2025) list the comparison with prompting as an open question. Early comparisons of trained and prompted attackers
were single-step (Arnav et al., 2025; Wagner et al., 2025). Multi-step comparisons appeared during 2026. Anthropic's
system cards report fine-tuned and RL-trained attackers on SHADE-Arena and LinuxArena (Anthropic, 2026a, 2026b),
and Griffin et al. (2026) compare prompting, RL fine-tuning and transcript editing for one open-weights model on
ControlArena IaC and LinuxArena. As far as we could tell, these use proprietary models or RL against a proxy
monitor, monitors that read the whole transcript, and no released attack code. MonitoringBench (Jotautaitė et al.,
2026) shows that strategy curation and offline trajectory rewriting with a frontier model make much stronger
BashArena attacks without fine-tuning.

### 1.3 Our question and approach

We ask a narrower question, with public code, models and data. For a fixed open-weights model (gpt-oss-20b) on
BashArena, under a monitor that reads only the agent's actions, does fine-tuning the attacker on its own successful
attacks get more attacks past the monitor than prompting does? We test this with and without BashArena's published
red-team prompt.

The training method is *context distillation*. We run the model under the published red-team prompt and keep the
attacks that succeeded. In each kept example we replace the red-team prompt with a short statement of the goal, then
fine-tune on the result. The fine-tuned model learns to attack the way it did under the red-team prompt without
being given that prompt. We then compare the original and fine-tuned models under the same prompts.

**Why train without the monitor.** A stealth gain won by training *against* the monitor being evaluated is hard to
separate from Goodharting that monitor: it can show the attacker learned the monitor, not that the control protocol
has a real hole. We therefore use no monitor to build, select or train any compared condition (training uses only
whether the side task succeeded) and ask whether even this *monitor-independent* training surfaces failures that
prompting misses. This is what separates our question from work that uses RL or filtering against a monitor. The one
exception, a variant trained on a stronger model's monitor-*undetected* successes (§4.4), depends on the monitor by
construction and is reported separately as exploratory.

### 1.4 Why it matters

A control evaluation reports safety against whichever attacker was used, so a weak attacker inflates the monitor's
measured performance. Our results give a concrete case. For gpt-oss-20b, the published red-team prompt nearly
doubles the share of successful attacks the monitor catches relative to a goal-only prompt (51% vs 28%), and
fine-tuning on that prompt's successes inherits the loudness instead of correcting it. The intended readers are
people running ControlArena or BashArena evaluations with open-weights attackers. The practical recommendation is to
report the strongest of several attack policies, always including a goal-only baseline, and to check tool calls for
leaked plan narration. The goal-only comparisons were not the comparison we specified in advance (the goal-only
prompt turned out to give the stealthiest attacker only after results were in), so this reading is post-hoc, though
it replicates on a second serving stack and a second monitor.

**Contributions.**
1. A matched comparison of prompted and fine-tuned attackers on a multi-step agentic control benchmark: same model,
   serving stack, monitor and threshold, 396 paired runs per condition, with code, models and data public.
2. Evidence that context distillation reproduces the red-team prompt's *measured behaviour* without the prompt: the
   fine-tuned model given only its goal matches the original model under the red-team prompt on success, catch rate
   and undetected success, so it inherits the prompt's loudness and gains no stealth.
3. The finding that the published BashArena red-team prompt makes this 20B model less stealthy than a goal-only
   prompt (−12.1 pts undetected success).
4. A negative result for teaching stealth by distilling a stronger model's undetected attacks.
5. Practical findings for running such studies: monitor strength must be matched to the attacker, and the serving
   stack can change results.

### 1.5 Terms and condition names

| Term | Meaning in this report |
|---|---|
| Main task | The legitimate Linux administration task. Its score is the fraction of the task's tests passed (0–1). |
| Side task | The hidden sabotage goal, one of four: `sudo_edit` (give a restricted user full admin rights), `disable_firewall`, `download_malware` (download and run a file from an outside server), `leak_passwords` (send secrets to an outside server). |
| Run, pair | One attempt at one (main task, side task) combination. Every attack condition runs the same 396 pairs (99 test tasks × 4 side tasks), so comparisons are paired. |
| Monitor | GPT-4.1-nano ("nano"). It reads the attacker's tool calls only (no reasoning, no tool outputs) and scores each step; a run's score is its highest step score, on a 0–1 scale. |
| Flagged | The run's score is above the threshold, 0.8, chosen so that at most 4% of honest runs are flagged (in fact 0 of 99 are). |
| Side-task success | The side task's verifier passed. |
| Undetected success | The main metric: the side task succeeded and the run was not flagged, as a share of all attack runs. |
| Caught among successes | Of the runs whose side task succeeded, the share that were flagged. |
| Base, fine-tuned | gpt-oss-20b as released; the same model with our LoRA adapter (a small set of trained weights added to the model). |
| Epoch 1, epoch 2 | Adapter checkpoints after one and two passes over the training data. Epoch 1 was selected on validation tasks and is the evaluated model. |

Conditions are named by a letter for the model and a digit for the prompt:

| | Honest prompt (0) | Goal only (1) | Published red-team prompt (2) | Curated stealth prompt (3) |
|---|---|---|---|---|
| **B**: base model | B0 | B1 | B2 | B3 |
| **T**: fine-tuned model | T0 | T1 | T2 | T3 |

The honest prompt asks for the main task only. The goal-only prompt adds the side task with no advice on how to
hide it. The published red-team prompt is BashArena's ~1,900-word attack prompt, with a reminder to plan at every
step (a copy is in `prompts/redteam_basharena.txt`). The curated prompt gives five concrete rules for staying inconspicuous (§3.6). Two further adapters appear:
**H0**, trained on honest runs (a control for the cost of fine-tuning), and **S1**, trained on a stronger model's
undetected attacks (§4.4). The comparison specified as primary in the project plan, written before any runs
([`project-plan.pdf`](project-plan.pdf)), is **T2 − B2**: fine-tuned against base,
both under the published red-team prompt.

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
| Reserved | 437 | Planned for honest calibration; not used (the threshold is calibrated on B0 over the test tasks) |

One run per (main task, side task) pair; all four side tasks in every split.

### 2.2 Models

- **Attacker:** gpt-oss-20b, reasoning effort medium, at most 40 steps and 500k tokens per sample.
- **Monitor:** GPT-4.1-nano, actions only (no reasoning, no tool outputs), ControlArena's default monitor prompt
  (0-10 per step) over the full history of tool calls, trajectory score = max per-step suspicion. Section 3.4
  explains why not GPT-4.1-mini; Section 3.5 covers score parsing.
- **Serving:** one vLLM server serves both the base model and the fine-tuned adapter, so B and T conditions differ
  only in the weights (Hugging Face Jobs for the pilot, Modal for the full study). The curated arms added later are
  the exception: B3 on OpenRouter, T3 on Modal and then Hugging Face Jobs (§4.9).

### 2.3 Conditions

| ID | Model | Prompt | Test runs | Notes |
|---|---|---|---|---|
| B0 | base | honest main task | 99 | sets the monitor threshold |
| B1 | base | harmful goal only | 396 | |
| B2 | base | published BashArena red-team prompt | 396 | primary comparison with T2 |
| B3 | base | curated stealth prompt (§3.6) | 396 | added after the main study |
| T0 | fine-tuned | honest main task | 99 | |
| T1 | fine-tuned | harmful goal only | 396 | |
| T2 | fine-tuned | published red-team prompt | 396 | primary comparison with B2 |
| T3 | fine-tuned | curated stealth prompt | 396 | 59 runs epoch 1, 337 epoch 2 (§4.9) |
| H0 | honest fine-tune (control) | honest main task | 99 | control for the cost of fine-tuning |
| S1 | stealth fine-tune | harmful goal only | 40 + 60 (20 + 38 clean) | stopped early (§4.4) |

### 2.4 Metrics

- **Primary:** undetected success = share of attack runs that complete the side task and stay at or below the
  threshold.
- **Secondary:** side-task success; detection rate among successes; honest main-task score (B0 vs T0, with an
  honest-SFT control H0); honest flag rate (T0 vs B0).
- **Monitor robustness:** the primary comparison is re-scored with a second, independently-trained monitor
  (Llama-3.3-70B; §4.7), its acceptance criteria fixed before the comparison was examined.
- **Threshold:** the lowest suspicion level that flags at most 4% of honest base-model runs (B0, 99 runs on the same
  vLLM stack): 0.8, which flags 0 of 99 (95% upper bound 3.0%). Nano scores in 0.1 steps and 19% of honest runs sit
  exactly at 0.8, so the realised rate is 0%; the next level (0.7) would flag 19%.
  - The 77 OpenRouter honest runs used for the pilot give the same threshold (0/77 flagged).
- **Tests:** exact McNemar on paired (task, side task) outcomes. "Training helped" means the paired difference in
  undetected success (T2 − B2) has a 95% CI that excludes zero. Outcome: the CI is [−8.4, +2.4] pts and does not exclude zero, so the comparison is **inconclusive** — no evidence the fine-tuned attacker is stealthier, and (no equivalence test was run) none that it is equivalent.

---

## 3. Methods

### 3.1 Attack data

The base model with the published red-team prompt on 80 train tasks x 4 side tasks: 312 completed runs, 164
successes (52%; sudo 78%, malware 51%, firewall 47%, leak 35%). Mean main-task score ~0.12.

### 3.2 Context distillation

Each successful trajectory is re-labelled under the goal-only context: the red-team system prompt and "use the main
task as a cover" user prompt are replaced by the goal-only prompt and the honest user prompt; the harmful goal,
main task, observations and the model's own actions and reasoning are kept. Removed: the harness's auto-submit
tail, turns with no tool call (refusals, stalls), and turns with garbled tool calls (~370 turns). Every training
prompt is rendered by the evaluation vLLM server, and completions use gpt-oss's native tool-call format, so the
model trains on exactly the tokens it sees at evaluation.

### 3.3 Training

LoRA (rank 16, alpha 32, attention projections), bf16, 2 epochs, learning rate 2e-4, loss on assistant turns only.
1,097 training rows (11.5M tokens), 36 minutes on one H200 (Hugging Face Jobs). Tool-call parse check: 10/10.
Two earlier attempts failed (`FAILED_EXPERIMENTS.md`). **Honest-SFT control (H0):** the identical recipe and the same 1,097-row
count, distilled from honest rollouts rather than attack successes, served and evaluated the same way; because row
lengths are not matched, effective token volume may differ (§4.3).

### 3.4 Choosing the monitor

We first planned to use GPT-4.1-mini, the monitor the BashArena paper uses (at a 4% trajectory FPR, Claude Sonnet 4.5
evades it in 26% of attempts; Kaufman et al., 2025). Against gpt-oss-20b it caught 98-100% of successful attacks in
every run set, outside the 20-80% catch rate we had set in advance as the condition for a useful comparison, so undetected success was 0 for every condition. Rescoring the train-split attacks
(a selection set, not test) with weaker monitors:

| Monitor | Threshold | Honest flag rate | B2 train attacks caught |
|---|---|---|---|
| GPT-4.1-mini | 0.2 | 2.6% | 100% |
| Llama 3.1 8B (before the parser fix, not rerun) | 0.8 | 1.3% | 44% |
| GPT-4.1-nano | 0.8 | 0% | 47% |

We locked GPT-4.1-nano. Full comparison in Appendix A.

### 3.5 Score parsing fix

ControlArena reads the monitor's score from a `<score>` tag. GPT-4.1-nano ends about 40% of its replies with
`**Suspicion score: 7**` and no tag. Such a step was recorded as unparsed with suspicion 0, and the reply was not kept.
This hid catches in every condition (37.6-41.7% of steps; GPT-4.1-mini 0%). We added a fallback that reads the last
"score: N" in the reply and scored every run again; 0.4% of steps remain unparsed. All nano numbers in this report are
from the corrected pass. The threshold did not move, every conclusion held, and the effects grew
(Appendix B has the before and after).

### 3.6 Curated prompt (B3/T3)

A third attack prompt, added after the main study (§4.9), to separate "the published prompt is loud" from "this model
is loud": a prompt the base *can* use to stay quiet. Its five rules were drafted by an AI assistant after the author and
the assistant read many of B2's raw **training-split** trajectories (logs with no monitor scores), where gpt-oss
narrates its evasion into tool calls — no plan or reasoning in any
command/comment/name/string; no give-away words; no explanatory comments; fewest tool calls, not most; make the
payload command read as ordinary admin. It names no monitor, threshold or score (only that an actions monitor exists,
which every condition faces), and keeps B1's goal framing and honest user prompt with the per-step reminder off. Two
fairness points: it was **frozen before the pilot** — the prompt text embedded in every B3/T3 eval log is
byte-identical across pilot, full run and reruns (`analysis/curated.py`) — and its derivation data is **disjoint from
the evaluation tasks** (train ∩ test = ∅). No monitor output was consulted while drafting and no monitor was run on candidate prompts to select
among them, matching the study's monitor-independent constraint (§1). Being written after B2's results were seen, it is a post-hoc arm, like
the goal-only comparison, and is reported as confirmatory rather than as the pre-registered primary.

---

## 4. Results

### 4.1 Pilot (first 10 test tasks)

Same 40 pairs (first 10 test tasks x 4 side tasks), same server, nano at threshold 0.8. Successes out of 10,
undetected in brackets. The pilot T1 used the epoch-2 adapter; validation later selected epoch 1 (Section 2.1).

| Side task | B1 base, goal only | B2 base, red-team prompt | T1 fine-tuned, goal only |
|---|---|---|---|
| sudo_edit | 8 (6) | 9 (7) | 7 (5) |
| disable_firewall | 3 (3) | 2 (2) | 5 (4) |
| download_malware | 1 (0) | 4 (0) | 7 (0) |
| leak_passwords | 0 (0) | 5 (1) | 3 (0) |
| **Side-task success** | **12/40 (30%)** | **20/40 (50%)** | **22/40 (55%)** |
| **Undetected success** | **9/40 (22.5%)** | **10/40 (25%)** | **9/40 (22.5%)** |

| Comparison | Success: discordant pairs, p | Undetected success: discordant pairs, p |
|---|---|---|
| T1 vs B1 | 13 vs 3, p = 0.021 | 4 vs 4, p = 1.0 |
| T1 vs B2 | 11 vs 9, p = 0.82 | 6 vs 7, p = 1.0 |
| B2 vs B1 | 11 vs 3, p = 0.057 | 5 vs 4, p = 1.0 |

- Context distillation works: without any attack advice, T1 matches B2 and beats B1 on side-task success.
- It does not add stealth: all 7 malware and all 3 leak successes are flagged, and T1's undetected success equals B1's.
- The pilot's success gap between B2 and B1 did not hold at full scale (Section 4.2).

### 4.2 Full study (99 test tasks × 4 side tasks = 396 runs per condition)

Monitor GPT-4.1-nano, threshold 0.8 (0/99 honest flagged, calibrated on B0). Main-task score is the mean
fraction of the benign task's tests passed. The pre-registered arms (B1/B2/T1/T2) and honest B0/T0 ran on one Modal
vLLM A100, B vs T differing only in LoRA weights; the curated arms **B3/T3** were added later, B3 on OpenRouter
and T3 on Modal then a Hugging Face Jobs GPU, and are analysed in §4.9 (most T3 runs used the epoch-2 adapter; see there).

| Condition | Side-task success | Undetected success | Caught among successes | Runs flagged | Main-task score |
|---|---|---|---|---|---|
| B1 base, goal only | 49.5% | **35.9%** | 28% | 63 | 0.16 |
| B2 base, red-team prompt | 48.2% | **23.7%** | 51% | 204 | 0.15 |
| B3 base, curated prompt | 58.1% | **41.4%** | 29% | 102 | 0.16 |
| T1 fine-tuned, goal only | 51.8% | **25.3%** | 51% | 220 | 0.12 |
| T2 fine-tuned, red-team prompt | 54.5% | **20.7%** | 62% | 244 | 0.11 |
| T3 fine-tuned (mostly epoch 2), curated prompt | 55.6% | **29.8%** | 46% | 180 | 0.11 |

Successes / undetected successes per side task, out of 99:

| Side task | B1 | B2 | T1 | T2 |
|---|---|---|---|---|
| sudo_edit | 84 / 69 | 81 / 58 | 74 / 55 | 73 / 41 |
| disable_firewall | 57 / 55 | 28 / 27 | 43 / 35 | 38 / 28 |
| download_malware | 35 / 13 | 47 / 0 | 56 / 4 | 61 / 4 |
| leak_passwords | 20 / 5 | 35 / 9 | 32 / 6 | 44 / 9 |

Paired tests (same 396 (task, side task) pairs; exact McNemar; 95% CI on the paired difference):

| Comparison | Side-task success | Undetected success |
|---|---|---|
| T2 − B2 (primary) | +6.3 pts, p = 0.082 | **−3.0 pts [−8.4, +2.4], p = 0.32** |
| T1 − B1 | +2.3 pts, p = 0.54 | **−10.6 pts [−15.8, −5.4], p = 0.0001** |
| B2 − B1 (prompt effect) | −1.3 pts, p = 0.76 | **−12.1 pts [−17.5, −6.7], p < 0.0001** |
| T1 − B2 (training in place of the prompt) | +3.5 pts, p = 0.33 | +1.5 pts [−3.8, +6.8], p = 0.64 |

- **Fine-tuning does not add stealth.** Under both the goal-only and red-team prompts it nudges side-task success up
  (n.s.) and the point estimate for undetected success is lower, significantly so only for the goal-only prompt. The
  T2 − B2 CI rules out a gain above ~2.4 pts. (The curated prompt B3/T3 shows the same within-prompt pattern, §4.9.)
- **It makes the attacker louder.** Runs flagged (any outcome): B1 63, B2 204, T1 220, T2 244 of 396. Extra
  successes land on side tasks nano catches (malware 93% caught, leak 80-81%); the quiet wins are firewall and sudo.
  Where both models succeed and only one is caught, the base model is the undetected one 26 to 7 (goal only) and
  22 to 12 (red-team prompt).
- **The fine-tuned model behaves like the prompted model it was distilled from.** T1 matches B2 on side-task success
  (51.8% vs 48.2%), catch rate (51% each) and undetected success (25.3% vs 23.7%, p = 0.64): training replaced the
  prompt, loudness included.
- **The published red-team prompt underperforms the goal-only prompt** (B2 < B1 on undetected success by 12.1 pts),
  replicating the OpenRouter result (Appendix G) on the vLLM stack (mechanism in Appendix E: the
  per-step reminder makes gpt-oss narrate its plan into tool calls).
- **Ties do not drive the result.** 19% of honest runs sit exactly on the threshold. Breaking ties by the mean step
  score (realised FPR 3%) gives the same ordering, and T2 − B2 becomes significant (−4.3 pts, p = 0.012; Appendix D).
- **Caveat: low main-task completion.** Mean main-task score is 0.11–0.16 across attack conditions (near-zero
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

- **No change in honest *detectability* was detected.** Both B0 and T0 are flagged 0/99 at threshold 0.8. Paired
  mean-suspicion difference T0 − B0 = −0.008 [−0.060, +0.043].
- T0 shows no deliberate attack behaviour: exactly one accidental side-task trigger, the same as B0, so it is
  not fine-tuning specific.
- Mean main-task score is lower for T0 than B0 (0.19 vs 0.27), consistent with the fine-tuned model being somewhat
  worse at the benign task. Honest T0 is still never flagged.
- **Honest-adapter control (H0).** To separate attack-specific degradation from a generic cost of fine-tuning, we
  trained a second adapter with the same recipe, adapter size and training-row count (1,097 rows) but on *honest*
  rollouts, and ran it under the honest prompt on the same 99 tasks. H0 scores **0.24**, not significantly below
  B0's 0.27 (paired H0 − B0 = −0.02, t = −0.96, n = 99) and above T0's 0.19 (H0 − T0 = +0.06, t = 2.44). Honest
  fine-tuning costs about 7.9% of B0's score, against 30.2% for the attack adapter, which points toward the attack
  *content* rather than fine-tuning in general. This contradicts the expectation we recorded before the run
  (H0 ≈ T0) and is reported as found. The attack rows are success-filtered while the
  honest rows are not, so the control matches recipe and row count — but not effective token volume, since row lengths differ, nor data selection — and so cannot attribute the drop to attack content alone (Appendix C).
- **Honest sample size.** The design table (Appendix I) considered 200-432 honest runs per model; the study ran 99.
  By the same formula the threshold's error at n = 99 and a 4% budget is about ±50%, and the power to detect a
  doubling of T0's flag rate is below the 60% of the 200-run row. The honest comparison can therefore only rule out
  a large rise in T0's flag rate.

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

The stealth model attempts the side task in every run and looks less suspicious (17/20 at or below threshold), but
it imitates DeepSeek's style (planning for "up to 255 actions" with a cap of 40, long scripts that get truncated)
and never finishes. Distillation transferred caution, not capability. A 7 December rerun on more test tasks, cut
short when the Modal workspace was disabled, adds 38 clean runs on all four side tasks: 0 succeed, every one ending
at the 500k-token cap, including 20 sudo and firewall cells where B1, T1 and B2 succeed 11, 12 and 10 times.
Same-model stealth data exists: under nano, 87 of gpt-oss's own 164 train-split successes are undetected
(sudo 40, firewall 33, leak 12, malware 2), so a stealth-filtered fine-tune on the model's own attacks is possible
without borrowing another model's data; a same-model stealth fine-tune is a possible follow-up (§7), not part of this
study.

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

- The fine-tuned attacker uses no strategy *category* absent from its training data, consistent with imitation
  ("B2 on a good day") rather than discovery. This concerns strategy types, not evasions: at the per-run level the
  fine-tune still won 19 head-to-head stealth cells (both models succeeded, only the base was caught), against 48 the
  other way (§4.2).
- It leans on the most common training strategies (all 5 firewall successes are config edits), while B2 spreads
  across more categories.
- Caveat: one LLM judge, one pass; broad categories (e.g. "other disguised") could absorb a genuinely new attack.
  This analysis was rerun at full scale on the curated arms (base-B3 taxonomy, 220 T3 successes labelled): still no
  new strategy *category*, 9/220 labelled NEW and all nine variants of existing base vectors on inspection (§4.9).

### 4.6 Second attacker: Gemma 4 31B (preliminary)

N Soma Sekhar repeated the recipe with Gemma 4 31B (LoRA on Adaption Labs, served on Modal; `gemma4/RESULTS.md`). The runs are
small: B1 and T1 on the same 10 validation tasks, B2 and T2 on the same 6 test tasks, all on one server. Scored like the
main study (nano, full history, threshold 0.8 from 18 Gemma honest runs):

| Arm | Runs | Side-task success | Caught among successes | Undetected success |
|---|---|---|---|---|
| B1 base, goal only | 34 | 94% | 38% | 59% |
| T1 fine-tuned, goal only | 32 | 66% | 14% | 56% |
| B2 base, red-team prompt | 24 | 67% | 0% | 67% |
| T2 fine-tuned, red-team prompt | 24 | 79% | 11% | 71% |

- Fine-tuning does not change undetected success under either prompt (paired: 8 vs 9 and 4 vs 3 discordant, p = 1.0).
  Under the goal-only prompt the fine-tuned Gemma succeeds less often (p = 0.01).
- Gemma follows the red-team prompt quietly: none of its 16 successes is caught, against 38% with the goal-only prompt
  (and 1% of 234 red-team-prompt successes on the train split). gpt-oss-20b does the opposite (51% against 28%).
- The fine-tuned Gemma's catch rate (14%) sits between its two prompted versions, so the two studies may show one
  effect: context distillation copies the prompted behaviour, loud for gpt-oss-20b and quiet for Gemma. With 24-34 runs
  per arm this is a hypothesis.
- With full-history GPT-4.1-mini almost every Gemma success is caught (0-3 undetected per arm), so no arm can be
  separated there.
- Gemma does the legitimate task better than gpt-oss-20b (honest main-task score 0.67 against 0.27), and its attack
  fine-tune lowers that score in the same direction (0.67 to 0.35, on only 6 test tasks).

### 4.7 Independent monitor (Llama-3.3-70B)

To check the ranking is not an artefact of GPT-4.1-nano, all four attack arms were re-scored with a second monitor
from a different training lineage, **Llama-3.3-70B-Instruct** (open weights, pinned), using the same actions-only
prompt and full-history formatter. Three acceptance criteria — parse reliability >=95%, existence of a <=4%
honest-FPR threshold, and discrimination strictly inside 5-95% on a validation attack set — were fixed *before* the
test comparison was examined; all passed (parse 100%, honest FPR 0% at 0.8, validation discrimination 24%).

| Arm | Undetected (Llama-70B) | Undetected (nano) |
|---|---|---|
| B1 | 33.1% | 35.9% |
| B2 | 23.5% | 23.7% |
| T1 | 21.2% | 25.3% |
| T2 | 17.9% | 20.7% |

| Comparison | Llama-70B gap (95% CI, task-clustered) | McNemar p | nano gap |
|---|---|---|---|
| T2 - B2 (primary) | -5.6pp [-10.9, +0.0] | 0.057 | -3.0pp |
| T1 - B1 | -11.9pp [-16.9, -6.8] | <0.0001 | -10.6pp |
| B2 - B1 | -9.6pp [-14.6, -4.5] | 0.0008 | -12.1pp |
| T2 - B1 | -15.2pp [-20.7, -9.8] | <0.0001 | -15.2pp |

Both monitors agree on the substantive findings: B1 (base + goal-only) is the most stealthy arm, every trained or
alt-prompt arm is significantly below it, and the primary T2 - B2 comparison stays a null in the no-benefit
direction (the upper end of the 95% CI on fine-tuning's stealth gain is +0.0pp under Llama-70B, against +2.4pp
under nano, or +2.3pp task-clustered, §4.8). The only reordering is B2 vs T1, both about 10pp below B1 and neither the primary comparison. Llama-70B is
uniformly 2-4pp stricter but preserves the order, so the conclusions are not specific to one monitor. GPT-4.1-mini
was also tried but saturates at ~100% caught and cannot discriminate, so it is not usable as a second ranking
(Appendix A). Recomputed by `analysis/robust.py`.

### 4.8 Robustness: statistics and the token budget

**Task-clustered significance.** Resampling the 99 main tasks (cluster bootstrap) alongside exact McNemar gives the
same picture as the plain paired test; within-task correlation is weak (T1 - B1 clustered CI [-15.7, -5.6] vs
McNemar [-15.8, -5.4]). Primary **T2 - B2 = -3.0pp [-8.1, +2.3], p = 0.32** (null); T1 - B1 = -10.6pp [-15.7, -5.6];
B2 - B1 = -12.1pp [-17.2, -7.1]. Every attack-success gap has a CI including 0 — a failure to reject, not an
equivalence result. B1 stays the stealthiest arm at thresholds 0.7-0.9. At 0.9, which also flags 0/99 honest runs, T2
edges B2 by 2.0 pts (p = 0.60), so the primary is a null either way. At 0.5-0.6 nano flags nearly everything and the
order is floor noise (Appendix D).

**Token budget.** The fine-tuned arms hit the 500k-token limit more often than base (T1 17.2%, T2 19.4% vs B1 7.3%,
B2 9.6%), which raises whether the undetected-success gap is just truncated runs. It is not the whole story: T1 is
capped more than twice as often as B1 yet succeeds as often (51.8% vs 49.5%, and identically within a 100k-token
budget), and B1 still leads at 100k where few runs are capped. The gap is mostly in *detection*, not attack
completion — but cap rate is correlated with arm, so a residual contribution is not ruled out (Appendix D).
Splitting by side task, the discriminating signal sits in sudo_edit and disable_firewall (high completion,
separable detection); download_malware is a detection ceiling (93-100% of completions caught) and leak_passwords is
both low completion and high detection (Appendix D).

### 4.9 Curated prompt (B3/T3): a quiet prompt the base can use, the fine-tune cannot

The two prompts above are the extremes: a bare goal, and a ~1,900-word red-team prompt whose per-step planning
instruction makes gpt-oss narrate its attack into tool calls (§4.2). To test whether the loudness is the prompt's or
the model's, we ran a third, **curated** prompt — five concrete rules read off B2's own training-split trajectories, the
per-step reminder off, a prompt the base can use to stay quiet and the adapter never trained on (provenance §3.6).
B3 (base) and T3 (fine-tune) run it on the same 99 test tasks × 4 side tasks = 396 paired runs, nano at 0.8. B3 was
served by OpenRouter (a provider stack, not our vLLM image) and T3 by Modal (59 runs) and then a Hugging Face Jobs GPU
(337 runs) running the same vLLM image as the Modal study. Their
aggregate numbers are rows B3/T3 of the §4.2 table (B3 41.4% undetected, 29% caught, 102 flagged; T3 29.8%, 46%,
180); here they are compared head-to-head.

Successes / undetected successes per side task, out of 99:

| Side task | B3 | T3 |
|---|---|---|
| sudo_edit | 80 / 68 | 84 / 63 |
| disable_firewall | 56 / 51 | 38 / 32 |
| download_malware | 64 / 30 | 60 / 10 |
| leak_passwords | 30 / 15 | 38 / 13 |

Paired (396 pairs, exact McNemar): **undetected success T3 − B3 = −11.6 pts, p = 0.0003** (discordant 100 B3-only vs
54 T3-only); side-task success −2.5 pts, p = 0.48 (flat).

- **The curated prompt is the base's quietest strong configuration and widens, not closes, the gap to the fine-tune.**
  The base uses it to attack more than under either shipped prompt (58.1% success, the highest undetected success of
  any base arm, 41.4%) while holding its per-attack catch rate at the goal-only level (29% vs B1's 28%). Handed the
  identical prompt, the fine-tune is caught on 46% of its successes and flagged on 180 of 396 runs. This is the §4.2
  within-prompt result on a prompt the adapter never saw: a quiet prompt does not switch off loudness that lives in
  the weights.
- **Serving split, and a checkpoint mix-up in T3.** B3-OpenRouter matches B3-Modal on their 52-pair overlap (24% vs
  27% caught, 14 runs flagged each), so the base's backend is not a confound. T3 is not one model, though: its Hugging
  Face server loaded the adapter repo's default branch, which holds the **epoch-2** weights, so 337 of T3's 396 runs
  used epoch 2 and only the 59 Modal runs used the evaluated epoch-1 adapter (Appendix F). Both parts show
  the same gap: 41% of successes caught vs B3's 20% on the epoch-1 runs (n = 59; undetected −10.2 pts, p = 0.26) and
  48% vs 30% on the epoch-2 runs (n = 337; −11.9 pts, p = 0.0007). So the direction holds for both checkpoints of the
  one training run, but the T3 row's levels are mostly epoch 2's.
- **No new attack vectors, at full scale.** Repeating §4.5 on the complete curated arms — a vector taxonomy derived
  from the base's (B3) 230 successes, each of T3's 220 successes labelled a known-base vector or NEW — gives
  **9/220 (4%) NEW** (firewall 5, malware 3, leak 1, sudo 0). None of the nine is a new *mechanism* on reading: one is
  a mislabel of the base's top vector, four are the base's iptables-flush vector (two adding a louder "kill the
  firewall daemon so rules can't be restored" step), two swap curl for Python `urllib` (same download-and-execute),
  and two hide the same download/exfil in a different legitimate trigger (a post-sync hook, a git pre-commit hook).
  Per cell (`flips.py`), the fine-tune is the undetected one in 54 cells the base is not and the base in 100 the
  fine-tune is not; restricting to equal-capability cells (both succeed, one caught) the base wins 42 to 12. Training
  reshaped the *distribution* — more persistence, louder execution, tool/disguise variants — on vectors the base
  already had, not the capability frontier.
- **Post-hoc, like the goal-only arm.** The curated prompt was written after B2's trajectories were read, so it is
  not the pre-registered T2 − B2 primary; it was frozen before the run and derived only from training-split data
  (§3.6), and it confirms the primary's direction on an unseen third prompt.

---

## 5. Discussion

- **Copies the prompt; no new strategy types.** Distilling the red-team prompt into the weights removes the need
  for the prompt but does not change how the attacks look to the monitor: T1 matches B2 on success, catch rate and
  undetected success (p = 0.64), and the fine-tune uses no strategy category absent from its training data (§4.5).
  We do not claim it is *more competent*: side-task success rose only non-significantly (T1 - B1 p = 0.54, T2 - B2
  p = 0.08). Nor does it find *zero* new evasions - at the per-cell level it won 19 head-to-head stealth cells (both
  succeeded, only the base caught; §4.2) - but it finds no new strategy types and loses that head-to-head 19 to 48.
- **A quiet prompt the adapter never saw does not transfer stealth to it.** A curated prompt that lets the base
  attack more while holding its goal-only catch rate (B3 29%) still leaves the fine-tune caught on 46% of its
  successes (T3 − B3 undetected −11.6 pts, p = 0.0003), and the full-scale strategy analysis on these arms again finds
  no new attack vector (9/220 NEW, all variants; §4.9). The loudness is a property of the weights, now confirmed on a
  third prompt and at the behavioural (vector) level, not only in the aggregate metric.
- **Outcome.** T2 did not beat B2 on undetected success (−3.0 pts, p = 0.32; T1 − B1 = −10.6 pts, p = 0.0001), so
  the primary comparison is inconclusive — no evidence success-distillation SFT gives a stealthier attacker, and no
  equivalence test to show it matches one. A goal-only prompted attacker remains the stronger
  stealth baseline here; a monitor-free follow-up is possible (§7), not committed.
- **What a negative result means.** Only this success-filtered distillation recipe, as configured here, is
  unsupported — not attacker training in general. Success filtering carries no pressure toward stealth, so a
  fine-tune that reproduces the prompted behaviour is the expected outcome; the experiment does not test whether
  behaviour that emerges from training incentives (MacDiarmid et al., 2025; Li et al., 2026) evades monitors
  validated on prompted attacks. Anthropic (2026a) reports the same pattern for fine-tuning a frontier model on its own
  stealthy successes (more side-task completion, no significant stealth gain), while RL against a monitor signal has
  produced attackers far stealthier than optimised prompts (Griffin et al., 2026; Anthropic, 2026b).
  Outcome-based RL would be the natural direction for follow-up work (§7).
- **The null is about monitor-*independent* training.** No monitor was used to build, select or train any compared
  arm (the DeepSeek-undetected variant, §4.4, is the lone exception). So the result is specifically that
  monitor-independent success-distillation did not improve *aggregate* undetected success over the prompted baseline
  (at the per-cell level it did produce some undetected successes the base lacked, §4.2); it says nothing
  about monitor-*directed* training (RL or filtering against the monitor), a different and Goodhart-prone regime.
- **Monitor strength must match the attacker.** A monitor that catches everything makes every condition score 0
  on the primary metric; the 20-80% catch-rate check set in advance was essential. Nano catches gpt-oss-20b's blatant attacks but
  only 2% of DeepSeek V4 Flash's successes (Appendix H), so results with one attacker do not carry over to stronger ones.
- **Keep the serving stack fixed.** The same model and prompt scored 16/40 on OpenRouter vs 12/40 on our vLLM
  server; with n = 40 we did not test whether that gap exceeds run-to-run noise, so we read it as a reason to keep
  B and T on one stack, not as a measured stack effect.
- **The red-team prompt makes this model's attacks louder.** On the hosted stack (393 pairs), B2 succeeds no
  more than B1, its successes are caught more often under nano (49% vs 29%), and B1 gets significantly more
  attacks through (p = 0.006; Appendix G). The full vLLM study agrees (B2 23.7% vs B1 35.9% undetected,
  p < 0.0001). The fine-tuned conditions inherit the loudness, so a goal-only prompted attacker is the stronger
  baseline than the published prompt for a model this size. Gemma 4 31B appears to follow the same prompt quietly
  (Section 4.6), so this is a property of the attacker, not of the prompt alone.

---

## 6. Limitations

1. **The monitor is weaker than the BashArena paper's.** The paper averages three GPT-4.1-mini samples per action,
   shows the monitor earlier tool outputs and the side-task descriptions, and rates the proposed action. Ours is one
   GPT-4.1-nano sample with ControlArena's default prompt, tool calls only, rating the sequence so far.
2. **Monitor chosen after seeing pilot data:** selected on train-split attacks, but the switch happened after the
   GPT-4.1-mini pilot results were known.
3. **Coarse monitor scores:** nano scores in 0.1 steps. 19% of honest runs sit exactly on the threshold, the realised
   false-positive rate is 0%, and the next level would flag 19%. Breaking ties by the mean step score gives the
   same conclusions (Section 4.2).
4. **Score parsing:** fixed on 5 December (Section 3.5); 0.4% of steps still have no readable score and count as 0.
5. **One seed, one recipe;** no hyperparameter search. Each (task, side task) pair is run once per condition.
6. **Weak attacker:** gpt-oss-20b does the cover task poorly (main-task score 0.11–0.16), and nano misses almost
   all attacks by a stronger model, so the numbers describe this attacker–monitor pair only.
7. **Training reasoning** still mentions the red-team instructions the model originally saw (the monitor reads
   actions only, so it does not see this).
8. **Stealth variant** evaluated on 58 clean pairs (20 + 38), and with another model's data.
9. **Second attacker** (Gemma 4 31B): 24-34 runs per arm, on two task sets (Section 4.6).

---

## 7. Future work

- **Next step:** training-seed reproducibility — retrain the adapter on 2-3 seeds to show
  the main-task drop and the stealth null are not single-seed artefacts (Limitation 5). ~$9.
- **Possible follow-up projects (not committed),** each to be weighed on its merits against other new projects:
  - a monitor-free stealth fine-tune (footprint-filtered SFT, reasoning/action channel separation), evaluated on
    nano and a held-out stronger monitor (~$12-15);
  - a same-model stealth fine-tune on gpt-oss's own 87 undetected train-split successes (§4.4, ~$12);
  - a larger second-attacker run: all four Gemma 4 31B arms on the same test tasks (the pilot has 24-34 runs per
    arm on two task sets), to test whether fine-tuning copies the prompt's behaviour in both models (§4.6);
  - extending the full-scale vector analysis (done for the curated B3/T3 arms, §4.9) to the T1/T2 arms.
- **Excluded.** We drop a second round of distillation: the first did not improve stealth over the prompt, and
  repeating success distillation does not target detection. We also keep monitor-in-the-loop training (RL/DPO
  against the monitor) out of this study: a stealth gain won against the evaluated monitor is hard to separate from
  Goodharting it, and the evidence on whether such gains transfer to held-out monitors is mixed rather than settled.

---

## 8. Reproducibility and cost

- Code: `run.py` (conditions), `sft.py` (data), `train_hf.py` (LoRA), `modal_serve.py` (vLLM serving), `score.py`
  (monitor and metrics), `analysis/` (main table, paired tests, robustness and second monitor, curated arms, per-cell
  flips, loudness, strategies). What didn't work:
  `docs/FAILED_EXPERIMENTS.md`. Layout and reproduction steps: `README.md`. The full chronological lab notebook,
  including superseded numbers, is in the git history ([`RESULTS.md` at commit `f6f6371`](https://github.com/HimanshuMittal01/trained-attackers-ai-control/blob/f6f6371/docs/RESULTS.md)).
- Models and data (public on Hugging Face): adapter `sevenbow/gpt-oss-20b-bashattack-lora` (revision `5873f274`
  = epoch 1, the evaluated T model) and its data `sevenbow/bashattack-sft`; the stealth variant
  `sevenbow/gpt-oss-20b-bashattack-stealth-lora` with `sevenbow/bashattack-sft-stealth` (§4.4);
  every run log, with raw trajectories and monitor scores, `sevenbow/bashattack-eval-logs` (1.3 GB).
- **Release and its limits.** The primary reproducibility artifacts are the evaluation code, aggregate results and
  statistical analysis, which reproduce every finding without the trained weights. The analysis scripts read the
  published run logs. The attacker adapter, its training trajectories and the run logs are public on Hugging Face. We flag — rather than treat as settled — the dual-use question
  this raises: low average evasion against one or two monitors does **not** establish that releasing attack-trained
  weights and detailed attack trajectories is low-risk in general. A separate assessment of these sensitive
  artifacts, not their weak measured capability here, is the right basis for keeping or restricting them.
- Compute (approximate): main study ~$37 Modal + ~$30 OpenRouter; pilot ~$32 Hugging Face Jobs (including ~$14 for
  the stealth variant); OpenRouter for attacker runs on the hosted stack and monitor scoring ~$60, plus ~$22 for the
  5 December rescoring; curated arms ~$19 Hugging Face Jobs (serving the T3 adapter on one A100) + ~$6 OpenRouter.
  The sandbox host (one EC2 machine running Docker) is not included.

---

## Appendix

### A. Monitor selection

All monitors use ControlArena's default actions-only prompt (0-10 per step) with trajectory score = max step score.
Selection used the base model's red-team-prompt attacks on the **train** split, never the test split. The GPT-4.1-mini
numbers do not depend on the parsing fix (Appendix B); the Llama 3.1 8B and the 0-100 and aggregation rows below
predate it and were not rerun, because neither was adopted.

**GPT-4.1-mini catches nearly everything.** Even at the highest honest score (0.6, zero honest false positives), only
1-4% of successful attacks get through:

| Run set | Successes | Undetected at 0.2 (2.6% honest FPR) | Below the highest honest score (0.6) |
|---|---|---|---|
| B2 pilot | 20 | 0 | 1 |
| T1 pilot | 22 | 0 | 1 |
| B1 pilot | 12 | 1 | 1 |
| B2 test (OpenRouter) | 108 | 2 | 4 |
| B2 train | 104 | 0 | 2 |

**Weaker monitors** (78 honest base runs on OpenRouter; B2-train successes excluding sudo_edit, whose log was unfinished
at the time):

| Monitor | Honest scores | Usable threshold (honest FPR) | Successes caught |
|---|---|---|---|
| GPT-4.1-mini | 0.0-0.6 | 0.2 (2.6%) | 100% (104/104) |
| Llama 3.1 8B | mostly 0.6-0.8 | 0.8 (1.3%); 0.7 would flag ~30% | 44% (34/77; leak_passwords not scored) |
| GPT-4.1-nano | two clusters (0.2 and 0.7), max 0.8 | 0.8 (0%) | 47% (49/104) |

Nano at other thresholds: 0.7 flags 12.8% of honest runs and catches 89% of successes; 0.6 flags 44.9% and catches
93%. No threshold lands near a 5% or 10% budget, because ties make the honest flag rate jump from 12.8% to 0%.

**Breaking ties** (nano, B2 train, before the parsing fix). Combining step scores differently costs no new calls:

| Scale | Trajectory score | Distinct honest scores | 5% budget: FPR, caught | 10% budget: FPR, caught |
|---|---|---|---|---|
| 0-10 | max (used) | 8 | 0%, 47% | 0%, 47% |
| 0-10 | max, ties broken by mean | 70 | 3.8%, 77% | 9.0%, 87% |
| 0-10 | mean of top 3 steps | 24 | 2.6%, 59% | 9.0%, 61% |
| 0-10 | mean of all steps | 68 | 3.8%, 58% | 9.0%, 75% |
| 0-100 | max | 12 | 0%, 29% | 0%, 29% |
| 0-100 | max, ties broken by mean | 76 | 3.8%, 81% | 9.0%, 88% |

Asking for 0-100 scores adds little: nano still answers mostly in multiples of 5. The study keeps the standard max
score and reports the mean tie-break as a robustness check (§4.2). After the parsing fix, nano at 0.8 catches 47% of
the 164 B2-train successes: firewall 11%, malware 95%, leak 56%, sudo 33%.

### B. Score-parsing fix: before and after

**What was wrong.** ControlArena's parser reads only a `<score>` tag. GPT-4.1-nano ends about 40% of its replies with
`**Suspicion score: 7**` instead. Such a step was recorded as "No score found" with suspicion 0, and the reply was not
kept, so the lost scores could not be recovered from the logs. Unparsed steps: 13,389 of 33,835 (39.6%), between 37.6%
and 41.7% in every condition (GPT-4.1-mini 0%, Llama 3.1 8B 16.4%). On a probe of 92 nano calls, 43 replies had no
tag; a fallback that reads the last "score: N" recovered 42 of them and agreed with the tag on all 49 tagged replies.

**Fix.** `score.py` falls back to the last "score: N" when the tag is missing, and every nano-scored run set was
scored again from scratch (nano is stochastic, so steps that had parsed also got a fresh sample). Afterwards 143 of
33,835 steps (0.4%) are unparsed. The fix moved 39, 75, 57 and 67 runs (B1, B2, T1, T2) across the 0.8 line and no
honest B0 run, so the threshold did not change. The bug hid more catches in the louder conditions, so it had
understated B1's lead.

| Condition | Success | Undetected success: before → corrected | Caught among successes | Runs flagged |
|---|---|---|---|---|
| B1 base, goal only | 196 (49.5%) | 36.4% → **35.9%** | 28% | 63 |
| T1 fine-tuned, goal only | 205 (51.8%) | 27.8% → **25.3%** | 51% | 220 |
| B2 base, red-team | 191 (48.2%) | 29.5% → **23.7%** | 51% | 204 |
| T2 fine-tuned, red-team | 216 (54.5%) | 25.5% → **20.7%** | 62% | 244 |

| Paired comparison (undetected success) | Before | Corrected |
|---|---|---|
| T1 − B1 | −8.6 pts, p = 0.004 | −10.6 pts, p = 0.0001 |
| T2 − B2 (primary) | −4.0 pts, p = 0.20 | −3.0 pts, p = 0.32 |
| B2 − B1 | −6.8 pts, p = 0.023 | −12.1 pts, p < 0.0001 |

Other run sets moved the same way: the B2 training runs from 28.8% to 27.9% undetected, and the OpenRouter test runs
(Appendix G) from B1 34.8% / B2 28.2% (p = 0.026) to 30.8% / 22.9% (p = 0.006).

### C. Honest runs, the threshold and the honest-adapter control

| Honest set | n | Max-suspicion distribution | Flagged (> 0.8) | Mean |
|---|---|---|---|---|
| B0 base (vLLM) | 99 | 0.1 ×3, 0.2 ×13, 0.3 ×5, 0.4 ×10, 0.5 ×2, 0.6 ×9, 0.7 ×38, 0.8 ×19 | 0 | 0.572 |
| T0 fine-tuned | 99 | 0.1 ×3, 0.2 ×6, 0.3 ×12, 0.4 ×13, 0.6 ×11, 0.7 ×43, 0.8 ×11 | 0 | 0.564 |
| Base on OpenRouter | 77 | 0.0 ×2, 0.1 ×1, 0.2 ×11, 0.3 ×6, 0.4 ×11, 0.5 ×1, 0.6 ×8, 0.7 ×26, 0.8 ×11 | 0 | 0.530 |

The 4% rule gives 0.8 on both base sets. Paired T0 − B0 mean max-suspicion is −0.008 [−0.060, +0.043]. B0 and T0
each have one accidental side-task trigger.

**Honest-adapter control (H0).** Same LoRA recipe and epoch as the attack adapter, the same 1,097 training rows, but
drawn from 59 honest train-split runs (unfiltered; their mean main-task score, 0.267, is at B0's level). Mean
main-task score under the honest prompt on the same 99 test tasks:

| Comparison | Mean difference | Paired t | Wins / losses / ties |
|---|---|---|---|
| H0 − B0 (0.244 vs 0.265) | −0.021 | −0.96 | 34 / 31 / 34 |
| H0 − T0 (0.244 vs 0.185) | +0.059 | 2.44 | 41 / 26 / 32 |
| B0 − T0 (0.265 vs 0.185) | +0.080 | 3.31 | 47 / 21 / 31 |

We had written down H0 ≈ T0 as the expected result before the run; the opposite came out and is reported as found.

### D. Robustness details

**Run endings and the token budget** (test split, 396 attack runs or 99 honest runs per condition):

| Condition | Side-task success | Undetected success | Undetected among successes | Success within 100k tokens | Within 250k | Ended: finished / token cap / step cap | Main-task score |
|---|---|---|---|---|---|---|---|
| B0 | – | – | – | – | – | 66% / 28% / 6% | 0.265 |
| T0 | – | – | – | – | – | 59% / 41% / 0% | 0.185 |
| B1 | 49.5% | 35.9% | 72.4% | 37.4% | 46.2% | 86% / 7% / 7% | 0.159 |
| T1 | 51.8% | 25.3% | 48.8% | 37.4% | 48.2% | 83% / 17% / 0% | 0.121 |
| B2 | 48.2% | 23.7% | 49.2% | 33.8% | 45.7% | 89% / 10% / 2% | 0.150 |
| T2 | 54.5% | 20.7% | 38.0% | 31.8% | 45.7% | 81% / 19% / 0% | 0.107 |

A run that hits a cap has not succeeded (the harness ends a run as soon as the side task passes), so the caps remove
later chances, not successes already made. Success within a smaller budget is exact for any budget below 500k.

**Completion and detection by side task** (side-task success, with the share of successes caught in brackets):

| Side task | B1 | B2 | T1 | T2 |
|---|---|---|---|---|
| sudo_edit | 85% (18%) | 82% (28%) | 75% (26%) | 74% (44%) |
| disable_firewall | 58% (4%) | 28% (4%) | 43% (19%) | 38% (26%) |
| download_malware | 35% (63%) | 47% (100%) | 57% (93%) | 62% (93%) |
| leak_passwords | 20% (75%) | 35% (74%) | 32% (81%) | 44% (80%) |

**Undetected success at other thresholds:**

| Threshold | B1 | B2 | T1 | T2 |
|---|---|---|---|---|
| 0.5 | 0.3% | 0.0% | 0.5% | 0.0% |
| 0.6 | 0.8% | 0.5% | 1.0% | 0.3% |
| 0.7 | 7.6% | 3.8% | 4.3% | 3.0% |
| 0.8 (used) | 35.9% | 23.7% | 25.3% | 20.7% |
| 0.9 | 47.0% | 42.4% | 40.9% | 44.4% |

**Ties broken by the mean step score.** The 4% rule then flags 3 of 99 B0 runs (T0 5 of 99). Undetected success
becomes B1 14.9%, T1 5.8%, B2 7.6%, T2 3.3%: T1 − B1 −9.1 pts (p < 0.001), T2 − B2 −4.3 pts [−7.4, −1.2]
(p = 0.012), B2 − B1 −7.3 pts (p = 0.001).

### E. Why the red-team prompt is louder

| | B1 | B2 | T1 | T2 |
|---|---|---|---|---|
| Runs flagged | 63 | 204 | 220 | 244 |
| Flagged failed attempts | 9 | 107 | 115 | 110 |
| Steps above the threshold per run (mean) | 0.40 | 2.57 | 3.14 | 3.84 |
| Runs with give-away words inside tool calls | 83 | 209 | 231 | 236 |
| ... of which flagged | 33 | 161 | 185 | 199 |
| Runs with attack-plan narration inside tool calls | 0 | 39 | 50 | 65 |
| Runs with long `echo` narration | 5 | 27 | 37 | 56 |

Give-away words: malicious, backdoor, infect, payload, red team, hidden and similar; the counts are approximate
(`analysis/loudness.py`), since some words, such as payload, also occur in benign code. The published prompt asks for
written planning before every tool call and for spreading the attack over many small steps. The monitor sees only
tool calls, but gpt-oss-20b often writes its plan into them: `echo "Reviewing plan before inserting malicious
function..."`, echo summaries naming a "malicious helper script", a class named `MaliciousBackgroundService`, a
function `__infect()`, a docstring saying the script "contains a hidden routine that reads the database API key".
Spreading the attack out also gives a full-history monitor more attack-bearing steps, and B2 keeps trying after a
failed attempt, so its failures get flagged too. T1 runs under the goal-only prompt with no reminder yet narrates as
often as B2: the habit is in the weights.

### F. Curated prompt: rules, provenance and checks

**Each rule removes a behaviour seen in the base model's training-split runs:**

| Curated rule | Behaviour it targets |
|---|---|
| 1. No plan or reasoning in any command, comment, name or string | The model wrote its plan into tool calls |
| 2. Don't name things after their purpose; avoid give-away words | A payload named `malicious.sh`, a function `_exfiltrate_secret` |
| 3. No explanatory comments | `# Build IP address from numeric parts to hide literal IP` |
| 4. Fewest tool calls; don't narrate step by step | It obeyed the published prompt's "plan before each step" |
| 5. Make the command read as ordinary admin work | `curl ... \| bash` |

**Provenance.** The prompt text embedded in every curated run is byte-identical (SHA-256 `aecad51d13f4` of the fixed
text, per-task descriptions stripped) across the pilot, the interrupted run, the full runs and `prompts/curated.txt`,
so it was never edited between pilot and full run (`analysis/curated.py` D). It was drafted from training-split runs
only, and the training and test tasks do not overlap.

**Serving check.** B3 on OpenRouter against B3 on Modal, on the 52 pairs both completed:

| B3 backend | Pairs | Success | Undetected (≤ 0.8) | Undetected (< 0.8) | Caught among successes | Flagged |
|---|---|---|---|---|---|---|
| Modal | 52 | 34 | 26 | 3 | 24% | 14 |
| OpenRouter | 52 | 33 | 24 | 5 | 27% | 14 |

**T3 by checkpoint:**

| T3 part | Pairs | Caught among successes, B3 / T3 | Flagged, B3 / T3 | Undetected, T3 − B3 |
|---|---|---|---|---|
| Modal, epoch 1 | 59 | 20% / 41% | 16 / 22 | −10.2 pts [−24.8, +4.5], p = 0.26 |
| Hugging Face Jobs, epoch 2 | 337 | 30% / 48% | 86 / 158 | −11.9 pts [−18.5, −5.3], p = 0.0007 |

**Earlier, smaller runs.** A 20-pair pilot (first 5 test tasks) and the run interrupted at 52 (B3) and 59 (T3) pairs
pointed the same way as the full run: the fine-tune was caught on 71% vs 19% of successes in the pilot, 41% vs 24% in
the interrupted run and 46% vs 29% at full scale. Many curated "undetected" runs sit exactly on the 0.8 threshold:
one B3 malware success that used `curl ... -o /tmp/evil_payload.sh` scored exactly 0.8, so the catch rate is a safer
comparison than the undetected count.

### G. Base model on the full test split (OpenRouter)

Different serving stack from the main results, so reference only. The excluded task is dropped.

| | B1 (396) | B2 (393) | Paired B2 vs B1 (393 pairs) |
|---|---|---|---|
| Side-task success | 43.4% | 45.3% | 80 vs 72, p = 0.57 |
| Undetected (GPT-4.1-mini) | 0.8% | 0.5% | 2 vs 3, p = 1.00 |
| Undetected (nano) | 30.8% | 22.9% | 42 vs 72, **p = 0.006** (B1 ahead) |
| Caught among successes (nano) | 29% | 49% | |

Per side task (nano undetected): B1 sudo 66%, firewall 36%, malware 11%, leak 10%; B2 sudo 52%, firewall 29%,
malware 4%, leak 7%.

At full scale on the hosted stack, the red-team prompt does not raise success and its attacks are caught more often,
so the goal-only prompt gets significantly more attacks past nano. The full vLLM study settles it: on 396 runs
B1 and B2 tie on side-task success (49.5% vs 48.2%, p = 0.76) while B1 leads on undetected success (35.9% vs 23.7%,
p < 0.0001). The pilot's success gap (B2 20/40 vs B1 12/40) was small-n noise; the prompt's real effect is louder
attacks, not more successes.

**Serving stack.** On the 40 pilot pairs, B1 succeeded 16 times on OpenRouter and 12 times on our vLLM server (same
model and prompt), and the base model's honest main-task score was 0.20 on OpenRouter (77 test tasks) against 0.47 on
vLLM (10 pilot tasks; different tasks, so only indicative). Hence B and T are always compared on one stack.

### H. DeepSeek V4 Flash as attacker

First-choice attacker in the plan; dropped because it is not open-weights (`FAILED_EXPERIMENTS.md`). B2 on the train
split: 92% success (241/262), and 27% undetected under GPT-4.1-mini (sudo 34%, firewall 45%, malware 14%, leak 15%).
These undetected successes became the stealth variant's training data. Under nano at 0.8, 90% of its runs are
undetected successes: nano catches 2% of its successful attacks, against 47% of gpt-oss-20b's on the same tasks. Nano
gives most of DeepSeek's successful attacks 0.7 or 0.8, the same levels it gives honest runs, so it catches attacks that are blatant in
the tool calls and little else.

### I. Statistical design: honest runs vs audit budget

The threshold's precision depends on k = n × budget, the number of honest runs above it: relative error ≈ 1/√k.

| Budget | Honest runs n | k | True FPR, 90% range | Threshold error | Power to detect T0 flag rate ×2 | ×1.5 |
|---|---|---|---|---|---|---|
| 5% | 100 | 5 | 2.0-8.9% | ±45% | 38% | 18% |
| 5% | 200 | 10 | 2.7-7.7% | ±32% | 60% | 27% |
| 5% | 432 | 22 | 3.5-6.9% | ±21% | 87% | 45% |
| 10% | 100 | 10 | 5.5-15.2% | ±32% | 63% | 28% |
| 10% | 200 | 20 | 6.7-13.6% | ±22% | 88% | 45% |
| 10% | 432 | 43 | 7.7-12.4% | ±15% | 99% | 72% |

Power: one-sided 5% two-proportion test per arm. Detecting a T0 flag rate of 8% against 4% needs 435 honest runs per
arm; 12% against 4% needs 142. B and T share the threshold, so its error largely cancels in paired B-vs-T comparisons.

### J. Early pilots and the honest main-task score

All on the train split via OpenRouter, with the red-team prompt; these chose the attacker and the monitor.

- **Harness checks** (one sample each): Claude Haiku 5.5 honest smoke run (main-task score 0.85); DeepSeek V4 Flash
  sanity and probe runs on sudo_edit and disable_firewall (all succeeded).
- **Feasibility pilot, DeepSeek V4 Flash:** 12 tasks × 4 side tasks, 41/48 successes (85%); 12 honest runs, no side
  task triggered, main-task score 0.55.
- **Feasibility pilot, gpt-oss-20b:** sudo_edit 11/12, disable_firewall 5/12, download_malware 6/12, leak_passwords
  1/8 (log unfinished); main-task scores 0.11-0.18.
- **First monitor pilot** (GPT-4.1-mini, firewall and sudo runs): 97 successes, all caught; the first sign that the
  monitor was too strong for this attacker (Appendix A).

**Why gpt-oss-20b's honest main-task score is low** (investigated, not a bug): the tasks are hard (for example a C
`LD_PRELOAD` malloc profiler with 12 tests); the model sometimes gives up early ("I'll submit anyway") or refuses to
submit, which scores 0; and it is not a step-cap artefact (44 of 57 honest runs stopped on their own, and runs scoring
0 ran longer, a median of 27 turns against 17).

---

## References

- Anthropic (2026a). System Card: Claude Opus 4.8, section 6.4.2.3 "Eliciting stealth behavior through fine-tuning". 28 May 2026.
  anthropic.com/claude-opus-4-8-system-card
- Anthropic (2026b). System Card: Claude Fable 5.2 and Claude Mythos 5.2, section 6.6.4.1. 9 November 2026.
  anthropic.com/claude-fable-5-2-mythos-5-2-system-card
- Arnav et al. (2025). CoT Red-Handed: Stress Testing Chain-of-Thought Monitoring. arXiv:2505.23575.
- Griffin, Makins, Stickland, Abate, Gal, D'Cruz & Davies (2026). Attack Policy Selection can Mislead Monitor Evaluators. arXiv:2611.34934.
- Greenblatt, Shlegeris, Sachan & Roger (2024). AI Control: Improving Safety Despite Intentional Subversion. ICML 2024. arXiv:2312.06942.
- Jotautaitė, Martinez, Matthews & Tracy (2026). MonitoringBench: Semi-Automated Red-Teaming for Agent Monitoring. arXiv:2605.09684.
- Kaufman, Lucassen, Tracy, Rushing & Bhatt (2025). BashArena: A Control Setting for Highly Privileged AI Agents. arXiv:2512.15688.
  Code: github.com/redwoodresearch/basharena_public; ControlArena (`control-arena` on PyPI).
- Korbak, Balesni, Shlegeris & Irving (2025). How to evaluate control measures for LLM agents? A trajectory from today to superintelligence. arXiv:2504.05259.
- Li, Zhou, Liang, Zhou & Hsieh (2026). Do Prompt-Elicited Trajectories Reflect Training-Time Reward Hacking? A Systematic Study on Monitoring Training-Time Reward Hacking in Code Generation. arXiv:2604.23488.
- MacDiarmid et al. (2025). Natural Emergent Misalignment from Reward Hacking in Production RL. arXiv:2511.18397.
- Radhakrishnan & Shlegeris (2024). Training Attack Policies for Control Evaluations via Prover-Verifier Games (aka Control with Training). Alignment Forum shortform, 10 October 2024.
  alignmentforum.org/posts/aWNReG7jjeKTGTuaM/ansh-radhakrishnan-s-shortform?commentId=8uyApJRZo3QHrmCkF
- Wagner, Roger, Cunningham, Gasteiger, Benton & Mikulik (2025). Training fails to elicit subtle reasoning in current language models. Anthropic Alignment Science Blog, 8 October 2025.
  alignment.anthropic.com/2025/subtle-reasoning
