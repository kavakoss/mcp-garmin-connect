"""Human-readable titles and behaviour hints for every MCP tool.

Clients use these to label tools and to decide which calls need confirmation, so
each tool is listed explicitly: a new tool must state whether it writes anything.
``create_server`` refuses to register a tool that is missing here.
"""

from __future__ import annotations

from mcp.types import ToolAnnotations


def _reads(title: str) -> ToolAnnotations:
    # openWorldHint stays true: every tool calls Garmin's servers, and activity
    # names and notes in the answer are free text from outside this machine.
    return ToolAnnotations(title=title, readOnlyHint=True, openWorldHint=True)


TOOL_ANNOTATIONS: dict[str, ToolAnnotations] = {
    "get_recovery": _reads("Today's recovery"),
    "get_sleep": _reads("Sleep history"),
    "get_resting_heart_rate": _reads("Resting heart rate trend"),
    "get_stress": _reads("Stress history"),
    "get_recent_activities": _reads("Recent activities"),
    "get_activity_detail": _reads("Activity details"),
    "get_activity_splits": _reads("Activity splits"),
    "get_recent_load": _reads("Training volume by sport"),
    "get_training_load": _reads("Training load status"),
    "get_fitness": _reads("VO2 max and race predictions"),
    "get_zones": _reads("Heart-rate zones"),
    "get_personal_records": _reads("Personal records"),
    "get_running_summary": _reads("Running summary"),
    "get_monthly_running_stats": _reads("Monthly running stats"),
    "get_health_summary": _reads("Health summary"),
    "get_hrv_history": _reads("HRV history"),
    "get_body_battery_range": _reads("Body Battery history"),
    "get_body_composition": _reads("Weight and body composition"),
    "get_spo2": _reads("Blood oxygen (SpO2)"),
    "get_hydration": _reads("Hydration log"),
    "get_steps_history": _reads("Daily steps"),
    "get_fitness_age": _reads("Fitness age"),
    "download_activity_file": ToolAnnotations(
        title="Download activity file",
        readOnlyHint=False,
        # It writes to any path it is given and replaces a file that already exists.
        destructiveHint=True,
        idempotentHint=True,
        openWorldHint=True,
    ),
    "get_full_snapshot": _reads("Full Garmin snapshot"),
}
