"""Hybrid mode without the email login, and email logins that fail for a passing reason."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from garminconnect import (
    GarminConnectAuthenticationError,
    GarminConnectConnectionError,
)

from mcp_garmin_connect.config import Settings
from mcp_garmin_connect.errors import (
    GarminAuthError,
    GarminConnectionError,
    GarminRateLimitError,
    PersonalApiHttpError,
    PersonalApiUnsupported,
)
from mcp_garmin_connect.garmin_client import GarminClientManager, reset_manager
from mcp_garmin_connect.tools import get_fitness, get_sleep

DAY = "2026-10-27"
RATE_LIMITED = GarminRateLimitError("Garmin rate-limited the request.")
REJECTED = GarminAuthError("Garmin authentication failed.")


class Official:
    backend_name = "personal"
    display_name = "official-user"
    supports_derived_metrics = False

    def get_sleep_data(self, cdate: str) -> dict[str, Any]:
        return {"dailySleepDTO": {"sleepTimeSeconds": 27000}}

    def get_activities(self, start: int = 0, limit: int = 200) -> list[dict[str, Any]]:
        return []

    def get_stress(self, cdate: str) -> Any:
        raise PersonalApiHttpError("HTTP 500", status_code=500)

    get_all_day_stress = get_stress

    def _unsupported(self, *_args: Any) -> Any:
        raise PersonalApiUnsupported("not exposed by the Personal API")

    get_max_metrics = get_race_predictions = get_cycling_ftp = _unsupported


class Unofficial:
    display_name = "unofficial-user"

    def get_max_metrics(self, cdate: str) -> list[dict[str, Any]]:
        return [{"generic": {"vo2MaxPreciseValue": 47.0}}]

    def get_race_predictions(self) -> dict[str, Any]:
        return {"time5K": 1660}


class EmailLogin:
    """GarminClientManager.login stand-in: raises the queued errors, then succeeds."""

    def __init__(self, *errors: Exception) -> None:
        self.errors = list(errors)
        self.calls = 0

    def __call__(self, allow_interactive_mfa: bool = False) -> Any:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return Unofficial()


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


def _settings(tmp_path: Path) -> Settings:
    return replace(
        Settings.from_env(),
        garmin_demo=False,
        garmin_auth_mode="hybrid",
        garmin_personal_api_key="key",
        garmin_email="runner@example.com",
        garmin_password="not-a-password",
        garmin_token_store=str(tmp_path),
        cache_ttl_seconds=0,
    )


def _hybrid(tmp_path: Path, login: EmailLogin) -> tuple[GarminClientManager, Clock]:
    manager = reset_manager(_settings(tmp_path))
    clock = Clock()
    manager._clock = clock
    manager.login_personal = Official  # type: ignore[method-assign]
    manager.login = login  # type: ignore[method-assign]
    return manager, clock


@pytest.mark.parametrize("error", [RATE_LIMITED, REJECTED], ids=["429", "rejected"])
def test_hybrid_serves_official_data_when_the_email_login_fails(
    tmp_path: Path, error: Exception
) -> None:
    _hybrid(tmp_path, EmailLogin(error))

    assert get_sleep(1)["daily"][0]["hours"] == 7.5
    fitness = get_fitness()
    assert fitness["vo2_max_running"] is None
    reasons = [entry["error"] for entry in fitness["errors"]]
    assert reasons and all(str(error) in reason for reason in reasons)


def test_derived_metrics_return_once_the_email_login_works_again(tmp_path: Path) -> None:
    login = EmailLogin(RATE_LIMITED)
    _, clock = _hybrid(tmp_path, login)

    assert get_fitness()["vo2_max_running"] is None
    clock.now += 7200

    assert get_fitness()["vo2_max_running"] == 47.0
    assert login.calls == 2


def test_the_email_login_is_retried_far_less_often_than_the_api_key(tmp_path: Path) -> None:
    """Every attempt sends the password; Garmin answers repeated ones with a lockout."""
    login = EmailLogin(*[RATE_LIMITED] * 20)
    manager, clock = _hybrid(tmp_path, login)
    manager.client()

    for _ in range(60):  # one hour, a call a minute
        clock.now += 60
        with pytest.raises(PersonalApiUnsupported):
            manager.client().get_race_predictions()

    assert 2 <= login.calls <= 4


def test_a_rejected_password_is_never_sent_again(tmp_path: Path) -> None:
    login = EmailLogin(*[REJECTED] * 5)
    manager, clock = _hybrid(tmp_path, login)
    manager.client()
    clock.now += 86400

    with pytest.raises(PersonalApiUnsupported, match="authentication failed"):
        manager.client().get_race_predictions()

    assert login.calls == 1


def test_an_official_error_is_not_hidden_by_the_missing_email_login(tmp_path: Path) -> None:
    manager, _ = _hybrid(tmp_path, EmailLogin(REJECTED))

    with pytest.raises(PersonalApiHttpError, match="HTTP 500"):
        manager.client().get_all_day_stress(DAY)


def test_hybrid_still_fails_when_neither_backend_can_sign_in(tmp_path: Path) -> None:
    manager, _ = _hybrid(tmp_path, EmailLogin(REJECTED))

    def no_key() -> Any:
        raise PersonalApiHttpError("HTTP 504", status_code=504)

    manager.login_personal = no_key  # type: ignore[method-assign]

    with pytest.raises(GarminAuthError):
        manager.client()


# ------------------------------------------------- GarminClientManager.login


class Library:
    """garminconnect.Garmin whose login fails the way the library reports it."""

    logins = 0

    def __init__(self, cause: Exception) -> None:
        self.cause = cause

    def login(self, token_store: str) -> None:
        type(self).logins += 1
        # garminconnect calls every failed profile request an authentication error.
        raise GarminConnectAuthenticationError("Failed to retrieve social profile") from self.cause


@pytest.mark.parametrize(
    ("cause", "mapped", "tokens_kept"),
    [
        (GarminConnectConnectionError("API Error 504"), GarminConnectionError, True),
        (TimeoutError("timed out"), GarminConnectionError, True),
        (GarminConnectConnectionError("API Error 429"), GarminRateLimitError, True),
        (GarminConnectConnectionError("API Error 401"), GarminAuthError, False),
    ],
    ids=["504", "timeout", "429", "401"],
)
def test_an_outage_does_not_delete_valid_tokens(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cause: Exception,
    mapped: type[Exception],
    tokens_kept: bool,
) -> None:
    tokens = tmp_path / "garmin_tokens.json"
    tokens.write_text("{}")
    manager = GarminClientManager(_settings(tmp_path))
    monkeypatch.setattr(Library, "logins", 0)
    monkeypatch.setattr(manager, "build_client", lambda allow_interactive_mfa: Library(cause))

    with pytest.raises(mapped):
        manager.login()

    assert tokens.exists() is tokens_kept
    # Without its tokens the library falls back to sending the password.
    assert Library.logins == (1 if tokens_kept else 2)
