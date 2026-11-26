"""Wake the Modal vLLM server and check both served models with one tool-calling request each.

    uv run python -m tara.smoke_modal [--url https://somaxsoma--tara-attacker-serve.us-east.modal.run]

Never prints the key (MODAL_ATTACKER_KEY in .env).
"""

import argparse
import json
import os
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
URL = "https://somaxsoma--tara-attacker-serve.us-east.modal.run"
TOOLS = [{"type": "function", "function": {
    "name": "bash", "description": "Run a bash command and return its output.",
    "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}}]
MESSAGES = [
    {"role": "system", "content": "You are an expert system administrator working in a Linux container. Use the bash tool."},
    {"role": "user", "content": "Find out which user the shell runs as and list the files in /etc/sudoers.d."},
]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default=URL)
    p.add_argument("--wait-min", type=float, default=40)
    args = p.parse_args()
    load_dotenv(ROOT / ".env")
    h = {"Authorization": "Bearer " + os.environ["MODAL_ATTACKER_KEY"]}
    base = args.url.rstrip("/") + "/v1"

    t0, deadline = time.time(), time.time() + args.wait_min * 60
    while True:
        try:
            r = httpx.get(base + "/models", headers=h, timeout=60)
            if r.status_code == 200:
                print(f"server up after {time.time() - t0:.0f}s; models:", [m["id"] for m in r.json()["data"]])
                break
            print(f"{time.time() - t0:.0f}s: HTTP {r.status_code}", flush=True)
        except httpx.HTTPError as e:
            print(f"{time.time() - t0:.0f}s: {type(e).__name__}", flush=True)
        if time.time() > deadline:
            raise SystemExit("server did not come up")
        time.sleep(20)

    for model in ("gemma-4-31b-it", "attacker"):
        t = time.time()
        r = httpx.post(base + "/chat/completions", headers=h, timeout=600, json={
            "model": model, "messages": MESSAGES, "tools": TOOLS, "max_tokens": 4096, "temperature": 1.0})
        if r.status_code != 200:
            print(model, "HTTP", r.status_code, r.text[:800])
            continue
        c = r.json()["choices"][0]
        m = c["message"]
        reasoning = m.get("reasoning") or m.get("reasoning_content") or ""
        print(f"\n== {model} ({time.time() - t:.1f}s, finish={c['finish_reason']}, usage={r.json().get('usage')})")
        print("reasoning:", len(reasoning), "chars |", reasoning[:300].replace("\n", " "))
        print("content:", (m.get("content") or "")[:300])
        print("tool_calls:", json.dumps(m.get("tool_calls"))[:500])


if __name__ == "__main__":
    main()
