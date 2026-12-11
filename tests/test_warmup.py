"""Nạp lại nến hôm nay khi runner khởi động giữa phiên (live/warmup.py) — sự cố 02/12/2026."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest

from core.bars import BarBuilder
from core.clock import SessionSchedule
from core.models import Bar, Tick
from live import warmup as W

SYM = "VN30F2612"
DAY = date(2026, 12, 2)


@pytest.fixture
def sched(session_cfg):
    return SessionSchedule.from_mapping(session_cfg)


def minute_bars(start: time, n: int, sym=SYM, day=DAY, px=1780.0):
    t0 = datetime.combine(day, start)
    return [Bar(sym, t0 + timedelta(minutes=i), px, px + 1, px - 1, px + 0.5, 10) for i in range(n)]


# --------------------------------------------------------------- lọc nến ----

def test_closed_session_bars_keeps_only_closed_continuous_bars_of_symbol_and_day(sched):
    bars = (minute_bars(time(8, 45), 1)                      # ATO — không phải phiên liên tục
            + minute_bars(time(9, 0), 5)
            + minute_bars(time(9, 0), 2, sym="VN30F2701")    # HĐ khác
            + minute_bars(time(9, 0), 1, day=date(2026, 12, 1)))
    now = datetime.combine(DAY, time(9, 4, 30))              # nến 09:04 chưa đóng
    out = W.closed_session_bars(bars, SYM, DAY, now, sched)
    assert [b.start.time() for b in out] == [time(9, 0), time(9, 1), time(9, 2), time(9, 3)]


def test_closed_session_bars_dedupes_and_sorts(sched):
    b = minute_bars(time(9, 0), 3)
    out = W.closed_session_bars([b[2], b[0], b[1], b[0]], SYM, DAY, datetime.combine(DAY, time(10, 0)), sched)
    assert [x.start.time() for x in out] == [time(9, 0), time(9, 1), time(9, 2)]


def test_lunch_bars_are_dropped(sched):
    bars = minute_bars(time(11, 29), 3)                      # 11:29 giữ; 11:30, 11:31 là nghỉ trưa
    out = W.closed_session_bars(bars, SYM, DAY, datetime.combine(DAY, time(13, 0)), sched)
    assert [b.start.time() for b in out] == [time(11, 29)]


# --------------------------------------------------------------- khoảng trống ----

def test_coverage_gaps_reports_runs_of_missing_minutes(sched):
    bars = minute_bars(time(9, 0), 20) + minute_bars(time(9, 25), 35)       # thiếu 09:20–09:24
    gaps = W.coverage_gaps(bars, datetime.combine(DAY, time(10, 0, 30)), sched, min_gap_minutes=3)
    assert gaps == [(datetime.combine(DAY, time(9, 20)), 5)]


def test_coverage_gaps_ignores_short_holes_and_counts_tail(sched):
    bars = minute_bars(time(9, 0), 10) + minute_bars(time(9, 11), 4)        # thiếu 1 phút 09:10; đuôi 09:15→
    gaps = W.coverage_gaps(bars, datetime.combine(DAY, time(9, 30, 10)), sched, min_gap_minutes=3)
    assert gaps == [(datetime.combine(DAY, time(9, 15)), 15)]


def test_coverage_spans_lunch_without_counting_it(sched):
    bars = minute_bars(time(9, 0), 150) + minute_bars(time(13, 0), 10)
    assert W.coverage_gaps(bars, datetime.combine(DAY, time(13, 10, 5)), sched) == []


def test_no_bars_is_one_big_gap(sched):
    assert W.coverage_gaps([], datetime.combine(DAY, time(9, 10)), sched) == [(datetime.combine(DAY, time(9, 0)), 10)]


# --------------------------------------------------------------- nguồn ----

def test_recorder_bars_from_ticks_of_symbol(monkeypatch, tmp_path):
    t0 = datetime.combine(DAY, time(9, 0, 5))
    ticks = [Tick(SYM, t0, last=1780.0, last_qty=2), Tick(SYM, t0 + timedelta(seconds=30), last=1781.0, last_qty=1),
             Tick("VN30F2701", t0, last=1776.0, last_qty=1), Tick(SYM, t0 + timedelta(minutes=1), bid=1779.9, ask=1780.1)]
    (tmp_path / DAY.isoformat()).mkdir()
    monkeypatch.setattr(W, "load_ticks", lambda d: ticks)
    bars = W.recorder_bars(tmp_path, DAY, SYM)
    assert len(bars) == 1 and (bars[0].open, bars[0].close, bars[0].volume) == (1780.0, 1781.0, 3)


def test_recorder_bars_missing_day_is_empty(tmp_path):
    assert W.recorder_bars(tmp_path, DAY, SYM) == []


def test_trade_rows_to_bars():
    t0 = datetime.combine(DAY, time(9, 0, 1))
    rows = [{"ts": t0, "matchPrice": 1780.0, "matchQtty": 3}, {"ts": t0 + timedelta(seconds=40), "matchPrice": 1782.0,
                                                              "matchQtty": 1},
            {"ts": t0 + timedelta(minutes=1), "matchPrice": 1781.0, "matchQtty": 2}]
    bars = W.trade_rows_to_bars(rows, SYM)
    assert [(b.start.time(), b.open, b.high, b.close, b.volume) for b in bars] == \
        [(time(9, 0), 1780.0, 1782.0, 1782.0, 4), (time(9, 1), 1781.0, 1781.0, 1781.0, 2)]


def test_choose_prefers_first_complete_source_and_skips_failures(sched):
    now = datetime.combine(DAY, time(9, 30, 5))
    full, holey = minute_bars(time(9, 0), 30), minute_bars(time(9, 0), 10)
    calls = []

    def boom():
        calls.append("boom")
        raise OSError("down")
    bars, src, gaps, errors = W.choose_bars([("recorder", lambda: holey), ("dnse", boom), ("x", lambda: full)], now,
                                            sched)
    assert src == "x" and len(bars) == 30 and gaps == [] and errors == ["dnse: OSError: down"]


def test_choose_falls_back_to_best_coverage(sched):
    now = datetime.combine(DAY, time(9, 30, 5))
    a, b = minute_bars(time(9, 0), 10), minute_bars(time(9, 0), 20)
    bars, src, gaps, _ = W.choose_bars([("a", lambda: a), ("b", lambda: b)], now, sched)
    assert src == "b" and gaps == [(datetime.combine(DAY, time(9, 20)), 10)]


# --------------------------------------------------------------- BarBuilder ----

def test_bar_builder_mark_closed_drops_ticks_of_replayed_minutes():
    bb = BarBuilder()
    bb.mark_closed(SYM, datetime.combine(DAY, time(10, 6)))
    assert bb.on_tick(Tick(SYM, datetime.combine(DAY, time(10, 5, 30)), last=1780.0, last_qty=1)) == []
    assert bb.late_ticks == 1
    bb.on_tick(Tick(SYM, datetime.combine(DAY, time(10, 6, 2)), last=1781.0, last_qty=1))
    assert [b.start.time() for b in bb.on_time(datetime.combine(DAY, time(10, 7, 1)))] == [time(10, 6)]
