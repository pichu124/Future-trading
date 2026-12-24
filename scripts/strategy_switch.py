"""Bật và xem các chiến lược của bot: luật trần sụt giảm, CLAUDE.md mục 5. Hướng dẫn: docs/runner.md, mục "Luật tự tắt".

    python scripts/strategy_switch.py on strategy.morning_momentum:MorningMomentum             # bật cho chạy giấy
    python scripts/strategy_switch.py on strategy.morning_momentum:MorningMomentum --live      # bật cho chạy thật
    python scripts/strategy_switch.py status                                                   # tổng lãi, khoá của mọi chiến lược

Gõ trên máy chạy bot, lúc bot đang tắt. Mỗi chiến lược chỉ cần bật một lần cho mỗi chế độ; gõ lại không mất số cũ. Lệnh này không đặt lệnh mua bán nào, và
`--live` ở đây chỉ mở sổ đếm: muốn giao dịch thật vẫn phải qua đủ các chốt của bot.

Mã thoát: 0 = xong, 1 = chưa làm được, màn hình nói vì sao.
"""
from __future__ import annotations

import argparse
import importlib
import logging
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.clock import SystemClock  # noqa: E402
from core.settings import Settings, load_settings  # noqa: E402
from live.instance_lock import InstanceLock, LockHeld, MachineNotAllowed, check_allowed_machine  # noqa: E402
from live.strategy_file import LOG_PREFIX, MODES, NotNow, StrategyFile  # noqa: E402
from monitoring.logger import setup_logging  # noqa: E402
from recorder.tick_recorder import assert_not_in_sync_folder  # noqa: E402
from utils.text import vn  # noqa: E402

RESTART = ('Bot đọc số này lúc khởi động. Nếu hôm nay bot đã tự thoát vì chiến lược chưa bật thì cho nó chạy lại: Start-ScheduledTask -TaskName '
           '"VN30F Paper Runner"')


@contextmanager
def _bot_off(settings: Settings) -> Iterator[Path]:
    """Giữ chỗ của bot trong lúc sửa file: bot đang chạy thì không làm gì, và bot không khởi động chen vào giữa được. Trả về `state_dir`."""
    check_allowed_machine(settings.get("live.allowed_machine"))
    state, logs = settings.path("paths.state_dir"), settings.path("paths.log_dir")
    for folder in (state, logs):
        assert_not_in_sync_folder(folder)
    try:
        lock = InstanceLock(state / "bot.lock", mode="strategy_switch", stale_after_s=float(settings.get("live.lock_stale_after_seconds", 120))).acquire()
    except LockHeld as exc:
        raise NotNow(f"Tắt bot rồi gõ lại lệnh này. {exc}") from None
    handler = setup_logging(logs, prefix=LOG_PREFIX, console=False)              # mất file thì lần sau lấy lại số từ log này
    try:
        yield state
    finally:
        logging.getLogger().removeHandler(handler)
        handler.close()
        lock.release()


def _must_exist(spec: str) -> None:
    """Gõ sai tên mà vẫn báo đã bật thì sáng mai bot không chạy, mà người gõ tưởng là xong."""
    module, _, cls = spec.partition(":")
    try:
        found = callable(getattr(getattr(importlib.import_module(module), cls), "on_bar", None))
    except (ImportError, AttributeError, TypeError, ValueError):
        found = False
    if not found:
        raise NotNow(f"Không có chiến lược nào tên {spec}: chép lại đúng tên bot báo, vd strategy.morning_momentum:MorningMomentum")


def switch_on(spec: str, mode: str, settings: Settings, now: datetime) -> str:
    _must_exist(spec)
    with _bot_off(settings) as state:
        said = StrategyFile(state, spec, mode).switch_on(now, settings.path("paths.log_dir"))
    return f"{said}\n{RESTART}" if mode == "paper" else said


def status(state: Path, ceiling: float) -> tuple[str, bool]:
    """(tổng lãi và khoá của mọi chiến lược đã bật, có file nào hỏng không)."""
    lines, broken = [], False
    for path in sorted((state / "strategies").glob("*.json")):
        files = [StrategyFile(state, ":".join(path.stem.rsplit("-", 1)), mode) for mode in MODES]
        read = [f.load() for f in files]
        lines.append(files[0].spec)
        if not any(f.loaded for f in files):
            broken = True
            lines.append(f"  {read[0][0].unusable}. Gõ lại lệnh bật (on) để lấy số cũ từ log.")
            continue
        for f, (total, held) in zip(files, read):
            lines.append(f"  {f.line(total, ceiling)}" if f.loaded else f"  {MODES[f.mode].capitalize()}: chưa bật.")
            lines += [f"    Lúc ghi file lần cuối còn giữ {h.symbol} {h.qty:+d} giá {vn(h.price)}, stop {'chưa có' if h.stop is None else vn(h.stop)}." for h in held]
        if (total := read[0][0]).locked:
            lines.append(f"  Khoá từ {total.locked_at:%H:%M %d/%m/%Y}: {total.locked}")
    return "\n".join(lines) or "Chưa bật chiến lược nào trên máy này.", broken


def main(argv: Optional[Sequence[str]] = None, *, settings: Optional[Settings] = None, now: Optional[datetime] = None) -> int:
    ap = argparse.ArgumentParser(description="Bật và xem các chiến lược của bot (luật trần sụt giảm)")
    sub = ap.add_subparsers(dest="what", required=True, metavar="{on,status}")
    on = sub.add_parser("on", help="bật một chiến lược; mỗi chiến lược một lần cho mỗi chế độ")
    on.add_argument("strategy", help="module:Class, vd strategy.morning_momentum:MorningMomentum")
    on.add_argument("--live", action="store_true", help="cho chạy thật; không có cờ này là cho chạy giấy")
    sub.add_parser("status", help="tổng lãi và khoá của mọi chiến lược đã bật")
    a = ap.parse_args(argv)
    settings, now, broken = settings or load_settings(), now or SystemClock().now(), False
    try:
        if a.what == "on":
            text = switch_on(a.strategy, "live" if a.live else "paper", settings, now)
        else:
            text, broken = status(settings.path("paths.state_dir"), settings.require("risk.max_strategy_drawdown_points"))
    except OSError as exc:
        print(f"chưa ghi được file: {type(exc).__name__}: {exc}. Đóng chương trình đang mở file đó rồi gõ lại.", file=sys.stderr)
        return 1
    except (NotNow, MachineNotAllowed, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(text)
    return 1 if broken else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():                                     # ống hay file trên Windows dùng bảng mã cũ, không có chữ "Đ", "ế"
            stream.reconfigure(encoding="utf-8", line_buffering=True)
    raise SystemExit(main())
