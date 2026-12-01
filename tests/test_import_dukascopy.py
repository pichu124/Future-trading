"""Bộ nhập tick bid/ask Dukascopy (scripts/import_dukascopy_ticks.py) — file .bi5 thử tự tạo, không gọi mạng."""
from __future__ import annotations

import lzma
import struct
from datetime import date, datetime, timezone

import pandas as pd
import pytest

import scripts.import_dukascopy_ticks as D

UTC = timezone.utc
H = datetime(2020, 6, 3, 14, tzinfo=UTC)


def _bi5(records) -> bytes:
    """records: (ms_offset, ask, bid, ask_vol, bid_vol) theo giá đã chia ⇒ đóng gói như Dukascopy (×1000 với XAUUSD)."""
    raw = b"".join(struct.pack(">IIIff", ms, round(a * 1000), round(b * 1000), av, bv) for ms, a, b, av, bv in records)
    return lzma.compress(raw, format=lzma.FORMAT_ALONE)


# --------------------------------------------------------------------- decode ----

def test_decode_ticks_with_utc_timestamps_and_divisor():
    t = D.decode_bi5(_bi5([(0, 1730.25, 1730.05, 1.5, 2.0), (61_500, 1731.0, 1730.8, 0.5, 0.5)]), H, "XAUUSD")
    assert t[0] == (H, 1730.05, 1730.25, 2.0, 1.5)              # (ts, bid, ask, bid_vol, ask_vol)
    assert t[1][0] == datetime(2020, 6, 3, 14, 1, 1, 500000, tzinfo=UTC)


def test_decode_empty_hour_is_no_ticks():
    assert D.decode_bi5(b"", H, "XAUUSD") == []


def test_decode_rejects_price_outside_sane_range():
    # sai hệ số chia (vd 1e5 của cặp tiền) ⇒ giá vàng 17,30 ⇒ dừng, không ghi số sai
    with pytest.raises(D.ImportError_):
        D.decode_bi5(_bi5([(0, 1730.25, 1730.05, 1, 1)]), H, "XAUUSD", divisor=100_000)


def test_decode_unknown_symbol_needs_explicit_divisor():
    with pytest.raises(D.ImportError_):
        D.decode_bi5(_bi5([(0, 1.1, 1.0, 1, 1)]), H, "EURPLN")


def test_decode_rejects_truncated_payload():
    with pytest.raises(D.ImportError_):
        D.decode_bi5(lzma.compress(b"\x00" * 19, format=lzma.FORMAT_ALONE), H, "XAUUSD")


# ------------------------------------------------------------------------ url ----

def test_hour_url_uses_zero_based_month():
    assert D.hour_url("XAUUSD", datetime(2020, 1, 5, 7, tzinfo=UTC)) == \
        "https://datafeed.dukascopy.com/datafeed/XAUUSD/2020/00/05/07h_ticks.bi5"
    assert D.hour_url("XAUUSD", datetime(2020, 12, 31, 23, tzinfo=UTC)).endswith("/2020/11/31/23h_ticks.bi5")


# ----------------------------------------------------------------------- bars ----

def test_ticks_to_minute_bars_mid_ohlc_and_spread():
    ticks = [(H.replace(second=1), 100.0, 100.4, 1, 1),        # mid 100.2, spread 0.4
             (H.replace(second=30), 101.0, 101.2, 1, 1),       # mid 101.1, spread 0.2
             (H.replace(second=59), 99.0, 99.6, 1, 1),         # mid 99.3,  spread 0.6
             (H.replace(minute=1, second=0), 100.0, 100.2, 1, 1)]
    bars = D.ticks_to_bars(ticks, "XAUUSD")
    assert len(bars) == 2
    b = bars[0]
    assert b["start"] == H and (b["open"], b["high"], b["low"], b["close"]) == pytest.approx((100.2, 101.1, 99.3, 99.3))
    assert b["spread_mean"] == pytest.approx(0.4) and b["spread_max"] == pytest.approx(0.6)
    assert (b["bid_close"], b["ask_close"], b["n_ticks"]) == (99.0, 99.6, 3)
    assert bars[1]["n_ticks"] == 1


def test_crossed_quotes_are_dropped_and_counted():
    ticks = [(H, 100.0, 100.2, 1, 1), (H.replace(second=5), 100.5, 100.1, 1, 1)]    # ask < bid
    stats = {}
    bars = D.ticks_to_bars(ticks, "XAUUSD", stats)
    assert bars[0]["n_ticks"] == 1 and stats["crossed"] == 1


# ------------------------------------------------------------------- download ----

def test_download_day_caches_hours_and_empty_hours(tmp_path):
    calls = []

    def fetch(url):
        calls.append(url)
        return _bi5([(0, 1730.25, 1730.05, 1, 1)]) if url.endswith("/14h_ticks.bi5") else b""

    rep = D.download_day("XAUUSD", date(2020, 6, 3), tmp_path, fetch, sleep_s=0)
    assert rep == {"downloaded": 24, "cached": 0}
    assert (tmp_path / "XAUUSD" / "2020" / "06" / "03" / "14h_ticks.bi5").stat().st_size > 0
    assert (tmp_path / "XAUUSD" / "2020" / "06" / "03" / "13h_ticks.bi5").stat().st_size == 0   # giờ trống cũng lưu
    assert D.download_day("XAUUSD", date(2020, 6, 3), tmp_path, fetch, sleep_s=0) == {"downloaded": 0, "cached": 24}
    assert len(calls) == 24


def test_download_failure_leaves_no_partial_file(tmp_path):
    def fetch(url):
        raise OSError("timeout")

    with pytest.raises(OSError):
        D.download_day("XAUUSD", date(2020, 6, 3), tmp_path, fetch, sleep_s=0)
    assert not list((tmp_path).rglob("*.bi5"))


def test_saturday_is_skipped_without_requests(tmp_path):
    calls = []
    rep = D.download_day("XAUUSD", date(2020, 6, 6), tmp_path, lambda u: calls.append(u) or b"", sleep_s=0)
    assert rep == {"downloaded": 0, "cached": 0, "skipped": "saturday"} and calls == []


# --------------------------------------------------------------------- import ----

def test_import_day_writes_bars_loadable_by_backtest(tmp_path):
    from backtest.engine import load_bars_parquet
    raw, out = tmp_path / "raw", tmp_path / "out"
    d = raw / "XAUUSD" / "2020" / "06" / "03"
    d.mkdir(parents=True)
    for h in range(24):
        (d / f"{h:02d}h_ticks.bi5").write_bytes(
            _bi5([(0, 1730.25, 1730.05, 1, 1), (30_000, 1730.45, 1730.25, 1, 1)]) if h in (14, 15) else b"")
    rep = D.import_day(raw, out, "XAUUSD", date(2020, 6, 3))
    assert rep == {"bars": 2, "ticks": 4, "crossed": 0, "missing_hours": 0}
    f = out / "ohlc1m" / "XAUUSD" / "2020-06-03.parquet"
    df = pd.read_parquet(f)
    assert set(df["source"]) == {"dukascopy"} and not df["volume_reliable"].any() and set(df["volume"]) == {0}
    bars, skipped = load_bars_parquet(out / "ohlc1m")
    assert skipped == 0 and [b.start.hour for b in bars] == [14, 15]


def test_import_day_counts_missing_cache_files(tmp_path):
    raw, out = tmp_path / "raw", tmp_path / "out"
    d = raw / "XAUUSD" / "2020" / "06" / "03"
    d.mkdir(parents=True)
    (d / "14h_ticks.bi5").write_bytes(_bi5([(0, 1730.25, 1730.05, 1, 1)]))
    rep = D.import_day(raw, out, "XAUUSD", date(2020, 6, 3))
    assert rep["missing_hours"] == 23 and rep["bars"] == 1
