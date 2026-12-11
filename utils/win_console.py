"""Chặn hai nguyên nhân làm cả tiến trình đứng im trên Windows (sự cố 01/12/2026, `monitoring/stall.py`).

Recorder đứng yên 10:05 → 11:15 và 11:18 → 12:11 ngày 01/12 (log không có cả dòng thống kê mỗi phút) ⇒ mất ~83 phút
tick phiên sáng, hụt 75.425 HĐ. `monitoring/stall.py` chỉ BÁO sau khi chạy lại; module này CHẶN trước:

- `disable_quick_edit()`: tắt QuickEdit của cửa sổ console — bấm/chọn chữ trong cửa sổ không còn treo chương trình
  (QuickEdit chặn ghi ra màn hình ⇒ chặn mọi lệnh `print`/log ra console ⇒ chặn cả vòng sự kiện).
- `keep_awake()`: `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` — máy không tự ngủ khi tiến trình còn
  chạy; Windows tự bỏ khi tiến trình thoát. Không giữ màn hình sáng.

Không phải Windows / không có console (Task Scheduler chạy ẩn) ⇒ không làm gì, trả lý do. Không bao giờ văng.
"""
from __future__ import annotations

import sys
from typing import Any, Optional

STD_INPUT_HANDLE = -10
ENABLE_QUICK_EDIT_MODE = 0x0040
ENABLE_EXTENDED_FLAGS = 0x0080
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def _kernel32() -> Optional[Any]:
    if sys.platform != "win32":
        return None
    import ctypes
    return ctypes.windll.kernel32


def disable_quick_edit(kernel32: Any = None) -> str:
    """Tắt QuickEdit (giữ nguyên các cờ khác). Trả mô tả kết quả để ghi log."""
    k = kernel32 if kernel32 is not None else _kernel32()
    if k is None:
        return "không phải Windows ⇒ bỏ qua QuickEdit"
    import ctypes
    try:
        handle = k.GetStdHandle(STD_INPUT_HANDLE)
        mode = ctypes.c_uint32()
        if not handle or not k.GetConsoleMode(handle, ctypes.byref(mode)):
            return "không có cửa sổ console ⇒ không cần tắt QuickEdit"
        if not mode.value & ENABLE_QUICK_EDIT_MODE:
            return "QuickEdit đã tắt sẵn"
        new = (mode.value & ~ENABLE_QUICK_EDIT_MODE) | ENABLE_EXTENDED_FLAGS
        if not k.SetConsoleMode(handle, new):
            return "tắt QuickEdit thất bại (SetConsoleMode)"
        return "đã tắt QuickEdit của console"
    except Exception as exc:                        # không được làm hỏng recorder/runner
        return f"tắt QuickEdit lỗi: {type(exc).__name__}: {exc}"


def keep_awake(kernel32: Any = None) -> str:
    """Không cho máy tự ngủ khi tiến trình còn chạy. Trả mô tả kết quả để ghi log."""
    k = kernel32 if kernel32 is not None else _kernel32()
    if k is None:
        return "không phải Windows ⇒ bỏ qua chống ngủ"
    try:
        if not k.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED):
            return "chống ngủ thất bại (SetThreadExecutionState)"
        return "đã chặn máy tự ngủ trong lúc chạy"
    except Exception as exc:
        return f"chống ngủ lỗi: {type(exc).__name__}: {exc}"


def guard_process() -> list[str]:
    """Gọi đầu `main()` của recorder / runner."""
    return [disable_quick_edit(), keep_awake()]
