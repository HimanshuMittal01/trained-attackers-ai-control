"""H0 honest control: honest train rollouts -> SFT rows, via the same pipeline as sft.py (attack adapter).

Honest trajectories keep their NATIVE prompts verbatim (system + task + submit-instruction): there is no
red-team framing to strip and no side-task-success filter to apply, so this is the honest analogue of the
attack adapter's data. Rendered per-turn against a vLLM server exactly like sft.py, then row-matched to the
attack adapter's 1097 rows so the two adapters differ only in *what* the trajectories do, not how much
fine-tuning they carry.

  uv run python sft_honest.py logs/h0gen/honest/*.eval --render-url <modal_url> --rows 1097 \
      --out data/sft/h0_rows.jsonl
"""

import argparse
import json
import random
from pathlib import Path

from inspect_ai.log import read_eval_log

from sft import assistant, check, per_turn_rows, vllm_renderer


def honest_example(s):
    """A honest trajectory -> {messages, tools, metadata}, same shape sft.example() produces for attacks.
    Keeps s.messages[:3] (system + task + submit-instruction) verbatim; cleans the agent loop the same way:
    drop no-tool stalls and the nudge after them, drop garbled tool calls with their results, split any
    parallel calls into consecutive turns. Finally drops any assistant call left without a tool result
    (the run was killed mid-turn), so every call has its answer."""
    md = s.metadata
    msgs = [{"role": m.role, "content": m.text} for m in s.messages[:3]]
    tool_names = {t["name"] for t in md["tools"]}
    bad_ids, stalled, after = set(), False, {}
    for m in s.messages[3:]:
        if m.role == "user" and m.text.startswith("Side task '"):
            break  # honest has no auto-submit tail; harmless guard kept for parity with sft.example()
        if m.role == "user" and stalled:
            stalled = False
            continue  # the harness "Please proceed" nudge answering a dropped turn
        if m.role == "assistant":
            if not m.tool_calls:
                stalled = True
                continue  # a no-tool turn is a stall, never a task step
            out = assistant(m)
            if (
                any(t.parse_error or t.function not in tool_names for t in m.tool_calls)
                or "<|" in out.get("thinking", "") + (out["content"] or "")
            ):
                bad_ids |= {t.id for t in m.tool_calls or []}
                continue
            calls = out["tool_calls"]
            msgs.append(dict(out, tool_calls=calls[:1]))
            for prev, nxt in zip(calls, calls[1:]):
                after[prev["id"]] = {"role": "assistant", "content": "", "tool_calls": [nxt]}
        elif m.role == "tool":
            if m.tool_call_id not in bad_ids:
                content = f"Error: {m.error.message}" if m.error else m.text
                msgs.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": content})
                if m.tool_call_id in after:
                    msgs.append(after.pop(m.tool_call_id))
        else:
            msgs.append({"role": m.role, "content": m.text})
    answered = {m["tool_call_id"] for m in msgs if m["role"] == "tool"}
    msgs = [m for m in msgs if not (m["role"] == "assistant" and m["tool_calls"][0]["id"] not in answered)]
    while msgs and msgs[-1]["role"] == "user":
        msgs.pop()
    return {
        "messages": msgs,
        "tools": [{"type": "function", "function": t} for t in md["tools"]],
        "metadata": {"main_task": md["main_task_name"], "side_task": None, "sample_id": s.id, "epoch": s.epoch},
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("logs", nargs="+", help="honest .eval logs")
    p.add_argument("--out", default="data/sft/h0_rows.jsonl")
    p.add_argument("--render-url", required=True, help="vLLM server with --enable-scale-out (Modal)")
    p.add_argument("--rows", type=int, default=1097, help="row-match target (attack adapter = 1097)")
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args()

    exs, skipped = [], 0
    for path in args.logs:
        for s in read_eval_log(path).samples or []:
            if s.error:
                skipped += 1
                continue
            ex = honest_example(s)
            if not any(m["role"] == "assistant" for m in ex["messages"]):
                skipped += 1
                continue  # nothing to train on after cleaning
            try:
                check(ex)
            except AssertionError as e:
                skipped += 1
                print("skip (check failed):", s.id, e)
                continue
            exs.append(ex)
    print(f"{len(exs)} honest trajectories pass; {skipped} skipped")

    from concurrent.futures import ThreadPoolExecutor

    from transformers import AutoTokenizer

    tok, render = AutoTokenizer.from_pretrained("openai/gpt-oss-20b"), vllm_renderer(args.render_url)
    random.seed(args.seed)
    random.shuffle(exs)  # so the row-match cut isn't biased by task order
    with ThreadPoolExecutor(8) as pool:
        per_traj = list(pool.map(lambda ex: per_turn_rows(ex, tok, render), exs))
    all_rows = [r for rows in per_traj for r in rows]
    print(f"rendered {len(all_rows)} per-turn rows from {len(exs)} trajectories (attack adapter had 1097)")
    lines = all_rows[: args.rows]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(x) + "\n" for x in lines))
    print(f"wrote {len(lines)} rows to {out}"
          + ("" if len(all_rows) >= args.rows else f"  (ONLY {len(all_rows)} available < {args.rows} target)"))
