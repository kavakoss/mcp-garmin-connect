from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mcp.server.fastmcp import FastMCP

from .annotations import TOOL_ANNOTATIONS
from .prompts import PROMPT_SPECS
from .tools import TOOL_SPECS

INSTRUCTIONS = """\
Health and training data from the user's own Garmin Connect account. Every tool only \
reads, except download_activity_file, which saves a file on the user's computer.

Choosing a tool:
- Today's condition, or "should I train today?": get_recovery. get_health_summary adds \
sleep, resting heart rate and stress for the last days in one call.
- One metric over time: get_sleep, get_hrv_history, get_resting_heart_rate, get_stress, \
get_body_battery_range.
- A specific workout: call get_recent_activities first. It returns the activity_id that \
get_activity_detail, get_activity_splits and download_activity_file need.
- Training volume: get_recent_load for all sports, get_running_summary or \
get_monthly_running_stats for running.
- get_full_snapshot returns the most data. Use it only for a review across all areas.

Reading results:
- Daily arrays are newest-first: index 0 is the most recent day.
- null means the value is not available, not zero. An "errors" entry says why. Tell the \
user it is missing instead of estimating it.
- Garmin's official Personal API does not provide training load, training readiness, \
VO2 max, race predictions or personal records, so those can be null while everything \
else works.
"""


def _prompt_function(template: str) -> Callable[[], str]:
    # A closure, not a default argument: FastMCP turns every parameter into a
    # prompt argument that the client could fill in to replace the text.
    def prompt() -> str:
        return template

    return prompt


def create_server() -> FastMCP:
    mcp = FastMCP("mcp-garmin-connect", instructions=INSTRUCTIONS)

    for spec in TOOL_SPECS:
        annotations = TOOL_ANNOTATIONS[spec.name]
        mcp.tool(
            name=spec.name,
            title=annotations.title,
            description=spec.description,
            annotations=annotations,
        )(spec.function)

    for spec in PROMPT_SPECS:
        mcp.prompt(name=spec.name, description=spec.description)(_prompt_function(spec.template))

    return mcp


def run_server(transport: str = "stdio", host: str = "127.0.0.1", port: int = 8765) -> None:
    mcp = create_server()
    if transport == "http":
        mcp.settings.host = host
        mcp.settings.port = port
        mcp.run(transport="streamable-http")
        return
    mcp.run(transport="stdio")


def list_capabilities() -> dict[str, list[dict[str, Any]]]:
    return {
        "tools": [
            {
                "name": spec.name,
                "description": spec.description,
                "parameters": spec.parameters,
            }
            for spec in TOOL_SPECS
        ],
        "prompts": [
            {
                "name": spec.name,
                "description": spec.description,
            }
            for spec in PROMPT_SPECS
        ],
    }
