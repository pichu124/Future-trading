"""Chạy code của ý trong một TIẾN TRÌNH RIÊNG. Máy chấm và ý chỉ trao đổi từng dòng JSON:

    máy chấm → ý: [nến vừa đóng, vị thế, giá vốn, số nến hôm nay, lịch sử nếu vừa đổi]
    ý → máy chấm: [tín hiệu, …]; mỗi tín hiệu được dựng lại bằng kiểu gốc của Python sau khi soát từng trường

Vì thế ý không sửa được giá, sổ lệnh, điểm số hay mã thoát của máy chấm, và không thấy nến chưa tới.

Ý không được biết mình đang ở phiên thứ mấy của kỳ thi, vì biết thì tra được bảng thuộc lòng:
- ngày nó thấy là ngày GIẢ: đã dời đi một số tuần, giữ nguyên giờ, thứ và khoảng cách giữa các ngày;
- mỗi sáng mọi file của ý được nạp lại từ đầu như bot live khởi động lại: thứ cũ hơn hôm nay chỉ có trong `ctx.history`;
- gắn dữ liệu vào module hay lớp dùng chung (`math`, `Bar`…) thì sáng hôm sau bị báo lỗi; giấu sâu hơn trong thư viện Python thì mất theo tiến
  trình, bị thay sau mỗi `MAX_SESSIONS` phiên, mà mốc thay thì ý không biết;
- phiên nào `ctx.history` chưa đủ `history_days` phiên thì ý không được hỏi: chỉ đầu kho nến và sau quãng thiếu 2023 mới như thế.

Trong tiến trình của ý, mọi lệnh mở file, chạy chương trình, lên mạng đều bị chặn. Đây là hàng rào chặn đường tắt, không phải nhà tù:
người quyết tâm phá Python thì vẫn có cách, nên người dùng vẫn phải đọc và duyệt từng ý.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import subprocess
import sys
import threading
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Callable, ContextManager, Iterator, Optional

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from core.models import Bar, Signal, SignalAction  # noqa: E402
from strategy.base import Strategy, StrategyContext, history_days  # noqa: E402

Start = Callable[[], ContextManager[Strategy]]              # mỗi lần gọi = một lượt chơi với bộ nhớ trắng

# mọi biến môi trường khác bị bỏ: không khoá API, không PYTHONPATH, không thư mục nhà
KEPT_ENV = frozenset({"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "NUMBER_OF_PROCESSORS", "LD_LIBRARY_PATH", "PYTHONHASHSEED"})
TICK = 1.0                       # nhịp đồng hồ canh, giây. Đếm nhịp chứ không đo giờ: máy ngủ tám tiếng chỉ tính một nhịp
BAR_TICKS = 120                  # một nến mà ý tính quá hai phút = lặp vô tận; phải bị cắt trước mốc công bố đầu tiên (`run._frame`)
RUN_TICKS = 7200                 # tổng thời gian chờ ý trong một lượt; diễn tập chỉ được 30 phút
SYMBOL = "VN30F"                 # tên hợp đồng duy nhất mà ý thấy: mã thật nói ra tháng và năm
MAX_LINE = 10_000                # byte trả lời cho một nến
MAX_SIGNALS = 5                  # tín hiệu cho một nến; ý thật thà trả một hai cái, còn vài trăm cái thì máy chấm hết bộ nhớ
MAX_QTY, MAX_PRICE = 1000, 1e6   # rộng hơn mọi lệnh thật, đủ hẹp để máy chấm không tràn số
MAX_HISTORY = 60                 # phòng thi chỉ có 66 phiên trước ngày chấm đầu tiên
SHARED = ("math", "bisect", "itertools", "typing", "statistics", "enum", "collections", "collections.abc", "dataclasses", "datetime",
          "core.models", "strategy.base")                          # mọi module ngoài file của ý mà ý được import (`purity`)
MAX_SESSIONS = 60                # thứ giấu vào thư viện Python cũng không sống lâu hơn lịch sử mà ý được phép xin


class NotStarted(RuntimeError):
    """Ý không khởi động được. Chưa nến nào được gửi sang ⇒ chưa nói gì về ý."""


class IdeaFault(RuntimeError):
    """Code của ý hỏng, chạy mãi không xong, hoặc trả thứ không phải tín hiệu. Lời báo có thể chứa giá: chỉ in khi nến là giả."""


class IdeaDied(IdeaFault):
    """Tiến trình của ý chết hoặc hết bộ nhớ ở nến thứ `at`. Do ý hay do máy thì phải chạy lại mới biết."""

    def __init__(self, at: int):
        super().__init__(f"tiến trình của ý chết hoặc hết bộ nhớ ở nến thứ {at}")
        self.at = at


# -------------------------------------------------------------- phía máy chấm ----

_ACTIONS = {a.value: a for a in SignalAction}


def _is_price(v) -> bool:
    return type(v) in (int, float) and 0 < v < MAX_PRICE               # NaN và vô cực rớt ở phép so


def signal(row, bar: Bar) -> Signal:
    """Một tín hiệu đọc từ JSON → `Signal`; sai một chỗ ⇒ `IdeaFault`. Tín hiệu qua được đây thì engine không ném lỗi vì nó."""
    try:
        symbol, action, qty, stop, take, legs, breakeven = row
        legs = tuple((px, q) for px, q in legs)
        fine = (symbol == SYMBOL and isinstance(action, str) and action in _ACTIONS and type(qty) is int and 1 <= qty <= MAX_QTY
                and type(breakeven) is bool and all(v is None or _is_price(v) for v in (stop, take))
                and all(_is_price(px) and type(q) is int for px, q in legs))
        if fine:
            return Signal(_ACTIONS[action], bar.start + timedelta(seconds=bar.interval_s), bar.symbol, stop, take, "", qty, legs, breakeven)
    except (TypeError, ValueError):
        pass
    raise IdeaFault(f"tín hiệu không hợp lệ: {row!r}")


def _hidden(first: Bar) -> tuple[timedelta, int]:
    """(số tuần dời ngày của cả lượt chơi, số phiên mà tiến trình đầu tiên coi như đã sống), tính từ nến đầu tiên: cùng kho nến thì chấm
    lại y như cũ, mà không mở kho thi thì không biết."""
    h = int(hashlib.sha256(repr(first).encode()).hexdigest(), 16)
    return timedelta(weeks=600 + h % 14_000), h // 14_000 % MAX_SESSIONS


def _row(b: Bar, back: timedelta) -> list:
    return [SYMBOL, (b.start - back).isoformat(), b.open, b.high, b.low, b.close, b.volume, b.interval_s, b.volume_reliable]


class _Remote:
    """`Strategy` mà engine gọi; việc thật do tiến trình của ý làm."""

    def __init__(self, root: Path, spec: str):
        self._cmd = [sys.executable, "-s", "-P", "-B", "-X", "utf8", str(Path(root) / "backtest" / "exam" / "idea_process.py")]
        self._env = {"PYTHONHASHSEED": "0"} | {k: v for k, v in os.environ.items() if k.upper() in KEPT_ENV}
        self._spec = spec
        self._p: Optional[subprocess.Popen] = None
        self._bars, self._waiting, self._stuck, self._closed = 0, False, False, threading.Event()
        self._back: Optional[timedelta] = None
        self._skip = False
        self.today: Optional[date] = None                           # phiên đang hỏi: ý hỏng thì biết hỏng ở phiên nào
        self.skipped: list[date] = []                               # phiên chưa đủ lịch sử nên không hỏi
        threading.Thread(target=self._watch, daemon=True).start()

    def open(self) -> None:
        """Thay tiến trình của ý bằng một tiến trình mới, bộ nhớ trắng."""
        self._quit()
        self._p = subprocess.Popen(self._cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=self._env,
                                   creationflags=0x08000000 if os.name == "nt" else 0)       # Windows: không bật cửa sổ đen
        self._sessions, self._history = 0, None
        try:
            hello = self._ask(self._spec)
        except IdeaFault as e:
            if self._bars:                                          # tiến trình thay thế: ý đã thấy nến rồi
                raise
            raise NotStarted("tiến trình của ý không chạy được" if isinstance(e, IdeaDied) else f"ý không khởi động được: {e}") from None
        n = hello[0] if hello else None
        if type(n) is not int or not 0 <= n <= MAX_HISTORY:
            raise NotStarted(f"history_days phải là số nguyên từ 0 tới {MAX_HISTORY}")
        self.history_days = n

    def on_bar(self, bar: Bar, ctx: StrategyContext) -> list[Signal]:
        self._bars, self.today = self._bars + 1, bar.start.date()
        if self._back is None:
            self._back, self._sessions = _hidden(bar)
        if len(ctx.bars_today) == 1:
            if self._sessions >= MAX_SESSIONS:
                self.open()
            self._sessions += 1
            self._skip = len({b.start.date() for b in ctx.history}) < self.history_days
            self.skipped += [self.today] * self._skip
        if self._skip:
            return []
        new = None if ctx.history is self._history else [_row(b, self._back) for b in ctx.history]
        self._history = ctx.history
        reply = self._ask([_row(bar, self._back), ctx.position_qty, ctx.avg_price, len(ctx.bars_today), new])
        if len(reply) > MAX_SIGNALS:
            raise IdeaFault(f"ý trả {len(reply)} tín hiệu cho một nến, tối đa {MAX_SIGNALS}")
        return [signal(x, bar) for x in reply]

    def _ask(self, message) -> list:
        self._waiting = True
        try:
            self._p.stdin.write(json.dumps(message).encode() + b"\n")
            self._p.stdin.flush()
            line = self._p.stdout.readline(MAX_LINE)
        except OSError:                                             # ống đứt: tiến trình kia đã chết
            line = b""
        self._waiting = False
        if self._stuck:
            raise IdeaFault(f"ý tính quá lâu ở nến thứ {self._bars}")
        if not line.endswith(b"\n"):
            raise IdeaFault("ý trả lời quá dài") if len(line) == MAX_LINE else IdeaDied(self._bars)
        try:
            reply = json.loads(line)
        except (ValueError, RecursionError):
            reply = None
        if isinstance(reply, dict):
            raise IdeaDied(self._bars) if reply.get("memory") else IdeaFault(str(reply.get("error")))
        if not isinstance(reply, list):
            raise IdeaFault("ý trả lời không đúng dạng")
        return reply

    def _watch(self) -> None:
        total = same = last = 0
        while not self._closed.wait(TICK):
            if not self._waiting:
                same = 0
                continue
            total, same, last = total + 1, same + 1 if self._bars == last else 1, self._bars
            if same >= BAR_TICKS or total >= RUN_TICKS:
                self._stuck = True
                self._p.kill()
                return

    def close(self) -> None:
        self._closed.set()
        self._quit()

    def _quit(self) -> None:
        if self._p is None:
            return
        self._p.kill()
        self._p.wait()
        for pipe in (self._p.stdin, self._p.stdout):
            try:
                pipe.close()
            except OSError:                                         # còn chữ chưa đẩy hết vào một ống đã đứt
                pass


@contextmanager
def start(root: Path, spec: str) -> Iterator[_Remote]:
    """Mở tiến trình của ý `spec` (`strategy.<file>:<Lớp>`) từ cây code `root`; ra khỏi `with` là nó bị giết."""
    remote = _Remote(root, spec)
    try:
        remote.open()
        yield remote
    finally:
        remote.close()


# ------------------------------------------------------------------ phía của ý ----

_BANNED = ("open", "os.", "shutil.", "subprocess.", "socket.", "ctypes.", "winreg.", "_winapi.", "tempfile.", "glob.", "pathlib.")


def _seal() -> Callable[[], None]:
    """Từ đây tiến trình này không ghi file, không chạy chương trình, không lên mạng; chỉ còn đọc được cây code của nó và thư viện
    Python, để import. Gọi hàm trả về thì cấm nốt việc đọc."""
    homes = [os.path.join(os.path.realpath(p), "") for p in {str(ROOT), sys.prefix, sys.base_prefix, sys.exec_prefix, *sys.path} if p]

    def importing(event: str, args) -> bool:
        if event == "open":
            path, mode, flags = args
            if set(mode or "") & set("wax+") or (mode is None and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)):
                return False
        elif event not in ("os.listdir", "os.scandir"):
            return False
        return isinstance(args[0], (str, bytes)) and os.path.realpath(os.fsdecode(args[0])).startswith(tuple(homes))

    def guard(event: str, args) -> None:
        if event.startswith(_BANNED) and not (homes and importing(event, args)):
            raise PermissionError(f"ý không được phép: {event}")
    sys.addaudithook(guard)
    return homes.clear


class _EveryMorning:
    """Nạp lại mọi file `strategy/` mà ý dùng, từ code đã dịch sẵn vì lúc này không còn được đọc file: biến của module, của lớp, giá trị
    mặc định đều trở về như lúc mới mở. `strategy.base` thì giữ nguyên: máy này dựng `StrategyContext` bằng chính nó."""

    def __init__(self) -> None:
        self.specs = {n: m.__spec__ for n, m in sys.modules.items() if n.split(".")[0] == "strategy" and n != "strategy.base"}
        self.code = {n: s.loader.get_code(n) for n, s in self.specs.items()}
        for s in self.specs.values():
            s.loader = self
        sys.meta_path.insert(0, self)
        held = [sys.modules[n] for n in SHARED if n in sys.modules]
        held += [v for m in held for k, v in vars(m).items() if not k.startswith("__") and not isinstance(v, ModuleType)]
        held += [x for v in held if isinstance(v, type) for x in vars(v).values()]
        held += [type(v) for v in held]
        self.shared = [v for v in {id(v): v for v in held}.values() if hasattr(v, "__dict__")]
        self.clean = self._marks()

    def _marks(self) -> list[dict]:
        """Thuộc tính lúc này của mọi module, lớp, hàm dùng chung: những thứ không được nạp lại."""
        return [{k: x.copy() if isinstance(x, (dict, list, set)) else x for k, x in vars(v).items() if not k.startswith("__")} for v in self.shared]

    def load(self, spec: str) -> Callable[[], Strategy]:
        if self._marks() != self.clean:
            raise RuntimeError("ý gắn dữ liệu vào một module hay lớp dùng chung để nhớ qua đêm; cần phiên trước thì khai history_days rồi đọc ctx.history")
        for n in self.specs:
            sys.modules.pop(n, None)
        module, _, cls = spec.partition(":")
        return getattr(importlib.import_module(module), cls)

    def find_spec(self, name, path=None, target=None):
        return self.specs.get(name)

    def create_module(self, spec) -> None:
        return None

    def exec_module(self, module) -> None:
        exec(self.code[module.__name__], module.__dict__)


def _bar(row: list) -> Bar:
    return Bar(row[0], datetime.fromisoformat(row[1]), *row[2:])


def _serve() -> None:
    import _strptime  # noqa: F401  # datetime.strptime và Counter.most_common chỉ nạp hai module này ở lần gọi đầu, lúc đó đã khoá file
    import heapq  # noqa: F401
    import linecache
    import signal as signals
    import traceback
    signals.signal(signals.SIGINT, signals.SIG_IGN)                 # Ctrl+C là việc của máy chấm: nó giết tiến trình này
    inp, out, nowhere = os.fdopen(os.dup(0), "rb"), os.fdopen(os.dup(1), "wb"), os.open(os.devnull, os.O_RDWR)
    os.dup2(nowhere, 0), os.dup2(nowhere, 1)                        # chữ ý in ra không lẫn vào câu trả lời

    def say(x) -> None:
        out.write(json.dumps(x).encode() + b"\n")
        out.flush()
    try:
        spec = json.loads(inp.readline())
        stop_reading = _seal()
        module, _, cls = spec.partition(":")
        days = history_days(getattr(importlib.import_module(module), cls)())
        for name in [n for n in sys.modules if n.startswith("strategy.")]:
            linecache.getlines(sys.modules[name].__file__)          # để lời báo lỗi có dòng code: đọc trước khi khoá file
        files = _EveryMorning()
        stop_reading()
        say([days])
        today: list[Bar] = []
        history: tuple[Bar, ...] = ()
        for line in inp:
            row, net, avg, count, new = json.loads(line)
            if new is not None:
                history = tuple(map(_bar, new))
            if count == 1:
                strategy = files.load(spec)()
                today.clear()
            today.append(_bar(row))
            say([[s.symbol, s.action.value, s.qty, s.stop_loss, s.take_profit, s.take_profits, s.breakeven_after_first_tp]
                 for s in strategy.on_bar(today[-1], StrategyContext(net, avg, tuple(today), history)) or ()])
    except MemoryError:
        say({"memory": True})
    except BaseException:                                           # kể cả SystemExit
        say({"error": traceback.format_exc()[-3000:]})


if __name__ == "__main__":
    _serve()
    os._exit(0)                                                     # bỏ atexit và luồng nền mà ý có thể để lại
