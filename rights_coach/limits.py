"""Rate limits for AI explanations, so a busy day or a misuse can't run up the Anthropic bill.

Three limits, all set in config.yaml under `ai:`:
- per visitor: how many AI explanations one browser session gets,
- per hour and per day: how many the whole app makes for everyone together.

When a limit is reached the app shows the standard (template) text instead, so nobody is blocked.
Counts live in memory and reset when the app restarts. The monthly spend limit in the Anthropic
Console is the hard cap behind these.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import MutableMapping

SESSION_KEY = "ai_explanations_used"
HOUR = 3600
DAY = 86400


class AiLimiter:
    def __init__(self, per_session: int, per_hour: int, per_day: int, clock=time.time):
        self.per_session, self.per_hour, self.per_day = per_session, per_hour, per_day
        self._clock = clock
        self._calls: deque[float] = deque()
        self._lock = threading.Lock()

    def _drop_old(self, now: float) -> None:
        while self._calls and now - self._calls[0] >= DAY:
            self._calls.popleft()

    def try_acquire(self, session: MutableMapping | None = None) -> str | None:
        """Count one AI call and return None if allowed; else return why it was refused."""
        used = int(session.get(SESSION_KEY, 0)) if session is not None else 0
        if used >= self.per_session:
            return "per-visitor limit reached"
        with self._lock:
            now = self._clock()
            self._drop_old(now)
            if len(self._calls) >= self.per_day:
                return "daily limit reached"
            if sum(1 for t in self._calls if now - t < HOUR) >= self.per_hour:
                return "hourly limit reached"
            self._calls.append(now)
        if session is not None:
            session[SESSION_KEY] = used + 1
        return None

    def used_today(self) -> int:
        with self._lock:
            self._drop_old(self._clock())
            return len(self._calls)


_shared: AiLimiter | None = None
_shared_lock = threading.Lock()


def shared_limiter(per_session: int, per_hour: int, per_day: int) -> AiLimiter:
    """One limiter for the whole running app (all visitors share the hourly and daily counts)."""
    global _shared
    with _shared_lock:
        if _shared is None or (_shared.per_session, _shared.per_hour, _shared.per_day) != (
                per_session, per_hour, per_day):
            _shared = AiLimiter(per_session, per_hour, per_day)
        return _shared
