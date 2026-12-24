"""Bot tự tắt chiến lược (CLAUDE.md mục 5): trần sụt giảm nhiều ngày, và code của chiến lược báo lỗi khi đang giữ lệnh.

Luật nằm ở risk_manager (tests/test_risk_manager.py), file tổng ở live/strategy_file.py. Ở đây kiểm phần nối: bot đọc file lúc khởi động, ghi sau mỗi lần
khớp, khoá, báo Telegram, và sống qua lần chết giữa chừng.
"""
import asyncio
import json
from datetime import datetime, time, timedelta

import pytest

from core.models import AccountState, Order, OrderType, Position, Side, Signal, SignalAction, StrategyTotal, Tick
from live.runner import Runner
from live.strategy_file import Held, StrategyFile
from risk.risk_manager import RejectCode
from tests.test_runner import SPEC, SYM, T0, Rig, _bars, switched_on

CLOSE = datetime(2026, 11, 9, 14, 45)


@pytest.fixture
def make(session_cfg, cal, tmp_path):
    def _make(start=T0, plan=None, **kw):
        return Rig(session_cfg, cal, tmp_path, start=start, plan={"10:00": (1340.0,)} if plan is None else plan, **kw)
    return _make


@pytest.fixture
def saved(tmp_path):
    """Phần chạy giấy trong file của chiến lược; `saved()["lock"]` là khoá chung."""
    def _saved():
        doc = json.loads(switched_on(tmp_path).path.read_text(encoding="utf-8"))
        return doc["paper"] | {"lock": doc["lock"]}
    return _saved


def put(tmp_path, held=(), **total):
    f = switched_on(tmp_path)
    f.load()
    f.save(StrategyTotal(**total), held)


def after(rig, seconds, price=None):
    """Một vòng của bot ở giây thứ `seconds` sau 10:00, có một lần khớp trên sàn nếu cho giá."""
    rig.at(T0 + timedelta(seconds=seconds))
    if price is not None:
        rig.trade(price)
    return rig.step()


def quiet(rig, first, last):
    """Thị trường đứng yên từ giây `first` tới giây `last`: cứ 10 giây một lần khớp và một vòng của bot."""
    for s in range(first, last + 1, 10):
        after(rig, s, 1350.4)


def said(rig, *words):
    return [n for n in rig.notes if all(w in n for w in words)]


# ------------------------------------------------------------------ khởi động ----

def test_the_runner_cannot_be_built_without_the_file(make):
    """Quên nối file thì trần sụt giảm tắt mà không ai biết: phải hỏng ngay lúc dựng."""
    r = make()
    with pytest.raises(TypeError, match="strategy_file"):
        Runner(settings=r.settings, strategy=r.runner.strategy, feed=r.feed, broker=r.broker, market_clock=r.mclock, risk=r.risk, state=AccountState())


def test_a_strategy_nobody_switched_on_does_not_trade(make, tmp_path):
    r = make(strategy_file=StrategyFile(tmp_path, SPEC, "paper"))
    assert r.start() == 2
    [note] = r.notes
    assert note.startswith("🚨") and "không thấy file" in note and "KHÔNG giao dịch" in note
    assert rf"scripts\strategy_switch.py on {SPEC}" in note and "--live" not in note
    assert not (tmp_path / "strategies").exists()                  # bot không tự bật


def test_live_needs_its_own_switch(make, tmp_path):
    switched_on(tmp_path)
    r = make(strategy_file=StrategyFile(tmp_path, SPEC, "live"))
    assert r.start() == 2
    assert said(r, "🚨", rf"scripts\strategy_switch.py on {SPEC} --live")


def test_a_damaged_file_stops_the_bot_and_is_left_alone(make, tmp_path):
    f = switched_on(tmp_path)
    f.path.write_bytes(b"\0" * 300)
    r = make()
    assert r.start() == 2 and said(r, "🚨", "hỏng", "KHÔNG giao dịch")
    assert f.path.read_bytes() == b"\0" * 300


def test_a_locked_strategy_does_not_start(make, tmp_path):
    put(tmp_path, net=-200.0, locked="Đã tụt 200 điểm", locked_at=datetime(2026, 11, 6, 14, 31))
    r = make()
    assert r.start() == 2
    [note] = r.notes
    assert note.startswith("🛑") and "14:31 06/11/2026" in note and "Đã tụt 200 điểm" in note and "KHÔNG giao dịch" in note


def holding(rig, qty=1, price=1350.0):
    """Broker còn giữ vị thế từ trước khi bot chạy lại."""
    async def positions():
        return {SYM: Position(SYM, qty, price, broker="dnse")}
    rig.broker.positions = positions


def test_a_locked_strategy_with_a_position_starts_only_to_close_it(make, tmp_path):
    put(tmp_path, net=-200.0, locked="Đã tụt 200 điểm", locked_at=T0)
    r = make()
    holding(r)
    assert r.start() is None
    assert said(r, "🛑") and said(r, "⚠️", "chỉ để", "đóng")
    assert after(r, 1, 1350.0) is None
    assert [o.tag for o in r.state.working_orders.values()] == ["flatten"]


def test_with_an_unknown_total_a_position_is_looked_after_but_nothing_is_opened(make, tmp_path):
    r = make(strategy_file=StrategyFile(tmp_path, SPEC, "paper"))
    holding(r)
    assert r.start() is None
    assert said(r, "🚨", "không thấy file") and said(r, "⚠️", "chỉ để")
    order = Order("X1", SYM, Side.BUY, 1, OrderType.MARKET, T0, broker="dnse", stop_loss=1340.0)
    r.state.positions.clear()
    r.trade(1350.0)
    r.step()
    assert r.risk.approve(order, r.state).code is RejectCode.STRATEGY_TOTAL_UNKNOWN
    assert not (tmp_path / "strategies").exists() and "không thấy file" in r.state.strategy_total.unusable        # lý do thật không bị che


# ------------------------------------------------------------------ ghi file ----

def test_every_fill_reaches_the_file(make, saved):
    r = make()
    r.start()
    r.open_position()                                              # mua 1350,5; phí 0,1 điểm mỗi lần khớp
    now = saved()
    assert now["net"] == pytest.approx(-0.1) and now["peak"] == 0.0
    assert now["held"] == [{"broker": "dnse", "symbol": SYM, "qty": 1, "price": 1350.5, "stop": 1340.0}]
    after(r, 63, 1339.0)                                           # thủng stop 1340
    after(r, 64, 1339.0)
    assert r.state.net_qty(SYM) == 0
    now = saved()
    assert now["net"] == pytest.approx(r.state.realized_points_today - 0.2) and now["net"] < -10 and now["held"] == []


def test_the_count_goes_on_the_next_day(make, saved):
    r = make()
    r.start()
    r.open_position()
    after(r, 63, 1339.0)
    after(r, 64, 1339.0)
    first = saved()["net"]
    r2 = make(start=T0 + timedelta(days=1))
    assert r2.start() is None
    assert r2.state.strategy_total.net == pytest.approx(first) and r2.state.realized_points_today == 0.0
    assert said(r2, "🤖", "Tổng lãi từ 09/11/2026")


def test_the_stop_stays_known_while_the_position_is_being_closed(make, saved):
    """Đang đóng thì lệnh stop đã huỷ. Chết đúng lúc đó thì vẫn phải biết stop để tính nốt."""
    r = make()
    r.start()
    r.open_position()
    r.kill_file.write_text("")
    after(r, 63)
    assert [o.tag for o in r.state.working_orders.values()] == ["flatten"]
    assert saved()["held"][0]["stop"] == 1340.0


def test_the_stop_of_an_old_trade_is_not_taken_for_the_new_one(make, saved):
    r = make()
    r.start()
    r.open_position()
    after(r, 63, 1339.0), after(r, 64, 1339.0)                     # thủng stop 1340, phẳng
    r.state.positions[f"dnse:{SYM}"] = Position(SYM, -1, 1339.0, broker="dnse")
    after(r, 65)
    assert saved()["held"][0] | {"stop": None} == saved()["held"][0] and saved()["held"][0]["qty"] == -1


def test_a_position_kept_over_a_restart_keeps_its_known_stop(make, saved, tmp_path):
    """Broker còn giữ vị thế mà chưa có lệnh stop nào: bot chết thêm lần nữa thì vẫn phải biết stop cũ ở đâu."""
    put(tmp_path, held=(Held("dnse", SYM, 1, 1350.5, 1340.0),))
    r = make()
    holding(r, 1, 1350.5)
    assert r.start() is None and saved()["held"][0]["stop"] == 1340.0


def broken(*a):
    raise PermissionError("file đang bị khoá")


def test_a_write_that_fails_on_the_way_out_is_told(make, tmp_path):
    """Đang khoá, còn một vị thế mất dấu phải tính nốt mà ghi không được: bot thoát ngay sau đó, nên phải báo trước khi thoát."""
    put(tmp_path, net=-200.0, held=(Held("dnse", SYM, 1, 1350.5, 1340.0),), locked="Đã tụt", locked_at=T0)
    r = make()
    r.runner.strategy_file.save = broken
    assert r.start() == 2 and said(r, "🚨", "Không ghi được", "PermissionError")


def test_the_last_write_is_told_when_it_fails(make):
    r = make()
    end = r.runner._finish

    async def finish(*a):                                          # ổ đĩa hỏng ngay sau báo cáo cuối ngày
        await end(*a)
        r.runner.strategy_file.save = broken
    r.runner._finish = finish
    assert r.whole_run() == 0
    assert "Báo cáo" in r.notes[-2] and "Không ghi được" in r.notes[-1]


@pytest.mark.parametrize("wakes", ["ở nhịp tim", "đang ghi dở", "vì Ctrl+C"])
def test_a_bot_that_lost_its_lock_leaves_the_files_to_the_other_one(make, saved, tmp_path, wakes):
    """Bot bị treo lâu quá, người dùng mở bản khác, bản đó giao dịch rồi thoát. Bản này tỉnh lại mà ghi số cũ của nó đè lên thì khoản lỗ vừa rồi biến
    mất khỏi trần sụt giảm, và lệnh cũ sống lại trong file."""
    r = make()
    r.start(), r.open_position()
    put(tmp_path, net=-22.0)
    (tmp_path / "state.json").write_text("của bản kia", encoding="utf-8")
    r.lock.lost = True

    async def nothing():
        return None

    async def stopped():
        raise KeyboardInterrupt
    r.runner.startup = nothing
    if wakes == "đang ghi dở":
        r.runner._save()
    elif wakes == "vì Ctrl+C":
        r.runner.step = stopped
        with pytest.raises(KeyboardInterrupt):
            r.run(r.runner.run())
    else:
        r.at(T0 + timedelta(hours=1))
        assert r.run(asyncio.wait_for(r.runner.run(), 30)) == 3 and said(r, "🚨", "Mất khoá")          # không thấy mất khoá thì nó chạy mãi
    assert saved()["net"] == -22.0 and saved()["held"] == []
    assert (tmp_path / "state.json").read_text(encoding="utf-8") == "của bản kia"


def test_a_failed_write_blocks_new_trades_until_it_works_again(make, saved, monkeypatch):
    r = make(plan={"10:00": (1340.0,), "10:03": (1330.0,), "10:05": (1330.0,)})
    r.start()
    r.open_position()
    save = r.runner.strategy_file.save
    monkeypatch.setattr(r.runner.strategy_file, "save", broken)
    after(r, 63, 1339.0), after(r, 64, 1339.0), after(r, 65, 1339.0)          # thủng stop, phẳng
    assert len(said(r, "🚨", "Không ghi được", "PermissionError")) == 1
    quiet(r, 70, 250)                                              # thử lại mỗi nhịp tim (30 giây), không báo lại; tín hiệu nến 10:03 bị từ chối
    assert len(said(r, "Không ghi được")) == 1 and r.state.net_qty(SYM) == 0
    assert [x.code for x in r.runner.execution.rejections] == [RejectCode.STRATEGY_TOTAL_UNKNOWN]
    assert saved()["net"] == pytest.approx(-0.1)
    monkeypatch.setattr(r.runner.strategy_file, "save", save)
    quiet(r, 260, 380)
    assert len(said(r, "✅", "ghi lại được")) == 1
    assert saved()["net"] == pytest.approx(-0.1 - 11.6 - 0.2) and r.state.net_qty(SYM) == 1      # số lúc không ghi được không mất, tín hiệu nến 10:05 vào lệnh


# ------------------------------------------------------------------ chạm trần ----

def test_hitting_the_ceiling_closes_locks_and_tells(make, saved, tmp_path):
    put(tmp_path, net=-190.0)
    r = make()
    r.start()
    r.open_position()                                              # tổng −190,1, mua 1350,5
    after(r, 63, 1341.0)
    assert not said(r, "khoá chiến lược") and saved()["lock"] is None
    after(r, 64, 1340.6)                                           # lệnh đang giữ lỗ 9,9: tụt đủ 200
    assert [o.tag for o in r.state.working_orders.values()] == ["flatten"]
    [note] = said(r, "🚨", "khoá chiến lược")
    assert "FLATTEN_ALL" in note and "200" in note
    assert "khoá chiến lược" in saved()["lock"]["why"] and saved()["lock"]["at"] == r.clock.now().isoformat()
    after(r, 65, 1340.6)
    assert r.state.net_qty(SYM) == 0
    assert len(said(r, "khoá chiến lược")) == 1
    r.at(CLOSE)
    assert r.step() == 0                                           # bot chạy hết ngày rồi thoát như thường
    r2 = make(start=T0 + timedelta(days=1))
    assert r2.start() == 2 and said(r2, "🛑")


def test_a_closing_fill_that_hits_the_ceiling_is_told_though_nothing_is_open(make, tmp_path):
    put(tmp_path, net=-190.0)
    r = make()
    r.start()
    r.open_position()
    after(r, 63, 1338.0)                                           # nhảy thẳng qua stop: khớp ở 1337,9
    after(r, 64, 1338.0)
    assert r.state.net_qty(SYM) == 0 and not r.state.working_orders
    assert len(said(r, "🚨", "khoá chiến lược")) == 1


def test_a_lock_in_the_lunch_break_is_saved_at_once_and_the_position_closes_at_one(make, saved, tmp_path):
    """Giá khớp cuối buổi sáng tới trễ, lúc sàn đã nghỉ: khoá ngay, còn lệnh đóng thì phải chờ sàn mở lại."""
    put(tmp_path, net=-190.0)
    r = make(start=datetime(2026, 11, 9, 11, 28), plan={"11:28": (1340.0,)})
    r.start()

    def at(hour, minute, second, price=None):
        r.at(datetime(2026, 11, 9, hour, minute, second))
        if price is not None:
            r.trade(price)
        r.step()
    at(11, 28, 5, 1350.0), at(11, 29, 1), at(11, 29, 2, 1350.4)
    for s in range(10, 60, 10):
        at(11, 29, s, 1350.4)
    assert r.state.net_qty(SYM) == 1 and saved()["lock"] is None
    at(11, 30, 1, 1340.5)
    assert saved()["lock"] and r.state.net_qty(SYM) == 1
    at(13, 0, 1, 1340.5), at(13, 0, 2, 1340.5)
    assert r.state.net_qty(SYM) == 0


def test_after_the_lock_nothing_opens_for_the_rest_of_the_day(make, tmp_path):
    put(tmp_path, net=-199.5)
    r = make(plan={"10:00": (1340.0,), "10:05": (1340.0,)})
    r.start()
    r.open_position()
    after(r, 63, 1349.0), after(r, 64, 1349.0)                     # khoá, đóng
    after(r, 305, 1349.0), after(r, 361, 1349.0), after(r, 362, 1349.0)
    assert r.state.net_qty(SYM) == 0
    assert r.runner.execution.rejections[-1].code is RejectCode.STRATEGY_LOCKED


# ------------------------------------------------------------------ chết giữa chừng ----

def test_a_position_lost_while_the_bot_was_off_counts_as_stopped_out(make, saved):
    r = make()
    r.start()
    r.open_position()                                              # mua 1350,5, stop 1340
    r2 = make(start=T0 + timedelta(minutes=10))                    # tiến trình mới: broker giấy quên vị thế
    assert r2.start() is None
    [note] = said(r2, "⚠️", "không còn")
    assert "1340" in note and "−10,5" in note
    assert r2.state.strategy_total.net == pytest.approx(-0.1 - 10.5)
    assert r2.state.realized_points_today == pytest.approx(-10.5) and r2.state.consecutive_losses == 1
    assert saved()["net"] == pytest.approx(-10.6) and saved()["held"] == []
    r3 = make(start=T0 + timedelta(minutes=20))
    assert r3.start() is None and not said(r3, "không còn")        # chỉ tính một lần
    assert r3.state.strategy_total.net == pytest.approx(-10.6)


def test_a_position_lost_on_an_earlier_day_stays_out_of_todays_book(make):
    r = make()
    r.start()
    r.open_position()
    r2 = make(start=T0 + timedelta(days=1))
    assert r2.start() is None
    assert r2.state.strategy_total.net == pytest.approx(-10.6)
    assert r2.state.realized_points_today == 0.0 and r2.state.consecutive_losses == 0


def test_a_position_lost_during_the_day_is_counted_by_a_start_after_the_close(make, saved):
    r = make()
    r.start(), r.open_position()
    r2 = make(start=CLOSE + timedelta(hours=4))
    r2.runner.queue_alert("việc báo dở")
    assert r2.start() == 0 and said(r2, "⚠️", "không còn") and "việc báo dở" in r2.notes
    assert saved()["net"] == pytest.approx(-10.6) and saved()["held"] == []


def test_a_lost_position_can_hit_the_ceiling(make, saved, tmp_path):
    put(tmp_path, net=-195.0, held=(Held("dnse", SYM, 1, 1350.5, 1340.0),))
    r = make()
    assert r.start() is None
    after(r, 1, 1350.0)
    assert said(r, "🚨", "khoá chiến lược") and saved()["lock"]


def test_a_lost_position_of_a_locked_strategy_is_counted_before_the_bot_leaves(make, saved, tmp_path):
    put(tmp_path, net=-200.0, held=(Held("dnse", SYM, 1, 1350.5, 1340.0),), locked="Đã tụt", locked_at=T0)
    assert make().start() == 2
    assert saved()["net"] == pytest.approx(-210.5) and saved()["held"] == []


@pytest.mark.parametrize("held, qty, net", [(1, 1, 0.0), (2, 1, -10.5), (1, 2, 0.0), (1, -1, -10.5), (-1, 1, 10.5), (-2, -1, 10.5)])
def test_only_what_the_broker_no_longer_holds_is_counted(make, tmp_path, held, qty, net):
    put(tmp_path, held=(Held("dnse", SYM, held, 1350.5, 1340.0),))
    r = make()
    holding(r, qty, 1350.5)
    assert r.start() is None
    assert r.state.strategy_total.net == pytest.approx(net)
    assert bool(said(r, "⚠️", "không còn")) == (net != 0)


def test_a_lost_position_without_a_known_stop_counts_as_the_daily_limit(make, tmp_path):
    put(tmp_path, held=(Held("dnse", SYM, 1, 1350.5, None),))
    r = make()
    r.start()
    assert r.state.strategy_total.net == -r.risk.limits.max_daily_loss_points
    assert said(r, "⚠️", "không biết stop")


@pytest.mark.parametrize("one, other, net", [
    ((1, 1350.5, 1340.0), (-1, 1345.9, None), -4.6),               # mua 1350,5 ở DNSE, đối ứng bán 1345,9 ở SSI
    ((-1, 1350.5, 1360.0), (1, 1352.0, None), -1.5),
    ((-1, 1345.9, None), (1, 1350.5, 1340.0), -4.6),
    ((2, 1350.5, 1340.0), (-1, 1345.9, None), -4.6 - 10.5),        # đối ứng được một nửa: nửa kia như đã thoát ở stop
    ((1, 1350.5, 1340.0), (-2, 1345.9, None), -4.6 - 20.0),        # 20 = ngưỡng lỗ ngày của cấu hình test
    ((-1, 1350.5, 1360.0), (2, 1352.0, None), -1.5 - 20.0),
])
def test_two_opposite_legs_that_are_both_gone_count_at_their_own_prices(make, saved, tmp_path, one, other, net):
    """Broker mất kết nối, bot đối ứng bên broker kia: lãi lỗ cố định từ lúc đó. Người dùng tự đóng cả hai chân trên app lúc bot tắt thì đúng khoản đó vào
    tổng, chứ không phải một lần chạm stop cộng một lần lỗ hết ngưỡng ngày: tính quá tay có thể khoá oan chiến lược nửa năm."""
    put(tmp_path, held=(Held("dnse", SYM, *one), Held("ssi", SYM, *other)))
    r = make()
    assert r.start() is None and saved()["net"] == pytest.approx(net) and saved()["held"] == []
    [pair] = said(r, "⚠️", "không còn", "ngược chiều")
    assert "(dnse)" in pair and "(ssi)" in pair and ("−4,6 điểm" in pair or "−1,5 điểm" in pair)
    assert len(said(r, "⚠️", "không còn")) == (1 if one[0] == -other[0] else 2)


@pytest.mark.parametrize("hedge, points", [(1345.9, -4.6), (1352.0, 1.5)])
def test_an_emergency_stays_one_loss_after_a_restart(make, tmp_path, hedge, points):
    """Người dùng đã quyết: cả vụ đối ứng khẩn cấp là đúng một lượt thua, lãi hay lỗ cũng vậy. Lượt thua đó đã đếm từ lúc đối ứng."""
    r = make()
    r.start()
    r.state.consecutive_losses = 1
    r.runner._save()
    put(tmp_path, held=(Held("dnse", SYM, 1, 1350.5, 1340.0), Held("ssi", SYM, -1, hedge, None)))
    r2 = make(start=T0 + timedelta(minutes=10))
    r2.start()
    assert r2.state.consecutive_losses == 1 and r2.state.realized_points_today == pytest.approx(points)


def test_legs_of_two_contracts_do_not_cancel_out(make, tmp_path):
    put(tmp_path, held=(Held("dnse", SYM, 1, 1350.5, 1340.0), Held("ssi", "VN30F2612", -1, 1345.9, None)))
    r = make()
    r.start()
    assert r.state.strategy_total.net == pytest.approx(-10.5 - 20.0) and not said(r, "ngược chiều")


def test_legs_on_the_same_side_are_not_a_pair(make, tmp_path):
    put(tmp_path, held=(Held("dnse", SYM, 1, 1350.5, 1340.0), Held("ssi", SYM, 1, 1345.5, 1340.0)))
    r = make()
    r.start()
    assert r.state.strategy_total.net == pytest.approx(-10.5 - 5.5) and not said(r, "ngược chiều")


def test_a_leg_the_broker_still_holds_is_not_part_of_the_pair(make, tmp_path):
    put(tmp_path, held=(Held("dnse", SYM, 1, 1350.5, 1340.0), Held("ssi", SYM, -1, 1345.9, None)))
    r = make()
    holding(r, 1, 1350.5)
    r.start()
    assert r.state.strategy_total.net == -20.0 and not said(r, "ngược chiều")


# ------------------------------------------------------------------ code của chiến lược báo lỗi ----

class Breaks:
    """Vào lệnh ở nến 10:00, sau đó nến nào có trong `bad` thì ném lỗi."""

    def __init__(self, plan, bad):
        self.plan, self.bad = plan, bad

    def on_bar(self, bar, ctx):
        if bar.start.minute in self.bad:
            raise ZeroDivisionError("chia cho 0")
        return self.plan.on_bar(bar, ctx)


def minutes(rig, first, last):
    """Các nến 10:`first` → 10:`last`, thị trường đứng yên; vòng cuối là lúc nến `last` vừa đóng."""
    quiet(rig, 60 * first + 5, 60 * last + 59)
    after(rig, 60 * last + 61)


def test_three_bad_bars_while_holding_close_and_lock_the_day(make, tmp_path):
    r = make()
    r.runner.strategy = Breaks(r.runner.strategy, {2, 3, 4})
    r.start()
    r.open_position()
    minutes(r, 1, 3)
    assert r.state.net_qty(SYM) == 1 and len(said(r, "⚠️", "Strategy lỗi")) == 2
    minutes(r, 4, 4)
    assert [o.tag for o in r.state.working_orders.values()] == ["flatten"]
    assert said(r, "🚨", "FLATTEN_ALL", "3 nến liền")
    r.cmd_queue = ["status"]
    after(r, 305, 1350.4)
    assert r.state.net_qty(SYM) == 0 and said(r, "Trạng thái", "khoá ngày", "báo lỗi 3 nến liền")
    r2 = make(start=T0 + timedelta(minutes=10))                    # khởi động lại trong ngày không mở khoá
    r2.start()
    assert r2.state.locked_for_day and "báo lỗi" in r2.state.day_lock_reason


NAN = float("nan")


@pytest.mark.parametrize("bad", [
    lambda b: [None],
    lambda b: [Signal(SignalAction.ENTER_LONG, b.start, b.symbol, stop_loss=NAN)],          # numpy chia cho 0 ra NaN chứ không báo lỗi
    lambda b: [Signal(SignalAction.ENTER_LONG, b.start, b.symbol, stop_loss=1340.0, take_profit=NAN)],
    lambda b: [Signal(SignalAction.ENTER_LONG, b.start, b.symbol, stop_loss=1340.0, take_profits=((float("inf"), 1),))],
    lambda b: [Signal(SignalAction.ENTER_LONG, b.start, b.symbol, stop_loss=-5.0)],
    lambda b: [Signal(SignalAction.ENTER_LONG, b.start, b.symbol, stop_loss="1340")],
    lambda b: [Signal("ENTER_LONG", b.start, b.symbol, stop_loss=1340.0)],                  # chữ, không phải SignalAction: bot sẽ hiểu là bán
    lambda b: [Signal(SignalAction.EXIT, b.start, None)],                                   # xin thoát một hợp đồng không có
    lambda b: [Signal(SignalAction.EXIT, b.start, b.symbol, qty=0)],
    lambda b: [Signal(SignalAction.EXIT, b.start, b.symbol, qty=1.5)],
    lambda b: 5,
])
def test_a_signal_that_makes_no_sense_is_a_bad_bar_too(make, bad):
    """Code hỏng không phải lúc nào cũng ném lỗi. Trả về thứ vô nghĩa thì cũng phải đếm, không thì luật ba nến không bảo vệ được gì."""
    r = make()
    plan = r.runner.strategy.on_bar
    r.runner.strategy.on_bar = lambda b, ctx: bad(b) if b.start.minute >= 2 else plan(b, ctx)
    r.start()
    r.open_position()
    minutes(r, 1, 3)
    assert r.state.net_qty(SYM) == 1 and len(said(r, "⚠️", "Strategy lỗi")) == 2
    minutes(r, 4, 4)
    assert [o.tag for o in r.state.working_orders.values()] == ["flatten"] and said(r, "🚨", "FLATTEN_ALL", "3 nến liền")


def test_a_signal_with_numpy_numbers_is_fine(make):
    np = pytest.importorskip("numpy")
    r = make()
    r.runner.strategy.on_bar = lambda b, ctx: [] if ctx.position_qty else [
        Signal(SignalAction.ENTER_LONG, b.start, b.symbol, stop_loss=np.float64(1340.0), take_profit=np.float64(1360.0), qty=np.int64(1))]
    r.start()
    r.open_position()
    assert r.state.net_qty(SYM) == 1 and not said(r, "Strategy lỗi")


def test_a_good_bar_in_between_starts_the_count_again(make):
    r = make()
    r.runner.strategy = Breaks(r.runner.strategy, {2, 3, 5, 6})
    r.start()
    r.open_position()
    minutes(r, 1, 6)
    assert r.state.net_qty(SYM) == 1 and not r.state.locked_for_day


def test_errors_during_the_replay_are_told_once(make):
    """Khởi động lại giữa phiên: chiến lược lỗi lúc chạy lại nến cũ thì trước đây chỉ ghi log."""
    r = make(start=T0 + timedelta(minutes=6, seconds=10))
    r.runner.strategy = Breaks(r.runner.strategy, {30, 31, 40})
    r.runner.today_bars_loader = lambda day, sym: [("recorder", lambda: _bars(time(9, 0), 66))]
    assert r.start() is None
    [note] = said(r, "⚠️", "ZeroDivisionError")
    assert "3 nến" in note and "09:30" in note


def test_nonsense_during_the_replay_does_not_keep_the_bot_from_starting(make):
    """Bot chết lúc đang giữ lệnh thì phải chạy lại được, dù code của chiến lược hỏng: còn vị thế phải trông."""
    r = make(start=T0 + timedelta(minutes=6, seconds=10))
    r.runner.strategy.on_bar = lambda b, ctx: [None]
    r.runner.today_bars_loader = lambda day, sym: [("recorder", lambda: _bars(time(9, 0), 66))]
    holding(r)
    assert r.start() is None and said(r, "⚠️", "66 nến", "báo lỗi")


# ------------------------------------------------------------------ người dùng đọc được ----

def test_the_user_can_read_the_total_anywhere(make, tmp_path):
    put(tmp_path, net=-35.0, peak=12.0)
    r = make(commands=["status", "pnl"])
    r.start()
    r.step()
    line = "Tổng lãi từ 09/11/2026 (chạy giấy): −35 điểm, cao nhất +12. Đang tụt 47 điểm, tới 200 thì khoá."
    assert said(r, "🤖 Runner", line) and said(r, "Trạng thái", line) and said(r, "P&L hôm nay", line)
    r.at(CLOSE)
    assert r.step() == 0
    assert said(r, "Báo cáo", line)


def test_the_status_names_the_lock(make, tmp_path):
    put(tmp_path, net=-199.5)
    r = make()
    r.start()
    r.open_position()
    r.cmd_queue = ["status"]
    after(r, 63, 1349.0)
    r.cmd_queue = ["status"]
    after(r, 64, 1349.0)
    assert "khoá chiến lược" in said(r, "Trạng thái")[-1].splitlines()[-2]


def test_the_start_line_keeps_its_shape(make):
    """scripts/paper_check.py đọc tên chiến lược từ dòng này."""
    from scripts.paper_check import _START
    r = make()
    r.start()
    [note] = said(r, "🤖")
    assert _START.search(note)[3] == "Plan"
