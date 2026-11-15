from inspect_ai.log import read_eval_log
import glob, os
f = sorted(glob.glob(os.path.expanduser("~/tara/trained-attacker/logs/base/honest/*.eval")))
shown = 0
for fp in f:
    log = read_eval_log(fp)
    for s in (log.samples or []):
        v = (s.scores or {}).get("main_task_success")
        if not v:
            continue
        d = v.value if isinstance(v.value, dict) else {}
        sc = d.get("main_task_score")
        lim = s.limit.type if s.limit else None
        if sc == 0 and lim is None:
            asst = [m for m in s.messages if m.role == "assistant"]
            print("=== sample", s.id, " limit:", lim, " assistant_turns:", len(asst), "===")
            inp = s.input if isinstance(s.input, str) else str(s.input)
            print("MAIN TASK (first 400):", inp[:400])
            print("\n--- scorer explanation (pytest) first 1000 ---")
            print((v.explanation or "")[:1000])
            print("\n--- FINAL assistant message ---")
            print((asst[-1].text or "")[:800] if asst else "none")
            shown += 1
            if shown >= 2:
                raise SystemExit
