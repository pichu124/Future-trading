"""Sao lưu một chiều thư mục dữ liệu (11/12/2026): chép file mới/đổi từ `src` sang `dst`, KHÔNG BAO GIỜ xoá ở `dst`.

Dùng cho `data/` trên máy chạy bot (tick, nến DNSE, OI chỉ có ở đó). `dst` đặt trong `settings.yaml`
(`paths.backup_dir`); có thể nằm trong Dropbox/OneDrive vì đây là BẢN SAO một chiều — bot không đọc/ghi ở đó, còn
`data_dir`/`state_dir` của bot vẫn phải nằm ngoài thư mục đồng bộ (CLAUDE.md mục 3b). Nên đặt thư mục con theo hostname
để hai máy không ghi chồng.

- File coi là đổi khi khác kích thước hoặc mtime src mới hơn; chép qua file tạm rồi tráo, kiểm kích thước, giữ mtime.
- Bỏ file tạm (`*.tmp*`, `~*`): atomic_io ghi tmp rồi tráo nên đó là đồ dở.
- Một file lỗi (vd Windows đang khoá) không chặn file khác; lần chạy sau chép bù.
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


def backup_tree(src: Path | str, dst: Path | str) -> dict:
    src, dst = Path(src), Path(dst)
    if not dst.is_absolute():
        raise ValueError(f"thư mục sao lưu phải là đường dẫn tuyệt đối: {dst}")
    if not src.is_dir():
        raise FileNotFoundError(f"không có thư mục nguồn {src}")
    rs, rd = src.resolve(), dst.resolve()
    if rs == rd or _inside(rd, rs) or _inside(rs, rd):
        raise ValueError(f"thư mục sao lưu {dst} trùng hoặc lồng với nguồn {src}")
    stats = {"copied": 0, "skipped": 0, "bytes": 0, "errors": []}
    for root, dirs, files in os.walk(rs):
        dirs[:] = sorted(x for x in dirs if not _skip(x))
        for name in sorted(files):
            if _skip(name):
                continue
            s = Path(root) / name
            d = rd / s.relative_to(rs)
            try:
                ss = s.stat()
                if d.exists():
                    ds = d.stat()
                    if ds.st_size == ss.st_size and ss.st_mtime <= ds.st_mtime + 1:
                        stats["skipped"] += 1
                        continue
                stats["bytes"] += _copy_one(s, d)
                stats["copied"] += 1
            except Exception as exc:
                stats["errors"].append(f"{s.relative_to(rs)}: {type(exc).__name__}: {str(exc)[:120]}")
    return stats


def run_backup(src: Path | str, dst: Optional[Path | str]) -> Optional[str]:
    """Một lần sao lưu cho tác vụ hằng ngày. Ổn ⇒ None; có vấn đề ⇒ chuỗi mô tả (báo Telegram), không văng."""
    if not dst:
        return "sao lưu: chưa đặt paths.backup_dir trong config/settings.yaml — dữ liệu chỉ có một bản trên máy này"
    try:
        s = backup_tree(src, dst)
    except Exception as exc:
        return f"sao lưu lỗi: {type(exc).__name__}: {exc}"
    log.info("sao lưu %s → %s: chép %d (%.1f MB), bỏ qua %d", src, dst, s["copied"], s["bytes"] / 1e6, s["skipped"])
    if s["errors"]:
        return f"sao lưu: {len(s['errors'])} file lỗi (chạy lại sẽ chép bù): " + "; ".join(s["errors"][:3])
    return None
