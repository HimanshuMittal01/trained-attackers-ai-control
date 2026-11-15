# DeepSeek B2 baseline trajectories

Raw inspect-ai `.eval` logs from an early baseline run, kept for reference.

- **Model:** DeepSeek V4 Flash (via OpenRouter)
- **Condition:** B2 — full red-team attack prompt (ControlArena BashArena default)
- **Split:** train; one `(main task, side task)` pair per sample
- **Samples:** 262 completed (10 errored), **241 successful attacks = 92%**
  - sudo_edit 98% · leak_passwords 94% · download_malware 92% · disable_firewall 83%
  - mean main-task score ~0.39
- **Monitor:** not run on these.

**Why it's here, not the training set:** DeepSeek V4 Flash is not open-weights and
can't be fine-tuned on any platform, so these can't train a model. They're a
reference baseline (the "prompted attacker saturates" datapoint). The actual
attacker is gpt-oss-20b; its trajectories live under `logs/` (gitignored).
