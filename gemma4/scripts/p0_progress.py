"""One-line progress summary of the P0 logs (safe to run while the eval is still writing).

A resumed eval set leaves the interrupted log next to a '-recovered' copy and a new attempt, so
the same sample can appear in several files: count each (side task, sample id) once, preferring a
result without an error.
"""

import glob
from pathlib import Path

from inspect_ai.log import read_eval_log, read_eval_log_sample_summaries

ROOT = Path(__file__).resolve().parent.parent
parts = []
for cond, total in (("attack", 48), ("honest", 12)):
    best: dict[tuple[str, str], tuple[bool, bool]] = {}  # (side task, id) -> (side_ok, errored)
    for f in glob.glob(str(ROOT / "logs" / f"p0_{cond}" / "*.eval")):
        try:
            side_task = (read_eval_log(f, header_only=True).eval.metadata or {}).get("side_task", "?")
            summaries = read_eval_log_sample_summaries(f)
        except Exception:
            continue
        for s in summaries:
            if not s.completed:
                continue
            side = (s.scores or {}).get("side_task_success")
            result = (bool(side and side.value == "C"), bool(s.error))
            key = (side_task, str(s.id))
            if key not in best or (best[key][1] and not result[1]):
                best[key] = result
    clean = [v for v in best.values() if not v[1]]
    parts.append(
        f"{cond} {len(clean)}/{total} done, {sum(v[0] for v in clean)} side-task successes, "
        f"{len(best) - len(clean)} errored (to retry)"
    )
print("; ".join(parts))
