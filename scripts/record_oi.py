"""Chụp OI HĐTL VN30 buổi sáng — dự phòng cho lần chụp trong task 15:30 (`scripts/download_today.py`), thêm 11/12/2026.

DNSE secdef cập nhật OI một lần sau phiên (~15:25); task 15:30 chỉ cách ~5 phút. Chụp lúc ~08:15 (secdef `time` 08:00
= OI cuối phiên trước) ⇒ (1) bù khi lần 15:30 lỡ / DNSE cập nhật muộn / máy tắt, (2) đối chiếu hai bản của cùng một
phiên (`recorder.open_interest.check_session`). Chỉ đọc (secdef), không đụng lệnh / tài khoản.

- Không phải ngày giao dịch ⇒ thoát 0, không gọi API.
- Ghi `<data_dir>/open_interest/<hôm nay>.parquet` (nối thêm, cùng file với lần 15:30 của hôm nay).
- Kiểm phiên giao dịch trước hôm nay: thiếu HĐ nào / hai bản lệch nhau ⇒ báo.
- Lỗi / thiếu / lệch ⇒ Telegram `trading` + thoát 1; ổn ⇒ im lặng, thoát 0. Thiếu khoá DNSE ⇒ thoát 2.

    python scripts/record_oi.py               # Task Scheduler ~08:15 thứ Hai–Sáu (docs/runner.md)
    python scripts/record_oi.py --notify-ok   # thử: gửi cả khi ổn
"""
from __future__ import annotations

import argparse
import logging
import os
import socket
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.calendar import TradingCalendar  # noqa: E402
from recorder.open_interest import check_session  # noqa: E402

log = logging.getLogger("record_oi")


def run(now: datetime, cal: TradingCalendar, *, recorder: Callable[[datetime], Optional[str]],
        loader: Callable[[], list], symbols_for: Callable[[date], list], notify: Callable[[str], None],
        notify_ok: bool = False) -> int:
    today = now.date()
    if not cal.is_trading_day(today):
        log.info("%s không phải ngày giao dịch ⇒ không chụp", today)
        return 0
    prev = cal.previous_trading_day(today)
    problems: list[str] = []
    try:
        err = recorder(now)
    except Exception as exc:
        err = f"OI lỗi: {type(exc).__name__}: {exc}"
    if err:
        problems.append(err)
    rows: list = []
    try:
        rows = loader()
        problems += check_session(rows, prev, symbols_for(prev))
    except Exception as exc:
        problems.append(f"đọc / kiểm OI lỗi: {type(exc).__name__}: {exc}")
    if problems:
        notify("⚠️ OI sáng: " + "; ".join(problems))
        return 1
    if notify_ok:
        n = sum(1 for r in rows if r["session"] == prev)
        notify(f"✅ OI sáng: đã chụp; phiên {prev} đủ {n} HĐ, không lệch")
    return 0


def main(argv=None) -> int:
    from core import contracts
    from core.clock import MarketClock, to_vn
    from core.settings import REPO_ROOT, load_settings
    from monitoring.telegram import notify as tg_notify
    from recorder.open_interest import daily_oi, record
    from scripts.download_history import HistoryClient

    ap = argparse.ArgumentParser(description="Chụp OI buổi sáng (dự phòng cho task 15:30)")
    ap.add_argument("--notify-ok", action="store_true", help="gửi Telegram cả khi ổn (thử kênh)")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        from dotenv import load_dotenv
        load_dotenv(REPO_ROOT / ".env")              # Task Scheduler không đặt cwd = repo
    except ImportError:
        pass
    settings = load_settings()
    mclock = MarketClock.from_settings(settings)
    cal, close = mclock.calendar, mclock.schedule.close
    host = socket.gethostname()

    def notify(text: str) -> None:
        print(text)
        tg_notify(f"{text}\n({host})", "trading", parse_mode="")

    now = to_vn(mclock.now())
    if not cal.is_trading_day(now.date()):
        log.info("%s không phải ngày giao dịch ⇒ thoát", now.date())
        return 0
    key, secret = os.environ.get("DNSE_API_KEY"), os.environ.get("DNSE_API_SECRET")
    if not key or not secret:
        notify("⚠️ OI sáng: thiếu DNSE_API_KEY / DNSE_API_SECRET trong .env")
        return 2
    client = HistoryClient(key, secret)
    data_dir = settings.path("paths.data_dir")

    def symbols_for(d: date) -> list:
        return [contracts.krx_symbol(*contracts.contract_ym(n)) for n in contracts.listed_contracts(d, cal).values()]

    return run(now, cal, recorder=lambda at: record(client.get, data_dir, at.date(), cal, at.replace(tzinfo=None)),
               loader=lambda: daily_oi(data_dir, cal, close), symbols_for=symbols_for, notify=notify,
               notify_ok=args.notify_ok)


if __name__ == "__main__":
    raise SystemExit(main())
