"""`scripts/audit_revisions.py` — kiểm dữ liệu bị nguồn sửa ngược (as-of audit, thêm 12/12/2026). Viết TRƯỚC.

Bài học arXiv 2612.08019 §5.2: bảng lịch sử có thể bị ghi đè; chỉ snapshot hằng ngày mới cho biết lúc đó ta THẤY gì.
SSI đã sửa nến 1 phút VN30F2612 ngày 04/12 (open 20 nến, close 40 nến, 0,1–0,3 điểm). Công cụ chỉ MÔ TẢ, không sửa file.
"""
import json
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from scripts import audit_revisions as A


def _w(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return path


def ssi_row(sym, d, close="10", raw="10", **kw):
    r = {"symbol": sym, "trading_date": d, "close": close, "volume": "5", "close_raw": raw}
    r.update(kw)
    return r


def ssi_payload(rows, asof="2026-12-11T03:00:00+00:00"):
    return {"status": "ok", "data": {"stocks": rows}, "meta": {"asOfUtc": asof}}


# ------------------------------------------------------------------ đọc từng khuôn ----
def test_ssi_daily_prefers_full_row_and_keys_by_symbol_date(tmp_path):
    p = _w(tmp_path / "x.json", ssi_payload([ssi_row("A", "10/12/2026", raw="0", close="9"),
                                             ssi_row("A", "10/12/2026", close="10"),
                                             ssi_row("VN30F2412", "05/12/2024", raw="0")]))
    rows = A.read_ssi_daily(p)
    assert rows[("A", "2026-12-10")]["close"] == "10"
    assert ("VN30F2412", "2024-12-05") in rows          # mã tên cũ: close_raw luôn "0" — vẫn giữ


def test_dnse_prop_decumulates_cumulative_series(tmp_path):
    p = _w(tmp_path / "cum_X_volume.json", {"data": {"x": ["2026-12-09T00:00:00Z", "2026-12-10T00:00:00Z"],
                                                     "data": [{"label": "KL mua lũy kế", "y": [3, 10]},
                                                              {"label": "KL bán", "y": [1, 2]}]}})
    rows = A.read_dnse_prop(p)
    assert rows[("cum_X_volume", "2026-12-10")] == {"KL mua lũy kế": 7, "KL bán": 2}
    assert rows[("cum_X_volume", "2026-12-09")]["KL mua lũy kế"] == 3


def test_market_daily_index_fx_foreign_and_skips_others(tmp_path):
    _w(tmp_path / "index_VN30_3m.json", {"data": {"indices": [{"symbol": "VN30", "trading_date": "11/12/2026",
                                                                 "close": "1"}]}})
    _w(tmp_path / "fx_VCB_1w.json", {"data": {"rates": [{"currency_name": "USD", "trading_date": "04/12/2026",
                                                          "buy": 1.0}]}})
    _w(tmp_path / "foreign_VN30_finhay.json", {"index": "VN30", "data": [
        {"date": "2026-12-01", "net": {"total": {"volume": 5, "value": 7}, "matched": None}}]})
    _w(tmp_path / "news_finhay_p1.json", {"results": []})
    _w(tmp_path / "contracts_dnse.json", {"data": {"data": []}})
    rows = {}
    for f in sorted(tmp_path.iterdir()):
        rows.update(A.read_market_daily(f))
    assert rows[("index_VN30", "VN30", "2026-12-11")]["close"] == "1"
    assert rows[("fx_VCB", "USD", "2026-12-04")]["buy"] == 1.0
    assert rows[("foreign_VN30_finhay", "VN30", "2026-12-01")] == {"net.total.volume": 5, "net.total.value": 7,
                                                                   "net.matched": None}
    assert len(rows) == 3


# ------------------------------------------------------------------ so sánh ----
def test_diff_rows_numeric_tolerance_and_added_removed():
    old = {"close": "10.0", "volume": "5", "gone": "1", "name": "a"}
    new = {"close": "10.2", "volume": "5.0", "new": "2", "name": "a"}
    d = A.diff_rows(old, new)
    assert d["close"] == pytest.approx(("10.0", "10.2", 0.2))
    assert "volume" not in d and "name" not in d
    assert d["gone"] == ("1", None, None) and d["new"] == (None, "2", None)


def test_audit_archive_flags_revision_and_separates_same_day(tmp_path):
    arch = tmp_path / "arch"
    _w(arch / "ssi_daily/2026-12-10/A_3m_p1.json", ssi_payload(
        [ssi_row("A", "09/12/2026", close="10"), ssi_row("A", "10/12/2026", close="20", foreign_buy="1")],
        asof="2026-12-10T08:47:00+00:00"))
    _w(arch / "ssi_daily/2026-12-11/A_3m_p1.json", ssi_payload(
        [ssi_row("A", "09/12/2026", close="10.3"), ssi_row("A", "10/12/2026", close="20", foreign_buy="2"),
         ssi_row("A", "11/12/2026", close="30")], asof="2026-12-11T08:47:00+00:00"))
    rep = A.audit_archive(arch)
    s = rep["ssi_daily"]
    assert s["n_snapshots"] == 2 and s["n_compared"] == 2
    assert s["n_revised"] == 1 and s["n_revised_same_day"] == 1
    ex = s["revisions"][0]
    assert ex["key"] == ("A", "2026-12-09") and ex["fields"]["close"][2] == pytest.approx(0.3)
    assert s["fields"] == {"close": 1}
    assert s["max_abs"]["close"] == pytest.approx(0.3)
    assert rep["dnse_prop"]["n_snapshots"] == 0


def test_audit_archive_orders_files_within_one_day_by_asof(tmp_path):
    arch = tmp_path / "arch"
    _w(arch / "ssi_daily/2026-12-11/A_1y_p1.json", ssi_payload([ssi_row("A", "09/12/2026", close="10")],
                                                               asof="2026-12-11T01:00:00+00:00"))
    _w(arch / "ssi_daily/2026-12-11/A_3m_p1.json", ssi_payload([ssi_row("A", "09/12/2026", close="11")],
                                                               asof="2026-12-11T08:00:00+00:00"))
    s = A.audit_archive(arch)["ssi_daily"]
    assert s["n_revised"] == 1
    assert s["revisions"][0]["fields"]["close"][:2] == ("10", "11")      # cũ → mới theo asOf, không theo tên file


# ------------------------------------------------------------------ phiên bản trong git ----
def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def test_git_parquet_revisions_keyed_on_start(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@t")
    _git(repo, "config", "user.name", "t")
    f = repo / "ssi/ohlc1m/X/2026-12-04.parquet"
    f.parent.mkdir(parents=True)
    starts = pd.to_datetime(["2026-12-04 09:00", "2026-12-04 09:01", "2026-12-04 09:02"])
    base = pd.DataFrame({"start": starts, "open": [1.0, 2.0, 3.0], "high": [1.0, 2.0, 3.0],
                         "low": [1.0, 2.0, 3.0], "close": [1.0, 2.0, 3.0], "volume": [5, 5, 5]})
    base.to_parquet(f)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "v1")
    rev = base.copy()
    rev.loc[1, "close"] = 2.2
    rev = rev.iloc[[1, 0, 2]]                       # thứ tự dòng khác không được tính là sửa
    rev.to_parquet(f)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "v2")
    out = A.git_parquet_revisions(repo, "ssi")
    assert len(out) == 1
    r = out[0]
    assert r["path"] == "ssi/ohlc1m/X/2026-12-04.parquet"
    assert r["n_rows"] == (3, 3) and r["n_changed_rows"] == 1
    assert r["fields"] == {"close": 1} and r["max_abs"]["close"] == pytest.approx(0.2)
    assert r["only_old"] == 0 and r["only_new"] == 0


def test_a_file_deleted_and_saved_again_is_compared_across_the_gap(tmp_path):
    """Chạy thử bảo xoá file lưu trước giờ đóng cửa rồi tải lại: ở commit xoá thì không có file nào để đọc."""
    repo = tmp_path / "r"
    f = repo / "ssi/ohlc1m/X/2026-12-04.parquet"
    f.parent.mkdir(parents=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@t")
    _git(repo, "config", "user.name", "t")
    full = pd.DataFrame({"start": pd.to_datetime(["2026-12-04 09:00", "2026-12-04 14:44"]), **{k: [1.0, 2.0] for k in A.PARQUET_FIELDS}})
    for text, write in (("lưu sớm", lambda: full[:1].to_parquet(f)), ("xoá", f.unlink), ("tải lại", lambda: full.to_parquet(f))):
        write()
        _git(repo, "add", "-A")
        _git(repo, "commit", "-qm", text)
    [r] = A.git_parquet_revisions(repo, "ssi")
    assert (r["n_rows"], r["n_changed_rows"], r["only_old"], r["only_new"]) == ((1, 2), 0, 0, 1)


def test_render_mentions_descriptive_only(tmp_path):
    txt = A.render({"ssi_daily": A.audit_archive(tmp_path)["ssi_daily"]}, git=[])
    assert "CHỈ MÔ TẢ" in txt
