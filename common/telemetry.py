from __future__ import annotations

import logging
import os

from google.adk.telemetry.google_cloud import get_gcp_exporters
from google.adk.telemetry.setup import maybe_set_otel_providers

LOGGER = logging.getLogger(__name__)


def _env_flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def bootstrap_telemetry(service_name: str) -> None:
    """Initializes ADK/OpenTelemetry exporters for this process.

    The bootstrap is intentionally environment-driven so local development stays
    lightweight while Cloud Trace or generic OTLP export can be enabled in
    staging and production without code changes.
    """

    os.environ.setdefault("OTEL_SERVICE_NAME", service_name)

    hooks = []
    if any(
        _env_flag(flag)
        for flag in (
            "ADK_ENABLE_CLOUD_TRACING",
            "ADK_ENABLE_CLOUD_METRICS",
            "ADK_ENABLE_CLOUD_LOGGING",
        )
    ):
        try:
            hooks.append(
                get_gcp_exporters(
                    enable_cloud_tracing=_env_flag("ADK_ENABLE_CLOUD_TRACING"),
                    enable_cloud_metrics=_env_flag("ADK_ENABLE_CLOUD_METRICS"),
                    enable_cloud_logging=_env_flag("ADK_ENABLE_CLOUD_LOGGING"),
                )
            )
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("Cloud telemetry bootstrap skipped: %s", exc)

    maybe_set_otel_providers(otel_hooks_to_setup=hooks)
