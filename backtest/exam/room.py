"""Máy chấm: chơi một ý trên nến rồi ra điểm từng ngày. Sân tập, diễn tập và phòng thi dùng CHUNG các hàm ở đây."""
from __future__ import annotations

import hashlib
from collections import Counter
from contextlib import ExitStack
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable, ContextManager, Sequence

from backtest import fence
from backtest.engine import BacktestEngine, detect_lookahead
from backtest.exam.bars import BarsError, adr_table, day_ranges, load, must_be_whole, reload, survey
from backtest.exam.idea_process import Start
from backtest.exam.rules import RULES, Rules, day_scores, false_alarm
from backtest.report import TradeRecord
from backtest.robustness import with_overrides
from core.calendar import TradingCalendar
from core.models import Bar, SignalAction
from core.settings import Settings
from risk.risk_manager import Rejected
from strategy.base import Strategy, history_days

# exam.fill_cost → (spread giả, số lệnh/phiên tối thiểu ở sân tập); research/log.md 23/12/2026, luật 1
FILL_COST = {"measured": (0, 0.56), "assumed": (1, 0.87)}
MAX_GONE = 0.02                                             # tỉ lệ phiên được phép thiếu nến ở mỗi đoạn sân tập
NEAR = timedelta(minutes=15)                                # hai lượt vào cùng chiều, lệch nhau không quá chừng này = cùng một lệnh


class BadIdea(ValueError):
    """Ý không qua phép thử lúc chạy. Chưa mở phòng thi nên không tốn lượt."""


def _fill_cost(settings: Settings) -> tuple[int, float]:
    case = settings.require("exam.fill_cost")
    if case not in FILL_COST:
        raise ValueError(f"exam.fill_cost phải là {' hoặc '.join(FILL_COST)}, đang là {case!r}")
    return FILL_COST[case]


def min_per_day(settings: Settings) -> float:
    return _fill_cost(settings)[1]


def exam_settings(settings: Settings, rules: Rules = RULES) -> Settings:
    """Bản sao settings cho máy chấm: phí của bản luật, thuế theo giá khớp, độ trễ cố định, phút thiếu không bị coi là mất dữ liệu.

    Giới hạn rủi ro giữ như bot live, trừ hai chỗ: lỗ ngày co theo ADR10 (`play`), và luôn 1 hợp đồng, vì đường giá giả trong nến còn
    tặng lãi cho kiểu chốt từng phần rồi dời stop về giá vốn.
    """
    depth = settings.require("exam.stop_fill")
    if type(depth) not in (int, float) or not 0 <= depth <= 1:
        raise ValueError(f"exam.stop_fill phải là số từ 0 tới 1, viết bằng dấu chấm (0.25), đang là {depth!r}")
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
    refused: list[Rejected]                                 # lệnh bị risk_manager từ chối
    history_days: int                                       # số phiên lịch sử ý cần
    skipped: tuple[date, ...] = ()                          # phiên mà ý chưa được hỏi vì chưa đủ lịch sử

    def fingerprint(self) -> str:
        rows = [(t.symbol, t.side, t.qty, t.entry_ts, t.entry_price, t.exit_ts, t.exit_price) for t in self.trades]
        return hashlib.sha256(repr((rows, sorted(self.scores.items()))).encode()).hexdigest()


def play(start: Start, bars: Sequence[Bar], settings: Settings, cal: TradingCalendar, rules: Rules = RULES) -> Played:
    """Một lượt chơi trên nến đã xếp theo giờ, ý bắt đầu với bộ nhớ trắng. `settings` lấy từ `exam_settings`."""
    adr = adr_table(day_ranges(bars, cal), cal, rules.adr_days)

    def day_loss(d: date):
        return rules.day_loss_adr * adr[d] if adr.get(d) else None
    with start() as strategy:
        res = BacktestEngine(settings, strategy, calendar=cal, daily_loss_points=day_loss,
                             stop_depth=float(settings.require("exam.stop_fill"))).run_bars(bars)
        needs, skipped = history_days(strategy), tuple(getattr(strategy, "skipped", ()))
    overnight = [t.entry_ts.date() for t in res.trades if t.entry_ts.date() != t.exit_ts.date()]
    overnight += [t.entry_ts.date() for t in res.open_trades]
    if overnight:
        raise BarsError(f"{overnight[0]}: nến đứt trước giờ đóng vị thế, không chấm được")
    return Played(res.trades, [d for d, x in adr.items() if x is not None], day_scores(res.trades, adr, rules),
                  [ts for ts, s in res.signals if s.action is not SignalAction.HOLD], res.rejections, needs, skipped)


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


def _strangers(a: Sequence[TradeRecord], b: Sequence[TradeRecord]) -> int:
    """Số lệnh của hai lượt không có lệnh nào ở lượt kia vào cùng chiều, lệch nhau không quá `NEAR`."""
    left, alone = [(t.entry_ts, t.side) for t in b], 0
    for t in a:
        mate = next((x for x in left if x[1] == t.side and abs(x[0] - t.entry_ts) <= NEAR), None)
        if mate:
            left.remove(mate)
        else:
            alone += 1
    return alone + len(left)


def remembers_prices(start: Start, bars: Sequence[Bar], played: Played, settings: Settings, cal: TradingCalendar, rules: Rules = RULES,
                     levels: int = 10) -> bool:
    """Cùng đường giá nằm ở mức giá của kỳ thi (650 tới 1.550) thì ý vào lệnh khác đi ⇒ nó nhớ một mức giá cũ. Ngày thì ý không bao giờ
    thấy (`idea_process`), mỗi mức giá lại là một bộ ngày giả khác.

    Ngưỡng theo điểm không đổi khi CỘNG, theo phần trăm không đổi khi NHÂN, theo ADR không đổi ở cả hai ⇒ chỉ cần giữ nguyên ở một
    trong hai. Giá làm tròn khác nhau khi nhân, nên luật chờ giá vượt ngưỡng vào sớm muộn vài phút: cho lệch `NEAR` và 10 % số lệnh."""
    base, lowest = bars[0].open, min(b.low for b in bars)

    def same(change: Callable[[float], Callable[[float], float]]) -> bool:
        for i in range(levels):
            to = change(650 + 900 * i / max(1, levels - 1))
            moved = [replace(b, **{f: round(to(getattr(b, f)), 1) for f in ("open", "high", "low", "close")}) for b in bars]
            there = play(start, moved, settings, cal, rules).trades
            alone = _strangers(played.trades, there)
            if alone > 2 + 0.1 * (len(played.trades) + len(there) + alone) / 2:
                return False
        return True
    return not (same(lambda level: lambda x: x + max(round(level - base), round(100 - lowest))) or
                same(lambda level: lambda x: x * level / base))


def _yard_bars(store: Path, settings: Settings, cal: TradingCalendar, parts: Sequence[tuple[date, date]]) -> list[list[Bar]]:
    """Nến của từng đoạn. Kho thiếu hay hỏng ở đoạn nào cũng dừng ở đây, trước khi hỏi ý câu nào."""
    out = []
    for first, last in parts:
        out.append(bars := load(store, first, last, cal, "research", settings.require("contract.roll_days_before_expiry")))
        want = [d for d in (first + timedelta(days=i) for i in range((last - first).days + 1)) if cal.is_trading_day(d)]
        gone = sorted(set(want) - set(day_ranges(bars, cal)))
        if len(gone) > MAX_GONE * len(want):
            raise BarsError(f"kho nến sân tập thiếu {len(gone)}/{len(want)} phiên (tháng {', '.join(sorted({f'{d:%Y-%m}' for d in gone}))}). "
                            f"{reload(store)}")
        must_be_whole(survey(bars, first, last, cal, settings), store)
    return out


def yard(start: Start, store: Path, settings: Settings, cal: TradingCalendar,
         parts: Sequence[tuple[date, date]] = fence.spans(fence.YARD), cuts: int = 10, levels: int = 10, rules: Rules = RULES) -> dict:
    """Số liệu để đăng ký, đo ở sân tập bằng đúng máy chấm. Hai đoạn chơi RIÊNG vì ngày niêm phong nằm giữa."""
    cfg, rules = exam_settings(settings, rules), replace(rules, last_day=parts[-1][1])
    days: list[date] = []
    entries: list[str] = []
    scores, seen = {}, hashlib.sha256()
    for bars in _yard_bars(store, settings, cal, parts):
        seen.update(repr(bars).encode())
        got = play(start, bars, cfg, cal, rules)
        if not got.signal_times:
            raise BadIdea("ý không ra tín hiệu nào")
        if not got.trades:
            most = Counter(r.code for r in got.refused).most_common(1)
            why = next(r.reason for r in got.refused if r.code == most[0][0]) if most else "không giá nào khớp"
            raise BadIdea(f"ý ra tín hiệu nhưng không lệnh nào được vào: {why}")
        if looks_ahead(lambda _: start(), bars, got, cfg, cal, cuts):
            raise BadIdea("ý nhìn trước: tín hiệu đổi khi nến tương lai đổi")
        ready = set(got.days[max(0, got.history_days - rules.adr_days):])     # chưa đủ lịch sử thì ý chưa được hỏi; kỳ thi đã nạp sẵn 66 phiên
        days += ready
        entries += [f"{t.entry_ts:%Y-%m-%d} {t.side[0]}" for t in got.trades if t.entry_ts.date() in ready]
        scores |= {d: x for d, x in got.scores.items() if d in ready}
    if remembers_prices(start, bars, got, cfg, cal, rules, levels):           # đoạn sau dài hơn
        raise BadIdea("ý vào lệnh khác đi khi cùng đường giá nằm ở mức giá khác, vào ngày khác trong tháng: nó nhớ một mức giá (viết ngưỡng "
                      "theo ADR), hoặc dựa vào ngày tháng")
    return {"days": len(days), "trades": len(entries), "per_day": round(len(entries) / len(days), 4), "busy": round(len(scores) / len(days), 4),
            "net_adr": round(sum(scores.values()), 4),
            **{k: round(false_alarm(list(scores.values()), len(scores) / len(days), rules, new), 4)
               for k, new in (("false_alarm", False), ("false_alarm_new", True))},
            "bars": seen.hexdigest()[:16], "entries": entries}
