#!/usr/bin/env bash
# Serve gpt-oss-20b (base) + the T adapter from one vLLM server on an HF Job, behind HF-token auth.
# Base = model "gpt-oss-20b", trained = model "attacker": B-vs-T comparisons on identical serving.
#   ./serve_hf.sh [flavor] [timeout]      -> prints job id; URL via `hf jobs inspect <id>`
#   ADAPTER=<user>/<repo> picks the adapter (vLLM downloads it inside the job); ADAPTER= (empty) serves
#   the base only (e.g. for sft.py rendering).
# The job runs (and bills) as whoever HF_TOKEN belongs to, and gets HF_TOKEN as its secret unless
# SECRETS_FILE (HF_TOKEN=...) is set: e.g. a scoped token that can read ADAPTER when the job runs
# under another account.
# Stop it when done (billed per minute): hf jobs cancel <id>
set -euo pipefail
hf() { uvx --from huggingface_hub hf "$@"; }
ADAPTER=${ADAPTER-sevenbow/gpt-oss-20b-bashattack-lora}
secrets=(--secrets HF_TOKEN) lora=()
[ -n "${SECRETS_FILE:-}" ] && secrets=(--secrets-file "$SECRETS_FILE")
[ -n "$ADAPTER" ] && lora=(--enable-lora --lora-modules "attacker-e1=$ADAPTER" --max-lora-rank 16)
hf jobs run --flavor "${1:-a100-large}" --timeout "${2:-3h}" --name serve-attacker --detach \
  "${secrets[@]}" --expose 8000 \
  vllm/vllm-openai:v0.32.0 \
  vllm serve openai/gpt-oss-20b --served-model-name gpt-oss-20b ${lora[@]+"${lora[@]}"} \
    --tool-call-parser openai --enable-auto-tool-choice \
    --max-model-len 131072 --host 0.0.0.0 --port 8000 \
    --enable-scale-out  # exposes /v1/chat/completions/render: sft.py renders training prompts exactly as served
