"""Lệnh dồn lại trong giờ nghỉ trưa.

Kiểu: đảo chiều sau dồn lệnh
Lý do: suốt 90 phút nghỉ, quyết định của nhiều người dồn lại rồi cùng khớp trong vài phút đầu buổi chiều, lúc sổ lệnh còn mỏng. Họ trả giá xấu để
    được khớp ngay; người chờ vài phút rồi đứng bên kia được trả công.
Nguồn: Grossman, Miller (1988), Liquidity and Market Structure; Nagel (2012), Evaporating Liquidity. Số: năm phút đầu là lúc lệnh dồn khớp, ngưỡng
    khoảng nửa độ lệch của quãng đó (ước), giữ 30 phút.
"""
from dataclasses import dataclass
from datetime import time

from strategy.template import Template


@dataclass
class LunchQueue(Template):
    side: int = -1
    threshold: float = 0.05
    hold: int = 30
    stop_adr: float = 0.2

    def signal(self, today, history, adr):
        if today[-1].start.time() != time(13, 4):
            return None
        am = [b for b in today if b.start.time() < time(11, 30)]
        return (today[-1].close - am[-1].close) / adr if am else None
