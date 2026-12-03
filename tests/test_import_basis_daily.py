"""Nhập dữ liệu ngày cho đo basis VN30F1M (`scripts/import_basis_daily.py`)."""
from __future__ import annotations

from datetime import date

import pandas as pd

from scripts import import_basis_daily as B


def test_entrade_epochs_map_to_vietnam_dates():
    # 2018-08-13 00:00 UTC (nến cũ) và 2026-12-03 02:00 UTC (nến mới) đều là ngày giao dịch VN tương ứng
    j = {"t": [1534118400, 1796263200], "o": [1, 2], "h": [1, 2], "l": [1, 2], "c": [1, 2], "v": [5, 6]}
    assert list(B.parse_entrade(j)["date"]) == [date(2018, 8, 13), date(2026, 12, 3)]


def test_cafef_rows_parse_and_sort():
    rows = [{"Ngay": "30/06/2020", "GiaDongCua": 770.53, "GiaMoCua": 775.45, "GiaCaoNhat": 784.44,
             "GiaThapNhat": 765.62, "KhoiLuongKhopLenh": 1},
            {"Ngay": "29/06/2020", "GiaDongCua": 774.81}]
    df = B.parse_cafef(rows)
    assert list(df["date"]) == [date(2020, 6, 29), date(2020, 6, 30)] and df["close"].iloc[1] == 770.53


def test_stitch_prefers_new_source_and_reports_overlap():
    old = pd.DataFrame({"date": [date(2020, 5, 7), date(2020, 5, 8), date(2020, 5, 11)], "close": [1.0, 2.0, 3.0]})
    new = pd.DataFrame({"date": [date(2020, 5, 11), date(2020, 5, 12)], "close": [3.2, 4.0]})
    out, rep = B.stitch_index(old, new)
    assert list(out["close"]) == [1.0, 2.0, 3.2, 4.0]
    assert rep["overlap_days"] == 1 and rep["n_diff_over_tol"] == 1
