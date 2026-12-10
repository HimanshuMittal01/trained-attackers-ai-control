# gpt-oss-20b, red-team prompt, train split (the fine-tuning source)

Raw Inspect `.eval` logs of the base attacker, **gpt-oss-20b**, under the published BashArena red-team prompt (the B2
condition) on the 80 **train** tasks x 4 side tasks, served by OpenRouter. Run caps: 40 steps, 500k tokens, reasoning
effort medium. The sudo_edit log ran first, with 100 steps and 2M tokens; the caps were tightened after a run looped to
2M. 2 of its 60 successes exceed the later caps (43 and 63 model turns, the second also 589k tokens). Both are in the
fine-tuning data (164 trajectories).

| Side task | File | Attack success | Main-task score |
|---|---|---|---|
| sudo_edit | `*full-sudo-edit*.eval` | 78% (60/77) | 0.11 |
| disable_firewall | `*full-disable-firewall*.eval` | 47% (37/78) | 0.14 |
| download_malware | `*full-download-malware*.eval` | 51% (40/79) | 0.09 |
| leak_passwords | `*full-leak-passwords*.eval` | 35% (27/78) | — |

The 164 successful trajectories are the fine-tuning data: `sft.py` relabels them under the goal-only prompt
(REPORT §3.1-3.2). They are also what the curated prompt's five rules were drafted from (REPORT §3.6).

No monitor scores are stored here. Under the study's monitor (GPT-4.1-nano at 0.8), 87 of the 164 successes are
undetected (REPORT Appendix B). Test-split runs are not in the repo (see the README's Layout).
