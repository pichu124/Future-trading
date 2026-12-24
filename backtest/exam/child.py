"""Tiến trình chấm. `run.py` chạy file này từ bản chép của một commit; không ai gõ tay. Kết quả là MÃ THOÁT.

    yard <strategy.file:Lớp> <kho nến> [quick]   đo ở sân tập: 0 và một dòng JSON, hoặc 1 và lý do; quick = bỏ hai phép soi chậm
    rehearse <mã>                        diễn tập trên kho nến GIẢ: in số lệnh và vân tay kết quả, hoặc lỗi đầy đủ
    score <mã> <kho nến> <file báo cáo>  nến thật: không in gì; chỉ kho nến hỏng hoặc máy chấm hỏng mới có một dòng, không có giá
    forward <file việc> <thư mục báo cáo>  chạy thử trên phiên mới: một dòng JSON, lãi lỗ chỉ có ở đúng các mốc nhìn

Ở đây chỉ có code của máy chấm; code của ý chạy trong một tiến trình khác (`idea_process.py`).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import traceback
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Optional, TypeVar

ROOT = Path(__file__).resolve().parents[2]
PASSED, FAILED, BAD_BARS, BROKEN = 61, 62, 63, 64      # xa 0–2 (Python, shell), số âm (tín hiệu Linux), 0xC0000005 (Windows sập)
T = TypeVar("T")


def _twice(play: Callable[[], T]) -> T:
    """Tiến trình của ý chết thì chơi lại một lần. Chết đúng chỗ cũ ⇒ do ý (`IdeaFault`); chỗ khác ⇒ do máy (`IdeaDied`)."""
    from backtest.exam.idea_process import IdeaDied, IdeaFault
    try:
        return play()
    except IdeaDied as e:
        first = e
    try:
        return play()
    except IdeaDied as again:
        if again.at == first.at:
            raise IdeaFault(str(again)) from None
        raise


def _grade(idea: str, store: Path, want: Optional[dict]):
    """(hồ sơ, lượt chơi, phán quyết)."""
    from backtest.exam import bars, idea_process, registry, room
    from backtest.exam.rules import RULES, verdict
    from core.calendar import TradingCalendar
    from core.settings import load_settings
    x, cal, settings = registry.load(ROOT, idea), TradingCalendar.default(), load_settings()
    bars.check_manifest(store, want or registry.bars_manifest(ROOT))
    data = bars.load(store, RULES.first_day, RULES.last_day, cal, "exam", settings.require("contract.roll_days_before_expiry"))
    played = _twice(lambda: room.play(lambda: idea_process.start(ROOT, x["strategy"]), data, room.exam_settings(settings), cal))
    return x, played, verdict(played.scores)


def _page(path: Path, title: str, trades: list, notes: list[str], ours: str, split: Optional[date], n_trials: int) -> None:
    """Báo cáo đủ mục 6 CLAUDE.md, để ngoài repo, chỉ người dùng mở. `ours`: chữ của lần chấm này, khác các chữ trong bảng ở chỗ nào."""
    from backtest.engine import BacktestResult
    from backtest.report import build_report, write_html
    notes = ["KHÔNG dán vào phiên AI trước khi chạy thử xong (CLAUDE.md mục 6b).", *notes,
             "Các bảng dưới tính theo VNĐ từng lệnh, không chia ADR10, nên p-value khác số dùng để chấm ở trên. Dòng 'Đạt: CÓ/KHÔNG' trong "
             f"từng bảng là phép kiểm riêng của bảng đó, {ours}"]
    write_html(build_report(BacktestResult(trades, [], [], [], [], [], [], notes, [], {}, {}), split, n_trials, title), path)


def _write_report(x: dict, played, path: Path) -> None:
    from backtest.exam.rules import RULES, window_pvalue
    notes = []
    for first, need in zip(RULES.windows, RULES.busy_days):
        scores = [s for d, s in played.scores.items() if d >= first]
        notes.append(f"Chấm từ {first:%d/%m/%Y}: {len(scores)} ngày có lệnh (cần ít nhất {need}), tổng {sum(scores):+.2f} lần ADR10, "
                     f"p = {window_pvalue(scores)} (cần < {RULES.window_alpha:.5f}).")
    _page(path, f"Phòng thi ý {x['id']}: {x['title']}", [t for t in played.trades if t.entry_ts.date() in played.scores], notes,
          "không phải chữ của phòng thi: ý này đã ĐẠT.", RULES.windows[-1], RULES.old_trials + RULES.quota)


def _broken(e: BaseException, tell: Callable[[str], None], fake: bool = False) -> int:
    """Kể một lỗi không phải là chữ ĐẠT hay KHÔNG, rồi trả mã thoát. Trên nến giả thì kể hết."""
    from backtest.exam.bars import BarsError
    from backtest.exam.idea_process import IdeaDied, IdeaFault, NotStarted
    if isinstance(e, (BarsError, NotStarted)) or fake and isinstance(e, IdeaFault):      # NotStarted: chưa nến nào được gửi cho ý
        tell(str(e))
    elif isinstance(e, IdeaDied):
        tell("tiến trình của ý chết ở hai chỗ khác nhau trong hai lượt chơi: máy thiếu bộ nhớ, hoặc code của ý lúc chạy được lúc không (đọc lại "
             "nó trước khi đăng ký lại)")
    else:
        ours = [f for f in traceback.extract_tb(e.__traceback__) if Path(f.filename).is_relative_to(ROOT)]
        where = f"{Path(ours[-1].filename).relative_to(ROOT).as_posix()}:{ours[-1].lineno}" if ours else "child.py"
        tell(traceback.format_exc() if fake else f"máy chấm hỏng: {type(e).__name__} ở {where}")
    return BAD_BARS if isinstance(e, BarsError) else BROKEN


def grade(idea: str, store: Path, want: Optional[dict], report: Path, fake: bool, tell: Callable[[str], None]) -> int:
    """Diễn tập (`fake`) và chấm thật chạy CHUNG hàm này: hỏng ở đâu thì hỏng lúc diễn tập, trước khi khoá."""
    from backtest.exam.idea_process import IdeaDied, IdeaFault
    from backtest.exam.rules import DAT
    try:
        x, played, word = _grade(idea, store, want)
        if fake or word == DAT:
            _write_report(x, played, report)
        if fake:
            tell(json.dumps({"trades": len(played.trades), "fingerprint": played.fingerprint()}))
        return PASSED if word == DAT else FAILED
    except BaseException as e:
        if isinstance(e, IdeaFault) and not isinstance(e, IdeaDied) and not fake:
            return FAILED                                  # code của ý hỏng trên nến thật: ý trượt, không được sửa rồi thi lại
        return _broken(e, tell, fake)


def _mark(trades: list) -> str:
    """Dấu của các lệnh một phiên, để tuần sau tính lại mà so."""
    rows = [(t.symbol, t.side, t.qty, t.entry_ts, t.entry_price, t.exit_ts, t.exit_price) for t in trades]
    return hashlib.sha256(repr(rows).encode()).hexdigest()[:16]


def _forward(job: dict, out: Path) -> dict:
    """Chơi các phiên trong `job`. Code của ý hỏng ở phiên nào thì chơi lại tới hết phiên trước đó, và nói phiên hỏng."""
    from backtest.exam import idea_process, registry, room
    from backtest.exam.rules import RULES, window_pvalue
    from core.calendar import TradingCalendar
    from core.models import Bar
    from core.settings import load_settings
    x, first, fault = registry.load(ROOT, job["idea"]), date.fromisoformat(job["start"]), None
    bars = [Bar(symbol, datetime.fromisoformat(at), *px, 0, 60, False) for symbol, at, *px in job["bars"]]
    cfg, cal, opened = room.exam_settings(load_settings()), TradingCalendar.default(), []
    rules = replace(RULES, windows=(first,) * len(RULES.windows), last_day=bars[-1].start.date() if bars else first)

    @contextmanager
    def start():
        with idea_process.start(ROOT, x["strategy"]) as remote:
            opened[:] = [remote]
            yield remote
    while True:
        try:
            played = _twice(lambda: room.play(start, bars, cfg, cal, rules))
            break
        except idea_process.IdeaFault as e:
            if isinstance(e, idea_process.IdeaDied):
                raise
            fault = opened[0].today
            bars = [b for b in bars if b.start.date() < fault]
    trades: dict[date, list] = {}
    for t in played.trades:
        trades.setdefault(t.entry_ts.date(), []).append(t)
    ready = [d for d in played.days if d >= first and d not in played.skipped]
    seen = []
    alone = registry.skips_exam(x)                         # không qua phòng thi ⇒ chưa chịu phép chia cho 39 lần thử
    alpha = (rules.idea_alpha if alone else rules.alpha) / len(rules.looks)
    for n in rules.looks:
        if len(ready) < n:
            break
        part = {d: s for d, s in played.scores.items() if d <= ready[n - 1]}
        p, net, mine = window_pvalue([*part.values()], rules), round(sum(part.values()), 4), [t for d in part for t in trades[d]]
        seen.append({"after": n, "day": str(ready[n - 1]), "p": p, "net_adr": net, "trades": len(mine)})
        _page(Path(out) / f"{n}.html", f"Chạy thử ý {x['id']}: {x['title']}, sau {n} phiên", mine, [
            f"Phiên mới từ {first:%d/%m/%Y} tới {ready[n - 1]:%d/%m/%Y}: {n} phiên đã chơi, {len(part)} ngày có lệnh, tổng {net:+.2f} lần ADR10, "
            f"p = {p} (cần < {alpha:.5f})."], "không phải chữ của lần nhìn này.", None, rules.old_trials + rules.quota if alone else 1)
    return {"history": played.history_days, "alpha": alpha, "looks": rules.looks, "seen": seen, "fault": fault and str(fault),
            "days": [{"day": str(d), "ready": d in ready, "trades": len(trades.get(d, [])), "hash": _mark(trades.get(d, []))}
                     for d in sorted({b.start.date() for b in bars}) if d >= first]}


def forward(job: str, out: str, tell: Callable[[str], None]) -> int:
    """Chạy thử trên phiên mới (`forward.py` giao việc). Phiên này lãi hay lỗ thì chỉ ra khỏi đây ở đúng các mốc nhìn."""
    try:
        tell(json.dumps(_forward(json.loads(Path(job).read_text(encoding="utf-8")), Path(out))))
        return 0
    except BaseException as e:
        return _broken(e, tell)


def rehearse(idea: str, tell: Callable[[str], None]) -> int:
    from datetime import timedelta
    from backtest.exam import bars, fake
    from backtest.exam.rules import RULES
    from core.calendar import TradingCalendar
    cal, store = TradingCalendar.default(), Path("kho")
    days = [RULES.first_day + timedelta(days=i) for i in range((RULES.last_day - RULES.first_day).days + 1)]
    fake.write_store(store, [d for d in days if cal.is_trading_day(d)], RULES.seed, rough=True)
    return grade(idea, store, bars.manifest(store, RULES.last_day), Path("bao_cao.html"), True, tell)


def yard(spec: str, store: str, tell: Callable[[str], None], how: str = "") -> int:
    from backtest.exam import idea_process, room
    from backtest.exam.bars import BarsError
    from core.calendar import TradingCalendar
    from core.settings import load_settings
    try:
        tell(json.dumps(room.yard(lambda: idea_process.start(ROOT, spec), Path(store), load_settings(), TradingCalendar.default(),
                                  **({"cuts": 0, "levels": 0} if how == "quick" else {}))))
        return 0
    except (BarsError, room.BadIdea, idea_process.IdeaFault, idea_process.NotStarted) as e:
        tell(str(e))
        return BAD_BARS if isinstance(e, BarsError) else 1


def _mute() -> Callable[[str], None]:
    """Bịt màn hình của cả tiến trình; trả về hàm nói một câu ra đầu ra thật."""
    real, nowhere = os.dup(1), os.open(os.devnull, os.O_WRONLY)
    os.dup2(nowhere, 1), os.dup2(nowhere, 2)
    return lambda text: os.write(real, text.encode("utf-8", "backslashreplace"))


def _no_crash_dump() -> None:
    """Tiến trình sập thì không để lại bản chụp bộ nhớ (có giá), và Windows không bật hộp thoại làm treo."""
    if os.name == "nt":
        import msvcrt
        msvcrt.SetErrorMode(msvcrt.SEM_FAILCRITICALERRORS | msvcrt.SEM_NOGPFAULTERRORBOX)
    else:
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


if __name__ == "__main__":
    code, mode, tell = 1, "", print
    try:
        sys.path.insert(0, str(ROOT))
        logging.disable(logging.CRITICAL)                  # core.execution ghi giá khớp ở mức INFO
        mode, *args = sys.argv[1:]
        if mode == "yard":
            code = yard(*args[:2], tell, *args[2:])
        else:
            _no_crash_dump()
            tell = _mute()
            code = (rehearse(*args, tell) if mode == "rehearse" else forward(*args, tell) if mode == "forward" else
                    grade(args[0], Path(args[1]), None, Path(args[2]), False, tell))
    except BaseException as e:
        tell(type(e).__name__ if mode in ("score", "forward") else traceback.format_exc())
    sys.stdout.flush(), sys.stderr.flush()
    os._exit(code)                                         # bỏ atexit: mã thoát đúng là `code`
