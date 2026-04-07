PYTHON ?= python3

.PHONY: install run-orchestrator run-telemetry run-runbook run-memory run-planner run-all web smoke validate

install:
	$(PYTHON) -m pip install -r requirements.txt

run-orchestrator:
	PYTHONPATH=. $(PYTHON) -m uvicorn orchestrator.api:app --host 0.0.0.0 --port 8000

run-telemetry:
	PYTHONPATH=. $(PYTHON) -m uvicorn remote_a2a.telemetry_correlator.agent:app --host 0.0.0.0 --port 8101

run-runbook:
	PYTHONPATH=. $(PYTHON) -m uvicorn remote_a2a.runbook_resolver.agent:app --host 0.0.0.0 --port 8102

run-memory:
	PYTHONPATH=. $(PYTHON) -m uvicorn remote_a2a.incident_memory.agent:app --host 0.0.0.0 --port 8103

run-planner:
	PYTHONPATH=. $(PYTHON) -m uvicorn remote_a2a.remediation_planner.agent:app --host 0.0.0.0 --port 8104

run-all:
	bash scripts/start_demo.sh

web:
	PYTHONPATH=. adk web .

smoke:
	bash scripts/smoke_test.sh

validate:
	$(PYTHON) scripts/validate_local.py
