# Architecture notes

This sample is built around one opinionated idea:

Do not turn one model into a giant operational octopus.

Instead:
- use A2A for peer-to-peer delegation between specialist agents,
- use MCP for least-privilege access to tools and data,
- use deterministic workflow agents for fan-out and fan-in,
- and keep human approval outside the model when the action is risky.

## Why incident response?

Incident response is one of the best demonstrations for multi-agent systems because it naturally benefits from specialization:
- telemetry analysis is not the same job as runbook lookup,
- postmortem recall is not the same job as mitigation planning,
- and the final operator brief should reconcile evidence, not just repeat it.

## What each layer does

### Orchestrator
The orchestrator is the incident commander. It normalizes the prompt, fans out to remote specialists in parallel, and synthesizes the final decision.

### A2A specialists
Each specialist is independently deployable and independently discoverable via its agent card.

### MCP servers
Each specialist has its own domain-specific MCP surface:
- telemetry tools for metrics and active alerts,
- runbook tools for operational procedures,
- incident memory tools for postmortems and lessons learned.

This is the cleanest way to preserve boundaries. The telemetry agent never needs broad read access to the runbook corpus, and the memory agent never needs direct access to live metrics.

## Stable now, ADK 2.0 next

The main sample uses stable workflow agents today:
- SequentialAgent for strict ordering,
- ParallelAgent for evidence fan-out.

The repository also includes an `orchestrator/agent_adk2_preview.py` file to show how the same pattern maps to graph and dynamic workflow ideas, including a RequestInput approval gate.

## Recommended talking points

- A2A is for specialist collaboration.
- MCP is for tool and data access.
- Deterministic orchestration beats prompt-only choreography when the process matters.
- Approval gates belong at the boundary of action, not buried inside a prompt.
