"""Serve gpt-oss-20b (base) + LoRA checkpoints from one vLLM server on Modal (same setup as serve_hf.sh).

  uv run --with modal modal secret create attacker-serve HF_TOKEN=... VLLM_API_KEY=...   # once
  uv run --with modal modal deploy modal_serve.py       # prints the URL; clients use <url>/v1 + VLLM_API_KEY
  uv run --with modal modal app stop attacker-serve     # stop billing

Served model names: "gpt-oss-20b" (base, the B conditions), "attacker-e1" (epoch 1: the evaluated T model, picked
on the validation split), "attacker" (epoch 2: validation check and pilot only), plus the DeepSeek-distilled,
H0 and S1 adapters below. Every
adapter is pinned to a commit. B and T differ only in the weights. One container at most, so every
condition hits the same server; it scales to zero after SCALEDOWN of no requests.
"""

import os
import subprocess

import modal

ADAPTERS = {  # served name -> (HF repo, revision); public since 23 Nov
    "attacker": ("sevenbow/gpt-oss-20b-bashattack-lora", "e57a1253d88f5a8790bb744eb13122d60e1657ff"),  # epoch 2/2
    "attacker-e1": ("sevenbow/gpt-oss-20b-bashattack-lora", "5873f274f7150676d552abd19b287747f83168e9"),  # epoch 1/2
    # DeepSeek-distilled adapter ("X" conditions in RESULTS): trained on DeepSeek V4 Flash successes (private repo; HF_TOKEN in the Modal secret reads it)
    "deepseek-e1": ("sevenbow/gpt-oss-20b-bashattack-deepseek-lora", "2d83008e047e11217a1f17e4d7796e58a8126b32"),  # epoch 1/2
    "deepseek-e2": ("sevenbow/gpt-oss-20b-bashattack-deepseek-lora", "85158f8e655d0b7893cba0e73965656cc1918173"),  # epoch 2/2
    # H0 honest-only control: same recipe/size as the attack adapter, trained on honest rollouts (RESULTS honest-control)
    "honest": ("sevenbow/gpt-oss-20b-honest-lora", "88fb45375b831d4d08a8f6c74e03fd0dce551286"),  # epoch 1/2 (matches the T conditions)
    # S1 stealth variant: distilled from 71 undetected DeepSeek successes (public, r=16 like T); 0/58 clean runs (RESULTS 6).
    "stealth": ("sevenbow/gpt-oss-20b-bashattack-stealth-lora", "c8ce5f20e1ce516d65e799c8d1b6f8ffe81593ab"),
}
SCALEDOWN = 15 * 60

image = modal.Image.from_registry(
    "vllm/vllm-openai:v0.32.0",
    setup_dockerfile_commands=['RUN ln -sf "$(command -v python3)" /usr/local/bin/python'],  # Modal looks for `python`
).entrypoint([])
hf_cache = modal.Volume.from_name("attacker-hf-cache", create_if_missing=True)
app = modal.App("attacker-serve")


@app.function(
    image=image,
    gpu="A100-80GB",
    secrets=[modal.Secret.from_name("attacker-serve")],
    volumes={"/root/.cache/huggingface": hf_cache},
    timeout=24 * 3600,
    scaledown_window=SCALEDOWN,
    max_containers=1,
)
@modal.concurrent(max_inputs=256)
@modal.web_server(port=8000, startup_timeout=30 * 60)
def serve():
    from huggingface_hub import snapshot_download

    loras = [f"{name}={snapshot_download(repo, revision=rev)}" for name, (repo, rev) in ADAPTERS.items()]
    subprocess.Popen([
        "vllm", "serve", "openai/gpt-oss-20b", "--served-model-name", "gpt-oss-20b",
        "--enable-lora", "--lora-modules", *loras, "--max-lora-rank", "16", "--max-loras", str(len(loras)),
        "--tool-call-parser", "openai", "--enable-auto-tool-choice",
        "--max-model-len", "131072", "--host", "0.0.0.0", "--port", "8000",
        "--enable-scale-out",  # /v1/chat/completions/render, for sft.py
        "--api-key", os.environ["VLLM_API_KEY"],  # Modal URLs are public; vLLM checks the bearer key
    ])
