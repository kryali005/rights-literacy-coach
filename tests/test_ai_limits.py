"""AI explanations: rate limits, kill switch and safe fallbacks (no real API calls)."""
import sys
import types

import pytest

from rights_coach.checker import SongReport
from rights_coach.coach import ai_enabled, explain
from rights_coach.config import load_settings
from rights_coach.limits import SESSION_KEY, AiLimiter


def _report(title="Paper Boats"):
    return SongReport(title=title, writers=["Sam Rivera"], year=2021, status="not_found", reason="none found")


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def test_per_visitor_limit():
    lim = AiLimiter(per_session=2, per_hour=100, per_day=100)
    s = {}
    assert lim.try_acquire(s) is None and lim.try_acquire(s) is None
    assert lim.try_acquire(s) == "per-visitor limit reached"
    assert s[SESSION_KEY] == 2
    assert lim.try_acquire({}) is None  # a different visitor still gets one


def test_hourly_and_daily_limits_reset_with_time():
    clock = Clock()
    lim = AiLimiter(per_session=100, per_hour=2, per_day=3, clock=clock)
    assert lim.try_acquire({}) is None and lim.try_acquire({}) is None
    assert lim.try_acquire({}) == "hourly limit reached"
    clock.t += 3600
    assert lim.try_acquire({}) is None
    assert lim.try_acquire({}) == "daily limit reached"
    clock.t += 86400
    assert lim.try_acquire({}) is None
    assert lim.used_today() == 1


def test_config_has_ai_limits():
    ai = load_settings().ai
    assert ai.per_session >= 1 and ai.per_hour >= ai.per_session and ai.per_day >= ai.per_hour
    assert ai.max_songs >= 1 and ai.timeout_seconds > 0


def test_off_without_key_or_with_kill_switch(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert not ai_enabled()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-real-key")
    assert ai_enabled()
    monkeypatch.setenv("AI_EXPLANATIONS", "off")
    assert not ai_enabled()
    assert explain([_report()], load_settings())["mode"] == "template"


class _Fake:
    """Stands in for the anthropic package so no network call is made."""

    def __init__(self, reply='{"summary": "x", "songs": []}', stop="end_turn", error=None):
        self.calls = 0
        fake = self

        class RateLimitError(Exception):
            pass

        class APIStatusError(Exception):
            status_code = 400

        class APIConnectionError(Exception):
            pass

        class Messages:
            def create(self, **kw):
                fake.calls += 1
                fake.kwargs = kw
                if error:
                    raise getattr(mod, error)()
                block = types.SimpleNamespace(type="text", text=reply)
                return types.SimpleNamespace(content=[block], stop_reason=stop)

        class Anthropic:
            def __init__(self, **kw):
                fake.client_kwargs = kw
                self.messages = Messages()

        mod = types.ModuleType("anthropic")
        mod.Anthropic, mod.RateLimitError = Anthropic, RateLimitError
        mod.APIStatusError, mod.APIConnectionError = APIStatusError, APIConnectionError
        self.module = mod


@pytest.fixture
def fake_api(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-real-key")
    monkeypatch.delenv("AI_EXPLANATIONS", raising=False)

    def install(**kw):
        f = _Fake(**kw)
        monkeypatch.setitem(sys.modules, "anthropic", f.module)
        return f
    return install


def test_limit_reached_uses_template_without_calling_api(fake_api):
    f = fake_api()
    lim = AiLimiter(per_session=1, per_hour=10, per_day=10)
    s = {}
    first = explain([_report()], load_settings(), session=s, limiter=lim)
    second = explain([_report("Other")], load_settings(), session=s, limiter=lim)
    assert f.calls == 1
    assert first["mode"] == "ai"
    assert second["mode"] == "template" and second["fallback_reason"] == "per-visitor limit reached"
    assert f.client_kwargs["timeout"] == load_settings().ai.timeout_seconds
    assert f.kwargs["output_config"] == {"effort": load_settings().ai.effort}


def test_too_many_songs_uses_template(fake_api):
    f = fake_api()
    n = load_settings().ai.max_songs + 1
    out = explain([_report(f"Song {i}") for i in range(n)], load_settings(), limiter=AiLimiter(9, 9, 9))
    assert f.calls == 0 and out["mode"] == "template"


@pytest.mark.parametrize("error,why", [("RateLimitError", "Anthropic rate limit"),
                                       ("APIStatusError", "Anthropic error 400"),
                                       ("APIConnectionError", "could not reach Anthropic")])
def test_api_errors_fall_back(fake_api, error, why):
    fake_api(error=error)
    out = explain([_report()], load_settings(), limiter=AiLimiter(9, 9, 9))
    assert out["mode"] == "template" and out["fallback_reason"] == why


def test_cut_off_answer_falls_back(fake_api):
    fake_api(stop="max_tokens")
    out = explain([_report()], load_settings(), limiter=AiLimiter(9, 9, 9))
    assert out["mode"] == "template" and "stopped early" in out["fallback_reason"]
