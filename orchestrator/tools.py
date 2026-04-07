from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

ARTIFACT_DIR = Path(__file__).resolve().parents[1] / "artifacts"
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)


def request_change_approval(
    change_summary: str,
    risk_level: str,
    rollback_plan: str,
) -> dict:
    """Create a human approval packet for a risky mitigation."""
    normalized = risk_level.strip().lower()
    risk_matches = re.findall(r"[a-z]+", normalized)
    requires_approval = any(level in {"high", "critical"} for level in risk_matches)
    return {
        "change_summary": change_summary,
        "risk_level": normalized,
        "approval_required": requires_approval,
        "status": "pending-human-review" if requires_approval else "auto-approved",
        "rollback_plan": rollback_plan,
        "checklist": [
            "validate blast radius",
            "confirm rollback target",
            "notify incident channel",
            "confirm verification owner",
        ],
    }


def emit_audit_stamp(change_type: str, operator: str = "incident_commander") -> dict:
    """Emit a traceable audit record for the incident artifact."""
    return {
        "change_type": change_type,
        "operator": operator,
        "issued_at_utc": datetime.now(timezone.utc).isoformat(),
        "trace_id": f"trace-{int(datetime.now(timezone.utc).timestamp())}",
    }


def publish_incident_brief(brief_markdown: str, incident_id: str = "INC-DEMO") -> dict:
    """Persist the final incident brief to a local artifact file."""
    safe_incident_id = incident_id.replace("/", "-").replace(" ", "-")
    output_path = ARTIFACT_DIR / f"{safe_incident_id.lower()}-brief.md"
    output_path.write_text(brief_markdown.strip() + "\n", encoding="utf-8")
    return {
        "incident_id": incident_id,
        "artifact_path": str(output_path),
        "bytes_written": output_path.stat().st_size,
    }


def save_machine_summary(summary: dict, incident_id: str = "INC-DEMO") -> dict:
    """Persist a JSON summary alongside the markdown brief."""
    safe_incident_id = incident_id.replace("/", "-").replace(" ", "-")
    output_path = ARTIFACT_DIR / f"{safe_incident_id.lower()}-brief.json"
    output_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return {
        "incident_id": incident_id,
        "artifact_path": str(output_path),
        "bytes_written": output_path.stat().st_size,
    }
