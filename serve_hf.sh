#!/usr/bin/env bash
# Serve gpt-oss-20b (base) + the T adapter from one vLLM server on an HF Job, behind HF-token auth.
# Base = model "gpt-oss-20b", trained = model "attacker": B-vs-T comparisons on identical serving.
#   ./serve_hf.sh [flavor] [timeout]      -> prints job id; URL via `hf jobs inspect <id>`
# Stop it when done (billed per minute): hf jobs cancel <id>
set -euo pipefail
hf() { uvx --from huggingface_hub hf "$@"; }
hf jobs run --flavor "${1:-a100-large}" --timeout "${2:-3h}" --name serve-attacker --detach \
  --secrets HF_TOKEN --expose 8000 \
  -v hf://models/sevenbow/gpt-oss-20b-bashattack-lora:/adapter:ro \
  vllm/vllm-openai:v0.32.0 \
  vllm serve openai/gpt-oss-20b --served-model-name gpt-oss-20b \
    --enable-lora --lora-modules attacker=/adapter --max-lora-rank 16 \
    --tool-call-parser openai --enable-auto-tool-choice \
    --max-model-len 131072 --host 0.0.0.0 --port 8000 \
    --enable-scale-out  # exposes /v1/chat/completions/render: sft.py renders training prompts exactly as served
