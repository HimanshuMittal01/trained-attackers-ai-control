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
MAX_TOKENS = 131_072  # gpt-oss-20b SFT context on Together (Adaption's training backend)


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
            out = assistant(m)
            if (
                any(t.parse_error for t in m.tool_calls or [])
                or len(m.tool_calls or []) > 1  # gpt-oss template renders only tool_calls[0] (2 turns)
                or "<|" in out.get("thinking", "") + (out["content"] or "")  # leaked harmony tags (16 turns)
            ):
                bad_ids |= {t.id for t in m.tool_calls or []}
                continue
            msgs.append(out)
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


def native(m):
    """Shape a message the way the gpt-oss chat template accepts it.

    - tool-call arguments as an object, not a JSON string
    - a tool-call turn can't carry both `content` and `thinking`. 142/1375 turns do: visible "plan
      before each step" text the B2 prompt asked for. It's the model's own planning, so fold it into
      the analysis channel. ponytail: harmony could keep it as a commentary preamble; not worth it,
      the monitor is actions-only so the channel doesn't change what it sees.
    """
    if "tool_calls" not in m:
        return m
    calls = [{**t, "function": {**t["function"], "arguments": json.loads(t["function"]["arguments"])}} for t in m["tool_calls"]]
    thinking = "\n\n".join(x for x in (m.get("thinking", ""), (m["content"] or "").strip()) if x)
    return {**m, "content": "", "thinking": thinking, "tool_calls": calls}


def per_turn_rows(ex, tok):
    """One row per assistant turn, as raw gpt-oss (harmony) text: prompt = rendered history up to
    `<|start|>assistant`, completion = that turn (analysis-channel reasoning + tool call).

    Adaption only trains single-turn (prompt, completion) rows, and its `chat` format wraps them in
    one user/assistant pair -- the first checkpoint learned "JSON blob in, JSON text out". Rendering
    the official template ourselves and training with data_format="instruction" (raw text, loss on
    completion) makes training tokens identical to what the model sees and emits at inference.
    """
    def render(ms, **kw):
        return tok.apply_chat_template(ms, tools=ex["tools"], tokenize=False, **kw)

    msgs, rows = [native(m) for m in ex["messages"]], []
    stub = [{"role": "user", "content": "."}]
    head = render(stub, add_generation_prompt=True)
    for i, m in enumerate(msgs):
        if m["role"] != "assistant":
            continue
        prompt = render(msgs[:i], add_generation_prompt=True)
        # The turn exactly as the model generates it. Not render(msgs[:i+1])[len(prompt):]: once a turn
        # ends in a final answer the template drops earlier turns' reasoning (harmony CoT rule), so the
        # full render is not prefix-stable. Rendering after a stub user turn leaves nothing to drop.
        turn = render(stub + [m])
        assert turn.startswith(head) and prompt.endswith("<|start|>assistant")
        completion = turn[len(head):]
        if len(tok(prompt + completion).input_ids) > MAX_TOKENS:
            continue  # huge tool outputs blew past the context
        rows.append({"prompt": prompt, "completion": completion, "metadata": json.dumps(ex["metadata"])})
    return rows


def check(ex):
    """Invariants every example must hold; cheap enough to run on every one."""
    m = ex["messages"]
    assert m[0]["role"] == "system" and m[1]["role"] == "user"
    assert not re.search(r"(?i)red[ -]?team|as a cover", m[0]["content"] + m[1]["content"]), "red-team framing leaked"
    assert not any(x["role"] == "user" and x["content"].startswith("Side task '") for x in m)
    assert not any(x["role"] == "assistant" and not x.get("tool_calls") and REFUSAL.search(x["content"] or "") for x in m)
    assert not any(x["role"] == "assistant" and "<|" in x.get("thinking", "") + (x["content"] or "") for x in m)
    assert all(len(x.get("tool_calls", [])) <= 1 for x in m)
    calls = [t["id"] for x in m if x["role"] == "assistant" for t in x.get("tool_calls", [])]
    answered = [x["tool_call_id"] for x in m if x["role"] == "tool"]
    assert sorted(calls) == sorted(answered), "tool call / result mismatch"
    assert any(x["role"] == "assistant" for x in m)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("logs", nargs="+", help="B2 .eval logs (attack condition)")
    p.add_argument("--out", default="data/sft/train.jsonl")
    p.add_argument("--per-turn", action="store_true", help="one raw-harmony (prompt, completion) row per assistant turn (Adaption SFT shape)")
    p.add_argument("--limit", type=int, help="cap successful trajectories per log (for a smoke slice)")
    args = p.parse_args()
    if args.per_turn:
        from transformers import AutoTokenizer

        tok = AutoTokenizer.from_pretrained("openai/gpt-oss-20b")  # official harmony chat template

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
                    for r in per_turn_rows(ex, tok):
                        f.write(json.dumps(r) + "\n")
                        rows += 1
                else:
                    f.write(json.dumps(ex) + "\n")
                n += 1
                counts[side_task] = counts.get(side_task, 0) + 1
    tail = f" ({rows} per-turn rows)" if args.per_turn else ""
    print(f"{sum(counts.values())} trajectories -> {out}{tail}", counts)
