"""Tin tháng của bộ tìm chiến lược (docs/vong_thang.md): đã thử bao nhiêu ý, ý nào đang chờ bạn, quỹ còn mấy lượt, chạy thử tới đâu.

    python scripts/exam_month.py                     # tháng này
    python scripts/exam_month.py --month 2027-01
    python scripts/exam_month.py --telegram          # gửi luôn vào Telegram (máy có token trong .env)

Chỉ đọc. Không có lãi lỗ nào ở đây: phần chạy thử chỉ được xem ở ba lần nhìn (docs/chay_thu.md), còn ý trượt chỉ để lại một chữ KHÔNG.
Mã thoát: 0 = xong, 1 = có chỗ hỏng (tin hoặc màn hình nói chỗ nào).
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backtest.exam import lock, registry, room  # noqa: E402
from backtest.exam.__main__ import EXPECTED, here, overview  # noqa: E402
from core.clock import SystemClock  # noqa: E402
from core.settings import REPO_ROOT, MissingSetting, Settings, load_settings  # noqa: E402
from monitoring.telegram import redact, send_message  # noqa: E402

COST = {"measured": "0,1 điểm mỗi chiều, như đã đo", "assumed": "tính 0,2 điểm mỗi chiều, vì lần đo chưa cho thấy là thấp hơn"}


def _month(text: str) -> str:
    try:
        return f"{datetime.strptime(text, '%Y-%m'):%Y-%m}"
    except ValueError:
        raise argparse.ArgumentTypeError(f"tháng viết kiểu YYYY-MM, vd 2027-01, nhận {text!r}") from None


def _behind(root: Path) -> int:
    """Bản ở máy này thiếu bao nhiêu commit so với nhánh nó theo trên GitHub (0 nếu không theo nhánh nào)."""
    rc, out, _ = lock.git(root, "rev-list", "--count", "HEAD..@{upstream}")
    return int(out) if rc == 0 else 0


def _yard(place: lock.Place, month: str) -> str:
    def words(n: dict[str, int]) -> str:
        return f"{n['rules']} ý, {n['kinds']} kiểu, {n['times']} lần đo" if n["times"] else "chưa thử ý nào"
    away = registry.strays(place)                                  # đo ở nhánh chưa gộp cũng là đã thử
    return f"Sân tập: trong tháng {words(registry.yard_totals(place.root, month, away))}; từ đầu tới nay {words(registry.yard_totals(place.root, '', away))}."


def _cost(settings: Settings) -> tuple[str, bool]:
    """(dòng về chi phí, có ô nào điền sai không)."""
    stopped = "nên sân tập và phòng thi chưa chạy được"
    try:
        room.exam_settings(settings)
    except MissingSetting:
        return f"Chi phí khớp: chưa có kết quả kiểm toán lần 2, {stopped}.", False
    except ValueError as e:
        return f"Chi phí khớp: config/settings.yaml điền sai, {stopped}: {e}.", True
    return f"Chi phí khớp: {COST[settings.require('exam.fill_cost')]}.", False


def message(place: lock.Place, settings: Settings, month: str, now: datetime) -> tuple[str, bool]:
    """(tin, có chỗ nào hỏng không)."""
    ideas, trouble = overview(place, now)                          # tải luôn mọi nhánh trên GitHub về
    if n := _behind(place.root):
        raise registry.NotAllowed(f"bản ở máy này cũ hơn GitHub {n} commit, nên số đếm sẽ sai: chạy git pull --rebase rồi gõ lại")
    cost, wrong = _cost(settings)
    return "\n".join([f"🧪 Tìm chiến lược, tháng {month[5:]}/{month[:4]}", _yard(place, month), *ideas, cost]), trouble or wrong


def main(argv: Optional[Sequence[str]] = None, *, place: Optional[lock.Place] = None, now: Optional[datetime] = None,
         settings: Optional[Settings] = None) -> int:
    ap = argparse.ArgumentParser(description="Tin tháng của bộ tìm chiến lược (không có lãi lỗ)")
    ap.add_argument("--month", type=_month, help="YYYY-MM; mặc định: tháng này")
    ap.add_argument("--telegram", action="store_true", help="gửi vào Telegram, ngoài việc in ra")
    a = ap.parse_args(argv)
    root, now = place.root if place else REPO_ROOT, now or SystemClock().now()
    try:
        registry.must_be_settled(root)                             # gộp dở thì chính settings.yaml cũng có thể đang đọc không được
        settings = settings or load_settings(root / "config" / "settings.yaml")
        text, trouble = message(place or here(settings), settings, a.month or f"{now:%Y-%m}", now)
    except EXPECTED as e:
        print(e.args[0], file=sys.stderr)
        return 1
    print(text)
    if a.telegram:
        try:
            send_message(text, "trading", parse_mode="")
        except Exception as e:                                     # thiếu token, mất mạng, Telegram từ chối
            print(f"chưa gửi được vào Telegram: {type(e).__name__}: {redact(str(e))}", file=sys.stderr)
            return 1
    return 1 if trouble else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():                                     # ống hay file trên Windows dùng bảng mã cũ, không có chữ "Đ", "ế"
            stream.reconfigure(encoding="utf-8", line_buffering=True)
    try:
        from dotenv import load_dotenv
        load_dotenv(REPO_ROOT / ".env")
    except ImportError:
        pass
    raise SystemExit(main())
