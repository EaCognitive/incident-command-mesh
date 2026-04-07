from __future__ import annotations

from google.adk.a2a.utils.agent_to_a2a import to_a2a

from common.config import ORCHESTRATOR_A2A_URL, a2a_host, a2a_port, a2a_protocol
from orchestrator.agent import root_agent

# Optional convenience entrypoint so the orchestrator itself can be exposed as an A2A service.
app = to_a2a(
    root_agent,
    host=a2a_host(ORCHESTRATOR_A2A_URL),
    port=a2a_port(ORCHESTRATOR_A2A_URL),
    protocol=a2a_protocol(ORCHESTRATOR_A2A_URL),
)
