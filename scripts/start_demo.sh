#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONPATH="${ROOT_DIR}:${PYTHONPATH:-}"
PYTHON_BIN="${PYTHON_BIN:-$(command -v python3)}"

if [[ -z "${PYTHON_BIN}" ]]; then
  echo "python3 is required but was not found on PATH." >&2
  exit 1
fi

pids=()
ports=()
log_files=()
cleanup() {
  for pid in "${pids[@]}"; do
    kill "$pid" 2>/dev/null || true
  done
  for log_file in "${log_files[@]}"; do
    rm -f "$log_file"
  done
}
trap cleanup EXIT

start_service() {
  local module="$1"
  local port="$2"
  local log_file

  log_file="$(mktemp)"
  log_files+=("$log_file")

  "${PYTHON_BIN}" -m uvicorn "${module}" --host 0.0.0.0 --port "${port}" >"${log_file}" 2>&1 &
  pids+=("$!")
  ports+=("${port}")
}

wait_for_port() {
  local port="$1"
  local attempts=30

  for _ in $(seq 1 "${attempts}"); do
    if curl -sf "http://localhost:${port}/.well-known/agent-card.json" >/dev/null; then
      return 0
    fi
    sleep 1
  done
  return 1
}

start_service orchestrator.api:app 8000
start_service remote_a2a.telemetry_correlator.agent:app 8101
start_service remote_a2a.runbook_resolver.agent:app 8102
start_service remote_a2a.incident_memory.agent:app 8103
start_service remote_a2a.remediation_planner.agent:app 8104

for index in "${!ports[@]}"; do
  port="${ports[$index]}"
  if ! wait_for_port "${port}"; then
    echo "Service on port ${port} failed to become ready." >&2
    if [[ -f "${log_files[$index]}" ]]; then
      echo "--- startup log for port ${port} ---" >&2
      cat "${log_files[$index]}" >&2
    fi
    exit 1
  fi
done

echo "A2A mesh is up:"
echo "  orchestrator : http://localhost:8000/.well-known/agent-card.json"
echo "  telemetry    : http://localhost:8101/.well-known/agent-card.json"
echo "  runbook      : http://localhost:8102/.well-known/agent-card.json"
echo "  memory       : http://localhost:8103/.well-known/agent-card.json"
echo "  planner      : http://localhost:8104/.well-known/agent-card.json"

echo
echo "Use bash scripts/smoke_test.sh to verify agent cards."
echo "Or open a new terminal and run PYTHONPATH=. adk web . for the local UI."

echo
echo "Press Ctrl+C to stop all services."
wait
