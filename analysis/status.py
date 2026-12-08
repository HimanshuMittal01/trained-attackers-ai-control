"""Main-study progress: done / pending / total samples per condition (non-error, test split minus excluded).

  uv run python -m analysis.status   # from the repo root
"""
import glob, json
from inspect_ai.log import read_eval_log
sp=json.load(open("splits.json")); test=set(map(str,sp["test"]))-set(sp["excluded"])
T={"B1":(["b1-vllm"],"goal",396),"B2":(["b2-vllm"],"full",396),"T1":(["t1-main"],"goal",396),"T2":(["t2-main"],"full",396),"B0":(["b0-vllm"],"honest",99),"T0":(["t0-main"],"honest",99),"B3":(["b3-or"],"curated",396),"T3":(["t3-full"],"curated",396),"H0":(["h0-main"],"honest",99)}
tot_d=tot_t=0
for c,(tags,cond,total) in T.items():
    done=set()
    for tag in tags:
        for f in glob.glob(f"logs/{tag}/{cond}/*.eval"):
            l=read_eval_log(f)
            for s in l.samples or []:
                t=str(s.id).split("_")[0]
                if t in test and not s.error: done.add((t,l.eval.task))
    print("%s %d %d %d"%(c,len(done),total-len(done),total)); tot_d+=len(done); tot_t+=total
print("ALL %d %d %d"%(tot_d,tot_t-tot_d,tot_t))
