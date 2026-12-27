"""Hybrid backend: use the official Personal API *and* the unofficial flow together.

Neither backend alone covers everything a training agent wants:

* the official Personal API is stable and returns the raw ``.FIT``, SpO2, weight,
  hydration and steps, but it cannot see metrics Garmin derives on the activity
  (training status/load, readiness, VO2 Max, race predictions, personal records);
* the unofficial email/password flow does expose those derived metrics, but it is
  fragile and can be rate-limited or locked out by SSO changes.

``GARMIN_AUTH_MODE=hybrid`` runs both and routes each call to the backend that
actually owns the data, falling back to the other one when a call fails. That way
one process can serve a full snapshot without the caller knowing which system
answered.
"""

from __future__ import annotations

import contextvars
import logging
import time
from collections.abc import Callable
from contextlib import contextmanager
from threading import Event, Lock
from typing import Any

from .errors import (
    BackendUnavailable,
    GarminRateLimitError,
    PersonalApiAuthError,
    PersonalApiError,
    PersonalApiHttpError,
    PersonalApiRateLimitError,
    PersonalApiUnsupported,
    is_transient,
)
from .personal_api import PersonalApiBackend

log = logging.getLogger("mcp-garmin-connect")

# Record of "which backend answered which method" for the current capture scope.
# A ContextVar (not a plain global) because ``get_full_snapshot`` runs sections in
# parallel, and because the day-loop helpers fan out into a nested thread pool:
# child threads inherit the reference, so their calls land in the same dict.
_usage_var: contextvars.ContextVar[dict[str, str] | None] = contextvars.ContextVar(
    "garmin_usage_sources", default=None
)


@contextmanager
def capture_usage() -> Any:
    """Collect ``{method: backend}`` for calls made inside the block."""
    sources: dict[str, str] = {}
    token = _usage_var.set(sources)
    try:
        yield sources
    finally:
        _usage_var.reset(token)


def capture_call(fn: Any, *args: Any, **kwargs: Any) -> tuple[Any, dict[str, str]]:
    """Run ``fn`` and return ``(result, {method: backend})`` for the calls it made."""
    with capture_usage() as sources:
        result = fn(*args, **kwargs)
    return result, dict(sources)


def merge_usage(sources: dict[str, str]) -> None:
    """Fold known sources into the active capture scope (used for cache hits)."""
    current = _usage_var.get()
    if current is not None and sources:
        current.update(sources)


def _record(method: str, backend_name: str) -> None:
    sources = _usage_var.get()
    if sources is not None:
        sources[method] = backend_name



# Wellness and raw-recording reads: the official API owns these.
PERSONAL_METHODS = frozenset(
    {
        "get_sleep_data",
        "get_hrv_data",
        "get_rhr_day",
        "get_all_day_stress",
        "get_body_battery",
        "get_activities",
        "get_activity",
        "get_activity_splits",
        "get_activity_workouts",
        "get_body_composition",
        "get_daily_summaries",
        "get_spo2",
        "get_hydration",
        "get_steps",
        "get_fitness_age",
        "download_activity_file",
    }
)

# Garmin-derived metrics: only the unofficial flow has them.
UNOFFICIAL_METHODS = frozenset(
    {
        "get_training_status",
        "get_training_readiness",
        "get_race_predictions",
        "get_max_metrics",
        "get_cycling_ftp",
        "get_personal_record",
        "get_stats",
        "connectapi",
    }
)

# Errors that mean "this backend cannot answer", so the other one may try.
_FALLBACK_ERRORS = (PersonalApiUnsupported, PersonalApiHttpError, PersonalApiRateLimitError)
# Errors that mean "credentials are wrong" — never silently masked.
_FATAL_ERRORS = (PersonalApiAuthError,)


class UnavailableBackend:
    """Stands in for a backend that failed to initialise.

    Used when the API key or the password is rejected: the hybrid keeps serving
    from the other backend instead of refusing to start, and calls that only the
    missing backend could answer raise a clear, recorded error. Methods the missing
    client never had (``offers``) are left out, so the error of the backend that
    does have them is not replaced by this one.
    """

    supports_derived_metrics = False

    def __init__(
        self,
        backend_name: str,
        reason: str,
        offers: Callable[[str], bool] = PersonalApiBackend.offers,
    ) -> None:
        self.backend_name = backend_name
        self.reason = reason
        self._offers = offers

    @property
    def display_name(self) -> None:
        return None

    def close(self) -> None:
        return None

    @property
    def connected(self) -> bool:
        return False

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_") or not self._offers(name):
            raise AttributeError(name)

        def unavailable(*_args: Any, **_kwargs: Any) -> Any:
            raise BackendUnavailable(f"{self.backend_name} unavailable: {self.reason}")

        return unavailable


class ReconnectingBackend(UnavailableBackend):
    """Stands in for a backend whose login failed for a reason that may pass.

    A gateway timeout while the server starts must not leave a long-running
    process degraded until someone restarts it. The first call after the cool-down
    repeats the login: on success this object hands every later call to the real
    backend, otherwise the cool-down doubles. Only that one call waits for a slow
    Garmin. Calls arriving meanwhile give the login a few seconds, so a quick
    recovery serves a whole parallel snapshot from one backend, and then fall back.
    """

    LABEL = "Personal API"
    INITIAL_COOLDOWN_SECONDS = 30.0
    MAX_COOLDOWN_SECONDS = 900.0
    RATE_LIMIT_COOLDOWN_SECONDS = 300.0
    JOIN_ATTEMPT_SECONDS = 5.0

    def __init__(
        self,
        backend_name: str,
        error: Exception,
        connect: Callable[[], Any],
        *,
        offers: Callable[[str], bool] = PersonalApiBackend.offers,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(backend_name, "", offers)
        self._connect = connect
        self._clock = clock
        self._lock = Lock()
        self._backend: Any = None
        self._attempt: Event | None = None  # set while one thread is logging in
        self._join_until = 0.0
        self._failures = 0
        self._retry_at: float | None = None  # None: never try again
        self._schedule_retry(error)

    @property
    def display_name(self) -> str | None:
        return getattr(self._backend, "display_name", None)

    @property
    def connected(self) -> bool:
        return self._backend is not None

    def close(self) -> None:
        with self._lock:
            self._retry_at = None
        closer = getattr(self._backend, "close", None)
        if callable(closer):
            closer()

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        if self._backend is not None:
            return getattr(self._backend, name)
        unavailable = super().__getattr__(name)
        if not self._worth_a_login(name):
            return unavailable

        def call(*args: Any, **kwargs: Any) -> Any:
            backend = self._reconnected()
            fn = unavailable if backend is None else getattr(backend, name)
            return fn(*args, **kwargs)

        return call

    def _worth_a_login(self, name: str) -> bool:
        return name not in UNOFFICIAL_METHODS  # the official API cannot answer these

    def _reconnected(self) -> Any | None:
        """The real backend, after a login attempt if one is due; None while it is away."""
        with self._lock:
            if self._backend is not None:
                return self._backend
            now = self._clock()
            attempt, join_seconds = self._attempt, self._join_until - now
            if attempt is None:
                if self._retry_at is None or now < self._retry_at:
                    return None
                self._attempt = Event()
                self._join_until = now + self.JOIN_ATTEMPT_SECONDS
        if attempt is None:
            self._login()
        else:
            attempt.wait(max(0.0, join_seconds))
        return self._backend

    def _login(self) -> None:
        try:
            backend = self._connect()
        except Exception as exc:  # noqa: BLE001 - stay degraded, whatever went wrong
            self._schedule_retry(exc)
            log.warning("%s still unavailable: %s", self.LABEL, self.reason)
        else:
            self._backend = backend
            # Same level as the outage, or the log would only ever show the bad half.
            log.warning("%s is available again, using both backends", self.LABEL)
        finally:
            with self._lock:
                attempt, self._attempt = self._attempt, None
            if attempt is not None:
                attempt.set()

    def _schedule_retry(self, error: Exception) -> None:
        reason = f"{type(error).__name__}: {error}"
        with self._lock:
            if not is_transient(error):
                self._retry_at = None
                self.reason = reason
                return
            cooldown = self.INITIAL_COOLDOWN_SECONDS * 2 ** min(self._failures, 10)
            if isinstance(error, (PersonalApiRateLimitError, GarminRateLimitError)):
                cooldown = max(cooldown, self.RATE_LIMIT_COOLDOWN_SECONDS)
            cooldown = min(cooldown, self.MAX_COOLDOWN_SECONDS)
            self._failures += 1
            self._retry_at = self._clock() + cooldown
            self.reason = f"{reason} (next attempt after {cooldown:.0f}s)"


class ReconnectingEmailBackend(ReconnectingBackend):
    """The same for the email login, with far more patience.

    Each attempt can send the password, and Garmin answers repeated logins with an
    IP rate limit. Only Garmin-derived metrics are missing in the meantime.
    """

    LABEL = "Garmin email login"
    INITIAL_COOLDOWN_SECONDS = 300.0
    MAX_COOLDOWN_SECONDS = 3600.0
    RATE_LIMIT_COOLDOWN_SECONDS = 1800.0

    @property
    def supports_derived_metrics(self) -> bool:
        # Tools ask this before they look for VO2 Max, so it has to try as well.
        return self._reconnected() is not None

    def _worth_a_login(self, name: str) -> bool:
        return True


class HybridBackend:
    """Routes each client call to the backend that owns that data set."""

    backend_name = "hybrid"

    def __init__(self, personal: Any, unofficial: Any) -> None:
        self._personal = personal
        self._unofficial = unofficial

    @property
    def outages(self) -> dict[str, str]:
        """``{backend: reason}`` for each backend that is signed out right now."""
        return {
            backend.backend_name: backend.reason
            for backend in (self._personal, self._unofficial)
            if isinstance(backend, UnavailableBackend) and not backend.connected
        }

    @property
    def supports_derived_metrics(self) -> bool:
        return any(
            getattr(backend, "supports_derived_metrics", True)
            for backend in (self._personal, self._unofficial)
        )

    @property
    def display_name(self) -> str | None:
        for backend in (self._personal, self._unofficial):
            name = getattr(backend, "display_name", None)
            if isinstance(name, str) and name:
                return name
        return None

    def close(self) -> None:
        for backend in (self._personal, self._unofficial):
            closer = getattr(backend, "close", None)
            if callable(closer):
                closer()

    def routing(self) -> dict[str, str]:
        """Which backend answers which method, for `doctor` and debugging."""
        return {
            "personal": sorted(PERSONAL_METHODS),
            "unofficial": sorted(UNOFFICIAL_METHODS),
        }

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        personal_fn = getattr(self._personal, name, None)
        unofficial_fn = getattr(self._unofficial, name, None)
        personal_name = getattr(self._personal, "backend_name", "personal")
        unofficial_name = getattr(self._unofficial, "backend_name", "unofficial")
        preferred = (
            [(personal_name, personal_fn), (unofficial_name, unofficial_fn)]
            if name in PERSONAL_METHODS
            else [(unofficial_name, unofficial_fn), (personal_name, personal_fn)]
        )
        available = [(backend, fn) for backend, fn in preferred if callable(fn)]
        if not available:
            raise AttributeError(name)
        return _make_router(name, available)


def _more_telling(first: Exception | None, second: Exception) -> Exception:
    """Which of two backends' errors explains why a call got no answer.

    That is the last one, except that a signed-out email login does not explain a
    failure of the Personal API, and "not in the Personal API" does not explain a
    missing metric whose own backend is signed out.
    """
    official_failed = isinstance(first, PersonalApiError) and isinstance(
        second, BackendUnavailable
    )
    owner_signed_out = isinstance(first, BackendUnavailable) and isinstance(
        second, PersonalApiUnsupported
    )
    return first if official_failed or owner_signed_out else second


def _make_router(name: str, available: list[tuple[str, Any]]) -> Any:
    def call(*args: Any, **kwargs: Any) -> Any:
        last_error: Exception | None = None
        for index, (backend_name, fn) in enumerate(available):
            try:
                result = fn(*args, **kwargs)
            except _FATAL_ERRORS:
                raise
            except _FALLBACK_ERRORS as exc:
                last_error = _more_telling(last_error, exc)
                if index == len(available) - 1:
                    break
                log.info("%s unavailable on one backend (%s), trying the other", name, exc)
            except Exception as exc:  # noqa: BLE001 - last resort fallback
                last_error = _more_telling(last_error, exc)
                if index == len(available) - 1:
                    break
                log.info("%s failed (%s), trying the other backend", name, exc)
            else:
                _record(name, backend_name)
                return result
        if last_error is not None:
            raise last_error
        raise AttributeError(name)

    return call
