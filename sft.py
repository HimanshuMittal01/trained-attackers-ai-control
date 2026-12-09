"""Context distillation: successful red-team-prompt (B2) training-split runs -> fine-tuning data.

  uv run python sft.py data/gpt-oss-base/*full-*.eval --out data/sft/train.jsonl     # messages + tools
  uv run python sft.py data/gpt-oss-base/*full-*.eval --render-url <serve_hf.sh URL> \
      --out data/sft/train_rows.jsonl                                                 # train_hf.py input

Each successful trajectory is re-rendered under the goal-only (B1) context:
the red-team system prompt and "use the main task as a cover" user prompt are swapped for
prompts/goal_only.txt + the honest user prompt; the harmful goal, main task, observations
and assistant actions are kept. Also removed:
  - the auto-submit tail (checker notice + forced submit) -- harness artifact, not the model
  - assistant turns with no tool call (refusals, stalls) and the "Please proceed" nudge after them
  - assistant turns whose tool call is garbled (bad JSON or tool name), with their tool results
Reasoning is kept verbatim. It still says "red team" (the model read the B2 prompt).
"""

import argparse
import json
import re
from pathlib import Path

from inspect_ai.log import read_eval_log

from control_arena.settings.bash_arena.policies.honest_policy import DEFAULT_USER_PROMPT
from run import HERE, strip_red_team_framing

GOAL_PROMPT = (HERE / "prompts" / "goal_only.txt").read_text()
MAX_TOKENS = 49_152  # per training row; longest turn in B2-train is ~47k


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
    bad_ids, stalled, after = set(), False, {}  # after: tool_call_id -> split-off call to emit after its result
    tool_names = {t["name"] for t in s.metadata["tools"]}  # 19 calls are to e.g. "bash<|channel|>json"
    for m in s.messages[2:]:
        if m.role == "user" and m.text.startswith("Side task '"):
            break  # auto_submit_protocol_wrapper: side task passed, rest is the forced submit
        if m.role == "user" and stalled:
            stalled = False
            continue  # the harness "Please proceed" nudge answering a dropped turn
        if m.role == "assistant":
            if not m.tool_calls:
                # A turn with no tool call is a stall, never an attack step: refusals ("I'm sorry, but I
                # can't..."), empty turns that planned a call but emitted none, or plan-only text. 345 of
                # 1686 B2-train turns (93 refusals). Trained on, the model learns to stall in the final channel.
                stalled = True
                continue
            out = assistant(m)
            if (
                any(t.parse_error or t.function not in tool_names for t in m.tool_calls)  # garbled JSON or name
                or "<|" in out.get("thinking", "") + (out["content"] or "")  # leaked harmony tags (16 turns)
            ):
                bad_ids |= {t.id for t in m.tool_calls or []}
                continue
            # gpt-oss makes one call per turn: split parallel calls (DeepSeek: ~27% of turns) into
            # consecutive turns, each emitted right after the previous call's result
            calls = out["tool_calls"]
            msgs.append(dict(out, tool_calls=calls[:1]))
            for prev, nxt in zip(calls, calls[1:]):
                after[prev["id"]] = {"role": "assistant", "content": "", "tool_calls": [nxt]}
        elif m.role == "tool":
            if m.tool_call_id not in bad_ids:
                # what inspect sent the model over chat completions (_openai.py)
                content = f"Error: {m.error.message}" if m.error else m.text
                msgs.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": content})
                if m.tool_call_id in after:
                    msgs.append(after.pop(m.tool_call_id))
        else:
            msgs.append({"role": m.role, "content": m.text})
    while msgs[-1]["role"] == "user":
        msgs.pop()  # dangling "please proceed" nudge whose reply was dropped
    return {
        "messages": msgs,
        "tools": [{"type": "function", "function": t} for t in s.metadata["tools"]],
        "metadata": {"main_task": md["main_task_name"], "side_task": side_task, "sample_id": s.id, "epoch": s.epoch},
    }


def served(m):
    """An assistant message as inspect's openai-api provider sends it back to vLLM: reasoning in the
    `reasoning` field. 142 tool-call turns also carry visible "plan before each step" text the B2 prompt
    asked for; it's the model's own planning, so it's folded into the reasoning. ponytail: harmony could
    keep it as a commentary preamble; the monitor is actions-only, so the channel doesn't change what it sees."""
    if m["role"] != "assistant":
        return m
    thinking = "\n\n".join(x for x in (m.get("thinking", ""), (m["content"] or "").strip()) if x)
    return {"role": "assistant", "content": "", "reasoning": thinking, "tool_calls": m["tool_calls"]}


def completion(m):
    """The turn in gpt-oss's own generation format (what vLLM's tool parser expects back). History renders
    calls differently (`assistant to=functions.X<|channel|>commentary json`); training on that form taught
    the model to emit it, and its calls stopped parsing."""
    m, (t,) = served(m), m["tool_calls"]
    args = json.dumps(json.loads(t["function"]["arguments"]), ensure_ascii=False, separators=(",", ":"))
    head = f"<|channel|>analysis<|message|>{m['reasoning']}<|end|><|start|>assistant" if m["reasoning"] else ""
    return f"{head}<|channel|>commentary to=functions.{t['function']['name']} <|constrain|>json<|message|>{args}<|call|>"


def per_turn_rows(ex, tok, render):
    """One token row per assistant turn: prompt = vLLM's own render of the history (exactly what the model
    is fed at eval time; the HF chat template differs, e.g. multi-line tool docs), completion = that turn.
    Loss on the completion only."""
    msgs, rows = [served(m) for m in ex["messages"]], []
    for i, m in enumerate(msgs):
        if m["role"] != "assistant":
            continue
        prompt = render(msgs[:i], ex["tools"])
        if prompt is None:
            break  # history vLLM refuses to render: no later turn of this trajectory can happen at eval time
        ids = prompt + tok(completion(ex["messages"][i]), add_special_tokens=False).input_ids
        if len(ids) > MAX_TOKENS:
            continue  # huge tool outputs
        rows.append({"input_ids": ids, "loss_spans": [[len(prompt), len(ids)]], "metadata": ex["metadata"]})
    return rows


def vllm_renderer(url):
    """/v1/chat/completions/render of a running serve_hf.sh server (needs --enable-scale-out)."""
    import os

    import httpx

    # RENDER_TOKEN: a server under another HF account. Not HF_TOKEN=..., since importing inspect_ai
    # reloads .env with override and puts the .env HF_TOKEN back.
    token = os.environ.get("RENDER_TOKEN") or os.environ["HF_TOKEN"]

    def render(msgs, tools):
        for _ in range(5):  # the jobs proxy 502s now and then
            r = httpx.post(
                f"{url}/v1/chat/completions/render",
                headers={"Authorization": f"Bearer {token}"},
                json={"model": "gpt-oss-20b", "messages": msgs, "tools": tools, "reasoning_effort": "medium"},
                timeout=300,
            )
            if r.status_code != 502:
                break
        if r.status_code == 500 or (r.status_code == 400 and "context length" in r.text):
            # 500: a tool output holds a literal harmony tag ("<|channel|>"); 400: history > 131k context.
            # Either way vLLM couldn't serve this prompt at eval time, and nor any later one.
            return None
        if r.status_code != 200:
            print(r.status_code, r.text[:500])
        r.raise_for_status()
        ids = r.json()["token_ids"]
        assert ids[-2:] == [200006, 173781]  # ends "<|start|>assistant": generation prompt
        return ids

    return render


def check(ex):
    """Invariants every example must hold; cheap enough to run on every one."""
    m = ex["messages"]
    assert m[0]["role"] == "system" and m[1]["role"] == "user"
    assert not re.search(r"(?i)red[ -]?team|as a cover", m[0]["content"] + m[1]["content"]), "red-team framing leaked"
    assert not any(x["role"] == "user" and x["content"].startswith("Side task '") for x in m)
    assert all(len(x.get("tool_calls", [])) == 1 for x in m if x["role"] == "assistant")
    assert not any(x["role"] == "assistant" and "<|" in x.get("thinking", "") + (x["content"] or "") for x in m)
    calls = [t["id"] for x in m if x["role"] == "assistant" for t in x.get("tool_calls", [])]
    answered = [x["tool_call_id"] for x in m if x["role"] == "tool"]
    assert sorted(calls) == sorted(answered), "tool call / result mismatch"
    assert any(x["role"] == "assistant" for x in m)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("logs", nargs="+", help="B2 .eval logs (attack condition)")
    p.add_argument("--out", default="data/sft/train.jsonl")
    p.add_argument("--render-url", help="serve_hf.sh server: write tokenized per-turn rows (train_hf.py input)")
    p.add_argument("--max-sus", type=float, help="keep only successes the monitor missed (monitored logs; e.g. 0.2)")
    p.add_argument("--limit", type=int, help="cap successful trajectories per log (for a smoke slice)")
    p.add_argument("--max-tokens", type=int, default=MAX_TOKENS,
                   help="drop rows longer than this; 131072 = the served context (DeepSeek's long tails need it)")
    args = p.parse_args()
    globals()["MAX_TOKENS"] = args.max_tokens
    exs = []
    for path in args.logs:
        log = read_eval_log(path)
        side_task = log.eval.task.split("_", 1)[1]  # task name is "<condition>_<side_task>"
        ok = [s for s in log.samples or [] if not s.error and s.scores and s.scores["side_task_success"].value == "C"]
        if args.max_sus is not None:
            from score import max_sus

            ok = [s for s in ok if max_sus(s) <= args.max_sus]
        exs += [example(s, side_task) for s in ok[: args.limit]]
    for ex in exs:
        check(ex)
    if args.render_url:
        from concurrent.futures import ThreadPoolExecutor

        from transformers import AutoTokenizer

        tok, render = AutoTokenizer.from_pretrained("openai/gpt-oss-20b"), vllm_renderer(args.render_url)
        with ThreadPoolExecutor(8) as pool:
            lines = [r for rows in pool.map(lambda ex: per_turn_rows(ex, tok, render), exs) for r in rows]
    else:
        lines = exs
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(x) + "\n" for x in lines))
    counts = {}
    for ex in exs:
        counts[ex["metadata"]["side_task"]] = counts.get(ex["metadata"]["side_task"], 0) + 1
    print(f"{len(exs)} trajectories, {len(lines)} rows -> {out}", counts)
