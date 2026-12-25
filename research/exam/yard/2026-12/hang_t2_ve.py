"""Cổ phiếu mua hai phiên trước về tài khoản lúc 13:00.

Kiểu: áp lực bán theo lịch thanh toán
Lý do: cổ phiếu mua ngày T chỉ bán được từ 13:00 ngày T+2. Người mua hôm đó đang lãi thì vội chốt, đang lỗ thì ôm lại (hiệu ứng ngược vị thế), nên
    đầu giờ chiều cung cổ phiếu nhiều khi giá trên giá vốn của họ và ít khi giá dưới. Họ bỏ phần tăng tiếp để được cảm giác chắc lãi.
Nguồn: Odean (1998), Are Investors Reluctant to Realize Their Losses?; quy định thanh toán T+2 trưa của VSDC áp dụng từ 29/08/2022, trước đó hàng về
    sau giờ giao dịch nên cơ chế này chưa có. Số: 0,3 ADR xấp xỉ phí và thuế một vòng cổ phiếu, lãi ít hơn thì chưa đáng chốt; giữ một giờ.
"""
from dataclasses import dataclass
from datetime import time

from strategy.template import Template


@dataclass
class SharesArrive(Template):
    side: int = -1
    threshold: float = 0.3
    hold: int = 60
    stop_adr: float = 0.3
    cost: float = None

    def morning(self, history, adr):
        self.cost = None
        days = sorted({b.start.date() for b in history})
        paid = [b.close for b in history if b.start.date() == days[-2]]
        self.cost = sum(paid) / len(paid)

    def signal(self, today, history, adr):
        if today[-1].start.time() != time(13, 0) or self.cost is None:
            return None
        return (today[-1].close - self.cost) / adr
