"""Nhập nến NGÀY BID/ASK Dukascopy cho #13 (`scripts/import_dukascopy_daily.py`) — viết TRƯỚC khi implement.

Định dạng file năm `<SYM>/<YYYY>/{BID,ASK}_candles_day_1.bi5` (LZMA, bản ghi 24 byte big-endian):
giây tính từ 00:00 UTC ngày 01/01 của năm, open, close, low, high (số nguyên ÷ hệ số), volume (float).
Kiểm 03/12/2026 trên LIGHTCMDUSD 2020: 366 bản ghi (mọi ngày lịch, kể cả cuối tuần), bước 86.400 giây.
"""
from __future__ import annotations

import lzma
import struct
from datetime import date

import pandas as pd
import pytest

from scripts import import_dukascopy_daily as D

REC = struct.Struct(">IIIIIf")


def blob(rows, divisor=100000):
    """rows: (ngày trong năm 0-based, open, close, low, high, volume) theo giá thật."""
    raw = b"".join(REC.pack(k * 86400, round(o * divisor), round(c * divisor), round(lo * divisor),
                            round(hi * divisor), v) for k, o, c, lo, hi, v in rows)
    return lzma.compress(raw, format=lzma.FORMAT_ALONE)


def test_universe_is_the_registered_ten():
    assert set(D.UNIVERSE) == {"XAUUSD", "BRENTCMDUSD", "LIGHTCMDUSD", "EURUSD", "GBPUSD", "USDJPY", "AUDUSD",
                               "USDCAD", "USDCHF", "NZDUSD"}
    assert D.UNIVERSE["USDJPY"].divisor == 1000 and D.UNIVERSE["EURUSD"].divisor == 100000
    assert D.UNIVERSE["XAUUSD"].divisor == 1000 and D.UNIVERSE["LIGHTCMDUSD"].divisor == 1000


def test_year_url():
    assert D.year_url("EURUSD", 2020, "ASK") == \
        "https://datafeed.dukascopy.com/datafeed/EURUSD/2020/ASK_candles_day_1.bi5"


def test_decode_year_dates_from_seconds_since_new_year():
    b = blob([(0, 1.1, 1.2, 1.0, 1.3, 5.0), (31, 1.2, 1.1, 1.05, 1.25, 7.0)])
    rows = D.decode_year(b, 2020, "EURUSD")
    assert [r[0] for r in rows] == [date(2020, 1, 1), date(2020, 2, 1)]
    assert rows[0][1:5] == pytest.approx((1.1, 1.3, 1.0, 1.2))                         # open, high, low, close


def test_decode_rejects_bad_divisor_and_drops_broken_bars():
    with pytest.raises(D.DataError):
        D.decode_year(blob([(0, 1.1, 1.2, 1.0, 1.3, 1.0)], divisor=1000), 2020, "EURUSD")   # 0,0011 ngoài khoảng
    stats = {}                                                                          # low > open 13 % ⇒ bỏ ngày
    assert D.decode_year(blob([(0, 1.1, 1.2, 1.25, 1.3, 1.0), (1, 1.1, 1.2, 1.0, 1.3, 1.0)]), 2020, "EURUSD",
                         stats)[0][0] == date(2020, 1, 2)
    assert stats["ohlc_dropped"] == 1 and stats["dropped_days"] == [date(2020, 1, 1)]


def test_decode_non_lzma_server_page_is_an_error():
    with pytest.raises(D.DataError):
        D.decode_year(b"<html><body><h1>503 Service Unavailable</h1></body></html>", 2020, "EURUSD")


def test_merge_drops_weekends_and_empty_days_and_keeps_bid_ask():
    # 2020-01-03 thứ Sáu (k=2), 01-04 thứ Bảy (k=3), 01-05 Chủ nhật (k=4), 01-06 thứ Hai (k=5), 01-07 không báo giá
    bid = D.decode_year(blob([(2, 1.10, 1.11, 1.09, 1.12, 9), (3, 1.11, 1.11, 1.11, 1.11, 0),
                              (4, 1.11, 1.12, 1.10, 1.12, 2), (5, 1.12, 1.13, 1.11, 1.14, 9),
                              (6, 1.13, 1.13, 1.13, 1.13, 0)]), 2020, "EURUSD")
    ask = D.decode_year(blob([(2, 1.1002, 1.1102, 1.0902, 1.1202, 9), (3, 1.1102, 1.1102, 1.1102, 1.1102, 0),
                              (4, 1.1102, 1.1202, 1.1002, 1.1202, 2), (5, 1.1202, 1.1302, 1.1102, 1.1402, 9),
                              (6, 1.1302, 1.1302, 1.1302, 1.1302, 0)]), 2020, "EURUSD")
    df = D.merge_sides(bid, ask, "EURUSD")
    assert list(df["date"]) == [date(2020, 1, 3), date(2020, 1, 6)]
    r = df.iloc[0]
    assert r["bid_open"] == pytest.approx(1.10) and r["ask_open"] == pytest.approx(1.1002)
    assert r["close"] == pytest.approx((1.11 + 1.1102) / 2) and r["spread_close"] == pytest.approx(0.0002)


def test_merge_counts_crossed_quotes():
    bid = D.decode_year(blob([(2, 1.10, 1.11, 1.09, 1.12, 9)]), 2020, "EURUSD")
    ask = D.decode_year(blob([(2, 1.0999, 1.1099, 1.0899, 1.1199, 9)]), 2020, "EURUSD")
    stats = {}
    assert D.merge_sides(bid, ask, "EURUSD", stats).empty and stats["crossed"] == 1


def test_jump_report_flags_large_moves():
    closes = [100.0 * (1.001 ** k) for k in range(200)]
    closes[150] *= 1.30                                                                 # nhảy 30 % một ngày
    df = pd.DataFrame({"date": pd.bdate_range("2020-01-01", periods=200).date, "close": closes})
    jumps = D.jump_report(df, k_sigma=8.0)
    assert [j["date"] for j in jumps][:1] == [df["date"].iloc[150]]


def test_cli_downloads_imports_and_writes_one_file_per_symbol(tmp_path, capsys):
    def fake_fetch(url):
        side = "ASK" if "/ASK_" in url else "BID"
        add = 0.0002 if side == "ASK" else 0.0
        return blob([(k, 1.1 + add, 1.1 + add, 1.1 + add - 0.01, 1.1 + add + 0.01, 3.0) for k in range(366)])
    assert D.main(["--symbols", "EURUSD", "--from-year", "2020", "--to-year", "2020", "--out", str(tmp_path)],
                  fetch=fake_fetch, sleep=lambda s: None) == 0
    df = pd.read_parquet(tmp_path / "daily" / "EURUSD.parquet")
    assert len(df) == 262 and df["date"].min() == date(2020, 1, 1)                     # 262 ngày thứ Hai–Sáu năm 2020
    assert "EURUSD" in capsys.readouterr().out


def test_cli_reports_server_failures_without_writing_garbage(tmp_path, capsys):
    def busy(url):
        return b"<html>503 Service Unavailable</html>"
    assert D.main(["--symbols", "EURUSD", "--from-year", "2020", "--to-year", "2020", "--out", str(tmp_path)],
                  fetch=busy, sleep=lambda s: None) == 1
    assert not (tmp_path / "daily" / "EURUSD.parquet").exists()


def test_tiny_ohlc_inconsistency_is_widened_and_counted():
    # dữ liệu thật AUDUSD 2003: close thấp hơn low 1 pip ⇒ nới low, đếm, không dừng cả năm
    stats = {}
    rows = D.decode_year(blob([(0, 0.5911, 0.5874, 0.5875, 0.5931, 1.0)]), 2020, "AUDUSD", stats)
    assert rows[0][3] == pytest.approx(0.5874) and rows[0][4] == pytest.approx(0.5874)
    assert stats["ohlc_widened"] == 1


# ---- năm hiện tại: chưa có file năm ⇒ ghép từ nến GIỜ theo tháng (tháng đánh số từ 0) + nến PHÚT cho tháng đang chạy.
# Kiểm 03/12/2026: EURUSD/2026/BID_candles_day_1 404; …/2026/10/BID_candles_hour_1 (tháng 11) 200;
# …/2026/11/BID_candles_hour_1 (tháng 12) 404; …/2026/11/01/BID_candles_min_1 (01/12) 200. Gộp nến giờ 06/2025 theo
# ngày UTC khớp đúng open/close/volume của file năm 2025.

def test_month_and_day_urls_are_zero_based_months():
    assert D.month_url("EURUSD", 2026, 10, "BID") == \
        "https://datafeed.dukascopy.com/datafeed/EURUSD/2026/10/BID_candles_hour_1.bi5"
    assert D.day_url("EURUSD", 2026, 11, 1, "ASK") == \
        "https://datafeed.dukascopy.com/datafeed/EURUSD/2026/11/01/ASK_candles_min_1.bi5"


def test_aggregate_days_from_hour_records():
    b = lzma.compress(b"".join(REC.pack(h * 3600, 110000 + h, 110001 + h, 109990 + h, 110020 + h, 1.0)
                               for h in range(48)), format=lzma.FORMAT_ALONE)
    rows = D.decode_intraday(b, date(2026, 1, 1), "EURUSD")
    assert [r[0] for r in rows] == [date(2026, 1, 1), date(2026, 1, 2)]
    d1 = rows[0]
    assert d1[1:] == pytest.approx((1.1, 1.10043, 1.0999, 1.10024, 24.0))              # o, h, l, c, vol


def test_current_year_built_from_hour_months_and_minute_days(tmp_path):
    def fetch(url):
        add = 0.0002 if "/ASK_" in url else 0.0
        p = round((1.1 + add) * 100000)
        if url.endswith("_candles_day_1.bi5"):
            return b""                                                                  # 404: chưa có file năm
        if url.endswith("_candles_hour_1.bi5"):
            m0 = int(url.split("/")[-2])
            if m0 >= 2:
                return b""                                                              # tháng 3 chưa đóng
            n = 31 if m0 == 0 else 28
            return lzma.compress(b"".join(REC.pack(h * 3600, p, p, p - 100, p + 100, 1.0) for h in range(24 * n)),
                                 format=lzma.FORMAT_ALONE)
        return lzma.compress(b"".join(REC.pack(m * 60, p, p, p - 50, p + 50, 1.0) for m in range(1440)),
                             format=lzma.FORMAT_ALONE)
    assert D.main(["--symbols", "EURUSD", "--from-year", "2026", "--to-year", "2026", "--out", str(tmp_path)],
                  fetch=fetch, sleep=lambda s: None, today=date(2026, 3, 4)) == 0
    df = pd.read_parquet(tmp_path / "daily" / "EURUSD.parquet")
    assert len(df) == 22 + 20 + 2 and df["date"].max() == date(2026, 3, 3)            # hôm nay (04/03) chưa đóng


# ------------------------------------------------- tải từ tốn (04/12: máy chủ chặn khi tải dồn dập) ----

def _eur_blob(url):
    add = 0.0002 if "/ASK_" in url else 0.0
    return blob([(k, 1.1 + add, 1.1 + add, 1.09 + add, 1.11 + add, 3.0) for k in range(366)])


def test_network_requests_are_paced_but_cache_hits_are_not(tmp_path):
    sleeps, calls = [], []
    args = ["--symbols", "EURUSD", "--from-year", "2020", "--to-year", "2020", "--out", str(tmp_path),
            "--pause", "0.5"]
    assert D.main(args, fetch=lambda u: calls.append(u) or _eur_blob(u), sleep=sleeps.append,
                  today=date(2026, 12, 4)) == 0
    assert len(calls) == 2 and sleeps == [0.5, 0.5]                     # nghỉ trước MỖI request mạng
    sleeps.clear(), calls.clear()
    assert D.main(args, fetch=lambda u: calls.append(u) or _eur_blob(u), sleep=sleeps.append,
                  today=date(2026, 12, 4)) == 0
    assert calls == [] and sleeps == []                                 # năm cũ đã cache ⇒ không gọi mạng, không nghỉ


def test_default_pause_is_at_least_one_second(tmp_path):
    sleeps = []
    D.main(["--symbols", "EURUSD", "--from-year", "2020", "--to-year", "2020", "--out", str(tmp_path)],
           fetch=_eur_blob, sleep=sleeps.append, today=date(2026, 12, 4))
    assert sleeps and min(sleeps) >= 1.0


def test_retry_backoff_is_long_and_not_after_last_try(tmp_path):
    sleeps = []

    def down(url):
        raise OSError("connect timeout")
    with pytest.raises(OSError, match="hết 5 lượt"):
        D.fetch_cached("u", tmp_path / "x.bi5", lambda b: [], down, sleeps.append)
    assert sleeps == list(D.BACKOFF_S) == [5, 15, 30, 60]
    assert not (tmp_path / "x.bi5").exists()


def test_http_fetch_reuses_one_session_with_short_connect_timeout(monkeypatch):
    seen = []

    class Resp:
        status_code, content = 200, b"ok"

    class FakeSession:
        def __init__(self):
            seen.append("new")
            self.headers = {}

        def get(self, url, timeout):
            seen.append(timeout)
            return Resp()
    import requests
    monkeypatch.setattr(requests, "Session", FakeSession)
    monkeypatch.setattr(D, "_SESSION", None)
    assert D.http_fetch("u1") == b"ok" and D.http_fetch("u2") == b"ok"
    assert seen.count("new") == 1                                       # giữ kết nối (keep-alive), không bắt tay lại
    assert seen[1] == (D.CONNECT_TIMEOUT_S, D.READ_TIMEOUT_S) and D.CONNECT_TIMEOUT_S <= 15
