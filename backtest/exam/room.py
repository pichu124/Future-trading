"""Máy chấm: chơi một ý trên nến rồi ra điểm từng ngày. Sân tập, diễn tập và phòng thi dùng CHUNG các hàm ở đây."""
from __future__ import annotations

import copy
import hashlib
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Callable, Sequence

from backtest import fence
from backtest.engine import BacktestEngine, detect_lookahead
from backtest.exam.bars import BarsError, adr_table, day_ranges, load
from backtest.exam.rules import RULES, Rules, day_scores, false_alarm
from backtest.report import TradeRecord
from backtest.robustness import with_overrides
from core.calendar import TradingCalendar
from core.models import Bar, SignalAction
from core.settings import Settings
from strategy.base import Strategy, history_days

# exam.fill_cost → (spread giả, số lệnh/phiên tối thiểu ở sân tập); research/log.md 23/12/2026, luật 1
FILL_COST = {"measured": (0, 0.56), "assumed": (1, 0.87)}


class BadIdea(ValueError):
    """Ý không qua phép thử lúc chạy. Chưa mở phòng thi nên không tốn lượt."""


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
        raise BadIdea("ý không ra tín hiệu nào")
    days = sorted({b.start.date() for b in bars})
    for i in range(min(cuts, len(times))):
        cut = times[i * len(times) // min(cuts, len(times))]
        at = days.index(cut.date())
        first, last = days[max(0, at - keep)], days[min(len(days) - 1, at + 1)]
        part = [b for b in bars if first <= b.start.date() <= last]
        if detect_lookahead(settings, make, part, cut, calendar=cal).detected:
            return True
    return False


def reads_price_level(idea: type, bars: Sequence[Bar], settings: Settings, cal: TradingCalendar, rules: Rules = RULES) -> bool:
    """Lệnh vào đổi cả khi cộng 500 điểm lẫn khi nhân đôi mọi giá ⇒ ý dựa vào mức giá tuyệt đối (thuộc lòng đáy, đỉnh lịch sử).

    Ngưỡng theo điểm không đổi ở phép cộng, theo % không đổi ở phép nhân, theo ADR không đổi ở cả hai."""
    def entries(k: float, plus: float) -> set:
        moved = [replace(b, **{f: round(getattr(b, f) * k + plus, 1) for f in ("open", "high", "low", "close")}) for b in bars]
        return {(t.entry_ts, t.side) for t in play(idea, moved, settings, cal, rules).trades}
    base = entries(1, 0)
    return all(len(base & other) < 0.95 * max(len(base), len(other)) for other in (entries(1, 500), entries(2, 0)))


def yard(idea: type, store: Path, settings: Settings, cal: TradingCalendar,
         parts: Sequence[tuple[date, date]] = fence.spans(fence.YARD), cuts: int = 10, rules: Rules = RULES) -> dict:
    """Số liệu để đăng ký, đo ở sân tập bằng đúng máy chấm. Hai đoạn chơi RIÊNG vì ngày niêm phong nằm giữa."""
    cfg, rules = exam_settings(settings, rules), replace(rules, last_day=parts[-1][1])
    days: list[date] = []
    trades, scores = 0, {}
    for first, last in parts:
        bars = load(store, first, last, cal, "research")
        if looks_ahead(lambda _: build(idea, cfg), bars, cfg, cal, cuts):
            raise BadIdea("ý nhìn trước: tín hiệu đổi khi nến tương lai đổi")
        if reads_price_level(idea, bars, cfg, cal, rules):
            raise BadIdea("ý dựa vào mức giá tuyệt đối: lệnh vào đổi khi dời hoặc nhân mọi giá; viết ngưỡng theo ADR")
        got = play(idea, bars, cfg, cal, rules)
        scorable = set(got.days)
        days += got.days
        trades += sum(t.entry_ts.date() in scorable for t in got.trades)
        scores |= got.scores
    return {"days": len(days), "trades": trades, "per_day": round(trades / len(days), 4),
            "net_adr": round(sum(scores.values()), 4),
            "false_alarm": round(false_alarm(list(scores.values()), len(scores) / len(days), rules), 4)}
