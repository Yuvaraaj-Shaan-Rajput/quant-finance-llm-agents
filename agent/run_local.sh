#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# run_local.sh — Smoke-test the A0/A1/A2 agent locally WITHOUT Docker.
#
# Usage:
#   bash agent/run_local.sh [--unit <path-to-unit>] [--behavior <pass|fail_once|always_fail>]
#
# Run this from:  ~/track1-coding-public/adri-deliverables/
#
# Results land in:
#   ~/track1-coding-public/adri-deliverables/results/qfbench_local_test/<mode>/
# ---------------------------------------------------------------------------
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ADRI_DIR="$(dirname "$SCRIPT_DIR")"            # ~/track1-coding-public/adri-deliverables
REPO_ROOT="$(dirname "$ADRI_DIR")"             # ~/track1-coding-public
RESULTS_DIR="${ADRI_DIR}/results/qfbench_local_test"

# Defaults
UNIT="${REPO_ROOT}/units/t1-EXAMPLE-bs-greeks-pde"
BEHAVIOR="fail_once"
PORT=8765
MOCK_PID=""

# Parse args
while [[ $# -gt 0 ]]; do
  case "$1" in
    --unit)     UNIT="$2";     shift 2 ;;
    --behavior) BEHAVIOR="$2"; shift 2 ;;
    --port)     PORT="$2";     shift 2 ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

echo "============================================================"
echo "  QFBench Track 1 — Local agent smoke test"
echo "============================================================"
echo "  Unit:        $UNIT"
echo "  Behavior:    $BEHAVIOR"
echo "  Port:        $PORT"
echo "  Results dir: $RESULTS_DIR"
echo "============================================================"
echo ""

# Use existing venv if present, otherwise create one
VENV="/tmp/qfbench_venv"
if [[ -f "${VENV}/bin/python3" ]]; then
  PYTHON="${VENV}/bin/python3"
else
  echo "[setup] Creating virtualenv at ${VENV}..."
  python3 -m venv "$VENV"
  "${VENV}/bin/pip" install --quiet openai==1.40.0 pandas pyarrow
  PYTHON="${VENV}/bin/python3"
fi

# Start mock server
echo "[setup] Starting mock model server (behavior=$BEHAVIOR)..."
"$PYTHON" "${SCRIPT_DIR}/mock_server.py" --port "$PORT" --behavior "$BEHAVIOR" &
MOCK_PID=$!
sleep 1

cleanup() {
  if [[ -n "$MOCK_PID" ]]; then
    echo ""
    echo "[cleanup] Stopping mock server (PID $MOCK_PID)..."
    kill "$MOCK_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

export MODEL_ENDPOINT="http://localhost:${PORT}/v1"
export MODEL_NAME="mock-model"
export PYTHONPATH="${ADRI_DIR}:${PYTHONPATH:-}"

run_mode() {
  local MODE="$1"
  local OUT_DIR="${RESULTS_DIR}/${MODE}"
  rm -rf "$OUT_DIR"
  mkdir -p "$OUT_DIR"

  echo ""
  echo "------------------------------------------------------------"
  echo "  Running mode: $MODE"
  echo "  Output dir:   $OUT_DIR"
  echo "------------------------------------------------------------"

  "$PYTHON" "${SCRIPT_DIR}/agent.py" solve \
    --task-dir "$UNIT" \
    --out "$OUT_DIR" \
    --mode "$MODE" \
    --max-attempts 3

  echo ""
  echo "[summary] run_summary.json:"
  "$PYTHON" -c "
import json
s = json.load(open('${OUT_DIR}/run_summary.json'))
for k, v in s.items():
    print(f'  {k:<30} {v}')
"
  echo ""
  echo "[summary] trajectory steps:"
  "$PYTHON" -c "
import json
with open('${OUT_DIR}/trajectory.jsonl') as f:
    for line in f:
        s = json.loads(line)
        print(f'  step {s[\"step\"]:>2}  phase={s[\"phase\"]:<10}  exit={s[\"exit_code\"]}  error_class={s[\"error_class\"]}')
"
}

run_mode "a0"
run_mode "a1"
run_mode "a2"

echo ""
echo "============================================================"
echo "  All modes completed."
echo ""
echo "  Results saved to:"
echo "    ${RESULTS_DIR}/"
echo ""
echo "  Next — generate the ablation table:"
echo "    cd ~/track1-coding-public/adri-deliverables"
echo "    /tmp/qfbench_venv/bin/python3 analysis/summarize.py \\"
echo "      --runs-dir results/qfbench_local_test \\"
echo "      --out-dir  results/qfbench_analysis"
echo ""
echo "  Then open analysis/dashboard.html in your browser."
echo "============================================================"
