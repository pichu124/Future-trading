"""Hiệu chuẩn một tín hiệu trên dữ liệu NGẪU NHIÊN (`backtest/signal_calibration.py`) — viết TRƯỚC khi implement.

Luật (research/log.md, "Sửa phương pháp đo tín hiệu"): trước khi đo một tín hiệu, chạy chính hàm tín hiệu đó trên bước
ngẫu nhiên (không có gì để dự báo) để (a) xác nhận phép đo không lệch, (b) biết tỉ lệ báo động giả thật và độ phân tán
của lợi thế thô. HĐ là bước ngẫu nhiên; chỉ số = HĐ − basis, basis là nhiễu AR(1) ĐỘC LẬP với HĐ ⇒ basis không dự báo HĐ.
"""
from datetime import date, datetime, time, timedelta

import numpy as np
import pytest

from backtest.signal_calibration import (SimSpec, calibrate, day_summary, render, signal_rows, synthetic_day)
from backtest.signal_study import StudyRules, placebo_signal
from strategy.indicators import adr_before
from strategy.signals import basis_deviation, intraday_trend

FAST = StudyRules(mc_sims=200)
SPEC = SimSpec(n_days=40, sd_bar=1.3, basis_sd=2.0, basis_phi=0.97, missing_ref=0.02)


def test_synthetic_day_shape_and_session_times():
    rng = np.random.default_rng(0)
    fut, ref = synthetic_day(rng, date(2026, 1, 5), 1300.0, SPEC)
    assert len(fut) == 240 and fut[0].start.time() == time(9, 0) and fut[149].start.time() == time(11, 29)
    assert fut[150].start.time() == time(13, 0) and fut[-1].start.time() == time(14, 29)
    assert all(b.symbol == "VN30F_SIM" for b in fut) and all(b.symbol == "VN30" for b in ref)
    assert 200 <= len(ref) < 240                                              # thiếu ~2% phút chỉ số
    assert all(fut[i].open == fut[i - 1].close for i in range(1, 150))        # liền mạch trong buổi


def test_day_summary_gives_same_adr_as_full_bars():
    rng = np.random.default_rng(1)
    days = [date(2026, 1, 5) + timedelta(days=k) for k in range(12)]
    full, summ, px = [], [], 1300.0
    for d in days:
        f, _ = synthetic_day(rng, d, px, SPEC)
        px = f[-1].close
        full += f
        summ.append(day_summary(f))
    assert adr_before(summ, days[-1], 10) == pytest.approx(adr_before(full, days[-1], 10))


def test_signal_rows_feed_growing_today_history_and_reference():
    seen = []

    def fn(today, history, ref_today):
        seen.append((len(today), len(history), len(ref_today), ref_today[-1].start <= today[-1].start if ref_today else True))
        return 0.0

    fn.history_days, fn.ref_series = 3, "VN30"
    rng = np.random.default_rng(2)
    rows = signal_rows(fn, rng, SimSpec(n_days=5, missing_ref=0.0))
    assert len(rows) == 5 * 240
    assert seen[0][:2] == (1, 0) and seen[239][0] == 240 and seen[240][:2] == (1, 1) and seen[-1][1] == 3
    assert all(ok for *_, ok in seen) and seen[239][2] == 240


def test_signal_rows_accept_two_argument_signals():
    rows = signal_rows(placebo_signal, np.random.default_rng(3), SimSpec(n_days=2))
    assert len(rows) == 480 and all(-1 <= v <= 1 for _, v in rows)


def test_calibrate_is_deterministic_and_reports_rates():
    kw = dict(fn=placebo_signal, n_sims=20, spec=SPEC, horizon=30, expected_sign=-1, n_trials=12,
              threshold_quantile=0.85, rules=FAST, seed=7)
    a, b = calibrate(**kw), calibrate(**kw)
    assert a == b and a["n_sims"] == 20
    for k in ("false_alarm", "false_alarm_adj"):
        assert 0.0 <= a[k] <= 1.0
    assert a["false_alarm_adj"] <= a["false_alarm"]
    assert set(a) >= {"mean_t", "sd_t", "gross_mean", "gross_sd", "mde_gross", "verdicts"}


def test_calibrate_fixed_threshold_and_real_signal_runs():
    r = calibrate(fn=basis_deviation, n_sims=4, spec=SimSpec(n_days=35), horizon=30, expected_sign=-1,
                  n_trials=12, threshold=0.10, rules=FAST, seed=1)
    assert r["n_sims"] == 4 and r["gross_sd"] is not None


def test_calibrate_rejects_both_thresholds():
    with pytest.raises(ValueError):
        calibrate(fn=placebo_signal, n_sims=1, spec=SPEC, horizon=30, expected_sign=1, n_trials=1,
                  threshold=0.1, threshold_quantile=0.85)


def test_trend_signal_is_not_biased_on_random_walk():
    r = calibrate(fn=intraday_trend, n_sims=40, spec=SimSpec(n_days=45, missing_ref=0.0), horizon=60,
                  expected_sign=1, n_trials=1, threshold_quantile=0.85, rules=FAST, seed=11)
    assert abs(r["mean_t"]) < 0.6 and abs(r["gross_mean"]) < 3 * r["gross_sd"] / np.sqrt(40) + 0.2


def test_render_has_rates():
    r = calibrate(fn=placebo_signal, n_sims=5, spec=SPEC, horizon=30, expected_sign=-1, n_trials=12,
                  threshold_quantile=0.85, rules=FAST, seed=3)
    out = render(r, "giả dược")
    assert "giả dược" in out and "báo động giả" in out and "5 bộ" in out


def test_adjusted_rate_uses_adjusted_p(monkeypatch):
    import backtest.signal_calibration as sc
    monkeypatch.setattr(sc, "study", lambda *a, **k: {"verdict": "x", "p": 0.05, "p_adj": 0.6, "ic_tstat": 0.0,
                                                      "gross_edge": 0.0})
    r = sc.calibrate(fn=placebo_signal, n_sims=3, spec=SimSpec(n_days=2), horizon=30, expected_sign=1, n_trials=12)
    assert r["false_alarm"] == 1.0 and r["false_alarm_adj"] == 0.0
