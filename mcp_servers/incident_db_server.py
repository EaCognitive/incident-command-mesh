from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import mcp.server.stdio
from mcp import types as mcp_types
from mcp.server.lowlevel import NotificationOptions, Server
from mcp.server.models import InitializationOptions

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "incidents"
app = Server("incident-memory-mcp")


def _load_postmortems() -> list[dict[str, Any]]:
    path = DATA_DIR / "postmortems.json"
    return json.loads(path.read_text(encoding="utf-8"))


def find_similar_incidents(service: str, symptom: str) -> dict[str, Any]:
    symptom_terms = set(symptom.lower().split())
    matches = []
    for item in _load_postmortems():
        score = 0
        if item["service"] == service:
            score += 2
        score += len(symptom_terms.intersection(set(item["symptom"].lower().split())))
        if score:
            matches.append({
                "incident_id": item["incident_id"],
                "service": item["service"],
                "symptom": item["symptom"],
                "score": score,
                "summary": item["summary"],
                "what_worked": item["what_worked"],
                "what_failed": item["what_failed"],
            })
    matches.sort(key=lambda row: row["score"], reverse=True)
    return {"matches": matches[:3]}


def get_postmortem(incident_id: str) -> dict[str, Any]:
    for item in _load_postmortems():
        if item["incident_id"] == incident_id:
            return item
    return {"error": f"incident '{incident_id}' not found"}


@app.list_tools()
async def list_tools() -> list[mcp_types.Tool]:
    return [
        mcp_types.Tool(
            name="find_similar_incidents",
            description="Find similar incidents and extract what worked and what failed.",
            inputSchema={
                "type": "object",
                "properties": {
                    "service": {"type": "string"},
                    "symptom": {"type": "string"},
                },
                "required": ["service", "symptom"],
            },
        ),
        mcp_types.Tool(
            name="get_postmortem",
            description="Fetch a single postmortem by incident id.",
            inputSchema={
                "type": "object",
                "properties": {
                    "incident_id": {"type": "string"},
                },
                "required": ["incident_id"],
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[mcp_types.Content]:
    if name == "find_similar_incidents":
        payload = find_similar_incidents(
            service=arguments.get("service", ""),
            symptom=arguments.get("symptom", ""),
        )
    elif name == "get_postmortem":
        payload = get_postmortem(incident_id=arguments.get("incident_id", ""))
    else:
        payload = {"error": f"unsupported tool '{name}'"}
    return [mcp_types.TextContent(type="text", text=json.dumps(payload, indent=2))]


async def main() -> None:
    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name=app.name,
                server_version="0.1.0",
                capabilities=app.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )


if __name__ == "__main__":
    asyncio.run(main())
