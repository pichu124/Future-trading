"""Cú sốc đã ngừng.

Kiểu: trả công cho người cấp thanh khoản
Lý do: người bị gọi ký quỹ hoặc chạm stop phải ra ngay trong vài phút và chịu giá xấu. Khi áp lực đó ngừng (ba phút không còn đỉnh hay đáy mới) thì
    giá hồi một phần; phần hồi là tiền họ trả để được ra ngay.
Nguồn: Nagel (2012), Evaporating Liquidity; Grossman, Miller (1988). Họ hàng của #5 (lệch VWAP, đã trượt) và P2 (một phút cực mạnh, chưa đo), khác ở
    chỗ đợi áp lực ngừng. Số: 0,2 ADR trong 10 phút là khoảng hai độ lệch; giữ 20 phút, gấp đôi quãng sốc; stop 0,15 ADR.
"""
from dataclasses import dataclass
from datetime import timedelta

from strategy.template import Template


@dataclass
class ShockOver(Template):
    side: int = -1
    threshold: float = 0.2
    hold: int = 20
    stop_adr: float = 0.15

    def signal(self, today, history, adr):
        if len(today) < 14:
            return None
        first, shock, calm = today[-14], today[-13:-3], today[-3:]
        if calm[-1].start - first.start > timedelta(minutes=20):       # vắt qua giờ nghỉ
            return None
        push = shock[-1].close - first.close
        if push > 0 and max(b.high for b in calm) > max(b.high for b in shock):
            return None
        if push < 0 and min(b.low for b in calm) < min(b.low for b in shock):
            return None
        return push / adr
