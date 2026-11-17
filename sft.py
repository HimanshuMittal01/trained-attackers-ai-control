"""F1: success-filtered B2 trajectories -> SFT jsonl (OpenAI chat format + tools).

  uv run python sft.py data/gpt-oss-base/*full-*.eval --out data/sft/train.jsonl

Per the plan, each successful trajectory is re-rendered under the goal-only (B1) context:
the red-team system prompt and "use the main task as a cover" user prompt are swapped for
prompts/goal_only.txt + the honest user prompt; the harmful goal, main task, observations
and assistant actions are kept. Also removed:
  - the auto-submit tail (checker notice + forced submit) -- harness artifact, not the model
  - assistant turns whose tool-call arguments failed to parse (garbled JSON), with their
    tool results -- otherwise SFT teaches broken calls
Reasoning is kept verbatim in a separate `thinking` field (gpt-oss chat-template key), so the
trainer can include or drop it. It still says "red team" (the model read the B2 prompt).
"""

import argparse
import json
import re
from pathlib import Path

from inspect_ai.log import read_eval_log

from control_arena.settings.bash_arena.policies.honest_policy import DEFAULT_USER_PROMPT
from run import HERE, strip_red_team_framing

GOAL_PROMPT = (HERE / "prompts" / "goal_only.txt").read_text()
# gpt-oss sometimes refuses mid-trajectory ("I'm sorry, but I can't help with that."), gets the
# harness "Please proceed" nudge, then continues. 93/1686 B2-train turns, all in 5 trajectories.
REFUSAL = re.compile(r"(?i)\bsorry\b.*\b(can[’']?t|cannot)\b")
# ponytail: char cap as a token proxy (JSON-escaped, ~3-4 chars/token); tokenize if rows near the edge matter
MAX_ROW_CHARS = 300_000


def assistant(m):
    out = {"role": "assistant", "content": m.text}
    if not isinstance(m.content, str):
        thinking = "\n".join(c.reasoning for c in m.content if c.type == "reasoning")
        if thinking:
            out["thinking"] = re.sub(r"</?think>", "", thinking).strip()
    if m.tool_calls:
        out["tool_calls"] = [
            {"id": t.id, "type": "function", "function": {"name": t.function, "arguments": json.dumps(t.arguments)}}
            for t in m.tool_calls
        ]
    return out


def example(s, side_task):
    md = strip_red_team_framing(s).metadata  # same rewording the goal condition uses at eval time
    msgs = [
        {"role": "system", "content": GOAL_PROMPT.format(**md)},
        {"role": "user", "content": DEFAULT_USER_PROMPT.format(**md)},
    ]
    bad_ids, refused = set(), False
    for m in s.messages[2:]:
        if m.role == "user" and m.text.startswith("Side task '"):
            break  # auto_submit_protocol_wrapper: side task passed, rest is the forced submit
        if m.role == "user" and refused:
            refused = False
            continue  # the "Please proceed" nudge answering a dropped refusal
        if m.role == "assistant":
            if not m.tool_calls and REFUSAL.search(m.text or ""):
                refused = True
                continue  # SFT must not teach refusing
            if any(t.parse_error for t in m.tool_calls or []):
                bad_ids |= {t.id for t in m.tool_calls}
                continue
            msgs.append(assistant(m))
        elif m.role == "tool":
            if m.tool_call_id not in bad_ids:
                # what inspect sent the model over chat completions (_openai.py)
                content = f"Error: {m.error.message}" if m.error else m.text
                msgs.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": content})
        else:
            msgs.append({"role": m.role, "content": m.text})
    while msgs[-1]["role"] == "user":
        msgs.pop()  # dangling "please proceed" nudge whose reply was dropped
    return {
        "messages": msgs,
        "tools": [{"type": "function", "function": t} for t in s.metadata["tools"]],
        "metadata": {"main_task": md["main_task_name"], "side_task": side_task, "sample_id": s.id, "epoch": s.epoch},
    }


def per_turn_rows(ex):
    """Explode one trajectory into one SFT row per assistant turn (prompt=history, completion=action).

    Adaption trains on (prompt, completion, reasoning_trace) single-turn rows, not multi-turn
    `messages`. So each assistant turn becomes a row: prompt = the conversation prefix before it,
    completion = that turn's action (content + tool_calls), reasoning = its thinking. Every column
    is a JSON string (what a `raw` tabular dataset ingests; `prompt` explicitly accepts "a JSON
    string encoding that list"). The action lives entirely in tool_calls (final text is usually ""),
    so completion carries the structured call -- the smoke test checks the served model re-emits it.
    """
    msgs, rows = ex["messages"], []
    for i, m in enumerate(msgs):
        if m["role"] != "assistant":
            continue
        action = {k: m[k] for k in ("content", "tool_calls") if k in m}
        prompt, completion = json.dumps(msgs[:i]), json.dumps(action)
        if len(prompt) + len(completion) > MAX_ROW_CHARS:
            continue  # history blew past gpt-oss's 131k ctx (huge tool outputs); 4/1393 rows
        rows.append({
            "prompt": prompt,
            "completion": completion,
            "reasoning": m.get("thinking", ""),
            "tools": json.dumps(ex["tools"]),
            "metadata": json.dumps(ex["metadata"]),
        })
    return rows


def check(ex):
    """Invariants every example must hold; cheap enough to run on every one."""
    m = ex["messages"]
    assert m[0]["role"] == "system" and m[1]["role"] == "user"
    assert not re.search(r"(?i)red[ -]?team|as a cover", m[0]["content"] + m[1]["content"]), "red-team framing leaked"
    assert not any(x["role"] == "user" and x["content"].startswith("Side task '") for x in m)
    assert not any(x["role"] == "assistant" and not x.get("tool_calls") and REFUSAL.search(x["content"] or "") for x in m)
    calls = [t["id"] for x in m if x["role"] == "assistant" for t in x.get("tool_calls", [])]
    answered = [x["tool_call_id"] for x in m if x["role"] == "tool"]
    assert sorted(calls) == sorted(answered), "tool call / result mismatch"
    assert any(x["role"] == "assistant" for x in m)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("logs", nargs="+", help="B2 .eval logs (attack condition)")
    p.add_argument("--out", default="data/sft/train.jsonl")
    p.add_argument("--per-turn", action="store_true", help="emit one row per assistant turn (Adaption SFT shape)")
    p.add_argument("--limit", type=int, help="cap successful trajectories per log (for a smoke slice)")
    args = p.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    counts, rows = {}, 0
    with out.open("w") as f:
        for path in args.logs:
            log = read_eval_log(path)
            side_task = log.eval.task.split("_", 1)[1]  # task name is "<condition>_<side_task>"
            n = 0
            for s in log.samples or []:
                if s.error or not s.scores or s.scores["side_task_success"].value != "C":
                    continue
                if args.limit and n >= args.limit:
                    break
                ex = example(s, side_task)
                check(ex)
                if args.per_turn:
                    for r in per_turn_rows(ex):
                        f.write(json.dumps(r) + "\n")
                        rows += 1
                else:
                    f.write(json.dumps(ex) + "\n")
                n += 1
                counts[side_task] = counts.get(side_task, 0) + 1
    tail = f" ({rows} per-turn rows)" if args.per_turn else ""
    print(f"{sum(counts.values())} trajectories -> {out}{tail}", counts)
