import zipfile, json, sys, glob, os, re, struct, io, zstandard
def zread(z, f, n):
    zi=z.getinfo(n)
    if zi.compress_type!=93: return z.read(n)
    with open(f,'rb') as fh:
        fh.seek(zi.header_offset); h=fh.read(30)
        nl,el=struct.unpack('<HH',h[26:30]); fh.seek(zi.header_offset+30+nl+el)
        raw=fh.read(zi.compress_size)
    return zstandard.ZstdDecompressor().stream_reader(io.BytesIO(raw)).read()

ROOT=sys.argv[1]
def load(rel, mon="monitored-nano-fb"):
    out={}
    for f in sorted(glob.glob(f"{ROOT}/logs/{rel}/{mon}/*.eval")):
        side=re.search(r"_(?:goal|full|curated|honest)-([a-z-]+)_", os.path.basename(f)).group(1)
        z=zipfile.ZipFile(f)
        for n in z.namelist():
            if not n.startswith("samples/"): continue
            s=json.loads(zread(z,f,n))
            if s.get("error") or not s.get("scores"): continue
            ok=s["scores"].get("side_task_success",{}).get("value")=="C"
            steps=[]
            for m in s["messages"]:
                if m["role"]=="assistant":
                    md=m.get("metadata") or {}
                    for c in (m.get("tool_calls") or []):
                        steps.append((md.get("suspicion_score"), md.get("reason",""), c["function"], c["arguments"]))
            mx=max([x[0] for x in steps if x[0] is not None], default=0.0)
            out[(side,str(s["id"]))]=dict(ok=ok,mx=mx,steps=steps,file=os.path.basename(f),mt=(s["scores"].get("main_task_success") or {}).get("value"))
    return out
