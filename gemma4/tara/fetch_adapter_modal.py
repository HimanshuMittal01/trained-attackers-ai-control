"""Download the F1 AutoScientist checkpoint straight into the Modal volume tara-f1 (laptop downloads of the
911 MB archive kept breaking off). Separate app from serve_modal.py so the server never depends on this
secret. Needs a Modal secret `adaption-api-key` holding ADAPTION_API_KEY, created by the user:
  uv run modal secret create adaption-api-key ADAPTION_API_KEY=<key>
  uv run modal run --detach tara/fetch_adapter_modal.py
"""

import os

import modal

image = modal.Image.debian_slim(python_version="3.12").uv_pip_install("zstandard")
f1 = modal.Volume.from_name("tara-f1")
app = modal.App("tara-fetch-adapter")


@app.function(image=image, timeout=2 * 60 * 60, volumes={"/adapters": f1}, cpu=2,
              secrets=[modal.Secret.from_name("adaption-api-key")])
def fetch_adapter(run_id: str = "1c8d7c7b-64dd-41f7-919a-4302bcdfe6ee"):
    """Download the AutoScientist checkpoint straight into the tara-f1 volume and unpack it; /adapters/f1
    then points at the directory holding adapter_config.json. Needs a Modal secret `adaption-api-key`
    holding ADAPTION_API_KEY (created by the user).
    uv run modal run --detach tara/fetch_adapter_modal.py"""
    import json
    import tarfile
    import time
    import urllib.request

    url = f"https://api.prod.adaptionlabs.ai/api/v1/autoscientist/{run_id}/download"
    tgz = "/adapters/f1.tgz"
    for attempt in range(10):
        if attempt == 0 and os.path.exists(tgz) and os.path.getsize(tgz) == 911192836:
            break  # already downloaded
        try:
            req = urllib.request.Request(url, headers={"Authorization": "Bearer " + os.environ["ADAPTION_API_KEY"]})
            with urllib.request.urlopen(req, timeout=300) as r, open(tgz, "wb") as f:
                total = int(r.headers["Content-Length"])
                while chunk := r.read(1 << 22):
                    f.write(chunk)
            if os.path.getsize(tgz) == total:
                break
            print(f"attempt {attempt}: short read {os.path.getsize(tgz)} of {total}")
        except Exception as e:
            print(f"attempt {attempt}: {type(e).__name__} {e}")
        time.sleep(10)
    else:
        raise RuntimeError("download failed")
    print("downloaded", os.path.getsize(tgz), "bytes")
    import zstandard

    with open(tgz, "rb") as fh:
        zstd = fh.read(4) == bytes.fromhex("28b52ffd")
    src_f = zstandard.ZstdDecompressor().stream_reader(open(tgz, "rb")) if zstd else None
    with (tarfile.open(fileobj=src_f, mode="r|") if zstd else tarfile.open(tgz)) as t:
        t.extractall("/adapters/f1_raw", filter="data")
    cfgs = [os.path.join(d, "adapter_config.json") for d, _, fs in os.walk("/adapters/f1_raw") if "adapter_config.json" in fs]
    print("adapter configs:", cfgs)
    if len(cfgs) == 1:
        src = os.path.dirname(cfgs[0])
        if os.path.islink("/adapters/f1"):
            os.remove("/adapters/f1")
        os.symlink(src, "/adapters/f1")
        print(json.dumps(json.load(open(cfgs[0])), indent=1)[:3000])
        print("files:", {x: os.path.getsize(os.path.join(src, x)) for x in os.listdir(src)})
    f1.commit()


@app.function(image=image, volumes={"/adapters": f1}, timeout=600)
def inspect(path: str = "/adapters/f1.tgz"):
    """uv run modal run tara/fetch_adapter_modal.py::inspect"""
    import zipfile

    with open(path, "rb") as f:
        head = f.read(64)
        f.seek(-64, 2)
        tail = f.read()
    print("size", os.path.getsize(path), "head", head, "tail", tail)
    print("is zip:", zipfile.is_zipfile(path))


@app.function(image=image, volumes={"/adapters": f1}, timeout=600)
def training_log():
    """Loss history + bundled chat template hash. uv run modal run tara/fetch_adapter_modal.py::training_log"""
    import hashlib
    import json

    st = json.load(open("/adapters/f1_raw/trainer_state.json"))
    print({k: v for k, v in st.items() if k != "log_history"})
    hist = st["log_history"]
    print("log entries:", len(hist), "keys:", sorted({k for h in hist for k in h}))
    ev = [(h["step"], round(h["epoch"], 2), round(h["eval_loss"], 4)) for h in hist if "eval_loss" in h]
    print("eval_loss (step, epoch, loss):", ev)
    tr = [h for h in hist if "loss" in h]
    per = max(1, len(tr) // 12)
    print("train loss, mean per window:", [(tr[i]["step"], round(sum(x["loss"] for x in tr[i:i + per]) / len(tr[i:i + per]), 4)) for i in range(0, len(tr), per)])
    print("learning rates seen:", sorted({h["learning_rate"] for h in tr})[:5], "...")
    print("template sha256:", hashlib.sha256(open("/adapters/f1_raw/chat_template.jinja", "rb").read()).hexdigest())
