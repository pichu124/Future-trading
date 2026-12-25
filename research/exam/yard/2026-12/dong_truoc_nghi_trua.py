"""Đóng bớt trước giờ nghỉ trưa.

Kiểu: đảo chiều sau giờ nghỉ
Lý do: người giữ lệnh đòn bẩy không muốn kẹt 90 phút không giao dịch được, nên đóng bớt trong nửa giờ cuối buổi sáng bất kể giá. Chiều họ vào lại,
    áp lực đó đảo ngược; họ trả tiền để khỏi chịu rủi ro lúc nghỉ.
Nguồn: Hong, Wang (2000), Trading and Returns under Periodic Market Closures. Khác #3: #3 đo cả buổi sáng và đi theo, ý này chỉ đo nửa giờ cuối.
    Số: ngưỡng khoảng nửa độ lệch của nửa giờ vắng khách (ước), giữ một giờ đầu buổi chiều.
"""
from dataclasses import dataclass
from datetime import time

from strategy.template import Template


@dataclass
class BeforeLunch(Template):
    side: int = -1
    threshold: float = 0.06
    hold: int = 60
    stop_adr: float = 0.25

    def signal(self, today, history, adr):
        if today[-1].start.time() != time(13, 0):
            return None
        end = [b for b in today if time(11, 0) <= b.start.time() < time(11, 30)]
        return (end[-1].close - end[0].open) / adr if end else None
