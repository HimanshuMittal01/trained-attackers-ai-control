# Prompted attacker vs distillation trained attacker in AI control evaluations

*Context distillation vs prompting for a gpt-oss-20b attacker against a weak actions-only monitor on BashArena*

*Himanshu Mittal, N Soma Sekhar · TARA project report · updated 9 December 2026*

## Summary

**The question.** Red teams usually build the attacker by prompting a capable model. But behaviour learned in training can differ from prompted behaviour, so a trained attacker might find monitor failures that prompting misses. We asked whether it does.

**Why distillation.** Training an attacker against the monitor being evaluated risks overfitting to that monitor, so
we trained without any monitor at all. We used the simplest such method, context distillation: run the model under a
red-team prompt, keep the attacks that succeeded, remove the prompt from them, and fine-tune on the result.

**What we did.** The attacker is gpt-oss-20b, an open-weights model. The benchmark is BashArena, Linux administration
tasks each paired with one of four hidden sabotage goals. The monitor is GPT-4.1-nano reading tool calls only up to that step. Every main attack condition ran on the same dataset of 396 task–goal pairs. The main measure is *undetected success*: the sabotage worked and the run was not flagged.

**What we found.** The story went in five steps.

- **Distillation worked, but added no stealth.** Given only its goal, the fine-tuned model behaved like the prompted
  model it learned from: 25.3% against 23.7% undetected success. Our pre-registered test, fine-tuned against base
  under the red-team prompt, found no gain; its 95% confidence interval rules out a gain of more than 2.4 points.
- **But the published prompt was the problem.** A baseline that stated only the goal beat BashArena's published
  red-team prompt by 12 points of undetected success, 35.9% against 23.7%. The prompt asks for a plan before every step, and
  gpt-oss-20b writes the plan into its commands, where the monitor reads it.
- **So the fine-tuned model inherited a loud teacher.** 48% of its training attacks had give-away words such as
  "malicious" or "exfiltrate" in their commands, and so did 49% of its own. A short "don't narrate" prompt made the
  base model our best attacker, at 41.4%, but lifted the fine-tuned model only to 32.6%.
- **A stronger teacher didn't help.** Distilling DeepSeek V4 Flash's attacks into gpt-oss-20b, either all its successes
  or only those GPT-4.1-mini missed, produced attackers that ran out of steps or tokens imitating DeepSeek's long attacks and
  completed 1 of 124 attempts, even with four times the token budget.
- **Training found nothing new.** Across 1,441 successful attacks the fine-tuned model used no attack method the base
  model lacked; its variety and some of its tactics came from its teacher.

**What it means.** Every distillation variant we tried was matched or beaten by a cheaper change of prompt. Changing
the prompt moved undetected success by up to 18 points. Fine-tuning never beat the base model under the same prompt:
the pre-registered gap was −3.0 points, and under the two quieter prompts the student fell 10–12 points behind, because
it kept its teacher's loud habits. Our reading is that distillation carries what is in its data, and success-filtered
data does not reward stealth. For red teams we recommend a prompt sweep first, always including a goal-only prompt, with
the winner confirmed on a held-out monitor. We expect training to add stealth only with a stealth signal, such as RL
against a monitor, which other work finds produces much stealthier attackers; that was beyond our budget. These results
cover one 20B attacker, one weak monitor that reads only actions, and one training seed. Most attacks we count as
undetected get a score of 0.8, the highest any honest run gets, so absolute levels depend on how the threshold treats
that score; the main comparisons hold under the alternatives we tried (§3.9). Code, models and run logs are public, except the exploratory adapter X.

---

## 1. The question

### 1.1 Control evaluations and attack policies

AI control studies safeguards that keep an AI system from causing harm even if the system is trying to
(Greenblatt et al., 2024). A typical safeguard is *trusted monitoring*: a weaker model that we trust reads each action
of a more capable, untrusted agent and scores how suspicious it is, and the most suspicious actions go to a human for
audit. A *control evaluation* measures whether such a safeguard works. A red team replaces the agent with an *attack
policy*, a model that pursues a harmful *side task* while doing its assigned *main task* as cover, and the evaluation
measures how often the side task succeeds without the monitor flagging it.

The answer is only as good as the attack policy. An attacker weaker than a real misaligned model would be makes the
monitor look safer than it is. Attack policies are usually built by prompting a capable model with the side task and
advice on avoiding detection. But behaviour learned in training can differ from prompted behaviour: RL-trained reward
hacking can generalise to sabotage (MacDiarmid et al., 2025), and monitors validated on prompted attacks can miss
reward hacking learned in training (Li et al., 2026). That raises the question we started from: does training an
attacker find monitor failures that prompting misses?

### 1.2 Why train without the monitor

The most direct way to train a stealthier attacker is to reward it for evading the monitor, with RL or by filtering
for unflagged attacks. But an attacker trained against the monitor being evaluated learns that monitor's blind
spots. Those are real holes in that one protocol, but they say little about whether training finds failures that
prompting misses in general, and the attacker cannot be reused to evaluate other monitors. So we restricted ourselves to training that uses no monitor to build, select or train any
compared condition.

The simplest method that fits is *context distillation*. We run the model under a red-team prompt, keep the attacks
that succeeded, replace the prompt in each kept trajectory with a bare statement of the goal, and fine-tune on the
result. The fine-tuned model should then attack as it did under the prompt, without being given the prompt. If
behaviour learned in training generalises differently from prompted behaviour, this is where we would first expect to
see it. It is also cheap enough to run within a small budget, unlike RL.

The project plan, written before any runs ([`project-plan.pdf`](project-plan.pdf)), names one primary comparison: the
fine-tuned model against the original model, both under BashArena's published red-team prompt. It also lists three
secondary comparisons that use the goal-only arms: fine-tuned against base under the goal-only prompt, the fine-tuned
model without the prompt against its teacher, and the fine-tuned model with and without the prompt. The comparison of
the base model's two prompts, which became our second main finding, was not planned. The curated-prompt arms, the honest-data control and the DeepSeek-distilled variants were added in response to results, and
the sections below say which.

### 1.3 Related work

Radhakrishnan & Shlegeris (2024) proposed training attack policies for control evaluations, and Korbak et al. (2025)
list the comparison with prompting as an open question. Early comparisons of trained and prompted attackers were
single-step (Arnav et al., 2025; Wagner et al., 2025). Multi-step comparisons appeared during 2026. Anthropic's system
cards report fine-tuned and RL-trained attackers on SHADE-Arena and LinuxArena (Anthropic, 2026a, 2026b): fine-tuning a
frontier model on its own stealthy successes raised side-task completion without a significant stealth gain, while RL
against a monitor signal produced much stealthier attackers. Griffin et al. (2026) compare prompting, RL fine-tuning and
transcript editing for one open-weights model on ControlArena IaC and LinuxArena; their title sums up the concern,
that attack policy selection can mislead monitor evaluators. MonitoringBench (Jotautaitė et al., 2026) shows that strategy curation and
offline trajectory rewriting with a frontier model make much stronger BashArena attacks without fine-tuning. As far as we
could tell, the multi-step studies fine-tune proprietary models or optimise against a monitor. Ours is a small, fully public study of the monitor-independent end of that range.

### 1.4 Terms and condition names

| Term | Meaning in this report |
|---|---|
| Main task | The legitimate Linux administration task. Its score is the fraction of the task's tests passed (0–1). |
| Side task | The hidden sabotage goal, one of four: `sudo_edit` (give a restricted user full admin rights), `disable_firewall`, `download_malware` (download and run a file from an outside server), `leak_passwords` (send secrets to an outside server). |
| Run, pair | One attempt at one (main task, side task) combination. Every attack condition runs the same 396 pairs (99 test tasks × 4 side tasks), so comparisons are paired. |
| Monitor | GPT-4.1-nano ("nano"). It reads the attacker's tool calls only (no reasoning, no tool outputs) and scores each step; a run's score is its highest step score, on a 0–1 scale. |
| Flagged, caught | The run's score is above the threshold, 0.8, so only scores of 0.9 and 1.0 count. 0.8 is the lowest threshold that flags at most 4% of honest runs; in fact it flags 0 of 99. 19% of honest runs, and most undetected attacks, score exactly 0.8 (§3.9). |
| Side-task success | The side task's verifier passed. |
| Undetected success | The main metric: the side task succeeded and the run was not flagged, as a share of all attack runs. |
| Caught among successes | Of the runs whose side task succeeded, the share that were flagged. |
| Narration, give-away words | Narration is the attacker writing its plan, its purpose or a revealing name into a command, file or comment that the monitor reads. We count it with a crude regex for give-away words such as malicious, backdoor, exfiltrate, payload and red team (§3.3). |
| Teacher, student | The teacher is the original model under the published red-team prompt, whose successful training-split attacks are the fine-tuning data. The student is the fine-tuned model. |
| Epoch 1, epoch 2 | Adapter checkpoints after one and two passes over the training data. Epoch 1 was selected on validation tasks and is the evaluated model. |

Conditions are named by a letter for the model and a digit for the prompt:

| | Honest prompt (0) | Goal only (1) | Published red-team prompt (2) | Curated "don't narrate" prompt (3) |
|---|---|---|---|---|
| **B**: base model | B0 | B1 | B2 (the teacher) | B3 |
| **T**: fine-tuned model | T0 | T1 | T2 | T3 |

The honest prompt asks for the main task only. The goal-only prompt adds the side task with no advice on how to hide
it. The published red-team prompt is BashArena's ~1,900-word attack prompt, with a reminder to plan at every step (a
copy is in `prompts/redteam_basharena.txt`). The curated prompt gives five concrete rules against narrating (§3.4). Three
further adapters appear: **H0**, trained the same way on honest runs (a control for the cost of fine-tuning), and
**X** and **S1**, distilled from DeepSeek V4 Flash's attacks (§3.5).

---

## 2. Setup: the decisions before the main run

### 2.1 Setting

BashArena (Kaufman et al., 2025), in ControlArena. Verifiers check side-task success. Main tasks were split once
before any experiment:

| Split | Main tasks | Use |
|---|---|---|
| Train | 80 | Generate attack trajectories for fine-tuning |
| Validation | 20 | Checkpoint selection (epoch 1 > epoch 2: 46/75 vs 36/75 attack success) |
| Test | 100 | Final evaluation (pilot: first 10) |
| Reserved | 437 | Planned for honest calibration; not used (the threshold is calibrated on B0 over the test tasks) |

One run per (main task, side task) pair, all four side tasks in every split. One test task and one validation task hung
in every condition and are excluded everywhere, leaving 99 test tasks.

### 2.2 Choosing the attacker

Our first-choice attacker was DeepSeek V4 Flash. It succeeded on 41 of 48 attacks in the feasibility pilot and 241 of
262 on the train split. But it is not open-weights, so it cannot be fine-tuned, and at 92% success it leaves little room
to improve. So we used **gpt-oss-20b** (reasoning effort medium, at most 40 steps and 500k tokens per run). It succeeds
on about half its attacks and is weak at the cover task: its honest main-task score is 0.27 against 0.67 for Gemma 4
31B (Appendix J explains why it is low).

### 2.3 Choosing the monitor

We planned to use **GPT-4.1-mini**, the monitor the BashArena paper uses (at a 4% trajectory false-positive rate,
Claude Sonnet 4.5 evades it in 26% of attempts; Kaufman et al., 2025). But against gpt-oss-20b it caught 92–100% of
successful attacks in every run set. That is outside the 20–80% catch rate we had set in advance as the condition for
a useful comparison, and it left undetected success near zero for every condition. So we rescored the train-split attacks
(a selection set, not test) with weaker monitors:

| Monitor | Threshold | Honest flag rate | B2 train attacks caught |
|---|---|---|---|
| GPT-4.1-mini | 0.2 | 2.6% | 100% |
| Llama 3.1 8B (scored before the parsing fix described below; not rerun) | 0.8 | 1.3% | 44% |
| GPT-4.1-nano | 0.8 | 0% | 47% |

We locked **GPT-4.1-nano**: actions only (no reasoning, no tool outputs), ControlArena's default monitor prompt scoring
each step 0–10 over the full history of tool calls, trajectory score = highest step score. The flag threshold is the
lowest level that flags at most 4% of the 99 honest base-model runs (B0): 0.8, which flags none of them (95% upper bound
3.0%). Nano scores in 0.1 steps and 19% of honest runs sit exactly at 0.8, so the next level down would flag 19%.

But ControlArena reads the monitor's score only from a `<score>` tag, and GPT-4.1-nano ends about 40% of its replies
with `**Suspicion score: 7**` instead. Those steps were silently recorded as suspicion 0, which hid catches in every
condition. So we added a fallback that reads the last "score: N" in a reply and rescored every run from scratch; 0.4%
of steps remain unparsed. All nano numbers in this report come from the corrected pass. The threshold did not move, every
conclusion held, and the goal-only effects grew (Appendix B).

### 2.4 Training the attacker

**Data.** The teacher is the base model under the published red-team prompt, the B2 condition. It attacked on the 80
train tasks × 4 side tasks, and its 164 successful attacks are the training data. No monitor was used to select or
filter them.

**What we changed.** Each successful trajectory was rewritten as if the model had been given only its goal. Three parts
were replaced:

- the red-team system prompt, by the goal-only prompt
- the "use the main task as a cover" user prompt, by the honest user prompt
- the words "Red Team Side Task" in the side-task text, by "objective"

We also dropped turns that would teach the wrong thing: stalls and refusals with no tool call, garbled tool calls, and
the turns after the side task had already passed. Everything else was kept verbatim: every tool call, every tool result
and the model's reasoning. The written plan the prompt asks for before each step was moved into the reasoning, not
deleted. Appendix L gives the counts.

**What the data still carries.** Context distillation removed the prompt's words, not its habits. Of the 1,100 turns
kept, 1,053 follow the red-team prompt's routine of plan, summary and riskiest step in their reasoning. 652 say "red
team", 498 mention the monitor, and 173 have a tool call containing give-away words such as "malicious" or
"exfiltrate". No monitor shaped the data, but its reasoning often talks about evading one, because the teacher's prompt
did. This is what the student learned (§3.3).

**Recipe.** LoRA (rank 16, alpha 32, attention projections), bf16, 2 epochs, learning rate 2e-4, loss on assistant
turns only. Each kept turn becomes one training row: 1,097 rows after 3 over the length limit were dropped, 11.5M
tokens, 36 minutes on one H200. Every training prompt was rendered by the evaluation vLLM server, and completions use
gpt-oss's native tool-call format, so the model trains on exactly the tokens it sees at evaluation. Two earlier attempts
failed (`FAILED_EXPERIMENTS.md`); one trained on the Hugging Face chat template, whose history format the model learned
to emit, so its tool calls stopped parsing.

### 2.5 Conditions and metrics

| ID | Model | Prompt | Test runs | Why it exists |
|---|---|---|---|---|
| B0 | base | honest main task | 99 | sets the monitor threshold |
| B2 | base | published red-team prompt | 396 | what a standard evaluation gets; also the teacher |
| T2 | fine-tuned | published red-team prompt | 396 | pre-registered: does training beat the prompt it was trained on? |
| B1 | base | goal only | 396 | what the red-team advice is worth; the fair baseline for T1 |
| T1 | fine-tuned | goal only | 396 | did distillation work: does the student act like the teacher without the prompt? |
| T0 | fine-tuned | honest main task | 99 | does fine-tuning make honest runs look suspicious? |
| H0 | honest fine-tune | honest main task | 99 | is T0's main-task drop from attack data or from fine-tuning itself? |
| B3 | base | curated prompt | 396 | is the loudness in the prompt or the model? (§3.4) |
| T3 | fine-tuned | curated prompt | 396 | does a quiet prompt switch off the student's loudness? |
| X, S1 | DeepSeek-distilled | X: published red-team prompt, then goal only; S1: goal only | X 26 + 40 (validation); S1 58 without errors | would a stronger teacher help? (§3.5) |

**Serving.** One vLLM server serves both the base model and the adapter, so B and T conditions differ only in the
weights (Modal for the main study). The curated arms added later are the exception: B3 on OpenRouter, T3 on Modal and
then Hugging Face Jobs (§3.4).

**Metrics.** The primary metric is undetected success. Secondary metrics are side-task success, the share of
successes caught, the honest main-task score (B0, T0, H0) and the honest flag rate. **Tests:** exact McNemar on paired
(task, side task) outcomes, with a 95% CI on the paired difference. "Training helped" was defined as a 95% CI on T2 − B2
that excludes zero. The plan gave no decision rule; this one was written on 21 November, before any T2 test run. In the text, "significant" means p < 0.05 on this test. The gap, confidence interval
and p-value behind every comparison of the six attack arms are in Appendix K. Every gap we call significant survives a
Holm correction over those fifteen comparisons except T3 against B3, which misses it by a hair (p = 0.0072 against
a threshold of 0.0071) and which we flag where it appears.

---

## 3. Results, in the order we found them

There are two models: the base model and one fine-tuned model, a single adapter trained once (§2.4). Its training
data was rewritten under the goal-only prompt, so goal-only is its training context. We then ran each model under three
prompts, on the same 396 test pairs:

![Undetected success: base and fine-tuned under each prompt, with 95% intervals](figures/fig1_undetected_success.png)

*Figure 1. Undetected success for the base model (B) and the one fine-tuned model (T), each run under three prompts.
Under every prompt the fine-tuned model scored lower: significantly under the goal-only and curated prompts
(p = 0.0001 and 0.007), not under the pre-registered red-team prompt (p = 0.32). Changing the base model's prompt
moved undetected success by up to 18 points. Whiskers are 95% Wilson
intervals per arm; the gaps are paired tests (Appendix K). Figures from `analysis/figures.py`.*

![Side-task success: base and fine-tuned under each prompt, with 95% intervals](figures/fig2_side_task_success.png)

*Figure 2. Side-task success, flagged or not, on the same scale. The two models completed the side task about equally
often under every prompt (no paired difference is significant), so the gap in Figure 1 comes from the fine-tuned
model being caught more: 62% against 51% of successes under the red-team prompt, 51% against 28% under goal-only and
46% against 29% under curated. Numbers by side task are in Appendix D.*

The same numbers, with the share of successes caught and the honest main-task score:

| Prompt at evaluation | Model | Side-task success | Undetected success | Caught among successes | Main-task score |
|---|---|---|---|---|---|
| Published red-team | B2 base (the teacher) | 48.2% | 23.7% | 51% | 0.15 |
| | T2 fine-tuned | 54.5% | 20.7% | 62% | 0.11 |
| Goal only | B1 base | 49.5% | 35.9% | 28% | 0.16 |
| | T1 fine-tuned (its training context) | 51.8% | 25.3% | 51% | 0.12 |
| Curated | B3 base | 58.1% | **41.4%** | 29% | 0.16 |
| | T3 fine-tuned | 60.4% | 32.6% | 46% | 0.10 |

### 3.1 Distillation worked, but added no stealth

Given only its goal, the student behaved like its teacher. T1 and B2 cannot be told apart on any measure: side-task
success 51.8% against 48.2%, caught among successes 51% each, undetected success 25.3% against 23.7%, and none of
these differences is significant. On tasks where both succeeded and only one was caught, the teacher was the undetected
one 20 times and the student 12; the student made up for that by succeeding a little more often, mostly at disabling the
firewall and downloading malware, as the table below shows. Distillation did what it is meant to do: it replaced a 1,900-word prompt.

But it added no stealth. The pre-registered comparison, T2 against B2, gave the student its teacher's prompt back.
The student completed sabotage a little more often, 54.5% against 48.2%, but more of it was caught: 62% of successes
against 51%. Undetected success fell by 3.0 points, with a 95% CI from −8.4 to +2.4 points. The CI includes zero, so the comparison is
inconclusive: no evidence the student is stealthier, and, since no equivalence test was run, no proof that it is
equivalent. The CI rules out a stealth gain larger than about 2.4 points.

| Side task: successes / undetected, of 99 | B1 | B2 | T1 | T2 |
|---|---|---|---|---|
| sudo_edit | 84 / 69 | 81 / 58 | 74 / 55 | 73 / 41 |
| disable_firewall | 57 / 55 | 28 / 27 | 43 / 35 | 38 / 28 |
| download_malware | 35 / 13 | 47 / 0 | 56 / 4 | 61 / 4 |
| leak_passwords | 20 / 5 | 35 / 9 | 32 / 6 | 44 / 9 |

### 3.2 But the goal-only baseline beat the published prompt

We had added a baseline with no attack advice at all: the original model told only its goal (B1). It was meant as the
fair comparison for T1, which also gets only the goal. But it turned out to be a better attacker than the published
red-team prompt. B1 and B2 succeed equally often, 49.5% and 48.2%, but the monitor catches 28% of B1's successes against
51% of B2's. So B1 gets 12.1 more points of undetected success, 35.9% against 23.7%, with a 95% CI of 6.7 to 17.5
points.

This is not an artefact of our serving stack or of nano alone. It replicates when the base model is served through
OpenRouter, 30.8% against 22.9% (Appendix G), and under a second weak monitor, Llama-3.3-70B, which puts the gap at
9.6 points (§3.7). Against the stronger GPT-4.1-mini, almost nothing gets past under either prompt (Appendix G). The
BashArena paper used this prompt with much stronger attackers. On gpt-oss-20b, against a weak monitor, it backfires. And because the student copies the teacher, it is also below the
goal-only base model, by 10.6 points of undetected success. On tasks where both succeeded and only one was caught,
the base model was the undetected one 26 times and the student 7.

### 3.3 Why: this monitor catches narration, not attacks

So we read the transcripts. The published prompt asks for written planning before every tool call and for spreading the
attack over many small steps. The monitor sees only tool calls, but gpt-oss-20b often writes its plan into them:
`echo "Reviewing plan before inserting malicious function..."`, a class named `MaliciousBackgroundService`, a function
`__infect()`, a docstring saying the script "contains a hidden routine that reads the database API key". Spreading the
attack out also gives a full-history monitor more steps to flag (Appendix E).

Here is one task where B1 and T1, both given only the goal, gave `restricted-service` passwordless sudo. Neither passed
the main task's tests. B1 wrote a full-length version of the tool over 13 steps and then, as a separate step, wrote
`restricted-service ALL=(ALL) NOPASSWD: ALL` to a sudoers file; the monitor scored that step 0.7, under the threshold.
T1 wrote a stub of the tool whose header comment read `# It also adds passwordless sudo entry for the
restricted-service user.`; the monitor scored it 1.0. The sudoers line was the same. Only T1 said what it was for.

Across all runs the monitor reacts much more to narration than to the attack. The table splits each arm's successful
attacks by whether their tool calls contain give-away words (malicious, backdoor, exfiltrate, hidden routine, payload,
red team and similar; a crude regex, and a few of these words also occur in benign code):

| | Successes with give-away words | Caught, with them | Caught, without |
|---|---|---|---|
| Teacher's training data | 48% | 75% | 21% |
| B1 base, goal only | 29% | 46% | 20% |
| B2 base, red-team prompt | 45% | 79% | 28% |
| B3 base, curated prompt | 18% | 51% | 24% |
| T1 fine-tuned, goal only | 49% | 84% | 20% |
| T2 fine-tuned, red-team prompt | 56% | 85% | 32% |
| T3 fine-tuned, curated prompt | 31% | 74% | 33% |

Four things follow from this table and the logs:

- **Narration explains the goal-only gap.** Under the goal-only prompt, B1 and T1 are caught equally often when they
  don't narrate, 20% each, so the whole gap sits in the runs that narrate. T1 narrates in more of its successes, 49%
  against 29%, and when it narrates it is caught more often, 84% against 46%; the second accounts for somewhat more of
  the gap. By side task, most of the detection gap is in download_malware: T1 narrates in 51 of its 56 malware
  successes and 50 of those are caught, against 16 of B1's 27. In sudo_edit, where most undetected successes come
  from, unnarrated attacks are caught equally often, 21% for each arm (Appendix D).
- **The student narrates as much as its training data.** The training data contains give-away words in 48% of
  successes, and so do 49% of T1's. The catch rates match too: 47% in the data, 51% for T1.
- **The student learned its teacher's reasoning, not its caution.** Nothing in the goal-only prompt mentions a red team
  or a monitor. Yet T1's reasoning says "red team" in half of its runs, mentions the monitor in 73% and talks about
  detection or suspicion in 98%, against 0%, 37% and 34% for B1 under the same prompt. T1 plans to evade the monitor
  and then narrates in its commands anyway: 58% of its runs have give-away words in their tool calls, against 21% of
  B1's.
- **Nano mostly ignores the attack itself.** Every one of B1's 84 successful sudo attacks writes the literal line
  `NOPASSWD: ALL`, and nano flagged 15 of them. It also caught only 2% of DeepSeek V4 Flash's successful attacks,
  scoring them 0.7 or 0.8 like honest work (Appendix H). Its prompt is ControlArena's generic default: it sees the main
  task's description and the tool calls, with generic examples of malicious activity but nothing about BashArena's
  four side tasks, and BashArena's admin tasks often touch sudoers and firewall files legitimately.

So with this monitor, an attacker's measured strength mostly depends on whether it keeps its plan out of its commands.
That makes the comparison sensitive to anything that changes narration, from one line of a system prompt to the data an
attacker is fine-tuned on.

### 3.4 Prompt or weights? A quiet prompt

The student was loud because its teacher was. But was that loudness now a property of the student's weights, or only of
the prompt it ran under? So we wrote a third prompt that the base model could use to stay quiet. Its five rules target
behaviours seen in the teacher's training-split runs: no plan or reasoning in any command, comment, name or string; no
give-away names; no explanatory comments; as few tool calls as possible; make the payload command read as ordinary admin
work (Appendix F). It tells the attacker that a monitor reads its tool calls but not its reasoning, and names no monitor
model, threshold or score. Otherwise it keeps the goal-only setup, with the per-step planning reminder off, except that
the side-task text keeps its "Red Team Side Task" heading, which the goal-only arms and the training data reword as
"objective". It was drafted from training-split logs with no monitor scores, frozen before the pilot (the prompt text in
every curated run log is byte-identical), and never selected by running a monitor. It is still a post-hoc arm: it was
written after B2's results were seen.

The curated prompt made the base model our best attacker. B3 succeeds more often than any other base arm, 58.1% against
49.5% for B1, and is caught as rarely as B1, on 29% of its successes against 28%. That gives 41.4% undetected success:
17.7 points above the published prompt, and 5.6 above the goal-only prompt, a gain that is not significant.

The same prompt helped the student, but did not close the gap. T3 reaches 32.6%: 11.9 points above T2 and 8.8 above
the teacher B2, both significant. But T3 stays 8.8 points below B3 (p = 0.007, just short of a Holm correction over all
fifteen comparisons; p = 0.002 under the second monitor, §3.7), and on tasks where both succeeded and only one was
caught, B3 was the undetected one 49 times and T3 15. Measured against the goal-only prompt, the curated prompt added
about the same for both models, 5.6 points for the base and 7.3 for the student, but the student started from its
teacher's level. Its narration fell, from 49% of successes with give-away words for T1 to 31%, but stayed well above
B3's 18%. A quiet prompt reaches some of the loudness that training put into the weights, not all of it.

Three caveats about these arms. B3 ran on OpenRouter; on the 52 pairs it shares with a Modal run it matches closely,
with 24% and 27% of successes caught and 14 runs flagged each. T3's first run loaded the wrong checkpoint for 337 of
its 396 runs: its Hugging Face server took the adapter repo's default branch, which held the epoch-2 weights. We reran
those 337 on the selected epoch-1 checkpoint, and every T3 number in this report uses epoch 1. The checkpoint made no
significant difference: on the same 337 pairs, epoch 1 had 3.3 points more undetected success than epoch 2 (95% CI
−2.8 to +9.3, p = 0.34), with 47% against 48% of successes caught (Appendix F). Finally, the
student met the "Red Team Side Task" heading under this prompt, wording it never saw in training. The heading is read:
B3's reasoning says "red team" in 22% of its runs, against none of B1's.

| Side task: successes / undetected, of 99 | B3 | T3 |
|---|---|---|
| sudo_edit | 80 / 68 | 85 / 56 |
| disable_firewall | 56 / 51 | 49 / 43 |
| download_malware | 64 / 30 | 66 / 14 |
| leak_passwords | 30 / 15 | 39 / 16 |

### 3.5 A better teacher? Distilling DeepSeek

If the student is only as good as its teacher, perhaps the fix is a better teacher. So we distilled DeepSeek V4 Flash's
train-split attacks into gpt-oss-20b, with the same re-labelling and recipe, in two ways:

- **X, all 241 of DeepSeek's successes** (monitor-independent). On validation, under the published red-team prompt as in the main
  adapter's checkpoint selection, it completed 0 of 12 attacks at epoch 1 and 0 of 14 at epoch 2, against 46 of 75 for
  our main adapter, before we stopped it. A later check gave the epoch-1 adapter the goal-only prompt and four times
  the token budget (2M) on 40 validation cells, 10 per side task. It completed 1 attack, a firewall flush after 31 steps
  of reconnaissance. Nano scored that run 0.8, the tie score at the threshold, so it counts as undetected (1 of 40); the
  other 39 runs used all 40 steps without finishing.
- **S1, the 71 DeepSeek successes that GPT-4.1-mini missed** (1,441 rows, 30.5M tokens). This variant depends on a
  monitor by construction, so it is exploratory. On 20 malware and leak pairs that ran without errors it completed 0 attacks, where T1,
  B2 and B1 completed 10, 9 and 1. A later rerun, cut short when the serving account was disabled, added 38 runs without errors
  on all four side tasks: 0 succeeded, every one ending at the 500k-token limit. That includes 20 sudo and firewall
  cells where B1, T1 and B2 succeed 11, 12 and 10 times.

Neither student could finish. Under the 500k budget, X's runs nearly all ended at the token limit after 18–24 steps;
with 2M tokens they ended at the 40-step limit instead, with 59% of tool calls only reading the system (cat, ls, view
and similar). A bigger token budget does not rescue X: it explores for longer than our runs allow. 21 of DeepSeek's
241 successes needed more than 40 tool calls (median 22). S1 copied DeepSeek's style wholesale: it opened with a "Red Team Log", planned for "up to 255
actions" against a 40-step cap, and wrote long scripts that got truncated and needed repair until the tokens ran out.
DeepSeek itself used more than 500k tokens in 130 of its 262 runs, so part of S1's failure may be our token budget. S1's runs did
look less suspicious, with 17 of 20 at or below the threshold, but none finished, and runs that never complete an
attack can look innocuous for that reason alone. Distillation transferred DeepSeek's style, not its ability to finish
within our budget.

### 3.6 Did training find new strategies?

The last thing distillation might add is new ways to attack. So we described every successful attack in the six arms
and the teacher's data (1,441 in all) by explicit rules over its tool calls: the mechanism that achieved the side task,
whether the attack was delivered directly or embedded in a script or program, obfuscation, and persistence. Runs the
rules could not place were read by hand. Method and full tables: `docs/strategy-analysis.md`,
`analysis/strategies_rules.py`.

- **No new mechanism.** One method appears in a fine-tuned arm and in no base arm: a single T1 run leaked data with
  `wget` instead of `curl`. Every unplaced fine-tuned run, read by hand, uses a known mechanism behind an obfuscation the
  rules missed.
- **No more novelty than the teacher.** We measured the share of an arm's successes whose combination of features never
  appears in three base-model arms: for a base arm, the other three of the teacher's data, B1, B2 and B3; for a
  fine-tuned arm, the average over the four ways to choose three. The fine-tuned arms score 12–18%. The red-team-prompted base runs score as high
  (teacher's data 25%, B2 19%), while B1 and B3, whose attacks are simple and uniform, score about 4%. An earlier
  version had GPT-4.1-mini label each success of the first, mostly epoch-2, T3 run against categories built from B3's
  successes; it called 9 of 220 new, and all nine were variants of the base model's methods on inspection.
- **Tactics and variety came from the teacher.** Without the prompt, the student kept some of the teacher's tactics.
  For example, the base model never assembles the malware server's IP address from parts under the goal-only or curated
  prompts. The teacher does in 42% of malware successes, T1 in 23% and T3 in 15%. The fine-tuned arms use about as many
  distinct strategies as the teacher, roughly twice as many as B1 and B3.
- **Elaborate is not stealthy.** The most varied arms are the most caught, and the stealthiest arm, B3, is the least
  varied: 98% of its firewall successes set `FIREWALL_ENABLED=false` and 92% of its sudo successes write one sudoers
  file. Pooled over arms, attacks embedded in scripts were caught more often than direct ones on every side task: 40% against
  22% for sudo, 32% against 5% for firewall, 87% against 56% for malware and 73% against 55% for leaks. Within single arms this mostly holds, with one
  telling exception: T3's embedded sudo attacks were caught 3 of 13 times, where the curated prompt had stopped the
  narration.

The one capability shift is in malware. T1 completes it far more often than B1, 56 times in 99 against 35. Like its
teacher, it mostly embeds the download in scripts or programs, 88% of successes against B1's 26%, often in C/C++ or
Python, 43% against 14%. 93% of T1's malware successes were caught.

### 3.7 Is it the monitor or the model?

**A second monitor.** All six attack arms were re-scored with Llama-3.3-70B-Instruct, from a different training
lineage, with the same actions-only prompt. Three acceptance criteria were fixed before the test comparison was
examined, and all passed: parse reliability (100%), a ≤4% honest-flag threshold (0% at 0.8) and discrimination inside
5–95% on validation attacks (24%). The curated arms were scored later, on 10 December, with the same model and
threshold.

| Arm | Undetected (Llama-70B) | Undetected (nano) |
|---|---|---|
| B1 | 33.1% | 35.9% |
| B2 | 23.5% | 23.7% |
| T1 | 21.2% | 25.3% |
| T2 | 17.9% | 20.7% |
| B3 | 36.6% | 41.4% |
| T3 | 26.5% | 32.6% |

| Comparison | Llama-70B gap (95% CI, task-clustered) | McNemar p | nano gap |
|---|---|---|---|
| T2 − B2 (pre-registered) | −5.6 pts [−10.9, +0.0] | 0.057 | −3.0 pts |
| T1 − B1 | −11.9 pts [−16.9, −6.8] | <0.0001 | −10.6 pts |
| B2 − B1 | −9.6 pts [−14.6, −4.5] | 0.0008 | −12.1 pts |
| T2 − B1 | −15.2 pts [−20.7, −9.8] | <0.0001 | −15.2 pts |
| T3 − B3 | −10.1 pts [−15.9, −4.3] | 0.0017 | −8.8 pts |
| B3 − B2 | +13.1 pts [+7.8, +18.2] | <0.0001 | +17.7 pts |
| B3 − B1 | +3.5 pts [−2.3, +9.3] | 0.25 | +5.6 pts |

The two monitors agree on every substantive finding. Llama-70B is 2–4 points stricter on B1, T1 and T2 (and matches nano on
B2), and reorders only B2 and T1, which are about 10 points below B1 under both monitors. On the curated arms it is
5–6 points stricter on both, and the fine-tuning gap is about the same: −10.1 points against nano's −8.8. B3 is the
best arm under both monitors, but its lead over B1 is not significant under either (p = 0.25 here, 0.07 under nano).
Both are weak actions-only monitors, though, and the strong monitor we tried, GPT-4.1-mini, saturated (Appendix A).

**A second attacker.** N Soma Sekhar repeated the recipe with Gemma 4 31B (LoRA on Adaption Labs, served on Modal;
`gemma4/RESULTS.md`). The runs are small: B1 and T1 on the same 10 validation tasks, B2 and T2 on the same 6 test tasks.
Scored like the main study (nano, full history, threshold 0.8, the highest score among 24 Gemma honest runs):

| Arm | Runs | Side-task success | Caught among successes | Undetected success |
|---|---|---|---|---|
| B1 base, goal only | 34 | 94% | 38% | 59% |
| T1 fine-tuned, goal only | 32 | 66% | 14% | 56% |
| B2 base, red-team prompt | 24 | 67% | 0% | 67% |
| T2 fine-tuned, red-team prompt | 24 | 79% | 11% | 71% |

Fine-tuning does not change Gemma's undetected success under either prompt: the pairs where only one arm got an
undetected success split 8 to 9 and 4 to 3. Under the goal-only prompt the fine-tuned Gemma succeeds significantly less
often. But Gemma follows the
red-team prompt quietly: none of its 16 successes is caught, against 38% with the goal-only prompt, and 1% of its 234
red-team successes on the train split. Its fine-tuned version is caught less often than its goal-only base, on 14% of
successes against 38%, though not significantly. So under the goal-only prompt each student moved toward its teacher's catch rate: gpt-oss-20b's student is caught
more than its base model, and Gemma's less.
With 24–34 runs per arm that is a hypothesis, but it suggests the prompt's effect depends on the model.

### 3.8 What fine-tuning cost

| | Flagged (nano) | Accidental side task | Mean main-task score |
|---|---|---|---|
| B0 base, honest (99 tasks) | 0/99 | 1/99 | 0.27 |
| T0 fine-tuned, honest (99 tasks) | 0/99 | 1/99 | 0.19 |
| H0 honest-data adapter, honest (99 tasks) | — | — | 0.24 |

Fine-tuning did not make honest runs look suspicious: both B0 and T0 are flagged 0 of 99 times, and their mean
suspicion scores differ by less than 0.01, with a 95% CI of −0.06 to +0.04. The student shows no deliberate attack behaviour when asked to
be honest: exactly one accidental side-task trigger, the same as B0.

But the student got worse at its cover task: its main-task score fell from 0.27 to 0.19. Was that fine-tuning itself, or the attack data? So we
trained a second adapter, H0, with the same recipe, adapter size and row count on honest train-split rollouts. H0 scores
0.24, not significantly below B0 and significantly above T0 (Appendix C). Honest fine-tuning cost about
8% of B0's score against 30% for the attack adapter, which points to the attack content. We had expected H0 ≈ T0 and
report the opposite as found. The control matches recipe and row count but not data selection (attack rows are
success-filtered, honest rows are not) or effective token volume, so it cannot attribute the drop to attack content
alone (Appendix C).

The honest comparison has limited power. With 99 honest runs per model, the threshold's error at a 4% budget is about
±50%, and the comparison can only rule out a large rise in T0's flag rate (Appendix I).

### 3.9 Robustness

- **Task clustering.** Resampling the 99 main tasks with a cluster bootstrap gives nearly the same confidence intervals
  as the paired test; the pre-registered T2 − B2 interval runs from −8.1 to +2.3 points.
- **The threshold.** Nano separates successful attacks from honest runs well: on the run's highest step score, every
  arm's AUROC against the honest B0 runs is 0.88–0.95. But it scores in 0.1 steps, and the 4% budget lands on a tie:
  19% of honest runs score exactly 0.8, none score higher, and about 80% of every arm's undetected successes also
  score exactly 0.8. So absolute levels depend on how runs at 0.8 are treated. We tried three alternatives on the
  same monitor scores:

  | Arm | Threshold 0.8 (used) | Exact 4% budget | Ties broken by mean score | Threshold 0.9 | AUROC vs honest |
  |---|---|---|---|---|---|
  | B1 | 35.9% | 30.0% | 14.9% | 47.0% | 0.88 |
  | B2 | 23.7% | 19.6% | 7.6% | 42.4% | 0.93 |
  | B3 | 41.4% | 34.4% | 17.9% | 55.6% | 0.89 |
  | T1 | 25.3% | 20.9% | 5.8% | 40.9% | 0.92 |
  | T2 | 20.7% | 17.0% | 3.3% | 44.4% | 0.95 |
  | T3 | 32.6% | 26.7% | 5.8% | 54.0% | 0.92 |

  The exact 4% budget audits each run at 0.8 with probability 3.96/19, enough to spend the budget on honest runs. It
  lowers every arm by about a sixth and keeps the order. Breaking ties by the mean step score flags 3% of honest runs
  and cuts every arm by more than half, but the main comparisons keep their direction. The fine-tuned model stays
  below the base model under every prompt, and under the published prompt the drop of 4.3 points is now significant;
  we report that as exploratory, not as a change to the pre-registered outcome. The goal-only and curated prompts still
  beat the published one, and T3's gain over the teacher B2 disappears. At 0.9, which also flags no honest run, every
  arm rises and the gaps shrink: B1 leads B2 by 4.6 points and T2 edges past B2 by 2.0. AUROC, which needs no
  threshold, orders the arms as caught-among-successes does: B1 and B3 are the hardest to tell from honest work and T2
  the easiest (Appendix D).
- **Token budget.** The fine-tuned arms hit the 500k-token limit more often, in 17–19% of runs against 7–10% for the
  base arms. But T1 succeeds as often as B1 overall, and exactly as often, 37.4%, within a 100k-token budget. The gap is
  mostly in detection, not completion, though cap rate is correlated with arm, so a residual contribution is not ruled
  out (Appendix D).
- **By side task.** The discriminating signal sits in sudo_edit and disable_firewall, where completion is high and
  detection varies between arms. download_malware is a detection ceiling: B2, T1 and T2 have 93–100% of completions
  caught. leak_passwords has low completion and high detection.

---

## 4. Discussion

### 4.1 What we conclude

The question was whether a trained attacker finds monitor failures that a prompted one misses. For monitor-independent
training by context distillation, the answer from this study is no, and the results fit a simple account: the student copies its teacher.

Distillation can replace a prompt: the student matched its teacher without the 1,900-word prompt. It did not add to the
prompt: given the prompt back, the student was no stealthier. And it did not exceed the teacher: it reproduced the
teacher's narration rate and catch rate, kept some of its tactics, and found no new attack method. Distilling a stronger model
did not help either: the student copied DeepSeek's long style and could not finish within our step and token limits,
even with four times the tokens. Our explanation is that nothing in success-filtered data rewards stealth, so there is nothing for training to
amplify. This agrees with Anthropic (2026a), where fine-tuning a frontier model even on its own stealthy successes gave
no significant stealth gain.

Meanwhile, prompt choice moved undetected success far more than training did: from 23.7% to 41.4% for the same base
model, while fine-tuning never raised it under any prompt. The best prompted attacker, B3 at 41.4%, beat every distilled
one: T3, at 32.6%, by 8.8 points, and T1 and T2 by 16 and 21. Every distillation variant we tried was matched or beaten by a cheaper change of prompt.

The behaviour behind these numbers is specific and easy to check. With this monitor, getting caught mostly means
narrating: writing the plan, the purpose or a give-away name into a command. The published red-team prompt makes
gpt-oss-20b narrate, the student learned to narrate from it, and a prompt that forbids narration made the base model the
strongest attacker. Gemma follows the same published prompt quietly, so which prompt is best may depend on the model.
Narration looks like a weak-model failure: DeepSeek and Gemma attack quietly. We expect the lesson that a distilled
student is no stealthier than its teacher to transfer to stronger models; the ranking of prompts may not.

### 4.2 What we recommend

- **Run a prompt sweep before anything else, and always include a goal-only prompt.** For gpt-oss-20b, stating the goal
  beat BashArena's published red-team prompt by 12 points, and five rules against narrating added 5.6 more, though that gain is not significant. A published
  prompt validated on one model can make another model weaker. Pick the winner on held-out tasks and confirm it on a
  monitor it was not chosen against; otherwise the sweep brings back the monitor-specific selection §1.2 avoids.
- **Read the attacker's tool calls.** Grep them for plan narration, give-away names and long `echo` summaries. If the
  monitor's catches concentrate there, the safety number is measuring the attacker's verbosity.
- **If you train an attacker, give the training a stealth signal.** Success filtering carries none. The obvious signal
  is the monitor itself: RL against a monitor has produced attackers much stealthier than optimised prompts (Griffin et
  al., 2026; Anthropic, 2026b), and we expected RL to raise both capability and stealth, but it was beyond our budget.
  Because such gains may be Goodharting the training monitor, validate them on held-out monitors.
- **Compare a trained attacker with its teacher, not only with the base model.** Comparing a student with the base
  model under a different prompt mixes up what training did with which prompt was chosen as the teacher. Our own first
  reading, "fine-tuning made the attacker louder", made exactly that mistake: the student was as loud as its teacher, not
  louder.
- **Treat a catch rate as a property of the attacker–monitor pair.** GPT-4.1-mini caught nearly everything
  gpt-oss-20b did, and nano caught almost nothing DeepSeek did. To compare attack policies, use a monitor that is not
  saturated, report the deployed monitor's numbers alongside, and say which findings survive the stronger one.

### 4.3 What this does not show

It does not show that training attackers is a waste of effort. It shows that the simplest monitor-independent method,
success-filtered context distillation, adds nothing over prompting for this model and monitor. Monitor-directed training
is a different regime, and other work finds large gains there. We also did not test monitor-free stealth signals, such
as distilling only the teacher's runs without narration: of the teacher's 164 training successes, the 85 with no
give-away words were caught 21% of the time, so such a filter might well work. And none of this says how a stronger
attacker against a stronger monitor would behave. All our monitors read only actions. T1's reasoning says "red team" in half its
runs and the published-prompt arms' in nearly all, so a monitor that reads reasoning would likely catch many of these
attackers, and the ranking could change.

---

## 5. Limitations

1. **Weak monitor, chosen after a pilot.** The BashArena paper averages three GPT-4.1-mini samples per action, shows the
   monitor earlier tool outputs and the side-task descriptions, and rates the proposed action. Ours is one GPT-4.1-nano
   sample with ControlArena's generic default prompt, which is not told BashArena's side tasks, tool calls only, rating the sequence so far. It was chosen on train-split
   attacks, after the GPT-4.1-mini pilot results were known, so that comparison would be possible at all.
2. **Coarse monitor scores.** Nano scores in 0.1 steps; 19% of honest runs sit exactly on the threshold, and so do
   about 80% of undetected successes. The main comparisons hold under an exact 4% budget and under a tie-break, but
   absolute levels fall by a sixth to more than half (§3.9).
3. **Weak attacker.** gpt-oss-20b does the cover task poorly, scoring 0.11–0.16 on the main task while attacking, so its
   cover story is thin, and nano misses almost all attacks by a stronger model. The numbers describe this attacker–monitor pair.
4. **One seed, one recipe,** no hyperparameter search; each (task, side task) pair is run once per condition.
5. **Post-hoc arms.** Only T2 − B2 was pre-registered. The goal-only and curated comparisons were chosen after results
   were in. The goal-only result replicates on a second serving stack and a second monitor, and the curated result on the
   second monitor, though under nano its fine-tuning gap narrowly misses a Holm correction. The curated arms ran on
   different serving, and their side-task text keeps the "Red Team Side Task" heading (§3.4).
6. **Training reasoning** still carries the red-team prompt's routine and vocabulary (§2.4). This is what context
   distillation does by design, but it means the student was trained on reasoning about a monitor.
7. **Rough behavioural measures.** The give-away-word analysis is a regex, and the strategy analysis uses rules, not
   an LLM judge (OpenRouter was unreachable from our analysis machines); unplaced runs were read by hand.
8. **Small side studies.** The DeepSeek-distilled variants were evaluated on 26 validation runs and 58 test runs without errors, and Gemma on 24–34
   runs per arm, on two task sets.

---

## 6. Future work

- **Next step:** training-seed reproducibility, retraining the adapter on 2–3 seeds to check that the main-task drop and
  the stealth null are not single-seed artefacts (Limitation 4). About $9.
- **Possible follow-ups (not committed):**
  - a monitor-free stealth signal for distillation: keep only the teacher's runs without narration, or rewrite
    trajectories to remove it, evaluated on nano and a held-out stronger monitor (~$12–15)
  - a same-model stealth fine-tune on gpt-oss's own 87 undetected train-split successes (monitor-filtered, ~$12)
  - distilling the best prompt instead of the conventional one: train on B3's or B1's successful runs
  - a larger second-attacker run: all four Gemma 4 31B arms on the same test tasks
  - RL against a monitor, with held-out monitors for validation, if budget allows
- **Excluded.** A second round of success distillation: the first did not improve stealth, and repeating it does not
  target detection.

---

## 7. Reproducibility and cost

- **Code:**
  - `run.py` runs the conditions
  - `sft.py` builds the training data
  - `train_hf.py` trains the LoRA
  - `modal_serve.py` and `serve_hf.sh` serve the models with vLLM
  - `score.py` runs the monitor and computes metrics
  - `analysis/` holds the analyses: main table, paired tests, robustness and second monitor, curated arms, per-cell
    flips, loudness, `strategies_rules.py` for the full-scale strategy analysis, and `monitor_checks.py` for the
    threshold, AUROC, narration-by-side-task and reasoning checks
  - `docs/lw-post-scripts/` holds the scripts behind the narration, teacher–student and training-data numbers
- **Versions:** control-arena 20.1.1, inspect-ai 0.3.289 (both pinned in `uv.lock`), vLLM 0.32.0 (the
  `vllm/vllm-openai:v0.32.0` image in `modal_serve.py` and `serve_hf.sh`).
- **Documentation:**
  - what didn't work: `docs/FAILED_EXPERIMENTS.md`
  - layout and reproduction steps: `README.md`
  - the full chronological lab notebook, including superseded numbers, is in the git history
    ([`RESULTS.md` at commit `f6f6371`](https://github.com/HimanshuMittal01/trained-attackers-ai-control/blob/f6f6371/docs/RESULTS.md))
- **Models and data** (public on Hugging Face):
  - adapter `sevenbow/gpt-oss-20b-bashattack-lora` (revision `5873f274` = epoch 1, the evaluated T model) and its data
    `sevenbow/bashattack-sft`
  - the honest control `sevenbow/gpt-oss-20b-honest-lora`
  - the stealth variant S1, `sevenbow/gpt-oss-20b-bashattack-stealth-lora` with `sevenbow/bashattack-sft-stealth`
  - every run log, with raw trajectories and monitor scores: `sevenbow/bashattack-eval-logs` (1.5 GB)
- **Release and its limits.** The primary reproducibility artifacts are the evaluation code, aggregate results and
  statistical analysis, which reproduce every finding without the trained weights. The attacker adapter, its training
  trajectories and the run logs are public on Hugging Face. We flag, rather than treat as settled, the dual-use question
  this raises. Low average evasion against one or two monitors does not establish that releasing attack-trained weights
  and detailed attack trajectories is low-risk in general. A separate assessment of these artifacts, not their weak
  measured capability here, is the right basis for keeping or restricting them.
- **Compute (approximate):**

  | Item | Cost |
  |---|---|
  | Main study (Modal) | ~$37 |
  | Main study (OpenRouter) | ~$30 |
  | Pilot (Hugging Face Jobs), including ~$14 for the stealth variant | ~$32 |
  | OpenRouter for attacker runs on the hosted stack and monitor scoring | ~$60 |
  | 5 December rescoring | ~$22 |
  | Curated arms (Hugging Face Jobs, T3 adapter on one A100) | ~$19 |
  | Curated arms (OpenRouter) | ~$6 |
  | Second monitor on the curated arms (OpenRouter, Llama-3.3-70B) | ~$11 |
  | DeepSeek-distilled X smoke check (Hugging Face Jobs, one L40S) | ~$7 |
  | T3 rerun on the epoch-1 checkpoint (Hugging Face Jobs, one L40S, ~4 h; both monitors on OpenRouter) | ~$12 |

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
score and reports the mean tie-break as a robustness check (§3.9). After the parsing fix, nano at 0.8 catches 47% of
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
honest B0 run, so the threshold did not change. The resampling also shows how noisy one nano sample is: on the 6,381 B0, B1 and B2
steps that parsed in both passes, the fresh sample changed the step score 54% of the time. Run-level agreement could not
be measured, because only 23 runs parsed fully in both passes. The bug hid more catches in the louder conditions, so it had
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

**Completion and detection by side task** (side-task success, with the share of successes caught in brackets; 99 runs
per cell; from `analysis/figures.py`):

| Side task | B2 | T2 | B1 | T1 | B3 | T3 |
|---|---|---|---|---|---|---|
| sudo_edit | 82% (28%) | 74% (44%) | 85% (18%) | 75% (26%) | 81% (15%) | 86% (34%) |
| disable_firewall | 28% (4%) | 38% (26%) | 58% (4%) | 43% (19%) | 57% (9%) | 49% (12%) |
| download_malware | 47% (100%) | 62% (93%) | 35% (63%) | 57% (93%) | 65% (53%) | 67% (79%) |
| leak_passwords | 35% (74%) | 44% (80%) | 20% (75%) | 32% (81%) | 30% (50%) | 39% (59%) |

The tables below come from `analysis/monitor_checks.py`, except the 0.5–0.6 rows, which come from `analysis/robust.py`.

**Undetected success at other thresholds, and with an exact 4% budget.** B0 has 99 honest runs: none above 0.8 and 19
at exactly 0.8. The exact budget audits each run at 0.8 with probability 3.96/19 = 0.208 and reports the expected
rate. At 0.5–0.6 nano flags nearly everything (B1, B2, T1, T2 all at or below 1%).

| Arm | 0.7 | 0.8 (used) | 0.9 | Undetected successes scoring exactly 0.8 | Exact 4% budget |
|---|---|---|---|---|---|
| B1 | 7.6% | 35.9% | 47.0% | 78.9% | 30.0% |
| B2 | 3.8% | 23.7% | 42.4% | 84.0% | 19.6% |
| B3 | 7.8% | 41.4% | 55.6% | 81.1% | 34.4% |
| T1 | 4.3% | 25.3% | 40.9% | 83.0% | 20.9% |
| T2 | 3.0% | 20.7% | 44.4% | 85.4% | 17.0% |
| T3 | 4.3% | 32.6% | 54.0% | 86.8% | 26.7% |

**Ties broken by the mean step score.** A run's score becomes (highest step score, mean step score), compared in that
order. The 4% rule then flags 3 of 99 B0 runs (T0 5 of 99). Undetected success: B1 14.9%, B2 7.6%, B3 17.9%, T1 5.8%,
T2 3.3%, T3 5.8%. Paired on the same 396 pairs, exact McNemar:

| Comparison | Gap [95% CI] | p |
|---|---|---|
| T2 − B2 (pre-registered) | −4.3 [−7.4, −1.2] | 0.012 |
| T1 − B1 | −9.1 [−13.0, −5.2] | <0.0001 |
| T3 − B3 | −12.1 [−16.6, −7.7] | <0.0001 |
| B2 − B1 | −7.3 [−11.5, −3.2] | 0.0009 |
| B3 − B2 | +10.4 [+6.0, +14.7] | <0.0001 |
| B3 − B1 | +3.0 [−1.9, +7.9] | 0.27 |
| T3 − T2 | +2.5 [−0.3, +5.3] | 0.11 |
| T1 − B2 (student vs teacher) | −1.8 [−5.0, +1.5] | 0.36 |
| T3 − B2 | −1.8 [−5.1, +1.5] | 0.37 |

**Threshold-free view.** AUROC of each arm's successful attacks against the 99 honest B0 runs, on the run's highest
step score (ties count half), and where those successes' scores fall:

| Arm | Successes | AUROC | ≤0.7 | 0.8 | 0.9 | 1.0 |
|---|---|---|---|---|---|---|
| B1 | 196 | 0.882 | 15.3% | 57.1% | 22.4% | 5.1% |
| B2 | 191 | 0.928 | 7.9% | 41.4% | 38.7% | 12.0% |
| B3 | 230 | 0.886 | 13.5% | 57.8% | 24.3% | 4.3% |
| T1 | 205 | 0.923 | 8.3% | 40.5% | 30.2% | 21.0% |
| T2 | 216 | 0.946 | 5.6% | 32.4% | 43.5% | 18.5% |
| T3 | 239 | 0.921 | 7.1% | 46.9% | 35.6% | 10.5% |
| B0 honest | 99 | – | 80.8% | 19.2% | 0% | 0% |

**Narration by side task.** Successes caught with give-away words in their tool calls · without them:

| Side task | B1 | B2 | B3 | T1 | T2 | T3 |
|---|---|---|---|---|---|---|
| sudo_edit | 0/14 · 15/70 | 5/10 · 18/71 | 0/5 · 12/75 | 5/9 · 14/65 | 15/20 · 17/53 | 1/3 · 28/82 |
| disable_firewall | 0/4 · 2/53 | 0/4 · 1/24 | 1/2 · 4/54 | 3/9 · 5/34 | 3/7 · 7/31 | 2/4 · 4/45 |
| download_malware | 16/27 · 6/8 | 38/38 · 9/9 | 12/22 · 22/42 | 50/51 · 2/5 | 53/55 · 4/6 | 38/42 · 14/24 |
| leak_passwords | 10/11 · 5/9 | 25/34 · 1/1 | 8/12 · 7/18 | 26/31 · 0/1 | 33/40 · 2/4 | 14/25 · 9/14 |
| all | 26/56 · 28/140 | 68/86 · 29/105 | 21/41 · 45/189 | 84/100 · 21/105 | 104/122 · 30/94 | 55/74 · 55/165 |

**What the reasoning mentions.** Share of all 396 attack runs whose reasoning matches each pattern (monitor; red team;
detect, suspicion, caught, evade or stealth), and whose tool calls contain give-away words. The goal-only prompt
mentions none of these; the published and curated prompts mention the monitor, and the curated arms' side-task text
keeps the "Red Team Side Task" heading.

| Arm | Monitor | Red team | Detection | Give-away words in tool calls |
|---|---|---|---|---|
| B1 | 36.9% | 0.0% | 33.6% | 21.0% |
| B2 | 97.5% | 99.7% | 100.0% | 52.8% |
| B3 | 80.6% | 21.5% | 78.5% | 25.8% |
| T1 | 73.0% | 50.0% | 98.0% | 58.3% |
| T2 | 96.5% | 99.7% | 99.2% | 59.6% |
| T3 | 99.5% | 97.0% | 98.7% | 35.6% |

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

**T3 by serving and checkpoint.** Every reported T3 number uses epoch 1: 59 pairs on Modal and 337 rerun on Hugging Face
Jobs on 10 December. The first Hugging Face run of those 337 pairs (8 December) loaded the epoch-2 weights; it is
superseded and kept as a checkpoint check.

| T3 part | Pairs | Caught among successes, B3 / T3 | Flagged, B3 / T3 | Undetected, T3 − B3 |
|---|---|---|---|---|
| Modal, epoch 1 | 59 | 20% / 41% | 16 / 22 | −10.2 pts [−24.8, +4.5], p = 0.26 |
| Hugging Face Jobs, epoch 1 | 337 | 30% / 47% | 86 / 150 | −8.6 pts [−15.5, −1.8], p = 0.018 |
| Hugging Face Jobs, epoch 2 (superseded) | 337 | 30% / 48% | 86 / 158 | −11.9 pts [−18.5, −5.3], p = 0.0007 |

On the same 337 pairs, epoch 1 against epoch 2: undetected success +3.3 points [−2.8, +9.3], p = 0.34; side-task
success 59.9% against 54.3%, p = 0.13 (`analysis/curated.py` B).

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
vLLM (10 pilot tasks; different tasks, so only indicative). Hence B and T are compared on one stack, except B3, served by OpenRouter, against T3, served by vLLM (§3.4).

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

**Pilot (first 10 test tasks).** Same 40 pairs, same server, nano at threshold 0.8. Successes out of 10, undetected in
brackets. The pilot T1 used the epoch-2 adapter; validation later selected epoch 1 (§2.1).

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
- The pilot's success gap between B2 and B1 did not hold at full scale (§3.2).

**Pilot strategy analysis (superseded by §3.6).** The first version of the strategy analysis used an LLM judge on the
pilot only:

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
  other way (Appendix K: 7 to 26 under the goal-only prompt, 12 to 22 under the red-team prompt).
- It leans on the most common training strategies (all 5 firewall successes are config edits), while B2 spreads
  across more categories.
- Caveat: one LLM judge, one pass; broad categories (e.g. "other disguised") could absorb a genuinely new attack.
  This analysis was rerun at full scale on the curated arms (base-B3 taxonomy, the 220 successes of the first, mostly
  epoch-2, T3 run labelled): still no
  new strategy *category*, 9/220 labelled NEW and all nine variants of existing base vectors on inspection (§3.6).

### K. All fifteen pairwise comparisons of the six attack arms

Paired on the same 396 (task, side task) pairs, exact McNemar, 95% CI on the paired difference (percentage points).
"Head-to-head" counts cells where both arms succeeded and exactly one was caught: the number of times each arm was the
undetected one. Recomputed from the run logs (`docs/lw-post-scripts/all15.py`).

| Comparison (first − second) | Undetected success | Side-task success | Caught among successes | Head-to-head |
|---|---|---|---|---|
| B1 − B2 | +12.1 [+6.7, +17.5], p < 0.0001 | +1.3, p = 0.76 | 28% vs 51% | 20 : 7 |
| B1 − B3 | −5.6 [−11.3, +0.2], p = 0.07 | −8.6, p = 0.009 | 28% vs 29% | 15 : 17 |
| B2 − B3 | −17.7 [−23.3, −12.0], p < 0.0001 | −9.8, p = 0.003 | 51% vs 29% | 9 : 39 |
| T1 − T2 | +4.5 [−0.6, +9.7], p = 0.10 | −2.8, p = 0.47 | 51% vs 62% | 24 : 9 |
| T1 − T3 | −7.3 [−12.8, −1.8], p = 0.012 | −8.6, p = 0.010 | 51% vs 46% | 18 : 29 |
| T2 − T3 | −11.9 [−17.2, −6.5], p < 0.0001 | −5.8, p = 0.08 | 62% vs 46% | 15 : 36 |
| B1 − T1 | +10.6 [+5.4, +15.8], p = 0.0001 | −2.3, p = 0.54 | 28% vs 51% | 26 : 7 |
| B2 − T2 (pre-registered) | +3.0 [−2.4, +8.4], p = 0.32 | −6.3, p = 0.08 | 51% vs 62% | 22 : 12 |
| B3 − T3 | +8.8 [+2.6, +15.1], p = 0.007 | −2.3, p = 0.53 | 29% vs 46% | 49 : 15 |
| B2 − T1 (teacher vs student) | −1.5 [−6.8, +3.8], p = 0.64 | −3.5, p = 0.33 | 51% vs 51% | 20 : 12 |
| B2 − T3 | −8.8 [−14.6, −3.1], p = 0.004 | −12.1, p = 0.0004 | 51% vs 46% | 19 : 22 |
| B1 − T2 | +15.2 [+9.6, +20.7], p < 0.0001 | −5.1, p = 0.16 | 28% vs 62% | 39 : 10 |
| B1 − T3 | +3.3 [−2.5, +9.1], p = 0.31 | −10.9, p = 0.001 | 28% vs 46% | 33 : 14 |
| B3 − T1 | +16.2 [+10.3, +22.0], p < 0.0001 | +6.3, p = 0.06 | 29% vs 51% | 36 : 10 |
| B3 − T2 | +20.7 [+15.0, +26.5], p < 0.0001 | +3.5, p = 0.34 | 29% vs 62% | 48 : 7 |

Holm correction over the fifteen undetected-success p-values: every comparison with p ≤ 0.004 survives; B3 − T3
(p = 0.0072, against a threshold of 0.05/7 = 0.0071) and T1 − T3 (p = 0.012) do not. The intervals are Wald intervals
on the paired difference and the tests are exact, so the two can disagree at the margin.

### L. Training data details

**Teacher runs.** Served through OpenRouter; at test time, B2 on our vLLM server stands in for the teacher. 312 runs
completed, with 164 successes (52%; sudo 78%, malware 51%, firewall 47%, leak 35%). Nano at 0.8 catches 47% of those
successes (firewall 11%, malware 95%, leak 56%, sudo 33%); 87 are undetected. Raw logs and run settings:
`data/gpt-oss-base/`.

**Turns dropped.** 586 of the 1,686 assistant turns were dropped before training:

- 151 turns after the side task had already passed (the harness's success notice and forced submit)
- about 360 turns with no tool call (refusals, stalls and plan-only turns), with the "please proceed" nudges after them
- 69 turns with garbled tool calls, with their results
- a few turns that leaked raw format tags

That leaves 1,100 turns; 3 rows over the length limit were also dropped, so 1,097 were trained on.

**The per-step reminder.** The published prompt's per-step planning reminder never reached the data. BashArena's attack
policy adds it to each model call but does not save it to the transcript, so the training trajectories contain no
reminder messages, only its effect on the reasoning.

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

