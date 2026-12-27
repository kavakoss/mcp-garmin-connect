from __future__ import annotations


class GarminMCPError(RuntimeError):
    """Base package error."""


class GarminAuthError(GarminMCPError):
    """Garmin credentials or token cache failed authentication."""


class GarminRateLimitError(GarminMCPError):
    """Garmin rejected a request because of rate limiting."""


class GarminConnectionError(GarminMCPError):
    """Garmin request failed because of a network or service issue."""


class PersonalApiError(GarminMCPError):
    """Base error for the official Garmin Connect Personal API."""


class PersonalApiAuthError(PersonalApiError):
    """The Personal API key is missing, expired, revoked, or rejected."""


class PersonalApiRateLimitError(PersonalApiError):
    """The Personal API rejected a request because of rate limiting."""


class PersonalApiHttpError(PersonalApiError):
    """The Personal API returned an unsuccessful response."""

    def __init__(self, message: str, *, status_code: int | None = None, url: str = "") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.url = url


class PersonalApiUnsupported(PersonalApiError):
    """The requested metric is not exposed by the official Personal API.

    Garmin's Personal API covers the raw recording plus health summaries; values
    Garmin derives on top of an activity (VO2 Max, recovery time, performance
    condition, training status/load, race predictions) are not in the documented
    endpoint list.
    """


class BackendUnavailable(PersonalApiUnsupported):
    """One half of hybrid mode is signed out, so it cannot answer at all."""


def is_transient(exc: BaseException) -> bool:
    """Whether a failed login is worth another attempt later.

    Outages (5xx), rate limits, timeouts and dropped connections pass. So does a
    success status with an unusable body, typically a maintenance page. A rejected
    key or password, any other 4xx or a configuration error will not fix itself.
    """
    if isinstance(
        exc, (PersonalApiRateLimitError, GarminRateLimitError, GarminConnectionError)
    ):
        return True
    if isinstance(exc, PersonalApiHttpError):
        status = exc.status_code  # None: the request never got a response
        return status is None or not 400 <= status < 500 or status in {408, 425, 429}
    return isinstance(exc, (TimeoutError, ConnectionError))
