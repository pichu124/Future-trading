"""Máy chấm: chơi một ý trên nến rồi ra điểm từng ngày. Sân tập, diễn tập và phòng thi dùng CHUNG các hàm ở đây."""
from __future__ import annotations

import hashlib
from contextlib import ExitStack
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Callable, ContextManager, Sequence

from backtest import fence
from backtest.engine import BacktestEngine, detect_lookahead
from backtest.exam.bars import BarsError, adr_table, day_ranges, load
from backtest.exam.idea_process import Start
from backtest.exam.rules import RULES, Rules, day_scores, false_alarm
from backtest.report import TradeRecord
from backtest.robustness import with_overrides
from core import contracts
from core.calendar import TradingCalendar
from core.continuous import HistoryBuilder
from core.models import Bar, SignalAction
from core.settings import Settings
from strategy.base import Strategy, history_days

# exam.fill_cost → (spread giả, số lệnh/phiên tối thiểu ở sân tập); research/log.md 23/12/2026, luật 1
FILL_COST = {"measured": (0, 0.56), "assumed": (1, 0.87)}
MAX_GONE = 0.02                                             # tỉ lệ phiên được phép thiếu nến ở mỗi đoạn sân tập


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
    """Bản sao settings cho máy chấm: phí của bản luật, thuế theo giá khớp, độ trễ cố định, phút thiếu không bị coi là mất dữ liệu.

    Giới hạn rủi ro giữ như bot live, trừ hai chỗ: lỗ ngày co theo ADR10 (`play`), và luôn 1 hợp đồng, vì đường giá giả trong nến còn
    tặng lãi cho kiểu chốt từng phần rồi dời stop về giá vốn.
    """
    settings.require("exam.stop_fill")
    point = float(settings.require("contract.multiplier_vnd_per_point"))
    return with_overrides(settings, {
        "backtest.synthetic_spread_ticks": _fill_cost(settings)[0],
        "backtest.slippage_ticks": 1,
        "paper.latency_ms": 300, "paper.latency_jitter_ms": 200, "paper.seed": 0,       # đo lại độ trễ thì paper đổi, thước chấm không
        "fees.broker_fee_vnd_per_contract": rules.fixed_fee_points * point,
        "fees.exchange_fee_vnd_per_contract": 0,
        "fees.clearing_fee_vnd_per_contract": 0,
        "fees.tax_vnd_per_contract": 0,
        "fees.tax_vnd_per_point": rules.tax_rate * point,
        "risk.max_contracts": 1,
        "risk.flatten_on_feed_silence_seconds": 3600,       # Entrade bỏ phút không khớp lệnh; lỗ dài nhất từ 2020 là 20 phút
    })


@dataclass(frozen=True)
class Played:
    trades: list[TradeRecord]
    days: list[date]                                        # phiên có ADR10 ⇒ chấm được; mẫu số của số lệnh/phiên
    scores: dict[date, float]                               # ngày vào lệnh → Σ lãi ròng / ADR10
    signal_times: list[datetime]                            # lúc ý ra tín hiệu (khác HOLD)
    history_days: int                                       # số phiên lịch sử ý cần

    def fingerprint(self) -> str:
        rows = [(t.symbol, t.side, t.qty, t.entry_ts, t.entry_price, t.exit_ts, t.exit_price) for t in self.trades]
        return hashlib.sha256(repr((rows, sorted(self.scores.items()))).encode()).hexdigest()


def play(start: Start, bars: Sequence[Bar], settings: Settings, cal: TradingCalendar, rules: Rules = RULES) -> Played:
    """Một lượt chơi trên nến đã xếp theo giờ, ý bắt đầu với bộ nhớ trắng. `settings` lấy từ `exam_settings`."""
    adr = adr_table(day_ranges(bars, cal), cal, rules.adr_days)

    def day_loss(d: date):
        return rules.day_loss_adr * adr[d] if adr.get(d) else None
    with start(settings) as strategy:
        res = BacktestEngine(settings, strategy, calendar=cal, daily_loss_points=day_loss,
                             stop_depth=float(settings.require("exam.stop_fill"))).run_bars(bars)
        needs = history_days(strategy)
    overnight = [t.entry_ts.date() for t in res.trades if t.entry_ts.date() != t.exit_ts.date()]
    overnight += [t.entry_ts.date() for t in res.open_trades]
    if overnight:
        raise BarsError(f"{overnight[0]}: nến đứt trước giờ đóng vị thế, không chấm được")
    return Played(res.trades, [d for d, x in adr.items() if x is not None], day_scores(res.trades, adr, rules),
                  [ts for ts, s in res.signals if s.action is not SignalAction.HOLD], needs)


def looks_ahead(make: Callable[[Sequence[Bar]], ContextManager[Strategy]], bars: Sequence[Bar], played: Played, settings: Settings,
                cal: TradingCalendar, cuts: int = 20) -> bool:
    """`detect_lookahead` với mốc cắt đặt NGAY tại lúc ra tín hiệu (mốc ngẫu nhiên gần như không bắt được gì)."""
    times, keep = sorted(set(played.signal_times)), played.history_days + 2
    days = sorted({b.start.date() for b in bars})
    for i in range(min(cuts, len(times))):
        cut = times[i * len(times) // min(cuts, len(times))]
        at = days.index(cut.date())
        first, last = days[max(0, at - keep)], days[min(len(days) - 1, at + 1)]
        part = [b for b in bars if first <= b.start.date() <= last]
        with ExitStack() as running:
            if detect_lookahead(settings, lambda data: running.enter_context(make(data)), part, cut, calendar=cal).detected:
                return True
    return False


def _backs(first: date, last: date, n: int) -> list[timedelta]:
    """`n` quãng lùi để đoạn [first, last] nằm rải đều từ ngày chấm đầu tiên tới hết phòng thi; bội của 7 để giữ thứ trong tuần."""
    near, far = (last - RULES.last_day).days, (first - RULES.windows[0]).days
    return [timedelta(days=-(-(near + (far - near) * i // max(1, n - 1)) // 7) * 7) for i in range(n)]


def _comparable(days: Sequence[date], back: timedelta, cal: TradingCalendar, n: int) -> set[date]:
    """Ngày mà ý thấy đúng `n` phiên trước như cũ sau khi lùi: không phiên nào rơi vào ngày nghỉ, và không phải ngày đáo hạn."""
    there = [cal.is_trading_day(d - back) for d in days]
    return {d for i, d in enumerate(days) if all(there[max(0, i - n):i + 1])
            and not any(contracts.is_expiry_day(x, cal) for x in (d, d - back))}


def _path(bars: Sequence[Bar], settings: Settings, cal: TradingCalendar) -> tuple[Bar, ...]:
    """Đường giá liền mạch của cả đoạn: mọi hợp đồng dịch về mức giá của hợp đồng cuối, đúng cách lịch sử được dịch cho ý."""
    trading = cache(lambda d: contracts.trading_contract(d, cal, settings.require("contract.roll_days_before_expiry")))
    history = HistoryBuilder(len(bars), trading, cache(cal.next_trading_day), settings.require("contract.roll_gap_median_minutes"))
    for b in bars:
        history.observe(b)
    for d in sorted({b.start.date() for b in bars}):
        history.close_day(d)
    return history.view(trading(d))


def knows_the_exam(start: Start, bars: Sequence[Bar], played: Played, settings: Settings, cal: TradingCalendar, rules: Rules = RULES,
                   windows: int = 10) -> bool:
    """Cùng đường giá mà mang ngày và mức giá của kỳ thi thì ý vào lệnh khác đi ⇒ nó nhớ ngày, mã hợp đồng hoặc mức giá cũ.

    Mỗi lần dời đưa giá về một mức khác nhau từ 650 tới 1.550. Ngưỡng theo điểm không đổi khi CỘNG, theo phần trăm không đổi khi
    NHÂN, theo ADR không đổi ở cả hai ⇒ chỉ cần giữ nguyên ở một trong hai. Cho lệch 10 %: ý có thể mang trạng thái từ ngày này
    sang ngày khác, và giá làm tròn khác nhau khi nhân."""
    path, roll = _path(bars, settings, cal), settings.require("contract.roll_days_before_expiry")
    days, base, lowest = sorted({b.start.date() for b in path}), path[0].open, min(b.low for b in path)

    def same(change: Callable[[float], Callable[[float], float]]) -> bool:
        for i, back in enumerate(_backs(days[0], days[-1], windows)):
            to, moved = change(650 + 900 * (7 * i % windows) / max(1, windows - 1)), []
            names = {d: {contracts.front_month(d - back, cal)} | {contracts.trading_contract(x, cal, roll) for x in
                     (d - back, cal.next_trading_day(d - back))} for d in days if cal.is_trading_day(d - back)}
            for b in path:
                px = {f: round(to(getattr(b, f)), 1) for f in ("open", "high", "low", "close")}
                moved += [replace(b, symbol=s, start=b.start - back, **px) for s in sorted(names.get(b.start.date(), ()))]
            ok = _comparable(days, back, cal, rules.adr_days)
            here, there = ({(t.entry_ts + shift, t.side) for t in got.trades if t.entry_ts.date() + shift in ok} for got, shift in
                           ((played, timedelta(0)), (play(start, moved, settings, cal, rules), back)))
            if len(here ^ there) > 2 + 0.1 * len(here | there):
                return False
        return True
    return not (same(lambda level: lambda x: x + max(round(level - base), round(100 - lowest))) or
                same(lambda level: lambda x: x * level / base))


def yard(start: Start, store: Path, settings: Settings, cal: TradingCalendar,
         parts: Sequence[tuple[date, date]] = fence.spans(fence.YARD), cuts: int = 10, windows: int = 10, rules: Rules = RULES) -> dict:
    """Số liệu để đăng ký, đo ở sân tập bằng đúng máy chấm. Hai đoạn chơi RIÊNG vì ngày niêm phong nằm giữa."""
    cfg, rules = exam_settings(settings, rules), replace(rules, last_day=parts[-1][1])
    days: list[date] = []
    entries: list[str] = []
    scores, seen = {}, hashlib.sha256()
    for first, last in parts:
        bars = load(store, first, last, cal, "research", settings.require("contract.roll_days_before_expiry"))
        want = [d for d in (first + timedelta(days=i) for i in range((last - first).days + 1)) if cal.is_trading_day(d)]
        gone = sorted(set(want) - set(day_ranges(bars, cal)))
        if len(gone) > MAX_GONE * len(want):
            raise BarsError(f"kho nến sân tập thiếu {len(gone)}/{len(want)} phiên (tháng {', '.join(sorted({f'{d:%Y-%m}' for d in gone}))}): "
                            "tải lại bằng scripts/import_entrade_1m.py")
        seen.update(repr(bars).encode())
        got = play(start, bars, cfg, cal, rules)
        if not got.signal_times:
            raise BadIdea("ý không ra tín hiệu nào")
        if looks_ahead(lambda _: start(cfg), bars, got, cfg, cal, cuts):
            raise BadIdea("ý nhìn trước: tín hiệu đổi khi nến tương lai đổi")
        ready = set(got.days[max(0, got.history_days - rules.adr_days):])     # phiên đầu ý còn đợi đủ lịch sử, trong phòng thi thì không
        days += ready
        entries += [f"{t.entry_ts:%Y-%m-%d} {t.side[0]}" for t in got.trades if t.entry_ts.date() in ready]
        scores |= got.scores
    if knows_the_exam(start, bars, got, cfg, cal, rules, windows):            # đoạn sau dài hơn, đủ phủ kín các năm thi
        raise BadIdea("ý vào lệnh khác đi khi cùng đường giá mang ngày và mức giá của kỳ thi: nó nhớ ngày, mã hợp đồng hoặc mức giá; "
                      "viết ngưỡng theo ADR")
    return {"days": len(days), "trades": len(entries), "per_day": round(len(entries) / len(days), 4),
            "net_adr": round(sum(scores.values()), 4),
            "false_alarm": round(false_alarm(list(scores.values()), len(scores) / len(days), rules), 4),
            "bars": seen.hexdigest()[:16], "entries": entries}
