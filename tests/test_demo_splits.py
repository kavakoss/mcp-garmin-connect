from __future__ import annotations

from dataclasses import replace

from mcp_garmin_connect.config import Settings
from mcp_garmin_connect.garmin_client import reset_manager
from mcp_garmin_connect.tools import get_activity_splits, get_recent_activities


def test_demo_mode_has_splits_that_add_up_to_the_activity() -> None:
    reset_manager(replace(Settings.from_env(), garmin_demo=True))
    long_run = max(get_recent_activities(30)["activities"], key=lambda item: item["distance_km"])

    splits = get_activity_splits(long_run["activity_id"])

    assert "error" not in splits
    assert len(splits["laps"]) == 12
    assert splits["summary"]["distance_km"] == long_run["distance_km"]
    assert abs(sum(lap["duration_seconds"] for lap in splits["laps"]) - 4740) <= 12
    assert splits["hr_drift"]["interpretation"] == "mild drift"
