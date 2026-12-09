"""Nhập mua/bán ròng khối ngoại rổ VN30 từ CafeF (`scripts/import_foreign_flow.py`) — #14, research/log.md."""
from __future__ import annotations

from datetime import date

import pandas as pd

from scripts import import_foreign_flow as F


def _row(d, net, vol=1, buy=10, sell=5):
    return {"Symbol": "VN30INDEX", "Ngay": d, "KLGDRong": vol, "GTDGRong": net, "KLMua": 3, "GtMua": buy,
            "KLBan": 2, "GtBan": sell, "RoomConLai": 0, "DangSoHuu": 0}


def test_parse_rows_types_sort_dedupe():
    df = F.parse_rows([_row("03/01/2022", -5.0), _row("04/01/2022", 7.5), _row("03/01/2022", -5.0)])
    assert list(df["date"]) == [date(2022, 1, 3), date(2022, 1, 4)]
    assert list(df["net_value"]) == [-5.0, 7.5]
    assert set(df.columns) >= {"date", "net_value", "net_volume", "buy_value", "sell_value"}


def test_parse_rows_empty():
    assert F.parse_rows([]).empty


def test_fetch_year_pages_until_total_and_uses_month_first_dates():
    calls = []
    pages = {1: [_row(f"{d:02d}/01/2013", d) for d in range(2, 32)], 2: [_row("02/02/2013", 99)]}

    def get(url, params):
        calls.append(params)
        return {"Data": {"TotalCount": 31, "Data": pages.get(params["PageIndex"], [])}}

    df = F.fetch_year("VN30INDEX", 2013, get)
    assert len(df) == 31 and df["date"].max() == date(2013, 2, 2)
    assert calls[0]["StartDate"] == "01/01/2013" and calls[0]["EndDate"] == "12/31/2013"   # CafeF: MM/DD/YYYY
    assert len(calls) == 2                                                                 # dừng khi đủ TotalCount


def test_fetch_year_keeps_only_that_year():
    def get(url, params):
        return {"Data": {"TotalCount": 2, "Data": [_row("31/12/2012", 1), _row("02/01/2013", 2)]}}

    df = F.fetch_year("VN30INDEX", 2013, get)
    assert list(df["date"]) == [date(2013, 1, 2)]


def test_fetch_year_stops_on_empty_page():
    n = {"k": 0}

    def get(url, params):
        n["k"] += 1
        return {"Data": {"TotalCount": 500, "Data": [] if params["PageIndex"] > 1 else [_row("02/01/2015", 1)]}}

    assert len(F.fetch_year("VN30INDEX", 2015, get)) == 1 and n["k"] == 2


def test_coverage_counts_missing_against_calendar():
    cal = [date(2020, 1, 2), date(2020, 1, 3), date(2021, 1, 4)]
    flow = pd.DataFrame({"date": [date(2020, 1, 2), date(2021, 1, 4), date(2021, 1, 9)], "net_value": [1, 2, 3]})
    cov = F.coverage(flow, cal)
    assert cov[2020] == {"sessions": 2, "missing": 1, "extra": 0}
    assert cov[2021] == {"sessions": 1, "missing": 0, "extra": 1}
