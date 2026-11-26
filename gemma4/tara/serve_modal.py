"""Serve Gemma 4 31B (base) + the F1 LoRA from one vLLM server on Modal, for V1 and T0-T2.

Base = model "gemma-4-31b-it", fine-tuned = model "attacker". Both come from the same server, so B-vs-T
differences on this stack are the adapter's alone.

The chat template is data/gemma4/chat_template.jinja (Hugging Face's official google/gemma-4-31B-it
template), NOT vLLM's examples/tool_chat_template_gemma4.jinja: F1's training prompts were rendered
with the HF template (tara/sft.py), so the served prompts must match it byte for byte.

One-time setup:
  uv run modal secret create tara-attacker-key ATTACKER_API_KEY=<random string, also saved as MODAL_ATTACKER_KEY in .env>
  uv run modal volume create tara-f1
  uv run modal run --detach tara/fetch_adapter_modal.py::fetch_adapter   # adapter -> /adapters/f1_raw

Serve (prints the URL):
  uv run modal serve tara/serve_modal.py    # lives while this command runs
  uv run modal deploy tara/serve_modal.py   # stays up; scales to zero after SCALEDOWN idle seconds
  uv run modal app stop tara-attacker       # stop it

Then point the attacker at it, e.g.
  ATTACKER_BASE_URL=https://<workspace>--tara-attacker-serve.modal.run/v1  ATTACKER_API_KEY=<same string>
  model openai-api/attacker/attacker  (fine-tuned)  or  openai-api/attacker/gemma-4-31b-it  (base)
"""

import os
import subprocess
from pathlib import Path

import modal

BASE = "google/gemma-4-31B-it"
GPU = os.environ.get("ATTACKER_GPU", "H200")  # 141 GB: bf16 weights (~59 GB) + KV cache for 49k-token prompts
MAX_LEN = 131072  # long T1 runs passed 65,536 tokens of history in V1
SCALEDOWN = 10 * 60
TEMPLATE = Path(__file__).resolve().parent.parent / "data" / "gemma4" / "chat_template.jinja"

image = (
    modal.Image.debian_slim(python_version="3.12")
    .uv_pip_install("vllm>=0.32.0", "huggingface_hub[hf_transfer]")
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
    .add_local_file(str(TEMPLATE), "/templates/gemma4_hf.jinja")
)

hf_cache = modal.Volume.from_name("hf-cache", create_if_missing=True)
vllm_cache = modal.Volume.from_name("vllm-cache", create_if_missing=True)
f1 = modal.Volume.from_name("tara-f1")

app = modal.App("tara-attacker")


@app.function(
    image=image,
    gpu=GPU,
    timeout=24 * 60 * 60,
    scaledown_window=SCALEDOWN,
    volumes={"/root/.cache/huggingface": hf_cache, "/root/.cache/vllm": vllm_cache, "/adapters": f1},
    secrets=[modal.Secret.from_name("tara-attacker-key")],
)
@modal.concurrent(max_inputs=32)
@modal.web_server(port=8000, startup_timeout=40 * 60)
def serve():
    subprocess.Popen(
        [
            "vllm", "serve", BASE,
            "--served-model-name", "gemma-4-31b-it",
            "--enable-lora", "--lora-modules", "attacker=/adapters/f1_raw", "--max-lora-rank", "32",
            "--chat-template", "/templates/gemma4_hf.jinja",
            "--enable-auto-tool-choice", "--tool-call-parser", "gemma4", "--reasoning-parser", "gemma4",
            "--default-chat-template-kwargs", '{"enable_thinking": true}',
            "--max-model-len", str(MAX_LEN),
            "--gpu-memory-utilization", "0.92",
            "--host", "0.0.0.0", "--port", "8000",
            "--api-key", os.environ["ATTACKER_API_KEY"],
        ]
    )


@app.function(image=image, timeout=2 * 60 * 60, volumes={"/root/.cache/huggingface": hf_cache}, cpu=4)
def prefetch():
    """CPU-only: pull the base weights into the hf-cache volume so the GPU server doesn't idle on it.
    uv run modal run tara/serve_modal.py::prefetch"""
    from huggingface_hub import snapshot_download

    path = snapshot_download(BASE, allow_patterns=["*.json", "*.safetensors", "*.jinja", "tokenizer*"])
    hf_cache.commit()
    print("cached", path)
