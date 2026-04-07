from __future__ import annotations

import os
from urllib.parse import urlparse

from google.genai import types

MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
GENERATION_CONFIG = types.GenerateContentConfig(
    temperature=float(os.getenv("GEMINI_TEMPERATURE", "0"))
)
ORCHESTRATOR_A2A_URL = os.getenv("ORCHESTRATOR_A2A_URL", "http://localhost:8000")
TELEMETRY_A2A_URL = os.getenv("TELEMETRY_A2A_URL", "http://localhost:8101")
RUNBOOK_A2A_URL = os.getenv("RUNBOOK_A2A_URL", "http://localhost:8102")
MEMORY_A2A_URL = os.getenv("MEMORY_A2A_URL", "http://localhost:8103")
PLANNER_A2A_URL = os.getenv("PLANNER_A2A_URL", "http://localhost:8104")


def agent_card_url(base_url: str) -> str:
    return f"{base_url.rstrip('/')}/.well-known/agent-card.json"


def a2a_host(base_url: str) -> str:
    parsed = urlparse(base_url)
    return parsed.hostname or "localhost"


def a2a_port(base_url: str) -> int:
    parsed = urlparse(base_url)
    if parsed.port is not None:
        return parsed.port
    return 443 if parsed.scheme == "https" else 80


def a2a_protocol(base_url: str) -> str:
    parsed = urlparse(base_url)
    return parsed.scheme or "http"
