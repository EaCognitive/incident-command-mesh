"""ADK 2.0 alpha workflow sketch.

This file is intentionally separate from the stable demo agent. The core repository ships
with stable orchestration primitives first, and then shows how the same topology could be
migrated into an ADK 2.0 graph or dynamic workflow once the alpha surface stabilizes.
"""

from __future__ import annotations

import asyncio
from typing import Any, AsyncGenerator

from google.adk import Context, Workflow
from google.adk.events import RequestInput
from google.adk.workflow import BaseNode, node

from orchestrator.agent import (
    decision_synthesizer,
    incident_triage,
    memory_specialist,
    runbook_specialist,
    telemetry_specialist,
)


@node(rerun_on_resume=True)
async def parallel_evidence(ctx: Context, node_input: str) -> dict[str, Any]:
    telemetry, runbook, memory = await asyncio.gather(
        ctx.run_node(telemetry_specialist, input_data=node_input),
        ctx.run_node(runbook_specialist, input_data=node_input),
        ctx.run_node(memory_specialist, input_data=node_input),
    )
    return {
        "telemetry": telemetry,
        "runbook": runbook,
        "memory": memory,
    }


class ApprovalGate(BaseNode):
    rerun_on_resume = False

    def get_name(self) -> str:
        return "approval_gate"

    async def run(self) -> AsyncGenerator[Any, None]:
        yield RequestInput(
            message=(
                "Approve the proposed rollback or traffic shift? Reply with approve or deny."
            )
        )


@node(rerun_on_resume=True)
async def incident_workflow(ctx: Context, node_input: str) -> str:
    incident_packet = await ctx.run_node(incident_triage, input_data=node_input)
    evidence = await ctx.run_node(parallel_evidence, input_data=str(incident_packet))
    draft_brief = await ctx.run_node(decision_synthesizer, input_data=str(evidence))
    approval = await ctx.run_node(ApprovalGate(), input_data=draft_brief)
    return f"{draft_brief}\n\nApproval decision: {approval}"


root_agent = Workflow(
    name="incident_command_graph_preview",
    edges=[("START", incident_workflow)],
)
