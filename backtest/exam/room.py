"""Máy chấm: chơi một ý trên nến rồi ra điểm từng ngày. Sân tập, diễn tập và phòng thi dùng CHUNG các hàm ở đây."""
from __future__ import annotations

import copy
import hashlib
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Callable, Sequence

from backtest.engine import BacktestEngine, detect_lookahead
from backtest.exam.bars import BarsError, adr_table, day_ranges
from backtest.exam.rules import RULES, Rules, day_scores
from backtest.report import TradeRecord
from backtest.robustness import with_overrides
from core.calendar import TradingCalendar
from core.models import Bar, SignalAction
from core.settings import Settings
from strategy.base import Strategy, history_days

# exam.fill_cost → (spread giả, số lệnh/phiên tối thiểu ở sân tập); research/log.md 23/12/2026, luật 1
FILL_COST = {"measured": (0, 0.56), "assumed": (1, 0.87)}


def _fill_cost(settings: Settings) -> tuple[int, float]:
    case = settings.require("exam.fill_cost")
    if case not in FILL_COST:
        raise ValueError(f"exam.fill_cost phải là {' hoặc '.join(FILL_COST)}")
    return FILL_COST[case]


def min_per_day(settings: Settings) -> float:
    return _fill_cost(settings)[1]


def exam_settings(settings: Settings, rules: Rules = RULES) -> Settings:
    """Bản sao settings cho máy chấm: phí của bản luật, thuế theo giá khớp, phút thiếu không bị coi là mất dữ liệu.

    Giới hạn rủi ro giữ như bot live, riêng lỗ ngày co theo ADR10 (`play`).
    """
    settings.require("exam.stop_fill")
    point = float(settings.require("contract.multiplier_vnd_per_point"))
    return with_overrides(settings, {
        "backtest.synthetic_spread_ticks": _fill_cost(settings)[0],
        "backtest.slippage_ticks": 1,
        "fees.broker_fee_vnd_per_contract": rules.fixed_fee_points * point,
        "fees.exchange_fee_vnd_per_contract": 0,
        "fees.clearing_fee_vnd_per_contract": 0,
        "fees.tax_vnd_per_contract": 0,
        "fees.tax_vnd_per_point": rules.tax_rate * point,
        "risk.flatten_on_feed_silence_seconds": 3600,       # Entrade bỏ phút không khớp lệnh; lỗ dài nhất từ 2020 là 20 phút
    })


@dataclass(frozen=True)
class Played:
    trades: list[TradeRecord]
    days: list[date]                                        # phiên có ADR10 ⇒ chấm được; mẫu số của số lệnh/phiên
    scores: dict[date, float]                               # ngày vào lệnh → Σ lãi ròng / ADR10

    def fingerprint(self) -> str:
        rows = [(t.symbol, t.side, t.qty, t.entry_ts, t.entry_price, t.exit_ts, t.exit_price) for t in self.trades]
        return hashlib.sha256(repr((rows, sorted(self.scores.items()))).encode()).hexdigest()


def build(idea: type, settings: Settings) -> Strategy:
    """Đối tượng MỚI mỗi lượt (dùng lại là mang trạng thái cũ), với bản sao settings riêng."""
    own = Settings(copy.deepcopy(settings.raw))
    return idea.from_settings(own) if hasattr(idea, "from_settings") else idea()


def play(idea: type, bars: Sequence[Bar], settings: Settings, cal: TradingCalendar, rules: Rules = RULES) -> Played:
    """Một lượt chơi trên nến đã xếp theo giờ. `settings` lấy từ `exam_settings`."""
    adr = adr_table(day_ranges(bars, cal), cal, rules.adr_days)

    def day_loss(d: date):
        return rules.day_loss_adr * adr[d] if adr.get(d) else None
    res = BacktestEngine(settings, build(idea, settings), calendar=cal, daily_loss_points=day_loss,
                         stop_depth=float(settings.require("exam.stop_fill"))).run_bars(bars)
    overnight = [t.entry_ts.date() for t in res.trades if t.entry_ts.date() != t.exit_ts.date()]
    overnight += [t.entry_ts.date() for t in res.open_trades]
    if overnight:
        raise BarsError(f"{overnight[0]}: nến đứt trước giờ đóng vị thế, không chấm được")
    return Played(res.trades, [d for d, x in adr.items() if x is not None], day_scores(res.trades, adr, rules))


def looks_ahead(make: Callable[[Sequence[Bar]], Strategy], bars: Sequence[Bar], settings: Settings, cal: TradingCalendar,
                cuts: int = 20) -> bool:
    """`detect_lookahead` với mốc cắt đặt NGAY tại lúc ra tín hiệu (mốc ngẫu nhiên gần như không bắt được gì)."""
    strategy = make(bars)
    keep = history_days(strategy) + 2
    found = BacktestEngine(settings, strategy, calendar=cal).run_bars(bars).signals
    times = sorted({ts for ts, s in found if s.action is not SignalAction.HOLD})
    if not times:
        raise ValueError("Ý không ra tín hiệu nào trên nến giả")
    days = sorted({b.start.date() for b in bars})
    for i in range(min(cuts, len(times))):
        cut = times[i * len(times) // min(cuts, len(times))]
        at = days.index(cut.date())
        first, last = days[max(0, at - keep)], days[min(len(days) - 1, at + 1)]
        part = [b for b in bars if first <= b.start.date() <= last]
        if detect_lookahead(settings, make, part, cut, calendar=cal).detected:
            return True
    return False
