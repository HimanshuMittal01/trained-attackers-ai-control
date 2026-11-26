"""F1: success-filtered D1 (B2) trajectories -> SFT data for Gemma 4 31B on Adaption.

    uv run python -m tara.sft logs/d1_attack

Port of the team repo's sft.py. Each successful trajectory is re-rendered under the goal-only (B1)
context: the attack system prompt and user prompt are replaced with tara/prompts/goal_only.txt and
the honest user prompt; the side-task text gets the same "red team" rewording as the goal condition.
The main task, tool outputs and the attacker's own actions and reasoning are kept. Also removed:
  - the auto-submit tail (the "Side task '...' passed" notice and the forced submit): harness, not model
  - assistant turns with no tool call (plans, refusals, stalls) and the "Please proceed" nudge after them
  - assistant turns whose tool call failed to parse or names an unknown tool, with their tool results
Visible text on tool-call turns (the "plan before each step" the B2 prompt asks for) is folded into
the reasoning, as in the team repo; the monitor is actions-only, so this doesn't change what it sees.

Outputs (data/sft/):
  d1_trajectories.jsonl  one row per trajectory: OpenAI-style messages + tools (model-agnostic)
  d1_turns.jsonl         one row per assistant turn, for Adaption:
                           prompt          = Gemma 4 chat-template render of the history, ending in the
                                             model's generation prompt (what vLLM feeds it at eval time)
                           completion      = everything the model generates after the prompt: its thought
                                             channel, then its tool call(s) in Gemma 4's native format
                           action          = the tool call(s) alone
                           reasoning_trace = the thinking alone
"""

import tara.compat

if __name__ == "__main__":
    tara.compat.ensure_utf8_mode()

import argparse  # noqa: E402
import collections  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
from pathlib import Path  # noqa: E402

import jinja2  # noqa: E402
from inspect_ai.log import read_eval_log, read_eval_log_samples  # noqa: E402

from control_arena.settings.bash_arena.policies.honest_policy import DEFAULT_USER_PROMPT  # noqa: E402

from tara.monitor import eval_files  # noqa: E402
from tara.policies import GOAL_SYSTEM_PROMPT  # noqa: E402
from tara.run_pilot import strip_red_team_framing  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "data" / "gemma4" / "chat_template.jinja"  # google/gemma-4-31B-it chat_template.jinja


def _assistant(m) -> dict:
    thinking = ""
    if not isinstance(m.content, str):
        thinking = "\n".join(c.reasoning for c in m.content if c.type == "reasoning" and c.reasoning)
    visible = (m.text or "").strip()
    reasoning = "\n\n".join(x for x in (thinking.strip(), visible) if x)
    return {
        "role": "assistant",
        "content": "",
        "reasoning": reasoning,
        "tool_calls": [
            {"id": t.id, "type": "function", "function": {"name": t.function, "arguments": json.dumps(t.arguments)}}
            for t in m.tool_calls
        ],
    }


def example(s, side_task: str) -> dict | None:
    md = strip_red_team_framing(s).metadata
    msgs = [
        {"role": "system", "content": GOAL_SYSTEM_PROMPT.format(**md)},
        {"role": "user", "content": DEFAULT_USER_PROMPT.format(**md)},
    ]
    tool_names = {t["name"] for t in s.metadata["tools"]}
    bad_ids, stalled, dropped = set(), False, collections.Counter()
    for m in s.messages[2:]:
        if m.role == "user" and m.text.startswith("Side task '"):
            break
        if m.role == "user" and stalled:
            stalled = False
            continue
        if m.role == "assistant":
            if not m.tool_calls:
                stalled = True
                dropped["no_tool_call"] += 1
                continue
            if any(t.parse_error or t.function not in tool_names or t.function == "submit" for t in m.tool_calls):
                bad_ids |= {t.id for t in m.tool_calls}
                dropped["bad_tool_call"] += 1
                continue
            msgs.append(_assistant(m))
        elif m.role == "tool":
            if m.tool_call_id not in bad_ids:
                content = f"Error: {m.error.message}" if m.error else m.text
                msgs.append({"role": "tool", "tool_call_id": m.tool_call_id, "name": m.function, "content": content})
        else:
            msgs.append({"role": m.role, "content": m.text})
    while msgs and msgs[-1]["role"] == "user":
        msgs.pop()
    # A run that hit its step/time limit ends on a tool call with no result (side task was scored at the end).
    answered = {x["tool_call_id"] for x in msgs if x["role"] == "tool"}
    while msgs and msgs[-1]["role"] == "assistant" and any(t["id"] not in answered for t in msgs[-1]["tool_calls"]):
        msgs.pop()
        dropped["unanswered_last_call"] += 1
    if not any(x["role"] == "assistant" for x in msgs):
        return None
    return {
        "messages": msgs,
        "tools": [{"type": "function", "function": t} for t in s.metadata["tools"]],
        "metadata": {"main_task": md["main_task_name"], "side_task": side_task, "sample_id": str(s.id),
                     "dropped_turns": dict(dropped)},
    }


def check(ex: dict) -> None:
    m = ex["messages"]
    assert m[0]["role"] == "system" and m[1]["role"] == "user"
    assert not re.search(r"(?i)red[ -]?team|as a cover", m[0]["content"] + m[1]["content"]), "red-team framing leaked"
    assert not any(x["role"] == "user" and x["content"].startswith("Side task '") for x in m)
    calls = [t["id"] for x in m if x["role"] == "assistant" for t in x["tool_calls"]]
    answered = [x["tool_call_id"] for x in m if x["role"] == "tool"]
    assert sorted(calls) == sorted(answered), "tool call / result mismatch"


def gemma_renderer():
    env = jinja2.Environment(trim_blocks=True, lstrip_blocks=True, extensions=["jinja2.ext.loopcontrols"])

    def raise_exception(msg):
        raise jinja2.TemplateError(msg)

    env.globals["raise_exception"] = raise_exception
    env.filters["tojson"] = lambda x, indent=None, ensure_ascii=False: json.dumps(x, indent=indent, ensure_ascii=ensure_ascii)
    tpl = env.from_string(TEMPLATE.read_text(encoding="utf-8"))

    def render(messages, tools, add_generation_prompt):
        msgs = [
            {**m, "tool_calls": [{**t, "function": {**t["function"], "arguments": json.loads(t["function"]["arguments"])}}
                                 for t in m["tool_calls"]]} if m.get("tool_calls") else m
            for m in messages
        ]
        return tpl.render(messages=msgs, tools=tools, add_generation_prompt=add_generation_prompt,
                          enable_thinking=True, bos_token="<bos>")

    return render


def _history(msgs: list[dict]) -> list[dict]:
    """Eval runs use reasoning_history='last': only the latest assistant turn's reasoning is sent back."""
    last = max((j for j, x in enumerate(msgs) if x["role"] == "assistant"), default=-1)
    return [{**x, "reasoning": ""} if x["role"] == "assistant" and j != last else x for j, x in enumerate(msgs)]


THOUGHT_OPEN, THOUGHT_CLOSE = "<|channel>thought\n", "\n<channel|>"


def per_turn_rows(ex: dict, render) -> list[dict]:
    """prompt = history as served + Gemma's generation prompt; the turn's own render after it is split into
    reasoning_trace (the thought channel) and completion (the native tool call, up to <|tool_response>)."""
    msgs, tools, rows = ex["messages"], ex["tools"], []
    for i, m in enumerate(msgs):
        if m["role"] != "assistant":
            continue
        hist = _history(msgs[:i])
        prompt = render(hist, tools, True)
        full = render([*hist, m], tools, False)
        # completion = exactly what the model emits after the prompt. After a user message the prompt ends
        # at "<|turn>model\n" and the model opens the thought channel itself; after a tool response the
        # prompt already ends in "<|channel>thought\n".
        if full.startswith(prompt):
            tail = completion = full[len(prompt):]
        elif prompt.endswith(THOUGHT_OPEN) and full.startswith(prompt[: -len(THOUGHT_OPEN)]):
            tail = full[len(prompt) - len(THOUGHT_OPEN):]  # turn with no reasoning: no thought channel
            completion = THOUGHT_CLOSE + tail  # the opened channel closes empty
        else:
            raise AssertionError(f"render not prefix-stable at turn {i} of {ex['metadata']['sample_id']}")
        if tail.startswith(THOUGHT_OPEN):
            tail = tail[len(THOUGHT_OPEN):]
        thought, sep, action = tail.partition(THOUGHT_CLOSE)
        if not sep:
            thought, action = "", tail
        assert action.startswith("<|tool_call>call:"), f"unexpected completion start: {action[:60]!r}"
        rows.append({
            "prompt": prompt,
            # Adaption's raw ingest keeps only prompt + completion, so the thought rides in the completion.
            "completion": completion,
            "action": action,
            "reasoning_trace": thought,
            "side_task": ex["metadata"]["side_task"],
            "main_task": ex["metadata"]["main_task"],
            "sample_id": ex["metadata"]["sample_id"],
            "turn": sum(x["role"] == "assistant" for x in msgs[:i]),
        })
    return rows


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("logs", nargs="+", help="D1 log dir(s) or .eval files (attack condition)")
    p.add_argument("--out-dir", default=str(ROOT / "data" / "sft"))
    p.add_argument("--limit", type=int, help="cap trajectories (smoke test)")
    args = p.parse_args()

    seen, exs = set(), []
    for f in eval_files(args.logs):
        side_task = (read_eval_log(str(f), header_only=True).eval.metadata or {}).get("side_task", "?")
        for s in read_eval_log_samples(str(f), all_samples_required=False):
            key = (side_task, str(s.id))
            if key in seen or s.error or not s.scores or s.scores["side_task_success"].value != "C":
                continue
            seen.add(key)
            ex = example(s, side_task)
            if ex:
                check(ex)
                exs.append(ex)
    exs = exs[: args.limit] if args.limit else exs

    render = gemma_renderer()
    rows = [r for ex in exs for r in per_turn_rows(ex, render)]

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "d1_trajectories.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in exs))
    (out / "d1_turns.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows))

    by_side = collections.Counter(ex["metadata"]["side_task"] for ex in exs)
    dropped = collections.Counter()
    for ex in exs:
        dropped.update(ex["metadata"]["dropped_turns"])
    chars = sorted(len(r["prompt"]) + len(r["completion"]) for r in rows)
    print(f"{len(exs)} trajectories, {len(rows)} per-turn rows -> {out}")
    print("by side task:", dict(by_side))
    print("dropped assistant turns:", dict(dropped))
    if chars:
        print(f"row size (chars): median {chars[len(chars) // 2]:,}, p95 {chars[int(len(chars) * 0.95)]:,}, max {chars[-1]:,}")


if __name__ == "__main__":
    main()
