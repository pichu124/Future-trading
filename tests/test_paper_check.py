"""So lệnh giấy với bản phát lại (scripts/paper_check.py). Log trong test do chính Runner thật ghi, với đồng hồ giả và feed giả."""
import asyncio
import json
import logging
import os
import re
import subprocess
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest

from brokers.paper import PaperBroker
from core import contracts
from core.clock import VN_TZ, FakeClock, MarketClock
from core.models import AccountState, Bar, Tick
from core.settings import Settings, load_settings
from live.history import load_live_history, required_days
from live.runner import Runner, RunnerConfig
from monitoring.logger import DailyJsonlHandler, log_event
from recorder.validate import write_bars
from risk.risk_manager import RiskManager
from scripts import paper_check as P
from strategy.morning_momentum import MorningMomentum
from tests.exam_tools import CAL
from tests.test_runner import FakeFeed, FakeLock

DAY = date(2026, 12, 21)


def minutes(day, first, last):
    t = datetime.combine(day, first)
    while t.time() < last:
        yield t
        t += timedelta(minutes=1)


def session(day, symbol, morning=10.0, after=0.0, base=1700.0):
    """Một phiên đủ nến: sáng đi thẳng `morning` điểm, chiều đi thẳng `after` điểm; mỗi nến rung ±0,3."""
    out, am, pm = [], [*minutes(day, time(9), time(11, 30))], [*minutes(day, time(13), time(14, 30))]
    for part, start, move in ((am, base, morning), (pm, base + morning, after)):
        for i, t in enumerate(part):
            o, c = (round(start + move * k / len(part), 1) for k in (i, i + 1))
            out.append(Bar(symbol, t, o, round(max(o, c) + 0.3, 1), round(min(o, c) - 0.3, 1), c, 10, 60, True))
    return out


class Bot:
    """Một ngày chạy của bot thật (paper) trên nến giả."""

    def __init__(self, w, day, start=time(8, 40)):
        self.w, self.day, self.clock = w, day, FakeClock(datetime.combine(day, start))
        self.mclock = MarketClock.from_settings(w.settings, clock=self.clock, calendar=CAL)
        self.risk = RiskManager.from_settings(w.settings, self.mclock, kill_file=w.tmp / "KILL")
        self.broker = PaperBroker.from_settings(w.settings, self.clock, name=self.risk.limits.primary_broker, session=self.mclock)
        self.feed, self.state = FakeFeed(), AccountState()
        self.handler = DailyJsonlHandler(w.logs, clock=self.clock)
        self.handler.addFilter(self._stamp)
        self.log = logging.getLogger()
        self.log.addHandler(self.handler)
        self.log.setLevel(logging.INFO)
        strategy = MorningMomentum.from_settings(w.settings)
        self.runner = Runner(settings=w.settings, strategy=strategy, feed=self.feed, broker=self.broker, market_clock=self.mclock, risk=self.risk,
                             state=self.state, lock=FakeLock(), notify=lambda text: None, state_path=w.tmp / "state.json", config=RunnerConfig(),
                             mode="paper@may", today_bars_loader=lambda day, sym: [("recorder", lambda: w.bars[day])],
                             history_loader=lambda today: load_live_history(w.dirs, today, 10, CAL, self.mclock.trading_contract))
        assert asyncio.run(self.runner.startup()) is None

    def _stamp(self, record):
        record.created = self.clock.now().replace(tzinfo=VN_TZ).timestamp()
        return True

    def tick(self, at, symbol, px):
        self.clock.set(at)
        self.feed.emit(Tick(symbol, at, last=px, last_qty=1, bid=round(px - 0.1, 1), ask=round(px + 0.1, 1)))
        return asyncio.run(self.runner.step())

    def play(self, until=time(14, 50), after=time(0), each=lambda at: None):
        for b in self.w.bars[self.day]:
            if not after <= b.start.time() < until:
                continue
            for second, px in ((0.5, b.open), (15, b.high), (30, b.low), (45, b.close)):
                at = b.start + timedelta(seconds=second)
                each(at)
                if self.tick(at, b.symbol, px) is not None:      # bot tự dừng
                    return self.stop()
        if until >= time(14, 45):
            self.clock.set(datetime.combine(self.day, time(14, 45, 1)))
            assert asyncio.run(self.runner.step()) == 0
        self.stop()

    def stop(self):
        self.log.removeHandler(self.handler)
        self.handler.close()


class World:
    def __init__(self, tmp):
        self.tmp, self.logs, self.data = tmp, tmp / "logs", tmp / "data"
        self.dirs = [self.data / "history" / "ohlc1m", self.data / "bars"]
        cfg = load_settings()._data
        self.settings = Settings({**cfg, "paths": {**cfg["paths"], "data_dir": str(self.data), "log_dir": str(self.logs), "state_dir": str(tmp / "state")},
                                  "live": {**cfg["live"], "history_bar_dirs": [str(d) for d in self.dirs]}})
        self.bars = {}
        for d in required_days(DAY, 14, CAL):
            self.put(d, morning=12.0 if d.day % 2 else -12.0, after=-12.0 if d.day % 2 else 12.0)

    def put(self, day, where="history", **kw):
        symbols = {contracts.trading_contract(day, CAL, 1), contracts.trading_contract(CAL.next_trading_day(day), CAL, 1)}
        self.bars[day] = session(day, contracts.trading_contract(day, CAL, 1), **kw)
        for s in symbols:
            write_bars(session(day, s, **kw), self.dirs[0] / s if where == "history" else self.dirs[1], day, source="test")

    def only_recorder(self, *cuts, day=DAY):
        """Phiên này chỉ còn nến recorder, thiếu các khoảng [từ, đến)."""
        for f in self.dirs[0].rglob(f"{day}.parquet"):
            f.unlink()
        write_bars([b for b in self.bars[day] if not any(a <= b.start.time() < z for a, z in cuts)], self.dirs[1], day, source="dnse")

    def edit_log(self, change, day=DAY):
        """Sửa log đã ghi, từng sự kiện một; `change` trả None thì bỏ dòng đó."""
        f = self.logs / f"bot_{day}.jsonl"
        rows = [change(json.loads(x)) for x in f.read_text(encoding="utf-8").splitlines()]
        f.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows if x), encoding="utf-8")

    def check(self, *args):
        return P.main([*(args or ("--from", str(DAY), "--to", str(DAY)))], settings=self.settings, now=datetime(2026, 12, 24, 16), calendar=CAL)


_LOGS = {}


def ran(w, morning=10.0, after=5.0):
    """Phiên `DAY` với bot chạy đúng từ đầu tới cuối. Cùng nến thì cùng log, nên mỗi kiểu phiên chỉ chạy bot thật một lần."""
    w.put(DAY, morning=morning, after=after)
    f = w.logs / f"bot_{DAY}.jsonl"
    if (morning, after) not in _LOGS:
        Bot(w, DAY).play()
        _LOGS[morning, after] = f.read_text(encoding="utf-8")
    w.logs.mkdir(exist_ok=True)
    f.write_text(_LOGS[morning, after], encoding="utf-8")


@pytest.fixture
def w(tmp_path):
    level = logging.getLogger().level
    yield World(tmp_path)
    logging.getLogger().setLevel(level)


def test_a_day_the_bot_did_right(w, capsys):
    ran(w)
    assert w.check() == 0
    out = capsys.readouterr().out
    assert re.search(r"21/12/2026 +KHỚP.*LONG 13:01:\d\d.*14:20:\d\d", out) and "1 phiên: 1 khớp" in out


def test_trades_on_the_days_loaded_as_history_do_not_count(w, capsys, monkeypatch):
    """Chiến lược nạp nhiều phiên hơn mức nó cần thì ra lệnh ngay trong các phiên đó."""
    ran(w)
    monkeypatch.setattr(P, "history_days", lambda strategy: 14)
    assert w.check() == 0 and re.search("KHỚP.*LONG 13:01", capsys.readouterr().out)


def test_a_day_without_a_signal_agrees_too(w, capsys):
    ran(w, 1.0, 5.0)
    assert w.check() == 0 and re.search("21/12/2026 +KHỚP.*không có lệnh", capsys.readouterr().out)


def test_a_restart_during_the_only_decision_is_found(w, capsys):
    """02/12/2026: máy khởi động lại 12:50, bot chạy lại 13:07, lỡ quyết định duy nhất lúc 13:01."""
    w.put(DAY, morning=10.0, after=5.0)
    Bot(w, DAY).play(until=time(11, 35))
    Bot(w, DAY, start=time(13, 7)).play(after=time(13, 7))
    assert w.check() == 1
    out = capsys.readouterr().out
    assert re.search(r"21/12/2026 +LỆCH", out) and re.search("phát lại.*LONG.*13:00.*bot không", out) and "13:07" in out


@pytest.mark.parametrize("lost", ["risk_action", "notify"])
def test_a_position_closed_by_a_technical_fault_is_found(w, capsys, lost):
    """21/12/2026: đang giữ SHORT thì bot tưởng broker mất kết nối, đóng sau 42 giây. Log hôm đó chưa có tin Telegram cho việc này (thêm từ 22/12), log về
    sau có cả hai; thiếu loại nào cũng phải nói được vì sao."""
    w.put(DAY, morning=-10.0, after=-5.0)
    bot = Bot(w, DAY)

    def fault(at):
        if at.time() > time(13, 1, 40) and bot.state.kill_reason is None:
            bot.risk.kill(bot.state, "broker dnse mất kết nối 13 s")
    bot.play(each=fault)
    w.edit_log(lambda x: None if x.get("event") == lost and "mất kết nối" in x["msg"] + x.get("reason", "") else x)
    assert w.check() == 1
    out = capsys.readouterr().out
    assert re.search(r"21/12/2026 +LỆCH.*SHORT", out) and re.search(r"ra lúc 13:0[12]:\d\d.*phát lại.*14:20", out) and "mất kết nối" in out
    assert "Báo cáo" not in out                            # bản tổng kết cuối ngày nhắc lại các cảnh báo, không phải một cảnh báo nữa


def test_a_day_the_bot_never_ran(w, capsys):
    """Chiến lược của hôm đó lấy theo lần chạy gần nhất."""
    before = CAL.previous_trading_day(DAY)
    Bot(w, before).play()
    w.put(DAY, morning=10.0, after=5.0)
    assert w.check() == 1
    out = capsys.readouterr().out
    assert re.search(r"21/12/2026 +LỆCH +bot không chạy", out) and re.search("phát lại có tín hiệu LONG ở nến 13:00", out)
    w.put(DAY, morning=1.0, after=5.0)
    assert w.check() == 0 and re.search(r"21/12/2026 +KHỚP +bot không chạy", capsys.readouterr().out)


def test_a_crash_that_never_came_back_says_when_the_log_stopped(w, capsys):
    w.put(DAY, morning=10.0, after=5.0)
    Bot(w, DAY).play(until=time(11, 35))
    assert w.check() == 1 and re.search(r"log của bot dừng ở \d\d:\d\d:\d\d", capsys.readouterr().out)


def test_a_crash_while_holding_is_the_worst_case_and_is_said(w, capsys):
    """Stop do bot giữ: bot chết thì vị thế không còn stop."""
    w.put(DAY, morning=10.0, after=5.0)
    Bot(w, DAY).play(until=time(13, 30))
    assert w.check() == 1
    out = capsys.readouterr().out
    assert "bot còn giữ vị thế" in out and "không có lệnh" not in out and re.search(r"LỆCH +LONG 13:01:\d\d @1710,6 → chưa đóng", out)


def test_an_error_inside_the_strategy_is_quoted(w, capsys, monkeypatch):
    w.put(DAY, morning=10.0, after=5.0)
    real = MorningMomentum.on_bar

    def broken(self, bar, ctx):
        if bar.start.time() >= time(13):
            raise ZeroDivisionError
        return real(self, bar, ctx)
    monkeypatch.setattr(MorningMomentum, "on_bar", broken)
    Bot(w, DAY).play()
    monkeypatch.undo()
    assert w.check() == 1
    assert re.search("phát lại có tín hiệu LONG ở nến 13:00 mà bot không có\n +bot báo: .*Strategy lỗi ở bar 13:00", capsys.readouterr().out)


def test_a_minute_the_recorder_missed_too_does_not_hide_the_decision(w, capsys):
    """Máy tắt lúc 12:50 thì recorder cũng tắt: nến recorder thiếu đúng phút quyết định, phải lấy nến sở."""
    w.put(DAY, morning=10.0, after=5.0)
    Bot(w, DAY).play(until=time(11, 35))
    Bot(w, DAY, start=time(13, 7)).play(after=time(13, 7))
    write_bars([b for b in w.bars[DAY] if not time(11, 35) <= b.start.time() < time(13, 7)], w.dirs[1], DAY, source="dnse")
    assert w.check() == 1 and re.search("phát lại có tín hiệu LONG ở nến 13:00", capsys.readouterr().out)


@pytest.mark.parametrize("cut, words", [((time(12), time(13, 7)), "13:00–13:06"), ((time(8), time(9, 10)), "09:00–09:09"), ((time(14, 20), time(15)), "14:20–14:29")])
def test_bars_with_a_long_hole_are_not_compared(w, capsys, cut, words):
    """Thiếu nến lúc quyết định thì phát lại cũng không có tín hiệu: «khớp» khi đó là nói dối."""
    ran(w)
    w.only_recorder(cut)
    write_bars(session(DAY, "VN30F2702"), w.dirs[0] / "VN30F2702", DAY, source="test")      # tháng sau đủ nến không lấp được chỗ thiếu của tháng này
    assert w.check() == 0 and re.search(f"KHÔNG SO ĐƯỢC.*thiếu nến {words}", capsys.readouterr().out)


def test_a_few_silent_minutes_are_normal(w, capsys):
    """Phút không có khớp lệnh thì không có nến. Bot thấy cả giá mua bán nên không coi đó là mất dữ liệu; phát lại chỉ có nến cũng không được coi thế, kể cả
    lúc đang giữ vị thế."""
    ran(w)
    w.only_recorder((time(10), time(10, 4)), (time(13, 40), time(13, 44)))
    assert w.check() == 0 and "1 khớp" in capsys.readouterr().out


def test_a_feed_that_went_silent_while_holding_is_found(w, capsys):
    """Còn bot thật sự mất dữ liệu thì đóng hết sau 30 giây: đúng luật, nhưng là lỗi kỹ thuật phải thấy."""
    w.put(DAY, morning=10.0, after=5.0)
    bot, full = Bot(w, DAY), w.bars[DAY]
    w.bars[DAY] = [b for b in full if not time(13, 40) <= b.start.time() < time(13, 44)]

    def silent(at):
        if at.time() == time(13, 44, 0, 500000):
            bot.clock.set(datetime.combine(DAY, time(13, 41)))
            asyncio.run(bot.runner.step())
    bot.play(each=silent)
    assert w.check() == 1
    out = capsys.readouterr().out
    assert re.search(r"bot ra lúc 13:4\d:\d\d \(bot đóng hết\), phát lại ra lúc 14:20", out) and "bot báo" in out


def test_bars_of_another_contract_are_not_mixed_in(w, capsys):
    """Kho nến giữ cả hợp đồng tháng sau."""
    ran(w)
    write_bars(session(DAY, "VN30F2702", morning=-10.0, base=1650.0), w.dirs[0] / "VN30F2702", DAY, source="test")
    assert w.check() == 0 and "1 khớp" in capsys.readouterr().out


def test_an_entry_refused_by_risk_says_why(w, capsys):
    w.put(DAY, morning=10.0, after=5.0)
    bot = Bot(w, DAY)
    bot.feed.healthy = False
    bot.play()
    assert w.check() == 1
    out = capsys.readouterr().out
    assert re.search("tín hiệu.*không có lệnh khớp", out) and "feed" in out.lower()


def test_a_signal_built_on_other_bars_is_found(w, capsys):
    """Nến bot thấy lúc đó khác nến lưu lại: ADR lịch sử khác thì stop cũng khác."""
    ran(w)
    w.put(required_days(DAY, 1, CAL)[0], morning=40.0, after=40.0)
    assert w.check() == 1 and re.search("stop.*khác", capsys.readouterr().out)


@pytest.mark.parametrize("way", [1, -1])
@pytest.mark.parametrize("side,morning", [("BUY", 10.0), ("SELL", -10.0)])
def test_an_entry_far_from_the_replayed_price_is_found(w, capsys, side, morning, way):
    ran(w, morning, morning / 2)
    w.edit_log(lambda x: x | {"price": x["price"] + 2 * way} if x.get("event") == "fill" and x["side"] == side else x)
    assert w.check() == 1 and re.search(r"giá vào 1\d{3},\d lệch [12],\d điểm", capsys.readouterr().out)


@pytest.mark.parametrize("after,why,worse,found", [(5.0, "chiến lược thoát", 2, True), (5.0, "chiến lược thoát", -2, True),
                                                   (-60.0, "chạm stop", 3, True), (-60.0, "chạm stop", -2, False)])
@pytest.mark.parametrize("side,way", [("SELL", 1), ("BUY", -1)])
def test_an_exit_far_from_the_replayed_price_is_found(w, capsys, side, way, after, why, worse, found):
    """`side`: chiều của lệnh đóng. Bot ra TỐT hơn ở stop là chuyện thường: phát lại khớp stop ở giá xấu nhất của nến."""
    ran(w, 10.0 * way, after * way)
    w.edit_log(lambda x: x | {"price": x["price"] - worse * way} if x.get("event") == "fill" and x["side"] == side else x)
    assert w.check() == found
    out = capsys.readouterr().out
    assert why in out and bool(re.search(r"giá ra 1\d{3},\d lệch [123],\d điểm", out)) == found


def test_a_stop_in_the_same_minute_agrees(w, capsys):
    """Phát lại khớp stop ở cực trị nến, bot khớp ngay khi giá chạm: giá khác nhau là bình thường, phút thì phải giống."""
    ran(w, 10.0, -60.0)
    assert w.check() == 0 and re.search("KHỚP.*stop", capsys.readouterr().out)


def test_no_profit_or_loss_is_shown(w, capsys):
    """Công cụ này tìm lỗi kỹ thuật, không để xem chiến lược lãi hay lỗ: không in cả giá của bản phát lại."""
    w.put(DAY, morning=10.0, after=-60.0)
    Bot(w, DAY).play(until=time(11, 35))
    w.check()
    out = capsys.readouterr()
    assert "LỆCH" in out.out and not re.search("P&L|VNĐ|lãi|lỗ |phí|@|17\\d\\d|16\\d\\d", out.out + out.err)


def renamed(w, title, day=DAY):
    f = w.logs / f"bot_{day}.jsonl"
    f.write_text(f.read_text(encoding="utf-8").replace("Đà sáng → chiều (#3)", title), encoding="utf-8")


def test_each_session_uses_the_strategy_the_bot_ran_that_day(w, capsys):
    """Tên lấy từ tin khởi động; chiến lược không có TITLE thì runner ghi tên lớp."""
    ran(w)
    renamed(w, "Đà cuối phiên (#9)")
    assert w.check() == 1 and re.search("bot có tín hiệu LONG ở nến 13:00 mà phát lại không có", capsys.readouterr().out)
    f = w.logs / f"bot_{DAY}.jsonl"
    f.write_text(f.read_text(encoding="utf-8").replace("Đà cuối phiên (#9)", "OpeningRangeBreakout"), encoding="utf-8")
    assert w.check() == 1 and "KHÔNG SO ĐƯỢC" not in capsys.readouterr().out


def test_a_day_without_a_run_uses_the_run_before_it(w, capsys):
    """Đổi chiến lược giữa chừng: phiên bot không chạy tính theo chiến lược đang dùng lúc đó. Trước lần chạy đầu tiên thì theo lần đầu tiên."""
    first, gap, second = date(2026, 12, 16), date(2026, 12, 17), date(2026, 12, 18)
    for day in (date(2026, 12, 15), first, gap, second, DAY):
        w.put(day, morning=1.0, after=5.0)
    for day in (first, second):
        Bot(w, day).play(until=time(9, 5))
    renamed(w, "Chiến lược sau", second)
    w.check("--from", "2026-12-15", "--to", str(DAY))
    words = dict(re.findall(r"^(\d\d)/12/2026 +(KHỚP|KHÔNG SO ĐƯỢC)", capsys.readouterr().out, re.M))
    assert words == {"15": "KHỚP", "16": "KHỚP", "17": "KHỚP", "18": "KHÔNG SO ĐƯỢC", "21": "KHÔNG SO ĐƯỢC"}


def test_what_cannot_be_compared_is_said_not_guessed(w, capsys):
    ran(w)
    lost = required_days(DAY, 5, CAL)[0]
    for f in w.dirs[0].rglob(f"{lost}.parquet"):
        f.unlink()
    assert w.check() == 0
    assert re.search(f"21/12/2026 +KHÔNG SO ĐƯỢC.*{lost}", out := capsys.readouterr().out) and "1 không so được" in out
    renamed(w, "Chiến lược đã bỏ")
    assert w.check() == 0 and re.search("KHÔNG SO ĐƯỢC.*«Chiến lược đã bỏ»", capsys.readouterr().out)
    renamed(w, "")
    f = w.logs / f"bot_{DAY}.jsonl"
    f.write_text("\n".join(x for x in f.read_text(encoding="utf-8").splitlines() if "khởi động" not in x) + "\n", encoding="utf-8")
    assert w.check() == 0 and re.search("KHÔNG SO ĐƯỢC.*chiến lược nào", capsys.readouterr().out)


def test_a_day_without_bars_cannot_be_compared(w, capsys):
    ran(w)
    for f in w.dirs[0].rglob(f"{DAY}.parquet"):
        f.unlink()
    assert w.check() == 0 and re.search("KHÔNG SO ĐƯỢC.*chưa có nến", capsys.readouterr().out)


def test_the_recorder_bars_of_the_day_come_first(w, capsys):
    """Bot dựng nến từ chính luồng tick mà recorder ghi; nến sở của phiên đó chỉ dùng khi không có nến recorder."""
    ran(w)
    seen = w.bars[DAY]
    w.put(DAY, morning=-10.0, after=5.0)
    assert w.check() == 1
    out = capsys.readouterr().out                          # cùng nến mà ngược chiều là hai tín hiệu khác nhau
    assert "bot có tín hiệu LONG ở nến 13:00 mà phát lại không có" in out and "phát lại có tín hiệu SHORT ở nến 13:00 mà bot không có" in out
    write_bars(seen, w.dirs[1], DAY, source="dnse")
    assert w.check() == 0


@pytest.mark.parametrize("args,now,listed", [((), datetime(2026, 12, 21, 14, 44), ["18"]), ((), datetime(2026, 12, 21, 14, 45), ["18", "21"]),
                                             (("--to", "2026-12-25"), datetime(2026, 12, 21, 10), ["18"]), (("--to", "2026-12-18"), datetime(2026, 12, 24, 16), ["18"]),
                                             (("--from", "2026-12-21"), datetime(2026, 12, 21, 16), ["21"]), (("--from", "2026-12-17"), datetime(2026, 12, 21, 16), ["17", "18", "21"])])
def test_which_sessions_are_compared(w, capsys, args, now, listed):
    """Từ phiên đầu tiên có log tới phiên gần nhất đã xong, không có thứ Bảy, Chủ nhật."""
    for day in (date(2026, 12, 18), DAY):
        w.put(day, morning=1.0, after=5.0)
        Bot(w, day).play(until=time(9, 5))
    w.put(date(2026, 12, 17), morning=1.0, after=5.0)
    assert P.main([*args], settings=w.settings, now=now, calendar=CAL) == 0
    out = capsys.readouterr().out
    assert re.findall(r"^(\d\d)/12/2026", out, re.M) == listed and f"{len(listed)} phiên: {len(listed)} khớp" in out


@pytest.mark.parametrize("args", [("--from", "2026-12-25"), ("--to", "2026-12-18"), ("--from", "2026-12-24")])
def test_a_range_without_a_finished_session_is_not_an_agreement(w, capsys, args):
    ran(w)
    assert P.main([*args], settings=w.settings, now=datetime(2026, 12, 24, 10), calendar=CAL) == 2
    out = capsys.readouterr()
    assert "không có phiên nào đã xong" in out.err and not out.out


def test_no_logs_at_all(w, capsys):
    assert P.main([], settings=w.settings, now=datetime(2026, 12, 24, 16), calendar=CAL) == 2 and "không có log" in capsys.readouterr().err


def test_output_survives_a_windows_pipe():
    """Đổi hướng ra file trên Windows dùng bảng mã cũ, không có chữ "Đ", "→": lệnh chết giữa chừng. Kho này không có log nên dừng ở câu báo đầu tiên."""
    root = Path(P.__file__).resolve().parents[1]
    p = subprocess.run([sys.executable, "scripts/paper_check.py", "--help"], cwd=root, capture_output=True, timeout=60,
                       env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"})
    assert p.returncode == 0 and "mặc định: phiên đầu tiên có log" in p.stdout.decode("utf-8"), p.stderr.decode("utf-8", "replace")


def test_a_broken_line_in_the_log_is_ignored(w, capsys):
    ran(w)
    with open(w.logs / f"bot_{DAY}.jsonl", "a", encoding="utf-8") as h:
        h.write('{"event": "fill", "symbol"\n')
    log_event(logging.getLogger("x"), "fill")
    assert w.check() == 0
