"""So lệnh giấy của bot với bản phát lại cùng phiên (docs/runner.md, mục "So paper với bản phát lại").

    python scripts/paper_check.py                                    # mọi phiên có log
    python scripts/paper_check.py --from 2026-12-21 --to 2026-12-21

Chạy trên máy chạy bot, vì log và nến chỉ có ở đó; chỉ đọc. Mỗi phiên: đọc log của bot, cho chính chiến lược đó chạy lại trên nến đã lưu bằng engine
backtest, rồi so tín hiệu vào, giờ và giá khớp. Để bắt lỗi kỹ thuật, tức là bot không làm đúng như chiến lược nói: máy khởi động lại đúng lúc quyết định
(02/12/2026), đóng vị thế vì tưởng mất kết nối (21/12/2026). Đây KHÔNG phải phép đo chiến lược: không tính lãi lỗ, không in giá nào của bản phát lại.

Mã thoát: 0 = không phiên nào lệch, 1 = có phiên lệch, 2 = không có gì để so.
"""
from __future__ import annotations

import argparse
import importlib
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backtest.engine import BacktestEngine, load_bars_parquet  # noqa: E402
from backtest.report import TradeBook, TradeRecord  # noqa: E402
from backtest.robustness import with_overrides  # noqa: E402
from core import contracts  # noqa: E402
from core.calendar import TradingCalendar  # noqa: E402
from core.clock import SessionSchedule  # noqa: E402
from core.models import Bar, Fill, Side  # noqa: E402
from core.settings import REPO_ROOT, Settings, load_settings  # noqa: E402
from live.history import HistoryUnavailable, load_live_history, required_days  # noqa: E402
from monitoring.logger import iter_files, read_events  # noqa: E402
from strategy.base import history_days  # noqa: E402

MINUTE = timedelta(minutes=1)
WINDOW = timedelta(seconds=90)     # hai bên lệch giờ quá chừng này là lệch: phát lại chỉ biết giá theo từng phút
HOLE = timedelta(minutes=5)        # nến trống lâu hơn thì phát lại có thể lỡ đúng quyết định của chiến lược: không so
POINTS = 1.0                       # giá khớp lệch quá chừng này là lệch; trong phạm vi đó là chuyện bid/ask và vài trăm mili giây
STOP = 0.15                        # stop tính từ cùng nến và cùng ADR thì phải bằng nhau tới bước giá
WHY = {"stop": "chạm stop", "take_profit": "chốt lời", "exit": "chiến lược thoát", "flatten": "bot đóng hết", "emergency": "lệnh khẩn cấp"}
_START = re.compile(r"Runner \S+ khởi động (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) · chiến lược (.+)")


class NotComparable(Exception):
    """Vì sao không so được phiên này."""


@dataclass(frozen=True)
class Entry:
    """Một tín hiệu vào lệnh: ở nến nào, chiều nào, stop ở đâu."""
    bar: datetime
    action: str
    stop: Optional[float]

    def __str__(self) -> str:
        return f"{self.action.removeprefix('ENTER_')} ở nến {self.bar:%H:%M}"

    def twin(self, others: Sequence["Entry"]) -> Optional["Entry"]:
        return next((x for x in others if x.action == self.action and abs(x.bar - self.bar) <= WINDOW), None)


@dataclass
class Told:
    """Một phiên, theo lời kể của một bên: log của bot, hoặc bản phát lại."""
    entries: list[Entry] = field(default_factory=list)
    trades: list[TradeRecord] = field(default_factory=list)
    starts: list[datetime] = field(default_factory=list)                # các lần bot khởi động xong
    notes: list[tuple[datetime, str]] = field(default_factory=list)     # cảnh báo và lệnh bị từ chối, kèm giờ
    strategy: Optional[str] = None
    last: Optional[datetime] = None                                     # dòng log cuối cùng
    holding: list[TradeRecord] = field(default_factory=list)            # hết log mà chưa đóng


def _dt(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=None)


def read_log(path: Path, multiplier: float) -> Told:
    out, tags = Told(), {}
    book = TradeBook(multiplier, tag_of=lambda cid: tags.get(cid, ""))
    for x in read_events(path):
        kind = str(x.get("event") or "")
        try:
            at = out.last = _dt(x["ts"])
            if kind == "signal" and x["action"].startswith("ENTER"):
                out.entries.append(Entry(_dt(x["bar"]), x["action"], x["stop_loss"]))
            elif kind == "order":
                tags[x["client_order_id"]] = x["tag"]
            elif kind == "fill":
                book.on_fill(Fill(x["client_order_id"], x["symbol"], Side(x["side"]), int(x["qty"]), float(x["price"]), _dt(x["fill_ts"])))
            elif kind == "notify" and (m := _START.search(x["msg"])):
                out.starts.append(_dt(m[1]))
                out.strategy = m[2].strip()
            elif kind == "notify" and re.match("(runner: )?[⚠🚨🛑]", x["msg"]):
                out.notes.append((at, x["msg"].removeprefix("runner: ").splitlines()[0]))
            elif kind == "risk_action":
                out.notes.append((at, f"risk {x['kind']}: {x['reason']}"))
            elif kind.startswith("exec_") and x["level"] == "WARNING":
                out.notes.append((at, x["detail"]))
        except (KeyError, ValueError, TypeError, AttributeError):
            continue                                       # dòng thiếu trường: bỏ, như `read_events` bỏ dòng cụt
    out.trades, out.holding = list(book.closed), book.open_trades({}, None)
    return out


def _strategy(title: str, settings: Settings):
    """Chiến lược mà runner ghi tên này lúc khởi động."""
    for f in sorted((REPO_ROOT / "strategy").glob("*.py")):
        module = importlib.import_module(f"strategy.{f.stem}")
        for cls in vars(module).values():
            if isinstance(cls, type) and cls.__module__ == module.__name__ and callable(getattr(cls, "on_bar", None)) \
                    and (getattr(cls, "TITLE", None) or cls.__name__) == title:
                return cls.from_settings(settings) if hasattr(cls, "from_settings") else cls()
    raise NotComparable(f"không còn chiến lược nào tên «{title}» trong strategy/")


def _files(settings: Settings, days: Sequence[date]) -> list[Path]:
    """File nến của đúng các ngày này, theo thứ tự thư mục mà bot nạp lịch sử: nến sở, rồi nến recorder."""
    dirs = [Path(p) if Path(p).is_absolute() else REPO_ROOT / p for p in settings.require("live.history_bar_dirs")]
    return [f for d in dirs for f in sorted(d.rglob("*.parquet")) if f.stem in {str(x) for x in days}]


def _bars(files: Sequence[Path]) -> list[Bar]:
    return load_bars_parquet(files, purpose="ops")[0] if files else []


def _hole(bars: Sequence[Bar], day: date, settings: Settings) -> Optional[str]:
    """Đoạn trống trong phiên liên tục dài hơn `HOLE`, bằng lời."""
    s = SessionSchedule.from_mapping(settings.require("session"))
    for first, last in ((s.continuous_am_start, s.lunch_start), (s.continuous_pm_start, s.atc_start)):
        a, b = datetime.combine(day, first), datetime.combine(day, last)
        marks = [a - MINUTE, *(x.start for x in bars if a <= x.start < b), b]
        for x, y in zip(marks, marks[1:]):
            if y - x > HOLE:
                return f"thiếu nến {x + MINUTE:%H:%M}–{y - MINUTE:%H:%M}"
    return None


def replay(day: date, title: str, settings: Settings, calendar: TradingCalendar) -> Told:
    """Cho chiến lược chạy lại phiên này như bot: cùng lịch sử, cùng luật rủi ro, khớp ở nến kế tiếp."""
    strategy, roll = _strategy(title, settings), settings.require("contract.roll_days_before_expiry")

    def contract(d: date) -> str:
        return contracts.trading_contract(d, calendar, roll)
    past: list[Path] = []
    if n := history_days(strategy):
        past = _files(settings, required_days(day, n, calendar))
        try:
            load_live_history(past, day, n, calendar, contract, gap_minutes=settings.require("contract.roll_gap_median_minutes"))
        except HistoryUnavailable as e:
            raise NotComparable(str(e)) from None
    # nến recorder trước, vì dựng từ đúng luồng tick mà bot thấy; phút nào recorder thiếu (máy tắt thì nó cũng tắt) thì lấy nến sở
    bars = [b for b in _bars(_files(settings, [day])[::-1]) if b.symbol == contract(day)]
    if not bars:
        raise NotComparable("chưa có nến của phiên này")
    if hole := _hole(bars, day, settings):
        raise NotComparable(hole)
    calm = with_overrides(settings, {"risk.flatten_on_feed_silence_seconds": 3600})      # phút không khớp lệnh thì không có nến, mà bot vẫn thấy giá mua bán
    got = BacktestEngine(calm, strategy, calendar=calendar).run_bars([*_bars(past), *bars])
    return Told([Entry(ts - MINUTE, s.action.value, s.stop_loss) for ts, s in got.signals if ts.date() == day and s.action.value.startswith("ENTER")],
                got.trades)


def _num(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def _leg(t: TradeRecord) -> str:
    out = f"{t.exit_ts:%H:%M:%S} @{_num(t.exit_price)} ({WHY.get(t.exit_reason, t.exit_reason)})" if t.exit_ts else "chưa đóng"
    return f"{t.side} {t.entry_ts:%H:%M:%S} @{_num(t.entry_price)} → {out}"


def _around(bot: Told, at: datetime, since: Optional[datetime] = None) -> list[str]:
    """Bot nói gì quanh lúc đó (hoặc từ `since` tới lúc đó), để người đọc biết vì sao."""
    said = dict.fromkeys(text for when, text in bot.notes if (since or at - WINDOW) <= when <= at + WINDOW)
    return [f"  bot báo: {text}" for text in list(said)[:4]]


def compare(bot: Told, again: Told) -> list[str]:
    """Các chỗ lệch, bằng lời; [] = khớp. Dòng thụt vào là lời giải thích cho dòng trên."""
    out, left = [], list(again.entries)
    for e in bot.entries:
        done, twin = e.bar + MINUTE, e.twin(left)
        if twin is None:
            out.append(f"bot có tín hiệu {e} mà phát lại không có")
        else:
            left.remove(twin)
            if abs((e.stop or 0) - (twin.stop or 0)) > STOP:
                out.append(f"stop của tín hiệu {e} khác nhau: nến hoặc lịch sử mà bot thấy hôm đó không giống nến đã lưu")
        if not any(abs(t.entry_ts - done) <= WINDOW for t in [*bot.trades, *bot.holding]):
            out += [f"bot có tín hiệu {e} mà không có lệnh khớp", *_around(bot, done)]
    for e in left:
        done = e.bar + MINUTE
        out.append(f"phát lại có tín hiệu {e} mà bot không có")
        if late := [s for s in bot.starts if s > done]:
            out.append(f"  bot khởi động lúc {late[0]:%H:%M:%S}, sau khi tín hiệu đã qua")
        elif bot.last and bot.last < done:
            out.append(f"  log của bot dừng ở {bot.last:%H:%M:%S}")
        out += _around(bot, done)
    for t in bot.trades:
        x = next((x for x in again.trades if x.side == t.side and abs(x.entry_ts - t.entry_ts) <= WINDOW), None)
        if x is None:
            continue                                       # tín hiệu hai bên đã khác nhau: nói ở trên rồi
        if (gap := abs(t.entry_price - x.entry_price)) > POINTS:
            out.append(f"giá vào {_num(t.entry_price)} lệch {_num(gap)} điểm so với phát lại")
        worse = (x.exit_price - t.exit_price) * (1 if t.side == "LONG" else -1)
        if abs(t.exit_ts - x.exit_ts) > WINDOW:
            out += [f"bot ra lúc {t.exit_ts:%H:%M:%S} ({WHY.get(t.exit_reason, t.exit_reason)}), phát lại ra lúc {x.exit_ts:%H:%M:%S} "
                    f"({WHY.get(x.exit_reason, x.exit_reason)})", *_around(bot, t.exit_ts, t.entry_ts)]
        elif worse > POINTS or (-worse > POINTS and x.exit_reason != "stop"):      # phát lại khớp stop ở giá xấu nhất của nến, nên bot hay tốt hơn
            out.append(f"giá ra {_num(t.exit_price)} lệch {_num(abs(worse))} điểm so với phát lại")
    if bot.holding:
        out.append("hết log mà bot còn giữ vị thế")
    return out


def main(argv: Optional[Sequence[str]] = None, *, settings: Optional[Settings] = None, now: Optional[datetime] = None,
         calendar: Optional[TradingCalendar] = None) -> int:
    ap = argparse.ArgumentParser(description="So lệnh giấy với bản phát lại cùng phiên (chỉ tín hiệu, giờ và giá khớp)")
    ap.add_argument("--from", dest="first", type=date.fromisoformat, help="YYYY-MM-DD; mặc định: phiên đầu tiên có log")
    ap.add_argument("--to", dest="last", type=date.fromisoformat, help="YYYY-MM-DD; mặc định: phiên gần nhất đã xong")
    a = ap.parse_args(argv)
    settings, now, cal = settings or load_settings(), now or datetime.now(), calendar or TradingCalendar.default()
    folder = settings.path("paths.log_dir")
    logs = {date.fromisoformat(f.stem[4:]): f for f in iter_files(folder) if re.fullmatch(r"bot_\d{4}-\d\d-\d\d", f.stem)}
    if not logs:
        print(f"Không có gì để so: không có log nào của bot trong {folder}", file=sys.stderr)
        return 2
    over = now.date() - timedelta(days=now.time() < time.fromisoformat(settings.require("session.close")))      # phiên gần nhất đã xong
    first, last = a.first or min(logs), min(a.last or over, over)
    days = [d for i in range((last - first).days + 1) if cal.is_trading_day(d := first + timedelta(days=i))]
    if not days:
        print(f"Không có gì để so: từ {first:%d/%m/%Y} tới {last:%d/%m/%Y} không có phiên nào đã xong", file=sys.stderr)
        return 2
    told = {d: read_log(f, float(settings.require("contract.multiplier_vnd_per_point"))) for d, f in logs.items()}
    names = {d: t.strategy for d, t in told.items() if t.strategy}
    count = {"KHỚP": 0, "LỆCH": 0, "KHÔNG SO ĐƯỢC": 0}
    for day in days:
        bot = told.get(day) or Told()
        title = names.get(max((d for d in names if d <= day), default=min(names, default=day)))      # hôm bot không chạy: chiến lược của lần chạy trước đó
        what, bad = "; ".join(map(_leg, [*bot.trades, *bot.holding])) or ("không có lệnh" if day in told else "bot không chạy (không có log)"), []
        try:
            if title is None:
                raise NotComparable("log không ghi bot chạy chiến lược nào")
            bad = compare(bot, replay(day, title, settings, cal))
            word = "LỆCH" if bad else "KHỚP"
        except NotComparable as e:
            word, what = "KHÔNG SO ĐƯỢC", str(e)
        count[word] += 1
        print(f"{day:%d/%m/%Y}  {word:<13}  {what}")
        for line in bad:
            print(f"      {line.strip()}" if line.startswith(" ") else f"    - {line}")
    print(f"{len(days)} phiên: {count['KHỚP']} khớp, {count['LỆCH']} lệch, {count['KHÔNG SO ĐƯỢC']} không so được.")
    return 1 if count["LỆCH"] else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():                                     # ống hay file trên Windows dùng bảng mã cũ, không có chữ "Đ", "→"
            stream.reconfigure(encoding="utf-8", line_buffering=True)
    raise SystemExit(main())
