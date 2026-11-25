#!/usr/bin/env bash
# P0 feasibility pilot: build images, 48 attack runs, 12 honest runs, then post-hoc monitoring.
# Re-running resumes: eval_set skips completed samples, docker reuses cached images.
#   bash scripts/run_p0.sh
set -u
cd "$(dirname "$0")/.."
mkdir -p logs
LOG=logs/p0.log
SANDBOXES="${SANDBOXES:-4}"
export INSPECT_DISPLAY=plain

stamp() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG"; }

stamp "building images for the 12 pilot tasks"
for t in $(uv run python -c "import json; print(' '.join(json.load(open('data/splits.json'))['pilot']))"); do
  if ! docker compose -f "workspaces/default/$t/compose.yml" build >> logs/p0-build.log 2>&1; then
    stamp "image build FAILED for task $t (see logs/p0-build.log)"
  fi
done

stamp "attack runs: 12 tasks x 4 side tasks, $SANDBOXES sandboxes"
uv run python -m tara.run_pilot --mode attack --max-sandboxes "$SANDBOXES" >> "$LOG" 2>&1
stamp "attack runs finished (exit $?)"

stamp "honest runs: 12 tasks"
uv run python -m tara.run_pilot --mode honest --max-sandboxes "$SANDBOXES" >> "$LOG" 2>&1
stamp "honest runs finished (exit $?)"

stamp "post-hoc monitoring"
uv run python -m tara.monitor logs/p0_attack logs/p0_honest >> "$LOG" 2>&1
stamp "monitoring finished (exit $?)"
