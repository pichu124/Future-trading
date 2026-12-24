"""So lệnh giấy của bot với bản phát lại cùng phiên (docs/runner.md, mục "So paper với bản phát lại").

    python scripts/paper_check.py                                    # mọi phiên có log
    python scripts/paper_check.py --from 2026-12-21 --to 2026-12-21

Chạy trên máy chạy bot, vì log và nến chỉ có ở đó; chỉ đọc. Mỗi phiên: đọc log của bot, cho chính chiến lược đó chạy lại trên nến đã lưu bằng engine
backtest, rồi so tín hiệu vào, hợp đồng, số lượng, giờ và giá khớp. Để bắt lỗi kỹ thuật, tức là bot không làm đúng như chiến lược nói: máy khởi động
lại đúng lúc quyết định (02/12/2026), đóng vị thế vì tưởng mất kết nối (21/12/2026). Đây KHÔNG phải phép đo chiến lược: không tính lãi lỗ, không in giá
nào của bản phát lại.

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
from core.settings import REPO_ROOT, MissingSetting, Settings, load_settings  # noqa: E402
from live.history import HistoryUnavailable, load_live_history, required_days  # noqa: E402
from monitoring.logger import iter_files, read_events  # noqa: E402
from strategy.base import history_days  # noqa: E402

MINUTE = timedelta(minutes=1)
WINDOW = timedelta(seconds=90)     # hai bên lệch giờ quá chừng này là lệch: phát lại chỉ biết giá theo từng phút
HOLE = timedelta(minutes=5)        # nến trống lâu hơn thì phát lại có thể lỡ đúng quyết định của chiến lược: không so
POINTS = 1.0                       # giá khớp lệch quá chừng này là lệch; trong phạm vi đó là chuyện bid/ask và vài trăm mili giây
STOP = 0.15                        # stop tính từ cùng nến và cùng ADR thì phải bằng nhau tới bước giá
WHY = {"stop": "chạm stop", "take_profit": "chốt lời", "exit": "chiến lược thoát", "flatten": "bot đóng hết", "emergency": "lệnh khẩn cấp"}
_START = re.compile(r"Runner (\S+) khởi động (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) · chiến lược (.+)")


class NotComparable(Exception):
    """Vì sao không so được phiên này."""


@dataclass(frozen=True)
class Entry:
    """Một tín hiệu vào lệnh: ở nến nào, chiều nào, stop ở đâu."""
    bar: datetime
    action: str
    stop: Optional[float]

    @property
    def side(self) -> str:
        return self.action.removeprefix("ENTER_")

    @property
    def done(self) -> datetime:
        return self.bar + MINUTE

    def __str__(self) -> str:
        return f"{self.side} ở nến {self.bar:%H:%M}"


@dataclass
class Told:
    """Một phiên, theo lời kể của một bên: log của bot, hoặc bản phát lại."""
    entries: list[Entry] = field(default_factory=list)
    trades: list[TradeRecord] = field(default_factory=list)             # chưa đóng khi bot tắt thì `exit_ts` là None
    starts: list[datetime] = field(default_factory=list)                # các lần bot khởi động xong
    notes: list[tuple[datetime, str]] = field(default_factory=list)     # cảnh báo và lệnh bị từ chối, kèm giờ
    strategy: Optional[str] = None
    last: Optional[datetime] = None                                     # dòng log cuối cùng

    def by_signal(self) -> tuple[list[tuple[Entry, Optional[TradeRecord]]], list[TradeRecord]]:
        """Mỗi tín hiệu kèm lệnh nó sinh ra, và các lệnh không của tín hiệu nào. Lệnh là của tín hiệu gần nhất trước nó; chừa nửa phút, vì đồng hồ máy có thể
        chạy chậm hơn giờ của nến."""
        of, loose = {}, []
        for t in self.trades:
            i = max((i for i, e in enumerate(self.entries) if e.done - MINUTE / 2 <= t.entry_ts), default=None)
            if i is None or i in of:
                loose.append(t)
            else:
                of[i] = t
        return [(e, of.get(i)) for i, e in enumerate(self.entries)], loose


def _dt(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=None)


def read_log(path: Path, multiplier: float, close: time) -> Told:
    out, tags = Told(), {}

    def fresh() -> TradeBook:
        return TradeBook(multiplier, tag_of=lambda cid: tags.get(cid, ""))
    books = [fresh()]
    for x in read_events(path):
        kind = str(x.get("event") or "")
        try:
            at = out.last = _dt(x["ts"])
            if kind == "signal" and x["action"].startswith("ENTER"):
                out.entries.append(Entry(_dt(x["bar"]), x["action"], x["stop_loss"]))
            elif kind == "order":
                tags[x["client_order_id"]] = x["tag"]
            elif kind == "fill":
                books[-1].on_fill(Fill(x["client_order_id"], x["symbol"], Side(x["side"]), int(x["qty"]), float(x["price"]), _dt(x["fill_ts"])))
            elif kind == "notify" and (m := _START.search(x["msg"])):
                if m[1].startswith("paper"):               # broker giấy chạy lại từ con số 0: vị thế của lần chạy trước không ai đóng nữa
                    books.append(fresh())
                out.starts.append(start := _dt(m[2]))
                if start.time() < close:                   # mở sau giờ đóng cửa thì bot tắt ngay, không chạy chiến lược nào
                    out.strategy = m[3].strip()
            elif kind == "notify" and re.match("(runner: )?[⚠🚨🛑]", x["msg"]):
                out.notes.append((at, x["msg"].removeprefix("runner: ").splitlines()[0]))
            elif kind == "risk_action":
                out.notes.append((at, f"risk {x['kind']}: {x['reason']}"))
            elif kind.startswith("exec_") and x["level"] == "WARNING":
                out.notes.append((at, x["detail"]))
        except (KeyError, ValueError, TypeError, AttributeError):
            continue                                       # dòng thiếu trường: bỏ, như `read_events` bỏ dòng cụt
    out.trades = sorted((t for b in books for t in [*b.closed, *b.open_trades({}, None)]), key=lambda t: t.entry_ts)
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
    try:
        return load_bars_parquet(files, purpose="ops")[0] if files else []
    except ValueError as e:                                # file hỏng: chỉ phiên này không so được
        raise NotComparable(str(e)) from None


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
    close = time.fromisoformat(settings.require("session.close"))                        # bot tắt lúc này nên không thấy nến khớp ATC
    bars = [b for b in _bars(_files(settings, [day])[::-1]) if b.symbol == contract(day) and b.start.time() < close]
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
    """Bốn điều cuối cùng bot nói quanh lúc đó (hoặc từ `since` tới lúc đó), để người đọc biết vì sao."""
    said = dict.fromkeys(text for when, text in reversed(bot.notes) if (since or at - WINDOW) <= when <= at + WINDOW)
    return [f"  bot báo: {text}" for text in list(said)[3::-1]]


def _held(bot: Told) -> list[str]:
    return [f"bot còn giữ vị thế {t.side} {t.entry_ts:%H:%M:%S} khi tắt" for t in bot.trades if t.exit_ts is None]


def _apart(bot: Told, t: TradeRecord, x: TradeRecord) -> list[str]:
    """Lệnh `t` của bot khác lệnh `x` của bản phát lại ở đâu."""
    out = []
    if (t.symbol, t.qty) != (x.symbol, x.qty):
        out.append(f"bot vào {t.qty} hợp đồng {t.symbol}, phát lại vào {x.qty} hợp đồng {x.symbol}")
    if abs(t.entry_ts - x.entry_ts) > WINDOW:
        out += [f"bot vào lúc {t.entry_ts:%H:%M:%S}, phát lại vào lúc {x.entry_ts:%H:%M:%S}", *_around(bot, t.entry_ts, x.entry_ts)]
    elif (gap := abs(t.entry_price - x.entry_price)) > POINTS:
        out.append(f"giá vào {_num(t.entry_price)} lệch {_num(gap)} điểm so với phát lại")
    if t.exit_ts is None:
        return out
    worse = (x.exit_price - t.exit_price) * (1 if t.side == "LONG" else -1)
    if abs(t.exit_ts - x.exit_ts) > WINDOW:
        out += [f"bot ra lúc {t.exit_ts:%H:%M:%S} ({WHY.get(t.exit_reason, t.exit_reason)}), phát lại ra lúc {x.exit_ts:%H:%M:%S} "
                f"({WHY.get(x.exit_reason, x.exit_reason)})", *_around(bot, t.exit_ts, t.entry_ts)]
    elif worse > POINTS or (-worse > POINTS and x.exit_reason != "stop"):          # phát lại khớp stop ở giá xấu nhất của nến, nên bot hay tốt hơn
        out.append(f"giá ra {_num(t.exit_price)} lệch {_num(abs(worse))} điểm so với phát lại")
    return out


def compare(bot: Told, again: Told) -> list[str]:
    """Các chỗ lệch, bằng lời; [] = khớp. Dòng thụt vào là lời giải thích cho dòng trên."""
    out, (mine, loose), left = [], bot.by_signal(), again.by_signal()[0]
    for e, t in mine:
        twin = next((p for p in left if p[0].action == e.action and abs(p[0].bar - e.bar) <= WINDOW), None)
        x = twin and twin[1]
        if twin is None:
            out.append(f"bot có tín hiệu {e} mà phát lại không có")
        else:
            left.remove(twin)
            if abs((e.stop or 0) - (twin[0].stop or 0)) > STOP:
                out.append(f"stop của tín hiệu {e} khác nhau: nến hoặc lịch sử mà bot thấy hôm đó không giống nến đã lưu")
        if t is None:
            if x:                                          # luật rủi ro chặn ở cả hai bên thì bot làm đúng
                out += [f"bot có tín hiệu {e} mà không có lệnh khớp", *_around(bot, e.done)]
        elif t.side != e.side:
            out.append(f"bot vào {t.side} lúc {t.entry_ts:%H:%M:%S} mà tín hiệu là {e.side}")
        elif x:
            out += _apart(bot, t, x)
        elif twin:
            out.append(f"bot vào {t.side} lúc {t.entry_ts:%H:%M:%S} mà phát lại không vào: luật rủi ro chặn")
    out += [f"bot vào {t.side} lúc {t.entry_ts:%H:%M:%S} mà không có tín hiệu nào" for t in loose]
    for e, _ in left:
        out.append(f"phát lại có tín hiệu {e} mà bot không có")
        gone = bot.last and bot.last < e.done
        if gone:
            out.append(f"  log của bot dừng ở {bot.last:%H:%M:%S}")
        elif any(s > e.done for s in bot.starts):
            out.append(f"  bot khởi động lúc {', '.join(f'{s:%H:%M:%S}' for s in bot.starts)}")
        out += _around(bot, bot.last if gone else e.done)                                # bot tự thoát từ 08:40 thì lý do nằm ở đó
    return out + _held(bot)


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
    close = time.fromisoformat(settings.require("session.close"))
    over = now.date() - timedelta(days=now.time() < close)                               # phiên gần nhất đã xong
    first, last = max(a.first or min(logs), min(logs)), min(a.last or over, over)        # trước log đầu tiên không có gì để so, mà lại có quãng ngày để dành
    days = [d for i in range((last - first).days + 1) if cal.is_trading_day(d := first + timedelta(days=i))]
    if not days:
        print(f"Không có gì để so: từ {first:%d/%m/%Y} tới {last:%d/%m/%Y} không có phiên nào đã xong", file=sys.stderr)
        return 2
    told = {d: read_log(f, float(settings.require("contract.multiplier_vnd_per_point")), close) for d, f in logs.items()}
    names = {d: t.strategy for d, t in told.items() if t.strategy}
    count = {"KHỚP": 0, "LỆCH": 0, "KHÔNG SO ĐƯỢC": 0}
    for day in days:
        bot = told.get(day) or Told()
        title = names.get(max((d for d in names if d <= day), default=min(names, default=day)))      # hôm bot không chạy: chiến lược của lần chạy trước đó
        legs = "; ".join(map(_leg, bot.trades))
        what = legs or ("không có lệnh" if day in told else "bot không chạy (không có log)")
        try:
            if title is None:
                raise NotComparable("log không ghi bot chạy chiến lược nào")
            bad = compare(bot, replay(day, title, settings, cal))
            word = "LỆCH" if bad else "KHỚP"
        except (NotComparable, MissingSetting) as e:       # một phiên hỏng không che các phiên khác
            if bad := _held(bot):                          # bot tắt mà còn giữ vị thế thì không cần bản phát lại cũng biết là sai
                word = "LỆCH"
                bad.append(f"phần còn lại không so được: {e.args[0]}")
            else:
                word, what = "KHÔNG SO ĐƯỢC", f"{e.args[0]}; bot: {legs}" if legs else e.args[0]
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
