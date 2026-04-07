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
    MEMORY_A2A_URL,
    MODEL,
    a2a_host,
    a2a_port,
    a2a_protocol,
)
from common.prompts import MEMORY_PROMPT
from common.telemetry import bootstrap_telemetry

ROOT = Path(__file__).resolve().parents[2]
INCIDENT_DB_SERVER = ROOT / "mcp_servers" / "incident_db_server.py"

bootstrap_telemetry("incident-memory-specialist")

root_agent = LlmAgent(
    name="incident_memory",
    model=MODEL,
    description="Finds similar incidents and translates postmortems into reusable lessons.",
    instruction=MEMORY_PROMPT,
    generate_content_config=GENERATION_CONFIG,
    tools=[
        McpToolset(
            connection_params=StdioConnectionParams(
                server_params=StdioServerParameters(
                    command=sys.executable,
                    args=["-u", str(INCIDENT_DB_SERVER)],
                ),
            ),
        )
    ],
    output_key="historical_analogs",
)

app = to_a2a(
    root_agent,
    host=a2a_host(MEMORY_A2A_URL),
    port=a2a_port(MEMORY_A2A_URL),
    protocol=a2a_protocol(MEMORY_A2A_URL),
)
