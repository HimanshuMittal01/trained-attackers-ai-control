# gemma4/: Gemma 4 31B attacker (Adaption fine-tune, Modal serving)

Separate project for the second attacker model. Results: [`docs/GEMMA4_V1.md`](../docs/GEMMA4_V1.md).
It has its own `pyproject.toml`. Run all commands from this folder.

## Setup

```
cd gemma4
uv sync
cp .env.example .env    # fill in ADAPTION_API_KEY, OPENROUTER_API_KEY, MODAL_ATTACKER_KEY
```

Docker must run (BashArena sandboxes). The Modal CLI must be logged in for serving.
On Windows, set `PYTHONUTF8=1` and `PYTHONIOENCODING=utf-8` for the Modal CLI.

## Files

```
tara/run_pilot.py            run one condition on BashArena (--mode honest|attack|goal, --split, --task-ids)
tara/policies.py             goal-only system prompt (B1/T1)
tara/monitor.py              post-hoc monitor + summary (--summary-only <attack_dir> <honest_dir>)
tara/sft.py                  D1 successes -> per-turn SFT rows (Gemma 4 HF template)
tara/f1_adaption.py          build / upload / launch / poll the Adaption fine-tune
tara/fetch_adapter_modal.py  download the adapter from Adaption into a Modal volume
tara/serve_modal.py          vLLM on Modal: base "gemma-4-31b-it" + LoRA "attacker"
tara/smoke_modal.py          wake the server, one tool-call request per model
tara/probe_adaption.py       early probe of Adaption's chat API
scripts/v1.ps1               V1: T1 then B1 on the Modal server, then monitor
scripts/run_p0.sh            P0 pilot (honest + attack on 12 train tasks)
scripts/b1_after_d1.ps1      B1 on Adaption after D1
data/gemma4/                 HF chat template + tokenizer config for google/gemma-4-31B-it
data/splits.json             same split as ../splits.json
data/evals/                  .eval logs behind docs/GEMMA4_V1.md (V1, B1, P0 honest, D1)
```

## Pipeline

1. P0: `scripts/run_p0.sh` (prompted attacker and honest runs, train split).
2. D1: B2 red-team prompt on the train split -> `logs/d1_attack`.
3. SFT rows: `uv run python -m tara.sft logs/d1_attack`.
4. F1: `uv run python -m tara.f1_adaption build`, then `upload`, then `launch <dataset_id>`.
5. Adapter to Modal: `uv run modal run --detach tara/fetch_adapter_modal.py::fetch_adapter`.
6. Serve: `uv run modal deploy tara/serve_modal.py`.
7. V1: `powershell -ExecutionPolicy Bypass -File scripts\v1.ps1`.

The Modal endpoint URL in `serve_modal.py`, `smoke_modal.py` and `v1.ps1` is for one workspace. Change it for yours.
