"""Khuôn vào/ra chung của các ý trong ngày: một ý chỉ là hàm `signal` và bốn số (CLAUDE.md mục 6b, docs/san_tap.md).

1. Cuối mỗi nến 1 phút, từ 09:16, hỏi `signal` một con số: dấu là chiều, độ lớn so với `threshold`. None = ở dưới ngưỡng.
2. Vào 1 hợp đồng đúng ở nến mà tín hiệu vừa tới ngưỡng (hoặc đã ở trên ngay lần hỏi đầu trong ngày), khi đang không giữ gì: theo dấu nếu
   `side` = 1, ngược dấu nếu `side` = -1. Còn trên ngưỡng thì vẫn là lần đó, không vào thêm; tụt xuống dưới hoặc đổi chiều rồi vượt lại mới
   là lần khác.
3. Stop đặt cách giá đóng nến tín hiệu `stop_adr` lần ADR10 (biên độ trung bình 10 phiên trước). Không có chốt lời.
4. Thoát khi chạm stop, khi đã giữ `hold` nến, hoặc khi bot đóng hết (lỗ ngày chạm giới hạn, sắp tới ATC). Đang giữ thì không đảo chiều.

Thiếu ADR10 thì hôm đó không làm gì. Giới hạn số lệnh, lỗ ngày, giờ vào cuối là việc của risk_manager.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Optional, Sequence

from core.models import Bar, Signal, SignalAction
from strategy.base import StrategyContext
from strategy.indicators import adr_before

_ADR_DAYS = 10
_FROM = time(9, 16)                          # một phút sau khi risk_manager cho vào: đồng hồ máy chậm một giây cũng không mất lệnh


@dataclass
class Template:
    side: int                                # 1 = theo dấu tín hiệu, -1 = ngược dấu
    threshold: float                         # |tín hiệu| từ mức này trở lên thì vào
    hold: int                                # số nến giữ
    stop_adr: float                          # khoảng cách tới stop, tính bằng số lần ADR10
    history_days: int = _ADR_DAYS
    _today: Optional[date] = None
    _adr: Optional[float] = None
    _way: int = 0                            # chiều mà tín hiệu đang vượt ngưỡng; 0 = đang ở dưới
    _asked: int = 0                          # lệnh vào được đặt ở cuối nến thứ mấy của ngày; 0 = lệnh không do lần chạy này đặt

    def __post_init__(self) -> None:
        if self.side not in (1, -1):
            raise ValueError("side phải là 1 hoặc -1")
        if not 0 < self.threshold < math.inf:
            raise ValueError("threshold phải lớn hơn 0")
        if not 1 <= self.hold < math.inf or self.hold != int(self.hold):
            raise ValueError("hold phải là số nến, từ 1 trở lên; giữ tới lúc bot đóng hết thì viết 240")
        if not 0 < self.stop_adr < math.inf:
            raise ValueError("stop_adr phải lớn hơn 0")
        if self.history_days < _ADR_DAYS:
            raise ValueError(f"history_days phải từ {_ADR_DAYS} trở lên: khuôn cần chừng đó phiên để tính ADR10")

    def signal(self, today: Sequence[Bar], history: Sequence[Bar], adr: float) -> Optional[float]:
        """Của ý. Chỉ dùng nến đã đóng: `today` có cả nến vừa đóng, `history` là các phiên trước. None = ở dưới ngưỡng: tín hiệu tính thưa hơn
        mỗi phút thì ở các phút giữa phải trả lại số cũ."""
        raise NotImplementedError

    def morning(self, history: Sequence[Bar], adr: float) -> None:
        """Của ý, nếu cần: tính một lần đầu ngày những gì chỉ phụ thuộc các phiên trước."""

    def on_bar(self, bar: Bar, ctx: StrategyContext) -> Sequence[Signal]:
        now, done = bar.start + timedelta(seconds=bar.interval_s), len(ctx.bars_today)
        if bar.start.date() != self._today:
            self._today, self._way, self._asked = bar.start.date(), 0, 0
            self._adr = None
            adr = adr_before(ctx.history, self._today, _ADR_DAYS)
            if adr:
                self.morning(ctx.history, adr)
            self._adr = adr                          # sau cùng: morning() báo lỗi thì hôm đó không vào lệnh theo con số chưa tính xong
        x = self.signal(ctx.bars_today, ctx.history, self._adr) if self._adr and now.time() >= _FROM else None
        way = 0 if x is None or not abs(x) >= self.threshold else self.side if x > 0 else -self.side      # NaN thì cũng là 0
        fresh, self._way = way and way != self._way, way
        if ctx.position_qty:
            return [Signal(SignalAction.EXIT, now, bar.symbol, reason=f"đã giữ {self.hold} nến")] if done - self._asked >= self.hold else []
        if not fresh:
            return []
        self._asked = done
        stop = round(bar.close - way * max(0.1, self.stop_adr * self._adr), 1)
        return [Signal(SignalAction.ENTER_LONG if way > 0 else SignalAction.ENTER_SHORT, now, bar.symbol, stop_loss=stop,
                       reason=f"tín hiệu {x:+.3g}, ngưỡng {self.threshold:g}; stop {self.stop_adr:g} × ADR10 {self._adr:.1f}")]
