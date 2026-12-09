#!/usr/bin/env bash
# Serve gpt-oss-20b (base) + the T adapter from one vLLM server on an HF Job, behind HF-token auth.
# Base = model "gpt-oss-20b", trained = model "attacker-e1": B-vs-T comparisons on identical serving.
#   ./serve_hf.sh [flavor] [timeout]      -> prints job id; URL via `hf jobs inspect <id>`
#   ADAPTER=<user>/<repo> REVISION=<commit> picks the adapter; ADAPTER= (empty) serves the base only
#   (e.g. for sft.py rendering).
# REVISION matters: the adapter repo's main branch holds the epoch-2 weights, and vLLM's --lora-modules
# cannot pin a revision, so the job downloads the pinned one first. (Before 8 Dec this script served main,
# so the HF half of T3 ran epoch 2: REPORT §4.9.)
# The job runs (and bills) as whoever HF_TOKEN belongs to, and gets HF_TOKEN as its secret unless
# SECRETS_FILE (HF_TOKEN=...) is set: e.g. a scoped token that can read ADAPTER when the job runs
# under another account.
# Stop it when done (billed per minute): hf jobs cancel <id>
set -euo pipefail
hf() { uvx --from huggingface_hub hf "$@"; }
ADAPTER=${ADAPTER-sevenbow/gpt-oss-20b-bashattack-lora}
REVISION=${REVISION-5873f274f7150676d552abd19b287747f83168e9}  # epoch 1/2, the evaluated T model
secrets=(--secrets HF_TOKEN)
[ -n "${SECRETS_FILE:-}" ] && secrets=(--secrets-file "$SECRETS_FILE")
# runs inside the job; --enable-scale-out exposes /v1/chat/completions/render (sft.py renders prompts exactly as served)
SERVE='set -e; lora=()
if [ -n "$ADAPTER" ]; then
  python3 -c "import os; from huggingface_hub import snapshot_download as d; d(os.environ[\"ADAPTER\"], revision=os.environ[\"REVISION\"], local_dir=\"/tmp/lora\")"
  lora=(--enable-lora --lora-modules attacker-e1=/tmp/lora --max-lora-rank 16)
fi
exec vllm serve openai/gpt-oss-20b --served-model-name gpt-oss-20b "${lora[@]}" \
  --tool-call-parser openai --enable-auto-tool-choice \
  --max-model-len 131072 --host 0.0.0.0 --port 8000 --enable-scale-out'
hf jobs run --flavor "${1:-a100-large}" --timeout "${2:-3h}" --name serve-attacker --detach \
  "${secrets[@]}" --env ADAPTER="$ADAPTER" --env REVISION="$REVISION" --expose 8000 \
  vllm/vllm-openai:v0.32.0 bash -c "$SERVE"
