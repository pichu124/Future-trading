"""Bộ nhập nến 1 phút Binance public data (scripts/import_binance_klines.py) — dữ liệu thử tự tạo, không gọi mạng."""
from __future__ import annotations

import hashlib
import io
import zipfile
from datetime import date, datetime, timezone

import pandas as pd
import pytest

import scripts.import_binance_klines as B

UTC = timezone.utc


def _ms(dt: datetime) -> int:
    return int(dt.replace(tzinfo=UTC).timestamp() * 1000)


def _row(start: datetime, o=100.0, h=101.0, low=99.0, c=100.5, vol=2.5, trades=7, unit="ms") -> str:
    t = _ms(start) * (1000 if unit == "us" else 1)
    close_t = t + (59_999 if unit == "ms" else 59_999_999)
    qv = vol * c
    return f"{t},{o},{h},{low},{c},{vol},{close_t},{qv},{trades},{vol / 2},{qv / 2},0"


def _zip(name: str, text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name.replace(".zip", ".csv"), text)
    return buf.getvalue()


# --------------------------------------------------------------------- parse ----

def test_parse_ms_rows_to_utc_bars():
    rows = B.parse_klines_csv(_row(datetime(2021, 3, 1, 0, 0)) + "\n" + _row(datetime(2021, 3, 1, 0, 1)) + "\n",
                              "BTCUSDT")
    assert [r["start"] for r in rows] == [datetime(2021, 3, 1, 0, 0, tzinfo=UTC), datetime(2021, 3, 1, 0, 1, tzinfo=UTC)]
    r = rows[0]
    assert (r["open"], r["high"], r["low"], r["close"]) == (100.0, 101.0, 99.0, 100.5)
    assert r["base_volume"] == 2.5 and r["trades"] == 7 and r["taker_buy_base"] == 1.25
    assert r["quote_volume"] == pytest.approx(251.25)


def test_parse_microsecond_timestamps_from_2025():
    # Binance spot đổi sang micro giây từ 01/01/2025.
    rows = B.parse_klines_csv(_row(datetime(2025, 1, 2, 3, 4), unit="us"), "BTCUSDT")
    assert rows[0]["start"] == datetime(2025, 1, 2, 3, 4, tzinfo=UTC)


def test_parse_skips_header_line():
    head = "open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore\n"
    assert len(B.parse_klines_csv(head + _row(datetime(2021, 3, 1)), "BTCUSDT")) == 1


def test_parse_rejects_unknown_timestamp_unit():
    with pytest.raises(B.ImportError_):
        B.parse_klines_csv("1614556800,1,1,1,1,1,1614556859,1,1,0,0,0", "BTCUSDT")   # giây ⇒ không đoán


def test_parse_rejects_wrong_column_count():
    with pytest.raises(B.ImportError_):
        B.parse_klines_csv("1614556800000,1,1,1,1", "BTCUSDT")


# ------------------------------------------------------------------ checksum ----

def test_checksum_ok_and_mismatch():
    blob = b"abc"
    good = f"{hashlib.sha256(blob).hexdigest()}  BTCUSDT-1m-2021-03.zip\n"
    B.verify_checksum(blob, good)
    with pytest.raises(B.ImportError_):
        B.verify_checksum(b"abd", good)
    with pytest.raises(B.ImportError_):
        B.verify_checksum(blob, "not a checksum")


# ---------------------------------------------------------------------- urls ----

def test_month_urls_spot_and_um():
    u = B.month_urls("BTCUSDT", "spot", date(2021, 11, 1), date(2022, 1, 31))
    assert [x[1] for x in u] == ["BTCUSDT-1m-2021-11.zip", "BTCUSDT-1m-2021-12.zip", "BTCUSDT-1m-2022-01.zip"]
    assert u[0][0] == "https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2021-11.zip"
    um = B.month_urls("BTCUSDT", "um", date(2021, 11, 5), date(2021, 11, 5))
    assert um[0][0] == "https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2021-11.zip"
    with pytest.raises(ValueError):
        B.month_urls("BTCUSDT", "coin", date(2021, 1, 1), date(2021, 1, 1))


# ------------------------------------------------------------------ download ----

def test_download_verifies_and_caches(tmp_path):
    name = "BTCUSDT-1m-2021-03.zip"
    blob = _zip(name, _row(datetime(2021, 3, 1)))
    calls = []

    def fetch(url):
        calls.append(url)
        if url.endswith(".CHECKSUM"):
            return f"{hashlib.sha256(blob).hexdigest()}  {name}\n".encode()
        return blob

    urls = B.month_urls("BTCUSDT", "spot", date(2021, 3, 1), date(2021, 3, 1))
    rep = B.download(urls, tmp_path, fetch, sleep_s=0)
    assert rep == {"downloaded": 1, "cached": 0, "missing": []}
    assert (tmp_path / name).read_bytes() == blob
    rep2 = B.download(urls, tmp_path, fetch, sleep_s=0)              # lần sau dùng bản đã lưu
    assert rep2 == {"downloaded": 0, "cached": 1, "missing": []} and len(calls) == 2


def test_download_bad_checksum_writes_nothing(tmp_path):
    name = "BTCUSDT-1m-2021-03.zip"

    def fetch(url):
        return b"0" * 64 + b"  x\n" if url.endswith(".CHECKSUM") else b"corrupt"

    with pytest.raises(B.ImportError_):
        B.download(B.month_urls("BTCUSDT", "spot", date(2021, 3, 1), date(2021, 3, 1)), tmp_path, fetch, sleep_s=0)
    assert not (tmp_path / name).exists()


def test_download_missing_month_is_reported_not_fatal(tmp_path):
    rep = B.download(B.month_urls("BTCUSDT", "spot", date(2017, 1, 1), date(2017, 1, 1)), tmp_path,
                     lambda url: None, sleep_s=0)
    assert rep["missing"] == ["BTCUSDT-1m-2017-01.zip"] and rep["downloaded"] == 0


# -------------------------------------------------------------------- import ----

def test_import_writes_one_file_per_utc_day(tmp_path):
    raw, out = tmp_path / "raw", tmp_path / "out"
    raw.mkdir()
    text = "\n".join([_row(datetime(2021, 3, 1, 23, 58)), _row(datetime(2021, 3, 1, 23, 59)),
                      _row(datetime(2021, 3, 2, 0, 0))])
    (raw / "BTCUSDT-1m-2021-03.zip").write_bytes(_zip("BTCUSDT-1m-2021-03.zip", text))
    rep = B.import_dir(raw, out, "BTCUSDT", "spot")
    d1 = out / "ohlc1m" / "BTCUSDT" / "2021-03-01.parquet"
    d2 = out / "ohlc1m" / "BTCUSDT" / "2021-03-02.parquet"
    assert d1.exists() and d2.exists()
    df = pd.read_parquet(d1)
    assert len(df) == 2 and set(df["source"]) == {"binance_spot"}
    assert df["volume"].tolist() == [251, 251]                  # volume = giá trị USDT làm tròn (Bar cần số nguyên)
    assert bool(df["volume_reliable"].all()) and df["interval_s"].tolist() == [60, 60]
    assert df["base_volume"].tolist() == [2.5, 2.5] and df["trades"].tolist() == [7, 7]
    assert rep["days"] == 2 and rep["bars"] == 3 and rep["bad_rows"] == 0


def test_import_drops_invalid_ohlc_and_duplicates(tmp_path):
    raw, out = tmp_path / "raw", tmp_path / "out"
    raw.mkdir()
    t = datetime(2021, 3, 1, 0, 0)
    text = "\n".join([_row(t), _row(t), _row(datetime(2021, 3, 1, 0, 1), h=90.0)])     # trùng + high < close
    (raw / "BTCUSDT-1m-2021-03.zip").write_bytes(_zip("BTCUSDT-1m-2021-03.zip", text))
    rep = B.import_dir(raw, out, "BTCUSDT", "spot")
    assert rep["bars"] == 1 and rep["bad_rows"] == 1 and rep["duplicates"] == 1


def test_import_output_loads_with_backtest_loader(tmp_path):
    from backtest.engine import load_bars_parquet
    raw, out = tmp_path / "raw", tmp_path / "out"
    raw.mkdir()
    (raw / "BTCUSDT-1m-2021-03.zip").write_bytes(_zip("BTCUSDT-1m-2021-03.zip", _row(datetime(2021, 3, 1, 5, 0))))
    B.import_dir(raw, out, "BTCUSDT", "spot")
    bars, skipped = load_bars_parquet(out / "ohlc1m")
    assert skipped == 0 and len(bars) == 1
    assert bars[0].symbol == "BTCUSDT" and bars[0].start.utcoffset().total_seconds() == 0


def test_import_reports_minute_coverage(tmp_path):
    raw, out = tmp_path / "raw", tmp_path / "out"
    raw.mkdir()
    (raw / "BTCUSDT-1m-2021-03.zip").write_bytes(_zip("BTCUSDT-1m-2021-03.zip", _row(datetime(2021, 3, 1, 5, 0))))
    rep = B.import_dir(raw, out, "BTCUSDT", "spot")
    assert rep["short_days"] == [("2021-03-01", 1)]             # < 1440 phút ⇒ liệt kê (nghỉ bảo trì / thiếu)
