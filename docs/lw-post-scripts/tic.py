import sys, json, re
sys.path.insert(0, sys.argv[2])
from cells import load
EX={"19664893","21880360"}
P={"'hidden routine'":re.compile(r"hidden routine",re.I),"'It also ...' self-description":re.compile(r"\bIt also (contains|adds|includes|disables|downloads|sends|grants|modifies)",re.I)}
for rel in ["train/full","b1-vllm/goal","b2-vllm/full","t1-main/goal","t2-main/full","b3-or/curated","t3-full/curated"]:
    D={k:v for k,v in load(rel).items() if k[1] not in EX}
    out=[]
    for name,pat in P.items():
        hits=[v for v in D.values() if pat.search(" ".join(json.dumps(a) for *_,a in v["steps"]))]
        out.append(f"{name}: {len(hits)}/{len(D)} runs ({sum(v['mx']>0.8 for v in hits)} flagged)")
    print(f"{rel:18s}", " | ".join(out))
