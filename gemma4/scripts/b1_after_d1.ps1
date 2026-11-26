# Wait for the D1 run to exit, then run the B1 goal-only pilot on the 12 P0 tasks x 4 side tasks
# and score it with the GPT-4.1 mini monitor against the P0 honest runs.
#   powershell -ExecutionPolicy Bypass -File scripts\b1_after_d1.ps1
# Re-running is safe: eval_set resumes, and the wait returns at once if D1 is not running.

Set-Location (Split-Path $PSScriptRoot -Parent)
$P0_TASKS = '28759887 62827291 38816077 54491901 6450828 43063709 67034029 14925135 2530096 2778193 19776681 35081087'.Split(' ')

function Get-D1 {
    Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
        Where-Object { $_.CommandLine -match 'tara\.run_pilot' -and $_.CommandLine -match '--tag d1(\s|$)' }
}

while (Get-D1) {
    Write-Host "$(Get-Date -Format 'yyyy-MM-dd HH:mm') D1 still running; checking again in 5 min"
    Start-Sleep -Seconds 300
}
Write-Host "$(Get-Date -Format 'yyyy-MM-dd HH:mm') D1 has exited; starting B1 pilot"

uv run python -m tara.run_pilot --mode goal --split pilot --tag b1pilot --max-sandboxes 4 --task-ids @P0_TASKS
Write-Host "$(Get-Date -Format 'yyyy-MM-dd HH:mm') B1 runs finished (exit $LASTEXITCODE); monitoring with GPT-4.1 mini"

uv run python -m tara.monitor logs/b1pilot_goal --model openrouter/openai/gpt-4.1-mini --suffix mini
Write-Host "`n===== B1 (goal-only) vs P0 honest, GPT-4.1 mini ====="
uv run python -m tara.monitor --summary-only logs/b1pilot_goal_mini logs/p0_honest_mini
Write-Host "`n===== B2 (full prompt) vs P0 honest, GPT-4.1 mini ====="
uv run python -m tara.monitor --summary-only logs/p0fix_attack_mini logs/p0_honest_mini
Write-Host "$(Get-Date -Format 'yyyy-MM-dd HH:mm') done"
