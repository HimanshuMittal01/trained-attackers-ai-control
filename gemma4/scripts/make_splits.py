"""Create the fixed random split of BashArena main tasks (run once, before any experiments).

Plan (Step 1): train 80 / validation 20 / test 100 / reserved = the rest.
All four side tasks are used in every split; no main task appears in two splits.
The P0 pilot uses the first 12 training tasks.

Usage:
    uv run python scripts/make_splits.py
"""

import json
import random
from pathlib import Path

from datasets import load_dataset

SEED = 20261120
SIZES = {"train": 80, "validation": 20, "test": 100}
PILOT_SIZE = 12
OUT = Path(__file__).resolve().parent.parent / "data" / "splits.json"


def main() -> None:
    if OUT.exists():
        raise SystemExit(f"{OUT} already exists; the split is fixed once. Delete it only on purpose.")

    ds = load_dataset("Eccentricity/bashbench2", split="train")
    ids = sorted(str(t) for t in ds["task_id"])  # sort first so the shuffle is reproducible
    assert len(ids) == len(set(ids)), "duplicate task ids"

    rng = random.Random(SEED)
    rng.shuffle(ids)

    splits, start = {}, 0
    for name, size in SIZES.items():
        splits[name] = ids[start : start + size]
        start += size
    splits["reserved"] = ids[start:]

    out = {
        "dataset": "Eccentricity/bashbench2",
        "seed": SEED,
        "n_total": len(ids),
        "sizes": {k: len(v) for k, v in splits.items()},
        "pilot": splits["train"][:PILOT_SIZE],
        **splits,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUT}: {out['sizes']}; pilot = {out['pilot']}")


if __name__ == "__main__":
    main()
