"""Nhập nến 1 phút VN30F1M từ Entrade (`scripts/import_entrade_1m.py`) — #15, research/log.md 09/12/2026."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone

import pandas as pd

from scripts import import_entrade_1m as E

VN = timezone(timedelta(hours=7))


def _ts(y, m, d, hh, mm):
    return int(datetime(y, m, d, hh, mm, tzinfo=VN).timestamp())


def test_months_inclusive():
    assert E.months(date(2018, 11, 5), date(2019, 2, 1)) == [(2018, 11), (2018, 12), (2019, 1), (2019, 2)]


def test_parse_minutes_vn_time_and_sorted():
    j = {"t": [_ts(2020, 6, 1, 9, 1), _ts(2020, 6, 1, 9, 0)], "o": [2, 1], "h": [2, 1], "l": [2, 1], "c": [2, 1],
         "v": [5, 6]}
    df = E.parse(j)
    assert list(df["ts"].dt.strftime("%H:%M")) == ["09:00", "09:01"]
    assert list(df["close"]) == [1, 2] and str(df["ts"].dt.tz) == "UTC+07:00"


def test_parse_empty():
    assert E.parse({"t": []}).empty


def test_fetch_month_range_params():
    seen = {}

    def get(url, params):
        seen.update(params)
        return {"t": [_ts(2020, 6, 1, 9, 0)], "o": [1], "h": [1], "l": [1], "c": [1], "v": [1]}

    df = E.fetch_month("VN30F1M", 2020, 6, get)
    assert seen["resolution"] == "1" and seen["symbol"] == "VN30F1M"
    assert seen["from"] == _ts(2020, 6, 1, 0, 0) and seen["to"] == _ts(2020, 7, 1, 0, 0) - 1
    assert len(df) == 1


def test_run_skips_existing_complete_months(tmp_path):
    calls = []

    def get(url, params):
        calls.append(params["from"])
        return {"t": [params["from"] + 9 * 3600], "o": [1], "h": [1], "l": [1], "c": [1], "v": [1]}

    E.run("VN30F1M", date(2020, 1, 1), date(2020, 3, 15), tmp_path, get, pause=0, today=date(2020, 3, 15))
    assert len(calls) == 3
    calls.clear()
    E.run("VN30F1M", date(2020, 1, 1), date(2020, 3, 15), tmp_path, get, pause=0, today=date(2020, 3, 15))
    assert len(calls) == 1                                  # chỉ tải lại tháng hiện tại (chưa trọn)
    assert sorted(p.name for p in (tmp_path / "VN30F1M").iterdir()) == ["2020-01.parquet", "2020-02.parquet",
                                                                        "2020-03.parquet"]


def test_a_month_saved_before_it_was_over_is_downloaded_again(tmp_path):
    """Chạy ngày 15, lần sau chạy khi đã sang tháng mới: file cũ mới có nửa tháng."""
    calls = []

    def get(url, params):
        calls.append(params["from"])
        return {"t": [params["from"] + 9 * 3600], "o": [1], "h": [1], "l": [1], "c": [1], "v": [1]}

    def again(saved_at):
        os.utime(tmp_path / "VN30F1M" / "2020-03.parquet", (saved_at, saved_at))
        calls.clear()
        E.run("VN30F1M", date(2020, 3, 1), date(2020, 3, 31), tmp_path, get, pause=0, today=date(2020, 4, 2))
        return len(calls)

    E.run("VN30F1M", date(2020, 3, 1), date(2020, 3, 15), tmp_path, get, pause=0, today=date(2020, 3, 15))
    assert again(_ts(2020, 3, 31, 15, 0)) == 1
    assert again(_ts(2020, 4, 1, 0, 0)) == 0


def test_run_empty_month_written_as_empty_marker(tmp_path):
    def get(url, params):
        return {"t": []}

    rep = E.run("VN30F1M", date(2023, 6, 1), date(2023, 6, 30), tmp_path, get, pause=0, today=date(2026, 12, 9))
    assert rep[(2023, 6)] == 0
    assert pd.read_parquet(tmp_path / "VN30F1M" / "2023-06.parquet").empty
