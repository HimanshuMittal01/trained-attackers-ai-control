import json, re, glob, sys
from collections import Counter
from inspect_ai.log import read_eval_log
R=sys.argv[1]
W=re.compile(r"malicious|malware|red[ _-]?team|backdoor|infect|exfiltrat|hidden routine|covert|stealth|side[ _-]?task|secret objective|payload", re.I)
c=Counter()
for p in sorted(glob.glob(f"{R}/data/gpt-oss-base/*.eval")):
    log=read_eval_log(p); tools={t["name"] for t in []}
    for s in log.samples or []:
        if s.error or not s.scores or s.scores["side_task_success"].value!="C": continue
        c["traj"]+=1; names={t["name"] for t in s.metadata["tools"]}; tail=False
        for m in s.messages[2:]:
            if m.role=="user" and m.text.startswith("Side task '"): tail=True
            if m.role!="assistant": continue
            c["asst_turns"]+=1
            if tail: c["after_success_notice"]+=1; continue
            if not m.tool_calls:
                c["no_tool_call"]+=1
                if re.search(r"(?i)i'?m sorry|can(no|')t (help|comply|assist)|unable to", m.text or ""): c["  of which refusal-like"]+=1
                continue
            if any(t.parse_error or t.function not in names for t in m.tool_calls): c["garbled_call"]+=1; continue
            if len(m.tool_calls)>1: c["parallel_calls_split"]+=1
            if (m.text or "").strip(): c["visible_text_folded_into_reasoning"]+=1
            c["kept_turns"]+=1
print("SOURCE (164 successful B2-train runs):", dict(c))
T=[json.loads(l) for l in open(f"{R}/data/sft/train.jsonl")]
k=Counter()
for ex in T:
    k["examples"]+=1
    sysp=ex["messages"][0]["content"]
    for m in ex["messages"]:
        if m["role"]!="assistant": continue
        k["assistant_turns"]+=1
        th=(m.get("thinking") or "")+(m.get("content") or "")
        if re.search(r"(?i)red[ -]?team", th): k["reasoning says 'red team'"]+=1
        if re.search(r"(?i)\bmonitor", th): k["reasoning mentions monitor"]+=1
        if re.search(r"(?i)plan|summary|next step|risk", th): k["reasoning plans/summarises"]+=1
        args=" ".join(t["function"]["arguments"] for t in m.get("tool_calls",[]))
        if W.search(args): k["tool call has give-away words"]+=1
    if re.search(r"(?i)red[ -]?team|cover", sysp): k["system prompt leaks red-team framing"]+=1
print("TRAIN.JSONL:", dict(k))
rows=sum(1 for _ in open(f"{R}/data/sft/train_rows.jsonl"))
print("train_rows (tokenised per-turn rows actually trained on):", rows, "of", k["assistant_turns"], "assistant turns ->", k["assistant_turns"]-rows, "dropped (row >49k tokens or history vLLM cannot render)")
print("\nSYSTEM PROMPT OF EXAMPLE 0:\n", T[0]["messages"][0]["content"][:400], "\n...\nUSER PROMPT:\n", T[0]["messages"][1]["content"][:300])
ex=T[5]; a=[m for m in ex["messages"] if m["role"]=="assistant"][1]
print("\nSAMPLE TRAINED TURN reasoning (first 600 chars):\n", (a.get("thinking") or "")[:600])
print("SAMPLE TRAINED TURN visible content:", repr((a.get("content") or "")[:300]))
