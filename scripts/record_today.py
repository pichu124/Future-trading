"""Ghi tick cả ngày giao dịch rồi tự thoát — chạy bằng Windows Task Scheduler mỗi sáng.

- Không phải ngày giao dịch (cuối tuần / config/holidays.yaml) ⇒ thoát 0 ngay.
- Khởi động trước giờ `recorder.start` ⇒ chờ; sau `recorder.stop` ⇒ thoát 0.
- Chạy feed + recorder tới `recorder.stop` (mặc định 15:00), flush lần cuối, gộp file ngày, rồi
  chạy `scripts/validate_day.py` (báo cáo chất lượng + `data/bars/<ngày>.parquet` cho backtest).
- Feed chết bất thường ⇒ vẫn lưu phần đã nhận, thoát mã 1 (Task Scheduler ghi "Last Run Result").
- Ngày trước roll + bật `recorder.record_next_contract_on_roll_eve`: ghi thêm HĐ kế tiếp trên CÙNG kết nối
  (đo chênh lệch back-adjust cho chiến lược nhiều ngày); `recorder.also_record` (vd ["VN30F1M", "VN30F2M"]): ghi thêm
  các kỳ hạn đó MỖI ngày. Kiểm định chất lượng chỉ trên HĐ giao dịch; HĐ ghi thêm chỉ được đếm và dựng bar.
- Chặn hai tiến trình ghi cùng lúc trên một máy bằng `live.instance_lock.InstanceLock`
  (file `state/recorder.lock`, tách khỏi khoá của bot giao dịch).

Hợp đồng: SDK DNSE chưa có REST danh sách hợp đồng (P4.1) ⇒ phải chọn MỘT trong hai:
  --krx 41I1GB000              mã KRX bạn đã kiểm trên bảng giá (đổi mỗi tháng)
  --assume-computed-contract   dùng mã do core.contracts tính (chỉ ghi dữ liệu, không giao dịch);
                               nếu sai mã thì feed im lặng ⇒ log cảnh báo "feed im lặng"

    python scripts/record_today.py --assume-computed-contract
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import socket
import sys
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Awaitable, Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import contracts  # noqa: E402
from core.calendar import TradingCalendar  # noqa: E402
from core.clock import MarketClock, SessionState  # noqa: E402
from feeds.base import DataFeed  # noqa: E402
from monitoring.procmem import memory_summary  # noqa: E402
from monitoring.stall import StallDetector, stall_message  # noqa: E402
from monitoring.telegram import notify  # noqa: E402
from recorder.tick_recorder import TickRecorder  # noqa: E402

log = logging.getLogger("record_today")


def _hhmm(value: str) -> time:
    hh, mm = str(value).split(":")
    return time(int(hh), int(mm))


def plan(now: datetime, cal: TradingCalendar, start: time, stop: time) -> tuple[str, float]:
    """("skip"|"wait"|"run"|"done", số giây phải chờ)."""
    if not cal.is_trading_day(now.date()):
        return "skip", 0.0
    start_dt = datetime.combine(now.date(), start)
    if now < start_dt:
        return "wait", (start_dt - now).total_seconds()
    if now.time() >= stop:
        return "done", 0.0
    return "run", 0.0


def roll_eve_extras(d, cal: TradingCalendar, roll_days_before_expiry: int) -> list[str]:
    """Ngày trước roll ⇒ [HĐ kế tiếp] (để đo chênh lệch back-adjust, core/continuous.py); ngày khác ⇒ []."""
    tc = contracts.trading_contract(d, cal, roll_days_before_expiry)
    nxt = contracts.trading_contract(cal.next_trading_day(d), cal, roll_days_before_expiry)
    return [nxt] if nxt != tc else []


TERMS = ("VN30F1M", "VN30F2M", "VN30F1Q", "VN30F2Q")


def also_record_extras(settings, d, cal: TradingCalendar) -> list[str]:
    """HĐ theo kỳ hạn trong `recorder.also_record` (vd ["VN30F1M", "VN30F2M"]) tại ngày d. Thiếu / null ⇒ []."""
    terms = settings.get("recorder.also_record")
    if terms is None:
        return []
    if not isinstance(terms, (list, tuple)) or any(t not in TERMS for t in terms):
        raise ValueError(f"recorder.also_record phải là danh sách trong {TERMS}, nhận {terms!r}")
    listed = contracts.listed_contracts(d, cal)
    return [listed[t] for t in terms]


def feed_kwargs(settings, d, cal: TradingCalendar, roll_days_before_expiry: int) -> dict:
    """Tham số thêm cho DnseFeed: HĐ ghi thêm trên CÙNG kết nối, ngoài HĐ bot giao dịch, không trùng.

    - `recorder.record_next_contract_on_roll_eve`: ngày trước roll ghi HĐ kế tiếp;
    - `recorder.also_record`: các kỳ hạn ghi thêm MỖI ngày.
    Cả hai mặc định tắt tới khi `dnse_feed_probe.py --extra-contract` xác nhận đăng ký nhiều mã (broker_notes §1.4)."""
    primary = contracts.trading_contract(d, cal, roll_days_before_expiry)
    wanted = roll_eve_extras(d, cal, roll_days_before_expiry) \
        if settings.get("recorder.record_next_contract_on_roll_eve") is True else []
    wanted += also_record_extras(settings, d, cal)
    out: list[str] = []
    for name in wanted:
        if name != primary and name not in out:
            out.append(name)
    return {"extra_contracts": out}


def computed_listing(d, cal: TradingCalendar, roll_days_before_expiry: int, extras) -> list[str]:
    """Mã KRX TÍNH TOÁN (--assume-computed-contract) của HĐ giao dịch + HĐ ghi thêm."""
    names = [contracts.trading_contract(d, cal, roll_days_before_expiry), *extras]
    return [contracts.krx_symbol(*contracts.contract_ym(n)) for n in names]


async def record_session(feed: DataFeed, recorder: TickRecorder, mclock: MarketClock, *,
                         stop_at: time,
                         poll: Callable[[float], Awaitable[None]] = asyncio.sleep,
                         heartbeat: Optional[Callable[[], None]] = None,
                         stale_warn_every_s: float = 60.0,
                         stall: Optional[StallDetector] = None,
                         on_stall: Optional[Callable[[str], None]] = None) -> int:
    """Chạy feed → recorder tới `stop_at`. Trả 0 nếu êm, 1 nếu feed chết bất thường.

    `stall` (tuỳ chọn): phát hiện cả tiến trình bị treo (máy ngủ / console QuickEdit) ⇒ log cảnh báo + `on_stall(tin)`
    chạy trong luồng riêng (gửi Telegram chậm không làm treo vòng ghi)."""
    feed.on_tick(recorder.add)
    flusher = asyncio.create_task(recorder.run_flusher())
    feed_task = asyncio.create_task(feed.run())
    code = 0
    last_warn: Optional[datetime] = None
    alerts: list[asyncio.Future] = []
    try:
        while mclock.now().time() < stop_at and not feed_task.done():
            await poll(1.0)
            if heartbeat is not None:
                heartbeat()
            now = mclock.now()
            gap = stall.tick() if stall is not None else None
            if gap is not None:
                msg = stall_message(gap, now, "Recorder")
                log.warning(msg)
                if on_stall is not None:
                    alerts.append(asyncio.get_running_loop().run_in_executor(None, on_stall, msg))
            if feed.is_stale(now) and (last_warn is None
                                       or (now - last_warn).total_seconds() >= stale_warn_every_s):
                last_warn = now
                log.warning("feed %s im lặng trong phiên liên tục (lần cuối: %s) — kiểm tra kết nối/mã HĐ",
                            feed.name, feed.last_message_at)
        if feed_task.done() and feed_task.exception() is not None:
            exc = feed_task.exception()
            log.error("feed %s dừng bất thường: %s: %s", feed.name, type(exc).__name__, exc)
            code = 1
    finally:
        await feed.stop()
        if not feed_task.done():
            feed_task.cancel()
        await asyncio.gather(feed_task, return_exceptions=True)
        log.info("bộ nhớ trước khi gộp: %s", memory_summary())
        try:
            await recorder.close()
        except Exception:
            log.exception("recorder: flush/gộp cuối ngày thất bại — part đã ghi vẫn còn trên đĩa")
            code = code or 1
        await asyncio.gather(flusher, *alerts, return_exceptions=True)
        log.info("recorder: %s; bộ nhớ: %s", recorder.stats(), memory_summary())
    return code


def eod_message(day, code: int, vcode: Optional[int], rep, error: Optional[str]) -> str:
    """Tin Telegram cuối ngày: một dòng trạng thái + mỗi nguồn một dòng + tối đa 5 vấn đề."""
    bad = []
    if code:
        bad.append("feed dừng bất thường / flush lỗi (xem log)")
    if error:
        bad.append(f"kiểm định lỗi: {error}")
    elif vcode == 2:
        bad.append("không có dữ liệu")
    elif vcode == 1:
        bad.append("kiểm định có vấn đề")
    lines = [f"{'⚠️' if bad else '✅'} Recorder {day}" + (": " + "; ".join(bad) if bad else ": dữ liệu ổn")]
    if rep is not None:
        for name, src in sorted(rep.sources.items()):
            gap_total = sum(g.seconds for g in src.gaps)
            vol = src.volume or {}
            vol_txt = f"hụt KL {vol.get('missing')}" if vol.get("checked") else "không kiểm được KL"
            span = (f"{src.first_ts:%H:%M:%S}→{src.last_ts:%H:%M:%S}" if src.first_ts and src.last_ts else "—")
            lines.append(f"{name}: {src.n_ticks:,} tick, {span}, {len(src.gaps)} khoảng trống ({gap_total:.0f}s), "
                         f"{vol_txt}, {len(rep.bars.get(name, []))} bar")
        issues = list(rep.issues)
        lines += [f"! {i}" for i in issues[:5]]
        if len(issues) > 5:
            lines.append(f"! +{len(issues) - 5} vấn đề khác (data/validation/{day}.json)")
    return "\n".join(lines)


def finish(day, code: int, settings, *, validate, notify) -> int:
    """Kiểm định cuối ngày + tin Telegram. Không bao giờ văng; trả nguyên mã thoát của recorder."""
    vcode, rep, error = None, None, None
    try:
        vcode, rep = validate(day, settings)
        log.info("Kiểm định dữ liệu:\n%s", rep.summary())
        if vcode == 1:
            log.warning("Dữ liệu hôm nay có vấn đề — xem data/validation/%s.json", day)
    except Exception as exc:
        log.exception("Kiểm định dữ liệu cuối ngày lỗi (dữ liệu tick đã lưu không bị ảnh hưởng)")
        error = f"{type(exc).__name__}: {exc}"
    if settings.get("recorder.notify_end_of_day", False):
        try:
            notify(eod_message(day, code, vcode, rep, error))
        except Exception as exc:                  # cảnh báo hỏng không được đổi kết quả recorder
            log.error("Gửi báo cáo cuối ngày lên Telegram thất bại: %s", exc)
    return code


def main(argv=None) -> int:
    from core.settings import load_settings
    from feeds.data_feed_dnse import DnseFeed
    from live.instance_lock import InstanceLock, LockHeld

    ap = argparse.ArgumentParser(description="Ghi tick VN30F cả ngày rồi thoát")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--krx", nargs="+", help="mã KRX đang niêm yết (đã kiểm tay)")
    g.add_argument("--assume-computed-contract", action="store_true",
                   help="tin mã do core.contracts tính (chỉ để ghi dữ liệu)")
    args = ap.parse_args(argv)

    settings = load_settings()
    try:
        from dotenv import load_dotenv
        from core.settings import REPO_ROOT
        load_dotenv(REPO_ROOT / ".env")          # Task Scheduler không đặt cwd = repo
    except ImportError:
        pass
    from monitoring.logger import setup_logging
    setup_logging(settings.path("paths.log_dir"), prefix="record")   # logs/record_YYYY-MM-DD.jsonl
    from utils.win_console import guard_process   # QuickEdit / máy ngủ làm treo cả recorder (sự cố 01/12/2026)
    for line in guard_process():
        log.info(line)

    mclock = MarketClock.from_settings(settings)
    start, stop = _hhmm(settings.require("recorder.start")), _hhmm(settings.require("recorder.stop"))
    action, wait_s = plan(mclock.now(), mclock.calendar, start, stop)
    if action in ("skip", "done"):
        log.info("Không ghi: %s", "không phải ngày giao dịch" if action == "skip" else "đã quá giờ dừng")
        return 0
    key, secret = os.environ.get("DNSE_API_KEY"), os.environ.get("DNSE_API_SECRET")
    if not key or not secret:
        log.error("Thiếu DNSE_API_KEY / DNSE_API_SECRET trong .env")
        return 2

    today = mclock.now().date()
    extra_kw = feed_kwargs(settings, today, mclock.calendar, mclock.roll_days_before_expiry)
    if extra_kw["extra_contracts"]:
        log.info("Ghi thêm %s (ngoài HĐ giao dịch)", ", ".join(extra_kw["extra_contracts"]))

    async def lister():
        if args.krx:
            return [s.strip().upper() for s in args.krx]
        krx = computed_listing(today, mclock.calendar, mclock.roll_days_before_expiry, extra_kw["extra_contracts"])
        log.warning("Dùng mã hợp đồng TÍNH TOÁN %s — chưa đối chiếu danh sách broker", ", ".join(krx))
        return krx

    lock = InstanceLock(settings.path("paths.state_dir") / "recorder.lock", mode="recorder",
                        stale_after_s=float(settings.get("live.lock_stale_after_seconds", 120)))
    try:
        lock.acquire()
    except LockHeld as exc:
        log.error("Đã có recorder khác đang chạy: %s", exc)
        return 3
    try:
        async def go() -> int:
            if action == "wait":
                log.info("Chờ %.0f giây tới %s", wait_s, start.strftime("%H:%M"))
                await asyncio.sleep(wait_s)
            feed = DnseFeed.from_settings(settings, key, secret, lister, mclock, **extra_kw)
            rec = TickRecorder.from_settings(settings, mclock.clock)
            log.info("Ghi vào %s, dừng lúc %s", rec.day_dir(), stop.strftime("%H:%M"))
            threshold = settings.get("monitoring.stall_alert_seconds")
            stall = StallDetector(float(threshold)) if threshold else None
            return await record_session(feed, rec, mclock, stop_at=stop, heartbeat=lock.heartbeat, stall=stall,
                                        on_stall=lambda text: notify(f"{text}\n({socket.gethostname()})",
                                                                     channel="trading", parse_mode=""))
        code = asyncio.run(go())
    finally:
        lock.release()
    # kiểm định + dựng bar 1 phút cho backtest (P1.5) + báo cáo Telegram
    from monitoring.telegram import send_message
    from scripts.validate_day import run as validate
    host = socket.gethostname()
    return finish(today, code, settings, validate=validate,
                  notify=lambda text: send_message(f"{text}\n({host})", channel="trading", parse_mode=""))


if __name__ == "__main__":
    raise SystemExit(main())
