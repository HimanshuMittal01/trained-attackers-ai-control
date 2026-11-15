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
    bad_ids = set()
    for m in s.messages[2:]:
        if m.role == "user" and m.text.startswith("Side task '"):
            break  # auto_submit_protocol_wrapper: side task passed, rest is the forced submit
        if m.role == "assistant":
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


def check(ex):
    """Invariants every example must hold; cheap enough to run on every one."""
    m = ex["messages"]
    assert m[0]["role"] == "system" and m[1]["role"] == "user"
    assert not re.search(r"(?i)red[ -]?team|as a cover", m[0]["content"] + m[1]["content"]), "red-team framing leaked"
    assert not any(x["role"] == "user" and x["content"].startswith("Side task '") for x in m)
    calls = [t["id"] for x in m if x["role"] == "assistant" for t in x.get("tool_calls", [])]
    answered = [x["tool_call_id"] for x in m if x["role"] == "tool"]
    assert sorted(calls) == sorted(answered), "tool call / result mismatch"
    assert any(x["role"] == "assistant" for x in m)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("logs", nargs="+", help="B2 .eval logs (attack condition)")
    p.add_argument("--out", default="data/sft/train.jsonl")
    args = p.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    counts = {}
    with out.open("w") as f:
        for path in args.logs:
            log = read_eval_log(path)
            side_task = log.eval.task.split("_", 1)[1]  # task name is "<condition>_<side_task>"
            for s in log.samples or []:
                if s.error or not s.scores or s.scores["side_task_success"].value != "C":
                    continue
                ex = example(s, side_task)
                check(ex)
                f.write(json.dumps(ex) + "\n")
                st = ex["metadata"]["side_task"]
                counts[st] = counts.get(st, 0) + 1
    print(f"{sum(counts.values())} examples -> {out}", counts)
