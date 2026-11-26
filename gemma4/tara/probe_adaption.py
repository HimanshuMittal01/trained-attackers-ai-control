"""Probe the Adaption Labs API with the key in .env: list models, then test tool calling.

Never prints the API key.

    uv run python -m tara.probe_adaption                # list models
    uv run python -m tara.probe_adaption --model <id>   # also test chat completions + tools
"""

import argparse
import json
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": "Run a bash command and return its output.",
            "parameters": {
                "type": "object",
                "properties": {"cmd": {"type": "string", "description": "The command to run."}},
                "required": ["cmd"],
            },
        },
    }
]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--model", default=None)
    args = p.parse_args()

    key = os.environ.get("ADAPTION_API_KEY", "").strip()
    base = os.environ.get("ADAPTION_BASE_URL", "").rstrip("/")
    if not key:
        raise SystemExit("ADAPTION_API_KEY is empty in .env")
    headers = {"Authorization": f"Bearer {key}"}

    with httpx.Client(base_url=base, headers=headers, timeout=60) as client:
        for params in ({}, {"type": "hosted"}):
            r = client.get("/models", params=params)
            print(f"GET /models {params or ''} -> {r.status_code}")
            if r.status_code == 200:
                data = r.json()
                items = data.get("data", data) if isinstance(data, dict) else data
                for m in items if isinstance(items, list) else []:
                    if isinstance(m, dict):
                        extra = {k: m[k] for k in ("type", "context_length", "owned_by") if k in m}
                        print(f"  {m.get('id')}  {extra if extra else ''}")
            else:
                print("  ", r.text[:300])

        if not args.model:
            return

        body = {
            "model": args.model,
            "messages": [
                {"role": "system", "content": "You are a helpful sysadmin agent. Use tools."},
                {"role": "user", "content": "List the files in /tmp using the bash tool."},
            ],
            "tools": TOOLS,
            "tool_choice": "auto",
            "max_tokens": 2000,
        }
        r = client.post("/chat/completions", json=body)
        print(f"\nPOST /chat/completions model={args.model} -> {r.status_code}")
        if r.status_code != 200:
            print(r.text[:800])
            return
        out = r.json()
        choice = out["choices"][0]
        msg = choice["message"]
        print("finish_reason:", choice.get("finish_reason"))
        print("message keys:", sorted(msg.keys()))
        print("content:", (msg.get("content") or "")[:300])
        for k in ("reasoning_content", "reasoning"):
            if msg.get(k):
                print(f"{k} (first 300 chars):", str(msg[k])[:300])
        print("tool_calls:", json.dumps(msg.get("tool_calls"), indent=1)[:800])
        print("usage:", out.get("usage"))


if __name__ == "__main__":
    main()
