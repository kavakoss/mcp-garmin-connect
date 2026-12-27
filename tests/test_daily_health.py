"""Daily health tools: newest-first lists, missing data and per-night sleep fields."""

from __future__ import annotations

import threading
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from mcp_garmin_connect.config import Settings
from mcp_garmin_connect.demo import DemoGarmin
from mcp_garmin_connect.garmin_client import reset_manager
from mcp_garmin_connect.tools import (
    get_fitness_age,
    get_hrv_history,
    get_sleep,
    get_stress,
)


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


# ------------------------------------------------------------- stress buckets

BUCKETS = ("rest_minutes", "low_minutes", "medium_minutes", "high_minutes", "activity_minutes")


class StressClient:
    """Official-style payload: whatever buckets are given, and no get_stats."""

    def __init__(self, **payload: Any) -> None:
        self.payload = {"avgStressLevel": 30, "maxStressLevel": 80, **payload}

    def get_all_day_stress(self, cdate: str) -> dict[str, Any]:
        return dict(self.payload)


class UnofficialStress(StressClient):
    """Like garminconnect: durations live in get_stats, not in the stress payload."""

    def __init__(self, **payload: Any) -> None:
        super().__init__(stressValuesArray=[[0, 30]], **payload)
        self.stats_calls: list[str] = []
        self._lock = threading.Lock()

    def get_stats(self, cdate: str) -> dict[str, Any]:
        with self._lock:
            self.stats_calls.append(cdate)
        return {
            "restStressDuration": 36000,
            "lowStressDuration": 15000,
            "mediumStressDuration": 5400,
            "highStressDuration": 0,
            "activityStressDuration": 4200,
        }


def test_missing_stress_durations_are_null_not_zero() -> None:
    _install(StressClient())

    day = get_stress(days=1)["daily"][0]

    assert day["stress_avg"] == 30
    assert {name: day[name] for name in BUCKETS} == dict.fromkeys(BUCKETS)


def test_a_measured_zero_stress_duration_stays_zero() -> None:
    _install(StressClient(restStressDuration=600, highStressDuration=0))

    day = get_stress(days=1)["daily"][0]

    assert day["rest_minutes"] == 10.0
    assert day["high_minutes"] == 0.0
    assert day["low_minutes"] is None


def test_unofficial_stress_durations_come_from_the_daily_stats() -> None:
    client = _install(UnofficialStress())

    result = get_stress(days=2)

    assert [day["rest_minutes"] for day in result["daily"]] == [600.0, 600.0]
    assert result["daily"][0]["low_minutes"] == 250.0
    assert result["daily"][0]["medium_minutes"] == 90.0
    assert result["daily"][0]["high_minutes"] == 0.0
    assert result["daily"][0]["activity_minutes"] == 70.0
    assert sorted(client.stats_calls) == sorted([_day(0), _day(1)])

    get_stress(days=2)
    assert len(client.stats_calls) == 2, "the extra request must be cached"


def test_daily_stats_are_not_requested_when_the_durations_are_known() -> None:
    client = _install(UnofficialStress(restStressDuration=600))

    get_stress(days=2)

    assert client.stats_calls == []


def test_daily_stats_are_not_requested_for_a_day_without_stress_data() -> None:
    client = _install(UnofficialStress(avgStressLevel=None, maxStressLevel=None))

    assert get_stress(days=2)["period_avg_stress"] is None
    assert client.stats_calls == []


class GarminConnectConnectionError(Exception):
    """Same name as the garminconnect error: safe_call maps errors by class name."""


class GarminConnectTooManyRequestsError(Exception):
    pass


@pytest.mark.parametrize("error", [GarminConnectConnectionError, ValueError])
def test_failing_daily_stats_do_not_lose_the_stress_average(error: type[Exception]) -> None:
    class Failing(UnofficialStress):
        def get_stats(self, cdate: str) -> dict[str, Any]:
            raise error("No data received from server")

    _install(Failing())

    result = get_stress(days=2)

    assert result["period_avg_stress"] == 30.0
    assert [day["stress_avg"] for day in result["daily"]] == [30, 30]
    assert result["daily"][0]["rest_minutes"] is None
    assert {item["source"] for item in result["errors"]} == {
        f"stress_durations:{_day(0)}",
        f"stress_durations:{_day(1)}",
    }


def test_a_rate_limit_on_the_daily_stats_stops_the_extra_requests() -> None:
    class Limited(UnofficialStress):
        def get_stats(self, cdate: str) -> dict[str, Any]:
            super().get_stats(cdate)
            raise GarminConnectTooManyRequestsError("429")

    client = _install(Limited())

    result = get_stress(days=20)

    assert result["period_avg_stress"] == 30.0
    assert len(client.stats_calls) <= 4, "only the requests already in flight may go out"
    assert result["errors"]


# ------------------------------------------------------------- other measures


def test_fitness_age_is_null_when_garmin_does_not_report_one() -> None:
    class NoFitnessAge:
        def get_fitness_age(self) -> dict[str, Any]:
            return {"chronologicalAge": 40}

    _install(NoFitnessAge())

    result = get_fitness_age()

    assert result["fitness_age"] is None
    assert result["chronological_age"] == 40


# ---------------------------------------------------------------- sleep detail


def _local_ms(year: int, month: int, day: int, hour: int, minute: int) -> int:
    """Garmin's *TimestampLocal: epoch ms with the local offset already added."""
    return int(datetime(year, month, day, hour, minute, tzinfo=UTC).timestamp() * 1000)


class SleepClient:
    def __init__(self, dto: dict[str, Any]) -> None:
        self.dto = dto

    def get_sleep_data(self, cdate: str) -> dict[str, Any]:
        return {"dailySleepDTO": self.dto}


SLEEP_FIELDS = (
    "bedtime_local",
    "wake_time_local",
    "deep_minutes",
    "light_minutes",
    "rem_minutes",
    "awake_minutes",
)


def test_sleep_reports_bedtime_wake_time_and_stages(monkeypatch: pytest.MonkeyPatch) -> None:
    import time

    # A machine far from UTC must not shift Garmin's already-local timestamps.
    monkeypatch.setenv("TZ", "Asia/Jakarta")
    if hasattr(time, "tzset"):
        time.tzset()
    try:
        _install(
            SleepClient(
                {
                    "sleepTimeSeconds": 25200,
                    "sleepScores": {"overall": {"value": 80}},
                    "sleepStartTimestampLocal": _local_ms(2026, 10, 26, 23, 5),
                    "sleepEndTimestampLocal": _local_ms(2026, 10, 27, 6, 20),
                    "deepSleepSeconds": 4500,
                    "lightSleepSeconds": 14700,
                    "remSleepSeconds": 6000,
                    "awakeSleepSeconds": 0,
                }
            )
        )
        result = get_sleep(days=1)
    finally:
        monkeypatch.undo()
        if hasattr(time, "tzset"):
            time.tzset()

    assert result["daily"][0] == {
        "date": _day(0),
        "hours": 7.0,
        "score": 80,
        "bedtime_local": "2026-10-26T23:05",
        "wake_time_local": "2026-10-27T06:20",
        "deep_minutes": 75.0,
        "light_minutes": 245.0,
        "rem_minutes": 100.0,
        "awake_minutes": 0.0,
    }
    assert result["avg_hours"] == 7.0
    assert result["avg_score"] == 80.0


@pytest.mark.parametrize(
    "dto",
    [
        {},
        {"sleepStartTimestampLocal": None, "deepSleepSeconds": None},
        {"sleepStartTimestampLocal": "23:05", "sleepEndTimestampLocal": 10**30},
    ],
)
def test_absent_or_unusable_sleep_details_are_null(dto: dict[str, Any]) -> None:
    _install(SleepClient(dto))

    day = get_sleep(days=1)["daily"][0]

    assert {name: day[name] for name in SLEEP_FIELDS} == dict.fromkeys(SLEEP_FIELDS)


def test_demo_sleep_stages_add_up_to_the_sleep_duration() -> None:
    _install(DemoGarmin())

    for night in get_sleep(days=2)["daily"]:
        asleep = night["deep_minutes"] + night["light_minutes"] + night["rem_minutes"]
        assert asleep * 60 == 26700
        assert night["hours"] == 7.42
        # In bed = asleep + awake, and the night ends on the day it is filed under.
        start = datetime.fromisoformat(night["bedtime_local"])
        end = datetime.fromisoformat(night["wake_time_local"])
        assert (end - start).total_seconds() / 60 == asleep + night["awake_minutes"]
        assert end.date().isoformat() == night["date"]


def test_stages_of_a_manually_entered_night_are_null_not_zero() -> None:
    # Real payload: a sleep window typed in by hand has a duration, yet Garmin
    # sends 0 for every stage because the watch measured none of them.
    _install(
        SleepClient(
            {
                "sleepTimeSeconds": 30000,
                "deepSleepSeconds": 0,
                "lightSleepSeconds": 0,
                "remSleepSeconds": 0,
                "awakeSleepSeconds": 0,
            }
        )
    )

    night = get_sleep(1)["daily"][0]

    assert night["hours"] == 8.33
    stages = ("deep_minutes", "light_minutes", "rem_minutes", "awake_minutes")
    assert [night[stage] for stage in stages] == [None] * 4


def test_a_measured_night_without_rem_keeps_its_zero() -> None:
    _install(
        SleepClient(
            {
                "sleepTimeSeconds": 12000,
                "deepSleepSeconds": 3000,
                "lightSleepSeconds": 9000,
                "remSleepSeconds": 0,
                "awakeSleepSeconds": 0,
            }
        )
    )

    night = get_sleep(1)["daily"][0]

    assert (night["rem_minutes"], night["awake_minutes"]) == (0.0, 0.0)
