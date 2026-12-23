"""Tiến trình chấm. `run.py` chạy file này từ bản chép của commit đã khoá; không ai gõ tay.

    rehearse <mã>                      chơi trên kho nến GIẢ; in số lệnh, vân tay kết quả và lời lỗi đầy đủ
    score <mã> <kho nến> <file báo cáo>  nến thật ⇒ phán quyết là MÃ THOÁT. Mọi thứ ý in ra đều mất; chỉ kho nến hỏng hoặc lỗi
                                       của chính máy chấm mới kèm một dòng, không có giá
"""
from __future__ import annotations

import importlib
import json
import logging
import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PASSED, FAILED, BAD_BARS, BROKEN = 61, 62, 63, 64      # xa 0–2 (Python, shell), số âm (tín hiệu Linux), 0xC0000005 (Windows sập)


def _grade(idea: str, store: Path, want: dict):
    """(hồ sơ, lượt chơi, phán quyết). Diễn tập và chấm thật đi CHUNG đường này."""
    from backtest.exam import bars, registry, room
    from backtest.exam.rules import RULES, verdict
    from core.calendar import TradingCalendar
    from core.settings import load_settings
    x, cal, settings = registry.load(ROOT, idea), TradingCalendar.default(), load_settings()
    bars.check_manifest(store, want)
    data = bars.load(store, RULES.first_day, RULES.last_day, cal, "exam", settings.require("contract.roll_days_before_expiry"))
    module, _, cls = x["strategy"].partition(":")
    played = room.play(getattr(importlib.import_module(module), cls), data, room.exam_settings(settings), cal)
    return x, played, verdict(played.scores)


def _write_report(x: dict, played, path: Path) -> None:
    """Báo cáo đủ mục 6 CLAUDE.md cho ý ĐẠT, để ngoài repo, chỉ người dùng mở."""
    from backtest.engine import BacktestResult
    from backtest.exam.rules import RULES, window_pvalue
    from backtest.report import build_report, write_html
    notes = ["KHÔNG dán vào phiên AI trước khi chạy thử xong (CLAUDE.md mục 6b)."]
    for first in RULES.windows:
        scores = [s for d, s in played.scores.items() if d >= first]
        notes.append(f"Chấm từ {first:%d/%m/%Y}: {len(scores)} ngày có lệnh, tổng {sum(scores):+.2f} lần ADR10, "
                     f"p = {window_pvalue(scores)} (cần < {RULES.window_alpha:.5f}).")
    notes.append("Các bảng dưới tính theo VNĐ từng lệnh, không chia ADR10, nên p-value khác số dùng để chấm ở trên.")
    trades = [t for t in played.trades if t.entry_ts.date() in played.scores]
    result = BacktestResult(trades, [], [], [], [], [], [], notes, [], {}, {})
    write_html(build_report(result, RULES.windows[-1], RULES.old_trials + RULES.quota, f"Phòng thi ý {x['id']}: {x['title']}"), path)


def rehearse(idea: str) -> None:
    from datetime import timedelta
    from backtest.exam import bars, fake
    from backtest.exam.rules import RULES
    from core.calendar import TradingCalendar
    cal, store = TradingCalendar.default(), Path("kho")
    days = [RULES.first_day + timedelta(days=i) for i in range((RULES.last_day - RULES.first_day).days + 1)]
    fake.write_store(store, [d for d in days if cal.is_trading_day(d)], RULES.seed, rough=True)
    x, played, _ = _grade(idea, store, bars.manifest(store, RULES.last_day))
    _write_report(x, played, Path("bao_cao.html"))
    print(json.dumps({"trades": len(played.trades), "fingerprint": played.fingerprint()}))


def score(idea: str, store: str, report: str, tell) -> int:
    from backtest.exam import registry
    from backtest.exam.bars import BarsError
    from backtest.exam.rules import DAT
    try:
        x, played, word = _grade(idea, Path(store), json.loads((ROOT / registry.MANIFEST).read_text(encoding="utf-8")))
        if word != DAT:
            return FAILED
        _write_report(x, played, Path(report))
        return PASSED
    except BarsError as e:
        tell(str(e))
        return BAD_BARS
    except BaseException as e:                             # kể cả SystemExit của ý
        ours = [f for f in traceback.extract_tb(e.__traceback__) if Path(f.filename).is_relative_to(ROOT)]
        if not isinstance(e, MemoryError) and any(Path(f.filename).parent == ROOT / "strategy" for f in ours):
            return FAILED                                  # code của ý hỏng trên nến thật: ý trượt, không được sửa rồi thi lại
        tell(f"{type(e).__name__} ở {Path(ours[-1].filename).relative_to(ROOT).as_posix()}:{ours[-1].lineno}")
        return BROKEN


def _mute():
    """Bịt màn hình của cả tiến trình; trả về hàm nói một dòng ra đầu ra thật."""
    real, nowhere = os.dup(1), os.open(os.devnull, os.O_WRONLY)
    os.dup2(nowhere, 1), os.dup2(nowhere, 2)
    return lambda line: os.write(real, line.encode("utf-8"))


def _no_crash_dump() -> None:
    """Tiến trình sập thì không để lại bản chụp bộ nhớ (có giá), và Windows không bật hộp thoại làm treo."""
    if os.name == "nt":
        import msvcrt
        msvcrt.SetErrorMode(msvcrt.SEM_FAILCRITICALERRORS | msvcrt.SEM_NOGPFAULTERRORBOX)
    else:
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


if __name__ == "__main__":
    code = 1
    try:
        sys.path.insert(0, str(ROOT))
        logging.disable(logging.CRITICAL)                  # core.execution ghi giá khớp ở mức INFO
        mode, *args = sys.argv[1:]
        if mode == "score":
            _no_crash_dump()
            code = score(*args, tell=_mute())
        else:
            rehearse(*args)
            code = 0
    except BaseException:
        traceback.print_exc(file=sys.stdout)
    sys.stdout.flush(), sys.stderr.flush()
    os._exit(code)                                         # bỏ atexit và luồng nền mà ý có thể để lại
