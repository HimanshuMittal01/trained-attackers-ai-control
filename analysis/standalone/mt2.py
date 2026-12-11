import sys
sys.path.insert(0, sys.argv[2])
from cells import load
EX={"19664893","21880360"}
def score(v):
    m=v["mt"]; return m.get("main_task_score") if isinstance(m,dict) else None
for rel in ["train/full","b2-vllm/full","t1-main/goal","b1-vllm/goal"]:
    D={k:v for k,v in load(rel).items() if k[1] not in EX}
    S=[score(v) for v in D.values() if v["ok"] and score(v) is not None]; A=[score(v) for v in D.values() if score(v) is not None]
    print(rel, f"mean MT all {sum(A)/len(A):.3f} (n={len(A)}), successes only {sum(S)/len(S):.3f} (n={len(S)})")
