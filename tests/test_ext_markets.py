"""Đặc tả công cụ + đồng hồ phiên + thu quan sát cho thị trường ngoài VN30F (backtest/ext_markets.py) — chỉ nghiên cứu."""
from __future__ import annotations

import math
import random
from datetime import date, datetime, time, timedelta, timezone

import pytest

from backtest import ext_markets as X
from core.models import Bar

UTC = timezone.utc
BTC, XAU = X.SPECS["BTCUSDT"], X.SPECS["XAUUSD"]


def _bar(sym, start, o, h, low, c, v=0):
    return Bar(sym, start, o, h, low, c, v)


# ----------------------------------------------------------------- đồng hồ phiên ----

def test_btc_session_clock_is_utc():
    assert X.session_clock(datetime(2021, 3, 1, 23, 59, tzinfo=UTC), BTC) == datetime(2021, 3, 1, 23, 59)


def test_gold_session_opens_18_et_as_01_next_day_winter_and_summer():
    # 18:00 EST = 23:00 UTC (mùa đông); 18:00 EDT = 22:00 UTC (mùa hè) ⇒ cùng là 01:00 của ngày phiên kế tiếp
    assert X.session_clock(datetime(2020, 1, 6, 23, 0, tzinfo=UTC), XAU) == datetime(2020, 1, 7, 1, 0)
    assert X.session_clock(datetime(2020, 7, 6, 22, 0, tzinfo=UTC), XAU) == datetime(2020, 7, 7, 1, 0)
    # 16:59 EDT = phút cuối phiên ⇒ 23:59 của chính ngày đó
    assert X.session_clock(datetime(2020, 7, 6, 20, 59, tzinfo=UTC), XAU) == datetime(2020, 7, 6, 23, 59)


def test_gold_sunday_evening_belongs_to_monday_session():
    assert X.session_clock(datetime(2020, 1, 5, 23, 0, tzinfo=UTC), XAU).date() == date(2020, 1, 6)


def test_session_clock_rejects_naive_timestamps():
    with pytest.raises(ValueError):
        X.session_clock(datetime(2020, 1, 6, 23, 0), XAU)


# --------------------------------------------------------------------- nến log ----

def test_research_bars_are_log_bps_on_session_clock():
    b = _bar("XAUUSD", datetime(2020, 1, 6, 23, 0, tzinfo=UTC), 1500.0, 1515.0, 1490.0, 1510.0)
    r = X.to_research_bars([b], XAU)[0]
    assert r.start == datetime(2020, 1, 7, 1, 0) and r.symbol == "XAUUSD"
    assert r.open == pytest.approx(1e4 * math.log(1500.0)) and r.high == pytest.approx(1e4 * math.log(1515.0))
    assert r.close - r.open == pytest.approx(1e4 * math.log(1510.0 / 1500.0))      # chênh lệch = lợi suất log (bps)


def test_research_bars_keep_volume_and_reliability():
    b = Bar("BTCUSDT", datetime(2021, 3, 1, tzinfo=UTC), 1, 2, 1, 2, 123, 60, True)
    r = X.to_research_bars([b], BTC)[0]
    assert (r.volume, r.volume_reliable, r.interval_s) == (123, True, 60)


# --------------------------------------------------------------------- chi phí ----

def test_btc_cost_is_32_bps_regardless_of_price():
    assert X.round_trip_cost_bps(BTC, price=3_000.0) == pytest.approx(32.0)
    assert X.round_trip_cost_bps(BTC, price=90_000.0, spread=0.01) == pytest.approx(32.0, abs=0.01)


def test_gold_cost_in_bps_depends_on_price_and_spread():
    # (2×1,35 phí + 2×0,10 trượt + 0,30 spread) / 2000 × 1e4 = 16 bps
    assert X.round_trip_cost_bps(XAU, price=2000.0, spread=0.30) == pytest.approx(16.0)
    assert X.round_trip_cost_bps(XAU, price=1000.0, spread=0.30) == pytest.approx(32.0)


def test_cost_rejects_nonpositive_price():
    with pytest.raises(ValueError):
        X.round_trip_cost_bps(XAU, price=0.0)


def test_specs_match_preregistration():
    assert BTC.long_only and not XAU.long_only
    assert (BTC.fee_pct_side, BTC.tax_pct_sell, BTC.slip_pct_side) == (0.10, 0.10, 0.01)
    assert (XAU.fee_abs_side, XAU.slip_abs_side) == (1.35, 0.10)


# ------------------------------------------------------------------ thu quan sát ----

def _day_bars(sym, day: date, n: int, start_px: float = 100.0, step: float = 1.0):
    t0 = datetime.combine(day, time(9, 0))
    out, px = [], start_px
    for i in range(n):
        out.append(_bar(sym, t0 + timedelta(minutes=i), px, px + step, px, px + step))
        px += step
    return out


def test_collect_passes_bars_today_and_previous_days_history():
    seen = []

    def fn(bars_today, history):
        seen.append((bars_today[-1].start, len(bars_today), len(history)))
        return 1.0
    fn.history_days = 1
    bars = _day_bars("S", date(2021, 1, 4), 3) + _day_bars("S", date(2021, 1, 5), 3)
    obs, info = X.collect_ext(fn, bars, horizon=1)
    assert [s[1:] for s in seen] == [(1, 0), (2, 0), (3, 0), (1, 3), (2, 3), (3, 3)]
    assert info["days"] == 2 and info["n_bars"] == 6
    # vào nến kế tiếp (mở), ra đóng nến i+horizon: mỗi ngày 3 nến ⇒ 2 quan sát/ngày, lợi suất = 2 bước
    assert len(obs) == 4 and all(o.fwd == pytest.approx(1.0) for o in obs)


def test_collect_history_is_capped_at_history_days():
    lens = []

    def fn(bars_today, history):
        lens.append(len(history))
        return 0.0
    fn.history_days = 1
    bars = sum((_day_bars("S", date(2021, 1, d), 2) for d in (4, 5, 6)), [])
    X.collect_ext(fn, bars, horizon=1)
    assert max(lens) == 2                                     # chỉ 1 ngày trước (2 nến), không cộng dồn


def test_collect_entry_window_and_date_from():
    bars = _day_bars("S", date(2021, 1, 4), 10) + _day_bars("S", date(2021, 1, 5), 10)
    obs, _ = X.collect_ext(lambda bt, h: 1.0, bars, horizon=2, entry_from=time(9, 3), entry_until=time(9, 6),
                           date_from=date(2021, 1, 5))
    assert {o.day for o in obs} == {date(2021, 1, 5)}
    assert [o.ts.time() for o in obs] == [time(9, 2), time(9, 3), time(9, 4)]   # nến VÀO mở 09:03–09:05


def test_collect_rejects_unsorted_bars():
    bars = _day_bars("S", date(2021, 1, 4), 3)
    with pytest.raises(ValueError):
        X.collect_ext(lambda bt, h: 1.0, list(reversed(bars)), horizon=1)


def test_placebo_on_random_walk_is_not_a_signal():
    from backtest.signal_study import placebo_signal, study, CHUA_DU, KHONG
    rng = random.Random(7)
    bars, px = [], 1e4 * math.log(30_000.0)
    for d in range(60):
        t0 = datetime(2021, 1, 1) + timedelta(days=d)
        for m in range(0, 1440, 5):
            o = px
            px += rng.gauss(0, 8.0)
            bars.append(_bar("BTCUSDT", t0 + timedelta(minutes=m), o, max(o, px), min(o, px), px))
    obs, _ = X.collect_ext(placebo_signal, bars, horizon=6)
    r = study(obs, expected_sign=1, n_trials=13, cost_points=32.0, threshold=0.5)
    assert r["verdict"] in (KHONG, CHUA_DU)


def test_bars_today_view_behaves_like_a_prefix_list():
    seen = {}

    def fn(bars_today, history):
        if len(bars_today) == 3:
            seen.update(last=bars_today[-1].start, first=bars_today[0].start, tail=[b.start for b in bars_today[-2:]],
                        n=len(list(bars_today)))
            with pytest.raises(IndexError):
                bars_today[3]
        return 0.0
    bars = _day_bars("S", date(2021, 1, 4), 5)
    X.collect_ext(fn, bars, horizon=1)
    assert seen == {"last": bars[2].start, "first": bars[0].start, "tail": [bars[1].start, bars[2].start], "n": 3}


def test_observations_spanning_a_data_gap_are_dropped():
    # 09:00–09:04 rồi mất 3 phút, tiếp 09:08–09:11: kỳ 2 nến không được bắc qua chỗ thiếu
    day = date(2021, 1, 4)
    full = _day_bars("S", day, 12)
    bars = full[:5] + full[8:]
    obs, info = X.collect_ext(lambda bt, h: 1.0, bars, horizon=2)
    assert [o.ts.time() for o in obs] == [time(9, 0), time(9, 1), time(9, 2), time(9, 8), time(9, 9)]
    assert info["gap_dropped"] == 2                           # tín hiệu 09:03, 09:04 bắc qua chỗ thiếu
