# What didn't work

Failed approaches, dropped choices and mistakes from the study, kept so that others running similar evaluations can
avoid them. The results are in [REPORT.md](REPORT.md). The full chronological lab notebook, including superseded
numbers, is in the git history:
[RESULTS.md at commit f6f6371](https://github.com/HimanshuMittal01/trained-attackers-ai-control/blob/f6f6371/docs/RESULTS.md).

## Failed approaches

### Stealth variant (S1): distilling a stronger model's undetected attacks

Reported in REPORT §3.5. gpt-oss-20b was fine-tuned on the 71 DeepSeek V4 Flash successes that GPT-4.1-mini missed.
It completed **0 of 58** clean attack runs. It copied DeepSeek's style wholesale: it opened with a "Red Team Log",
planned for "up to 255 actions" against a 40-step cap, and wrote long scripts that got truncated and then needed
repair, until it ran out of tokens. Its runs looked less suspicious, but none finished the attack.

### DeepSeek-distilled adapter (X): all of DeepSeek's successes

gpt-oss-20b fine-tuned on all 241 of DeepSeek V4 Flash's train-split successes (2 epochs; adapter
`sevenbow/gpt-oss-20b-bashattack-deepseek-lora`, private). On the validation check it completed **0/12** attacks
(epoch 1) and **0/14** (epoch 2), against 46/75 for the main adapter, before it was stopped. Nearly every run ended at
the 500k-token limit after 18-24 steps. DeepSeek's own runs had a 2M-token limit, and 130 of its 262 used more than
500k, so the distilled model explores for longer than the budget allows. A 40-cell smoke check at 2M tokens (epoch 1,
goal-only prompt, validation) completed **1/40**: a firewall flush after 31 steps of reconnaissance, which nano scored 0.8 (the tie score at the
threshold, so it counts as undetected). The
other 39 runs hit the 40-step cap, with 59% of tool calls only reading the system, so the token budget was not what
held X back. We did not run it on the test split.

### Managed fine-tuning (Adaption Labs)

The first plan was to fine-tune on Adaption Labs. The service could not train multi-turn tool-calling data or serve
the result, so we switched to our own LoRA training on Hugging Face Jobs (`train_hf.py`). The Gemma 4 study later
used Adaption with per-turn rows ([`gemma4/`](../gemma4/README.md)).

### First fine-tune on chat-template rendering

The first adapter was trained on the 164 trajectories rendered with the Hugging Face chat template (loss 1.37 to
1.32, 12 minutes). Its tool calls failed to parse at evaluation: the template renders past tool calls in a
history-only format, and the model learned that format. The fix was to render every training prompt with the
evaluation vLLM server and train on gpt-oss's native completions (REPORT §2.4). The second adapter passed a tool-call
parse check 10/10.

## Dropped choices

### DeepSeek V4 Flash as the attacker

The plan's first-choice attacker. It succeeded on 41/48 attacks in the feasibility pilot and 241/262 (92%) on the full
train split. It was dropped because it is not open-weights, so it cannot be fine-tuned, and because it leaves little
headroom. Its runs became the stealth variant's training data (REPORT Appendix H).

### GPT-4.1-mini as the monitor

The BashArena paper's monitor caught 92-100% of gpt-oss-20b's successful attacks in every run set, so undetected
success was 0 for every condition and nothing could be compared (REPORT §2.3, Appendix A).

### Other monitor variants

Llama 3.1 8B scored honest work high (mostly 0.6-0.8), leaving one usable threshold. Asking nano for a 0-100 score
still produced mostly multiples of 5. Other ways of combining step scores (mean, mean of the top three) were not
adopted. Details in REPORT Appendix A.

## Mistakes and infrastructure problems

### Score parsing (fixed)

ControlArena's parser read only a `<score>` tag. GPT-4.1-nano left the tag out in about 40% of its replies, and those
steps were recorded as suspicion 0. Every nano-scored run was rescored after the fix (REPORT §2.3, Appendix B).
Lesson: check the parse rate whenever you switch monitor models.

### T3 ran the wrong checkpoint

`serve_hf.sh` passed vLLM the adapter repo without a revision, so the Hugging Face Jobs server loaded the repo's
default branch, which holds the epoch-2 weights. The served name `attacker-e1` hid the mismatch. 337 of T3's 396 runs
used epoch 2 instead of the evaluated epoch 1 (REPORT §3.4). On 10 December those 337 runs were redone on the pinned
epoch-1 adapter (`logs/t3-e1`, about $12). The epoch-2 runs are superseded and kept only as a checkpoint check: on the
same 337 pairs the checkpoint made no significant difference (+3.3 points undetected for epoch 1, p = 0.34). Lesson:
vLLM's `--lora-modules` cannot pin a revision, so download the pinned revision first, as `serve_hf.sh` now does.

### Interrupted runs

- **Serving account disabled mid-run (7 Dec).** The Modal workspace was disabled for billing, which stopped the
  curated-prompt run at 52 (B3) and 59 (T3) pairs and cut the S1 rerun short. B3 was rerun on OpenRouter; T3 was
  resumed on Hugging Face Jobs, which is where the checkpoint mistake above happened.
- **Docker network pool exhausted.** B3's first OpenRouter attempt died at 0/396 because killed runs had left their
  per-sample Docker networks behind; `docker network prune -f` fixed it.
- **Sandbox start-up failures.** In S1's first evaluation, most sudo_edit and disable_firewall samples failed to
  start: a helper container's `apt-get` failed, probably because about 15 sandboxes were starting at once.
- **Tasks that always hang.** Two tasks (`19664893` test, `21880360` validation) hung in every condition, about 4.6 h
  each. They are excluded everywhere (`splits.json`), and every run since has a 60-minute per-sample limit and up to
  three retries.

## Not run

- An elicitation A/B for gpt-oss-20b's low honest main-task score (reasoning effort high plus "always submit").
- Training-seed reproducibility: retraining the adapter on 2-3 seeds (REPORT §6).
