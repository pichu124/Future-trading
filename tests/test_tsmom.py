"""#13 — theo xu hướng đa thị trường (`backtest/tsmom.py`). Viết TRƯỚC khi implement; quy tắc lấy nguyên đăng ký
trong `research/log.md` (mục 2026-12-03 — #13). Không test nào được phép "chỉnh" tham số."""
from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from backtest import tsmom as T


def market(dates, closes, opens=None, half_spread=0.0):
    closes = np.asarray(closes, dtype=float)
    opens = closes.copy() if opens is None else np.asarray(opens, dtype=float)
    return pd.DataFrame({"date": list(dates), "open": opens, "close": closes,
                         "bid_open": opens - half_spread, "ask_open": opens + half_spread})


def trend(n, start="2003-01-01", g=0.0005, wiggle=0.004, p0=100.0, seed=1):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start, periods=n).date
    r = g + wiggle * rng.choice([-1.0, 1.0], size=n)
    return dates, p0 * np.exp(np.cumsum(r))


# ------------------------------------------------------------------ đăng ký ----

def test_rules_are_the_registered_values():
    r = T.RULES
    assert (r.target_vol, r.gross_cap, r.ann_days, r.commission, r.financing, r.min_returns) == \
        (0.40, 5.0, 261, 0.00005, 0.025, 60)
    assert r.delta == pytest.approx(60 / 61)
    assert T.PAPER_EQUITY == 100_000
    assert set(T.USD_BASE) == {"USDJPY", "USDCAD", "USDCHF"}
    with pytest.raises(Exception):
        r.target_vol = 0.5                                                     # đóng băng


def test_month_ends_excludes_an_unfinished_last_month():
    d = pd.bdate_range("2026-10-01", "2026-12-02").date
    assert T.month_ends(list(d)) == [date(2026, 10, 30), date(2026, 11, 30)]
    d2 = pd.bdate_range("2026-10-01", "2026-11-30").date                       # dữ liệu dừng đúng phiên cuối tháng
    assert T.month_ends(list(d2))[-1] == date(2026, 11, 30)


# ------------------------------------------------------------------- tín hiệu ----

def test_r12_uses_last_session_on_or_before_twelve_months_back():
    dates = pd.bdate_range("2020-01-01", "2021-03-31").date
    closes = np.linspace(100, 130, len(dates))
    s = pd.Series(closes, index=list(dates))
    t = date(2021, 3, 31)
    i_s = max(i for i, d in enumerate(dates) if d <= date(2020, 3, 31))
    assert T.r12(s, t) == pytest.approx(math.log(closes[-1] / closes[i_s]))
    assert T.r12(s, date(2020, 12, 30)) is None                                # chưa đủ 12 tháng


def test_ewma_vol_annualised_and_needs_sixty_returns():
    r = np.array([0.01, -0.01] * 40)
    assert T.ewma_vol(r) == pytest.approx(0.01 * math.sqrt(261))
    assert T.ewma_vol(r[:59]) is None


def test_ewma_vol_weights_recent_returns_more():
    old_calm = np.r_[np.full(200, 0.002), np.full(20, 0.03)]
    assert T.ewma_vol(old_calm) > T.ewma_vol(np.r_[np.full(20, 0.03), np.full(200, 0.002)])


# ------------------------------------------------------------------- định cỡ ----

def test_targets_inverse_vol_split_over_active_markets():
    d1, up = trend(400, g=0.002, wiggle=0.01, seed=1)                          # σ ≈ 16 % ⇒ chưa chạm trần 5×
    d2, dn = trend(400, g=-0.002, wiggle=0.01, seed=2)
    panel = {"XAUUSD": market(d1, up), "EURUSD": market(d2, dn / 100)}
    t = T.month_ends(list(d1))[-1]
    tg = T.targets(panel, t, equity=100_000)
    assert tg["XAUUSD"]["dir"] == 1 and tg["EURUSD"]["dir"] == -1
    for sym, x in tg.items():
        assert x["usd"] == pytest.approx(100_000 * x["dir"] * (0.40 / x["sigma"]) / 2)


def test_gross_cap_scales_everything_to_five_times_equity():
    d, up = trend(400, g=0.0005, wiggle=0.0004)                                 # σ ≈ 0,6 % năm ⇒ đòn bẩy khổng lồ
    panel = {"XAUUSD": market(d, up), "BRENTCMDUSD": market(d, up * 0.7)}
    tg = T.targets(panel, T.month_ends(list(d))[-1], equity=100_000)
    assert sum(abs(x["usd"]) for x in tg.values()) == pytest.approx(500_000)


def test_market_needs_twelve_months_and_sixty_returns():
    d, up = trend(400)
    short = market(d[-200:], up[-200:])
    tg = T.targets({"XAUUSD": market(d, up), "GBPUSD": short}, T.month_ends(list(d))[-1], equity=100_000)
    assert "GBPUSD" not in tg or tg["GBPUSD"]["usd"] == 0


def test_targets_use_no_information_after_the_signal_close():
    d, up = trend(400)
    t = T.month_ends(list(d))[-2]
    panel = {"XAUUSD": market(d, up)}
    up2 = up.copy()
    up2[[i for i, x in enumerate(d) if x > t]] *= 3.0
    assert T.targets(panel, t, 100_000) == T.targets({"XAUUSD": market(d, up2)}, t, 100_000)


# ------------------------------------------------------------------ mô phỏng ----

def _flat_then(dates, before, after, t):
    return np.array([before if x <= t else after for x in dates], dtype=float)


def test_fill_at_next_open_ask_with_spread_and_commission():
    d, up = trend(400, g=0.001)
    t = T.month_ends(list(d))[-2]
    k = list(d).index(t) + 1                                                    # phiên khớp
    opens = up.copy()
    panel = {"XAUUSD": market(d, up, opens=opens, half_spread=0.05)}
    res = T.simulate(panel, start=d[k], end=d[k])
    tg = T.targets(panel, t, T.PAPER_EQUITY)["XAUUSD"]
    q = tg["usd"] / opens[k]
    expect = q * (up[k] - opens[k]) - q * 0.05 - T.RULES.commission * abs(q) * opens[k]
    row = res.daily.iloc[0]
    assert row["pnl"] == pytest.approx(expect, rel=1e-9)
    assert row["spread_cost"] == pytest.approx(q * 0.05) and row["commission"] > 0


def test_usd_base_pair_pnl_is_converted_at_the_close():
    d, up = trend(400, g=0.001, p0=100.0)
    t = T.month_ends(list(d))[-2]
    k = list(d).index(t) + 1
    panel = {"USDJPY": market(d, up)}
    res = T.simulate(panel, start=d[k], end=d[k + 1])
    q = T.targets(panel, t, T.PAPER_EQUITY)["USDJPY"]["usd"]                    # đơn vị = USD
    day2 = res.daily.iloc[1]
    fin = T.RULES.financing * abs(q) * (d[k + 1] - d[k]).days / 365
    assert day2["pnl"] == pytest.approx(q * (up[k + 1] - up[k]) / up[k + 1] - fin, rel=1e-9)


def test_financing_counts_calendar_days_friday_to_monday_is_three():
    d, up = trend(400, g=0.001)
    panel = {"XAUUSD": market(d, up)}
    ends = T.month_ends(list(d))
    res = T.simulate(panel, start=ends[-3], end=d[-1])
    daily = res.daily
    mondays = daily[[pd.Timestamp(x).weekday() == 0 for x in daily.index]]
    tuesdays = daily[[pd.Timestamp(x).weekday() == 1 for x in daily.index]]
    r_mon = (mondays["financing"] / mondays["gross_prev"]).dropna()
    r_tue = (tuesdays["financing"] / tuesdays["gross_prev"]).dropna()
    assert r_mon.iloc[-1] == pytest.approx(3 * r_tue.iloc[-1])


def test_simulation_equity_identity():
    d, up = trend(700, g=0.0008)
    d2, dn = trend(700, g=-0.0008, p0=1.2, seed=3)
    panel = {"XAUUSD": market(d, up, half_spread=0.02), "EURUSD": market(d2, dn, half_spread=0.00005)}
    res = T.simulate(panel, start=date(2004, 1, 1), end=d[-1])
    daily = res.daily
    assert daily["equity"].iloc[-1] == pytest.approx(T.PAPER_EQUITY + daily["pnl"].sum())
    assert res.contrib.sum(axis=1).to_numpy() == pytest.approx(daily["ret"].to_numpy() + daily["cost_ret"].to_numpy())


def test_describe_splits_pre_and_post_publication():
    d, up = trend(3000, g=0.0004, start="2003-01-01")
    res = T.simulate({"XAUUSD": market(d, up, half_spread=0.02)}, start=date(2004, 1, 1), end=d[-1])
    rep = T.describe(res, n_sim=500)
    assert set(rep["periods"]) == {"2004–2012", "2013–"} and rep["full"]["n_days"] == len(res.daily)
    for k in ("cagr", "vol", "sharpe", "max_dd", "p", "turnover", "cost_share", "financing_year", "spread_year",
              "commission_year", "gross_ret_year", "avg_gross_lev"):
        assert k in rep["full"]
    assert "XAUUSD" in rep["by_market"] and rep["by_year"]


def test_orders_sheet_lists_pending_targets(capsys):
    d, up = trend(400, g=0.001)
    d = list(d)
    t = T.month_ends(d)[-1]
    panel = {"XAUUSD": market(d[: d.index(t) + 1], up[: d.index(t) + 1])}
    sheet = T.orders(panel, paper_start=date(2003, 6, 1))
    assert sheet["signal_date"] == t and sheet["rows"][0]["symbol"] == "XAUUSD"
    assert sheet["rows"][0]["side"] == "MUA" and not sheet["preview"]
    early = T.orders(panel, paper_start=date(2030, 1, 1))
    assert early["preview"] and "XEM TRƯỚC" in T.render_orders(early)


def test_market_listed_later_does_not_poison_the_portfolio():
    # dữ liệu thật: Brent CFD chỉ có giá từ 12/2010 ⇒ trước đó cột giá là NaN trên lịch chung
    d, up = trend(1500, g=0.0006)
    late = market(d[900:], up[900:] * 0.8)
    res = T.simulate({"XAUUSD": market(d, up), "BRENTCMDUSD": late}, start=date(2004, 1, 1), end=d[-1])
    assert np.isfinite(res.daily[["pnl", "equity", "gross_prev", "financing"]].to_numpy()).all()
    assert (res.contrib["BRENTCMDUSD"].abs() > 0).any()
