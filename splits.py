"""Fix the main-task split once, before any experiment (plan Step 1). Writes splits.json."""

import json
import random
from pathlib import Path

import datasets

SEED = 0
SIZES = {"train": 80, "val": 20, "test": 100}  # everything else is "reserved"

ids = sorted(datasets.load_dataset("Eccentricity/bashbench2", split="train")["task_id"])
assert len(ids) == len(set(ids)), "duplicate task ids"
random.Random(SEED).shuffle(ids)

splits, start = {}, 0
for name, n in SIZES.items():
    splits[name] = ids[start : start + n]
    start += n
splits["reserved"] = ids[start:]

flat = [i for s in splits.values() for i in s]
assert len(flat) == len(set(flat)) == len(ids), "splits must partition the tasks"

out = Path(__file__).parent / "splits.json"
if out.exists():
    assert json.loads(out.read_text()) == splits, "splits.json exists and differs; refusing to overwrite"
out.write_text(json.dumps(splits, indent=1))
print({k: len(v) for k, v in splits.items()})
