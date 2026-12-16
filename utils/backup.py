"""Sao lưu một chiều thư mục dữ liệu (11/12/2026): chép file mới/đổi từ `src` sang `dst`, KHÔNG BAO GIỜ xoá ở `dst`.

Dùng cho `data/` trên máy chạy bot (tick, nến DNSE, OI chỉ có ở đó). `dst` đặt trong `settings.yaml`
(`paths.backup_dir`); có thể nằm trong Dropbox/OneDrive vì đây là BẢN SAO một chiều — bot không đọc/ghi ở đó, còn
`data_dir`/`state_dir` của bot vẫn phải nằm ngoài thư mục đồng bộ (CLAUDE.md mục 3b). Nên đặt thư mục con theo hostname
để hai máy không ghi chồng.

- File coi là đổi khi khác kích thước hoặc mtime src mới hơn; chép qua file tạm rồi tráo, kiểm kích thước, giữ mtime.
- Bỏ file tạm (`*.tmp*`, `~*`): atomic_io ghi tmp rồi tráo nên đó là đồ dở.
- Một file lỗi (vd Windows đang khoá) không chặn file khác; lần chạy sau chép bù.
- Chốt dung lượng: tính tổng byte SẼ chép; nếu chép xong đích còn < `min_free_bytes` ⇒ KHÔNG chép gì, báo lỗi
  (Google Drive đầy ⇒ ngừng đồng bộ và Gmail không nhận thư — 11/12/2026 tài khoản chỉ còn 11,2 GB trống).
"""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Optional

from utils.atomic_io import replace_with_retry

log = logging.getLogger(__name__)
log.addHandler(logging.NullHandler())


class NotEnoughSpace(OSError):
    """Chép xong đích sẽ còn ít hơn mức trống tối thiểu ⇒ không chép."""


def _free_bytes(path: Path) -> int:
    p = Path(path)
    while not p.exists() and p.parent != p:                 # đích chưa có ⇒ đo ở thư mục cha gần nhất đã có
        p = p.parent
    return shutil.disk_usage(p).free


def _root_exists(p: Path) -> bool:
    """Ổ/gốc của đường dẫn có không (Windows: "G:\\" mất khi Google Drive for desktop không chạy)."""
    return Path(p.anchor).exists() if p.anchor else True


def _skip(name: str) -> bool:
    return ".tmp" in name or name.startswith("~")


def _inside(a: Path, b: Path) -> bool:
    try:
        a.relative_to(b)
        return True
    except ValueError:
        return False


def _copy_one(s: Path, d: Path) -> int:
    d.parent.mkdir(parents=True, exist_ok=True)
    tmp = d.with_name(f"{d.name}.tmp-backup")
    shutil.copy2(s, tmp)                                    # copy2 giữ mtime
    size = s.stat().st_size
    if tmp.stat().st_size != size:
        tmp.unlink(missing_ok=True)
        raise OSError(f"kích thước bản sao lệch ({tmp.stat().st_size if tmp.exists() else '?'} ≠ {size})")
    replace_with_retry(tmp, d)
    return size


def _plan(rs: Path, rd: Path) -> tuple[list[tuple[Path, Path, int]], int]:
    todo: list[tuple[Path, Path, int]] = []
    skipped = 0
    for root, dirs, files in os.walk(rs):
        dirs[:] = sorted(x for x in dirs if not _skip(x))
        for name in sorted(files):
            if _skip(name):
                continue
            s = Path(root) / name
            d = rd / s.relative_to(rs)
            ss = s.stat()
            if d.exists():
                ds = d.stat()
                if ds.st_size == ss.st_size and ss.st_mtime <= ds.st_mtime + 1:
                    skipped += 1
                    continue
            todo.append((s, d, ss.st_size))
    return todo, skipped


def backup_tree(src: Path | str, dst: Path | str, *, min_free_bytes: int = 0) -> dict:
    src, dst = Path(src), Path(dst)
    if not dst.is_absolute():
        raise ValueError(f"thư mục sao lưu phải là đường dẫn tuyệt đối: {dst}")
    if not src.is_dir():
        raise FileNotFoundError(f"không có thư mục nguồn {src}")
    if not _root_exists(dst):                               # 16/12/2026: G: mất ⇒ disk_usage báo WinError 3 khó hiểu
        raise FileNotFoundError(f"ổ đích {dst.anchor} không có — Google Drive for desktop chưa chạy/chưa đăng nhập? "
                                f"(đích {dst}); lần chạy sau sẽ chép bù")
    rs, rd = src.resolve(), dst.resolve()
    if rs == rd or _inside(rd, rs) or _inside(rs, rd):
        raise ValueError(f"thư mục sao lưu {dst} trùng hoặc lồng với nguồn {src}")
    todo, skipped = _plan(rs, rd)
    need = sum(n for _, _, n in todo)
    if todo:
        free = _free_bytes(rd)
        if free - need < min_free_bytes:
            raise NotEnoughSpace(f"đích còn {free / 1e9:.1f} GB, cần chép {need / 1e9:.2f} GB, phải chừa "
                                 f"{min_free_bytes / 1e9:.1f} GB ⇒ không chép")
    stats = {"copied": 0, "skipped": skipped, "bytes": 0, "need": need, "errors": []}
    for s, d, _ in todo:
        try:
            stats["bytes"] += _copy_one(s, d)
            stats["copied"] += 1
        except Exception as exc:
            stats["errors"].append(f"{s.relative_to(rs)}: {type(exc).__name__}: {str(exc)[:120]}")
    return stats


def run_backup(src: Path | str, dst: Optional[Path | str], *, min_free_gb: float = 5.0) -> Optional[str]:
    """Một lần sao lưu cho tác vụ hằng ngày. Ổn ⇒ None; có vấn đề ⇒ chuỗi mô tả (báo Telegram), không văng."""
    if not dst:
        return "sao lưu: chưa đặt paths.backup_dir trong config/settings.yaml — dữ liệu chỉ có một bản trên máy này"
    try:
        s = backup_tree(src, dst, min_free_bytes=int(min_free_gb * 1e9))
    except NotEnoughSpace as exc:
        return f"sao lưu: KHÔNG đủ dung lượng — {exc} (giải phóng Google Drive hoặc đổi paths.backup_dir)"
    except Exception as exc:
        return f"sao lưu lỗi: {type(exc).__name__}: {exc}"
    log.info("sao lưu %s → %s: chép %d (%.1f MB), bỏ qua %d", src, dst, s["copied"], s["bytes"] / 1e6, s["skipped"])
    if s["errors"]:
        return f"sao lưu: {len(s['errors'])} file lỗi (chạy lại sẽ chép bù): " + "; ".join(s["errors"][:3])
    return None
