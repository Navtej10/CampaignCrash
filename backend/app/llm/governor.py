from __future__ import annotations

import logging
import math
import os
import sqlite3
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any, Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.config import (
    GEMINI_IMAGE_TOKEN_ESTIMATE,
    GEMINI_MAX_CALLS_PER_RUN,
    GEMINI_MAX_CONCURRENCY,
    GEMINI_MAX_WAIT_SECONDS,
    GEMINI_RPD,
    GEMINI_RPM,
    GEMINI_TPM,
    MAX_RUNS_PER_IP_DAY,
    MAX_RUNS_PER_IP_HOUR,
    USAGE_DB_PATH,
)
from app.llm.base import LLMImage, RateLimitExceeded

logger = logging.getLogger(__name__)


class _USPacificFallbackTZ(tzinfo):
    """Fallback America/Los_Angeles tzinfo when system/tzdata is unavailable (e.g. Windows)."""

    def _dst_bounds(self, year: int) -> tuple[datetime, datetime]:
        # 2nd Sunday of March at 02:00 PST, 1st Sunday of November at 02:00 PDT
        mar1 = datetime(year, 3, 1)
        mar_sun = mar1 + timedelta(days=(6 - mar1.weekday()) % 7 + 7)
        dst_start = mar_sun.replace(hour=2)
        nov1 = datetime(year, 11, 1)
        nov_sun = nov1 + timedelta(days=(6 - nov1.weekday()) % 7)
        dst_end = nov_sun.replace(hour=2)
        return dst_start, dst_end

    def dst(self, dt: datetime | None) -> timedelta:
        if dt is None:
            return timedelta(0)
        naive = dt.replace(tzinfo=None)
        start, end = self._dst_bounds(naive.year)
        return timedelta(hours=1) if start <= naive < end else timedelta(0)

    def utcoffset(self, dt: datetime | None) -> timedelta:
        return timedelta(hours=-8) + self.dst(dt)

    def tzname(self, dt: datetime | None) -> str:
        return "PDT" if self.dst(dt) else "PST"


try:
    PACIFIC_TZ: tzinfo = ZoneInfo("America/Los_Angeles")
except ZoneInfoNotFoundError:
    PACIFIC_TZ = _USPacificFallbackTZ()


def pacific_day_key(now: datetime | None = None) -> str:
    dt = (now or datetime.now(PACIFIC_TZ)).astimezone(PACIFIC_TZ)
    return dt.strftime("%Y-%m-%d")


def next_pacific_midnight(now: datetime | None = None) -> datetime:
    dt = (now or datetime.now(PACIFIC_TZ)).astimezone(PACIFIC_TZ)
    tomorrow = (dt + timedelta(days=1)).date()
    return datetime(tomorrow.year, tomorrow.month, tomorrow.day, 0, 0, 0, tzinfo=PACIFIC_TZ)


def seconds_until_pacific_reset(now: datetime | None = None) -> int:
    cur = (now or datetime.now(PACIFIC_TZ)).astimezone(PACIFIC_TZ)
    reset = next_pacific_midnight(cur)
    return max(1, int(math.ceil((reset - cur).total_seconds())))


class RateGovernor:
    """Thread-safe free-tier rate governor with sliding 60s RPM/TPM windows,
    Pacific-midnight daily counter persisted to SQLite (with in-memory fallback),
    concurrency semaphore, and daily circuit breaker.
    """

    def __init__(
        self,
        rpm: int = GEMINI_RPM,
        tpm: int = GEMINI_TPM,
        rpd: int = GEMINI_RPD,
        max_concurrency: int = GEMINI_MAX_CONCURRENCY,
        max_wait_seconds: float = GEMINI_MAX_WAIT_SECONDS,
        max_calls_per_run: int = GEMINI_MAX_CALLS_PER_RUN,
        image_token_estimate: int = GEMINI_IMAGE_TOKEN_ESTIMATE,
        db_path: str = USAGE_DB_PATH,
        clock: Callable[[], float] = time.time,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self.rpm = max(1, rpm)
        self.tpm = max(1, tpm)
        self.rpd = max(1, rpd)
        self.max_concurrency = max(1, max_concurrency)
        self.max_wait_seconds = max(0.0, max_wait_seconds)
        self.max_calls_per_run = max(1, max_calls_per_run)
        self.image_token_estimate = max(0, image_token_estimate)
        self.db_path = db_path
        self._clock = clock
        self._now_fn = now_fn or (lambda: datetime.now(PACIFIC_TZ))

        self._lock = threading.Lock()
        self._semaphore = threading.Semaphore(self.max_concurrency)
        self._req_window: deque[float] = deque()
        self._tok_window: deque[tuple[float, int]] = deque()

        self._in_memory_only = False
        self._mem_day_key: str = pacific_day_key(self._now_fn())
        self._mem_requests_used: int = 0
        self._mem_breaker_until: float | None = None

        self._init_db()

    def _init_db(self) -> None:
        try:
            parent = os.path.dirname(os.path.abspath(self.db_path))
            if parent:
                os.makedirs(parent, exist_ok=True)
            with sqlite3.connect(self.db_path, timeout=5.0) as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS daily_usage (
                        day_key TEXT PRIMARY KEY,
                        requests_used INTEGER NOT NULL DEFAULT 0,
                        breaker_until REAL
                    )
                    """
                )
                conn.commit()
        except Exception as exc:
            self._in_memory_only = True
            logger.warning(
                "Could not initialize usage SQLite DB at %s (%s); falling back to in-memory counters.",
                self.db_path,
                exc,
            )

    def _get_daily_state(self, day_key: str) -> tuple[int, float | None]:
        if self._in_memory_only:
            if self._mem_day_key != day_key:
                self._mem_day_key = day_key
                self._mem_requests_used = 0
                self._mem_breaker_until = None
            return self._mem_requests_used, self._mem_breaker_until

        try:
            with sqlite3.connect(self.db_path, timeout=5.0) as conn:
                row = conn.execute(
                    "SELECT requests_used, breaker_until FROM daily_usage WHERE day_key = ?",
                    (day_key,),
                ).fetchone()
                if row is None:
                    return 0, None
                return int(row[0]), (float(row[1]) if row[1] is not None else None)
        except Exception as exc:
            logger.warning("SQLite read failed (%s); using in-memory fallback.", exc)
            self._in_memory_only = True
            return self._mem_requests_used, self._mem_breaker_until

    def _save_daily_state(self, day_key: str, requests_used: int, breaker_until: float | None) -> None:
        if self._in_memory_only:
            self._mem_day_key = day_key
            self._mem_requests_used = requests_used
            self._mem_breaker_until = breaker_until
            return

        try:
            with sqlite3.connect(self.db_path, timeout=5.0) as conn:
                conn.execute(
                    """
                    INSERT INTO daily_usage (day_key, requests_used, breaker_until)
                    VALUES (?, ?, ?)
                    ON CONFLICT(day_key) DO UPDATE SET
                        requests_used = excluded.requests_used,
                        breaker_until = excluded.breaker_until
                    """,
                    (day_key, requests_used, breaker_until),
                )
                conn.commit()
        except Exception as exc:
            logger.warning("SQLite write failed (%s); switching to in-memory fallback.", exc)
            self._in_memory_only = True
            self._mem_day_key = day_key
            self._mem_requests_used = requests_used
            self._mem_breaker_until = breaker_until

    def _prune_windows(self, now_ts: float) -> None:
        cutoff = now_ts - 60.0
        while self._req_window and self._req_window[0] <= cutoff:
            self._req_window.popleft()
        while self._tok_window and self._tok_window[0][0] <= cutoff:
            self._tok_window.popleft()

    def estimate_tokens(
        self,
        system: str,
        user: str,
        images: list[LLMImage] | None = None,
    ) -> int:
        text_chars = len(system or "") + len(user or "")
        text_tokens = max(1, math.ceil(text_chars / 4))
        img_tokens = len(images or []) * self.image_token_estimate
        return text_tokens + img_tokens

    def trip_daily_breaker(self, until_ts: float | None = None) -> None:
        now_dt = self._now_fn()
        day_key = pacific_day_key(now_dt)
        target_until = until_ts if until_ts is not None else next_pacific_midnight(now_dt).timestamp()
        with self._lock:
            used, existing_until = self._get_daily_state(day_key)
            final_until = max(existing_until or 0.0, target_until)
            self._save_daily_state(day_key, used, final_until)

    def preflight_check(self, estimated_calls: int) -> None:
        if estimated_calls > self.max_calls_per_run:
            raise RateLimitExceeded(
                kind="daily",
                retry_after_seconds=None,
                message=(
                    f"This run requires ~{estimated_calls} LLM calls, which exceeds the per-run cap "
                    f"({self.max_calls_per_run}). Enable Light mode (DEV_LIGHT_MODE=1) or select fewer personas."
                ),
            )
        now_dt = self._now_fn()
        day_key = pacific_day_key(now_dt)
        now_ts = now_dt.timestamp()
        with self._lock:
            used, breaker_until = self._get_daily_state(day_key)
            if breaker_until is not None and now_ts < breaker_until:
                retry_sec = max(1, int(math.ceil(breaker_until - now_ts)))
                raise RateLimitExceeded(
                    kind="daily",
                    retry_after_seconds=retry_sec,
                    message="Daily Gemini/Gemma quota exhausted. Circuit breaker is open until Pacific midnight reset.",
                )
            remaining = max(0, self.rpd - used)
            if estimated_calls > remaining:
                retry_sec = seconds_until_pacific_reset(now_dt)
                raise RateLimitExceeded(
                    kind="daily",
                    retry_after_seconds=retry_sec,
                    message=(
                        f"Only {remaining} daily requests remaining (need ~{estimated_calls}). "
                        f"Try Light mode (DEV_LIGHT_MODE=1) or wait until Pacific midnight reset."
                    ),
                )

    def acquire(self, estimated_tokens: int) -> float:
        """Acquire concurrency slot and wait for RPM/TPM capacity up to max_wait_seconds.
        Returns the timestamp key used in the token window for later reconciliation.
        """
        acquired_sem = self._semaphore.acquire(timeout=self.max_wait_seconds if self.max_wait_seconds > 0 else 0.1)
        if not acquired_sem:
            raise RateLimitExceeded(
                kind="minute",
                retry_after_seconds=10,
                message="Max LLM concurrency wait exceeded. Try again shortly.",
            )

        try:
            deadline = self._clock() + self.max_wait_seconds
            while True:
                now_dt = self._now_fn()
                now_ts = self._clock()
                day_key = pacific_day_key(now_dt)
                wall_ts = now_dt.timestamp()

                wait_for = 0.0
                with self._lock:
                    used, breaker_until = self._get_daily_state(day_key)
                    if breaker_until is not None and wall_ts < breaker_until:
                        retry_sec = max(1, int(math.ceil(breaker_until - wall_ts)))
                        raise RateLimitExceeded(
                            kind="daily",
                            retry_after_seconds=retry_sec,
                            message="Daily Gemini/Gemma quota circuit breaker is open until Pacific midnight reset.",
                        )
                    if used >= self.rpd:
                        retry_sec = seconds_until_pacific_reset(now_dt)
                        raise RateLimitExceeded(
                            kind="daily",
                            retry_after_seconds=retry_sec,
                            message=f"Daily request limit ({self.rpd} RPD) reached. Resets at Pacific midnight.",
                        )

                    self._prune_windows(now_ts)
                    current_reqs = len(self._req_window)
                    current_toks = sum(t for _, t in self._tok_window)

                    req_ok = current_reqs < self.rpm
                    # Allow a single oversized call if the window is completely empty
                    tok_ok = (current_toks + estimated_tokens <= self.tpm) or (current_toks == 0)

                    if req_ok and tok_ok:
                        self._req_window.append(now_ts)
                        self._tok_window.append((now_ts, estimated_tokens))
                        self._save_daily_state(day_key, used + 1, breaker_until)
                        return now_ts

                    # Compute wait until oldest entry expires
                    waits: list[float] = []
                    if not req_ok and self._req_window:
                        waits.append((self._req_window[0] + 60.0) - now_ts)
                    if not tok_ok and self._tok_window:
                        waits.append((self._tok_window[0][0] + 60.0) - now_ts)
                    wait_for = max(0.05, min(waits) if waits else 1.0)

                remaining_wait = deadline - self._clock()
                if remaining_wait <= 0 or wait_for > remaining_wait:
                    retry_sec = max(1, int(math.ceil(wait_for)))
                    raise RateLimitExceeded(
                        kind="minute",
                        retry_after_seconds=retry_sec,
                        message=f"Per-minute rate limit capacity exceeded; retry in ~{retry_sec}s.",
                    )
                time.sleep(min(wait_for, remaining_wait, 1.0))
        except Exception:
            self._semaphore.release()
            raise

    def reconcile(self, token_ts: float, actual_prompt_tokens: int) -> None:
        if actual_prompt_tokens <= 0:
            return
        with self._lock:
            for idx, (ts, _) in enumerate(self._tok_window):
                if ts == token_ts:
                    self._tok_window[idx] = (ts, actual_prompt_tokens)
                    break

    def release(self) -> None:
        self._semaphore.release()

    def health(self) -> dict[str, Any]:
        now_dt = self._now_fn()
        day_key = pacific_day_key(now_dt)
        now_ts = self._clock()
        wall_ts = now_dt.timestamp()
        with self._lock:
            used, breaker_until = self._get_daily_state(day_key)
            self._prune_windows(now_ts)
            reqs_this_min = len(self._req_window)
            toks_this_min = sum(t for _, t in self._tok_window)
            breaker_open = breaker_until is not None and wall_ts < breaker_until
            return {
                "remaining_requests_today": max(0, self.rpd - used),
                "daily_limit": self.rpd,
                "remaining_requests_this_minute": max(0, self.rpm - reqs_this_min),
                "remaining_tokens_this_minute": max(0, self.tpm - toks_this_min),
                "breaker_state": "open" if breaker_open else "closed",
                "pacific_reset_time": next_pacific_midnight(now_dt).isoformat(),
            }


class IPRateLimiter:
    """In-memory per-IP run limiter for public deployments."""

    def __init__(
        self,
        max_per_hour: int = MAX_RUNS_PER_IP_HOUR,
        max_per_day: int = MAX_RUNS_PER_IP_DAY,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.max_per_hour = max_per_hour
        self.max_per_day = max_per_day
        self._clock = clock
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def check_and_record(self, client_ip: str) -> None:
        if self.max_per_hour <= 0 and self.max_per_day <= 0:
            return
        now = self._clock()
        hour_cutoff = now - 3600.0
        day_cutoff = now - 86400.0
        with self._lock:
            q = self._hits.setdefault(client_ip, deque())
            while q and q[0] <= day_cutoff:
                q.popleft()
            day_count = len(q)
            if self.max_per_day > 0 and day_count >= self.max_per_day:
                retry_after = max(1, int(math.ceil((q[0] + 86400.0) - now)))
                raise RateLimitExceeded(
                    kind="daily",
                    retry_after_seconds=retry_after,
                    message=f"Daily run limit per client ({self.max_per_day}/day) reached.",
                )
            hour_hits = [ts for ts in q if ts > hour_cutoff]
            if self.max_per_hour > 0 and len(hour_hits) >= self.max_per_hour:
                retry_after = max(1, int(math.ceil((hour_hits[0] + 3600.0) - now)))
                raise RateLimitExceeded(
                    kind="minute",
                    retry_after_seconds=retry_after,
                    message=f"Hourly run limit per client ({self.max_per_hour}/hour) reached.",
                )
            q.append(now)


def extract_client_ip(headers: Any, client_host: str | None = None) -> str:
    """Safely extract client IP from X-Forwarded-For or fallback to client_host."""
    xff = None
    if headers is not None:
        xff = headers.get("x-forwarded-for") or headers.get("X-Forwarded-For")
    if xff and isinstance(xff, str):
        first = xff.split(",")[0].strip()
        if first:
            return first
    return client_host or "unknown"
