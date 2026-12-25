"""Gần đỉnh hay đáy của 20 phiên.

Kiểu: neo vào mức giá cũ
Lý do: người ta lấy đỉnh và đáy gần đây làm mốc: gần đỉnh thì thấy đắt nên bán sớm, gần đáy thì thấy rẻ nên mua sớm, dù tin chưa phản ánh hết. Họ
    nhường phần đi tiếp cho người theo chiều đó.
Nguồn: George, Hwang (2004), The 52-Week High and Momentum Investing (cổ phiếu Mỹ, thang tháng). Repo đã thấy ở #7 rằng cuối 2025 giá hay đi tiếp
    chiều hôm trước, nên ý này không hoàn toàn mới với sân tập. Số: 0,5 là nằm trong một phần tư trên cùng hoặc dưới cùng của vùng giá; giữ cả ngày.
"""
from dataclasses import dataclass
from datetime import time

from strategy.template import Template


@dataclass
class NearExtreme(Template):
    side: int = 1
    threshold: float = 0.5
    hold: int = 240
    stop_adr: float = 0.4
    history_days: int = 20
    top: float = None
    bottom: float = None

    def morning(self, history, adr):
        self.top, self.bottom = max(b.high for b in history), min(b.low for b in history)

    def signal(self, today, history, adr):
        if today[-1].start.time() != time(9, 15):
            return None
        return 2 * (today[-1].close - self.bottom) / (self.top - self.bottom) - 1
