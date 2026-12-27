"""A transient Personal API failure must not outlive the outage that caused it."""

from __future__ import annotations

import base64
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest

import mcp_garmin_connect.personal_api as personal_api
from mcp_garmin_connect.config import Settings
from mcp_garmin_connect.errors import (
    PersonalApiAuthError,
    PersonalApiHttpError,
    PersonalApiRateLimitError,
)
from mcp_garmin_connect.garmin_client import GarminClientManager, reset_manager
from mcp_garmin_connect.tools import get_sleep, get_stress

DAY = "2026-10-27"


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Official:
    backend_name = "personal"
    display_name = "official-user"

    def get_sleep_data(self, cdate: str) -> dict[str, Any]:
        return {"from": "official"}


class Unofficial:
    backend_name = "unofficial"
    display_name = None

    def get_sleep_data(self, cdate: str) -> dict[str, Any]:
        return {"from": "unofficial"}

    def get_max_metrics(self, cdate: str) -> Any:
        raise RuntimeError("unofficial endpoint down")


class Login:
    """login_personal stand-in: raises the queued errors, then succeeds."""

    def __init__(self, *errors: Exception) -> None:
        self.errors = list(errors)
        self.calls = 0

    def __call__(self) -> Any:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return Official()


def _settings(mode: str, **overrides: Any) -> Settings:
    return replace(
        Settings.from_env(),
        garmin_demo=False,
        garmin_auth_mode=mode,
        garmin_personal_api_key="key",
        garmin_email="a@b.c",
        garmin_password="secret",
        **overrides,
    )


def _manager(mode: str, login: Any) -> tuple[GarminClientManager, Clock]:
    manager = GarminClientManager(_settings(mode))
    clock = Clock()
    manager._clock = clock
    manager.login_personal = login  # type: ignore[method-assign]
    manager.login = lambda allow_interactive_mfa=False: Unofficial()  # type: ignore[method-assign]
    return manager, clock


def _source(manager: GarminClientManager) -> str:
    return manager.client().get_sleep_data(DAY)["from"]


GATEWAY_TIMEOUT = PersonalApiHttpError("token request failed with HTTP 504", status_code=504)


# -------------------------------------------------------------------- hybrid


@pytest.mark.parametrize(
    "error",
    [
        GATEWAY_TIMEOUT,
        PersonalApiHttpError("token request failed: timed out"),  # no response at all
        PersonalApiRateLimitError("rate limited"),
        PersonalApiHttpError("no recognisable access token", status_code=200),  # maintenance page
        ConnectionResetError("reset"),
    ],
    ids=["504", "timeout", "429", "unusable-200", "connection"],
)
def test_hybrid_returns_to_the_official_backend_after_a_transient_failure(
    error: Exception,
) -> None:
    login = Login(error)
    manager, clock = _manager("hybrid", login)

    assert _source(manager) == "unofficial"
    clock.now += 3600
    assert _source(manager) == "official"
    assert manager.client().display_name == "official-user"
    assert login.calls == 2


def test_hybrid_does_not_hammer_garmin_during_the_cool_down() -> None:
    login = Login(*[GATEWAY_TIMEOUT] * 50)
    manager, _ = _manager("hybrid", login)

    for _ in range(20):
        assert _source(manager) == "unofficial"
    assert login.calls == 1


def test_cool_down_backs_off_and_is_capped() -> None:
    login = Login(*[GATEWAY_TIMEOUT] * 200)
    manager, clock = _manager("hybrid", login)
    _source(manager)

    attempts = [clock.now]
    for _ in range(5000):
        clock.now += 1
        before = login.calls
        _source(manager)
        if login.calls > before:
            attempts.append(clock.now)

    gaps = [later - earlier for earlier, later in zip(attempts, attempts[1:], strict=False)]
    assert gaps[:5] == [30, 60, 120, 240, 480]
    assert set(gaps[5:]) == {900}


@pytest.mark.parametrize(
    "error",
    [
        PersonalApiAuthError("key expired"),
        PersonalApiHttpError("bad request", status_code=400),
        RuntimeError("GARMIN_PERSONAL_API_KEY is not set"),
    ],
    ids=["rejected-key", "400", "missing-key"],
)
def test_a_rejected_key_is_not_retried(error: Exception) -> None:
    login = Login(error)
    manager, clock = _manager("hybrid", login)

    for _ in range(5):
        assert _source(manager) == "unofficial"
        clock.now += 86_400

    assert login.calls == 1


def test_a_key_rejected_while_reconnecting_stops_the_retries() -> None:
    login = Login(GATEWAY_TIMEOUT, PersonalApiAuthError("key expired"))
    manager, clock = _manager("hybrid", login)

    for _ in range(5):
        assert _source(manager) == "unofficial"
        clock.now += 86_400

    assert login.calls == 2


def test_concurrent_calls_share_one_reconnect_and_all_get_official_data() -> None:
    class SlowLogin(Login):
        def __call__(self) -> Any:
            if self.calls:
                time.sleep(0.05)
            return super().__call__()

    login = SlowLogin(GATEWAY_TIMEOUT)
    manager, clock = _manager("hybrid", login)
    _source(manager)
    clock.now += 3600

    with ThreadPoolExecutor(max_workers=8) as pool:
        sources = list(pool.map(lambda _: _source(manager), range(24)))

    assert login.calls == 2
    assert set(sources) == {"official"}


def test_a_hanging_reconnect_only_holds_up_the_call_that_started_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mcp_garmin_connect.hybrid import ReconnectingBackend

    monkeypatch.setattr(ReconnectingBackend, "JOIN_ATTEMPT_SECONDS", 0.05)
    started, release = threading.Event(), threading.Event()

    class HangingLogin(Login):
        def __call__(self) -> Any:
            if self.calls:
                started.set()
                release.wait(10)
            return super().__call__()

    login = HangingLogin(GATEWAY_TIMEOUT)
    manager, clock = _manager("hybrid", login)
    _source(manager)
    clock.now += 3600

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(_source, manager)
        assert started.wait(5)
        try:
            other = pool.submit(_source, manager)
            assert other.result(timeout=5) == "unofficial"
            assert not first.done()
        finally:
            release.set()
        assert first.result(timeout=5) == "official"
    assert login.calls == 2


def test_derived_metrics_do_not_trigger_a_reconnect() -> None:
    login = Login(GATEWAY_TIMEOUT)
    manager, clock = _manager("hybrid", login)
    manager.client()
    clock.now += 3600

    with pytest.raises(Exception, match="personal unavailable"):
        manager.client().get_max_metrics(DAY)  # unofficial-only data, and it failed

    assert login.calls == 1


def test_unavailable_error_says_why_and_when() -> None:
    manager, _ = _manager("hybrid", Login(GATEWAY_TIMEOUT))

    with pytest.raises(Exception, match=r"personal unavailable.*HTTP 504.*30s"):
        manager.client().get_spo2(DAY)  # only the official API has it


def test_rate_limit_on_daily_stats_is_recognised_while_the_official_backend_is_down() -> None:
    """The stand-in must not answer for methods the official client never had."""

    class GarminConnectTooManyRequestsError(Exception):
        pass

    class Limited(Unofficial):
        calls = 0

        def get_all_day_stress(self, cdate: str) -> dict[str, Any]:
            return {"avgStressLevel": 30}

        def get_stats(self, cdate: str) -> dict[str, Any]:
            Limited.calls += 1
            raise GarminConnectTooManyRequestsError("429")

    manager = reset_manager(_settings("hybrid"))
    manager.login_personal = Login(GATEWAY_TIMEOUT)  # type: ignore[method-assign]
    manager.login = lambda allow_interactive_mfa=False: Limited()  # type: ignore[method-assign]

    result = get_stress(days=20)

    assert result["period_avg_stress"] == 30.0
    assert Limited.calls <= 4


# --------------------------------------------------- the real login, over HTTP


def _jwt() -> str:
    claims = json.dumps({"exp": int(time.time()) + 86_400}).encode()
    return f"header.{base64.urlsafe_b64encode(claims).rstrip(b'=').decode()}.signature"


class FakeGarminHost:
    """The Personal API host: the token endpoint answers 504 while ``down``."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.down = True
        self.token_requests = 0
        self.clients: list[httpx.Client] = []
        real_client = httpx.Client

        def make_client(**_kwargs: Any) -> httpx.Client:
            client = real_client(transport=httpx.MockTransport(self.handle))
            self.clients.append(client)
            return client

        monkeypatch.setattr(personal_api.httpx, "Client", make_client)

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == personal_api.TOKEN_PATH:
            self.token_requests += 1
            if self.down:
                return httpx.Response(504)
            return httpx.Response(200, text=_jwt(), headers={"content-type": "text/plain"})
        if path.startswith("/sleep-service"):
            return httpx.Response(200, json=[_sleep_row()])
        return httpx.Response(200, json={})


def _sleep_row() -> dict[str, Any]:
    return {"calendarDate": date.today().isoformat(), "sleepTimeSeconds": 25200}


@pytest.mark.parametrize("mode", ["hybrid", "personal"])
def test_a_504_on_the_token_request_at_startup_heals(
    mode: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    host = FakeGarminHost(monkeypatch)
    manager = reset_manager(
        _settings(mode, garmin_personal_token_cache=str(tmp_path / "token.json"))
    )
    clock = Clock()
    manager._clock = clock

    class NoSleep:
        backend_name = "unofficial"

        def get_sleep_data(self, cdate: str) -> dict[str, Any]:
            return {}

    manager.login = lambda allow_interactive_mfa=False: NoSleep()  # type: ignore[method-assign]

    if mode == "hybrid":
        assert get_sleep(days=1)["avg_hours"] is None
    else:
        with pytest.raises(PersonalApiHttpError):
            get_sleep(days=1)
    assert host.clients[0].is_closed, "a failed login must not leak its connection pool"

    host.down = False
    clock.now += 3600
    manager.cache.clear()  # the degraded answer may be served until its TTL runs out

    assert get_sleep(days=1)["avg_hours"] == 7.0


# ------------------------------------------------------------- personal alone


def test_a_burst_of_calls_during_an_outage_costs_one_login() -> None:
    """A snapshot makes dozens of calls; each must not wait for its own timeout."""
    login = Login(*[GATEWAY_TIMEOUT] * 100)
    manager, clock = _manager("personal", login)

    for _ in range(30):
        with pytest.raises(PersonalApiHttpError, match="HTTP 504"):
            manager.client()
    assert login.calls == 1

    login.errors.clear()
    clock.now += 30
    assert _source(manager) == "official"
    assert login.calls == 2
