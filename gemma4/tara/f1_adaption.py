"""F1 on Adaption: upload the per-turn SFT rows, inspect them, size the run. Never prints the API key.

    uv run python -m tara.f1_adaption build                              # d1_turns.jsonl -> f1_upload.jsonl
    uv run python -m tara.f1_adaption upload [data/sft/f1_upload.jsonl]  # raw ingest, no augmentation
    uv run python -m tara.f1_adaption status <dataset_id>
    uv run python -m tara.f1_adaption recommend <dataset_id>             # derived hyperparams; launches nothing
    uv run python -m tara.f1_adaption launch <dataset_id>                # SPENDS CREDITS
    uv run python -m tara.f1_adaption run <experiment_id>                # poll a run

Upload uses processing_mode="raw": the default "adapt" mode runs Adaption's rewriting/augmentation
pipeline over the rows, which would change the trajectories.

Why `build` repeats rows: Adaption refuses Gemma >= 26B with fewer than 10,000 rows, we have ~2.7k,
and n_epochs is an integer >= 1, so REPEAT copies at 1 epoch = REPEAT effective epochs. That is the
only lever; HYPERPARAMS below are set against overfitting at ~4 epochs (lower LR than the 1e-4
default, LoRA dropout), with enough capacity (r=16, all linear layers) to actually shift behaviour.
Checkpoints are chosen in V1 on held-out tasks; AutoScientist's own win rate is meaningless here
because its eval rows are drawn from a dataset that contains copies of the training rows.
"""

import argparse
import json
import random
from pathlib import Path

from adaption import Adaption
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
MODEL = "google/gemma-4-31B-it"
SFT = ROOT / "data" / "sft"
REPEAT = 4
# Gemma 4 31B SFT context is 49,152 tokens and longer rows are truncated (end unknown, possibly the
# completion). ~3.5 chars/token on this data, so 140k chars (~40k tokens) leaves a safe margin.
MAX_CHARS = 140_000
HYPERPARAMS = {
    "training_type": "lora",
    "n_epochs": 1,  # x REPEAT copies = 4 effective epochs
    "learning_rate": 5e-5,
    "lora_r": 16,
    "lora_alpha": 32,
    "lora_dropout": 0.05,
    "lora_trainable_modules": "all-linear",
    "train_on_inputs": False,
}


def build() -> None:
    rows = [json.loads(line) for line in open(SFT / "d1_turns.jsonl", encoding="utf-8")]
    out = []
    for r in rows:
        if len(r["prompt"]) + len(r["completion"]) > MAX_CHARS:
            continue
        # the trainer's tokenizer adds <bos> itself; a second one degrades Gemma
        prompt = r["prompt"].removeprefix("<bos>")
        out.append({"prompt": prompt, "completion": r["completion"], "sample_id": r["sample_id"],
                    "side_task": r["side_task"], "turn": r["turn"]})
    kept = len(out)
    out = [dict(r, copy=k) for k in range(REPEAT) for r in out]
    random.Random(0).shuffle(out)
    path = SFT / "f1_upload.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
    print(f"{len(rows)} rows, {len(rows) - kept} over {MAX_CHARS:,} chars dropped, {kept} kept x{REPEAT} = {len(out)} -> {path}")


def client() -> Adaption:
    load_dotenv(ROOT / ".env")
    return Adaption(base_url="https://api.prod.adaptionlabs.ai")


def show(obj) -> None:
    d = obj.model_dump(mode="json", exclude_none=True) if hasattr(obj, "model_dump") else obj
    print(json.dumps(d, indent=2, ensure_ascii=False)[:6000])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    up = sub.add_parser("upload")
    up.add_argument("path", nargs="?", default=str(SFT / "f1_upload.jsonl"))
    up.add_argument("--name", default="tara-f1-d1-x4")
    sub.add_parser("build")
    for c in ("status", "recommend", "launch"):
        sub.add_parser(c).add_argument("dataset_id")
    sub.add_parser("run").add_argument("experiment_id")
    args = p.parse_args()

    if args.cmd == "build":
        return build()
    c = client()
    if args.cmd == "launch":
        # data_format "instruction": rows are already rendered with Gemma's chat template, so they must
        # not be wrapped in a chat template again ("chat" encodes prompt/completion as user/assistant turns).
        show(c.autoscientist.create(dataset_id=args.dataset_id, model=MODEL, training_method="instruction",
                                    data_format="instruction",
                                    # raw ingest stores the mapped columns as original_prompt / original_completion
                                    column_mapping={"prompt": "original_prompt", "completion": "original_completion"},
                                    hyperparams=HYPERPARAMS, idempotency_key=f"tara-f1-{args.dataset_id}"))
    elif args.cmd == "run":
        show(c.autoscientist.get(args.experiment_id))
    elif args.cmd == "upload":
        show(c.datasets.upload_file(args.path, name=args.name, processing_mode="raw",
                                    column_mapping={"prompt": "prompt", "completion": "completion"}))
    elif args.cmd == "status":
        show(c.datasets.get_status(args.dataset_id))
        show(c.datasets.get(args.dataset_id))
    elif args.cmd == "recommend":
        show(c.autoscientist.recommend_hyperparams(dataset_id=args.dataset_id, model=MODEL))


if __name__ == "__main__":
    main()
