"""Người mua đuổi bị kẹt trên đỉnh hôm qua.

Kiểu: phá mức cũ thất bại
Lý do: nhiều người mua đuổi khi giá vượt đỉnh hôm qua (bán đuổi khi thủng đáy) và đặt stop ngay phía trong. Giá quay lại phía trong thì họ kẹt và
    phải đóng bằng lệnh thị trường; tiền stop của họ trả cho người đứng chiều ngược lại.
Nguồn: Osler (2005), Stop-loss orders and price cascades in currency markets. Khác ORB (#1, #2): mức là đỉnh đáy hôm qua, và chỉ vào khi cú phá đã
    hỏng. Số: ra ngoài và quay vào đều ít nhất 0,05 ADR để không phải nhiễu; giữ một giờ, stop 0,25 ADR.
"""
from dataclasses import dataclass

from strategy.template import Template


@dataclass
class FailedBreak(Template):
    side: int = -1
    threshold: float = 0.05
    hold: int = 60
    stop_adr: float = 0.25
    top: float = None
    bottom: float = None

    def morning(self, history, adr):
        last = [b for b in history if b.start.date() == history[-1].start.date()]
        self.top, self.bottom = max(b.high for b in last), min(b.low for b in last)

    def signal(self, today, history, adr):
        above = max(b.high for b in today) >= self.top + self.threshold * adr
        below = min(b.low for b in today) <= self.bottom - self.threshold * adr
        if above == below:                                     # chưa phá bên nào, hoặc đã phá cả hai
            return None
        back = self.top - today[-1].close if above else today[-1].close - self.bottom
        if back <= 0:
            return None
        return back / adr if above else -back / adr
