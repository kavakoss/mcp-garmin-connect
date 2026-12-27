import json
from typing import Any

import httpx
import pytest

import mcp_garmin_connect.config as config
import mcp_garmin_connect.providers as providers
from mcp_garmin_connect.cli import main
from mcp_garmin_connect.garmin_client import reset_manager
from mcp_garmin_connect.providers import supported_providers

PROVIDER_REQUESTS = {
    "deepseek": ("api.deepseek.com", "/chat/completions"),
    "openai": ("api.openai.com", "/v1/chat/completions"),
    "claude": ("api.anthropic.com", "/v1/messages"),
    "openrouter": ("openrouter.ai", "/api/v1/chat/completions"),
    "gemini": (
        "generativelanguage.googleapis.com",
        "/v1beta/models/test-model:generateContent",
    ),
}


def _reply(provider: str, *, call_tool: bool) -> dict[str, Any]:
    """A provider answer: first a get_sleep tool call, then plain text."""
    if provider == "claude":
        block = (
            {"type": "tool_use", "id": "t1", "name": "get_sleep", "input": {"days": 1}}
            if call_tool
            else {"type": "text", "text": "Slept well."}
        )
        return {"content": [block]}
    if provider == "gemini":
        part = (
            {"functionCall": {"name": "get_sleep", "args": {"days": 1}}}
            if call_tool
            else {"text": "Slept well."}
        )
        return {"candidates": [{"content": {"parts": [part]}}]}
    if call_tool:
        function = {"name": "get_sleep", "arguments": '{"days": 1}'}
        return {"choices": [{"message": {"tool_calls": [{"id": "t1", "function": function}]}}]}
    return {"choices": [{"message": {"content": "Slept well."}}]}


@pytest.fixture
def provider_requests(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    """Demo data, dummy keys and a transport that never leaves the process."""
    monkeypatch.setattr(config, "load_environment", lambda: None)  # ignore any local .env
    monkeypatch.setenv("GARMIN_DEMO", "1")
    for name in ("DEEPSEEK", "OPENAI", "ANTHROPIC", "OPENROUTER", "GEMINI"):
        monkeypatch.setenv(f"{name}_API_KEY", "dummy")
        monkeypatch.delenv(f"{name}_BASE_URL", raising=False)
    reset_manager()
    requests: list[httpx.Request] = []
    real_client = httpx.Client

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        provider = next(
            name for name, (host, _) in PROVIDER_REQUESTS.items() if host == request.url.host
        )
        return httpx.Response(200, json=_reply(provider, call_tool=len(requests) == 1))

    monkeypatch.setattr(
        providers.httpx,
        "Client",
        lambda **kwargs: real_client(**kwargs, transport=httpx.MockTransport(handle)),
    )
    return requests


def test_tools_command_lists_capabilities(capsys) -> None:
    main(["tools"])
    payload = json.loads(capsys.readouterr().out)
    assert "tools" in payload
    assert "prompts" in payload
    assert any(tool["name"] == "get_recovery" for tool in payload["tools"])


def test_every_supported_provider_is_covered_here() -> None:
    assert sorted(PROVIDER_REQUESTS) == sorted(supported_providers())


@pytest.mark.parametrize("provider", supported_providers())
def test_ask_works_with_every_supported_provider(
    provider: str, provider_requests: list[httpx.Request], capsys: pytest.CaptureFixture[str]
) -> None:
    main(
        [
            "ask",
            "How did I sleep?",
            "--provider",
            provider,
            "--model",
            "test-model",
            "--allow-external-health-data",
        ]
    )

    out = capsys.readouterr()
    assert out.out.strip() == "Slept well."
    assert "get_sleep" in out.err
    assert [(r.url.host, r.url.path) for r in provider_requests] == [
        PROVIDER_REQUESTS[provider]
    ] * 2
    assert b"avg_hours" in provider_requests[1].content, "the tool result goes back to the model"


@pytest.mark.parametrize("provider", supported_providers())
def test_ask_requires_external_health_data_opt_in(
    provider: str, provider_requests: list[httpx.Request]
) -> None:
    with pytest.raises(SystemExit, match="--allow-external-health-data"):
        main(["ask", "How is my recovery?", "--provider", provider])

    assert provider_requests == [], "nothing may be sent before the opt-in"
