"""Phát hiện tiến trình bị treo (monitoring/stall.py) + tích hợp vào record_session."""
from __future__ import annotations

import asyncio
from datetime import datetime, time, timedelta

import pytest

from monitoring.stall import StallDetector, stall_message


class Clocks:
    def __init__(self):
        self.mono, self.wall = 1000.0, 1_700_000_000.0

    def advance(self, mono, wall=None):
        self.mono += mono
        self.wall += mono if wall is None else wall


def make(threshold=30.0, expected=1.0):
    c = Clocks()
    return c, StallDetector(threshold, expected_s=expected, mono=lambda: c.mono, wall=lambda: c.wall)


def test_normal_ticks_are_not_stalls():
    c, d = make()
    for _ in range(100):
        c.advance(1.0)
        assert d.tick() is None


def test_long_gap_is_reported_once_with_its_length():
    c, d = make()
    c.advance(1.0)
    d.tick()
    c.advance(4203.0)                                   # 10:05 → 11:15 như 01/12/2026
    assert d.tick() == pytest.approx(4203.0)
    c.advance(1.0)
    assert d.tick() is None                             # vòng sau trở lại bình thường


def test_gap_just_below_threshold_is_ignored():
    c, d = make(threshold=30.0, expected=1.0)
    c.advance(30.9)                                     # trễ 29,9 s so với kỳ vọng
    assert d.tick() is None
    c.advance(31.5)
    assert d.tick() == pytest.approx(31.5)


def test_sleep_seen_only_by_wall_clock_is_still_caught():
    # máy ngủ: đồng hồ đơn điệu có thể không chạy, đồng hồ hệ thống thì nhảy
    c, d = make()
    c.advance(1.0, wall=3600.0)
    assert d.tick() == pytest.approx(3600.0)


def test_wall_clock_going_backwards_is_not_a_stall():
    c, d = make()
    c.advance(1.0, wall=-120.0)                         # đồng bộ NTP lùi giờ
    assert d.tick() is None


def test_first_tick_after_construction_measures_from_construction():
    c, d = make()
    c.advance(45.0)
    assert d.tick() == pytest.approx(45.0)


def test_threshold_must_be_positive():
    with pytest.raises(ValueError):
        StallDetector(0)


def test_message_names_minutes_window_and_likely_causes():
    msg = stall_message(4203.0, resumed_at=datetime(2026, 12, 1, 11, 15, 53), what="Recorder")
    assert "Recorder" in msg and "70 phút" in msg and "10:05:50→11:15:53" in msg
    assert "ngủ" in msg and "QuickEdit" in msg


def test_message_under_a_minute_uses_seconds():
    assert "45 giây" in stall_message(45.0, resumed_at=datetime(2026, 12, 1, 11, 0, 0), what="Recorder")


# --------------------------------------------------------------- record_session ----

def test_record_session_reports_stall_through_callback(tmp_path, cal, session_cfg):
    from core.clock import FakeClock, MarketClock, SessionSchedule
    from tests.test_recorder import FakeFeed, T0, make as make_rec, tk
    from scripts.record_today import record_session
    clock = FakeClock(T0)
    mclock = MarketClock(SessionSchedule.from_mapping(session_cfg), cal, clock)
    rec = make_rec(tmp_path, clock, flush_seconds=60)
    feed = FakeFeed(clock, [(T0 + timedelta(seconds=i), tk(i)) for i in range(3)])
    c, det = make()
    sent: list[str] = []
    polls = {"n": 0}

    async def go():
        async def fake_sleep(s):
            polls["n"] += 1
            if polls["n"] == 2:
                c.advance(600.0)                         # vòng thứ hai: treo 10 phút
                clock.set(clock.now() + timedelta(seconds=600))
            elif polls["n"] >= 4:
                clock.set(clock.now().replace(hour=15, minute=0))
            else:
                c.advance(1.0)
            await asyncio.sleep(0)
        return await record_session(feed, rec, mclock, stop_at=time(15, 0), poll=fake_sleep,
                                    stall=det, on_stall=sent.append)
    assert asyncio.run(go()) == 0
    assert len(sent) == 1 and "10 phút" in sent[0]


def test_record_session_without_detector_behaves_as_before(tmp_path, cal, session_cfg):
    from core.clock import FakeClock, MarketClock, SessionSchedule
    from tests.test_recorder import FakeFeed, T0, make as make_rec, tk
    from scripts.record_today import record_session
    clock = FakeClock(T0)
    mclock = MarketClock(SessionSchedule.from_mapping(session_cfg), cal, clock)
    rec = make_rec(tmp_path, clock, flush_seconds=60)

    async def go():
        async def fake_sleep(s):
            clock.set(clock.now().replace(hour=15, minute=0))
            await asyncio.sleep(0)
        return await record_session(FakeFeed(clock, [(T0, tk(0))]), rec, mclock, stop_at=time(15, 0), poll=fake_sleep)
    assert asyncio.run(go()) == 0


def test_repo_setting_stall_alert_seconds():
    from core.settings import load_settings
    v = load_settings().get("monitoring.stall_alert_seconds")
    assert v == 30 and v < load_settings().get("risk.flatten_on_feed_silence_seconds") + 1


def test_reset_starts_measuring_from_now():
    c, d = make()
    c.advance(900.0)                                    # vd chờ OTP lúc khởi động
    d.reset()
    c.advance(1.0)
    assert d.tick() is None


def test_message_icon_can_be_overridden():
    assert stall_message(120.0, datetime(2026, 12, 1, 11, 0), "Bot", icon="🚨").startswith("🚨 Bot bị TREO 2 phút")
