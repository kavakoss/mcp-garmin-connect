from __future__ import annotations

import os
import stat
from dataclasses import replace
from typing import Any

import pytest

from mcp_garmin_connect import doctor
from mcp_garmin_connect.config import Settings
from mcp_garmin_connect.errors import PersonalApiAuthError
from mcp_garmin_connect.garmin_client import GarminClientManager
from mcp_garmin_connect.hybrid import HybridBackend, UnavailableBackend


def _hybrid_settings(tmp_path: Any) -> Settings:
    return replace(
        Settings.from_env(),
        garmin_demo=False,
        garmin_auth_mode="hybrid",
        garmin_personal_api_key="test-key",
        garmin_email="runner@example.com",
        garmin_password="not-a-password",
        garmin_token_store=str(tmp_path),
        garmin_personal_token_cache=str(tmp_path / "personal.json"),
    )


def _live_check(monkeypatch: pytest.MonkeyPatch, tmp_path: Any, personal: Any) -> doctor.Check:
    settings = _hybrid_settings(tmp_path)
    monkeypatch.setattr(doctor.Settings, "from_env", classmethod(lambda cls: settings))
    monkeypatch.setattr(
        doctor.GarminClientManager,
        "login_hybrid",
        lambda self: HybridBackend(personal=personal, unofficial=object()),
    )
    checks = doctor.run_checks(include_live=True)
    return next(check for check in checks if check.name == "garmin-live-login")


def test_live_check_fails_when_hybrid_runs_without_the_official_backend(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    reason = f"{PersonalApiAuthError.__name__}: key rejected"

    check = _live_check(monkeypatch, tmp_path, UnavailableBackend("personal", reason))

    assert not check.ok
    assert "key rejected" in check.detail


def test_live_check_passes_when_both_backends_answer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    assert _live_check(monkeypatch, tmp_path, object()).ok


@pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits")
def test_login_keeps_the_token_cache_private(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    class Client:
        def login(self, token_store: str) -> None:
            path = os.path.join(token_store, "garmin_tokens.json")
            with open(path, "w") as handle:  # like garminconnect: default umask
                handle.write("{}")
            os.chmod(path, 0o644)

    manager = GarminClientManager(settings=_hybrid_settings(tmp_path))
    monkeypatch.setattr(manager, "build_client", lambda allow_interactive_mfa: Client())

    manager.login()

    assert stat.S_IMODE((tmp_path / "garmin_tokens.json").stat().st_mode) == 0o600
