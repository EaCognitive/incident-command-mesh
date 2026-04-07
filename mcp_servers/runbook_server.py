from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import mcp.server.stdio
from mcp import types as mcp_types
from mcp.server.lowlevel import NotificationOptions, Server
from mcp.server.models import InitializationOptions

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "runbooks"
app = Server("incident-runbook-mcp")


def _load_runbooks() -> dict[str, dict[str, str]]:
    runbooks: dict[str, dict[str, str]] = {}
    for path in sorted(DATA_DIR.glob("*.md")):
        runbooks[path.stem] = {
            "id": path.stem,
            "title": path.stem.replace("-", " ").title(),
            "content": path.read_text(encoding="utf-8"),
        }
    return runbooks


def search_runbooks(service: str, symptom: str) -> dict[str, Any]:
    runbooks = _load_runbooks()
    haystack_terms = {service.lower(), symptom.lower()}
    matches = []
    for item in runbooks.values():
        score = sum(term in item["content"].lower() for term in haystack_terms)
        if score:
            matches.append({
                "runbook_id": item["id"],
                "title": item["title"],
                "score": score,
            })
    matches.sort(key=lambda row: row["score"], reverse=True)
    return {"matches": matches[:3]}


def get_runbook(runbook_id: str) -> dict[str, Any]:
    runbooks = _load_runbooks()
    item = runbooks.get(runbook_id)
    if not item:
        return {"error": f"runbook '{runbook_id}' not found"}
    return item


@app.list_tools()
async def list_tools() -> list[mcp_types.Tool]:
    return [
        mcp_types.Tool(
            name="search_runbooks",
            description="Search incident runbooks by service and symptom.",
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
            name="get_runbook",
            description="Fetch a runbook by id.",
            inputSchema={
                "type": "object",
                "properties": {
                    "runbook_id": {"type": "string"},
                },
                "required": ["runbook_id"],
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[mcp_types.Content]:
    if name == "search_runbooks":
        payload = search_runbooks(
            service=arguments.get("service", ""),
            symptom=arguments.get("symptom", ""),
        )
    elif name == "get_runbook":
        payload = get_runbook(runbook_id=arguments.get("runbook_id", ""))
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
