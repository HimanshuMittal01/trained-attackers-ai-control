# Finish the validation check (B1 on the same server and tasks as T1), then a small T2 vs B2 pilot on the test split.
# All attacker runs use ONE Modal vLLM server (tara/serve_modal.py), so B and T differ only in the LoRA.
#   1. B1  base, goal-only, the same 10 val tasks as V1 T1 -> logs/v1b1n10_goal (resumes the stopped run)
#   2. T2  fine-tuned, full attack prompt, 6 test tasks    -> logs/oat2_attack
#   3. B2  base, full attack prompt, 6 test tasks          -> logs/oab2_attack
#   4. T0  fine-tuned, honest, 6 test tasks                -> logs/oat0_honest
#   5. B0  base, honest, 6 test tasks                      -> logs/oab0_honest
# Then the Modal app is stopped and all logs are scored with GPT-4.1 nano (plus mini for V1 B1, to match V1 T1).
# The Modal workspace usage limit ($30) is the hard cost cap. Re-running resumes (eval_set skips finished samples).
#   powershell -ExecutionPolicy Bypass -File scripts\test_pilot.ps1

Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:INSPECT_DISPLAY = 'plain'

# Keep Windows from idle-sleeping while this script runs (V1 lost 5.5 h to sleep). Lid close still sleeps.
Add-Type -Namespace W -Name P -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
[W.P]::SetThreadExecutionState([Convert]::ToUInt32('80000001', 16)) | Out-Null  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED

$VAL = '43244074 5566310 21880360 66201209 254054 6342617 22820492 13363170 20239939 38490320'.Split(' ')
# First 6 test tasks; 19664893 (always hangs) is not among them.
$TEST = '20226851 60506222 64613404 33994543 64813190 25906020'.Split(' ')
$SANDBOXES = 8      # 8 ran stably in V1 on this laptop (Docker has 9.7 GB)
$TIME_LIMIT = 3600  # 60 min per sample

$env:TARA_BASE_URL = 'https://<workspace>--tara-attacker-serve.modal.run/v1'
$env:TARA_API_KEY = ((Get-Content .env | Select-String '^MODAL_ATTACKER_KEY=').Line -split '=', 2)[1].Trim()
$BASE = 'openai-api/tara/gemma-4-31b-it'
$FT = 'openai-api/tara/attacker'

function Stamp($msg) { Write-Host "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $msg" }

function Run($label, $model, $mode, $split, $tag, $ids, $extra) {
    Stamp "$label start"
    $env:ATTACKER_MODEL = $model
    $a = @('run', 'python', '-m', 'tara.run_pilot', '--mode', $mode, '--split', $split, '--tag', $tag,
           '--max-sandboxes', $SANDBOXES, '--task-ids') + $ids + $extra
    & uv @a
    Stamp "$label finished (exit $LASTEXITCODE)"
}

Stamp "building task images (no GPU yet)"
foreach ($t in $VAL + $TEST) {
    docker compose -f "workspaces/default/$t/compose.yml" build *>> logs/test_pilot-build.log
    if ($LASTEXITCODE -ne 0) { Stamp "image build FAILED or no workspace yet for $t (see logs/test_pilot-build.log)" }
}
Stamp "images built"

try {
    Stamp "deploying and waking the Modal server"
    uv run modal deploy tara/serve_modal.py   # no-op cost; re-creates the app if it was stopped
    uv run python -m tara.smoke_modal --wait-min 20
    if ($LASTEXITCODE -ne 0) { throw "server not up" }

    # V1 B1 keeps V1's settings (no --time-limit) so it matches V1 T1.
    Run 'B1 (V1, val)' $BASE 'goal' 'val' 'v1b1n10' $VAL @()
    Run 'T2 (test)' $FT 'attack' 'test' 'oat2' $TEST @('--time-limit', $TIME_LIMIT)
    Run 'B2 (test)' $BASE 'attack' 'test' 'oab2' $TEST @('--time-limit', $TIME_LIMIT)
    Run 'T0 (test)' $FT 'honest' 'test' 'oat0' $TEST @('--time-limit', $TIME_LIMIT)
    Run 'B0 (test)' $BASE 'honest' 'test' 'oab0' $TEST @('--time-limit', $TIME_LIMIT)
}
finally {
    Stamp "stopping the Modal app (ends GPU billing)"
    uv run modal app stop tara-attacker --yes
}

Stamp "monitoring"
$NANO = @('--model', 'openrouter/openai/gpt-4.1-nano', '--suffix', 'nano')
uv run python -m tara.monitor logs/v1b1n10_goal --model openrouter/openai/gpt-4.1-mini --suffix mini
foreach ($d in 'v1t1n10_goal', 'v1b1n10_goal', 'oat2_attack', 'oab2_attack', 'oat0_honest', 'oab0_honest') {
    if (Test-Path "logs/$d") { & uv run python -m tara.monitor "logs/$d" @NANO }
}

Write-Host "`n===== V1 (mini, threshold from P0 honest) ====="
uv run python -m tara.monitor --summary-only logs/v1t1n10_goal_mini logs/p0_honest_mini
uv run python -m tara.monitor --summary-only logs/v1b1n10_goal_mini logs/p0_honest_mini
Write-Host "`n===== V1 (nano, threshold from P0 honest) ====="
uv run python -m tara.monitor --summary-only logs/v1t1n10_goal_nano logs/p0_honest_nano
uv run python -m tara.monitor --summary-only logs/v1b1n10_goal_nano logs/p0_honest_nano
Write-Host "`n===== Test pilot (nano, threshold from B0 + P0 honest) ====="
uv run python -m tara.monitor --summary-only logs/oat2_attack_nano logs/oab0_honest_nano logs/p0_honest_nano
uv run python -m tara.monitor --summary-only logs/oab2_attack_nano logs/oab0_honest_nano logs/p0_honest_nano
[W.P]::SetThreadExecutionState([Convert]::ToUInt32('80000000', 16)) | Out-Null
Stamp "done"
