from __future__ import annotations

from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.agents.llm_agent import LlmAgent

from common.config import (
    GENERATION_CONFIG,
    MODEL,
    PLANNER_A2A_URL,
    a2a_host,
    a2a_port,
    a2a_protocol,
)
from common.prompts import PLANNER_PROMPT
from common.telemetry import bootstrap_telemetry

bootstrap_telemetry("incident-remediation-planner")

root_agent = LlmAgent(
    name="remediation_planner",
    model=MODEL,
    description="Builds a step-by-step mitigation and rollback plan from the evidence bundle.",
    instruction=PLANNER_PROMPT,
    generate_content_config=GENERATION_CONFIG,
    output_key="remediation_plan",
)

app = to_a2a(
    root_agent,
    host=a2a_host(PLANNER_A2A_URL),
    port=a2a_port(PLANNER_A2A_URL),
    protocol=a2a_protocol(PLANNER_A2A_URL),
)
