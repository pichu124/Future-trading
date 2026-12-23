"""Ý mẫu cho test phòng thi: theo chiều giờ đầu, stop 0,4·ADR10, thoát 14:19. KHÔNG phải ý xin thi."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import time, timedelta

from core.models import Signal, SignalAction
from strategy.indicators import adr_before


@dataclass
class FirstHour:
    history_days: int = 10
    min_move: float = 0.02
    _done: set = field(default_factory=set)

    def on_bar(self, bar, ctx):
        day, now = bar.start.date(), bar.start + timedelta(seconds=bar.interval_s)
        if ctx.position_qty and bar.start.time() >= time(14, 19):
            return [Signal(SignalAction.EXIT, now, bar.symbol, reason="hết giờ")]
        if bar.start.time() < time(9, 59) or day in self._done:
            return []
        self._done.add(day)
        adr = adr_before(ctx.history, day, self.history_days)
        if adr is None:
            return []
        move = bar.close - ctx.bars_today[0].open
        if abs(move) < self.min_move * adr:
            return []
        side = 1 if move > 0 else -1
        return [Signal(SignalAction.ENTER_LONG if side > 0 else SignalAction.ENTER_SHORT, now, bar.symbol,
                       stop_loss=round(bar.close - side * 0.4 * adr, 1), qty=1, reason="giờ đầu")]
