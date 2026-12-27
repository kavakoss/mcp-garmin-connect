"""Daily health tools: newest-first lists, missing data and per-night sleep fields."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from typing import Any

from mcp_garmin_connect.config import Settings
from mcp_garmin_connect.garmin_client import reset_manager
from mcp_garmin_connect.tools import get_hrv_history


def _day(offset: int) -> str:
    return (date.today() - timedelta(days=offset)).isoformat()


def _install(client: Any) -> Any:
    manager = reset_manager(replace(Settings.from_env(), garmin_demo=True))
    manager._client = client
    return client


# ------------------------------------------------------------------ HRV order


class VaryingHrv:
    """HRV that rises every night, so newest and oldest cannot be confused."""

    def __init__(self, by_offset: dict[int, int | None]) -> None:
        self.by_day = {_day(offset): value for offset, value in by_offset.items()}

    def get_hrv_data(self, cdate: str) -> dict[str, Any]:
        value = self.by_day.get(cdate)
        return {"hrvSummary": {"lastNightAvg": value, "weeklyAvg": 50, "status": "BALANCED"}}


def test_hrv_latest_is_the_most_recent_night() -> None:
    _install(VaryingHrv({0: 60, 1: 50, 2: 40}))

    history = get_hrv_history(days=3)

    assert history["daily"][0]["date"] == _day(0)
    assert history["latest_ms"] == 60
    assert history["baseline_avg_ms"] == 50.0
    assert history["delta_vs_baseline_ms"] == 10.0


def test_hrv_latest_skips_a_night_that_has_not_synced_yet() -> None:
    _install(VaryingHrv({0: None, 1: 55, 2: 45}))

    assert get_hrv_history(days=3)["latest_ms"] == 55
