"""Bộ nhập nến 1 phút BID/ASK theo ngày của Dukascopy (scripts/import_dukascopy_candles.py) — file thử tự tạo."""
from __future__ import annotations

import lzma
import struct
from datetime import date, datetime, timezone

import pandas as pd
import pytest

import scripts.import_dukascopy_candles as C

UTC = timezone.utc
DAY = date(2020, 6, 3)


def _bi5(rows) -> bytes:
    """rows: (giây từ đầu ngày, open, close, low, high, volume) theo giá đã chia ⇒ đóng gói ×1000."""
    raw = b"".join(struct.pack(">IIIIIf", t, round(o * 1000), round(c * 1000), round(lo * 1000), round(h * 1000), v)
                   for t, o, c, lo, h, v in rows)
    return lzma.compress(raw, format=lzma.FORMAT_ALONE)


def test_day_url_zero_based_month_and_side():
    assert C.day_url("XAUUSD", date(2020, 1, 5), "BID") == \
        "https://datafeed.dukascopy.com/datafeed/XAUUSD/2020/00/05/BID_candles_min_1.bi5"
    assert C.day_url("XAUUSD", date(2020, 12, 31), "ASK").endswith("/2020/11/31/ASK_candles_min_1.bi5")


def test_decode_candles_order_open_close_low_high():
    rows = C.decode_candles(_bi5([(0, 1730.0, 1731.0, 1729.5, 1731.5, 2.0), (60, 1731.0, 1730.2, 1730.0, 1731.2, 1.0)]),
                            DAY, "XAUUSD")
    assert rows[0] == (datetime(2020, 6, 3, 0, 0, tzinfo=UTC), 1730.0, 1731.5, 1729.5, 1731.0, 2.0)   # (ts, o, h, l, c, v)
    assert rows[1][0] == datetime(2020, 6, 3, 0, 1, tzinfo=UTC)


def test_decode_rejects_wrong_field_order():
    # nếu thật ra là o,h,l,c thì cột "low" sẽ > close ở nhiều phút ⇒ dừng
    bad = _bi5([(0, 1730.0, 1729.0, 1731.5, 1728.0, 1.0)])          # "low" 1731,5 > open
    with pytest.raises(C.ImportError_):
        C.decode_candles(bad, DAY, "XAUUSD")


def test_decode_rejects_insane_price():
    with pytest.raises(C.ImportError_):
        C.decode_candles(_bi5([(0, 1730.0, 1731.0, 1729.5, 1731.5, 1.0)]), DAY, "XAUUSD", divisor=100_000)


def test_decode_empty_is_empty():
    assert C.decode_candles(b"", DAY, "XAUUSD") == []


def test_merge_bid_ask_into_mid_bars_with_spread_and_drops_flat_minutes():
    t0 = datetime(2020, 6, 3, 13, 0, tzinfo=UTC)
    bid = [(t0, 100.0, 101.0, 99.0, 100.5, 3.0), (t0.replace(minute=1), 100.5, 100.5, 100.5, 100.5, 0.0)]
    ask = [(t0, 100.4, 101.4, 99.4, 100.9, 2.0), (t0.replace(minute=1), 100.9, 100.9, 100.9, 100.9, 0.0)]
    bars = C.merge_sides(bid, ask, "XAUUSD")
    assert len(bars) == 1                                               # phút không có giao dịch (volume 0) bị bỏ
    b = bars[0]
    assert b["start"] == t0 and (b["open"], b["high"], b["low"], b["close"]) == pytest.approx((100.2, 101.2, 99.2, 100.7))
    assert (b["bid_close"], b["ask_close"]) == (100.5, 100.9)
    assert b["spread_mean"] == pytest.approx(0.4) and b["spread_max"] == pytest.approx(0.4)
    assert b["lp_volume"] == pytest.approx(5.0)


def test_merge_requires_both_sides_and_skips_crossed():
    t0 = datetime(2020, 6, 3, 13, 0, tzinfo=UTC)
    bid = [(t0, 100.0, 100.0, 100.0, 100.0, 1.0), (t0.replace(minute=1), 100.0, 100.0, 100.0, 100.0, 1.0)]
    ask = [(t0.replace(minute=1), 99.0, 99.0, 99.0, 99.0, 1.0)]        # phút 0 thiếu ask; phút 1 ask < bid
    stats = {}
    assert C.merge_sides(bid, ask, "XAUUSD", stats) == [] and stats == {"one_side": 1, "crossed": 1}


def test_download_with_workers_caches_and_reports_failures(tmp_path):
    calls = []

    def fetch(url):
        calls.append(url)
        if url.endswith("/2020/05/05/ASK_candles_min_1.bi5"):      # tháng 0–11 ⇒ tháng 6 là "05"
            raise OSError("timeout")
        return b""
    rep = C.download_range("XAUUSD", date(2020, 6, 3), date(2020, 6, 6), tmp_path, fetch, workers=3)
    # 03, 04, 05 (thứ Bảy 06 bỏ qua) × 2 phía = 6 yêu cầu; 05/ASK lỗi
    assert rep["downloaded"] == 5 and len(rep["failed"]) == 1 and len(calls) == 6
    assert not (tmp_path / "XAUUSD" / "2020" / "06" / "05" / "ASK_candles_min_1.bi5").exists()
    calls.clear()
    rep2 = C.download_range("XAUUSD", date(2020, 6, 3), date(2020, 6, 6), tmp_path, lambda u: calls.append(u) or b"",
                            workers=2)
    assert rep2["downloaded"] == 1 and rep2["cached"] == 5 and calls == [C.day_url("XAUUSD", date(2020, 6, 5), "ASK")]


def test_import_writes_day_file_loadable_by_audit(tmp_path):
    from backtest import ext_audit as A
    from backtest.ext_markets import SPECS
    raw, out = tmp_path / "raw", tmp_path / "out"
    d = raw / "XAUUSD" / "2020" / "06" / "03"
    d.mkdir(parents=True)
    rows = [(13 * 3600 + 60 * i, 1730.0 + i, 1730.5 + i, 1729.8 + i, 1730.9 + i, 1.0) for i in range(3)]
    (d / "BID_candles_min_1.bi5").write_bytes(_bi5(rows))
    (d / "ASK_candles_min_1.bi5").write_bytes(_bi5([(t, o + .3, c + .3, lo + .3, h + .3, v) for t, o, c, lo, h, v in rows]))
    rep = C.import_day(raw, out, "XAUUSD", DAY)
    assert rep["bars"] == 3 and rep["missing_sides"] == 0
    df = pd.read_parquet(out / "ohlc1m" / "XAUUSD" / "2020-06-03.parquet")
    assert set(df["source"]) == {"dukascopy_m1"} and not df["volume_reliable"].any()
    assert df["spread_mean"].tolist() == pytest.approx([0.3, 0.3, 0.3])
    store = A.load_store(out / "ohlc1m" / "XAUUSD", date(2020, 6, 3), date(2020, 6, 3), SPECS["XAUUSD"])
    assert len(store) == 3


def test_import_day_missing_side_writes_nothing(tmp_path):
    raw, out = tmp_path / "raw", tmp_path / "out"
    d = raw / "XAUUSD" / "2020" / "06" / "03"
    d.mkdir(parents=True)
    (d / "BID_candles_min_1.bi5").write_bytes(_bi5([(0, 1730.0, 1730.0, 1730.0, 1730.0, 1.0)]))
    rep = C.import_day(raw, out, "XAUUSD", DAY)
    assert rep == {"bars": 0, "missing_sides": 1, "one_side": 0, "crossed": 0}
    assert not (out / "ohlc1m").exists()


def test_main_end_to_end_reports_and_exit_code(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(C, "http_fetch", lambda url, *a, **k: b"")
    code = C.main(["--from", "2020-06-01", "--to", "2020-06-02", "--raw", str(tmp_path / "raw"),
                   "--out", str(tmp_path / "out"), "--workers", "2"])
    assert code == 0 and "xong" in capsys.readouterr().out
