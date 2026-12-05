Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PYTHONUTF8 = '1'
foreach ($m in @(@('openrouter/openai/gpt-4.1-nano','fhnano'), @('openrouter/openai/gpt-4.1-mini','fhmini'))) {
  foreach ($d in 'p0_honest','oab0_honest','oat0_honest','oab2_attack','oat2_attack','v1b1n10_goal','v1t1n10_goal') {
    "$(Get-Date -Format HH:mm:ss) $($m[1]) $d"
    uv run python -m tara.monitor "logs/$d" --model $m[0] --suffix $m[1] --formatter prefix 2>&1 | Select-String -NotMatch 'No valid scores' | Select -Last 2
  }
}
"$(Get-Date -Format HH:mm:ss) done"
