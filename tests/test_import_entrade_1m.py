"""Nhập nến 1 phút VN30F1M từ Entrade (`scripts/import_entrade_1m.py`) — #15, research/log.md 09/12/2026."""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from backtest import fence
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


def test_an_empty_or_broken_month_is_downloaded_again(tmp_path):
    """API lỗi thoáng qua thì trả rỗng, mất điện thì để lại file hỏng: chạy lại phải tự vá, không bắt người dùng đi xoá file."""
    calls = []

    def get(url, params):
        calls.append(params["from"])
        return {"t": [params["from"] + 9 * 3600], "o": [1], "h": [1], "l": [1], "c": [1], "v": [1]}

    span = date(2020, 1, 1), date(2020, 3, 31), tmp_path
    E.run("VN30F2M", *span, get, pause=0, today=date(2020, 5, 4))
    E.parse({"t": []}).to_parquet(tmp_path / "VN30F2M/2020-01.parquet")
    (tmp_path / "VN30F2M/2020-03.parquet").write_bytes(b"PAR1")
    calls.clear()
    assert E.run("VN30F2M", *span, get, pause=0, today=date(2020, 5, 4)) == {(2020, 1): 1, (2020, 3): 1}
    assert calls == [_ts(2020, 1, 1, 0, 0), _ts(2020, 3, 1, 0, 0)]


def test_an_empty_answer_never_replaces_bars_and_the_screen_says_so(tmp_path, monkeypatch, capsys):
    """Nguồn trả rỗng cho tháng hiện tại: file cũ còn nguyên, nên không được báo là tháng đó rỗng."""
    bars = {"t": [_ts(2020, 3, 2, 9, 0)], "o": [1], "h": [1], "l": [1], "c": [1], "v": [1]}
    today = E.datetime.now(E.VN).date().replace(day=1)
    f = tmp_path / "VN30F1M" / f"{today:%Y-%m}.parquet"
    f.parent.mkdir()
    E.parse(bars).to_parquet(f)
    monkeypatch.setattr(E, "fetch_month", lambda *a: E.parse({"t": []}))
    assert E.main(["--start", today.isoformat(), "--out", str(tmp_path), "--pause", "0"]) == 0
    assert "nguồn trả rỗng, giữ file cũ" in capsys.readouterr().out and len(pd.read_parquet(f)) == 1
    f.unlink()
    E.main(["--start", today.isoformat(), "--out", str(tmp_path), "--pause", "0"])
    out = capsys.readouterr().out
    assert "nguồn trả rỗng" in out and "giữ file cũ" not in out


def test_an_old_windows_code_page_cannot_break_the_script(tmp_path):
    """PowerShell chuyển đầu ra vào file dùng bảng mã cũ, không có chữ "ế" hay dấu ❌."""
    done = subprocess.run([sys.executable, "scripts/import_entrade_1m.py", "--start", "2099-01-01", "--out", str(tmp_path)],
                          cwd=Path(E.__file__).resolve().parent.parent, capture_output=True, env={**os.environ, "PYTHONIOENCODING": "cp1252"})
    assert done.returncode == 1 and "không có dữ liệu" in done.stdout.decode("utf-8")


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
    f = tmp_path / "VN30F1M" / "2023-06.parquet"
    assert pd.read_parquet(f).empty and list(pd.read_parquet(f).columns) == E.COLUMNS      # máy thi đọc theo tên cột
    os.utime(f, (1_700_000_000, 1_700_000_000))             # nguồn vẫn rỗng thì không ghi lại: phòng thi so giờ ghi của từng file
    assert E.run("VN30F1M", date(2023, 6, 1), date(2023, 6, 30), tmp_path, get, pause=0, today=date(2026, 12, 9)) == {(2023, 6): 0}
    assert f.stat().st_mtime == 1_700_000_000


def test_the_practice_yard_download_never_asks_for_or_keeps_a_sealed_day(tmp_path):
    """Phiên AI chỉ được có nến sân tập: tháng 07/2025, 03 và 10/2026 có cả ngày niêm phong, và máy chủ có thể trả thừa."""
    asked = []

    def get(url, params):
        first, last = (datetime.fromtimestamp(params[k], VN).date() for k in ("from", "to"))
        asked.append((params["symbol"], first, last))
        days = [first.replace(day=1) + timedelta(days=i) for i in range(31)]
        t = [_ts(d.year, d.month, d.day, 9, 0) for d in days if d.month == first.month]
        return {"t": t, **{k: [1] * len(t) for k in "ohlcv"}}

    E.run_yard(tmp_path, get, pause=0)
    months = [f"2025-{m:02d}" for m in range(7, 13)] + [f"2026-{m:02d}" for m in range(3, 11)]
    for symbol in ("VN30F1M", "VN30F2M"):
        assert sorted(f.stem for f in (tmp_path / symbol).iterdir()) == months
        days = [d for f in (tmp_path / symbol).iterdir() for d in pd.read_parquet(f)["ts"].dt.date]
        assert sorted(set(days)) == [first + timedelta(days=i) for first, last in fence.spans(fence.YARD) for i in range((last - first).days + 1)]
    assert all(fence.allowed(d) for _, first, last in asked for d in (first, last))


def test_the_yard_has_its_own_folder(tmp_path, monkeypatch, capsys):
    """Tháng 07/2025 ở kho sân tập thiếu 21 ngày: nằm chung thì kho của máy thi hỏng."""
    calls = []
    monkeypatch.setattr(E, "run_yard", lambda out, **k: calls.append(out) or {("VN30F1M", 2025, 7): 8})
    E.main(["--yard"])
    E.main(["--yard", "--out", str(tmp_path)])
    assert calls == [E.OUT.parent / "entrade_yard", tmp_path] and E.OUT.name == "entrade_1m"
    assert "VN30F1M 2025-07: 8 ngày" in capsys.readouterr().out
