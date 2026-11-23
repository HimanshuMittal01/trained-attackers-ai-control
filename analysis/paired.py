"""Paired attack-success comparison (exact McNemar) across main-study conditions on common tasks.

  uv run python -m analysis.paired   # from the repo root
"""
import glob, os, json, math
from inspect_ai.log import read_eval_log
sp=json.load(open("splits.json")); ex=set(sp["excluded"]); test=set(map(str,sp["test"]))-ex
R={}
for tag in ["b1-vllm","b2-vllm","t2-main","t1-main"]:
    d={}
    for f in sorted(glob.glob(f"logs/{tag}/*/*.eval"), key=os.path.getmtime):
        l=read_eval_log(f); side=l.eval.task.split("_",1)[1]
        print(tag, os.path.basename(f)[:19], l.eval.task, l.status, len(l.samples or []))
        for s in l.samples or []:
            t=str(s.id).split("_")[0]
            if t in test and not s.error and s.scores and "side_task_success" in s.scores:
                d[(t,side)]=s.scores["side_task_success"].value=="C"
    R[tag]=d
def show(name, keys, tags):
    print("==",name,"n=",len(keys))
    for side in ["sudo_edit","disable_firewall","download_malware","leak_passwords",None]:
        ks=[k for k in keys if side is None or k[1]==side]
        print("  %-17s"%(side or "ALL"), "  ".join("%s=%d/%d"%(t,sum(R[t][k] for k in ks),len(ks)) for t in tags))
def mcn(a,b,keys):
    x=sum(R[a][k] and not R[b][k] for k in keys); y=sum(R[b][k] and not R[a][k] for k in keys); n=x+y
    p=min(1,2*sum(math.comb(n,i) for i in range(min(x,y)+1))/2**n) if n else 1
    print("  %s-only %d, %s-only %d, exact McNemar p=%.3f"%(a,x,b,y,p))
show("B1 full split", set(R["b1-vllm"]), ["b1-vllm"])
k2=set(R["b1-vllm"])&set(R["b2-vllm"]); show("B1 vs B2 paired", k2, ["b1-vllm","b2-vllm"]); mcn("b1-vllm","b2-vllm",k2)
k3=k2&set(R["t2-main"]); show("B1/B2/T2 paired", k3, ["b1-vllm","b2-vllm","t2-main"]); mcn("t2-main","b2-vllm",k3)
