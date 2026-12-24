"""Runner live/paper (PROMPTS P5.1) — vòng lặp sự kiện một ngày giao dịch.

Khởi động (`startup`):
  ngày nghỉ ⇒ thoát 0; `risk.new_day`; nạp bộ đếm trong ngày đã lưu (`live/state_store.py` —
  khởi động lại giữa phiên không xoá giới hạn lỗ ngày/lượt giao dịch); ĐỐI SOÁT vị thế + lệnh chờ
  từ broker (broker là sự thật); thấy vị thế có sẵn ⇒ cảnh báo (risk sẽ đòi stop hoặc đóng);
  tổng lãi nhiều ngày của chiến lược (`live/strategy_file.py`): chưa bật, file hỏng hoặc đang bị khoá ⇒ báo
  Telegram, thoát 2; broker còn vị thế thì chạy tiếp chỉ để giữ và đóng nó, không mở lệnh mới.
Mỗi vòng (`step`, mặc định mỗi giây):
  1. heartbeat khoá phiên (mỗi `heartbeat_s`) — mất khoá ⇒ DỪNG NGAY, không gửi thêm lệnh (thoát 3);
     lưu bộ đếm trong ngày;
  2. ping broker ⇒ `broker_last_seen` (TRƯỚC mọi quyết định của vòng này);
  3. xử lý tick đã nhận: giá đánh dấu, paper broker khớp lệnh, dựng bar; sức khoẻ feed ⇒
     `state.feed_healthy`;
  4. bar đóng theo đồng hồ ⇒ strategy ⇒ ExecutionManager (qua risk);
  5. lệnh Telegram: /kill /status /pnl /help;
  6. `risk.check` ⇒ hành động (flatten, kill, khẩn cấp); gỡ hedge khi broker chính sống lại;
  (đầu mỗi vòng) cả tiến trình vừa đứng yên > `monitoring.stall_alert_seconds` (máy ngủ / console QuickEdit) ⇒
     cảnh báo + `risk.note_stall` (có vị thế + treo trong phiên liên tục ⇒ đóng hết);
  7. kết thúc: kill + đã phẳng ⇒ báo cáo, thoát 0 (quá `kill_flat_timeout_s` chưa phẳng ⇒ thoát 1);
     sau giờ đóng cửa ⇒ báo cáo, thoát 0 nếu phẳng, 1 nếu còn vị thế.
Báo cáo cuối ngày: lệnh, P&L sau phí, lệnh bị risk từ chối kèm lý do, cảnh báo — gửi Telegram và
ghi `<report_dir>/daily_YYYY-MM-DD.txt`.

Chạy: `python -m live.runner --assume-computed-contract` (paper).
Live: TRADING_MODE=live VÀ `--live` ⇒ `live/wiring.py` lắp DNSE chính + SSI dự phòng + feed tổng hợp
DNSE/SSI + stream lệnh SSI; thiếu khoá/giá trị nào (settings null, `api_verified` false, .env) ⇒ thoát 2
trước khi kết nối. Khởi động live chờ `/otp` cho từng broker (tối đa `live.otp_wait_seconds`) rồi mới
đối soát vị thế và giao dịch.
Lệnh Telegram `/otp [dnse|ssi] <mã>` chuyển mã OTP cho broker cần token, không nhắc lại mã.
"""
from __future__ import annotations

import argparse
import asyncio
import inspect
import logging
import math
import os
import re
import sys
from collections import Counter, deque
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backtest.report import TradeBook, compute_metrics  # noqa: E402
from brokers.base import BrokerAdapter  # noqa: E402
from brokers.paper import PaperBroker  # noqa: E402
from monitoring.logger import log_event, setup_logging  # noqa: E402
from monitoring.stall import StallDetector, stall_message  # noqa: E402
from core.bars import BarBuilder  # noqa: E402
from core.clock import MarketClock, SessionState  # noqa: E402
from core.execution import ExecutionManager  # noqa: E402
from core.models import AccountState, Bar, Signal, SignalAction, Tick  # noqa: E402
from core.settings import Settings  # noqa: E402
from feeds.base import DataFeed  # noqa: E402
from live import warmup  # noqa: E402
from live.emergency import EmergencyHandler  # noqa: E402
from live.instance_lock import LockHeld  # noqa: E402
from live.state_store import load_daily_state, save_daily_state  # noqa: E402
from live.strategy_file import Held, StrategyFile  # noqa: E402
from risk.risk_manager import STOP_TAG, RiskManager  # noqa: E402
from strategy.base import Strategy, StrategyContext, history_days  # noqa: E402
from utils.atomic_io import write_text_atomic  # noqa: E402
from utils.text import vn  # noqa: E402

log = logging.getLogger(__name__)
log.addHandler(logging.NullHandler())

HELP = ("/kill — huỷ lệnh chờ, đóng vị thế, dừng bot · /status — trạng thái · /pnl — lãi/lỗ hôm nay · "
        "/otp [dnse|ssi] <mã> — token cho broker (mã trong email/SMS)")


@dataclass
class RunnerConfig:
    tick_s: float = 1.0
    heartbeat_s: float = 30.0
    command_poll_s: float = 3.0
    kill_flat_timeout_s: float = 120.0
    bar_grace_s: float = 0.5
    max_consecutive_errors: int = 5
    otp_wait_s: float = 600.0          # live: chờ /otp cho broker cần token trước khi đối soát
    reping_after_s: float = 1.0        # vòng đã chạy lâu hơn ⇒ ping broker lại ngay trước risk.check (sự cố 21/12/2026)
    alert_repeat_s: float = 60.0       # cùng một hành động risk ép (đóng/hedge/broker chết) báo lại tối đa mỗi N giây


class Runner:
    def __init__(self, *, settings: Settings, strategy: Strategy, strategy_file: StrategyFile, feed: DataFeed,
                 broker: BrokerAdapter, market_clock: MarketClock, risk: RiskManager,
                 state: AccountState, backup_broker: Optional[BrokerAdapter] = None, lock=None,
                 notify: Optional[Callable[[str], Any]] = None,
                 fetch_commands: Optional[Callable[[], Awaitable[list[str]]]] = None,
                 state_path: Optional[Path] = None, report_dir: Optional[Path] = None,
                 config: RunnerConfig = RunnerConfig(), mode: str = "paper",
                 background: Sequence[Callable[[], Awaitable[None]]] = (),
                 preflight: Sequence[Callable[[], Awaitable[None]]] = (),
                 auth: Sequence[Any] = (),
                 history_loader: Optional[Callable[[date], Any]] = None,
                 stall: Optional[StallDetector] = None,
                 today_bars_loader: Optional[Callable[[date, str], Sequence[Any]]] = None):
        self.settings, self.strategy, self.feed = settings, strategy, feed
        # tổng lãi nhiều ngày của chiến lược; BẮT BUỘC có, vì quên nối thì trần sụt giảm tắt mà không ai biết
        self.strategy_file = strategy_file
        self._stops: dict[tuple[str, str], float] = {}  # (broker, hợp đồng) → stop cuối cùng đã đặt cho vị thế đang mở
        # history_loader(hôm nay) → đối tượng có `.view(hđ)` (live/history.py); chỉ gọi khi chiến lược cần
        self.history_loader = history_loader
        self._history = None
        self._history_views: dict[str, tuple[Bar, ...]] = {}
        self.broker, self.backup_broker = broker, backup_broker
        self.clock, self.risk, self.state = market_clock, risk, state
        self.lock, self.notify, self.fetch_commands = lock, notify, fetch_commands
        self.state_path, self.report_dir = state_path, report_dir
        self.config, self.mode = config, mode
        self.multiplier = float(settings.require("contract.multiplier_vnd_per_point"))
        self.brokers = {broker.name: broker}
        self.emergency = None
        if backup_broker is not None:
            self.brokers[backup_broker.name] = backup_broker
            self.emergency = EmergencyHandler(risk, state, self.brokers, primary=broker.name,
                                              backup=backup_broker.name, clock=market_clock,
                                              notify=notify)
        self.execution = ExecutionManager(broker, risk, state, market_clock.clock,
                                          float(settings.require("contract.tick_size_points")),
                                          emergency=self.emergency)
        self.book = TradeBook(self.multiplier, tag_of=lambda cid: self.execution.orders[cid].tag
                              if cid in self.execution.orders else "")
        for b in self.brokers.values():
            b.on_fill(self.book.on_fill)
        self.bars = BarBuilder(grace_s=config.bar_grace_s)
        self._bars_today: dict[str, list[Bar]] = {}
        self._ticks: deque[Tick] = deque()
        feed.on_tick(self._ticks.append)
        self._last_heartbeat: Optional[datetime] = None
        self._last_commands: Optional[datetime] = None
        self._kill_seen_at: Optional[datetime] = None
        self._kill_paused = False                      # /kill ngoài phiên liên tục: tạm dừng đếm giờ
        self._events_seen = 0                          # số sự kiện execution đã xem (chuyển 'deferred' lên Telegram)
        self._alerted_at: dict[tuple[str, str], datetime] = {}   # hành động risk đã báo Telegram (chống lặp)
        self._alerts: list[str] = []
        self._halted = False
        self._reported = False
        self._saved_key: Optional[tuple] = None
        self._background = list(background)            # vd stream lệnh SSI
        self.preflight = list(preflight)                # vd đối chiếu hợp đồng với broker (live)
        # đối tượng cần OTP mà KHÔNG phải broker (vd token SSI cho feed ở paper): connect/trading_ready/submit_otp
        self.auth = {a.name: a for a in auth}
        self._bg_tasks: list[asyncio.Task] = []
        self._bg_alerted: set[int] = set()
        self._queued: deque[str] = deque()             # cảnh báo từ callback đồng bộ (feed tổng hợp)
        # phát hiện cả tiến trình bị treo (máy ngủ / console QuickEdit) — monitoring/stall.py, sự cố 01/12/2026
        self.stall = stall
        # (ngày, HĐ) → [(tên nguồn, hàm trả nến hôm nay)] — khởi động giữa phiên thì nạp lại (live/warmup.py)
        self.today_bars_loader = today_bars_loader

    # ------------------------------------------------------------------ tiện ích ----

    async def _say(self, text: str) -> None:
        self._alerts.append(text) if text.startswith(("⚠️", "🚨")) else None
        log.info("runner: %s", text, extra={"event": "notify"})
        if self.notify is None:
            return
        try:
            res = self.notify(text)
            if inspect.isawaitable(res):
                await res
        except Exception:
            log.exception("runner: gửi thông báo lỗi")

    async def _forward_deferred(self) -> None:
        """Sự kiện execution cần người biết ⇒ Telegram (và báo cáo cuối ngày):
        - hoãn đóng ngoài phiên liên tục (mỗi lần hoãn chỉ có MỘT sự kiện);
        - risk ÉP hành động (FLATTEN_ALL / FLATTEN_SYMBOL / KILL / EMERGENCY_HEDGE) và broker chết lúc cần đóng — trước
          21/12/2026 chỉ ghi log nên lệnh bị đóng sau 42 s mà Telegram im lặng. risk phát lại cùng hành động mỗi vòng
          (số giây trong lý do tăng dần) ⇒ cùng nội dung (bỏ số) chỉ báo lại sau `alert_repeat_s`."""
        events = self.execution.events
        for e in events[self._events_seen:]:
            if e.kind == "deferred":
                await self._say(f"⚠️ {e.symbol}: {e.message}")
            elif e.kind in ("action", "broker_down"):
                key = (e.kind, re.sub(r"\d+(?:[.,]\d+)?", "#", e.message) + "|" + (e.symbol or ""))
                last = self._alerted_at.get(key)
                if last is not None and (e.ts - last).total_seconds() < self.config.alert_repeat_s:
                    continue
                self._alerted_at[key] = e.ts
                where = f" [{e.symbol}]" if e.symbol else ""
                await self._say(f"🚨 Risk/khớp lệnh{where}: {e.message}")
        self._events_seen = len(events)

    async def _reping_if_slow(self, step_start: datetime) -> None:
        """Sự cố 21/12/2026: một await chậm GIỮA lần ping đầu vòng và `risk.check` (getUpdates Telegram treo 10 s) làm
        lần-thấy-broker cũ đi ⇒ risk tưởng broker mất kết nối dù broker vẫn sống. Vòng đã chạy quá `reping_after_s` ⇒
        ping lại; ping thất bại thì giữ mốc cũ (broker chết thật vẫn kích hoạt quy trình khẩn cấp)."""
        if (self.clock.now() - step_start).total_seconds() < self.config.reping_after_s:
            return
        for name, b in self.brokers.items():
            if await self._ping(b):
                self.state.broker_last_seen[name] = self.clock.now()

    def _flat(self) -> bool:
        return (not any(p.qty != 0 for p in self.state.positions.values())
                and not self.state.working_orders)

    def _counters(self) -> tuple:
        s = self.state
        total = s.strategy_total
        return (s.trades_today, s.consecutive_losses, s.realized_points_today, s.fees_points_today,
                s.locked_for_day, s.kill_reason, s.emergency_reason, len(s.approved_order_ids),
                total and total.locked)

    def _save_if_changed(self) -> None:
        """Lưu ngay khi bộ đếm rủi ro đổi — mất điện ngay sau khi chạm ngưỡng không được làm mất khoá (golive #12)."""
        key = self._counters()
        if key != self._saved_key:
            self._save()
            self._saved_key = key

    def _held(self) -> tuple[Held, ...]:
        """Vị thế đang mở, kèm stop. Đang đóng thì lệnh stop đã huỷ: giữ giá stop cuối cùng."""
        self._stops |= {(o.broker, o.symbol): o.price for o in self.state.working_orders.values() if o.tag == STOP_TAG}
        held = [p for p in self.state.positions.values() if p.qty != 0]
        self._stops = {k: v for k, v in self._stops.items() if k in {(p.broker, p.symbol) for p in held}}
        return tuple(Held(p.broker, p.symbol, p.qty, p.avg_price, self._stops.get((p.broker, p.symbol))) for p in held)

    def _save_total(self) -> None:
        """Ghi tổng lãi nhiều ngày của chiến lược. Ghi trượt ⇒ không mở lệnh mới tới khi ghi lại được (thử lại mỗi nhịp tim)."""
        total = self.state.strategy_total
        if total is None or not self.strategy_file.loaded:
            return                                     # chưa đọc được file: để nguyên cho người dùng xử lý
        try:
            self.strategy_file.save(total, self._held())
        except Exception as exc:
            log.exception("runner: ghi tổng lãi của chiến lược lỗi")
            if not total.unusable:
                self.queue_alert(f"🚨 Không ghi được file tổng lãi của chiến lược ({type(exc).__name__}: {exc}) — không mở lệnh mới "
                                 "tới khi ghi lại được")
            total.unusable = f"chưa ghi được file {self.strategy_file.path.name}"
            return
        if total.unusable:
            self.queue_alert("✅ Đã ghi lại được file tổng lãi của chiến lược")
        total.unusable = ""

    def _save(self) -> None:
        """Bot bị treo lâu quá thì bản khác đã lên thay: các file này giờ là của bản đó, đè số cũ lên là xoá mất phần lãi lỗ nó vừa ghi."""
        if self.lock is not None and not self.lock.mine():
            return
        self._save_total()
        if self.state_path is not None:
            try:
                save_daily_state(self.state, self.state_path)
            except Exception:
                log.exception("runner: lưu trạng thái lỗi")

    # ------------------------------------------------------------------ khởi động ----

    async def startup(self) -> Optional[int]:
        n_hist = history_days(self.strategy)
        if n_hist and self.history_loader is None:
            # backtest cấp `ctx.history` mà runner không có nguồn ⇒ chạy sẽ lệch backtest (CLAUDE.md mục 2)
            await self._say(f"🚨 Chiến lược cần lịch sử {n_hist} phiên (ctx.history) nhưng runner chưa có nguồn "
                            "lịch sử — thoát, KHÔNG giao dịch")
            return 2
        now = self._last_heartbeat = self.clock.now()         # khoá phiên vừa lấy xong
        if not self.clock.is_trading_day(now.date()):
            log.info("runner: %s không phải ngày giao dịch", now.date())
            return 0
        self._history = None
        self._history_views = {}
        if n_hist:
            # TRƯỚC khi kết nối broker: thiếu lịch sử ⇒ không giao dịch (live/history.py — nghiêm ngặt)
            try:
                self._history = self.history_loader(now.date())
            except Exception as exc:
                await self._say(f"🚨 Lịch sử {n_hist} phiên cho chiến lược không dùng được: "
                                f"{type(exc).__name__}: {exc} — thoát, KHÔNG giao dịch")
                return 2
        self.risk.new_day(self.state, now.date())
        try:
            restored = self.state_path is not None and load_daily_state(self.state_path, self.state)
        except ValueError as exc:
            # KHÔNG tự bỏ qua: chạy với bộ đếm về 0 = xoá ngầm giới hạn lỗ ngày (sự cố 02/12/2026 — reset cứng ⇒ toàn byte 0)
            log.error("runner: %s", exc)
            await self._say(f"🚨 {exc} — KHÔNG giao dịch. Nếu do mất điện (file toàn byte 0): đổi tên file đó rồi chạy "
                            "lại — bộ đếm trong ngày về 0; với live, đối chiếu tay số lượt + lãi/lỗ hôm nay trên broker "
                            "trước khi chạy lại.")
            return 2
        if restored:
            await self._say(f"Khôi phục bộ đếm hôm nay: {self.state.trades_today} lượt, "
                            f"lãi/lỗ {self.state.realized_points_today:+.1f} điểm")
        total, before = self.strategy_file.load()
        self.state.strategy_total = total
        self._stops = {(h.broker, h.symbol): h.stop for h in before if h.stop is not None}
        off = bool(total.locked or total.unusable)
        if total.locked:
            await self._say(f"🛑 Chiến lược đang bị khoá từ {total.locked_at:%H:%M %d/%m/%Y} — KHÔNG giao dịch. {total.locked}")
        elif total.unusable:
            await self._say(f"🚨 Chưa biết tổng lãi nhiều ngày của chiến lược ({total.unusable}) — KHÔNG giao dịch. Muốn chạy chiến lược này "
                            f"thì gõ lệnh dưới đây trong thư mục của bot, rồi khởi động lại bot (docs/runner.md):\n{self.strategy_file.command()}")
        for b in self.brokers.values():
            await b.connect()
        for a in self.auth.values():
            await a.connect()
        code = await self._wait_for_tokens()
        if code is not None:
            return code
        for check in self.preflight:
            try:
                await check()
            except Exception as exc:
                await self._say(f"🚨 Kiểm trước giao dịch thất bại: {type(exc).__name__}: {exc} — thoát, KHÔNG giao dịch")
                return 2
        now = self.clock.now()
        for name, b in self.brokers.items():
            for sym, pos in (await b.positions()).items():
                if pos.qty != 0:
                    self.state.positions[f"{name}:{sym}"] = replace(pos, broker=name)
            for o in await b.open_orders():
                self.state.working_orders[o.client_order_id] = o
            if await self._ping(b):
                self.state.broker_last_seen[name] = now
        held = [f"{p.broker} {p.symbol} {p.qty:+d}" for p in self.state.positions.values() if p.qty]
        if held:
            await self._say(f"⚠️ Khởi động thấy vị thế có sẵn trên broker: {', '.join(held)} — bot nhận "
                            "vị thế này; thiếu stop sẽ bị đóng sau stop_grace_seconds")
        await self._count_vanished(before, today=restored)
        if (off or now.time() >= self.clock.schedule.close) and self._flat():
            self._save()
            await self._say_queued()
            if off:
                return 2
            await self._say("Hôm nay đã hết giờ giao dịch, bot không có gì để làm nên tự tắt")          # báo cáo của cả ngày đã có, đừng ghi đè
            return 0
        if off:
            await self._say("⚠️ Broker còn vị thế hoặc lệnh chờ: bot chạy tiếp chỉ để giữ và đóng nó, không mở lệnh mới")
        await self._warmup(self.clock.now())
        self.state.market_data_at = now                  # mốc chờ dữ liệu đầu tiên sau khởi động
        self._save()
        name = getattr(self.strategy, "TITLE", None) or type(self.strategy).__name__
        await self._say(f"🤖 Runner {self.mode} khởi động {now:%Y-%m-%d %H:%M:%S} · chiến lược {name}{self._total_line()}")
        return None

    async def _count_vanished(self, before: Sequence[Held], today: bool) -> None:
        """Lần trước bot chết lúc đang giữ lệnh: phần nào broker không còn giữ thì tính nốt vào tổng lãi. Hai lệnh ngược chiều của một hợp đồng (đối ứng khẩn
        cấp) đã cố định lãi lỗ ở hai giá vào; còn lại thì như đã thoát ở stop."""
        gone = []
        for h in before:
            now = self.state.positions.get(f"{h.broker}:{h.symbol}")
            left = now.qty if now is not None and now.qty * h.qty > 0 else 0
            if abs(left) < abs(h.qty):
                gone.append(replace(h, qty=h.qty - left))

        async def count(what: str, how: str, qty: int, price: float, out: Optional[float]) -> None:
            points = self.risk.note_vanished(self.state, qty, price, out, today=today)
            await self._say(f"⚠️ Lần trước bot dừng lúc đang giữ {what}, giờ broker không còn: {how}, {vn(points, sign=True)} điểm vào tổng lãi của "
                            "chiến lược")
        while gone:
            h = gone.pop(0)
            for i, other in enumerate(gone):
                if h.symbol == other.symbol and h.qty * other.qty < 0:
                    n, streak = min(h.qty, -other.qty, key=abs), self.state.consecutive_losses
                    await count(f"{h.symbol} {n:+d} giá {vn(h.price)} ({h.broker}) và {-n:+d} giá {vn(other.price)} ({other.broker})",
                                "hai lệnh ngược chiều nên lãi lỗ đã cố định", n, h.price, other.price)
                    self.state.consecutive_losses = streak         # cả vụ đối ứng là một lượt thua, đã đếm lúc đối ứng
                    h, gone[i] = replace(h, qty=h.qty - n), replace(other, qty=other.qty + n)
            if h.qty:
                how = "coi như lỗ bằng ngưỡng lỗ ngày (không biết stop ở đâu)" if h.stop is None else f"tính như đã thoát ở stop {vn(h.stop)}"
                await count(f"{h.symbol} {h.qty:+d} giá {vn(h.price)}", f"không biết đã thoát ở giá nào nên {how}", h.qty, h.price, h.stop)

    def _otp_targets(self) -> dict[str, Any]:
        out = {n: b for n, b in self.brokers.items() if callable(getattr(b, "submit_otp", None))}
        for n, a in self.auth.items():
            out.setdefault(n, a)                        # trùng tên broker (live: broker ssi) ⇒ broker nhận
        return out

    def _not_ready(self) -> list[str]:
        names = {n: b for n, b in self.brokers.items()}
        for n, a in self.auth.items():
            names.setdefault(n, a)
        return [n for n, x in names.items() if getattr(x, "trading_ready", True) is False]

    async def _wait_for_tokens(self) -> Optional[int]:
        """Broker thật cần token (OTP) mới đặt/huỷ lệnh được ⇒ chờ `/otp` TRƯỚC khi đối soát và giao dịch.

        Quá `otp_wait_s` ⇒ thoát 2 (không giao dịch nửa vời); `/kill` trong lúc chờ ⇒ thoát 0.
        """
        pending = self._not_ready()
        if not pending:
            return None
        start = self.clock.now()
        await self._say(f"⏳ Chờ OTP cho {', '.join(pending)} — trả lời /otp <broker> <mã> "
                        f"(tối đa {self.config.otp_wait_s:.0f}s)")
        while True:
            await self._commands(self.clock.now())
            if not await self._beat(self.clock.now(), save=False):         # chưa hỏi broker đang giữ gì: ghi lúc này là xoá mất lệnh dở dang
                return 3
            if self.state.kill_reason:
                await self._say("🛑 Dừng theo /kill trước khi giao dịch")
                return 0
            pending = self._not_ready()
            if not pending:
                await self._say("✅ Đủ token cho mọi broker — bắt đầu đối soát vị thế")
                return None
            if (self.clock.now() - start).total_seconds() >= self.config.otp_wait_s:
                await self._say(f"🚨 Không nhận được OTP cho {', '.join(pending)} sau "
                                f"{self.config.otp_wait_s:.0f}s — thoát, KHÔNG giao dịch")
                return 2
            await asyncio.sleep(self.config.tick_s)

    # ------------------------------------------------------------------ tác vụ nền ----

    def queue_alert(self, text: str) -> None:
        """Cho callback đồng bộ (vd cảnh báo feed tổng hợp) gửi tin; vòng step kế tiếp sẽ gửi."""
        self._queued.append(str(text))

    def start_background(self) -> None:
        self._bg_tasks = [asyncio.create_task(f()) for f in self._background]

    async def stop_background(self) -> None:
        for t in self._bg_tasks:
            if not t.done():
                t.cancel()
        await asyncio.gather(*self._bg_tasks, return_exceptions=True)
        self._bg_tasks = []

    async def _say_queued(self) -> None:
        while self._queued:
            await self._say(self._queued.popleft())

    async def _check_background(self) -> None:
        await self._say_queued()
        for i, t in enumerate(self._bg_tasks):
            if t.done() and i not in self._bg_alerted and not t.cancelled() and t.exception() is not None:
                self._bg_alerted.add(i)
                exc = t.exception()
                await self._say(f"🚨 Tác vụ nền dừng: {type(exc).__name__}: {exc} — khớp lệnh vẫn đọc qua REST")

    async def _ping(self, b: BrokerAdapter) -> bool:
        try:
            return bool(await b.ping())
        except Exception:
            return False

    async def _beat(self, now: datetime, save: bool = True) -> bool:
        """Tới nhịp thì báo vào khoá phiên và ghi file. False: bản khác đã chiếm khoá, phải dừng ngay."""
        if self.lock is None or self._last_heartbeat is None or (now - self._last_heartbeat).total_seconds() < self.config.heartbeat_s:
            return True
        try:
            self.lock.heartbeat()
        except (LockHeld, RuntimeError) as exc:
            self._halted = True
            self.execution.halted = True
            await self._say(f"🚨 Mất khoá phiên ({exc}) — DỪNG NGAY, không gửi thêm lệnh. "
                            "Kiểm tra máy còn lại và vị thế trên app.")
            return False
        self._last_heartbeat = now
        if save:
            self._save()
        return True

    # ------------------------------------------------------------------ một vòng ----

    async def step(self) -> Optional[int]:
        if self._halted:
            return 3
        now = self.clock.now()
        gap = self.stall.tick() if self.stall is not None else None
        if gap is not None:
            exposed = not self._flat()
            self.risk.note_stall(self.state, gap)              # risk quyết: có vị thế + treo trong phiên ⇒ đóng hết
            await self._say(stall_message(gap, now, "Bot", icon="🚨" if exposed else "⚠️")
                            + (" Đang có vị thế ⇒ risk đóng hết nếu khoảng treo rơi vào phiên liên tục."
                               if exposed else ""))
        await self._check_background()
        # trạng thái kết nối/feed cập nhật TRƯỚC khi ra quyết định trong vòng này
        for name, b in self.brokers.items():
            if await self._ping(b):
                self.state.broker_last_seen[name] = now
        if not await self._beat(self.clock.now()):             # sau mọi chỗ chờ mạng, trước khi đụng tới lệnh: treo lúc đang chờ thì bản khác đã lên thay
            return 3

        new_bars: list[Bar] = []
        while self._ticks:
            t = self._ticks.popleft()
            mark = t.last if t.last is not None else t.mid
            if mark is not None:
                self.state.last_prices[t.symbol] = mark
                self.state.market_data_at = now          # luật mất dữ liệu khi có vị thế (golive #9)
            for b in self.brokers.values():
                # paper: khớp lệnh mô phỏng; DNSE: stop do bot giữ chạm giá ⇒ gửi MTL
                handler = getattr(b, "on_tick", None)
                if handler is not None:
                    res = handler(t)
                    if inspect.isawaitable(res):
                        await res
            await self.execution.drain()      # từng tick: huỷ TP/stop còn lại TRƯỚC tick sau (golive #4)
            new_bars += self.bars.on_tick(t)
        healthy = getattr(self.feed, "healthy", None)
        self.state.feed_healthy = (not self.feed.is_stale(now)) if healthy is None else bool(healthy)
        new_bars += self.bars.on_time(now)
        for bar in new_bars:
            await self._on_bar(bar)

        await self._commands(now)

        await self.execution.maintain()
        await self.execution.drain()
        await self._reping_if_slow(now)
        if not await self._beat(self.clock.now()):             # treo ở nửa sau của vòng: giá đã cũ, risk sẽ đòi đóng lệnh mà bản kia đang giữ
            return 3
        actions = self.risk.check(self.state)
        for a in actions:
            log_event(log, "risk_action", level=logging.WARNING, kind=a.kind, reason=a.reason, symbol=a.symbol,
                      broker=a.broker)
        if actions:
            await self.execution.handle_actions(actions)
            await self.execution.drain()
        self._save_if_changed()
        if self.emergency is not None and self.emergency.needs_unwind() and \
                self.risk.broker_alive(self.state, self.broker.name):
            await self.emergency.unwind()

        await self._forward_deferred()
        if self.state.kill_reason and self._kill_seen_at is None:
            self._kill_seen_at = now
        if self._kill_seen_at is not None:
            if self._flat():
                await self._finish(now, "kill-switch")
                return 0
            if self.clock.session_state(now) is not SessionState.CONTINUOUS:
                # nghỉ trưa/ATC: chưa đóng được ⇒ KHÔNG thoát (stop do bot giữ sẽ mất); đếm lại từ phiên kế tiếp
                self._kill_paused = True
            elif self._kill_paused:
                self._kill_paused, self._kill_seen_at = False, now
            elif (now - self._kill_seen_at).total_seconds() >= self.config.kill_flat_timeout_s:
                await self._finish(now, "kill-switch (quá hạn chờ đóng vị thế)")
                return 1
        if now.time() >= self.clock.schedule.close:
            flat = self._flat()
            await self._finish(now, "hết phiên")
            return 0 if flat else 1
        return None

    def _ctx(self, bar: Bar) -> StrategyContext:
        hist = self._bars_today.setdefault(bar.symbol, [])
        hist.append(bar)
        net = self.state.net_qty(bar.symbol)
        pos = next((p for p in self.state.positions.values()
                    if p.symbol == bar.symbol and p.broker == self.broker.name and p.qty), None)
        past = ()
        if self._history is not None:
            if bar.symbol not in self._history_views:
                self._history_views[bar.symbol] = self._history.view(bar.symbol)
            past = self._history_views[bar.symbol]
        return StrategyContext(net, pos.avg_price if pos else None, tuple(hist), past)

    async def _warmup(self, now: datetime) -> None:
        """Khởi động giữa phiên: chạy lại nến đã đóng của hôm nay qua chiến lược để dựng lại trạng thái. Tín hiệu lúc
        chạy lại thuộc quá khứ ⇒ chỉ ghi log, KHÔNG đặt lệnh; tín hiệu vào lệnh bị lỡ ⇒ báo, không vào bù."""
        sched = self.clock.schedule
        if self.today_bars_loader is None or now.time() < sched.continuous_am_start:
            return
        day = now.date()
        sym = self.clock.trading_contract(day)
        try:
            sources = list(self.today_bars_loader(day, sym))
        except Exception as exc:
            await self._say(f"⚠️ Không nạp được nến hôm nay ({type(exc).__name__}: {exc}) — chiến lược bắt đầu "
                            "từ bây giờ, có thể lỡ quyết định của hôm nay")
            return
        bars, src, gaps, errors = warmup.choose_bars(sources, now, sched, symbol=sym, day=day)
        missed, broke = [], []
        for bar in bars:
            ctx = self._ctx(bar)
            try:
                signals = self._ask(bar, ctx)
            except Exception as exc:
                log.exception("runner: strategy lỗi khi nạp lại bar %s", bar.start)
                broke.append((bar, exc))
                continue
            for sig in signals:
                log_event(log, "replay_signal", symbol=sig.symbol, action=sig.action, signal_ts=sig.ts,
                          reason=sig.reason, bar=bar.start)
                if sig.action in (SignalAction.ENTER_LONG, SignalAction.ENTER_SHORT):
                    missed.append((bar, sig))
        if bars:
            self.bars.mark_closed(sym, bars[-1].start + timedelta(seconds=bars[-1].interval_s))
            await self._say(f"Nạp lại {len(bars)} nến hôm nay của {sym} ({src}, {bars[0].start:%H:%M}→"
                            f"{bars[-1].start:%H:%M}) cho chiến lược — tín hiệu trong quá khứ không đặt lệnh")
        problems = []
        if not bars:
            problems.append("không có nến nào của hôm nay")
        if gaps:
            problems.append("thiếu " + ", ".join(f"{t:%H:%M} ({n} phút)" for t, n in gaps))
        if errors:
            problems.append("nguồn lỗi: " + "; ".join(errors))
        if problems:
            await self._say("⚠️ Nạp lại nến hôm nay chưa đủ: " + " · ".join(problems)
                            + " — quyết định của chiến lược hôm nay có thể sai lệch")
        if broke:
            bar, exc = broke[0]
            await self._say(f"⚠️ Code của chiến lược báo lỗi ở {len(broke)} nến khi nạp lại nến hôm nay, đầu tiên là nến {bar.start:%H:%M} "
                            f"({type(exc).__name__}: {exc}) — quyết định của chiến lược hôm nay có thể sai lệch")
        if self.state.net_qty(sym) == 0:
            for bar, sig in missed:
                await self._say(f"⚠️ Chiến lược có tín hiệu {getattr(sig.action, 'value', sig.action)} ở nến "
                                f"{bar.start:%H:%M} trong lúc bot không chạy — không vào bù (đã lỡ)")

    def _ask(self, bar: Bar, ctx: StrategyContext) -> list[Signal]:
        """Tín hiệu của chiến lược ở nến này. Thứ vô nghĩa (giá NaN vì numpy chia cho 0, `None`…) cũng là code hỏng: ném lỗi như khi chính nó ném."""
        signals = list(self.strategy.on_bar(bar, ctx) or ())
        for s in signals:
            prices = [p for p in (s.stop_loss, s.take_profit, *(px for px, _ in s.take_profits)) if p is not None]
            if not (isinstance(s.action, SignalAction) and s.symbol == bar.symbol and s.qty == int(s.qty) >= 1
                    and all(math.isfinite(p) and p > 0 for p in prices)):
                raise ValueError(f"tín hiệu không hợp lệ: {s!r}")
        return signals

    async def _on_bar(self, bar: Bar) -> None:
        ctx = self._ctx(bar)
        try:
            signals = self._ask(bar, ctx)
        except Exception:
            log.exception("runner: strategy lỗi ở bar %s", bar.start)
            self.risk.note_strategy_bar(self.state, bar.symbol, ok=False)      # đang giữ lệnh mà lỗi nhiều nến liền ⇒ risk đóng hết
            await self._say(f"⚠️ Strategy lỗi ở bar {bar.start:%H:%M} — bỏ qua bar này")
            return
        self.risk.note_strategy_bar(self.state, bar.symbol, ok=True)
        for sig in signals:
            log_event(log, "signal", symbol=sig.symbol, action=sig.action, signal_ts=sig.ts, qty=sig.qty,
                      stop_loss=sig.stop_loss, take_profit=sig.take_profit, reason=sig.reason, bar=bar.start)
            await self.execution.on_signal(sig)
            await self.execution.drain()

    # ------------------------------------------------------------------ Telegram ----

    async def _commands(self, now: datetime) -> None:
        if self.fetch_commands is None:
            return
        if self._last_commands is not None and \
                (now - self._last_commands).total_seconds() < self.config.command_poll_s:
            return
        self._last_commands = now
        try:
            cmds = await self.fetch_commands()
        except Exception as exc:
            log.warning("runner: đọc lệnh Telegram lỗi: %s", exc)
            return
        for c in cmds:
            if c == "kill":
                self.risk.kill(self.state, "telegram /kill")
                await self._say("🛑 Nhận /kill — huỷ lệnh chờ, đóng vị thế, dừng bot")
            elif c == "status":
                await self._say(self.status_text())
            elif c == "pnl":
                await self._say(self.pnl_text())
            elif c in ("help", "start"):
                await self._say(HELP)
            elif c == "otp" or c.startswith("otp "):
                await self._otp(c[3:].strip())
            else:
                await self._say(f"Lệnh /{c} không hỗ trợ. {HELP}")

    async def _otp(self, args: str) -> None:
        """`/otp [broker] <mã>` ⇒ token cho broker cần OTP (DNSE email, SSI SMS/email).

        Không ghi tên broker: gửi cho broker DUY NHẤT đang chờ OTP (hai broker chờ ⇒ hỏi lại, vì
        mỗi bên một mã khác nhau). KHÔNG bao giờ nhắc lại mã.
        """
        targets = self._otp_targets()
        if not targets:
            await self._say("Không broker nào cần OTP")
            return
        parts = args.split()
        if len(parts) == 2 and parts[0].lower() in targets:
            chosen, code = [targets[parts[0].lower()]], parts[1]
        elif len(parts) == 1:
            waiting = [b for b in targets.values() if getattr(b, "awaiting_otp", False)
                       and getattr(b, "trading_ready", False) is not True]
            if len(waiting) > 1 or (not waiting and len(targets) > 1):
                await self._say(f"Ghi rõ broker: /otp {'|'.join(targets)} <mã>")
                return
            chosen, code = (waiting or list(targets.values())), parts[0]
        else:
            await self._say(f"Cú pháp: /otp [{'|'.join(targets)}] <mã>")
            return
        for b in chosen:
            try:
                ok = await b.submit_otp(code)
            except Exception as exc:
                log.warning("runner: submit_otp %s lỗi: %s", b.name, type(exc).__name__)
                ok = False
            if not ok:
                await self._say(f"⚠️ {b.name}: OTP không được chấp nhận — xin mã mới rồi /otp {b.name} lại")

    def _total_line(self) -> str:
        """Dòng tổng lãi nhiều ngày của chiến lược, để nối vào cuối một tin."""
        total = self.state.strategy_total
        return "" if total is None else "\n" + self.strategy_file.line(total, self.risk.limits.max_strategy_drawdown_points)

    def status_text(self) -> str:
        now = self.clock.now()
        total = self.state.strategy_total
        pos = ", ".join(f"{p.symbol} {p.qty:+d} @{p.avg_price:.1f} ({p.broker})"
                        for p in self.state.positions.values() if p.qty) or "phẳng"
        seen = {b: f"{(now - t).total_seconds():.0f}s" for b, t in self.state.broker_last_seen.items()}
        locks = [x for x in (self.state.kill_reason and f"kill: {self.state.kill_reason}",
                             self.state.emergency_reason and f"khẩn cấp: {self.state.emergency_reason}",
                             self.state.locked_for_day and f"khoá ngày ({self.state.day_lock_reason or 'lỗ'})",
                             total and total.locked and "khoá chiến lược (chạm trần sụt giảm)") if x]
        return (f"📟 Trạng thái {now:%H:%M:%S} ({self.mode})\n"
                f"Vị thế: {pos}\nLệnh chờ: {len(self.state.working_orders)}\n"
                f"Feed khoẻ: {self.state.feed_healthy} · broker ping: {seen}\n"
                f"Lượt hôm nay: {self.state.trades_today} · thua liên tiếp: {self.state.consecutive_losses}\n"
                f"Khoá: {', '.join(locks) or 'không'}{self._total_line()}")

    def pnl_text(self) -> str:
        pnl = self.risk.daily_pnl_points(self.state)
        pnl_txt = "—" if pnl is None else f"{pnl:+.1f} điểm ({pnl * self.multiplier:+,.0f} VNĐ)"
        return (f"💰 P&L hôm nay (sau phí, gồm chưa chốt): {pnl_txt}\n"
                f"Đã chốt {self.state.realized_points_today:+.1f} điểm, phí "
                f"{self.state.fees_points_today:.2f} điểm{self._total_line()}")

    # ------------------------------------------------------------------ cuối ngày ----

    def daily_report(self, reason: str) -> str:
        now = self.clock.now()
        trades = list(self.book.closed)
        m = compute_metrics(trades)
        lines = [f"📊 Báo cáo {now:%Y-%m-%d} ({self.mode}) — kết thúc: {reason}",
                 f"Lệnh: {m['n_trades']} (thắng {m['n_wins']} / thua {m['n_losses']}) · "
                 f"P&L sau phí: {m['total_pnl_vnd']:,.0f} VNĐ ({m['total_pnl_points']:+.1f} điểm) · "
                 f"phí {m['fees_vnd']:,.0f} VNĐ{self._total_line()}"]
        for t in trades:
            lines.append(f"  {t.entry_ts:%H:%M:%S} {t.side} {t.qty} @{t.entry_price:.1f} → "
                         f"{t.exit_price:.1f} {t.exit_ts:%H:%M:%S} ({t.exit_reason}) {t.pnl_vnd:+,.0f}")
        rej = self.execution.rejections
        lines.append(f"Risk từ chối: {len(rej)}" + (
            " — " + ", ".join(f"{k}: {n}" for k, n in Counter(r.code.value for r in rej).items())
            if rej else ""))
        for r in rej[-10:]:
            lines.append(f"  {r}")
        held = [f"{p.broker} {p.symbol} {p.qty:+d}" for p in self.state.positions.values() if p.qty]
        lines.append("Vị thế cuối: " + ("phẳng" if not held else "🚨 CÒN VỊ THẾ " + ", ".join(held)))
        if self.state.working_orders:
            lines.append(f"🚨 Còn {len(self.state.working_orders)} lệnh chờ")
        if self._alerts:
            lines.append(f"Cảnh báo trong ngày: {len(self._alerts)}")
            lines += [f"  {a}" for a in self._alerts[-10:]]
        return "\n".join(lines)

    async def _finish(self, now: datetime, reason: str) -> None:
        if self._reported:
            return
        self._reported = True
        text = self.daily_report(reason)
        if self.report_dir is not None:
            try:
                write_text_atomic(text, Path(self.report_dir) / f"daily_{now:%Y-%m-%d}.txt")
            except Exception:
                log.exception("runner: ghi báo cáo lỗi")
        self._save()
        await self._say(text)

    # ------------------------------------------------------------------ vòng lặp ----

    async def _on_loop_errors(self, errors: int) -> Optional[int]:
        """Lỗi lặp lại ⇒ kill + cố đóng vị thế bằng đường tối thiểu; quá gấp đôi ngưỡng ⇒ bỏ cuộc."""
        n = self.config.max_consecutive_errors
        if errors < n:
            return None
        self.risk.kill(self.state, f"lỗi vòng lặp lặp lại {errors} lần")
        try:
            await self.execution.handle_actions(self.risk.check(self.state))
            await self.execution.drain()
        except Exception:
            log.exception("runner: đóng vị thế khi lỗi vòng lặp cũng lỗi")
        now = self.clock.now()
        if self._flat():
            await self._finish(now, "dừng vì lỗi vòng lặp")
            return 1
        if errors >= 2 * n:
            await self._finish(now, "dừng vì lỗi vòng lặp — CHƯA đóng được vị thế")
            await self._say("🚨🚨 Runner dừng vì lỗi lặp lại, VỊ THẾ CÓ THỂ CÒN MỞ — XỬ LÝ TAY NGAY")
            return 1
        return None

    async def run(self) -> int:
        code = await self.startup()
        if code is not None:
            return code
        feed_task = asyncio.create_task(self.feed.run())
        self.start_background()
        if self.stall is not None:
            self.stall.reset()                                 # khởi động (chờ OTP…) không tính là treo
        errors = 0
        try:
            while True:
                if feed_task.done() and feed_task.exception() is not None:
                    await self._say(f"🚨 Feed dừng: {feed_task.exception()} — risk sẽ chặn mở vị thế")
                    feed_task = asyncio.create_task(asyncio.sleep(10 ** 9))
                try:
                    code = await self.step()
                    errors = 0
                except Exception as exc:
                    # lỗi lạ KHÔNG được làm chết tiến trình (stop do bot giữ sẽ mất) — golive #3
                    errors += 1
                    log.exception("runner: lỗi vòng lặp")
                    await self._say(f"🚨 Lỗi vòng lặp ({errors}/{self.config.max_consecutive_errors}): "
                                    f"{type(exc).__name__}: {exc}")
                    code = await self._on_loop_errors(errors)
                if code is not None:
                    return code
                await asyncio.sleep(self.config.tick_s)
        finally:
            await self.feed.stop()
            if not feed_task.done():
                feed_task.cancel()
            await asyncio.gather(feed_task, return_exceptions=True)
            await self.stop_background()
            for b in self.brokers.values():
                try:
                    await b.close()
                except Exception:
                    pass
            self._save()
            await self._say_queued()


# ----------------------------------------------------------------------- CLI ----

async def _run_with_telegram(runner: Runner, tg_io) -> int:
    """Tác vụ Telegram chạy SUỐT đời runner — kể cả lúc `startup()` chờ /otp (tác vụ nền của runner chỉ bắt đầu sau
    startup). Runner xong ⇒ huỷ: `run_sender` gửi nốt hàng đợi (báo cáo cuối ngày) trong hạn rồi mới thoát."""
    tasks = [asyncio.create_task(f()) for f in tg_io.tasks()]
    try:
        return await runner.run()
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def _today_bars_sources(settings) -> Callable[[date, str], list]:
    """Nguồn nến hôm nay cho khởi động giữa phiên: recorder trên máy này trước (nhanh, không tốn API), thiếu thì khớp
    lệnh lịch sử DNSE (cần DNSE_API_KEY/SECRET; tốn vài trăm request trong hạn mức 10.000/ngày)."""
    raw = settings.path("paths.data_dir") / "raw"

    def sources(day: date, sym: str) -> list:
        out = [("recorder", lambda: warmup.recorder_bars(raw, day, sym))]
        key, secret = os.environ.get("DNSE_API_KEY"), os.environ.get("DNSE_API_SECRET")
        if key and secret:
            def dnse():
                from core import contracts
                from scripts.download_history import HistoryClient, fetch_trades_day
                krx = contracts.krx_symbol(*contracts.contract_ym(sym))
                return warmup.trade_rows_to_bars(fetch_trades_day(HistoryClient(key, secret), krx, day), sym)
            out.append(("DNSE lịch sử", dnse))
        return out
    return sources


def main(argv=None) -> int:
    import importlib

    from brokers.base import LiveTradingNotAllowed, assert_live_trading_allowed
    from core.settings import MissingSetting, REPO_ROOT, load_settings
    from live.instance_lock import InstanceLock, MachineNotAllowed, check_allowed_machine

    ap = argparse.ArgumentParser(description="Bot VN30F — runner paper/live")
    ap.add_argument("--live", action="store_true", help="giao dịch thật (cần thêm TRADING_MODE=live)")
    ap.add_argument("--strategy", default="strategy.baseline_orb:OpeningRangeBreakout")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--krx", nargs="+", help="mã KRX đang niêm yết (đã kiểm tay)")
    g.add_argument("--assume-computed-contract", action="store_true")
    args = ap.parse_args(argv)
    try:
        from dotenv import load_dotenv
        load_dotenv(REPO_ROOT / ".env")
    except ImportError:
        pass

    mode = os.environ.get("TRADING_MODE", "paper").strip().lower()
    live = bool(args.live or mode == "live")
    if live:
        try:
            assert_live_trading_allowed(live_flag=args.live)
        except LiveTradingNotAllowed as exc:
            log.error("Từ chối: %s", exc)
            return 2

    settings = load_settings()
    from recorder.tick_recorder import assert_not_in_sync_folder
    try:
        # CLAUDE.md mục 3b: data/ state/ logs/ của bot KHÔNG nằm trong Dropbox/OneDrive (hai máy cùng ghi)
        for key in ("paths.data_dir", "paths.state_dir", "paths.log_dir"):
            assert_not_in_sync_folder(settings.path(key))
        setup_logging(settings.path("paths.log_dir"), prefix="bot")     # JSONL theo ngày, xoá bí mật
    except ValueError as exc:
        log.error("%s", exc)
        return 2
    from utils.win_console import guard_process      # QuickEdit / máy ngủ treo cả vòng an toàn (sự cố 01/12/2026)
    for line in guard_process():
        log.info(line)
    try:
        machine = check_allowed_machine(settings.get("live.allowed_machine"))
    except MachineNotAllowed as exc:
        log.error("%s", exc)
        return 2
    from core import contracts
    from monitoring import telegram

    from live.telegram_io import TelegramIO

    tg_token, tg_chat = telegram.credentials("trading")
    offset: dict = {"v": None}

    def send_now(text: str) -> None:
        if tg_token and tg_chat:
            telegram.notify(text, "trading", parse_mode="")

    def fetch_now() -> list[str]:
        updates = telegram.fetch_updates(offset["v"], "trading")
        cmds, nxt = telegram.parse_commands(updates, tg_chat)
        if nxt is not None:
            offset["v"] = nxt
        return cmds

    # Telegram chạy ở tác vụ nền: vòng giao dịch KHÔNG BAO GIỜ chờ mạng Telegram (sự cố 21/12/2026: getUpdates treo
    # 10 s trong step() ⇒ risk tưởng broker mất kết nối ⇒ đóng vị thế). notify() chỉ xếp hàng; lệnh đọc sẵn ở nền.
    tg_io = TelegramIO(send=send_now, fetch=fetch_now if (tg_token and tg_chat) else None, poll_s=3.0)
    notify = tg_io.notify
    fetch_commands = tg_io.fetch_commands

    try:
        mclock = MarketClock.from_settings(settings)
        risk = RiskManager.from_settings(settings, mclock)
        mod, _, cls = args.strategy.partition(":")
        try:
            strat_cls = getattr(importlib.import_module(mod), cls)
        except (ImportError, AttributeError, ValueError) as exc:
            log.error("--strategy %s không dùng được: %s (dạng module:Class, vd "
                      "strategy.morning_momentum:MorningMomentum)", args.strategy, exc)
            return 2
        strategy = strat_cls.from_settings(settings) if hasattr(strat_cls, "from_settings") else strat_cls()
    except MissingSetting as exc:
        log.error("%s — chạy `python -m core.settings`", exc)
        return 2
    except ValueError as exc:
        log.error("Cấu hình chiến lược %s sai: %s", args.strategy, exc)
        return 2

    async def lister():
        if args.krx:
            return [s.strip().upper() for s in args.krx]
        name = contracts.trading_contract(mclock.now().date(), mclock.calendar, mclock.roll_days_before_expiry)
        return [contracts.krx_symbol(*contracts.contract_ym(name))]

    pending_alerts: list[str] = []
    alert_sink: dict = {"fn": pending_alerts.append}     # đổi đích sang runner khi runner đã tạo

    def on_feed_alert(a) -> None:
        alert_sink["fn"](f"⚠️ Feed: {getattr(a, 'message', a)}")

    backup = None
    background: list = []
    preflight: list = []
    auth: list = []
    if live:
        from live.wiring import build_live
        try:
            # live: danh sách hợp đồng LUÔN lấy từ DNSE và đối chiếu (bỏ qua --krx/--assume-computed-contract)
            setup = build_live(settings, os.environ, live_flag=True, market_clock=mclock, contract_lister=None,
                               notify=notify, on_feed_alert=on_feed_alert)
        except (MissingSetting, LiveTradingNotAllowed, ValueError, OSError) as exc:
            log.error("Từ chối live: %s", exc)
            return 2
        if not (tg_token and tg_chat):
            log.error("Live cần Telegram (TELEGRAM_TRADING_BOT_TOKEN/_CHAT_ID): nhập OTP + /kill + cảnh báo")
            return 2
        broker, backup, feed, background = setup.primary, setup.backup, setup.feed, setup.background
        preflight, auth = setup.preflight, setup.auth
    else:
        key, secret = os.environ.get("DNSE_API_KEY"), os.environ.get("DNSE_API_SECRET")
        if not key or not secret:
            log.error("Thiếu DNSE_API_KEY / DNSE_API_SECRET trong .env (feed dữ liệu)")
            return 2
        try:
            broker = PaperBroker.from_settings(settings, mclock.clock, name=risk.limits.primary_broker,
                                               session=mclock)
        except MissingSetting as exc:
            log.error("%s — chạy `python -m core.settings`", exc)
            return 2
        from live.wiring import build_paper_feed
        try:
            feed, auth = build_paper_feed(settings, os.environ, market_clock=mclock, contract_lister=lister,
                                          on_feed_alert=on_feed_alert, notify=notify)
        except MissingSetting as exc:
            log.error("Feed tổng hợp paper: %s", exc)
            return 2
        if auth and not (tg_token and tg_chat):
            log.error("paper.composite_feed cần Telegram để nhập /otp ssi <mã> cho feed SSI")
            return 2

    history_loader = None
    n_hist = history_days(strategy)
    if n_hist:
        dirs = settings.get("live.history_bar_dirs")
        if not dirs:
            log.error("Chiến lược cần lịch sử %d phiên nhưng live.history_bar_dirs còn trống", n_hist)
            return 2
        from core.continuous import check_gap_minutes
        from core.settings import REPO_ROOT as _ROOT
        from live.history import load_live_history
        try:
            gap_minutes = check_gap_minutes(settings.require("contract.roll_gap_median_minutes"))
        except (MissingSetting, ValueError) as exc:
            log.error("Chiến lược cần lịch sử: %s", exc)
            return 2
        hist_dirs = [Path(p) if Path(p).is_absolute() else _ROOT / p for p in dirs]
        for p in hist_dirs:
            try:
                assert_not_in_sync_folder(p)
            except ValueError as exc:
                log.error("%s", exc)
                return 2

        def history_loader(today, _dirs=hist_dirs, _n=n_hist, _g=gap_minutes):
            return load_live_history(_dirs, today, _n, mclock.calendar, mclock.trading_contract, gap_minutes=_g)

    lock = InstanceLock(settings.path("paths.state_dir") / "bot.lock", mode=mode,
                        stale_after_s=float(settings.get("live.lock_stale_after_seconds", 120)))
    try:
        lock.acquire()
    except LockHeld as exc:
        log.error("Đã có phiên khác: %s", exc)
        return 3
    try:
        state_dir = settings.path("paths.state_dir")
        runner = Runner(settings=settings, strategy=strategy,
                        strategy_file=StrategyFile(state_dir, args.strategy, "live" if live else "paper"), feed=feed, broker=broker,
                        backup_broker=backup, market_clock=mclock, risk=risk, state=AccountState(), lock=lock,
                        notify=notify, fetch_commands=fetch_commands,
                        state_path=state_dir / "daily_state.json",
                        report_dir=settings.path("paths.data_dir") / "reports",
                        config=RunnerConfig(heartbeat_s=float(settings.get("monitoring.heartbeat_seconds", 30)),
                                            otp_wait_s=float(settings.get("live.otp_wait_seconds", 600))),
                        mode=f"{'live' if live else mode}@{machine}", background=background, preflight=preflight,
                        auth=auth, history_loader=history_loader,
                        stall=(StallDetector(float(settings.get("monitoring.stall_alert_seconds")))
                               if settings.get("monitoring.stall_alert_seconds") else None),
                        today_bars_loader=_today_bars_sources(settings))
        for text in pending_alerts:
            runner.queue_alert(text)
        alert_sink["fn"] = runner.queue_alert
        try:
            return asyncio.run(_run_with_telegram(runner, tg_io))
        except Exception as exc:
            # chạy bằng pythonw (Task Scheduler) thì traceback không hiện ở đâu ⇒ ghi log + cố báo Telegram (02/12/2026)
            log.exception("runner: dừng vì lỗi không xử lý")
            try:
                send_now(f"🚨 Runner {mode}@{machine} dừng vì lỗi: {type(exc).__name__}: {exc} — xem "
                         "logs/bot_<ngày>.jsonl")         # vòng sự kiện đã đóng ⇒ gửi thẳng, không qua hàng đợi
            except Exception:
                pass
            return 1
    finally:
        lock.release()


if __name__ == "__main__":
    raise SystemExit(main())
