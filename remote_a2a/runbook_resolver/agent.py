from __future__ import annotations

from pathlib import Path
import sys

from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.agents.llm_agent import LlmAgent
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters

from common.config import (
    GENERATION_CONFIG,
    MODEL,
    RUNBOOK_A2A_URL,
    a2a_host,
    a2a_port,
    a2a_protocol,
)
from common.prompts import RUNBOOK_PROMPT
from common.telemetry import bootstrap_telemetry

ROOT = Path(__file__).resolve().parents[2]
RUNBOOK_SERVER = ROOT / "mcp_servers" / "runbook_server.py"

bootstrap_telemetry("incident-runbook-resolver")

root_agent = LlmAgent(
    name="runbook_resolver",
    model=MODEL,
    description="Maps symptoms to safe operator runbooks and rollback conditions.",
    instruction=RUNBOOK_PROMPT,
    generate_content_config=GENERATION_CONFIG,
    tools=[
        McpToolset(
            connection_params=StdioConnectionParams(
                server_params=StdioServerParameters(
                    command=sys.executable,
                    args=["-u", str(RUNBOOK_SERVER)],
                ),
            ),
        )
    ],
    output_key="runbook_recommendations",
)

app = to_a2a(
    root_agent,
    host=a2a_host(RUNBOOK_A2A_URL),
    port=a2a_port(RUNBOOK_A2A_URL),
    protocol=a2a_protocol(RUNBOOK_A2A_URL),
)
