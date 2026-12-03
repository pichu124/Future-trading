"""Đo basis VN30F1M theo ngày (`backtest/basis_study.py`) — CHỈ MÔ TẢ, không có lợi suất có điều kiện theo tín hiệu."""
from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from backtest import basis_study as S


def test_expiries_from_trading_days_back_off_holidays():
    days = [d.date() for d in pd.bdate_range("2026-01-01", "2026-03-31")]
    days = [d for d in days if not (date(2026, 2, 16) <= d <= date(2026, 2, 20))]       # Tết 2026
    ex = S.expiries(days)
    assert ex[(2026, 1)] == date(2026, 1, 15)
    assert ex[(2026, 2)] == date(2026, 2, 13)                                            # 19/02 nghỉ ⇒ lùi 13/02
    assert ex[(2026, 3)] == date(2026, 3, 19)


def test_front_contract_and_days_to_expiry():
    days = [d.date() for d in pd.bdate_range("2026-01-01", "2026-03-31")]
    ex = S.expiries(days)
    assert S.front(date(2026, 1, 15), ex) == (2026, 1)                                   # ngày đáo hạn vẫn là F1M
    assert S.front(date(2026, 1, 16), ex) == (2026, 2)
    tab = S.basis_frame(_fut(days, 0.0), _idx(days), days)
    r = tab.set_index("date")
    assert r.loc[date(2026, 1, 15), "dte"] == 0 and r.loc[date(2026, 1, 14), "dte"] == 1


def _idx(days, base=1000.0):
    return pd.DataFrame({"date": days, "close": [base + i for i in range(len(days))]})


def _fut(days, basis, base=1000.0):
    return pd.DataFrame({"date": days, "close": [base + i + basis for i in range(len(days))]})


def test_basis_frame_excludes_uncertain_index_days_and_outliers():
    days = [d.date() for d in pd.bdate_range("2026-01-01", "2026-02-28")]
    fut = _fut(days, -5.0)
    fut.loc[3, "close"] = 1500.0                                                         # |b| > 3 % ⇒ ngoại lai
    tab = S.basis_frame(fut, _idx(days), days, uncertain={days[5]})
    assert days[3] not in set(tab["date"]) and days[5] not in set(tab["date"])
    assert tab["basis"].to_numpy() == pytest.approx(np.full(len(tab), -5.0))
    assert set(tab.attrs["excluded"]) == {days[3], days[5]}


def test_ar1_half_life():
    rng = np.random.default_rng(0)
    x = [0.0]
    for _ in range(20000):
        x.append(0.8 * x[-1] + rng.normal())
    phi, hl = S.ar1(np.array(x))
    assert phi == pytest.approx(0.8, abs=0.02) and hl == pytest.approx(math.log(0.5) / math.log(0.8), rel=0.1)


def test_hold_to_expiry_split_capture_vs_index_move():
    days = [d.date() for d in pd.bdate_range("2026-01-01", "2026-02-28")]
    tab = S.basis_frame(_fut(days, -4.0), _idx(days), days)
    h = S.hold_to_expiry(tab)
    row = h[h["date"] == date(2026, 1, 5)].iloc[0]
    assert row["capture"] == pytest.approx(4.0)                                          # −B_t
    assert row["index_move"] == pytest.approx(days.index(date(2026, 1, 15)) - days.index(date(2026, 1, 5)))


def test_describe_has_the_measurement_tables_only():
    days = [d.date() for d in pd.bdate_range("2024-01-01", "2026-06-30")]
    rng = np.random.default_rng(1)
    idx = pd.DataFrame({"date": days, "close": 1000 * np.exp(np.cumsum(rng.normal(0, 0.01, len(days))))})
    fut = idx.assign(close=idx["close"] - 5 + rng.normal(0, 2, len(days)))
    rep = S.describe(S.basis_frame(fut, idx, days))
    assert {"by_year", "by_dte", "expiry_day", "ar1", "noise", "positive_share"} <= set(rep)
    assert not any("signal" in k or "return" in k for k in rep)                          # không đo lợi suất theo tín hiệu
