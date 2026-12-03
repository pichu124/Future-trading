"""Dự báo biên độ ngày (backtest/range_forecast.py) — P3, luật chốt trước 03/12/2026 (research/log.md)."""
from __future__ import annotations

import math
import random
from datetime import date, datetime, time

import pytest

from backtest import range_forecast as F
from core import contracts
from core.clock import SessionSchedule
from core.models import Bar


@pytest.fixture
def schedule(session_cfg):
    return SessionSchedule.from_mapping(session_cfg)


def trading_days(cal, n, start=date(2026, 5, 4)):
    out, d = [], cal.next_trading_day(start, inclusive=True)
    while len(out) < n:
        out.append(d)
        d = cal.next_trading_day(d)
    return out


def day_bars(cal, d, rng_pts, base=1300.0, sym=None):
    sym = sym or contracts.trading_contract(d, cal, 1)
    mk = lambda hh, mm, o, h, low, c: Bar(sym, datetime.combine(d, time(hh, mm)), o, h, low, c, 10)   # noqa: E731
    return [mk(9, 0, base, base, base, base),
            mk(10, 0, base, base + rng_pts / 2, base - rng_pts / 2, base),
            mk(14, 45, base, base, base, base)]


# --------------------------------------------------------------- biên độ ngày ----

def test_daily_ranges_use_trading_contract_and_session_window(cal, schedule):
    d = trading_days(cal, 1)[0]
    bars = day_bars(cal, d, 20.0)
    bars.append(Bar(contracts.trading_contract(d, cal, 1), datetime.combine(d, time(8, 45)), 1300, 1400, 1200, 1300))
    bars += day_bars(cal, d, 80.0, sym="VN30F2709")                                     # HĐ khác bị bỏ
    assert F.daily_ranges(bars, schedule, cal) == [(d, 20.0)]


def test_daily_ranges_skip_incomplete_day(cal, schedule):
    d = trading_days(cal, 1)[0]
    bars = day_bars(cal, d, 20.0)[:2]                                                   # không có nến từ ATC
    assert F.daily_ranges(bars, schedule, cal) == []


# --------------------------------------------------------------- dự báo ----

def test_adr_and_ewma():
    h = [10.0] * 9 + [20.0]
    assert F.adr(h, 10) == pytest.approx(11.0)
    assert F.adr(h[:5], 10) is None
    a = 2 / 11
    e = 10.0
    for x in h[1:]:
        e = a * x + (1 - a) * e
    assert F.ewma(h, 10) == pytest.approx(e)


def test_har_recovers_a_persistent_process_and_needs_min_train():
    rng = random.Random(3)
    r, xs = 30.0, []
    for _ in range(600):
        r = max(5.0, 6.0 + 0.8 * r + rng.gauss(0, 3.0))
        xs.append(r)
    assert F.har(xs[:70], min_train=60) is None                                         # 70 − 22 < 60 cặp
    coef = F.har_coef(xs, min_train=60)
    assert sum(coef[1:]) == pytest.approx(0.8, abs=0.1)                                 # tổng hệ số ≈ độ bền


def test_har_forecast_never_uses_the_target_day():
    rng = random.Random(1)
    xs = [30 + rng.gauss(0, 5) for _ in range(200)]
    f1 = F.har(xs[:150], min_train=60)
    xs2 = xs[:150] + [999.0] + xs[151:]
    assert F.har(xs2[:150], min_train=60) == pytest.approx(f1)


def test_qlike():
    assert F.qlike(20.0, 20.0) == pytest.approx(0.0)
    assert F.qlike(20.0, 10.0) > 0 and F.qlike(20.0, 40.0) > 0


# --------------------------------------------------------------- kiểm định ----

def test_dm_test_clear_winner_and_tie():
    rng = random.Random(5)
    a = [1.0 + rng.random() * 0.1 for _ in range(200)]
    b = [x - 0.2 for x in a]
    assert F.dm_pvalue(a, b, lag=5) < 0.001                                             # b tốt hơn rõ
    assert F.dm_pvalue(a, a, lag=5) == pytest.approx(1.0)                               # không khác gì ⇒ không bác bỏ


def _series(kind, n, seed=11):
    rng = random.Random(seed)
    r, out = 30.0, []
    for _ in range(n):
        if kind == "persistent":
            r = max(5.0, 4.0 + 0.87 * r + rng.gauss(0, 4.0))
        else:
            r = max(5.0, 30.0 + rng.gauss(0, 6.0))
        out.append(r)
    return out


def test_evaluate_persistent_series_har_beats_adr10():
    xs = _series("persistent", 600)
    rep = F.evaluate(list(zip(range(len(xs)), xs)))
    assert rep["n"] >= 100 and rep["verdict"] == F.HAR_BETTER


def test_iid_series_har_wins_by_a_longer_mean_not_by_persistence():
    # Chuỗi iid: HAR (OLS cửa sổ mở rộng) ≈ trung bình dài hạn, ổn hơn TB 10 phiên ⇒ vẫn thắng ADR10. Đặc tính thật cần
    # nhớ khi đọc kết quả: "HAR thắng" chưa chắc là nhờ độ bền biên độ — xem hệ số R(t)/TB5/TB22 in kèm.
    xs = _series("iid", 600)
    rep = F.evaluate(list(zip(range(len(xs)), xs)))
    assert rep["qlike"]["har"] < rep["qlike"]["adr10"]
    assert abs(sum(rep["har_coef"][1:])) < 0.3                                          # gần như không có độ bền


def test_decide_rule():
    assert F.decide(99, 0.01, 0.02, 0.001) == F.NOT_ENOUGH
    assert F.decide(100, 0.01, 0.02, 0.001) == F.HAR_BETTER
    assert F.decide(100, 0.01, 0.02, 0.05) == F.KEEP_ADR                                # p chưa đủ nhỏ
    assert F.decide(100, 0.02, 0.02, 0.001) == F.KEEP_ADR                               # không tốt hơn


def test_evaluate_too_few_days_is_not_enough():
    xs = _series("persistent", 150)
    rep = F.evaluate(list(zip(range(len(xs)), xs)))
    assert rep["verdict"] == F.NOT_ENOUGH and rep["n"] < 100


def test_class_probabilities_sum_to_one_and_brier_reported():
    xs = _series("persistent", 400)
    rep = F.evaluate(list(zip(range(len(xs)), xs)))
    for row in rep["rows"][-5:]:
        if row["class_probs"] is not None:
            assert sum(row["class_probs"].values()) == pytest.approx(1.0)
    assert set(rep["class_brier"]) == {"har", "climatology"}


def test_tercile_table_reports_cost_share():
    xs = _series("persistent", 400)
    rep = F.evaluate(list(zip(range(len(xs)), xs)), cost_points=0.87)
    t = rep["terciles"]
    assert len(t) == 3 and t[0]["mean_range"] < t[2]["mean_range"]
    assert t[0]["cost_pct"] == pytest.approx(0.87 / t[0]["mean_range"] * 100)


# --------------------------------------------------------------- CLI ----

def test_cli_runs_on_bar_store(tmp_path, cal, schedule, monkeypatch, capsys):
    import pandas as pd
    rng = random.Random(2)
    r = 30.0
    store = tmp_path / "ohlc1m"
    for d in trading_days(cal, 140):
        r = max(8.0, 4.0 + 0.87 * r + rng.gauss(0, 4.0))
        bars = day_bars(cal, d, r)
        sym = bars[0].symbol
        (store / sym).mkdir(parents=True, exist_ok=True)
        pd.DataFrame([{"symbol": b.symbol, "start": b.start, "open": b.open, "high": b.high, "low": b.low,
                       "close": b.close, "volume": b.volume, "interval_s": 60, "volume_reliable": True}
                      for b in bars]).to_parquet(store / sym / f"{d.isoformat()}.parquet")
    monkeypatch.setattr(F, "_calendar_and_schedule", lambda settings: (cal, schedule))
    assert F.main(["--bars", str(store)]) == 0
    out = capsys.readouterr().out
    assert "ADR10" in out and "HAR" in out and "KẾT LUẬN" in out
