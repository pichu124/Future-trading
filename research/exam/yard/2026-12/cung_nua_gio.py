"""Cùng nửa giờ của các phiên trước.

Kiểu: chu kỳ theo giờ trong ngày
Lý do: tổ chức chia một lệnh lớn ra nhiều ngày và khớp vào cùng khung giờ mỗi ngày, vì họ bị chấm theo lịch khớp chứ không theo từng giá. Khung
    nào mười phiên qua đều bị đẩy một chiều thì hôm nay còn bị đẩy tiếp.
Nguồn: Heston, Korajczyk, Sadka (2010), Intraday Patterns in the Cross-section of Stock Returns. Tài liệu của repo ghi hiệu ứng chỉ cỡ 3 điểm cơ bản.
    Số: 0,08 ADR là hơn một độ lệch của trung bình mười nửa giờ (ước), chỉ lấy khung lệch rõ; giữ đúng nửa giờ.
"""
from dataclasses import dataclass

from strategy.template import Template


@dataclass
class SameHalfHour(Template):
    side: int = 1
    threshold: float = 0.08
    hold: int = 30
    stop_adr: float = 0.2
    usual: dict = None

    def morning(self, history, adr):
        days = len({b.start.date() for b in history})
        total = {}
        for b in history:
            t = b.start.time()
            slot = (t.hour, t.minute // 30)
            total[slot] = total.get(slot, 0) + b.close - b.open
        self.usual = {k: v / days / adr for k, v in total.items()}

    def signal(self, today, history, adr):
        t = today[-1].start.time()
        if t.minute % 30 != 29:
            return None
        # nến cuối của nửa giờ này: hỏi nửa giờ kế tiếp; nửa giờ sau 11:29 là giờ nghỉ nên không có
        return self.usual.get((t.hour, 1) if t.minute < 30 else (t.hour + 1, 0))
