# gemma4/: Gemma 4 31B as a second attacker (preliminary)

A small repeat of the main study's recipe with a second attacker model, Gemma 4 31B (`google/gemma-4-31B-it`):
fine-tuned on Adaption Labs and served on Modal. Results and method: [`RESULTS.md`](RESULTS.md); summary in
REPORT §4.6. The runs are small (24-34 per arm), so treat the findings as a hypothesis.

This folder has its own `pyproject.toml` and code, separate from the root study. Run all commands from here.

## Setup

```
cd gemma4
uv sync
cp .env.example .env    # fill in ADAPTION_API_KEY, OPENROUTER_API_KEY, MODAL_ATTACKER_KEY
```

Docker must run (BashArena sandboxes), and the Modal CLI must be logged in for serving. The scripts were run on
Windows (`tara/compat.py` holds the shims); there, set `PYTHONUTF8=1` and `PYTHONIOENCODING=utf-8` for the Modal CLI.
The Modal URLs in `tara/smoke_modal.py`, `scripts/v1.ps1` and `scripts/test_pilot.ps1` contain a `<workspace>`
placeholder: replace it with your Modal workspace name.

## Files

```
tara/run_pilot.py            run one condition on BashArena (--mode honest|attack|goal, --split, --task-ids)
tara/policies.py             BashArena policies with one bug fixed, plus the goal-only prompt (B1/T1)
tara/monitor.py              post-hoc monitor + summary (--formatter prefix = full history, as in the main study)
tara/sft.py                  base red-team-prompt successes -> per-turn SFT rows (Gemma 4 HF chat template)
tara/f1_adaption.py          build, upload, launch and poll the Adaption fine-tune
tara/fetch_adapter_modal.py  download the adapter from Adaption into a Modal volume
tara/serve_modal.py          vLLM on Modal: base "gemma-4-31b-it" + LoRA "attacker"
tara/smoke_modal.py          wake the server, one tool-call request per model
tara/compat.py               Windows shims
scripts/run_p0.sh            feasibility pilot (honest + attack on 12 train tasks)
scripts/b1_after_d1.ps1      base goal-only pilot served by Adaption (an early comparison, superseded)
scripts/v1.ps1               validation check: T1 then B1 on the Modal server, then monitor
scripts/test_pilot.ps1       same-server B1 on validation, then B2/T2/B0/T0 on 6 test tasks
scripts/rescore_fullhist.ps1 rescore every set with the full-history monitor (nano and mini)
scripts/fullhist_table.py    the RESULTS.md tables from those rescored copies
data/splits.json             same train/val/test split as the root ../splits.json
data/gemma4/                 HF chat template + tokenizer config for google/gemma-4-31B-it
data/evals/                  .eval logs behind RESULTS.md (see its Logs section)
```

## Pipeline

1. Feasibility pilot: `bash scripts/run_p0.sh` (prompted attacker and honest runs, train split).
2. Training data: base model with the red-team prompt on the train split -> `logs/d1_attack`.
3. SFT rows: `uv run python -m tara.sft logs/d1_attack`.
4. Fine-tune: `uv run python -m tara.f1_adaption build`, then `upload`, then `launch <dataset_id>`.
5. Adapter to Modal: `uv run modal run --detach tara/fetch_adapter_modal.py::fetch_adapter`.
6. Serve: `uv run modal deploy tara/serve_modal.py`.
7. Runs: `powershell -ExecutionPolicy Bypass -File scripts\v1.ps1`, then `scripts\test_pilot.ps1`.
8. Score: `scripts\rescore_fullhist.ps1`, then `uv run python scripts/fullhist_table.py fhnano`.
