"""Tiến trình chấm. `run.py` chạy file này từ bản chép của một commit; không ai gõ tay. Kết quả là MÃ THOÁT.

    yard <strategy.file:Lớp> <kho nến> [quick]   đo ở sân tập: 0 và một dòng JSON, hoặc 1 và lý do; quick = bỏ hai phép soi chậm
    rehearse <mã>                        diễn tập trên kho nến GIẢ: in số lệnh và vân tay kết quả, hoặc lỗi đầy đủ
    score <mã> <kho nến> <file báo cáo>  nến thật: không in gì; chỉ kho nến hỏng hoặc máy chấm hỏng mới có một dòng, không có giá

Ở đây chỉ có code của máy chấm; code của ý chạy trong một tiến trình khác (`idea_process.py`).
"""
from __future__ import annotations

import json
import logging
import os
import sys
import traceback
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


def _write_report(x: dict, played, path: Path) -> None:
    """Báo cáo đủ mục 6 CLAUDE.md cho ý ĐẠT, để ngoài repo, chỉ người dùng mở."""
    from backtest.engine import BacktestResult
    from backtest.exam.rules import RULES, window_pvalue
    from backtest.report import build_report, write_html
    notes = ["KHÔNG dán vào phiên AI trước khi chạy thử xong (CLAUDE.md mục 6b)."]
    for first, need in zip(RULES.windows, RULES.busy_days):
        scores = [s for d, s in played.scores.items() if d >= first]
        notes.append(f"Chấm từ {first:%d/%m/%Y}: {len(scores)} ngày có lệnh (cần ít nhất {need}), tổng {sum(scores):+.2f} lần ADR10, "
                     f"p = {window_pvalue(scores)} (cần < {RULES.window_alpha:.5f}).")
    notes.append("Các bảng dưới tính theo VNĐ từng lệnh, không chia ADR10, nên p-value khác số dùng để chấm ở trên. Dòng 'Đạt: CÓ/KHÔNG' trong "
                 "từng bảng là phép kiểm riêng của bảng đó, không phải chữ của phòng thi: ý này đã ĐẠT.")
    trades = [t for t in played.trades if t.entry_ts.date() in played.scores]
    result = BacktestResult(trades, [], [], [], [], [], [], notes, [], {}, {})
    write_html(build_report(result, RULES.windows[-1], RULES.old_trials + RULES.quota, f"Phòng thi ý {x['id']}: {x['title']}"), path)


def grade(idea: str, store: Path, want: Optional[dict], report: Path, fake: bool, tell: Callable[[str], None]) -> int:
    """Diễn tập (`fake`) và chấm thật chạy CHUNG hàm này: hỏng ở đâu thì hỏng lúc diễn tập, trước khi khoá."""
    from backtest.exam.bars import BarsError
    from backtest.exam.idea_process import IdeaDied, IdeaFault, NotStarted
    from backtest.exam.rules import DAT
    try:
        x, played, word = _grade(idea, store, want)
        if fake or word == DAT:
            _write_report(x, played, report)
        if fake:
            tell(json.dumps({"trades": len(played.trades), "fingerprint": played.fingerprint()}))
        return PASSED if word == DAT else FAILED
    except BarsError as e:
        tell(str(e))
        return BAD_BARS
    except NotStarted as e:                                # chưa nến nào được gửi cho ý ⇒ kể hết được
        tell(str(e))
        return BROKEN
    except IdeaDied as e:
        tell(str(e) if fake else "tiến trình của ý chết ở hai chỗ khác nhau trong hai lượt chơi: máy thiếu bộ nhớ, hoặc code của ý lúc "
                                 "chạy được lúc không (đọc lại nó trước khi đăng ký lại)")
        return BROKEN
    except IdeaFault as e:                                 # code của ý hỏng trên nến thật: ý trượt, không được sửa rồi thi lại
        if not fake:
            return FAILED
        tell(str(e))
        return BROKEN
    except BaseException as e:
        ours = [f for f in traceback.extract_tb(e.__traceback__) if Path(f.filename).is_relative_to(ROOT)]
        where = f"{Path(ours[-1].filename).relative_to(ROOT).as_posix()}:{ours[-1].lineno}" if ours else "child.py"
        tell(traceback.format_exc() if fake else f"máy chấm hỏng: {type(e).__name__} ở {where}")
        return BROKEN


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
            code = rehearse(*args, tell) if mode == "rehearse" else grade(args[0], Path(args[1]), None, Path(args[2]), False, tell)
    except BaseException as e:
        tell(type(e).__name__ if mode == "score" else traceback.format_exc())
    sys.stdout.flush(), sys.stderr.flush()
    os._exit(code)                                         # bỏ atexit: mã thoát đúng là `code`
