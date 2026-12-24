"""Test cho live/runner.py (PROMPTS P5.1) — viết TRƯỚC khi implement.

Runner chạy bằng `step()` (một vòng) để test tất định với đồng hồ giả; `run()` = startup + lặp step.
"""
import asyncio
from datetime import date, datetime, time, timedelta

import pytest

from brokers.paper import PaperBroker, PaperConfig
from core.clock import FakeClock, MarketClock, SessionSchedule
from core.models import AccountState, Order, OrderType, Side, Signal, SignalAction, Tick
from feeds.base import DataFeed
from live.instance_lock import LockHeld
from live.runner import Runner, RunnerConfig
from live.strategy_file import StrategyFile
from risk.risk_manager import RejectCode, RiskManager
from tests.test_risk_manager import make_settings

SYM = "VN30F2611"
T0 = datetime(2026, 11, 9, 10, 0, 0)
SPEC = "tests.test_runner:Plan"


def switched_on(state_dir, spec=SPEC, mode="paper"):
    """File tổng lãi của chiến lược sau khi người dùng đã gõ lệnh bật. Bật rồi thì giữ nguyên số, như khi bot khởi động lại."""
    f = StrategyFile(state_dir, spec, mode)
    if not f.path.exists():
        f.switch_on(T0, None)
    return f


class FakeFeed(DataFeed):
    name = "fake"

    def __init__(self):
        super().__init__()
        self.stopped = False

    def emit(self, tick):
        for h in self._handlers:
            h(tick)

    async def run(self):
        while not self.stopped:
            await asyncio.sleep(0.001)

    async def stop(self):
        self.stopped = True

    def is_stale(self, now=None):
        return False

    def stats(self):
        return {}


class Plan:
    """Strategy kịch bản theo giờ mở bar."""

    def __init__(self, plan):
        self.plan = plan

    def on_bar(self, bar, ctx):
        p = self.plan.get(bar.start.strftime("%H:%M"))
        if not p or ctx.position_qty != 0:
            return []
        return [Signal(SignalAction.ENTER_LONG, bar.start + timedelta(minutes=1), bar.symbol,
                       stop_loss=p[0], take_profit=p[1] if len(p) > 1 else None, reason="plan")]


class FakeLock:
    def __init__(self):
        self.beats = 0
        self.lost = False

    def heartbeat(self):
        if self.lost:
            raise LockHeld("bị chiếm")
        self.beats += 1

    def mine(self):
        return not self.lost


class Rig:
    def __init__(self, session_cfg, cal, tmp_path, start=T0, plan=None, commands=None, strategy_file=None, **risk_over):
        self.clock = FakeClock(start)
        self.mclock = MarketClock(SessionSchedule.from_mapping(session_cfg), cal, self.clock)
        self.settings = make_settings(session_cfg, **risk_over)
        self.risk = RiskManager.from_settings(self.settings, self.mclock, kill_file=tmp_path / "KILL")
        self.kill_file = tmp_path / "KILL"
        self.state = AccountState()
        cfg = PaperConfig(tick_size=0.1, slippage_ticks=0, fee_vnd_per_contract=10_000, latency_ms=0)
        self.broker = PaperBroker(cfg, self.clock, name="dnse", session=self.mclock)
        self.feed = FakeFeed()
        self.notes: list[str] = []
        self.lock = FakeLock()
        self.cmd_queue = list(commands or [])

        async def fetch_commands():
            out, self.cmd_queue = self.cmd_queue, []
            return out

        self.runner = Runner(settings=self.settings, strategy=Plan(plan or {}),
                             strategy_file=strategy_file or switched_on(tmp_path), feed=self.feed,
                             broker=self.broker, market_clock=self.mclock, risk=self.risk,
                             state=self.state, lock=self.lock, notify=self.notes.append,
                             fetch_commands=fetch_commands, state_path=tmp_path / "state.json",
                             report_dir=tmp_path / "reports",
                             config=RunnerConfig(heartbeat_s=30, command_poll_s=0, kill_flat_timeout_s=60))

    def run(self, coro):
        return asyncio.run(coro)

    def start(self):
        return self.run(self.runner.startup())

    def step(self):
        return self.run(self.runner.step())

    def whole_run(self):
        """Mã thoát của cả vòng đời: khởi động, chạy vòng lặp, rồi phiên hết ngay."""
        start = self.runner.startup

        async def startup():
            code = await start()
            self.at(datetime.combine(self.clock.now().date(), time(14, 45)))
            return code
        self.runner.startup = startup
        return self.run(self.runner.run())

    def at(self, ts):
        self.clock.set(ts)

    def trade(self, px=1350.0, bid=None, ask=None, qty=1):
        self.feed.emit(Tick(SYM, self.clock.now(), last=px, last_qty=qty,
                            bid=px - 0.1 if bid is None else bid, ask=px + 0.1 if ask is None else ask))

    def open_position(self):
        """Theo kịch bản: bar 10:00 đóng ⇒ vào Long, khớp ở tick kế tiếp."""
        self.at(T0 + timedelta(seconds=5))
        self.trade(1350.0)
        self.step()
        self.at(T0 + timedelta(seconds=60, milliseconds=600))
        self.step()                                          # bar 10:00 đóng ⇒ tín hiệu ⇒ lệnh
        self.at(T0 + timedelta(seconds=62))
        self.trade(1350.4)
        self.step()                                          # khớp ⇒ đặt stop
        assert self.state.net_qty(SYM) == 1


@pytest.fixture
def rig(session_cfg, cal, tmp_path):
    return Rig(session_cfg, cal, tmp_path, plan={"10:00": (1340.0,)})


# ------------------------------------------------------------------ khởi động ----

def test_not_trading_day_skips(session_cfg, cal, tmp_path):
    r = Rig(session_cfg, cal, tmp_path, start=datetime(2026, 11, 7, 10, 0))     # thứ Bảy
    assert r.start() == 0


def test_startup_reconciles_broker_positions(session_cfg, cal, tmp_path):
    r = Rig(session_cfg, cal, tmp_path)
    o = Order("PRE1", SYM, Side.BUY, 1, OrderType.MARKET, T0, broker="dnse")
    r.run(r.broker.place(o))                                 # vị thế có sẵn trên broker (vd sau crash)
    r.at(T0 + timedelta(seconds=1))
    r.broker.on_tick(Tick(SYM, r.clock.now(), last=1350, bid=1349.9, ask=1350.1))
    r.state.positions.clear()                                # tiến trình mới: state trống, broker có vị thế
    r.state.working_orders.clear()
    assert r.start() is None
    assert r.state.net_qty(SYM) == 1
    assert any("vị thế" in n for n in r.notes)


# ------------------------------------------------------------------ đường ống ----

def test_tick_to_bar_to_order_to_fill_to_stop(rig):
    assert rig.start() is None
    rig.open_position()
    stops = [o for o in rig.state.working_orders.values() if o.tag == "stop"]
    assert len(stops) == 1 and stops[0].price == 1340.0
    assert rig.state.broker_last_seen["dnse"] == rig.clock.now()


def test_unhealthy_feed_blocks_entries(rig):
    rig.feed.healthy = False
    rig.start()
    rig.at(T0 + timedelta(seconds=5))
    rig.trade()
    rig.step()
    rig.at(T0 + timedelta(seconds=61))
    rig.step()
    assert rig.state.feed_healthy is False
    assert [r.code for r in rig.runner.execution.rejections] == [RejectCode.FEED_UNHEALTHY]


def test_failed_ping_does_not_refresh_last_seen(rig):
    rig.start()
    rig.step()
    seen = rig.state.broker_last_seen["dnse"]

    async def down():
        return False
    rig.broker.ping = down
    rig.at(T0 + timedelta(seconds=5))
    rig.step()
    assert rig.state.broker_last_seen["dnse"] == seen


# ------------------------------------------------------------------ kill-switch ----

def test_kill_file_flattens_then_exits(rig):
    rig.start()
    rig.open_position()
    rig.kill_file.write_text("")
    rig.at(T0 + timedelta(seconds=63))
    assert rig.step() is None                                # lệnh đóng đã gửi, chờ khớp
    rig.at(T0 + timedelta(seconds=64))
    rig.trade(1351.0)
    assert rig.step() == 0
    assert rig.state.net_qty(SYM) == 0
    assert any("Báo cáo" in n for n in rig.notes)


def test_telegram_kill(session_cfg, cal, tmp_path):
    r = Rig(session_cfg, cal, tmp_path, plan={"10:00": (1340.0,)})
    r.start()
    r.open_position()
    r.cmd_queue = ["kill"]
    r.at(T0 + timedelta(seconds=63))
    r.step()
    assert r.state.kill_reason and "telegram" in r.state.kill_reason
    r.at(T0 + timedelta(seconds=64))
    r.trade(1351.0)
    assert r.step() == 0


def test_kill_not_flat_after_timeout_exits_with_error(rig):
    rig.start()
    rig.open_position()
    rig.kill_file.write_text("")
    rig.at(T0 + timedelta(seconds=63))
    rig.step()
    rig.at(T0 + timedelta(seconds=63 + 61))                  # không tick nào ⇒ lệnh đóng không khớp
    assert rig.step() == 1
    assert any("CÒN VỊ THẾ" in n for n in rig.notes)


def test_status_and_pnl_commands(rig):
    rig.start()
    rig.open_position()
    rig.cmd_queue = ["status", "pnl", "help", "lạ"]
    rig.at(T0 + timedelta(seconds=63))
    rig.step()
    text = "\n".join(rig.notes)
    assert "Trạng thái" in text and "VN30F2611 +1" in text
    assert "P&L" in text and "/kill" in text


@pytest.mark.parametrize("again", [time(14, 45), time(20)])
def test_starting_after_the_close_leaves_the_day_alone(session_cfg, cal, tmp_path, again):
    """Bot chạy trọn ngày, tối người dùng cho nó chạy lại: nó từng báo "đã lỡ" chính lệnh đã vào buổi sáng, rồi ghi "0 lệnh" đè lên báo cáo của cả ngày."""
    plan = {"10:00": (1340.0, 1351.0)}
    r = Rig(session_cfg, cal, tmp_path, plan=plan)
    r.start(), r.open_position()
    r.at(T0 + timedelta(seconds=80)), r.trade(1352.0), r.step()
    r.at(datetime(2026, 11, 9, 14, 45))
    assert r.step() == 0
    report = tmp_path / "reports" / "daily_2026-11-09.txt"
    was = report.read_bytes()
    e = Rig(session_cfg, cal, tmp_path, start=datetime.combine(T0.date(), again), plan=plan)
    e.runner.today_bars_loader = lambda day, sym: [("recorder", lambda: _bars(time(9), 150))]
    assert e.start() == 0 and report.read_bytes() == was
    assert "đã hết giờ giao dịch" in e.notes[-1] and not [n for n in e.notes if "đã lỡ" in n or "📊" in n or "🤖" in n]


def test_a_position_left_over_after_the_close_is_still_told(session_cfg, cal, tmp_path):
    r = Rig(session_cfg, cal, tmp_path)
    r.run(r.broker.place(Order("PRE1", SYM, Side.BUY, 1, OrderType.MARKET, T0, broker="dnse")))
    r.at(T0 + timedelta(seconds=1))
    r.broker.on_tick(Tick(SYM, r.clock.now(), last=1350, bid=1349.9, ask=1350.1))
    r.state.positions.clear(), r.state.working_orders.clear()
    r.at(datetime(2026, 11, 9, 14, 50))
    assert r.start() is None and r.step() == 1 and "CÒN VỊ THẾ" in r.notes[-1]


# ------------------------------------------------------------------ khoá phiên ----

def test_lock_lost_halts_immediately(rig):
    rig.start()
    rig.open_position()
    rig.lock.lost = True
    rig.at(T0 + timedelta(seconds=95))                       # quá heartbeat_s ⇒ heartbeat
    placed_before = len(rig.runner.execution.orders)
    assert rig.step() == 3 and rig.runner.execution.halted
    assert any("khoá" in n.lower() for n in rig.notes)
    assert len(rig.runner.execution.orders) == placed_before  # không gửi thêm lệnh nào
    rig.lock.lost = False                                    # kể cả khi khoá "có vẻ" ổn trở lại
    rig.kill_file.write_text("")                             # và có lý do để gửi lệnh đóng
    rig.at(T0 + timedelta(seconds=200))
    rig.trade(1351.0)
    assert rig.step() == 3
    assert len(rig.runner.execution.orders) == placed_before


def test_the_lock_is_refreshed_once_per_heartbeat(rig):
    rig.start()
    for s in range(1, 65):
        rig.at(T0 + timedelta(seconds=s))
        rig.step()
    assert rig.lock.beats == 2                               # giây 30 và 60


def test_waking_up_in_the_middle_of_a_step_does_not_finish_that_step(rig):
    """Treo đúng lúc đang chờ mạng, bản khác lên thay và đã đóng lệnh. Tỉnh dậy mà xử lý nốt các tick đang chờ thì stop cũ bắn thêm một lệnh vào cùng tài khoản."""
    rig.start()
    rig.open_position()
    ping = rig.broker.ping

    async def frozen():
        rig.at(rig.clock.now() + timedelta(seconds=150))
        rig.lock.lost = True
        return await ping()
    rig.broker.ping = frozen
    rig.trade(1330.0)                                        # thủng stop 1340
    assert rig.step() == 3
    assert rig.state.net_qty(SYM) == 1 and rig.run(rig.broker.positions())[SYM].qty == 1      # chưa một lệnh nào khớp thêm
    assert any("Mất khoá" in n for n in rig.notes)


@pytest.mark.parametrize("where", ["_save", "on_tick", "fetch_commands", "maintain"])
def test_waking_up_later_in_the_step_sends_no_order_either(rig, where):
    """Treo ở nửa sau của vòng: tỉnh dậy, luật mất dữ liệu thấy đang giữ lệnh mà lâu không có giá nên đòi đóng ngay, trong khi bản khác đã lên thay."""
    rig.start()
    rig.open_position()
    owner = {"on_tick": rig.broker, "maintain": rig.runner.execution}.get(where, rig.runner)
    real = getattr(owner, where)

    def frozen(*args):
        if not rig.lock.lost:
            rig.at(rig.clock.now() + timedelta(seconds=150))
            rig.lock.lost = True
        return real(*args)
    setattr(owner, where, frozen)
    rig.at(T0 + timedelta(seconds=95))                       # đúng vòng phải báo nhịp và ghi file
    rig.trade(1350.0)
    sent = len(rig.runner.execution.orders)
    assert rig.step() == 3 and rig.lock.lost and len(rig.runner.execution.orders) == sent


def test_a_slow_network_alone_does_not_skip_the_step(rig):
    """Khoá vẫn là của mình thì vòng đó phải làm nốt: mạng chậm là lúc cần quy trình khẩn cấp nhất."""
    rig.start()
    rig.open_position()
    ping = rig.broker.ping

    async def slow():
        rig.at(rig.clock.now() + timedelta(seconds=35))
        return await ping()
    rig.broker.ping = slow
    rig.trade(1330.0)
    assert rig.step() is None and rig.state.last_prices[SYM] == 1330.0


def test_heartbeat_saves_state_and_restart_restores(session_cfg, cal, tmp_path):
    r = Rig(session_cfg, cal, tmp_path, plan={"10:00": (1340.0,)})
    r.start()
    r.open_position()
    r.at(T0 + timedelta(seconds=95))
    r.step()
    assert r.lock.beats >= 1 and (tmp_path / "state.json").exists()
    r2 = Rig(session_cfg, cal, tmp_path, start=T0 + timedelta(seconds=100))
    r2.start()
    assert r2.state.trades_today == 1


# ------------------------------------------------------------------ cuối ngày ----

def test_end_of_day_flat_reports_and_exits(rig, tmp_path):
    rig.start()
    rig.at(datetime(2026, 11, 9, 14, 45))
    assert rig.step() == 0
    report = (tmp_path / "reports" / "daily_2026-11-09.txt").read_text(encoding="utf-8")
    assert "P&L sau phí" in report and "Risk từ chối" in report
    assert any("Báo cáo" in n for n in rig.notes)


def test_end_of_day_with_position_exits_error(rig):
    rig.start()
    rig.open_position()
    rig.at(datetime(2026, 11, 9, 14, 45))
    assert rig.step() == 1
    assert any("CÒN VỊ THẾ" in n for n in rig.notes)


def test_report_lists_trades_after_fees(session_cfg, cal, tmp_path):
    r = Rig(session_cfg, cal, tmp_path, plan={"10:00": (1340.0, 1351.0)})
    r.start()
    r.open_position()                                        # mua 1350.5 (ask)
    r.at(T0 + timedelta(seconds=80))
    r.trade(1352.0)                                          # bid 1351.9 > TP 1351 ⇒ chốt lời 1351
    r.step()
    assert r.state.net_qty(SYM) == 0
    r.at(datetime(2026, 11, 9, 14, 45))
    assert r.step() == 0
    rep = (tmp_path / "reports" / "daily_2026-11-09.txt").read_text(encoding="utf-8")
    assert "take_profit" in rep and "30,000" in rep         # (1351 − 1350.5) × 100.000 − 2 × 10.000


def test_run_loop_end_to_end(session_cfg, cal, tmp_path):
    r = Rig(session_cfg, cal, tmp_path)
    r.runner.config = RunnerConfig(tick_s=0.001, heartbeat_s=30, command_poll_s=0)
    assert r.whole_run() == 0
    assert r.feed.stopped


# ------------------------------------------------------------------ main() ----

def test_main_refuses_live_without_adapter(monkeypatch):
    from live.runner import main
    monkeypatch.setenv("TRADING_MODE", "live")
    assert main(["--live", "--assume-computed-contract"]) == 2


def test_main_refuses_live_flag_in_paper_mode(monkeypatch):
    from live.runner import main
    monkeypatch.setenv("TRADING_MODE", "paper")
    assert main(["--live", "--assume-computed-contract"]) == 2


def test_main_paper_refuses_without_allowed_machine(monkeypatch):
    from live.runner import main
    monkeypatch.setenv("TRADING_MODE", "paper")
    assert main(["--assume-computed-contract"]) == 2        # máy chạy test ≠ live.allowed_machine


def test_feed_silence_with_position_flattens(rig):
    """golive #9: đang Long mà feed im > 30s trong phiên liên tục ⇒ đóng bằng MTL."""
    rig.start()
    rig.open_position()                                      # tick cuối 10:01:02
    rig.at(T0 + timedelta(seconds=62 + 30))
    rig.step()
    assert not [o for o in rig.state.working_orders.values() if o.tag == "flatten"]
    rig.at(T0 + timedelta(seconds=62 + 31))
    rig.step()
    assert [o.tag for o in rig.state.working_orders.values()] == ["flatten"]
    rig.at(T0 + timedelta(seconds=62 + 40))
    rig.trade(1349.0)                                        # dữ liệu trở lại ⇒ lệnh đóng khớp
    rig.step()
    assert rig.state.net_qty(SYM) == 0


# ------------------------------------------------------------------ /otp + on_tick bất đồng bộ ----

def test_otp_command_goes_to_broker_and_code_is_never_echoed(session_cfg, cal, tmp_path, caplog):
    import logging
    caplog.set_level(logging.DEBUG)
    r = Rig(session_cfg, cal, tmp_path, commands=["otp 834521"])
    got = []

    async def submit_otp(code):
        got.append(code)
        return False
    r.broker.submit_otp = submit_otp
    r.start()
    r.step()
    assert got == ["834521"]
    assert any("OTP không được chấp nhận" in n for n in r.notes)
    assert not any("834521" in n for n in r.notes) and "834521" not in caplog.text


def test_otp_command_without_supporting_broker(session_cfg, cal, tmp_path):
    r = Rig(session_cfg, cal, tmp_path, commands=["otp 834521", "otp"])
    r.start()
    r.step()
    assert any("Không broker nào cần OTP" in n for n in r.notes)
    assert not any("834521" in n for n in r.notes)


def test_async_on_tick_of_real_broker_is_awaited(session_cfg, cal, tmp_path):
    """Adapter DNSE giữ stop ở bot ⇒ runner phải chuyển tick cho MỌI broker có on_tick (kể cả async)."""
    r = Rig(session_cfg, cal, tmp_path)
    seen = []
    orig = r.broker.on_tick

    async def on_tick(t):
        seen.append(t.last)
        orig(t)
    r.broker.on_tick = on_tick
    r.start()
    r.at(T0 + timedelta(seconds=5))
    r.trade(1350.0)
    r.step()
    assert seen == [1350.0]


class _OtpBroker:
    def __init__(self, name, awaiting):
        self.name, self.awaiting_otp, self.got = name, awaiting, []

    async def submit_otp(self, code):
        self.got.append(code)
        return True


def _two_otp_brokers(session_cfg, cal, tmp_path, dnse_wait, ssi_wait):
    r = Rig(session_cfg, cal, tmp_path)
    d, s = _OtpBroker("dnse", dnse_wait), _OtpBroker("ssi", ssi_wait)
    r.runner.brokers = {"dnse": d, "ssi": s}
    return r, d, s


def test_otp_routed_by_broker_name(session_cfg, cal, tmp_path):
    r, d, s = _two_otp_brokers(session_cfg, cal, tmp_path, True, True)
    r.run(r.runner._otp("ssi 445566"))
    assert s.got == ["445566"] and d.got == []


def test_otp_without_name_goes_to_the_only_waiting_broker(session_cfg, cal, tmp_path):
    r, d, s = _two_otp_brokers(session_cfg, cal, tmp_path, False, True)
    r.run(r.runner._otp("445566"))
    assert s.got == ["445566"] and d.got == []


def test_otp_without_name_ambiguous_is_refused(session_cfg, cal, tmp_path):
    """Hai broker cùng chờ ⇒ mỗi bên một mã: không đoán, hỏi lại."""
    r, d, s = _two_otp_brokers(session_cfg, cal, tmp_path, True, True)
    r.run(r.runner._otp("445566"))
    assert d.got == [] and s.got == []
    assert any("Ghi rõ broker" in n for n in r.notes) and not any("445566" in n for n in r.notes)
    r2, d2, s2 = _two_otp_brokers(session_cfg, cal, tmp_path, False, False)
    r2.run(r2.runner._otp("445566"))
    assert d2.got == [] and s2.got == []


def test_kill_at_lunch_waits_for_pm_open_instead_of_timing_out(rig):
    """/kill lúc nghỉ trưa: không đóng được tới 13:00. Thoát sau 60s (kill_flat_timeout) ⇒ mất stop do BOT GIỮ
    (DNSE không có lệnh stop) ⇒ vị thế trần. Bộ đếm chỉ chạy trong phiên liên tục; báo Telegram giờ sẽ đóng."""
    rig.start()
    rig.open_position()
    lunch = datetime(2026, 11, 9, 11, 45)
    rig.at(lunch)
    rig.kill_file.write_text("")
    for m in (0, 5, 30, 74):
        rig.at(lunch + timedelta(minutes=m))
        assert rig.step() is None                                    # không thoát giữa trưa
    assert rig.state.net_qty(SYM) == 1
    assert [o for o in rig.state.working_orders.values() if o.tag == "stop"]
    assert any("13:00" in n for n in rig.notes)
    rig.at(datetime(2026, 11, 9, 13, 0, 1))
    assert rig.step() is None                                        # vào phiên chiều: gửi MTL đóng
    rig.at(datetime(2026, 11, 9, 13, 0, 2))
    rig.trade(1351.0)
    assert rig.step() == 0 and rig.state.net_qty(SYM) == 0


# ------------------------------------------------------------------ tiến trình bị treo ----

class _Clocks:
    def __init__(self):
        self.mono, self.wall = 0.0, 0.0


def _detector(c):
    from monitoring.stall import StallDetector
    return StallDetector(30.0, expected_s=1.0, mono=lambda: c.mono, wall=lambda: c.wall)


def test_stall_with_position_alerts_and_flattens_even_with_buffered_tick(rig):
    """Sự cố 01/12/2026: tiến trình đứng yên 70 phút; khi chạy lại tick cũ trong bộ đệm làm dữ liệu trông như tươi."""
    rig.start()
    c = _Clocks()
    rig.runner.stall = _detector(c)
    rig.open_position()                                      # 10:01:02, Long 1
    c.mono = c.wall = 4203.0                                 # đứng yên
    rig.at(T0 + timedelta(seconds=62 + 4203))
    rig.trade(1350.2)                                        # tick đọng ⇒ market_data_at = bây giờ
    rig.step()
    assert any(n.startswith("🚨 Bot bị TREO 70 phút") for n in rig.notes)
    assert [o.tag for o in rig.state.working_orders.values()] == ["flatten"]


def test_stall_without_position_only_alerts(rig):
    rig.start()
    c = _Clocks()
    rig.runner.stall = _detector(c)
    rig.at(T0 + timedelta(seconds=5))
    rig.step()
    c.mono = c.wall = 600.0
    rig.at(T0 + timedelta(seconds=605))
    rig.step()
    assert any("bị TREO 10 phút" in n for n in rig.notes)
    assert not rig.state.working_orders and rig.state.stall_window is None


def test_run_resets_stall_detector_after_startup(rig):
    class Det:
        resets = 0

        def reset(self):
            Det.resets += 1

        def tick(self):
            return None
    rig.runner.stall = Det()

    async def stop_now():
        return 0
    rig.runner.step = stop_now
    assert rig.run(rig.runner.run()) == 0 and Det.resets == 1


# ------------------------------------------------------- file trạng thái hỏng (sự cố 02/12/2026) ----

def test_corrupt_daily_state_alerts_and_exits_2_without_trading(rig, tmp_path):
    (tmp_path / "state.json").write_bytes(b"\x00" * 257)              # reset cứng: nội dung toàn byte 0
    assert rig.start() == 2
    assert any(n.startswith("🚨") and "state.json" in n and "KHÔNG giao dịch" in n for n in rig.notes)
    assert not rig.state.positions and not rig.state.working_orders


# ------------------------------------- nạp lại nến hôm nay khi khởi động giữa phiên (sự cố 02/12/2026) ----

class RecPlan(Plan):
    def __init__(self, plan):
        super().__init__(plan)
        self.seen = []

    def on_bar(self, bar, ctx):
        self.seen.append(bar.start)
        return super().on_bar(bar, ctx)


def _bars(start, n, sym=SYM, day=T0.date(), px=1350.0):
    from core.models import Bar
    t0 = datetime.combine(day, start)
    return [Bar(sym, t0 + timedelta(minutes=i), px, px + 0.5, px - 0.5, px, 5) for i in range(n)]


def test_midday_start_replays_today_bars_without_placing_orders(session_cfg, cal, tmp_path):
    from datetime import time as dtime
    r = Rig(session_cfg, cal, tmp_path, start=T0 + timedelta(minutes=6, seconds=10))    # 10:06:10
    strat = RecPlan({"09:30": (1340.0,)})
    r.runner.strategy = strat
    r.runner.today_bars_loader = lambda day, sym: [("recorder", lambda: _bars(dtime(9, 0), 66))]
    sent = []
    real_on_signal = r.runner.execution.on_signal

    async def spy(sig):
        sent.append(sig)
        await real_on_signal(sig)
    r.runner.execution.on_signal = spy
    assert r.start() is None
    assert sent == []                                                         # KHÔNG tín hiệu quá khứ nào tới execution
    assert len(strat.seen) == 66 and strat.seen[-1].time() == dtime(10, 5)
    assert not r.state.working_orders and r.state.net_qty(SYM) == 0           # tín hiệu 09:30 KHÔNG đặt lệnh
    assert any("Nạp lại 66 nến" in n for n in r.notes)
    assert any(n.startswith("⚠️") and "09:30" in n and "không vào bù" in n for n in r.notes)
    # tick trễ của phút đã nạp (10:05) ⇒ bỏ, không sinh nến 10:05 trùng; nến live đầu tiên là 10:06
    r.feed.emit(Tick(SYM, T0 + timedelta(minutes=5, seconds=50), last=1350.1, last_qty=1, bid=1350.0, ask=1350.2))
    r.trade(1350.0)
    r.at(T0 + timedelta(minutes=7, seconds=1))
    r.step()
    assert strat.seen[66:] == [T0 + timedelta(minutes=6)]


def test_midday_start_warns_about_gaps_and_loader_failure(session_cfg, cal, tmp_path):
    from datetime import time as dtime
    r = Rig(session_cfg, cal, tmp_path, start=T0 + timedelta(minutes=6, seconds=10))

    def boom():
        raise OSError("api down")
    r.runner.today_bars_loader = lambda day, sym: [("recorder", lambda: _bars(dtime(9, 0), 20)), ("dnse", boom)]
    assert r.start() is None                                                  # vẫn chạy tiếp
    assert any("thiếu" in n and "09:20" in n for n in r.notes)
    assert any("dnse: OSError: api down" in n for n in r.notes)


def test_start_before_open_does_not_load(session_cfg, cal, tmp_path):
    called = []
    r = Rig(session_cfg, cal, tmp_path, start=datetime(2026, 11, 9, 8, 40))
    r.runner.today_bars_loader = lambda day, sym: called.append(1) or []
    assert r.start() is None and called == []


# ------------------------------------------------------------------ sự cố 21/12/2026 ----
# 13:01:29 getUpdates treo 10 s giữa ping broker và risk.check ⇒ risk tưởng broker mất kết nối (10,0 s > 10 s) ⇒ hedge
# khẩn cấp huỷ stop ⇒ vị thế đóng sau 42 s, và KHÔNG có tin Telegram nào nói lý do.

def _slow_commands(r, seconds):
    async def slow():
        r.clock.set(r.clock.now() + timedelta(seconds=seconds))     # một await chậm bên trong vòng
        return []
    r.runner.fetch_commands = slow


def test_slow_await_in_step_does_not_fake_broker_down(rig):
    rig.start()
    rig.open_position()
    _slow_commands(rig, 11)
    rig.at(T0 + timedelta(seconds=63))
    rig.trade(1350.5)
    rig.step()
    kinds = [e.kind for e in rig.runner.execution.events]
    assert "broker_down" not in kinds and not any("EMERGENCY" in e.message for e in rig.runner.execution.events)
    assert rig.state.net_qty(SYM) == 1
    assert [o.tag for o in rig.state.working_orders.values()] == ["stop"]       # stop vẫn còn


def test_slow_step_with_broker_really_down_still_triggers_emergency(rig):
    rig.start()
    rig.open_position()
    _slow_commands(rig, 11)

    async def down():
        return False
    rig.at(T0 + timedelta(seconds=63))
    rig.trade(1350.5)
    rig.broker.ping = down
    rig.step()
    assert any("EMERGENCY_HEDGE" in e.message for e in rig.runner.execution.events)


def test_forced_flatten_is_alerted_once_with_reason(rig):
    rig.start()
    rig.open_position()                                      # tick cuối 10:01:02
    for s in (93, 94, 95):                                   # feed im > 30 s, nhiều vòng liên tiếp
        rig.at(T0 + timedelta(seconds=s))
        rig.step()
    alerts = [n for n in rig.notes if n.startswith("🚨") and "Mất dữ liệu thị trường" in n]
    assert len(alerts) == 1 and "FLATTEN_ALL" in alerts[0]
    assert "Mất dữ liệu thị trường" in rig.runner.daily_report("test")


def test_broker_down_emergency_is_alerted(rig):
    rig.start()
    rig.open_position()

    async def down():
        return False
    rig.broker.ping = down
    for s in (75, 76):                                       # > 10 s từ lần ping tốt cuối (10:01:02)
        rig.at(T0 + timedelta(seconds=s))
        rig.trade(1350.5)
        rig.step()
    text = "\n".join(n for n in rig.notes if n.startswith("🚨"))
    assert text.count("EMERGENCY_HEDGE") == 1 and "mất kết nối" in text
