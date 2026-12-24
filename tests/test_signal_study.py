"""Đo khả năng dự báo của MỘT tín hiệu trên toàn bộ nến (`backtest/signal_study.py`) — viết TRƯỚC khi implement.

Tách "tín hiệu có dự báo được không" khỏi "chiến lược có lãi không" (research/log.md, "Giai đoạn đo tín hiệu"):
- Tín hiệu = hàm thuần `(bars_today, history) -> số | None`, nhận ĐÚNG dữ liệu một chiến lược nhận từ engine
  (`StrategyContext`): nến đã đóng hôm nay gồm nến hiện tại + lịch sử back-adjust. Engine gọi ⇒ không nhìn được tương lai.
- Quan sát: tín hiệu ở nến i ⇒ vào ở giá MỞ nến i+1, ra ở giá ĐÓNG nến i+h cùng ngày (không dùng giá đóng nến tín hiệu).
- Thống kê theo NGÀY (các quan sát trong ngày chồng lấn, không độc lập): IC Spearman mỗi ngày, rồi kiểm định sign-flip
  trên chuỗi IC ngày theo CHIỀU đã đăng ký, nhân n_trials.
- Độ lớn kinh tế: lợi thế thô (điểm) khi |tín hiệu| ≥ ngưỡng đăng ký, so với chi phí một lượt.
"""
from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd
import pytest

from backtest.signal_study import (CHUA_DU, DU_LON, KHONG, NHO, Observation, SignalProbe, StudyRules, collect,
                                   daily_scores, drift_adjusted, forward_observations, main, placebo_signal, quantile_table, render,
                                   round_trip_cost_points, signal_quantile, study, tradable_window,
                                   triggered_edge)
from core.clock import FakeClock, MarketClock
from core.models import Bar
from core.settings import Settings

SYM = "VN30F2611"
DAY = date(2026, 11, 9)
FAST = StudyRules(mc_sims=400)


def bar(day, hhmm, o, c, symbol=SYM):
    return Bar(symbol, datetime.combine(day, time.fromisoformat(hhmm)), o, max(o, c), min(o, c), c, 10)


def day_rows(day, opens_closes, values, start="09:00", symbol=SYM):
    t0 = datetime.combine(day, time.fromisoformat(start))
    rows = []
    for i, ((o, c), v) in enumerate(zip(opens_closes, values)):
        ts = t0 + timedelta(minutes=i)
        rows.append((Bar(symbol, ts, o, max(o, c), min(o, c), c, 10), v))
    return rows


def planted(n_days=60, per_day=100, rho=0.1, sd_fwd=2.0, seed=3, start=date(2026, 1, 5)):
    """Quan sát giả: tín hiệu tương quan `rho` với lợi suất kỳ sau."""
    rng = np.random.default_rng(seed)
    out = []
    for d in range(n_days):
        day = start + timedelta(days=d)
        fwd = rng.normal(0, sd_fwd, per_day)
        sig = rho * fwd / sd_fwd + np.sqrt(1 - rho ** 2) * rng.normal(0, 1, per_day)
        ts0 = datetime.combine(day, time(9, 15))
        out += [Observation(day, ts0 + timedelta(minutes=i), float(sig[i]), float(fwd[i])) for i in range(per_day)]
    return out


# ------------------------------------------------- quan sát kỳ sau ----
PRICES = [(100.0, 101.0), (101.5, 102.0), (102.0, 104.0), (104.5, 103.0), (103.0, 105.0)]


def test_forward_is_next_open_to_close_h_bars_later():
    rows = day_rows(DAY, PRICES, [1.0, 2.0, 3.0, 4.0, 5.0])
    obs = forward_observations(rows, horizon=1)
    assert [o.signal for o in obs] == [1.0, 2.0, 3.0, 4.0]                 # nến cuối không còn nến kế tiếp
    assert [o.fwd for o in obs] == pytest.approx([0.5, 2.0, -1.5, 2.0])    # đóng[i+1] − mở[i+1]
    obs2 = forward_observations(rows, horizon=2)
    assert [o.fwd for o in obs2] == pytest.approx([104.0 - 101.5, 103.0 - 102.0, 105.0 - 104.5])
    assert obs[0].day == DAY and obs[0].ts == rows[0][0].start             # ts = nến SINH tín hiệu


def test_forward_never_uses_signal_bars_own_close():
    spike = [(100.0, 100.0), (100.0, 999.0), (100.0, 100.0), (100.0, 100.0)]
    obs = forward_observations(day_rows(DAY, spike, [0.0, 1.0, 0.0, 0.0]), horizon=1)
    assert obs[1].signal == 1.0 and obs[1].fwd == 0.0                      # 999 là giá đóng của chính nến tín hiệu


def test_forward_skips_missing_and_non_finite_signals():
    rows = day_rows(DAY, PRICES, [None, float("nan"), 3.0, float("inf"), 5.0])
    assert [o.signal for o in forward_observations(rows, horizon=1)] == [3.0]


def test_forward_does_not_cross_days():
    d2 = DAY + timedelta(days=1)
    rows = day_rows(DAY, PRICES[:2], [1.0, 2.0]) + day_rows(d2, PRICES[:3], [7.0, 8.0, 9.0])
    obs = forward_observations(rows, horizon=1)
    assert [(o.day, o.signal) for o in obs] == [(DAY, 1.0), (d2, 7.0), (d2, 8.0)]


def test_forward_time_filters_follow_risk_rules():
    # tín hiệu nến 09:13 ⇒ vào 09:14 (< 09:15: cấm); nến 09:14 ⇒ vào 09:15 (được)
    rows = day_rows(DAY, [(100.0, 100.0)] * 6, [1.0, 2.0, 3.0, 4.0, 5.0, 6.0], start="09:13")
    obs = forward_observations(rows, 1, entry_from=time(9, 15))
    assert [o.signal for o in obs] == [2.0, 3.0, 4.0, 5.0]
    # vào đúng 09:17 bị cấm khi last_entry_time = 09:17 (risk: now >= last_entry_time ⇒ từ chối)
    obs = forward_observations(rows, 1, entry_from=time(9, 15), entry_until=time(9, 17))
    assert [o.signal for o in obs] == [2.0, 3.0]
    # nến ra phải ĐÓNG trước/đúng flatten: nến 09:17 đóng 09:18 ⇒ exit_by 09:18 được, 09:17 thì không
    assert [o.signal for o in forward_observations(rows, 2, exit_by=time(9, 18))] == [1.0, 2.0, 3.0]
    assert [o.signal for o in forward_observations(rows, 2, exit_by=time(9, 17))] == [1.0, 2.0]


def test_forward_skip_days_and_bad_horizon():
    d2 = DAY + timedelta(days=1)
    rows = day_rows(DAY, PRICES, [1.0] * 5) + day_rows(d2, PRICES, [2.0] * 5)
    assert {o.day for o in forward_observations(rows, 1, skip_days={DAY})} == {d2}
    with pytest.raises(ValueError):
        forward_observations(rows, 0)


def test_forward_rejects_mixed_contracts_in_one_day():
    rows = day_rows(DAY, PRICES[:2], [1.0, 2.0]) + day_rows(DAY, PRICES[:2], [1.0, 2.0], start="09:02",
                                                           symbol="VN30F2612")
    with pytest.raises(ValueError):
        forward_observations(rows, 1)


# ------------------------------------------------------------ điểm ngày ----
def random_walk_obs(n_days=200, bars=240, horizon=60, seed=4):
    """Bước ngẫu nhiên + tín hiệu CHẬM kiểu "mức giá so với giá mở" — không có gì để dự báo."""
    rng = np.random.default_rng(seed)
    out = []
    for d in range(n_days):
        day = date(2026, 1, 5) + timedelta(days=d)
        px = np.cumsum(rng.normal(0, 1.0, bars))
        ts0 = datetime.combine(day, time(9, 0))
        for i in range(bars - horizon):
            out.append(Observation(day, ts0 + timedelta(minutes=i), float(px[i]), float(px[i + horizon] - px[i])))
    return out


def test_daily_scores_average_to_the_pooled_correlation():
    scores = daily_scores(planted(rho=0.3))
    assert len(scores) == 60 and [d for d, _ in scores] == sorted(d for d, _ in scores)
    assert np.mean([v for _, v in scores]) == pytest.approx(0.3, abs=0.03)


def test_daily_scores_skip_thin_days_and_degenerate_input():
    obs = planted(n_days=1, per_day=20)
    assert len(daily_scores(obs, min_obs=20)) == 1 and daily_scores(obs, min_obs=21) == []
    assert daily_scores([]) == []
    assert daily_scores([Observation(o.day, o.ts, 0.0, o.fwd) for o in obs]) == []


def test_no_fake_reversal_on_random_walk_for_a_slow_signal():
    """Xếp hạng / trừ trung bình TRONG ngày cho tương quan ≈ −0,5 và lợi thế thô ≈ −6 điểm trên dữ liệu này (lệch kiểu
    Dickey–Fuller: trong một mẫu hữu hạn, giá đang cao thì phần còn lại của mẫu thấp hơn trung bình mẫu)."""
    obs = random_walk_obs()
    for sign in (1, -1):
        r = study(obs, expected_sign=sign, n_trials=1, cost_points=0.0, threshold=10.0, rules=FAST)
        assert abs(r["mean_ic"]) < 0.05 and abs(r["ic_tstat"]) < 2.5
        assert abs(r["gross_edge"]) < 1.5
        assert r["verdict"] == KHONG


def test_drift_adjustment_uses_other_days_only():
    ts = datetime(2026, 1, 5, 9, 15)
    d1, d2 = date(2026, 1, 5), date(2026, 1, 6)
    obs = [Observation(d1, ts, 1.0, 1.0), Observation(d1, ts, 1.0, 3.0), Observation(d2, ts, 1.0, 10.0)]
    adj, drift = drift_adjusted(obs)
    assert [o.fwd for o in adj] == pytest.approx([1.0 - 10.0, 3.0 - 10.0, 10.0 - 2.0])
    assert drift == pytest.approx(14.0 / 3)
    assert drift_adjusted([]) == ([], None)
    one_day, _ = drift_adjusted(obs[:2])
    assert [o.fwd for o in one_day] == [1.0, 3.0]                          # không có ngày khác ⇒ không trừ gì


# -------------------------------------------------- lợi thế vượt ngưỡng ----
def test_triggered_edge_signs_by_signal_and_expected_direction():
    ts = datetime(2026, 1, 5, 9, 15)
    d = date(2026, 1, 5)
    obs = [Observation(d, ts, 2.0, 1.0), Observation(d, ts, -3.0, -4.0), Observation(d, ts, 0.5, 100.0),
           Observation(d, ts, 0.0, 9.0)]
    # |tín hiệu| ≥ 1: (+)×1 và (−)×(−4) ⇒ trung bình 2,5 khi kỳ vọng thuận chiều
    assert triggered_edge(obs, threshold=1.0, expected_sign=1) == [(d, pytest.approx(2.5), 2)]
    assert triggered_edge(obs, threshold=1.0, expected_sign=-1) == [(d, pytest.approx(-2.5), 2)]
    assert triggered_edge(obs, threshold=2.0, expected_sign=1)[0][2] == 2          # đúng bằng ngưỡng vẫn tính
    # ngưỡng 0: tín hiệu đúng bằng 0 không có chiều ⇒ không tính
    assert triggered_edge(obs, threshold=0.0, expected_sign=1)[0][2] == 3


def test_quantile_table_orders_buckets_by_signal():
    tab = quantile_table(planted(rho=0.3), q=5)
    assert len(tab) == 5 and sum(r["n"] for r in tab) == 6000
    assert [r["mean_signal"] for r in tab] == sorted(r["mean_signal"] for r in tab)
    assert tab[-1]["mean_fwd"] > tab[0]["mean_fwd"]                         # tín hiệu cao ⇒ lợi suất kỳ sau cao hơn


def test_gross_edge_is_pooled_over_triggers_not_mean_of_day_means():
    ts = datetime(2026, 1, 5, 9, 15)
    d1, d2, d3 = date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7)
    obs = [Observation(d1, ts, 1.0, 9.0)] + [Observation(d2, ts, 1.0, 1.0)] * 3 + [Observation(d3, ts, 0.0, 0.0)] * 8
    r = study(obs, expected_sign=1, n_trials=1, cost_points=0.0, threshold=0.5)
    # trôi giá của các ngày khác: d1 ⇒ 3/11, d2 ⇒ 9/9 = 1 ⇒ (9 − 3/11) + 3 × (1 − 1) chia 4 nến
    assert r["gross_edge"] == pytest.approx((9.0 - 3.0 / 11.0) / 4.0)
    assert r["trigger_days"] == 2 and r["triggers_per_day"] == pytest.approx(4 / 3)


# ------------------------------------------------------------- kết luận ----
def test_study_detects_planted_signal_but_too_small_to_pay_costs():
    r = study(planted(), expected_sign=1, n_trials=10, cost_points=0.87, rules=FAST)
    assert r["n_days"] == 60 and r["n_obs"] == 6000
    assert r["mean_ic"] == pytest.approx(0.1, abs=0.03)
    assert r["p_adj"] < 0.10 and r["walk_forward"]["positive_frac"] >= 0.5
    assert 0 < r["gross_edge"] < 0.87 and r["net_edge"] == pytest.approx(r["gross_edge"] - 0.87)
    assert r["verdict"] == NHO


def test_study_large_enough_when_edge_beats_cost():
    r = study(planted(), expected_sign=1, n_trials=10, cost_points=0.05, rules=FAST)
    assert r["verdict"] == DU_LON and r["net_edge"] > 0


def test_study_threshold_raises_edge_per_trigger():
    low = study(planted(), expected_sign=1, n_trials=1, cost_points=0.0, rules=FAST)
    high = study(planted(), expected_sign=1, n_trials=1, cost_points=0.0, threshold=1.5, rules=FAST)
    assert high["gross_edge"] > low["gross_edge"]
    assert high["triggers_per_day"] < low["triggers_per_day"]


def test_gross_edge_does_not_credit_market_drift_to_a_one_sided_signal():
    """Tín hiệu luôn dương trên thị trường trôi lên: 'luôn mua' ăn theo trôi giá, không phải nhờ dự báo."""
    rng = np.random.default_rng(2)
    obs = []
    for d in range(40):
        day = date(2026, 1, 5) + timedelta(days=d)
        ts = datetime.combine(day, time(9, 15))
        obs += [Observation(day, ts, 1.0, 1.0 + float(x)) for x in rng.normal(0, 2, 50)]
    r = study(obs, expected_sign=1, n_trials=1, cost_points=0.0, rules=FAST)
    assert r["drift"] == pytest.approx(1.0, abs=0.15)                       # trôi giá trung bình mỗi kỳ
    assert r["gross_edge"] == pytest.approx(0.0, abs=1e-9)                  # đã trừ trôi giá (của các ngày khác)
    assert r["mean_ic"] == pytest.approx(0.0, abs=1e-9)                     # điểm ngày cũng không ăn theo trôi giá
    assert r["verdict"] != DU_LON


def test_drift_neutral_keeps_edge_of_a_two_sided_signal():
    base = planted(rho=0.3)
    shifted = [Observation(o.day, o.ts, o.signal, o.fwd + 5.0) for o in base]
    a = study(base, expected_sign=1, n_trials=1, cost_points=0.0, rules=FAST)
    b = study(shifted, expected_sign=1, n_trials=1, cost_points=0.0, rules=FAST)
    assert b["gross_edge"] == pytest.approx(a["gross_edge"], abs=1e-9) and b["drift"] == pytest.approx(a["drift"] + 5.0)


def test_study_wrong_direction_is_no_signal():
    r = study(planted(), expected_sign=-1, n_trials=1, cost_points=0.0, rules=FAST)
    assert r["verdict"] == KHONG and r["mean_ic_signed"] < 0
    assert any("chiều" in x for x in r["reasons"])


def test_study_noise_is_no_signal():
    r = study(planted(rho=0.0), expected_sign=1, n_trials=1, cost_points=0.0, rules=FAST)
    assert r["verdict"] == KHONG


def test_study_bonferroni_can_kill_a_marginal_signal():
    obs = planted(rho=0.022, seed=11)
    one = study(obs, expected_sign=1, n_trials=1, cost_points=0.0, rules=FAST)
    many = study(obs, expected_sign=1, n_trials=50, cost_points=0.0, rules=FAST)
    assert one["p"] == many["p"] and many["p_adj"] == pytest.approx(min(1.0, one["p"] * 50))
    assert one["p_adj"] < 0.10 <= many["p_adj"]
    assert one["verdict"] != KHONG and many["verdict"] == KHONG


def test_study_needs_enough_days():
    r = study(planted(n_days=29), expected_sign=1, n_trials=1, cost_points=0.0, rules=FAST)
    assert r["verdict"] == CHUA_DU and any("29" in x for x in r["reasons"])
    assert study(planted(n_days=30, rho=0.3), expected_sign=1, n_trials=1, cost_points=0.0,
                 rules=FAST)["verdict"] == DU_LON


def test_study_needs_enough_trigger_days_for_the_money_question():
    r = study(planted(), expected_sign=1, n_trials=1, cost_points=0.0, threshold=50.0, rules=FAST)
    assert r["trigger_days"] == 0 and r["gross_edge"] is None
    assert r["verdict"] == CHUA_DU and any("ngưỡng" in x for x in r["reasons"])


def test_study_fails_when_signal_lives_in_one_period_only():
    early = planted(n_days=15, per_day=400, rho=0.3, seed=5)
    late = planted(n_days=45, per_day=400, rho=-0.03, seed=6, start=date(2026, 3, 1))
    r = study(early + late, expected_sign=1, n_trials=1, cost_points=0.0,
              rules=StudyRules(mc_sims=400, dependence_check=False))
    assert r["p_adj"] < 0.10                                                # tổng thể vẫn "có ý nghĩa"
    assert r["walk_forward"]["positive_frac"] < 0.5
    assert r["verdict"] == KHONG and any("đoạn" in x for x in r["reasons"])
    r4 = study(early + late, expected_sign=1, n_trials=1, cost_points=0.0, rules=FAST)   # luật 4 bật
    assert r4["block_used"] and r4["p"] >= r["p"]                           # điểm ngày tự tương quan ⇒ p theo khối


def test_study_unreachable_test_is_reported():
    r = study(planted(rho=0.5), expected_sign=1, n_trials=101, cost_points=0.0, rules=StudyRules(mc_sims=1000))
    assert r["verdict"] == KHONG and any("mc_sims" in x for x in r["reasons"])


@pytest.mark.parametrize("kw", [dict(expected_sign=0), dict(expected_sign=2), dict(n_trials=0),
                                dict(cost_points=-0.1), dict(threshold=-1.0)])
def test_study_rejects_bad_inputs(kw):
    with pytest.raises(ValueError):
        study(planted(n_days=5), **({"expected_sign": 1, "n_trials": 1, "cost_points": 0.5} | kw))


def test_study_handles_no_observations():
    r = study([], expected_sign=1, n_trials=1, cost_points=0.5)
    assert r["verdict"] == CHUA_DU and r["n_obs"] == 0


def test_render_has_the_numbers():
    r = study(planted(), expected_sign=1, n_trials=10, cost_points=0.87, threshold=0.5, rules=FAST)
    out = render(r, "Tín hiệu thử", horizon=5)
    for needle in ("Tín hiệu thử", "5 nến", "60 ngày", "0,87", "× 10", NHO, "0,5", "trôi giá"):
        assert needle in out, needle


# ------------------------------------------------------ chi phí, cửa sổ ----
def cfg(session_cfg, **bt):
    backtest = {"slippage_ticks": 1, "synthetic_spread_ticks": 1} | bt
    return Settings({
        "contract": {"multiplier_vnd_per_point": 100000, "tick_size_points": 0.1,
                     "roll_days_before_expiry": 1, "roll_gap_median_minutes": 1},
        "session": session_cfg,
        "risk": dict(max_contracts=1, max_daily_loss_points=50, max_trades_per_day=5, max_consecutive_losses=3,
                     no_entry_open_minutes=15, last_entry_time="14:15", flatten_time="14:25",
                     trade_on_expiry_day=False, broker_timeout_seconds=10, stop_grace_seconds=5,
                     flatten_on_feed_silence_seconds=30, max_strategy_drawdown_points=200, max_strategy_error_bars=3),
        "brokers": {"primary": "dnse", "backup": "ssi"},
        "fees": {"broker_fee_vnd_per_contract": 1000, "exchange_fee_vnd_per_contract": 2700,
                 "clearing_fee_vnd_per_contract": 2550, "tax_vnd_per_contract": 17100},
        "backtest": backtest,
        "paper": {"latency_ms": 300, "latency_jitter_ms": 0, "seed": 0},
    })


def test_round_trip_cost_matches_engine_conventions(session_cfg):
    # phí 23.350đ × 2 chiều = 0,467 điểm; mỗi chiều: trượt 1 bước + nửa spread làm tròn lên 1 bước = 0,2 điểm
    assert round_trip_cost_points(cfg(session_cfg)) == pytest.approx(0.467 + 0.4)
    assert round_trip_cost_points(cfg(session_cfg, slippage_ticks=2)) == pytest.approx(0.467 + 0.6)
    assert round_trip_cost_points(cfg(session_cfg, synthetic_spread_ticks=0)) == pytest.approx(0.467 + 0.2)
    assert round_trip_cost_points(cfg(session_cfg, synthetic_spread_ticks=3)) == pytest.approx(0.467 + 0.6)


def test_tradable_window_from_settings(session_cfg):
    assert tradable_window(cfg(session_cfg)) == (time(9, 15), time(14, 15), time(14, 25))


# ----------------------------------------------------- chạy qua engine ----
def flat_day(day, n, symbol, start="09:00", price=1350.0):
    t0 = datetime.combine(day, time.fromisoformat(start))
    return [Bar(symbol, t0 + timedelta(minutes=i), price + i, price + i + 0.5, price + i, price + i + 0.5, 10)
            for i in range(n)]


def test_probe_gets_exactly_what_a_strategy_gets(session_cfg, cal):
    from backtest.engine import BacktestEngine
    seen = []

    def fn(bars_today, history):
        seen.append((len(bars_today), bars_today[-1].start, len(history)))
        return float(len(bars_today))

    probe = SignalProbe(fn)
    bars = flat_day(DAY, 4, SYM) + flat_day(DAY + timedelta(days=1), 3, SYM)
    res = BacktestEngine(cfg(session_cfg), probe, calendar=cal).run_bars(bars)
    assert res.trades == [] and res.signals == []                          # đầu dò không bao giờ ra lệnh
    assert [v for _, v in probe.rows] == [1.0, 2.0, 3.0, 4.0, 1.0, 2.0, 3.0]
    assert [b.start for b, _ in probe.rows] == [b.start for b in bars]
    assert seen[3] == (4, bars[3].start, 0)                                # nến hiện tại là nến cuối của bars_today


def test_probe_passes_history_days_to_engine(session_cfg, cal):
    from backtest.engine import BacktestEngine

    def fn(bars_today, history):
        return float(len({b.start.date() for b in history}))

    fn.history_days = 1
    probe = SignalProbe(fn)
    assert probe.history_days == 1
    bars = flat_day(DAY, 3, SYM) + flat_day(DAY + timedelta(days=1), 3, SYM)
    BacktestEngine(cfg(session_cfg), probe, calendar=cal).run_bars(bars)
    assert [v for _, v in probe.rows] == [0.0, 0.0, 0.0, 1.0, 1.0, 1.0]


def test_collect_applies_tradable_window_and_skips_expiry_day(session_cfg, cal):
    s = cfg(session_cfg)
    mclock = MarketClock.from_settings(s, clock=FakeClock(datetime(2000, 1, 3)), calendar=cal)
    expiry = date(2026, 11, 19)
    assert mclock.is_expiry_day(expiry)
    days = [date(2026, 11, 17), expiry]
    bars = []
    for d in days:
        bars += flat_day(d, 20, mclock.trading_contract(d), start="09:10")   # 09:10 … 09:29
    obs, info = collect(s, lambda today, hist: 1.0, bars, horizon=2, calendar=cal)
    assert {o.day for o in obs} == {date(2026, 11, 17)}                     # ngày đáo hạn không mở vị thế
    assert min(o.ts for o in obs).time() == time(9, 14)                     # vào 09:15 là sớm nhất
    assert info["days"] == 2 and info["skipped_expiry_days"] == 1 and info["n_bars"] == 40
    assert all(o.fwd == pytest.approx(1.5) for o in obs)                    # mở[i+1] → đóng[i+2] = 1 + 0,5


def test_collect_from_date_keeps_earlier_bars_only_as_history(session_cfg, cal):
    s = cfg(session_cfg)
    bars = flat_day(DAY, 20, SYM, start="09:10") + flat_day(DAY + timedelta(days=1), 20, SYM, start="09:10")
    obs, _ = collect(s, lambda today, hist: 1.0, bars, horizon=1, calendar=cal, date_from=DAY + timedelta(days=1))
    assert {o.day for o in obs} == {DAY + timedelta(days=1)}


# -------------------------------------------------------------- giả dược ----
def test_placebo_is_deterministic_bounded_and_blind():
    b1, b2 = bar(DAY, "09:15", 100.0, 101.0), bar(DAY, "09:16", 101.0, 50.0)
    v1, v2 = placebo_signal([b1], ()), placebo_signal([b1, b2], ())
    assert v1 == placebo_signal([b1], ()) and v1 != v2 and -1 <= v1 <= 1 and -1 <= v2 <= 1
    assert v2 == placebo_signal([b1, bar(DAY, "09:16", 500.0, 900.0)], ())    # không phụ thuộc giá


def test_placebo_shows_no_signal_on_random_walk():
    rng = np.random.default_rng(0)
    rows = []
    for d in range(40):
        day = date(2026, 1, 5) + timedelta(days=d)
        px = 1300 + np.cumsum(rng.normal(0, 0.5, 80))
        pcs = [(float(px[i]), float(px[i + 1])) for i in range(79)]
        day_r = day_rows(day, pcs, [0.0] * 79)
        rows += [(b, placebo_signal([b], ())) for b, _ in day_r]
    r = study(forward_observations(rows, 5), expected_sign=1, n_trials=1, cost_points=0.87, rules=FAST)
    assert r["verdict"] == KHONG


# -------------------------------------------------------------------- CLI ----
def write_bars(tmp_path, bars):
    df = pd.DataFrame([{"symbol": b.symbol, "start": b.start, "open": b.open, "high": b.high, "low": b.low,
                        "close": b.close, "volume": b.volume} for b in bars])
    path = tmp_path / "bars.parquet"
    df.to_parquet(path)
    return path


def test_cli_runs_placebo_end_to_end(tmp_path, capsys):
    from core.settings import load_settings
    mclock = MarketClock.from_settings(load_settings(), clock=FakeClock(datetime(2000, 1, 3)))
    days = [date(2026, 6, 1), date(2026, 6, 2), date(2026, 6, 3)]
    bars = []
    for d in days:
        bars += flat_day(d, 40, mclock.trading_contract(d), start="09:10")
    path = write_bars(tmp_path, bars)
    code = main(["--bars", str(path), "--signal", "backtest.signal_study:placebo_signal", "--horizon", "5",
                 "--expected-sign", "1", "--n-trials", "3", "--title", "Giả dược"])
    out = capsys.readouterr().out
    assert code == 0 and "Giả dược" in out and CHUA_DU in out and "3 ngày" in out


def test_cli_rejects_unknown_signal(tmp_path, capsys):
    path = write_bars(tmp_path, flat_day(date(2026, 6, 1), 5, "VN30F2606"))
    assert main(["--bars", str(path), "--signal", "backtest.signal_study:khong_co", "--horizon", "5",
                 "--expected-sign", "1"]) == 2
    assert "❌" in capsys.readouterr().out


# ------------------------------------------------ ngưỡng theo phân vị ----
def test_signal_quantile_uses_absolute_signal_only():
    ts = datetime(2026, 1, 5, 9, 15)
    d = date(2026, 1, 5)
    obs = [Observation(d, ts, s, 999.0 * s) for s in (-4.0, -3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0, 4.0)]
    assert signal_quantile(obs, 0.5) == pytest.approx(2.0)                  # trung vị của |tín hiệu|
    flipped = [Observation(o.day, o.ts, o.signal, -o.fwd) for o in obs]
    assert signal_quantile(flipped, 0.5) == signal_quantile(obs, 0.5)       # không phụ thuộc lợi suất kỳ sau
    assert signal_quantile([], 0.85) is None
    for bad in (0.0, 1.0, -0.1, 1.5):
        with pytest.raises(ValueError):
            signal_quantile(obs, bad)


def cli_bars(tmp_path):
    from core.settings import load_settings
    mclock = MarketClock.from_settings(load_settings(), clock=FakeClock(datetime(2000, 1, 3)))
    bars = []
    for d in (date(2026, 6, 1), date(2026, 6, 2)):
        bars += flat_day(d, 40, mclock.trading_contract(d), start="09:10")
    return write_bars(tmp_path, bars)


def test_cli_threshold_quantile_prints_the_number_to_reuse(tmp_path, capsys):
    path = cli_bars(tmp_path)
    args = ["--bars", str(path), "--signal", "backtest.signal_study:placebo_signal", "--horizon", "5",
            "--expected-sign", "1", "--n-trials", "3"]
    assert main(args + ["--threshold-quantile", "0.85"]) == 0
    out = capsys.readouterr().out
    line = next(ln for ln in out.splitlines() if "--threshold " in ln)
    value = float(line.split("--threshold ")[1].split()[0])
    assert 0.5 < value < 1.0                                                # giả dược đều trên [−1, 1] ⇒ ~0,85
    assert main(args + ["--threshold", "0.3", "--threshold-quantile", "0.85"]) == 2
    assert "❌" in capsys.readouterr().out


def test_cli_default_n_trials_is_rows_already_logged(tmp_path, capsys, monkeypatch):
    import backtest.robustness as rob
    monkeypatch.setattr(rob, "count_logged_trials", lambda: 7)
    assert main(["--bars", str(cli_bars(tmp_path)), "--signal", "backtest.signal_study:placebo_signal",
                 "--horizon", "5", "--expected-sign", "1"]) == 0
    assert "× 7 cấu hình" in capsys.readouterr().out


# ------------------------------------------------------- chuỗi tham chiếu (chỉ số) ----
def ref_fn(bars_today, history, ref_today):
    return float(len(ref_today)) if ref_today else None


ref_fn.ref_series = "VN30"


def idx_bars(day, n, start="09:00"):
    t0 = datetime.combine(day, time.fromisoformat(start))
    return [Bar("VN30", t0 + timedelta(minutes=i), 1300.0, 1300.0, 1300.0, 1300.0, 0) for i in range(n)]


def test_probe_passes_todays_reference_bars_up_to_current_minute():
    d2 = DAY + timedelta(days=1)
    refs = idx_bars(DAY, 5) + idx_bars(d2, 2)
    probe = SignalProbe(ref_fn, ref_bars=refs)
    from backtest.engine import BacktestEngine  # noqa: F401  (chỉ để chắc import được)

    class Ctx:
        def __init__(self, today):
            self.bars_today, self.history = today, ()
    today = [bar(DAY, "09:00", 1.0, 1.0)]
    probe.on_bar(today[-1], Ctx(today))
    today.append(bar(DAY, "09:03", 1.0, 1.0))
    probe.on_bar(today[-1], Ctx(today))
    probe.on_bar(bar(d2, "09:10", 1.0, 1.0), Ctx([bar(d2, "09:10", 1.0, 1.0)]))
    assert [v for _, v in probe.rows] == [1.0, 4.0, 2.0]                     # ≤ phút hiện tại, chỉ cùng ngày


def test_probe_refuses_reference_signal_without_reference_bars():
    with pytest.raises(ValueError):
        SignalProbe(ref_fn)
    assert SignalProbe(placebo_signal, ref_bars=idx_bars(DAY, 3)).rows == []  # tín hiệu 2 tham số bỏ qua chuỗi phụ


def test_collect_with_reference_reports_missing_reference_days(session_cfg, cal):
    s = cfg(session_cfg)
    d1, d2 = DAY, DAY + timedelta(days=1)
    bars = flat_day(d1, 20, SYM, start="09:10") + flat_day(d2, 20, SYM, start="09:10")
    obs, info = collect(s, ref_fn, bars, horizon=1, calendar=cal, ref_bars=idx_bars(d1, 40, start="09:00"))
    assert {o.day for o in obs} == {d1}                                      # ngày thiếu chỉ số ⇒ không có tín hiệu
    assert info["ref_missing_days"] == [d2] and info["ref_days"] == 1


def test_index_coverage_counts_the_measured_window_only(session_cfg, cal):
    """Luật #12: thiếu chỉ số > 10 % số ngày CỦA CỬA SỔ ⇒ KHÔNG ĐO ĐƯỢC. Phiên nạp thêm phía trước chỉ để làm lịch sử, không tính."""
    d1, d2 = DAY, DAY + timedelta(days=1)
    bars = flat_day(d1, 20, SYM, start="09:10") + flat_day(d2, 20, SYM, start="09:10")
    _, info = collect(cfg(session_cfg), ref_fn, bars, horizon=1, calendar=cal, date_from=d2, ref_bars=idx_bars(d2, 40, start="09:00"))
    assert (info["days"], info["ref_window_days"], info["ref_days"], info["ref_missing_days"]) == (2, 1, 1, [])


def test_cli_reference_bars(tmp_path, capsys):
    from core.settings import load_settings
    mclock = MarketClock.from_settings(load_settings(), clock=FakeClock(datetime(2000, 1, 3)))
    d = date(2026, 6, 1)
    fpath = write_bars(tmp_path, flat_day(d, 40, mclock.trading_contract(d), start="09:10"))
    rdir = tmp_path / "ref"
    rdir.mkdir()
    write_bars(rdir, idx_bars(d, 60))
    args = ["--bars", str(fpath), "--signal", "tests.test_signal_study:ref_fn", "--horizon", "5",
            "--expected-sign", "-1", "--n-trials", "3"]
    assert main(args) == 2 and "❌" in capsys.readouterr().out                # thiếu --ref-bars
    assert main(args + ["--ref-bars", str(rdir)]) == 0
    out = capsys.readouterr().out
    assert "chỉ số: 1/1 ngày" in out
