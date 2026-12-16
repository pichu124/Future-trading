"""`utils/backup.py` — chép thư mục dữ liệu sang nơi sao lưu (11/12/2026). Viết TRƯỚC khi implement.

Bối cảnh: tick, nến DNSE, OI chỉ nằm trên ổ laptop. Người dùng muốn mọi dữ liệu phân tích có bản lưu dùng lại được.

- Một chiều src → dst, KHÔNG BAO GIỜ xoá ở dst (xoá nhầm ở src không lan sang bản sao).
- Chép file mới hoặc đổi (khác kích thước hoặc mtime src mới hơn); file giống bỏ qua. Ghi tmp-rồi-tráo, kiểm kích thước.
- Bỏ file tạm (`*.tmp*`, `~*`) — atomic_io ghi tmp rồi tráo nên file tạm là đồ dở.
- Từ chối dst lồng trong src, src lồng trong dst, hoặc trùng nhau; dst phải là đường dẫn tuyệt đối.
- Một file lỗi không chặn file khác; trả thống kê + danh sách lỗi.
"""
import os
import time
from pathlib import Path

import pytest

from utils import backup as B


def make(p: Path, text: str, mtime: float | None = None) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    if mtime is not None:
        os.utime(p, (mtime, mtime))
    return p


@pytest.fixture
def tree(tmp_path):
    src, dst = tmp_path / "data", tmp_path / "backup" / "laptop"
    make(src / "raw" / "2026-12-11" / "ticks.parquet", "abc")
    make(src / "open_interest" / "2026-12-11.parquet", "oi")
    make(src / "raw" / "2026-12-11" / "part-x.parquet.tmp123", "half")
    make(src / "history" / "~lock", "x")
    return src, dst


def test_first_run_copies_everything_except_temp(tree):
    src, dst = tree
    s = B.backup_tree(src, dst)
    assert s["copied"] == 2 and s["errors"] == [] and s["bytes"] == 5
    assert (dst / "raw" / "2026-12-11" / "ticks.parquet").read_text() == "abc"
    assert (dst / "open_interest" / "2026-12-11.parquet").exists()
    assert not list(dst.rglob("*.tmp*")) and not list(dst.rglob("~*"))


def test_second_run_skips_unchanged(tree):
    src, dst = tree
    B.backup_tree(src, dst)
    s = B.backup_tree(src, dst)
    assert s["copied"] == 0 and s["skipped"] == 2


def test_changed_file_is_recopied(tree):
    src, dst = tree
    B.backup_tree(src, dst)
    f = src / "open_interest" / "2026-12-11.parquet"
    make(f, "oi-more", mtime=time.time() + 5)
    s = B.backup_tree(src, dst)
    assert s["copied"] == 1
    assert (dst / "open_interest" / "2026-12-11.parquet").read_text() == "oi-more"


def test_never_deletes_in_backup(tree):
    src, dst = tree
    B.backup_tree(src, dst)
    (src / "raw" / "2026-12-11" / "ticks.parquet").unlink()
    B.backup_tree(src, dst)
    assert (dst / "raw" / "2026-12-11" / "ticks.parquet").read_text() == "abc"


def test_copy_keeps_mtime(tree):
    src, dst = tree
    f = make(src / "a.json", "{}", mtime=1_700_000_000)
    B.backup_tree(src, dst)
    assert int((dst / "a.json").stat().st_mtime) == 1_700_000_000


@pytest.mark.parametrize("bad", ["inside", "parent", "same", "relative"])
def test_refuses_overlapping_or_relative_target(tree, bad):
    src, _ = tree
    dst = {"inside": src / "bk", "parent": src.parent, "same": src, "relative": Path("backup")}[bad]
    with pytest.raises(ValueError):
        B.backup_tree(src, dst)


def test_missing_source_is_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        B.backup_tree(tmp_path / "nope", tmp_path / "bk")


def test_one_bad_file_does_not_stop_others(tree, monkeypatch):
    src, dst = tree
    real = B._copy_one

    def flaky(a, b):
        if a.name == "ticks.parquet":
            raise PermissionError("locked")
        return real(a, b)
    monkeypatch.setattr(B, "_copy_one", flaky)
    s = B.backup_tree(src, dst)
    assert s["copied"] == 1 and len(s["errors"]) == 1 and "ticks.parquet" in s["errors"][0]


# ------------------------------------------------- run_backup (gọi từ download_today) ----

def test_run_backup_unset_dir_is_reported():
    why = B.run_backup(Path("/x/data"), None)
    assert why and "paths.backup_dir" in why


def test_run_backup_ok_returns_none(tree):
    src, dst = tree
    assert B.run_backup(src, dst) is None
    assert (dst / "open_interest" / "2026-12-11.parquet").exists()


def test_run_backup_errors_reported_not_raised(tree):
    src, _ = tree
    why = B.run_backup(src, src / "inside")
    assert why and "sao lưu" in why


# ---- chốt dung lượng trống ở đích (Google Drive còn 11,2 GB — 11/12/2026) ----

def test_refuses_when_copy_would_leave_too_little_free_space(tree, monkeypatch):
    src, dst = tree
    monkeypatch.setattr(B, "_free_bytes", lambda p: 4)          # cần chép 5 byte, chỉ còn 4
    with pytest.raises(B.NotEnoughSpace):
        B.backup_tree(src, dst, min_free_bytes=0)
    assert not dst.exists() or not any(dst.rglob("*.parquet"))


def test_keeps_min_free_margin(tree, monkeypatch):
    src, dst = tree
    monkeypatch.setattr(B, "_free_bytes", lambda p: 100)
    with pytest.raises(B.NotEnoughSpace):
        B.backup_tree(src, dst, min_free_bytes=96)               # 100 − 5 < 96
    assert B.backup_tree(src, dst, min_free_bytes=95)["copied"] == 2


def test_free_space_counts_only_files_to_copy(tree, monkeypatch):
    src, dst = tree
    B.backup_tree(src, dst)                                      # đã có bản sao ⇒ lần sau cần 0 byte
    monkeypatch.setattr(B, "_free_bytes", lambda p: 10)
    assert B.backup_tree(src, dst, min_free_bytes=10)["skipped"] == 2


def test_run_backup_reports_not_enough_space(tree, monkeypatch):
    src, dst = tree
    monkeypatch.setattr(B, "_free_bytes", lambda p: 0)
    why = B.run_backup(src, dst, min_free_gb=5)
    assert why and "dung lượng" in why


def test_missing_destination_drive_is_reported_clearly(tree, monkeypatch):
    """16/12/2026: ổ G: (Google Drive for desktop) không có ⇒ trước đây chỉ báo "[WinError 3] The system cannot find the
    path specified" (từ shutil.disk_usage), không rõ đường dẫn nào. Nay báo rõ ổ đích và không chép gì."""
    src, dst = tree
    monkeypatch.setattr(B, "_root_exists", lambda p: False)
    msg = B.run_backup(src, dst)
    assert msg is not None and "Google Drive" in msg and str(dst) in msg
    assert not dst.exists()
