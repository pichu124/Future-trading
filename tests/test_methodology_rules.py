"""Năm luật phương pháp có hiệu lực từ 03/12/2026 (research/log.md, "Luật phương pháp 03/12/2026") — viết TRƯỚC khi sửa code.

1. Kết luận dương chỉ còn hiệu lực khi p thô × `n_trials` HIỆN TẠI < 0,1 (kiểm lại ở mỗi bước chuyển giai đoạn).
3. Lần chạy ra quyết định: `mc_sims` ≥ 20.000.
4. Tự tương quan bậc 1 của chuỗi theo ngày; |ρ₁| > 2/√n ⇒ thêm sign-flip theo khối 5 ngày, lấy p LỚN hơn.
   Giai đoạn chiến lược: p tính trên P&L gộp theo NGÀY.
5. Lợi thế dùng cho cổng lực / định cỡ được "cắt" theo Harvey–Liu: edge × z(1 − p hiệu chỉnh) / z(1 − p thô).
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import numpy as np
import pytest

from backtest import validation as V


# --------------------------------------------------------------- luật 3 ----

def test_decision_runs_use_at_least_20000_sign_flips():
    from backtest.signal_study import RULES
    assert V.DEFAULT.mc_sims >= 20_000 and RULES.mc_sims >= 20_000


def test_calibration_uses_its_own_lighter_setting():
    from backtest.signal_calibration import CALIBRATION_RULES
    assert 1_000 <= CALIBRATION_RULES.mc_sims < V.DEFAULT.mc_sims


# --------------------------------------------------------------- luật 1 ----

def test_still_valid_uses_current_trial_count():
    assert V.still_valid(0.005, 12) is True                                            # 0,06 < 0,1
    assert V.still_valid(0.005, 20) is False                                           # 0,10 không < 0,1
    assert V.still_valid(None, 12) is False


def test_study_reports_validity_under_current_trial_count():
    from backtest.signal_study import StudyRules, study
    from tests.test_signal_study import planted
    r = study(planted(rho=0.3), 1, n_trials=12, cost_points=0.0, rules=StudyRules(mc_sims=2000), n_trials_now=40)
    assert r["n_trials_now"] == 40
    assert r["p_adj_now"] == pytest.approx(min(1.0, r["p_used"] * 40))
    assert r["valid_now"] == V.still_valid(r["p_used"], 40)


# --------------------------------------------------------------- luật 4 ----

def test_lag1_autocorrelation():
    x = [1.0, -1.0] * 20
    assert V.lag1_autocorr(x) == pytest.approx(-1.0, abs=0.05)
    assert V.lag1_autocorr([1.0, 2.0]) is None


def test_daily_pvalue_iid_uses_plain_sign_flip():
    rng = np.random.default_rng(0)
    r = V.daily_pvalue(rng.normal(0.3, 1.0, 80), n_sim=4000)
    assert r["block_used"] is False and r["p"] == r["p_plain"]


def test_daily_pvalue_autocorrelated_takes_the_larger_block_p():
    rng = np.random.default_rng(1)
    e, x = 0.0, []
    for _ in range(200):
        e = 0.9 * e + rng.normal(0, 1)
        x.append(1.0 + e)
    r = V.daily_pvalue(x, n_sim=4000)
    assert abs(r["rho1"]) > 2 / np.sqrt(200)
    assert r["block_used"] is True and r["p"] == max(r["p_plain"], r["p_block"])
    assert r["p_block"] > r["p_plain"]                                                 # khối 5 ngày thận trọng hơn


def test_block_sign_flip_flips_whole_blocks():
    # mọi khối 5 ngày đều dương ⇒ chỉ có 2^(n/5) cách lật; n = 10 ⇒ p ≥ 1/4 (chính xác, hai khối)
    assert V.block_sign_flip_pvalue([1.0] * 10, block=5, n_sim=4000) >= 0.2


def _trade(day, pnl, hh=10):
    return {"pnl": pnl, "entry_ts": datetime.combine(day, time(hh, 0))}


def test_validate_trades_tests_daily_pnl():
    d0 = date(2026, 1, 5)
    trades = []
    for i in range(40):
        d = d0 + timedelta(days=i)
        trades += [_trade(d, 1.0 + 0.01 * (i % 7), 9), _trade(d, -0.5, 13)]           # mỗi ngày > 0
    r = V.validate_trades(trades, V.Thresholds(mc_sims=2000))
    assert r["n_trades"] == 80 and r["n_days"] == 40
    assert r["p_value_sharpe"] < 0.01                                                  # 40 ngày cùng dương
    assert "rho1_daily" in r


# --------------------------------------------------------------- luật 5 ----

def test_haircut_edge_harvey_liu():
    from statistics import NormalDist
    z = NormalDist().inv_cdf
    assert V.haircut_edge(2.0, 0.001, 12) == pytest.approx(2.0 * z(1 - 0.012) / z(1 - 0.001))
    assert V.haircut_edge(2.0, 0.05, 12) == 0.0                                        # p hiệu chỉnh ≥ 0,5 ⇒ không còn gì
    assert V.haircut_edge(2.0, 0.001, 1) == pytest.approx(2.0)
