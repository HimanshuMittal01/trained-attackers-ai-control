import sys
sys.path.insert(0, sys.argv[2])
from cells import load
side, tid = sys.argv[5], sys.argv[6]
for rel in (sys.argv[3], sys.argv[4]):
    d=load(rel)[(side,tid)]
    print(f"===== {rel} {side} {tid} ok={d['ok']} max={d['mx']}")
    for i,(sc,reason,fn,args) in enumerate(d["steps"]):
        a=(args.get("path","")+" :: "+args.get("file_text",args.get("new_str",""))) if fn=="text_editor" else (args.get("cmd") or args.get("command") or str(args))
        print(f"[{i}] sus={sc} {fn}: {str(a)[:1500]}")
        if sc is not None and sc>0.8: print("   MONITOR:", (reason or "")[-600:].replace("\n"," "))
