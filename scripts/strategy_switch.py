"""Bật, xem và mở lại các chiến lược của bot: luật trần sụt giảm, CLAUDE.md mục 5. Hướng dẫn: docs/runner.md, mục "Luật tự tắt".

    python scripts/strategy_switch.py on strategy.morning_momentum:MorningMomentum             # bật cho chạy giấy
    python scripts/strategy_switch.py on strategy.morning_momentum:MorningMomentum --live      # bật cho chạy thật
    python scripts/strategy_switch.py status                                                   # tổng lãi, khoá của mọi chiến lược
    python scripts/strategy_switch.py reopen strategy.ten_file:TenLop                          # xin mở lại một chiến lược đã bị khoá

Gõ trên máy chạy bot, lúc bot đang tắt. Mỗi chiến lược chỉ cần bật một lần cho mỗi chế độ; gõ lại không mất số cũ. Lệnh này không đặt lệnh mua bán nào, và
`--live` ở đây chỉ mở sổ đếm: muốn giao dịch thật vẫn phải qua đủ các chốt của bot.

`reopen` lần đầu thì bắt đầu một lượt chạy thử mới trên phiên mới (docs/chay_thu.md), các lần sau thì xem nó tới đâu. Chỉ khi lượt đó ra XÁC NHẬN lệnh mới bỏ
khoá, và mỗi chiến lược một lần.

Mã thoát: 0 = xong, 1 = chưa làm được, màn hình nói vì sao, 130 = bạn bấm Ctrl+C.
"""
from __future__ import annotations

import argparse
import importlib
import json
import logging
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.clock import SystemClock  # noqa: E402
from core.settings import MissingSetting, Settings, load_settings  # noqa: E402
from live.instance_lock import InstanceLock, LockHeld, MachineNotAllowed, check_allowed_machine  # noqa: E402
from live.strategy_file import LOG_PREFIX, MODES, NotNow, StrategyFile  # noqa: E402
from monitoring.logger import setup_logging  # noqa: E402
from recorder.tick_recorder import assert_not_in_sync_folder  # noqa: E402
from risk.risk_manager import RiskLimits  # noqa: E402
from utils.text import vn  # noqa: E402

RESTART = ('Bot đọc số này lúc khởi động. Đang trong giờ giao dịch thì cho bot chạy lại ngay: Start-ScheduledTask -TaskName "VN30F Paper Runner". '
           "Ngoài giờ thì không cần, 08:40 phiên sau nó tự chạy.")


@contextmanager
def _bot_off(settings: Settings) -> Iterator[Path]:
    """Giữ chỗ của bot trong lúc sửa file: bot đang chạy thì không làm gì, và bot không khởi động chen vào giữa được. Trả về `state_dir`."""
    check_allowed_machine(settings.get("live.allowed_machine"))
    state = settings.path("paths.state_dir")
    assert_not_in_sync_folder(state)
    try:
        lock = InstanceLock(state / "bot.lock", mode="strategy_switch", stale_after_s=float(settings.get("live.lock_stale_after_seconds", 120))).acquire()
    except LockHeld as exc:
        raise NotNow(f"Tắt bot rồi gõ lại lệnh này. {exc}") from None
    try:
        handler = setup_logging(settings.path("paths.log_dir"), prefix=LOG_PREFIX, console=False)  # mất file thì lần sau lấy lại số từ log này
        try:
            yield state
        finally:
            logging.getLogger().removeHandler(handler)
            handler.close()
    finally:
        lock.release()


def _must_exist(spec: str) -> None:
    """Gõ sai tên mà vẫn báo đã bật thì sáng mai bot không chạy, mà người gõ tưởng là xong."""
    module, _, cls = spec.partition(":")
    try:
        found = callable(getattr(getattr(importlib.import_module(module), cls), "on_bar", None))
    except (ImportError, AttributeError, TypeError, ValueError):
        found = False
    except Exception as exc:
        raise NotNow(f"Code của {spec} đang hỏng, có thể vì gộp nhánh còn dở ({type(exc).__name__}: {exc}). Dán nguyên lời này vào phiên AI.") from None
    if not found:
        raise NotNow(f"Không có chiến lược nào tên {spec}: chép lại đúng tên bot báo, vd strategy.morning_momentum:MorningMomentum")


def switch_on(spec: str, mode: str, settings: Settings, now: datetime) -> str:
    _must_exist(spec)
    with _bot_off(settings) as state:
        said = StrategyFile(state, spec, mode).switch_on(now, settings.path("paths.log_dir"))
    return f"{said}\n{RESTART}" if mode == "paper" else said


def reopen(spec: str, settings: Settings, now: datetime, place=None) -> str:
    """Bỏ khoá khi lượt chạy thử thứ hai đã XÁC NHẬN; chưa có lượt đó thì bắt đầu nó. Mọi ngả khác đều ném `NotNow` và để nguyên khoá."""
    from backtest.exam import forward, ledger, lock                 # chỉ lệnh này cần tới phòng thi
    from backtest.exam.__main__ import EXPECTED, here
    check_allowed_machine(settings.get("live.allowed_machine"))
    f = StrategyFile(settings.path("paths.state_dir"), spec, "paper")
    if not f.path.exists():
        _must_exist(spec)
    since = f.may_reopen()
    print("Đang hỏi GitHub về lượt chạy thử của chiến lược này…", flush=True)
    try:
        idea, rows = forward.second(place or here(settings), now, spec, since)
    except EXPECTED as exc:
        offline = "Hay gặp nhất là do mạng hoặc đăng nhập GitHub: kiểm hai thứ đó rồi gõ lại đúng lệnh này, không mất gì. " if isinstance(exc, lock.Unsure) else ""
        raise NotNow(f"{exc.args[0]}\n{offline}Chiến lược vẫn bị khoá. Không rõ phải làm gì thì dán nguyên lời trên vào phiên AI.") from None
    word, so_far = ledger.progress(rows)["word"], f"Lượt chạy thử thứ hai của ý {idea}: {ledger.status(rows)}."
    if not word:
        raise NotNow(f"Chưa mở lại được. {so_far} Sổ được ghi thêm mỗi thứ Bảy. Khi nào nó ra {ledger.YES} thì gõ lại đúng lệnh này để bỏ khoá.")
    if word != ledger.YES:
        raise NotNow(f"Không mở lại được nữa. {so_far} Mỗi ý chỉ được chạy thử lại một lần.")
    with _bot_off(settings) as state:
        StrategyFile(state, spec, "paper").reopen(idea, now)
    return f"Đã mở khoá, tổng lãi đếm lại từ 0. {so_far} Đây là lần mở lại duy nhất: chạm trần lần nữa thì chiến lược bị khoá hẳn.\n{RESTART}"


def _open(path: Path) -> tuple[str, list[StrategyFile]]:
    """(tên mà bot tìm khi chạy chiến lược ghi trong file, file này đọc theo từng chế độ). File không đọc được thì đoán chiến lược theo tên file."""
    try:
        spec = str(json.loads(path.read_text(encoding="utf-8"))["strategy"])
    except (OSError, ValueError, KeyError, TypeError):
        spec = path.stem.replace("-", ":")
    files = [StrategyFile(path.parent.parent, spec, mode) for mode in MODES]
    name = files[0].path.name
    for f in files:
        f.path = path
    return name, files


def status(state: Path, ceiling: float) -> tuple[str, bool]:
    """(tổng lãi và khoá của mọi chiến lược đã bật, có file nào hỏng hay sai tên không)."""
    lines, broken = [], False
    for path in sorted((state / "strategies").glob("*.json")):
        try:
            name, files = _open(path)
        except ValueError:
            broken = True
            lines.append(f"{path.name}\n  Không phải file của bot: dời nó ra khỏi {path.parent}.")
            continue
        read, misnamed = [f.load() for f in files], name != path.name           # chép trùng tên thì Windows thêm " (2)" hoặc " - Copy"
        broken |= misnamed
        lines.append(f"{path.name}\n  Bot không đọc file này vì sai tên. Số trong file:" if misnamed else files[0].spec)
        if not any(f.loaded for f in files):
            broken = True
            lines.append(f"  {read[0][0].unusable}. " + (f"Dời nó ra khỏi {path.parent}." if misnamed else "Gõ lại lệnh bật (on) để lấy số cũ từ log."))
            continue
        for f, (total, held) in zip(files, read):
            lines.append(f"  {f.line(total, ceiling)}" if f.loaded else f"  {MODES[f.mode].capitalize()}: chưa bật.")
            lines += [f"    Lúc ghi file lần cuối còn giữ {h.symbol} {h.qty:+d} giá {vn(h.price)}, stop {'chưa có' if h.stop is None else vn(h.stop)}." for h in held]
        if (total := read[0][0]).locked:
            lines.append(f"  Khoá từ {total.locked_at:%H:%M %d/%m/%Y}: {total.locked}")
        if misnamed:
            lines.append(f"  Nếu bạn chép nó từ máy cũ sang thì đây mới là số thật: tắt bot, dời file {name} đi chỗ khác, rồi đổi tên file này thành {name}. "
                         f"Chỉ khi chắc nó là bản chép thừa thì mới dời chính nó ra khỏi {path.parent}.")
    return "\n".join(lines) or "Chưa bật chiến lược nào trên máy này.", broken


def main(argv: Optional[Sequence[str]] = None, *, settings: Optional[Settings] = None, now: Optional[datetime] = None, place=None) -> int:
    ap = argparse.ArgumentParser(description="Bật, xem và mở lại các chiến lược của bot (luật trần sụt giảm)")
    sub = ap.add_subparsers(dest="what", required=True, metavar="{on,status,reopen}")
    on = sub.add_parser("on", help="bật một chiến lược; mỗi chiến lược một lần cho mỗi chế độ")
    on.add_argument("strategy", help="module:Class, vd strategy.morning_momentum:MorningMomentum")
    on.add_argument("--live", action="store_true", help="cho chạy thật; không có cờ này là cho chạy giấy")
    sub.add_parser("status", help="tổng lãi và khoá của mọi chiến lược đã bật")
    sub.add_parser("reopen", help="xin mở lại một chiến lược đã bị khoá: cần một lượt chạy thử mới trên phiên mới").add_argument("strategy", help="module:Class")
    a = ap.parse_args(argv)
    broken = False
    try:
        settings, now = settings or load_settings(), now or SystemClock().now()
        if a.what == "on":
            text = switch_on(a.strategy, "live" if a.live else "paper", settings, now)
        elif a.what == "reopen":
            text = reopen(a.strategy, settings, now, place)
        else:
            text, broken = status(settings.path("paths.state_dir"), RiskLimits.from_settings(settings).max_strategy_drawdown_points)
    except OSError as exc:
        print(f"chưa ghi được file: {type(exc).__name__}: {exc}. Đóng chương trình đang mở file đó rồi gõ lại.", file=sys.stderr)
        return 1
    except (NotNow, MachineNotAllowed, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    except MissingSetting as exc:
        print(exc.args[0], file=sys.stderr)                         # KeyError: print(exc) thì thêm dấu nháy
        return 1
    except TypeError as exc:
        print(f"config/settings.yaml có ô điền sai kiểu, vd chữ ở chỗ cần số ({exc}). Dán nguyên lời này vào phiên AI.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Đã dừng. Làm tiếp: gõ lại đúng lệnh vừa rồi.", file=sys.stderr)
        return 130
    print(text)
    return 1 if broken else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():                                     # ống hay file trên Windows dùng bảng mã cũ, không có chữ "Đ", "ế"
            stream.reconfigure(encoding="utf-8", line_buffering=True)
    raise SystemExit(main())
