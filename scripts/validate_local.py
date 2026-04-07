from __future__ import annotations

import asyncio
import contextlib
import importlib
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

import httpx

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from common.config import (
    MEMORY_A2A_URL,
    ORCHESTRATOR_A2A_URL,
    PLANNER_A2A_URL,
    RUNBOOK_A2A_URL,
    TELEMETRY_A2A_URL,
)

APP_NAME = "incident_command_mesh"
USER_ID = "local-validator"
SESSION_ID = "local-validator-session"
ONLINE_E2E_TIMEOUT_SECONDS = 90
PROMPT = (
    "Investigate the active checkout-api incident. I need the most likely root cause, "
    "the strongest evidence, the safest immediate mitigation, whether rollback needs "
    "human approval, and a concise executive brief."
)


@dataclass(frozen=True)
class ServiceSpec:
    """Describes a local A2A service used by the incident mesh."""

    name: str
    module: str
    port: int

    @property
    def agent_card_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/.well-known/agent-card.json"


SERVICES = (
    ServiceSpec("orchestrator", "orchestrator.api:app", 8000),
    ServiceSpec("telemetry", "remote_a2a.telemetry_correlator.agent:app", 8101),
    ServiceSpec("runbook", "remote_a2a.runbook_resolver.agent:app", 8102),
    ServiceSpec("memory", "remote_a2a.incident_memory.agent:app", 8103),
    ServiceSpec("planner", "remote_a2a.remediation_planner.agent:app", 8104),
)


def validate_imports() -> None:
    """Verifies the runtime dependencies required for local validation."""

    required_modules = (
        "google.adk",
        "google.genai",
        "httpx",
        "mcp",
        "uvicorn",
    )
    for module_name in required_modules:
        importlib.import_module(module_name)
    print("[pass] Python runtime dependencies import cleanly")


def validate_deterministic_components() -> None:
    """Checks deterministic MCP-backed data flows without touching the model."""

    from mcp_servers.incident_db_server import find_similar_incidents
    from mcp_servers.runbook_server import search_runbooks
    from mcp_servers.telemetry_server import (
        find_correlated_signals,
        get_metric_snapshot,
        list_active_incidents,
    )
    from orchestrator.tools import emit_audit_stamp, request_change_approval

    incidents = list_active_incidents(service="checkout-api")
    if not incidents["incidents"]:
        raise AssertionError("expected an active checkout-api incident")

    snapshot = get_metric_snapshot(service="checkout-api")
    if snapshot.get("error_rate_pct", 0) < 5:
        raise AssertionError("checkout-api snapshot should show elevated error rate")

    correlated = find_correlated_signals(service="checkout-api")
    joined_signals = " ".join(correlated["signals"]).lower()
    if "recent deploy" not in joined_signals or "connection" not in joined_signals:
        raise AssertionError("telemetry correlation did not surface the expected signals")

    runbooks = search_runbooks(service="checkout-api", symptom="latency spike")
    runbook_ids = {match["runbook_id"] for match in runbooks["matches"]}
    if "checkout-latency-spike" not in runbook_ids:
        raise AssertionError("expected checkout-latency-spike runbook to match")

    historical = find_similar_incidents(service="checkout-api", symptom="latency spike")
    if not historical["matches"]:
        raise AssertionError("expected at least one historical analog")

    approval_packet = request_change_approval(
        change_summary="Rollback checkout-api to the previous deploy",
        risk_level="high",
        rollback_plan="Redeploy the prior image and verify checkout latency.",
    )
    if not approval_packet["approval_required"]:
        raise AssertionError("high-risk changes must require approval")

    audit_stamp = emit_audit_stamp(change_type="local-validation")
    if "trace_id" not in audit_stamp:
        raise AssertionError("audit stamp must include a trace_id")

    print("[pass] Deterministic MCP and tooling checks passed")


def _start_service(service: ServiceSpec, env: dict[str, str]) -> tuple[subprocess.Popen[str], TextIO]:
    """Starts a single uvicorn-backed A2A service with log capture."""

    log_file = tempfile.NamedTemporaryFile(
        mode="w+",
        encoding="utf-8",
        prefix=f"{service.name}-",
        suffix=".log",
        delete=False,
    )
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            service.module,
            "--host",
            "127.0.0.1",
            "--port",
            str(service.port),
        ],
        cwd=ROOT_DIR,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return process, log_file


def _wait_for_agent_card(service: ServiceSpec, process: subprocess.Popen[str]) -> dict[str, object]:
    """Waits until the service exposes an A2A agent card or fails."""

    deadline = time.monotonic() + 30
    last_error: str | None = None
    with httpx.Client(timeout=1.0) as client:
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(
                    f"{service.name} exited before readiness with status {process.returncode}"
                )
            try:
                response = client.get(service.agent_card_url)
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise RuntimeError(f"{service.name} returned a non-object agent card")
                return payload
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                time.sleep(1)
    raise RuntimeError(
        f"timed out waiting for {service.name} agent card at {service.agent_card_url}: {last_error}"
    )


@contextlib.contextmanager
def running_services() -> tuple[dict[str, dict[str, object]], dict[str, Path]]:
    """Boots the local A2A mesh and tears it down after validation."""

    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT_DIR) + os.pathsep + env.get("PYTHONPATH", "")

    processes: list[subprocess.Popen[str]] = []
    log_paths: dict[str, Path] = {}
    agent_cards: dict[str, dict[str, object]] = {}
    open_logs: list[TextIO] = []

    try:
        for service in SERVICES:
            process, log_handle = _start_service(service, env)
            processes.append(process)
            open_logs.append(log_handle)
            log_paths[service.name] = Path(log_handle.name)

        for service, process in zip(SERVICES, processes, strict=True):
            payload = _wait_for_agent_card(service, process)
            agent_cards[service.name] = payload

        yield agent_cards, log_paths
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
        for log_handle in open_logs:
            log_handle.close()
        for path in log_paths.values():
            path.unlink(missing_ok=True)


def validate_agent_cards(agent_cards: dict[str, dict[str, object]]) -> None:
    """Confirms every expected A2A service is reachable and described correctly."""

    expected_names = {
        "orchestrator": ("incident_command_mesh", ORCHESTRATOR_A2A_URL),
        "telemetry": ("telemetry_correlator", TELEMETRY_A2A_URL),
        "runbook": ("runbook_resolver", RUNBOOK_A2A_URL),
        "memory": ("incident_memory", MEMORY_A2A_URL),
        "planner": ("remediation_planner", PLANNER_A2A_URL),
    }
    for service_name, (expected_name, expected_url) in expected_names.items():
        card_name = agent_cards[service_name].get("name")
        if card_name != expected_name:
            raise AssertionError(
                f"{service_name} agent card name mismatch: expected {expected_name}, got {card_name}"
            )
        card_url = agent_cards[service_name].get("url")
        if card_url != expected_url:
            raise AssertionError(
                f"{service_name} agent card url mismatch: expected {expected_url}, got {card_url}"
            )
    print("[pass] Local A2A services are reachable and expose valid agent cards")


def can_run_online_validation() -> bool:
    """Determines whether model-backed end-to-end execution can run."""

    if os.getenv("GOOGLE_API_KEY"):
        return True
    if os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").lower() == "true":
        return bool(os.getenv("GOOGLE_CLOUD_PROJECT") and os.getenv("GOOGLE_CLOUD_LOCATION"))
    return False


async def run_online_e2e() -> None:
    """Executes a full ADK runner invocation against the live local mesh."""

    from google.adk.agents.llm_agent import LlmAgent
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types

    from orchestrator.agent import root_agent
    from orchestrator.tools import ARTIFACT_DIR

    for artifact_path in ARTIFACT_DIR.glob("inc-demo-brief.*"):
        artifact_path.unlink()

    sanity_session_service = InMemorySessionService()
    sanity_runner = Runner(
        agent=LlmAgent(
            name="validation_sanity",
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            instruction="Reply with exactly READY.",
            description="Minimal live validation agent.",
        ),
        app_name="validation_sanity",
        session_service=sanity_session_service,
    )
    await sanity_session_service.create_session(
        app_name="validation_sanity",
        user_id=USER_ID,
        session_id="validation-sanity-session",
    )

    sanity_response = ""
    async for event in sanity_runner.run_async(
        user_id=USER_ID,
        session_id="validation-sanity-session",
        new_message=types.Content(role="user", parts=[types.Part(text="ping")]),
    ):
        if event.is_final_response() and event.content and event.content.parts:
            sanity_response = "\n".join(
                part.text for part in event.content.parts if getattr(part, "text", None)
            )

    if "READY" not in sanity_response.upper():
        raise AssertionError("Gemini sanity check failed to return READY")

    print("[pass] Online Gemini sanity check completed")

    session_service = InMemorySessionService()
    runner = Runner(
        agent=root_agent,
        app_name=APP_NAME,
        session_service=session_service,
    )
    await session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        session_id=SESSION_ID,
    )

    message = types.Content(role="user", parts=[types.Part(text=PROMPT)])
    final_response = ""
    seen_authors: list[str] = []

    try:
        async with asyncio.timeout(ONLINE_E2E_TIMEOUT_SECONDS):
            async for event in runner.run_async(
                user_id=USER_ID,
                session_id=SESSION_ID,
                new_message=message,
            ):
                if event.author and event.author not in seen_authors:
                    seen_authors.append(event.author)
                if event.is_final_response() and event.content and event.content.parts:
                    final_response = "\n".join(
                        part.text for part in event.content.parts if getattr(part, "text", None)
                    )
    except TimeoutError as exc:
        observed = ", ".join(seen_authors) if seen_authors else "no agent events"
        raise AssertionError(
            "Full mesh online validation timed out after "
            f"{ONLINE_E2E_TIMEOUT_SECONDS}s; observed {observed}"
        ) from exc

    required_sections = (
        "Executive Summary",
        "Likely Root Cause",
        "Evidence",
        "Recommended Actions",
        "Risk and Approval Status",
        "Verification Plan",
    )
    if not final_response:
        raise AssertionError("runner completed without a final response")
    missing_sections = [section for section in required_sections if section not in final_response]
    if missing_sections:
        raise AssertionError(
            f"final incident brief is missing required sections: {', '.join(missing_sections)}"
        )

    brief_artifact = ARTIFACT_DIR / "inc-demo-brief.md"
    summary_artifact = ARTIFACT_DIR / "inc-demo-brief.json"
    if not brief_artifact.exists():
        raise AssertionError("final brief markdown artifact was not persisted")
    if not summary_artifact.exists():
        raise AssertionError("machine summary JSON artifact was not persisted")

    print("[pass] Optional online ADK runner e2e produced an incident brief")


def main() -> int:
    """Runs the full pre-repo validation gate for the incident mesh."""

    try:
        validate_imports()
        validate_deterministic_components()
        with running_services() as (agent_cards, _log_paths):
            validate_agent_cards(agent_cards)
            if can_run_online_validation():
                asyncio.run(run_online_e2e())
            else:
                print(
                    "[skip] Online ADK runner e2e skipped; set GOOGLE_API_KEY or "
                    "Vertex AI env vars to enable model-backed execution"
                )
    except Exception as exc:  # noqa: BLE001
        print(f"[fail] {exc}", file=sys.stderr)
        return 1

    print("[pass] Local validation completed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
