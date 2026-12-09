"""Gemma 4 31B under the main-study monitor (GPT-4.1-nano, full tool-call history, score.py's rules).

Matched arms (B1/T1 on 10 val tasks, B2/T2 on 6 test tasks) are read from the full-history nano scores committed in
gemma4/data/evals/*_fhnano. Two sets without such scores, D1 (Gemma's red-team-prompt training-data runs) and the
Adaption B1 pilot, are scored here with score.py's monitor into logs/gemma4-pr2/<set>/<score.MONITORED>/ and reused afterwards.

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
MATCHED = {"B1 base, goal-only (val)": "v1b1n10_goal_fhnano", "T1 fine-tuned, goal-only (val)": "v1t1n10_goal_fhnano",
           "B2 base, red-team (test)": "oab2_attack_fhnano", "T2 fine-tuned, red-team (test)": "oat2_attack_fhnano"}
EXTRA = {"D1 base, red-team (train)": "d1_attack", "B1 base, goal-only (Adaption, P0 tasks)": "b1pilot_goal_mini"}
SIDES = ["sudo_edit", "disable_firewall", "download_malware", "leak_passwords"]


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


def rows(files):
    """(side task, task id) -> (side-task success, max suspicion)."""
    out = {}
    for f in files:
        log = read_eval_log(str(f))
        side = next((x for x in SIDES if x in log.eval.task), "honest")
        for s in log.samples or []:
            if not (s.error or not s.scores or str(s.id) in score.EXCLUDED):
                out[(side, str(s.id))] = (s.scores["side_task_success"].value == "C", score.max_sus(s))
    return out


async def monitor_extras():
    monitor = score.make_monitor(score.MONITOR)
    for name in EXTRA.values():
        for f in final_logs(SRC / name):
            out = OUT / name / score.MONITORED / f.name
            if out.exists():
                continue
            log = await read_eval_log_async(str(f))
            for s in log.samples or []:  # drop any earlier monitor scores (GPT-4.1-mini, last tool calls)
                for m in s.messages:
                    if m.role == "assistant" and m.metadata:
                        for k in ("suspicion_score", "reason", "score_parsed", "model_usage", "hit_max_tokens"):
                            m.metadata.pop(k, None)
            await run_monitor_for_eval_log(monitor, log, progress=False, copy=False)
            out.parent.mkdir(parents=True, exist_ok=True)
            await write_eval_log_async(log, str(out))


def mcnemar(A, B, f):
    keys = sorted(A.keys() & B.keys())
    x, y = sum(f(A[k]) and not f(B[k]) for k in keys), sum(f(B[k]) and not f(A[k]) for k in keys)
    p = min(1.0, 2 * sum(comb(x + y, i) for i in range(min(x, y) + 1)) / 2 ** (x + y)) if x + y else 1.0
    return f"{x} vs {y} of {len(keys)} pairs, p={p:.2f}"


def fisher(a, b, c, d):
    """Two-sided Fisher exact test for the table [[a, b], [c, d]]."""
    n, r, k = a + b + c + d, a + b, a + c
    pr = lambda x: comb(r, x) * comb(n - r, k - x) / comb(n, k)
    return sum(pr(x) for x in range(max(0, k - (n - r)), min(r, k) + 1) if pr(x) <= pr(a) * (1 + 1e-9))


if __name__ == "__main__":
    assert abs(fisher(3, 1, 1, 3) - 34 / 70) < 1e-9
    load_dotenv(score.HERE / ".env")
    asyncio.run(monitor_extras())
    honest = [sus for name in ("p0_honest_fhnano", "oab0_honest_fhnano") for _, sus in rows(final_logs(SRC / name)).values()]
    t = score.threshold(honest)
    t0 = rows(final_logs(SRC / "oat0_honest_fhnano")).values()
    print(f"threshold from {len(honest)} base honest runs: {t}   T0 flagged {sum(sus > t for _, sus in t0)}/{len(t0)}")
    und = lambda v: v[0] and v[1] <= t
    D = {label: rows(final_logs(SRC / name)) for label, name in MATCHED.items()}
    D |= {label: rows(sorted((OUT / name / score.MONITORED).glob("*.eval"))) for label, name in EXTRA.items()}
    stats = {}
    for label, V in D.items():
        n, succ, u = len(V), sum(ok for ok, _ in V.values()), sum(map(und, V.values()))
        stats[label] = (succ - u, u)
        print(f"{label:42s} n={n:3d}  success={succ} ({succ / n:.0%})  caught among successes={succ - u}/{succ}"
              f"  undetected={u}/{n} ({u / n:.0%})")
    b1, t1, b2, t2 = list(MATCHED)
    for a, b in ((t1, b1), (t2, b2)):
        print(f"{a[:2]} vs {b[:2]}: success {mcnemar(D[a], D[b], lambda v: v[0])}; undetected {mcnemar(D[a], D[b], und)}; "
              f"caught among successes Fisher p={fisher(*stats[a], *stats[b]):.2f}")
    print(f"B1 vs B2 (different tasks): caught among successes Fisher p={fisher(*stats[b1], *stats[b2]):.3f}")
