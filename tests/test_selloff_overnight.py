"""Lần thử #15 — đảo chiều qua đêm sau phiên bán tháo (`backtest/selloff_overnight.py`), quy tắc research/log.md 09/12/2026."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from backtest import selloff_overnight as SO

VN = timezone(timedelta(hours=7))


def _days(n, start="2026-03-02"):
    return [d.date() for d in pd.bdate_range(start, periods=n)]


def _daily(days, close=1000.0, rng=10.0):
    return pd.DataFrame({"date": days, "open": [close] * len(days), "high": [close + rng / 2] * len(days),
                         "low": [close - rng / 2] * len(days), "close": [close] * len(days)})


def _mins(day, closes_by_hm):
    ts = [datetime(day.year, day.month, day.day, int(hm[:2]), int(hm[3:]), tzinfo=VN) for hm in closes_by_hm]
    return pd.DataFrame({"ts": pd.to_datetime(ts), "close": list(closes_by_hm.values())})


def _all_mins(days, f1, overrides=None):
    overrides = overrides or {}
    parts = []
    for d in days:
        c = float(f1.set_index("date").loc[d, "close"])
        parts.append(_mins(d, overrides.get(d, {"14:29": c, "14:45": c})))
    return pd.concat(parts, ignore_index=True)


def test_p1429_latest_bar_in_window():
    d = date(2026, 3, 2)
    st = SO.day_stats(_mins(d, {"14:20": 1.0, "14:26": 2.0, "14:28": 3.0, "14:45": 4.0}))
    assert st.loc[d, "p1429"] == 3.0 and st.loc[d, "last_close"] == 4.0
    st2 = SO.day_stats(_mins(d, {"14:20": 1.0, "14:45": 4.0}))
    assert st2.loc[d, "p1429"] != st2.loc[d, "p1429"]           # NaN: không có nến 14:25–14:29


def test_event_uses_1429_price_not_close():
    days = _days(14)
    f1 = _daily(days)
    t = days[11]
    f1.loc[f1["date"] == t, "close"] = 985.0                    # đóng cửa giảm 15 > ADR 10 …
    mins = _all_mins(days, f1, {t: {"14:29": 995.0, "14:45": 985.0}})   # … nhưng 14:29 chỉ giảm 5 ⇒ không sự kiện
    res = SO.events(f1, f1, mins, end=days[-1])
    assert t not in set(res["trades"]["t"])
    mins2 = _all_mins(days, f1, {t: {"14:29": 989.0, "14:45": 985.0}})  # 14:29 giảm 11 ≥ 1,0 × ADR10
    res2 = SO.events(f1, f1, mins2, end=days[-1])
    assert t in set(res2["trades"]["t"])


def test_pnl_open_next_minus_close_minus_cost():
    days = _days(14)
    f1 = _daily(days)
    t = days[11]
    f1.loc[f1["date"] == t, "close"] = 985.0
    f1.loc[f1["date"] == days[12], "open"] = 992.0
    mins = _all_mins(days, f1, {t: {"14:29": 988.0, "14:45": 985.0}})
    tr = SO.events(f1, f1, mins, end=days[-1])["trades"].set_index("t")
    assert tr.loc[t, "pnl_pts"] == pytest.approx(992.0 - 985.0 - SO.ROUND_TRIP_PTS)


def test_adr_uses_ten_prior_sessions_only():
    days = _days(14)
    f1 = _daily(days)
    t = days[11]
    f1.loc[f1["date"] == t, ["high", "low"]] = [1100.0, 900.0]  # biên độ chính ngày t không vào ADR10(t)
    mins = _all_mins(days, f1, {t: {"14:29": 989.0, "14:45": 1000.0}})
    assert t in set(SO.events(f1, f1, mins, end=days[-1])["trades"]["t"])


def test_prev_close_uses_f2m_when_prev_day_is_expiry():
    days = [d.date() for d in pd.bdate_range("2025-12-15", "2026-01-23")]
    f1, f2 = _daily(days), _daily(days, close=1010.0)
    t = date(2026, 1, 16)                                       # 15/01/2026 đáo hạn ⇒ C(t−1) lấy từ F2M = 1010
    mins = _all_mins(days, f1, {t: {"14:29": 999.0, "14:45": 1000.0}})   # so với F1M chỉ −1, so với F2M −11
    assert t in set(SO.events(f1, f2, mins, end=days[-1])["trades"]["t"])


def test_expiry_day_is_skipped():
    days = [d.date() for d in pd.bdate_range("2025-12-15", "2026-01-23")]
    f1 = _daily(days)
    t = date(2026, 1, 15)
    mins = _all_mins(days, f1, {t: {"14:29": 980.0, "14:45": 1000.0}})
    res = SO.events(f1, f1, mins, end=days[-1])
    assert t not in set(res["trades"]["t"]) and res["counts"]["expiry_skipped"] >= 1


def test_last_minute_mismatch_invalidates_day():
    days = _days(14)
    f1 = _daily(days)
    t = days[11]
    mins = _all_mins(days, f1, {t: {"14:29": 980.0, "14:45": 1001.0}})  # lệch đóng ngày 1,0 > 0,5
    res = SO.events(f1, f1, mins, end=days[-1])
    assert t not in set(res["trades"]["t"]) and res["counts"]["close_mismatch"] == 1


def test_missing_minutes_counted():
    days = _days(14)
    f1 = _daily(days)
    mins = _all_mins(days[:-3], f1)
    res = SO.events(f1, f1, mins, end=days[-1])
    assert res["counts"]["no_minutes"] >= 2


def test_end_cut_on_exit_day():
    days = _days(14)
    f1 = _daily(days)
    t = days[12]
    f1.loc[f1["date"] == t, "close"] = 985.0
    mins = _all_mins(days, f1, {t: {"14:29": 988.0, "14:45": 985.0}})
    assert t not in set(SO.events(f1, f1, mins, end=days[12])["trades"]["t"])   # ATO t+1 sau ngày cuối


def test_status_min_sample():
    assert SO.status(n=149, mean=1.0, p=0.0001, n_trials=15)["label"] == SO.CHUA_DU
    assert SO.status(n=200, mean=1.0, p=0.0001, n_trials=15)["label"] == SO.CO
    assert SO.status(n=200, mean=1.0, p=0.01, n_trials=15)["label"] == SO.KHONG
