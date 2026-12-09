"""Lần thử #14 — dòng tiền khối ngoại VN30 → phiên sau (`backtest/foreign_flow.py`), quy tắc research/log.md 09/12/2026."""
from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from backtest import foreign_flow as FF


def _days(n, start="2020-01-01"):
    return [d.date() for d in pd.bdate_range(start, periods=n)]


def _price(days, closes):
    return pd.DataFrame({"date": days, "close": closes})


def _flow(days, nets):
    return pd.DataFrame({"date": days, "net_value": nets})


def test_signal_needs_all_five_sessions():
    days = _days(8)
    flow = _flow([d for i, d in enumerate(days) if i != 2], [1.0] * 7)
    s = FF.signals(days, flow)
    assert s[days[3]] != s[days[3]]                      # NaN: thiếu phiên 2 trong cửa sổ t−4..t
    assert s[days[6]] != s[days[6]]
    assert s[days[7]] == 5.0                            # phiên 3..7 đủ


def test_signal_sums_window():
    days = _days(6)
    s = FF.signals(days, _flow(days, [1, 2, 3, 4, -20, 5]))
    assert s[days[4]] == -10 and s[days[5]] == -6


def test_position_applies_to_close_t1_to_close_t2_no_lookahead():
    days = _days(10)
    closes = [100.0] * 10
    closes[6] = 110.0                                   # chỉ khoảng 5 → 6 có lợi suất
    tab = FF.intervals(days, _price(days, closes), _flow(days, [1.0] * 10), end=days[-1])
    r = tab.set_index("t")
    # S_t có từ t = ngày 4; khoảng của t=4 là C5 → C6 ⇒ ăn lợi suất
    assert r.loc[days[4], "pos"] == 1
    assert r.loc[days[4], "gross_bp"] == pytest.approx(math.log(1.1) * 1e4)
    assert r.loc[days[5], "gross_bp"] == pytest.approx(math.log(100 / 110) * 1e4)
    assert days[8] not in r.index and days[9] not in r.index   # thiếu C_{t+2}


def test_costs_on_entry_and_flip():
    days = _days(12)
    nets = [1, 1, 1, 1, 1, 1, -10, -10, -10, -10, -10, -10]
    tab = FF.intervals(days, _price(days, [100.0] * 12), _flow(days, nets), end=days[-1])
    act = tab[tab["pos"] != 0].reset_index(drop=True)
    assert act.loc[0, "cost_bp"] == pytest.approx(FF.ONE_WAY_BP)            # vào từ đứng ngoài
    assert act.loc[1, "cost_bp"] == 0
    flip = act[act["pos"].diff() != 0].iloc[1]
    assert flip["cost_bp"] == pytest.approx(2 * FF.ONE_WAY_BP)              # đảo chiều = 2 chiều


def test_exit_cost_charged_to_last_active_interval():
    days = _days(12)
    nets = [1.0] * 7 + [float("nan")] + [1.0] * 4          # phiên 7 thiếu ⇒ S_7..S_11 NaN ⇒ đứng ngoài từ t=7
    flow = _flow([d for d, v in zip(days, nets) if v == v], [v for v in nets if v == v])
    tab = FF.intervals(days, _price(days, [100.0] * 12), flow, end=days[-1])
    act = tab[tab["pos"] != 0]
    assert act["cost_bp"].iloc[-1] == pytest.approx(FF.ONE_WAY_BP)           # phí đóng vị thế dồn vào khoảng cuối có vị thế
    assert act["cost_bp"].sum() == pytest.approx(2 * FF.ONE_WAY_BP)


def test_bad_price_interval_flat_and_listed():
    days = _days(12)
    closes = [100.0] * 12
    closes[7] = 10.0                                     # lỗi thập phân
    tab = FF.intervals(days, _price(days, closes), _flow(days, [1.0] * 12), end=days[-1])
    bad = tab[tab["bad_price"]]
    assert set(bad["t1"]) == {days[6], days[7]}
    assert (bad["pos"] == 0).all()


def test_end_cut_on_t2():
    days = _days(12)
    tab = FF.intervals(days, _price(days, [100.0] * 12), _flow(days, [1.0] * 12), end=days[8])
    assert tab["t2"].max() == days[8]


def test_verdict_rule():
    assert FF.verdict(mean=0.5, p=0.001, n_trials=15)["signal"] is True
    assert FF.verdict(mean=0.5, p=0.01, n_trials=15)["signal"] is False     # 0,01 × 15 = 0,15
    assert FF.verdict(mean=-0.5, p=0.0001, n_trials=15)["signal"] is False


def test_futures_check_uses_f2m_on_expiry_day():
    days = [d.date() for d in pd.bdate_range("2026-01-05", "2026-01-30")]
    f1 = pd.DataFrame({"date": days, "close": [1000.0] * len(days)})
    f2 = pd.DataFrame({"date": days, "close": [990.0] * len(days)})
    f1.loc[f1["date"] > date(2026, 1, 15), "close"] = 995.0                  # sau đáo hạn F1M = HĐ tháng 2
    tab = pd.DataFrame({"t1": [date(2026, 1, 15)], "t2": [date(2026, 1, 16)], "pos": [1], "cost_bp": [0.0]})
    out = FF.futures_check(tab, f1, f2, days)
    assert out["pts"].iloc[0] == pytest.approx(995.0 - 990.0)               # đầu khoảng = F2M ngày đáo hạn


def test_summary_fields():
    rng = np.random.default_rng(0)
    days = _days(300)
    s = FF.summary(pd.DataFrame({"t1": days, "pnl_bp": rng.normal(1, 50, 300)}), n_sim=500)
    for k in ("n", "mean_bp", "sharpe_ann", "win_rate", "profit_factor", "max_dd_bp", "by_year", "by_weekday",
              "walk_forward", "sharpe_ci", "halves", "p", "rho1"):
        assert k in s
