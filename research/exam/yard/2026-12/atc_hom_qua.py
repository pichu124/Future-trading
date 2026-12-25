"""Trả lại cú đẩy giá của phiên ATC hôm qua.

Kiểu: đảo chiều sau áp lực đóng cửa
Lý do: người phải khớp đúng giá đóng cửa (đóng vị thế trước khi qua đêm, quỹ bám chỉ số) chịu giá xấu trong 15 phút ATC vì họ cần xong việc
    chứ không cần giá tốt. Cú đẩy đó không mang tin, nên sáng sau giá trả lại một phần cho người đứng bên kia.
Nguồn: Bogousslavsky, Muravyev (2023), Who trades at the close? Implications for price discovery and liquidity; Grossman, Miller (1988). Không
    dùng dữ liệu Việt Nam. Số: ngưỡng 0,04 ADR là khoảng nửa cú đẩy ATC thường gặp (ước), giữ một giờ vì áp lực thanh khoản tan nhanh.
"""
from dataclasses import dataclass
from datetime import time

from strategy.template import Template


@dataclass
class ClosingPush(Template):
    side: int = -1
    threshold: float = 0.04
    hold: int = 60
    stop_adr: float = 0.3
    push: float = None

    def morning(self, history, adr):
        self.push = None
        last = history[-1].start.date()
        before = [b for b in history if b.start.date() == last and b.start.time() < time(14, 30)]
        if before and history[-1].start.time() > time(14, 30):
            self.push = (history[-1].close - before[-1].close) / adr

    def signal(self, today, history, adr):
        return self.push if today[-1].start.time() == time(9, 15) else None
