"""Phát hiện tiến trình bị TREO (cả vòng sự kiện đứng yên) — khác với mất kết nối.

Sự cố 01/12/2026: recorder đứng yên 10:05 → 11:15 vì cửa sổ console bị chọn chữ (QuickEdit của Windows chặn ghi ra
màn hình ⇒ chặn cả chương trình); khi chạy lại chỉ thấy "mất kết nối" — nghe như chuyện thường. Khi tiến trình treo,
mọi cơ chế an toàn bên trong nó (ngừng vì im lặng feed, đóng vị thế, heartbeat) cũng treo theo ⇒ chỉ phát hiện được
SAU khi chạy lại, bằng cách đo khoảng thời gian giữa hai vòng.

Đo bằng cả đồng hồ đơn điệu lẫn đồng hồ hệ thống, lấy cái lớn hơn: máy ngủ có thể không làm đồng hồ đơn điệu chạy;
đồng hồ hệ thống lùi (đồng bộ NTP) thì bỏ qua.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Callable, Optional


class StallDetector:
    """Gọi `tick()` mỗi vòng (kỳ vọng mỗi `expected_s` giây). Trả số giây đã trôi nếu trễ hơn kỳ vọng > `threshold_s`."""

    def __init__(self, threshold_s: float, expected_s: float = 1.0,
                 mono: Callable[[], float] = time.monotonic, wall: Callable[[], float] = time.time):
        if threshold_s <= 0:
            raise ValueError("threshold_s phải > 0")
        self.threshold_s, self.expected_s = float(threshold_s), float(expected_s)
        self._mono, self._wall = mono, wall
        self._last_mono, self._last_wall = mono(), wall()

    def reset(self) -> None:
        """Đo lại từ bây giờ (vd sau khi khởi động chờ OTP — chờ có chủ đích không phải treo)."""
        self._last_mono, self._last_wall = self._mono(), self._wall()

    def tick(self) -> Optional[float]:
        m, w = self._mono(), self._wall()
        elapsed = max(m - self._last_mono, w - self._last_wall)
        self._last_mono, self._last_wall = m, w
        return elapsed if elapsed - self.expected_s > self.threshold_s else None


def stall_message(seconds: float, resumed_at: datetime, what: str = "Tiến trình", icon: str = "⚠️") -> str:
    length = f"{seconds / 60:.0f} phút" if seconds >= 60 else f"{seconds:.0f} giây"
    since = resumed_at - timedelta(seconds=seconds)
    return (f"{icon} {what} bị TREO {length} ({since:%H:%M:%S}→{resumed_at:%H:%M:%S}) rồi chạy lại. Nguyên nhân hay gặp: "
            f"máy ngủ, hoặc cửa sổ console bị click/chọn chữ (QuickEdit — bấm Esc để chạy tiếp). "
            f"Dữ liệu trong khoảng này bị mất.")
