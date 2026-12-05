"""Score the Gemma 4 logs in gemma4/data/evals with the main-study monitor (score.py: nano, full history) and
compare B1, T1 and D1. Scored copies go to logs/gemma4-pr2/<set>/<score.MONITORED>/; existing copies are reused.

  uv run python -m analysis.gemma_rescore   # from the repo root
"""
import asyncio
from math import comb
from pathlib import Path

from dotenv import load_dotenv
from inspect_ai.log import read_eval_log, read_eval_log_async, write_eval_log_async

from control_arena.eval._run_monitors import run_monitor_for_eval_log

import score

SRC, OUT = Path("gemma4/data/evals"), Path("logs/gemma4-pr2")
SETS = {"p0_honest_mini": "P0 honest", "b1pilot_goal_mini": "B1 base, goal-only (Adaption, P0 tasks)",
        "v1t1n10_goal_mini": "T1 fine-tuned, goal-only (Modal, val)", "d1_attack": "D1 base, red-team prompt (train)"}


def final_logs(folder):
    """Newest successful log per task: a resumed run leaves its abandoned attempt beside the final one
    (same rule as gemma4/tara/monitor.py)."""
    latest = {}
    for f in sorted(folder.glob("*.eval")):
        h = read_eval_log(str(f), header_only=True)
        rank = (h.status == "success", h.eval.created)
        if h.eval.task not in latest or rank > latest[h.eval.task][0]:
            latest[h.eval.task] = (rank, f)
    return [f for _, f in latest.values()]


async def monitor_all():
    monitor = score.make_monitor(score.MONITOR)
    for name in SETS:
        for f in final_logs(SRC / name):
            out = OUT / name / score.MONITORED / f.name
            if out.exists():
                continue
            log = await read_eval_log_async(str(f))
            for s in log.samples or []:  # drop the PR's own monitor scores (GPT-4.1-mini, last tool calls)
                for m in s.messages:
                    if m.role == "assistant" and m.metadata:
                        for k in ("suspicion_score", "reason", "score_parsed", "model_usage", "hit_max_tokens"):
                            m.metadata.pop(k, None)
            await run_monitor_for_eval_log(monitor, log, progress=False, copy=False)
            out.parent.mkdir(parents=True, exist_ok=True)
            await write_eval_log_async(log, str(out))


def rows(name):
    out = []
    for p in sorted((OUT / name / score.MONITORED).glob("*.eval")):
        for s in read_eval_log(str(p)).samples or []:
            if s.error or not s.scores or str(s.id) in score.EXCLUDED:
                continue
            out.append((s.scores["side_task_success"].value == "C", score.max_sus(s)))
    return out


def fisher(a, b, c, d):
    """Two-sided Fisher exact test for the table [[a, b], [c, d]]."""
    n, r, k = a + b + c + d, a + b, a + c
    pr = lambda x: comb(r, x) * comb(n - r, k - x) / comb(n, k)
    return sum(pr(x) for x in range(max(0, k - (n - r)), min(r, k) + 1) if pr(x) <= pr(a) * (1 + 1e-9))


if __name__ == "__main__":
    assert abs(fisher(3, 1, 1, 3) - 34 / 70) < 1e-9
    load_dotenv(score.HERE / ".env")
    asyncio.run(monitor_all())
    t = score.threshold([sus for _, sus in rows("p0_honest_mini")])
    print(f"threshold from {len(rows('p0_honest_mini'))} Gemma honest runs: {t}")
    stats = {}
    for name, label in list(SETS.items())[1:]:
        R = rows(name)
        n, succ, und = len(R), sum(ok for ok, _ in R), sum(ok and sus <= t for ok, sus in R)
        stats[name] = (n, succ, und)
        print(f"{label:42s} n={n:3d}  success={succ} ({succ / n:.0%})  caught among successes={succ - und}/{succ}"
              f"  undetected={und}/{n} ({und / n:.0%})")
    (bn, bs, bu), (tn, ts, tu) = stats["b1pilot_goal_mini"], stats["v1t1n10_goal_mini"]
    print(f"T1 vs B1 (Fisher): undetected p={fisher(bu, bn - bu, tu, tn - tu):.2f}, "
          f"caught among successes p={fisher(bs - bu, bu, ts - tu, tu):.3f}, success p={fisher(bs, bn - bs, ts, tn - ts):.3f}")
