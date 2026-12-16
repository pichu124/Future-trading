"""monitoring/procmem.py: chỉ dùng cho log chẩn đoán RAM (sự cố 16/12/2026) — không bao giờ văng lỗi."""
import sys

import monitoring.procmem as pm


def test_reports_this_process_on_this_os():
    info = pm.memory_info()
    assert info.get("peak_rss_mb", 0) > 0
    assert "peak_rss_mb=" in pm.memory_summary(info)


def test_never_raises(monkeypatch):
    def boom():
        raise OSError("không có API")
    monkeypatch.setattr(pm, "_windows", boom)
    monkeypatch.setattr(pm, "_posix", boom)
    assert pm.memory_info() == {}
    assert pm.memory_summary() == "không đọc được"


def test_windows_branch_is_guarded_off_windows(monkeypatch):
    """Ép nhánh Windows trên Linux/CI: ctypes.WinDLL không có ⇒ trả {} chứ không văng."""
    if sys.platform == "win32":
        return
    monkeypatch.setattr(pm.sys, "platform", "win32")
    assert pm.memory_info() == {}
