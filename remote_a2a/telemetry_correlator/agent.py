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
    TELEMETRY_A2A_URL,
    a2a_host,
    a2a_port,
    a2a_protocol,
)
from common.prompts import TELEMETRY_PROMPT
from common.telemetry import bootstrap_telemetry

ROOT = Path(__file__).resolve().parents[2]
TELEMETRY_SERVER = ROOT / "mcp_servers" / "telemetry_server.py"

bootstrap_telemetry("incident-telemetry-correlator")

root_agent = LlmAgent(
    name="telemetry_correlator",
    model=MODEL,
    description="Correlates alerts, recent changes, and metrics to isolate likely fault domains.",
    instruction=TELEMETRY_PROMPT,
    generate_content_config=GENERATION_CONFIG,
    tools=[
        McpToolset(
            connection_params=StdioConnectionParams(
                server_params=StdioServerParameters(
                    command=sys.executable,
                    args=["-u", str(TELEMETRY_SERVER)],
                ),
            ),
        )
    ],
    output_key="telemetry_findings",
)

app = to_a2a(
    root_agent,
    host=a2a_host(TELEMETRY_A2A_URL),
    port=a2a_port(TELEMETRY_A2A_URL),
    protocol=a2a_protocol(TELEMETRY_A2A_URL),
)
