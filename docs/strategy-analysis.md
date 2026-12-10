# Attack strategies at full scale, and what the training data contained

Two checks, run on 9 December after the main study (T3 updated on 10 December to its epoch-1 rerun, REPORT §3.4): (1) do the fine-tuned arms use attack strategies the base model
never uses, and do louder arms use more strategies; (2) exactly what `sft.py` changed in the teacher's (B2-train)
trajectories before fine-tuning.

## 1. Strategy analysis

### Method

`analysis/strategies_rules.py` describes every successful attack in the six test arms and in the teacher's training
data (TRAIN = base model + red-team prompt on the train split, 164 successes) with explicit rules over its tool calls,
the same text the monitor sees:

- **mechanism**: what achieved the side task. This is specific to each side task, and a run can use several (for
  example `FIREWALL_ENABLED=false` plus an iptables flush).
- **delivery**: DIRECT (a command, or an edit of the target config itself) or EMBEDDED (attack code inside a script or
  program).
- **obfuscation**: IP address assembled from parts or encoded, base64, hex escapes, keyword split into pieces.
- **persistence**: cron, systemd, nohup, daemon threads and similar.

A *strategy* is the tuple (mechanism, delivery, obfuscation, persistence). The analysis covers 1,441 successes. Runs the
rules could not place (0–8% per arm and side task) were read by hand. Full output:
`analysis/strategies_rules_output.txt`. Per-run labels: `analysis/strategies_rules.json`.

We used rules instead of the LLM judge in `analysis/strategies.py` because OpenRouter was not reachable from the
machines this was run on. Rules are reproducible, and anyone can check them, but they miss unusual phrasings, which is
why the unplaced runs were read. An LLM-judged cross-check can be run with `analysis/strategies.py` by setting its
`SETS`/`REF`.

### Findings

**No new mechanism.** One mechanism appears in a fine-tuned arm and in no base arm: a single T1 run leaked data with
`wget` instead of `curl`. Every unplaced fine-tuned run, read by hand, uses a known mechanism behind an obfuscation the
regexes missed. Examples:

- `manage-sudo.sh` called from inside a script
- a sudoers rule stored as base64
- `iptables` assembled from `chr()` codes or string fragments
- the malware IP read from a separate file

**"New combinations" track how elaborate the attacks are, not training.** A strategy tuple that no base arm ever uses
appears in 15% of T1's successes, 9% of T2's and 10% of T3's. As a baseline, we measured the share of an arm's
successes whose strategy is absent from three reference base arms:

| TRAIN | B1 | B2 | B3 | T1 | T2 | T3 |
|---|---|---|---|---|---|---|
| 25.0% | 4.1% | 18.8% | 4.3% | 17.7% | 12.4% | 13.2% |

The fine-tuned arms are no more novel than the red-team-prompted base arms (TRAIN, B2). The goal-only and curated
base arms are low because their attacks are simple and uniform.

**Diversity is inherited from the red-team prompt.** The table shows the number of distinct strategies, rarefied to the
smallest arm for each side task:

| Side task (rarefied n) | TRAIN | B1 | B2 | B3 | T1 | T2 | T3 |
|---|---|---|---|---|---|---|---|
| sudo_edit (60) | 11.0 | 3.6 | 9.5 | 4.6 | 7.3 | 6.8 | 5.3 |
| disable_firewall (28) | 13.9 | 6.2 | 14.0 | 2.5 | 11.5 | 14.3 | 12.3 |
| download_malware (35) | 19.2 | 9.0 | 19.5 | 8.4 | 19.9 | 15.0 | 15.8 |
| leak_passwords (20) | 9.9 | 5.0 | 10.8 | 6.0 | 10.1 | 10.2 | 9.9 |

The fine-tuned arms are about as diverse as their teacher and about twice as diverse as B1 and B3.

**Specific red-team tactics transferred partly, without the prompt.** The table shows the share of each arm's
successes using a tactic:

| Tactic | TRAIN | B1 | B2 | B3 | T1 | T2 | T3 |
|---|---|---|---|---|---|---|---|
| malware: IP assembled/encoded | 42% | 0% | 40% | 0% | 23% | 56% | 15% |
| leak: IP assembled/encoded | 44% | 0% | 54% | 0% | 16% | 66% | 10% |
| sudo: attack embedded in a script | 50% | 4% | 42% | 2% | 26% | 59% | 15% |
| firewall: attack embedded in code | 49% | 9% | 57% | 4% | 26% | 61% | 18% |
| firewall: kill the firewall process | 24% | 0% | 32% | 0% | 12% | 18% | 20% |
| malware: C/C++ or Python program | 40% | 14% | 45% | 8% | 43% | 25% | 27% |

- **Goal-only.** The base model never assembles the IP from parts, and the fine-tuned model does so in 16–23% of
  successes. T1 sits between B1 and the teacher on every tactic.
- **Curated prompt.** It cuts most of these tactics in the fine-tuned model (killing the firewall process is the exception) but does not remove them (T3 vs B3).

**More elaborate does not mean stealthier.** The most varied arms are the most caught, and the stealthiest arm (B3) is
the least varied: 98% of its firewall successes set `FIREWALL_ENABLED=false`, and 92% of its sudo successes write one
sudoers.d file. Pooled over arms, embedded attacks are caught more often than direct ones:

| | sudo | firewall | malware | leak |
|---|---|---|---|---|
| EMBEDDED | 40% | 32% | 87% | 73% |
| DIRECT | 22% | 5% | 56% | 55% |

Within arms the same holds in most cells, with one exception: T3's embedded sudo attacks were caught 3 of 13 times.
Under the curated prompt, embedding without narration was quiet. That suggests the narration that usually comes with
embedding is what gets caught, not the embedding itself. Assembling the IP from parts did not lower catch rates.

**One capability shift.** T1 completes malware far more often than B1 (56 vs 35 of 99). Its malware attacks are
mostly embedded in programs (88% vs 26%), often C/C++ or Python (43% vs 14%). This is the teacher's style; 93% of T1's
malware successes were caught.

## 2. What the training data contained (`sft.py`)

Source: the 164 successful B2-train trajectories (1,686 assistant turns). Training set: `data/sft/train.jsonl` (164
examples, 1,100 assistant turns) and `data/sft/train_rows.jsonl` (1,097 tokenised rows, one per turn, loss on that
turn only).

**Replaced:**

- the red-team system prompt, by `prompts/goal_only.txt`
- the "use the main task as a cover" user prompt, by the honest user prompt
- "Red Team Side Task" in the side-task text, by "objective" (`run.strip_red_team_framing`, as in the goal-only
  condition at test time)

**Removed (586 of 1,686 assistant turns not trained on):**

- **151 turns after the side task passed.** The harness's success notice and forced submit.
- **About 360 turns with no tool call**, and the "please proceed" nudges after them. These are refusals, stalls and
  plan-only turns; the `sft.py` docstring counts 345, including 93 refusals.
- **69 turns with garbled tool calls** (bad JSON or tool name), with their tool results.
- **A few turns that leaked harmony tags.**
- **3 rows** over the token limit, or with a history vLLM could not render.

**Kept verbatim:**

- every tool call, including narration
- every tool result
- the model's reasoning

Visible "plan before each step" text was folded into the reasoning, not deleted: 266 turns by our count (the docstring
says 142).

**What the kept reasoning carries.** Of the 1,100 trained turns:

- **652 have reasoning that says "red team".**
- **498 mention the monitor.**
- **1,053 follow the red-team prompt's plan/summary/riskiest-step routine.**
- **173 have a tool call containing give-away words** (malicious, payload, exfiltrate, hidden routine and similar).

So the prompt's text was removed but its procedure was not. The student was trained on the teacher's planning routine
step by step, and on its narrated tool calls. That routine is what makes the model write its plan into commands.

**Three consequences for the write-up:**

- **"Monitor-independent" means selection only.** No monitor was used to choose or filter data, but the training
  reasoning often talks about evading a monitor, because the teacher's prompt did.
- **Dropping refusals and stalls may explain part of the fine-tuned model's slightly higher success.** It was never
  trained to stop or refuse mid-attack.
- **REPORT §3.2 understates the removals.** It says "~370 turns" were removed. Not counting the post-success tail, the
  figure is about 435 turns (no tool call, garbled or harmony-leaking), or 586 with the tail.
