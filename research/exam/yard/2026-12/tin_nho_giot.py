"""Tin nhỏ giọt.

Kiểu: phản ứng chậm với tin rải đều
Lý do: giá nhích từng chút một chiều thì ít người để ý, còn một cú nhảy thì ai cũng thấy. Người chú ý có hạn phản ứng chậm với tin tới rải rác và
    bán (mua) quá sớm cho người theo chiều đó.
Nguồn: Da, Gurun, Warachka (2014), Frog in the Pan: Continuous Information and Momentum (cổ phiếu Mỹ, thang tháng). Họ hàng của #11 (đà trong ngày,
    đã trượt) nhưng đếm số nến cùng chiều, không đo giá đã đi bao xa. Số: 60 nến; 0,2 là khoảng 36 nến lên và 24 nến xuống; giữ bằng quãng đo.
"""
from dataclasses import dataclass

from strategy.template import Template


@dataclass
class SlowDrip(Template):
    side: int = 1
    threshold: float = 0.2
    hold: int = 60
    stop_adr: float = 0.3

    def signal(self, today, history, adr):
        if len(today) < 60:
            return None
        last = today[-60:]
        count = sum((b.close > b.open) - (b.close < b.open) for b in last) / 60
        return count if count * (last[-1].close - last[0].open) > 0 else None
