#!/usr/bin/env bash
set -euo pipefail

for port in 8000 8101 8102 8103 8104; do
  echo "Checking agent card on port ${port}"
  curl -sf "http://localhost:${port}/.well-known/agent-card.json" | jq '{name, description, version}'
  echo
 done

cat <<'EOF'
Suggested demo prompt for the orchestrator:

Investigate the active checkout-api incident. I need:
1. the most likely root cause,
2. the strongest evidence,
3. the safest immediate mitigation,
4. whether rollback needs human approval,
5. and a concise executive brief.
EOF
