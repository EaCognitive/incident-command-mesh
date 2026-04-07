from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import mcp.server.stdio
from mcp import types as mcp_types
from mcp.server.lowlevel import NotificationOptions, Server
from mcp.server.models import InitializationOptions

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "telemetry"
app = Server("incident-telemetry-mcp")


def _load_json(name: str) -> Any:
    path = DATA_DIR / name
    return json.loads(path.read_text(encoding="utf-8"))


def list_active_incidents(service: str | None = None) -> dict[str, Any]:
    incidents = _load_json("active_incidents.json")
    if service:
        incidents = [row for row in incidents if row["service"] == service]
    return {"incidents": incidents}


def get_metric_snapshot(service: str) -> dict[str, Any]:
    metrics = _load_json("metrics_snapshot.json")
    return metrics.get(service, {"error": f"service '{service}' not found"})


def find_correlated_signals(service: str, window_minutes: int = 60) -> dict[str, Any]:
    snapshot = get_metric_snapshot(service)
    if "error" in snapshot:
        return snapshot

    signals = []
    if snapshot.get("deploy_age_minutes", 10_000) <= window_minutes:
        signals.append(
            "recent deploy falls inside the observation window and is a likely contributing change"
        )
    if snapshot.get("db_connection_utilization_pct", 0) >= 90:
        signals.append("database connection pool is close to saturation")
    if snapshot.get("cache_hit_ratio_pct", 100) <= 75:
        signals.append("cache hit ratio degraded, which increases backend pressure")
    if snapshot.get("error_rate_pct", 0) >= 5:
        signals.append("error rate crossed the operator intervention threshold")

    return {
        "service": service,
        "window_minutes": window_minutes,
        "signals": signals,
        "suggested_fault_domain": snapshot.get("suggested_fault_domain", "unknown"),
    }


@app.list_tools()
async def list_tools() -> list[mcp_types.Tool]:
    return [
        mcp_types.Tool(
            name="list_active_incidents",
            description="List the active incident rows, optionally filtered by service.",
            inputSchema={
                "type": "object",
                "properties": {
                    "service": {"type": "string"},
                },
            },
        ),
        mcp_types.Tool(
            name="get_metric_snapshot",
            description="Fetch the current metric snapshot for a service.",
            inputSchema={
                "type": "object",
                "properties": {
                    "service": {"type": "string"},
                },
                "required": ["service"],
            },
        ),
        mcp_types.Tool(
            name="find_correlated_signals",
            description="Return likely correlated signals for a service and observation window.",
            inputSchema={
                "type": "object",
                "properties": {
                    "service": {"type": "string"},
                    "window_minutes": {"type": "integer"},
                },
                "required": ["service"],
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[mcp_types.Content]:
    if name == "list_active_incidents":
        payload = list_active_incidents(service=arguments.get("service"))
    elif name == "get_metric_snapshot":
        payload = get_metric_snapshot(service=arguments.get("service", ""))
    elif name == "find_correlated_signals":
        payload = find_correlated_signals(
            service=arguments.get("service", ""),
            window_minutes=int(arguments.get("window_minutes", 60)),
        )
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
