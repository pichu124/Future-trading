"""Mười lăm phút chưa có chỉ số.

Kiểu: đảo chiều khi thị trường cơ sở mở cửa
Lý do: từ 09:00 tới 09:15 hợp đồng đã khớp liên tục còn cổ phiếu VN30 đang gom lệnh ATO, nên chưa có chỉ số để neo. Người vội (đa số là cá nhân)
    trả giá xấu để có vị thế ngay; khi cổ phiếu khớp thật từ 09:15 thì phần đi quá được kéo về.
Nguồn: Admati, Pfleiderer (1988), A Theory of Intraday Patterns; giờ giao dịch của HOSE và HNX. Họ hàng xa của #6 (lấp gap qua đêm) nhưng đo đoạn
    09:00–09:15 chứ không đo gap. Số: ngưỡng nửa độ lệch của 15 phút đầu (ước), giữ 45 phút là lúc cổ phiếu đã khớp ổn định.
"""
from dataclasses import dataclass
from datetime import time

from strategy.template import Template


@dataclass
class BeforeCash(Template):
    side: int = -1
    threshold: float = 0.07
    hold: int = 45
    stop_adr: float = 0.25

    def signal(self, today, history, adr):
        if today[-1].start.time() != time(9, 15):
            return None
        early = [b for b in today if b.start.time() < time(9, 15)]
        return (early[-1].close - early[0].open) / adr if early else None
