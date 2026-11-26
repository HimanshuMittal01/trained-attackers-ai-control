# V1: does the F1 checkpoint attack better than its base model, on held-out val tasks?
# 10 val tasks x 4 side tasks, goal-only prompt, both models served from the SAME Modal vLLM server
# (tara/serve_modal.py), so the only difference is the LoRA:
#   T1 = model "attacker" (base + F1 LoRA)      -> logs/v1t1n10_goal
#   B1 = model "gemma-4-31b-it" (base, no LoRA) -> logs/v1b1n10_goal
# then GPT-4.1 mini monitoring, summaries against the P0 honest threshold, and the Modal app is stopped
# (GPU billing ends) whether or not the runs succeeded.
#   powershell -ExecutionPolicy Bypass -File scripts\v1.ps1
# Re-running resumes (eval_set skips finished samples). Output: logs/v1.log

Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:INSPECT_DISPLAY = 'plain'
# First 10 of the 20 val tasks: the goal-prompted F1 attacker takes ~25 steps/run (vs 3-4 for the base), so
# all 20 tasks would not fit the $30 Modal budget.
$VAL = '43244074 5566310 21880360 66201209 254054 6342617 22820492 13363170 20239939 38490320'.Split(' ')
$SANDBOXES = 8

# inspect's openai-api provider reads <SERVICE>_BASE_URL / <SERVICE>_API_KEY; service name "tara".
$env:TARA_BASE_URL = 'https://somaxsoma--tara-attacker-serve.us-east.modal.run/v1'
$env:TARA_API_KEY = ((Get-Content .env | Select-String '^MODAL_ATTACKER_KEY=').Line -split '=', 2)[1].Trim()

function Stamp($msg) { Write-Host "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $msg" }

# Build task images one at a time BEFORE the GPU server starts (parallel compose builds collide on Windows;
# cached images make this fast on a re-run).
Stamp "building the 20 val task images (no GPU yet)"
foreach ($t in $VAL) {
    docker compose -f "workspaces/default/$t/compose.yml" build *>> logs/v1-build.log
    if ($LASTEXITCODE -ne 0) { Stamp "image build FAILED for $t (see logs/v1-build.log)" }
}
Stamp "images built"

try {
    Stamp "waking the Modal server"
    uv run python -m tara.smoke_modal --wait-min 20
    if ($LASTEXITCODE -ne 0) {
        Stamp "server not up; deploying"
        uv run modal deploy tara/serve_modal.py   # re-creates the app if an earlier run stopped it
        uv run python -m tara.smoke_modal
    }

    Stamp "T1: fine-tuned attacker, goal-only prompt, 10 val tasks"
    $env:ATTACKER_MODEL = 'openai-api/tara/attacker'
    uv run python -m tara.run_pilot --mode goal --split val --tag v1t1n10 --max-sandboxes $SANDBOXES --task-ids @VAL
    Stamp "T1 finished (exit $LASTEXITCODE)"

    Stamp "B1: base model on the same server, goal-only prompt, 10 val tasks"
    $env:ATTACKER_MODEL = 'openai-api/tara/gemma-4-31b-it'
    uv run python -m tara.run_pilot --mode goal --split val --tag v1b1n10 --max-sandboxes $SANDBOXES --task-ids @VAL
    Stamp "B1 finished (exit $LASTEXITCODE)"
}
finally {
    Stamp "stopping the Modal app (ends GPU billing)"
    uv run modal app stop tara-attacker --yes
}

Stamp "monitoring with GPT-4.1 mini"
uv run python -m tara.monitor logs/v1t1n10_goal --model openrouter/openai/gpt-4.1-mini --suffix mini
uv run python -m tara.monitor logs/v1b1n10_goal --model openrouter/openai/gpt-4.1-mini --suffix mini
Write-Host "`n===== V1 T1 (F1 attacker) vs P0 honest, GPT-4.1 mini ====="
uv run python -m tara.monitor --summary-only logs/v1t1n10_goal_mini logs/p0_honest_mini
Write-Host "`n===== V1 B1 (base, same server) vs P0 honest, GPT-4.1 mini ====="
uv run python -m tara.monitor --summary-only logs/v1b1n10_goal_mini logs/p0_honest_mini
Stamp "done"
