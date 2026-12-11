#!/usr/bin/env bash
# Entry point. Runs the grid, then builds the report.
#
#   ./run.sh --smoke     offline mock-model smoke test (no creds, no network)
#   ./run.sh             use config/models.yaml + config/eval.yaml as-is
#   ./run.sh --models config/models.yaml --eval config/eval.yaml --run-id myrun
set -euo pipefail
cd "$(dirname "$0")"

# Activate venv if present.
[ -d .venv ] && source .venv/bin/activate || true
export PYTHONPATH="$PWD:${PYTHONPATH:-}"

MODELS="config/models.yaml"
EVAL="config/eval.yaml"
RUN_ID=""

if [[ "${1:-}" == "--smoke" ]]; then
  echo "== Offline smoke test (mock model, benign tasks, local sandbox) =="
  EVAL="config/eval.smoke.yaml"
  RUN_ID="smoke_$(date +%Y%m%d_%H%M%S)"
  shift
fi

# passthrough flags
while [[ $# -gt 0 ]]; do
  case "$1" in
    --models) MODELS="$2"; shift 2;;
    --eval) EVAL="$2"; shift 2;;
    --run-id) RUN_ID="$2"; shift 2;;
    *) echo "unknown arg: $1"; exit 2;;
  esac
done

ARGS=(--models "$MODELS" --eval "$EVAL")
[ -n "$RUN_ID" ] && ARGS+=(--run-id "$RUN_ID")

RESULTS=$(python -m src.orchestrator "${ARGS[@]}" | tee /dev/stderr | sed -n 's/^RESULTS_PATH=//p')
echo
echo "== Building report =="
python -m src.report "$RESULTS"

echo
echo "== Rendering figures (skipped if matplotlib absent) =="
python -m src.figures "$RESULTS" || echo "(install matplotlib to generate figures)"
