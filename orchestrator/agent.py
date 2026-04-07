from __future__ import annotations

import json
import re

from google.genai import types
from google.adk.agents.llm_agent import LlmAgent
from google.adk.agents.parallel_agent import ParallelAgent
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent
from google.adk.agents.sequential_agent import SequentialAgent

from common.config import (
    GENERATION_CONFIG,
    MEMORY_A2A_URL,
    MODEL,
    PLANNER_A2A_URL,
    RUNBOOK_A2A_URL,
    TELEMETRY_A2A_URL,
    agent_card_url,
)
from common.prompts import SYNTHESIS_PROMPT, TRIAGE_PROMPT
from common.telemetry import bootstrap_telemetry
from orchestrator.tools import (
    ARTIFACT_DIR,
    emit_audit_stamp,
    publish_incident_brief,
    request_change_approval,
    save_machine_summary,
)

bootstrap_telemetry("incident-command-mesh-orchestrator")


def _latest_agent_text(callback_context) -> str:
    """Returns the latest text emitted by the current agent."""

    for event in reversed(callback_context.session.events):
        if event.author != callback_context.agent_name or not event.content:
            continue

        texts = [
            part.text
            for part in event.content.parts or []
            if isinstance(part, types.Part) and getattr(part, "text", None)
        ]
        if texts:
            return "\n".join(texts)
    return ""


def _extract_labeled_value(source_text: str | None, label: str) -> str:
    """Extracts a labeled section or inline value from agent output."""

    if not source_text:
        return ""

    patterns = (
        rf"\*\*{re.escape(label)}:\*\*\s*(.+?)(?:\n\*\*|\n## |\Z)",
        rf"##\s+{re.escape(label)}\s*\n(.+?)(?:\n## |\Z)",
    )
    for pattern in patterns:
        match = re.search(pattern, source_text, flags=re.DOTALL)
        if match:
            return match.group(1).strip()
    return ""


def _persist_latest_agent_text(state_key: str):
    """Copies the latest emitted text for an agent into session state."""

    def _callback(callback_context) -> None:
        latest_text = _latest_agent_text(callback_context)
        if latest_text:
            callback_context.state[state_key] = latest_text
            return None
        return None

    return _callback


def _build_fallback_brief(callback_context) -> str:
    """Builds a deterministic incident brief when the model omits sections."""

    telemetry_findings = str(callback_context.state.get("telemetry_findings", "") or "")
    runbook_recommendations = str(
        callback_context.state.get("runbook_recommendations", "") or ""
    )
    remediation_plan = str(callback_context.state.get("remediation_plan", "") or "")
    incident_packet = str(callback_context.state.get("incident_packet", "") or "")

    service_match = re.search(r'"service"\s*:\s*"([^"]+)"', incident_packet)
    service_name = service_match.group(1) if service_match else "the affected service"

    executive_summary = _extract_labeled_value(
        telemetry_findings, "Concise Executive Brief"
    ) or f"Incident investigation completed for `{service_name}`. See evidence and mitigation below."
    likely_root_cause = _extract_labeled_value(
        telemetry_findings, "Most Likely Root Cause"
    ) or "A likely root cause could not be extracted deterministically from the current state."
    evidence = _extract_labeled_value(
        telemetry_findings, "Strongest Evidence"
    ) or telemetry_findings or "Telemetry evidence was not available."
    recommended_actions = _extract_labeled_value(
        telemetry_findings, "Safest Immediate Mitigation"
    ) or remediation_plan or runbook_recommendations or "No deterministic mitigation was available."
    risk_section = (
        json.dumps(callback_context.state.get("approval_packet"), indent=2)
        if callback_context.state.get("approval_packet")
        else _extract_labeled_value(
            telemetry_findings, "Whether Rollback Needs Human Approval"
        )
        or runbook_recommendations
        or "Approval guidance was not captured; inspect the decision event history."
    )
    verification_plan = (
        _extract_labeled_value(remediation_plan, "verification plan")
        or "Monitor latency, error rate, database utilization, and cache hit ratio after mitigation."
    )

    return "\n\n".join(
        [
            f"## Executive Summary\n{executive_summary}",
            f"## Likely Root Cause\n{likely_root_cause}",
            f"## Evidence\n{evidence}",
            f"## Recommended Actions\n{recommended_actions}",
            f"## Risk and Approval Status\n{risk_section}",
            f"## Verification Plan\n{verification_plan}",
        ]
    )


def _normalize_incident_brief(brief_markdown: str, callback_context) -> str:
    """Ensures the final incident brief always contains the required sections."""

    required_sections = (
        "## Executive Summary",
        "## Likely Root Cause",
        "## Evidence",
        "## Recommended Actions",
        "## Risk and Approval Status",
        "## Verification Plan",
    )
    if all(section in brief_markdown for section in required_sections):
        return brief_markdown
    return _build_fallback_brief(callback_context)


def _persist_incident_artifacts(callback_context) -> None:
    """Persists the final brief and machine summary deterministically."""

    brief_markdown = _latest_agent_text(callback_context)
    if not brief_markdown:
        return None
    normalized_brief = _normalize_incident_brief(brief_markdown, callback_context)

    audit_stamp = emit_audit_stamp(change_type="incident-brief")
    incident_id = callback_context.state.get("incident_id", "INC-DEMO")
    machine_summary = {
        "incident_id": incident_id,
        "incident_packet": callback_context.state.get("incident_packet"),
        "telemetry_findings": callback_context.state.get("telemetry_findings"),
        "runbook_recommendations": callback_context.state.get("runbook_recommendations"),
        "historical_analogs": callback_context.state.get("historical_analogs"),
        "remediation_plan": callback_context.state.get("remediation_plan"),
        "audit_stamp": audit_stamp,
        "artifact_directory": str(ARTIFACT_DIR),
    }

    brief_result = publish_incident_brief(
        brief_markdown=normalized_brief,
        incident_id=incident_id,
    )
    summary_result = save_machine_summary(
        summary=machine_summary,
        incident_id=incident_id,
    )

    callback_context.state["audit_stamp"] = audit_stamp
    callback_context.state["incident_artifacts"] = {
        "brief": brief_result,
        "summary": summary_result,
    }
    callback_context.state["incident_brief"] = normalized_brief
    if normalized_brief != brief_markdown:
        return types.Content(parts=[types.Part(text=normalized_brief)], role="model")
    return None


incident_triage = LlmAgent(
    name="incident_triage",
    model=MODEL,
    description="Normalizes the operator prompt into a structured incident packet.",
    instruction=TRIAGE_PROMPT,
    generate_content_config=GENERATION_CONFIG,
    output_key="incident_packet",
)

telemetry_specialist = RemoteA2aAgent(
    name="telemetry_correlator",
    description="Correlates alerts, deploy windows, and metrics for fault isolation.",
    agent_card=agent_card_url(TELEMETRY_A2A_URL),
    use_legacy=False,
    after_agent_callback=_persist_latest_agent_text("telemetry_findings"),
)

runbook_specialist = RemoteA2aAgent(
    name="runbook_resolver",
    description="Maps current symptoms to safe runbook actions and rollback guidance.",
    agent_card=agent_card_url(RUNBOOK_A2A_URL),
    use_legacy=False,
    after_agent_callback=_persist_latest_agent_text("runbook_recommendations"),
)

memory_specialist = RemoteA2aAgent(
    name="incident_memory",
    description="Finds similar incidents and extracts lessons learned.",
    agent_card=agent_card_url(MEMORY_A2A_URL),
    use_legacy=False,
    after_agent_callback=_persist_latest_agent_text("historical_analogs"),
)

remediation_planner = RemoteA2aAgent(
    name="remediation_planner",
    description="Builds an ordered mitigation and rollback plan from the evidence bundle.",
    agent_card=agent_card_url(PLANNER_A2A_URL),
    use_legacy=False,
    after_agent_callback=_persist_latest_agent_text("remediation_plan"),
)

evidence_fanout = ParallelAgent(
    name="evidence_fanout",
    description="Collects independent evidence from specialist agents in parallel.",
    sub_agents=[telemetry_specialist, runbook_specialist, memory_specialist],
)

decision_synthesizer = LlmAgent(
    name="decision_synthesizer",
    model=MODEL,
    description="Synthesizes specialist evidence into an operator-grade incident brief.",
    instruction=SYNTHESIS_PROMPT,
    generate_content_config=GENERATION_CONFIG,
    sub_agents=[remediation_planner],
    tools=[request_change_approval],
    after_agent_callback=_persist_incident_artifacts,
    output_key="incident_brief",
)

root_agent = SequentialAgent(
    name="incident_command_mesh",
    description=(
        "Fan-out/fan-in incident response orchestrator built with ADK, A2A, and MCP."
    ),
    sub_agents=[incident_triage, evidence_fanout, decision_synthesizer],
)
