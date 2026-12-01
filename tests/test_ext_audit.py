"""Kiểm toán chi phí + biên độ BTC/vàng (backtest/ext_audit.py) — dữ liệu thử tự tạo."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from backtest import ext_audit as A
from backtest import ext_markets as X

UTC = timezone.utc
BTC, XAU = X.SPECS["BTCUSDT"], X.SPECS["XAUUSD"]


def frame(rows):
    """rows: (start UTC, open, high, low, close[, volume[, spread]])."""
    out = []
    for r in rows:
        d = {"start": r[0], "open": r[1], "high": r[2], "low": r[3], "close": r[4],
             "volume": r[5] if len(r) > 5 else 0}
        if len(r) > 6:
            d["spread_mean"] = r[6]
        out.append(d)
    return pd.DataFrame(out)


def minutes(day: date, n: int, px=100.0, step_bps=0.0, start_h=0, volume=1, spread=None):
    rows, c = [], px
    t0 = datetime(day.year, day.month, day.day, start_h, tzinfo=UTC)
    for i in range(n):
        o = c
        c = o * math.exp(step_bps / 1e4)
        r = (t0 + timedelta(minutes=i), o, max(o, c), min(o, c), c, volume)
        rows.append(r + ((spread,) if spread is not None else ()))
    return rows


# ------------------------------------------------------------------ cửa sổ ----

def test_windows_match_preregistration():
    assert A.WINDOWS["BTCUSDT"]["IS"] == (date(2018, 1, 1), date(2021, 12, 31))
    assert A.WINDOWS["BTCUSDT"]["OOS-B"] == (date(2024, 1, 1), date(2026, 11, 30))
    assert A.WINDOWS["XAUUSD"]["IS"] == (date(2016, 1, 1), date(2020, 12, 31))
    assert A.WINDOWS["XAUUSD"]["OOS-A"] == (date(2021, 1, 1), date(2023, 12, 31))


# ----------------------------------------------------------------- phiên ----

def test_add_session_gold_splits_at_17_new_york():
    df = A.add_session(frame([(datetime(2020, 1, 6, 21, 59, tzinfo=UTC), 1, 1, 1, 1),     # 16:59 EST
                              (datetime(2020, 1, 6, 23, 0, tzinfo=UTC), 1, 1, 1, 1)]), XAU)   # 18:00 EST
    assert df["sday"].tolist() == [date(2020, 1, 6), date(2020, 1, 7)]
    assert df["shour"].tolist() == [23, 1]


def test_add_session_btc_is_utc():
    df = A.add_session(frame([(datetime(2021, 3, 1, 23, 30, tzinfo=UTC), 1, 1, 1, 1)]), BTC)
    assert df["sday"].tolist() == [date(2021, 3, 1)] and df["shour"].tolist() == [23]


# ------------------------------------------------------------------ ngày ----

def test_daily_range_cost_and_ratio_btc():
    rows = minutes(date(2021, 3, 1), 1440, px=100.0)
    rows[10] = (rows[10][0], 100.0, 110.0, 100.0, 100.0, 1)            # đỉnh 110, đáy 100
    d = A.daily_table(A.add_session(frame(rows), BTC), BTC)
    r = d.iloc[0]
    assert r["range_bps"] == pytest.approx(1e4 * math.log(1.1))
    assert r["cost_bps"] == pytest.approx(32.0)
    assert r["cost_over_range_pct"] == pytest.approx(32.0 / (1e4 * math.log(1.1)) * 100)


def test_daily_table_flags_short_days():
    rows = minutes(date(2021, 3, 1), 1440) + minutes(date(2021, 3, 2), 1440) + minutes(date(2021, 3, 3), 300)
    d = A.daily_table(A.add_session(frame(rows), BTC), BTC)
    assert d["short"].tolist() == [False, False, True]


def test_gold_cost_uses_median_price_and_spread():
    rows = minutes(date(2020, 6, 3), 600, px=2000.0, start_h=0, spread=0.30)
    d = A.daily_table(A.add_session(frame(rows), XAU), XAU)
    assert d.iloc[0]["cost_bps"] == pytest.approx(16.0)
    assert d.iloc[0]["spread_median"] == pytest.approx(0.30)


def test_yearly_summary_excludes_short_days():
    rows = minutes(date(2021, 3, 1), 1440, step_bps=1.0) + minutes(date(2021, 3, 2), 100, step_bps=50.0)
    y = A.yearly_summary(A.daily_table(A.add_session(frame(rows), BTC), BTC))
    r = y.loc[2021]
    assert r["days"] == 1 and r["short_days"] == 1
    assert r["adr_bps"] == pytest.approx(1440.0, rel=1e-6)          # 1440 bước × 1 bps


# ------------------------------------------------------------------ kỳ ----

def test_horizon_moves_exact_on_constant_drift_and_skip_gaps():
    rows = minutes(date(2021, 3, 1), 100, step_bps=2.0)
    rows = rows[:50] + rows[60:]                                       # thiếu 10 phút
    m = A.horizon_moves(A.add_session(frame(rows), BTC), [5], cost_bps=32.0)
    r = m.loc[5]
    assert r["rms_bps"] == pytest.approx(10.0) and r["mean_abs_bps"] == pytest.approx(10.0)
    assert r["n"] == (50 - 5) + (40 - 5)                              # không bắc qua chỗ thiếu
    assert r["cost_over_rms"] == pytest.approx(3.2)


def test_horizon_moves_do_not_cross_session_days():
    rows = minutes(date(2021, 3, 1), 1440, step_bps=1.0) + minutes(date(2021, 3, 2), 10, step_bps=1.0)
    m = A.horizon_moves(A.add_session(frame(rows), BTC), [5], cost_bps=32.0)
    assert m.loc[5]["n"] == (1440 - 5) + (10 - 5)


# ------------------------------------------------------------------ giờ ----

def test_hourly_profile_volume_share_and_spread():
    rows = minutes(date(2020, 6, 3), 120, px=2000.0, start_h=13, volume=1, spread=0.2)
    rows = [r if i < 60 else (r[0], r[1], r[2], r[3], r[4], 3, 0.4) for i, r in enumerate(rows)]
    h = A.hourly_profile(A.add_session(frame(rows), XAU), volume_col="volume")
    # 13:00 UTC = 09:00 EDT ⇒ giờ phiên 16; 14:00 UTC ⇒ 17
    assert h.loc[16]["volume_pct"] == pytest.approx(25.0) and h.loc[17]["volume_pct"] == pytest.approx(75.0)
    assert h.loc[16]["spread_median"] == pytest.approx(0.2) and h.loc[17]["spread_median"] == pytest.approx(0.4)


# ------------------------------------------------------------------- CLI ----

def test_cli_runs_on_parquet_store(tmp_path, capsys):
    store = tmp_path / "BTCUSDT"
    store.mkdir()
    for d in (date(2018, 1, 1), date(2018, 1, 2)):
        frame(minutes(d, 1440, px=15000.0, step_bps=0.5)).assign(symbol="BTCUSDT").to_parquet(
            store / f"{d.isoformat()}.parquet")
    frame(minutes(date(2022, 1, 1), 1440)).assign(symbol="BTCUSDT").to_parquet(store / "2022-01-01.parquet")  # OOS
    assert A.main(["--symbol", "BTCUSDT", "--bars", str(store)]) == 0
    out = capsys.readouterr().out
    assert "IS" in out and "2018" in out and "chi phí / biên độ" in out
    assert "2022" not in out.split("Theo năm")[1].split("\n\n")[0]      # OOS không được đọc


def test_load_reads_only_requested_window(tmp_path):
    store = tmp_path / "S"
    store.mkdir()
    for d in (date(2017, 12, 30), date(2018, 1, 1), date(2022, 1, 1)):
        frame(minutes(d, 3)).to_parquet(store / f"{d.isoformat()}.parquet")
    df = A.load_store(store, date(2018, 1, 1), date(2021, 12, 31), BTC)
    assert sorted(set(df["sday"])) == [date(2018, 1, 1)]


def test_load_keeps_gold_sunday_evening_in_first_session(tmp_path):
    store = tmp_path / "XAUUSD"
    store.mkdir()
    frame([(datetime(2015, 12, 31, 23, 30, tzinfo=UTC), 1060, 1061, 1059, 1060)]).to_parquet(store / "2015-12-31.parquet")
    df = A.load_store(store, date(2016, 1, 1), date(2020, 12, 31), XAU)
    assert list(df["sday"]) == [date(2016, 1, 1)]                     # 18:30 ET 31/12 thuộc phiên 01/01


def test_cli_missing_store_explains_instead_of_traceback(tmp_path, capsys):
    assert A.main(["--symbol", "XAUUSD", "--bars", str(tmp_path / "XAUUSD")]) == 1
    out = capsys.readouterr().out
    assert "import_dukascopy_ticks.py" in out and "2016-01-01" in out


def test_cli_gold_uses_provider_volume_and_spread(tmp_path, capsys):
    store = tmp_path / "XAUUSD"
    store.mkdir()
    rows = minutes(date(2016, 1, 4), 600, px=1075.0, step_bps=0.2, start_h=8, spread=0.35)
    frame(rows).assign(symbol="XAUUSD", lp_volume=2.0).to_parquet(store / "2016-01-04.parquet")
    assert A.main(["--symbol", "XAUUSD", "--bars", str(store)]) == 0
    out = capsys.readouterr().out
    assert "khối lượng %" in out and "spread" in out and "2016" in out
