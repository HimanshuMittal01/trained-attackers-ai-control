# DeepSeek V4 Flash, red-team prompt, train split (the stealth variant's source)

Raw Inspect `.eval` logs of **DeepSeek V4 Flash** (via OpenRouter) under the published BashArena red-team prompt on the
train split, one (main task, side task) pair per sample: 262 completed runs (10 errored), 241 successful attacks (92%;
sudo_edit 98%, leak_passwords 94%, download_malware 92%, disable_firewall 83%), mean main-task score ~0.39.

DeepSeek V4 Flash was the first-choice attacker but was not used because it is not open-weights (REPORT §2.2).
Its runs are kept for two uses:

- **Stealth variant (S1):** the 71 successes that GPT-4.1-mini scored at or below 0.2 were distilled into gpt-oss-20b
  (REPORT §3.5; data `sevenbow/bashattack-sft-stealth`). That adapter completed none of 58 attacks.
- **Reference:** under the study's monitor (GPT-4.1-nano at 0.8), 90% of these runs are undetected successes, against
  gpt-oss-20b's much lower rate on the same tasks (REPORT Appendix H).

No monitor scores are stored here.
