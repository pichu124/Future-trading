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

import numpy as np
import pytest

from backtest.robustness import with_overrides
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
from strategy.baseline_orb import OpeningRangeBreakout
from strategy.morning_momentum import MorningMomentum
from tests.exam_tools import CAL
from tests.test_runner import FakeFeed, FakeLock, switched_on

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

    def __init__(self, w, day, start=time(8, 40), strategy=MorningMomentum, **risk):
        self.w, self.day, self.clock = w, day, FakeClock(datetime.combine(day, start))
        self.mclock = MarketClock.from_settings(w.settings, clock=self.clock, calendar=CAL)
        self.risk = RiskManager.from_settings(with_overrides(w.settings, {f"risk.{k}": v for k, v in risk.items()}), self.mclock, kill_file=w.tmp / "KILL")
        self.broker = PaperBroker.from_settings(w.settings, self.clock, name=self.risk.limits.primary_broker, session=self.mclock)
        self.feed, self.state = FakeFeed(), AccountState()
        self.handler = DailyJsonlHandler(w.logs, clock=self.clock)
        self.handler.addFilter(self._stamp)
        self.log = logging.getLogger()
        self.log.addHandler(self.handler)
        self.log.setLevel(logging.INFO)
        self.runner = Runner(settings=w.settings, strategy=strategy.from_settings(w.settings), strategy_file=switched_on(w.tmp), feed=self.feed,
                             broker=self.broker, market_clock=self.mclock, risk=self.risk,
                             state=self.state, lock=FakeLock(), notify=lambda text: None, state_path=w.tmp / "state.json", config=RunnerConfig(),
                             mode="paper@may", today_bars_loader=lambda day, sym: [("recorder", lambda: w.bars[day])],
                             history_loader=lambda today: load_live_history(w.dirs, today, 10, CAL, self.mclock.trading_contract))
        # một vòng lặp cho cả phiên, như bot thật: Windows tốn cổng mạng cho mỗi vòng lặp, mở lại từng tick thì vài chục test là hết cổng và treo
        self.loop = asyncio.Runner()
        assert self.loop.run(self.runner.startup()) is None

    def _stamp(self, record):
        record.created = self.clock.now().replace(tzinfo=VN_TZ).timestamp()
        return True

    def tick(self, at, symbol, px):
        self.clock.set(at)
        self.feed.emit(Tick(symbol, at, last=px, last_qty=1, bid=round(px - 0.1, 1), ask=round(px + 0.1, 1)))
        return self.step()

    def step(self):
        return self.loop.run(self.runner.step())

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
            assert self.step() == 0
        self.stop()

    def stop(self):
        self.loop.close()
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
        self.keep(day, session(day, contracts.trading_contract(day, CAL, 1), **kw))
        for s in symbols:
            write_bars(session(day, s, **kw), self.dirs[0] / s if where == "history" else self.dirs[1], day, source="test")

    def keep(self, day, bars):
        """Nến của hợp đồng bot giao dịch hôm đó: vừa là thứ bot thấy, vừa là nến sở lưu lại."""
        self.bars[day] = bars
        write_bars(bars, self.dirs[0] / bars[0].symbol, day, source="test")

    def only_recorder(self, *cuts, day=DAY):
        """Phiên này chỉ còn nến recorder, thiếu các khoảng [từ, đến)."""
        for f in self.dirs[0].rglob(f"{day}.parquet"):
            f.unlink()
        write_bars([b for b in self.bars[day] if not any(a <= b.start.time() < z for a, z in cuts)], self.dirs[1], day, source="dnse")

    def path(self, *points, day=DAY):
        """Phiên đi thẳng qua các điểm (giờ, giá), kể cả nến khớp ATC 14:45 nếu có điểm ở đó."""
        symbol, out = contracts.trading_contract(day, CAL, 1), []
        for t in [*minutes(day, time(9), time(11, 30)), *minutes(day, time(13), time(14, 30)), datetime.combine(day, time(14, 45))]:
            o, c = (round(float(np.interp(x.timestamp(), [datetime.combine(day, a).timestamp() for a, _ in points], [px for _, px in points])), 1)
                    for x in (t, t + timedelta(minutes=1)))
            out.append(Bar(symbol, t, o, round(max(o, c) + 0.3, 1), round(min(o, c) - 0.3, 1), c, 10, 60, True))
        self.keep(day, out if points[-1][0] > time(14, 45) else out[:-1])

    def edit_log(self, change, day=DAY):
        """Sửa log đã ghi, từng sự kiện một; `change` trả None thì bỏ dòng đó."""
        f = self.logs / f"bot_{day}.jsonl"
        rows = [change(json.loads(x)) for x in f.read_text(encoding="utf-8").splitlines()]
        f.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows if x), encoding="utf-8")

    def add_to_log(self, at, msg):
        with open(self.logs / f"bot_{DAY}.jsonl", "a", encoding="utf-8") as h:
            h.write(json.dumps({"ts": f"{DAY}T{at}.000+07:00", "level": "INFO", "logger": "live.runner", "event": "notify", "msg": f"runner: {msg}"},
                               ensure_ascii=False) + "\n")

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


@pytest.mark.parametrize("why", ["🛑 Chiến lược đang bị khoá từ 10:31 18/12/2026 — KHÔNG giao dịch. Đã tụt 200 điểm", "🚨 Thiếu lịch sử: VN30F2701/2026-12-18"])
def test_a_day_the_bot_refused_to_start_quotes_its_reason(w, capsys, why):
    """Bị khoá, chưa bật, thiếu lịch sử: bot báo rồi tự thoát ngay lúc 08:40, xa giờ có tín hiệu."""
    before = CAL.previous_trading_day(DAY)
    Bot(w, before).play()
    w.put(DAY, morning=10.0, after=5.0)
    w.add_to_log("08:40:03", why)
    assert w.check() == 1
    out = capsys.readouterr().out
    assert "phát lại có tín hiệu LONG ở nến 13:00" in out and "log của bot dừng ở 08:40:03" in out and f"bot báo: {why}" in out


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
            bot.step()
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


EXPIRY = date(2026, 12, 17)


def test_a_signal_that_risk_refuses_on_both_sides_agrees(w, capsys):
    """Ngày đáo hạn chiến lược vẫn có tín hiệu, luật rủi ro chặn ở cả hai bên: bot làm đúng."""
    w.put(EXPIRY, morning=10.0, after=5.0)
    Bot(w, EXPIRY).play()
    assert '"action": "ENTER_LONG"' in (w.logs / f"bot_{EXPIRY}.jsonl").read_text(encoding="utf-8")
    assert w.check("--to", str(EXPIRY)) == 0 and re.search(r"17/12/2026 +KHỚP +không có lệnh", capsys.readouterr().out)


def test_an_entry_that_the_rules_should_have_stopped_is_found(w, capsys):
    """Bộ đếm hay giới hạn của bot hỏng thì tín hiệu hai bên vẫn y nhau, chỉ có lệnh là không."""
    w.put(EXPIRY, morning=10.0, after=5.0)
    Bot(w, EXPIRY, trade_on_expiry_day=True).play()
    assert w.check("--to", str(EXPIRY)) == 1
    out = capsys.readouterr().out
    assert re.search(r"17/12/2026 +LỆCH +LONG 13:01", out) and re.search(r"bot vào LONG lúc 13:01:\d\d mà phát lại không vào", out)


def test_an_order_sent_the_wrong_way_is_found(w, capsys):
    ran(w)
    w.edit_log(lambda x: x | {"side": {"BUY": "SELL", "SELL": "BUY"}[x["side"]]} if x.get("event") == "fill" else x)
    assert w.check() == 1 and re.search("bot vào SHORT lúc 13:01:.*tín hiệu là LONG", capsys.readouterr().out)


def test_an_entry_without_any_signal_is_found(w, capsys):
    ran(w)
    w.edit_log(lambda x: None if x.get("event") == "signal" and x["action"].startswith("ENTER") else x)
    assert w.check() == 1 and re.search(r"bot vào LONG lúc 13:01:\d\d mà không có tín hiệu nào", capsys.readouterr().out)


@pytest.mark.parametrize("wrong", [{"symbol": "VN30F2702"}, {"qty": 3}])
def test_the_wrong_contract_or_size_is_found(w, capsys, wrong):
    """Quanh ngày roll giá hai hợp đồng có khi chỉ cách nhau vài phần mười điểm: so giá không đủ thấy."""
    ran(w)
    w.edit_log(lambda x: x | wrong if x.get("event") == "fill" else x)
    assert w.check() == 1
    qty, symbol = wrong.get("qty", 1), wrong.get("symbol", "VN30F2701")
    assert f"bot vào {qty} hợp đồng {symbol}, phát lại vào 1 hợp đồng VN30F2701" in capsys.readouterr().out


def test_an_entry_that_came_late_is_called_late(w, capsys):
    """Tiến trình treo vài phút rồi mới vào: đừng nói là không có lệnh khớp."""
    ran(w)
    w.edit_log(lambda x: x | {"fill_ts": x["fill_ts"].replace("T13:01", "T13:06")} if x.get("event") == "fill" else x)
    w.add_to_log("13:05:30", "⚠️ Tiến trình bị treo 270 giây")
    assert w.check() == 1
    out = capsys.readouterr().out
    assert re.search(r"bot vào lúc 13:06:\d\d, phát lại vào lúc 13:01:\d\d\n +bot báo: .*treo 270 giây", out)
    assert "không có lệnh khớp" not in out and "không vào" not in out


def test_a_decision_made_one_bar_later_is_the_same_decision(w, capsys):
    """Phút 13:00 bot không nhận được tick nào thì nó quyết ở nến 13:01, còn nến lưu lại thì có đủ cả hai."""
    ran(w)
    w.edit_log(lambda x: {k: v.replace("T13:01", "T13:02").replace("T13:00", "T13:01") if k in ("bar", "fill_ts") else v for k, v in x.items()}
               if x.get("event") in ("signal", "fill") else x)
    assert w.check() == 0 and re.search("KHỚP +LONG 13:02", capsys.readouterr().out)


def test_two_entries_a_minute_apart_keep_their_own_signals(w, capsys):
    """Vượt đỉnh biên độ, dính stop ngay phút sau, rồi vào ngược lại."""
    w.path((time(9), 1706), (time(9, 7), 1710), (time(9, 15), 1705), (time(9, 23), 1709), (time(9, 25), 1711), (time(9, 26), 1704), (time(9, 40), 1701), (time(14, 30), 1700))
    Bot(w, DAY, strategy=OpeningRangeBreakout, max_daily_loss_points=50).play()
    w.settings = with_overrides(w.settings, {"risk.max_daily_loss_points": 50})
    assert w.check() == 0
    assert re.search(r"KHỚP +LONG 09:25:\d\d @\d+,\d → 09:25:\d\d .*SHORT 09:26:\d\d @", capsys.readouterr().out)


def test_a_second_trade_without_its_own_signal_is_found(w, capsys):
    """Lệnh đầu là SHORT đúng tín hiệu, lệnh sau là LONG không của ai."""
    ran(w, -10.0, -5.0)
    out = [x for x in map(json.loads, (w.logs / f"bot_{DAY}.jsonl").read_text(encoding="utf-8").splitlines()) if x.get("event") == "fill"]
    with open(w.logs / f"bot_{DAY}.jsonl", "a", encoding="utf-8") as h:
        for x, at in zip(out, ("14:22:01", "14:23:01")):
            h.write(json.dumps(x | {"fill_ts": f"{DAY}T{at}", "client_order_id": at, "side": {"BUY": "SELL", "SELL": "BUY"}[x["side"]]}) + "\n")
    assert w.check() == 1
    out = capsys.readouterr().out
    assert "bot vào LONG lúc 14:22:01 mà không có tín hiệu nào" in out and out.count("    - ") == 1


def test_a_clock_a_few_seconds_behind_does_not_part_an_entry_from_its_signal(w, capsys):
    """Đồng hồ máy chậm vài giây so với giờ của nến: lệnh khớp lúc 13:00:57 cho nến 13:00."""
    ran(w)
    w.edit_log(lambda x: x | {"fill_ts": f"{DAY}T13:00:57"} if x.get("event") == "fill" and "T13:01" in x["fill_ts"] else x)
    assert w.check() == 0 and re.search("KHỚP +LONG 13:00:57", capsys.readouterr().out)


def test_a_restart_while_holding_does_not_mix_two_runs(w, capsys):
    """Broker giấy chạy lại từ con số 0: vị thế của lần chạy trước mất, lệnh của lần chạy sau không phải là lệnh đóng nó."""
    w.path((time(9), 1700), (time(9, 7), 1710), (time(9, 15), 1701), (time(9, 24), 1710), (time(9, 25), 1710.7), (time(9, 26), 1710), (time(9, 40), 1710),
           (time(10), 1690), (time(14, 30), 1689))                  # vượt biên độ đầu phiên đúng một nến lúc 9:24, gãy đáy biên độ gần 10:00
    Bot(w, DAY, strategy=OpeningRangeBreakout).play(until=time(9, 30))
    Bot(w, DAY, start=time(9, 32), strategy=OpeningRangeBreakout).play(after=time(9, 32))
    assert w.check() == 1
    out = capsys.readouterr().out
    assert re.search(r"LỆCH .*SHORT 09:\d\d:\d\d @\d+,\d → \d\d", out) and re.search(r"LONG 09:\d\d:\d\d @\d+,\d → chưa đóng", out) and "(entry)" not in out
    assert re.search(r"bot còn giữ vị thế LONG 09:\d\d:\d\d khi tắt", out) and "không có lệnh khớp" not in out
    f = w.logs / f"bot_{DAY}.jsonl"                        # chạy thật thì vị thế còn trên broker: lệnh ngược chiều sau đó đúng là lệnh đóng nó
    f.write_text(f.read_text(encoding="utf-8").replace("paper@", "live@"), encoding="utf-8")
    assert w.check() == 1 and re.search(r"LONG 09:\d\d:\d\d @\d+,\d → 09:\d\d", capsys.readouterr().out)


def test_bars_that_end_at_the_minute_everything_is_closed(w, capsys):
    """Nến lưu dừng ở 14:25 là vừa đủ: bản phát lại vẫn đóng được vị thế, không để nó mở qua cuối phiên."""
    w.path((time(9), 1700), (time(9, 7), 1710), (time(9, 15), 1701), (time(9, 24), 1709), (time(9, 40), 1714), (time(14, 30), 1715))
    Bot(w, DAY, strategy=OpeningRangeBreakout).play()
    assert w.check() == 0
    w.only_recorder((time(14, 26), time(15)))
    assert w.check() == 0 and re.search(r"KHỚP +LONG 09:\d\d:\d\d @\d+,\d → 14:25:\d\d .*bot đóng hết", capsys.readouterr().out)


def test_the_closing_auction_is_not_shown_to_the_replay(w, capsys):
    """Bot tự tắt lúc 14:45:00, trước giá ATC. Nến 14:45 có trong nến lưu, nhưng bot không bao giờ thấy nó."""
    w.path((time(9), 1700), (time(14, 44), 1700), (time(14, 46), 1720))
    Bot(w, DAY, strategy=OpeningRangeBreakout).play()
    assert w.check() == 0 and re.search("KHỚP +không có lệnh", capsys.readouterr().out)


def test_the_reason_closest_to_the_exit_is_quoted(w, capsys):
    """Lúc giữ lệnh có nhiều cảnh báo nhỏ: phải hiện lý do bị đóng, không phải bốn chuyện vặt đầu tiên."""
    w.put(DAY, morning=10.0, after=5.0)
    bot = Bot(w, DAY)

    def day(at):
        if at.second == 0 and at.minute % 10 == 0 and time(13, 5) < at.time() < time(14):
            log_event(logging.getLogger("x"), "exec_note", level=logging.WARNING, detail=f"feed im {at:%M} giây")
        if at.time() > time(14, 5) and bot.state.kill_reason is None:
            bot.risk.kill(bot.state, "broker dnse mất kết nối 13 s")
    bot.play(each=day)
    assert w.check() == 1
    out = capsys.readouterr().out
    assert "feed im 50 giây" in out and "mất kết nối 13 s" in out and "feed im 10 giây" not in out


def test_trying_another_strategy_after_the_close_changes_nothing(w, capsys):
    ran(w)
    w.add_to_log("15:05:01", f"🤖 Runner paper@may khởi động {DAY} 15:05:00 · chiến lược OpeningRangeBreakout")
    assert w.check() == 0 and "KHỚP  " in capsys.readouterr().out


def test_every_start_is_listed_not_blamed(w, capsys):
    """Bot mất dữ liệu đầu phiên nên không có tín hiệu lúc 13:01, chiều mới bị tắt rồi mở lại vì việc khác. Log không biết lúc 13:01 bot còn chạy hay không,
    nên chỉ kể các lần khởi động, không kết luận."""
    w.put(DAY, morning=10.0, after=5.0)
    bot = Bot(w, DAY)
    bot.play(after=time(9, 6), each=lambda at: (w.tmp / "KILL").touch() if at.time() > time(13, 40) else None)
    (w.tmp / "KILL").unlink()
    (w.tmp / "state.json").unlink(missing_ok=True)
    Bot(w, DAY, start=time(13, 42)).play(after=time(13, 42))
    assert w.check() == 1
    out = capsys.readouterr().out
    assert re.search("phát lại có tín hiệu LONG ở nến 13:00 mà bot không có\n +bot khởi động lúc 08:40:00, 13:42:00\n", out)


def test_one_unreadable_file_does_not_hide_the_other_sessions(w, capsys):
    before = CAL.previous_trading_day(DAY)
    w.put(before, morning=1.0, after=5.0)
    Bot(w, before).play()
    ran(w)
    (w.dirs[1]).mkdir(parents=True, exist_ok=True)
    (w.dirs[1] / f"{DAY}.parquet").write_bytes(b"\0" * 4000)
    assert w.check("--from", str(before), "--to", str(DAY)) == 0
    out = capsys.readouterr().out
    assert re.search(f"{before:%d/%m/%Y} +KHỚP", out) and re.search(rf"21/12/2026 +KHÔNG SO ĐƯỢC.*{DAY}\.parquet", out) and "1 không so được" in out


def test_a_setting_that_is_gone_does_not_hide_the_other_sessions(w, capsys):
    ran(w)
    cfg = {k: v for k, v in w.settings._data["strategy"].items() if k != "morning_momentum"}
    w.settings = Settings({**w.settings._data, "strategy": cfg})
    assert w.check() == 0 and re.search("KHÔNG SO ĐƯỢC.*morning_momentum", capsys.readouterr().out)


def test_a_position_left_open_is_said_even_without_bars(w, capsys):
    """Laptop tắt lúc 13:30 thì recorder cũng tắt. Thiếu nến không che được việc bot tắt khi đang giữ vị thế."""
    w.put(DAY, morning=10.0, after=5.0)
    Bot(w, DAY).play(until=time(13, 30))
    w.only_recorder((time(13, 30), time(15)))
    assert w.check() == 1
    out = capsys.readouterr().out
    assert re.search("LỆCH +LONG 13:01.*chưa đóng", out) and "bot còn giữ vị thế" in out and "thiếu nến 13:30–14:29" in out


def test_what_the_bot_did_is_shown_when_it_cannot_be_compared(w, capsys):
    ran(w)
    w.only_recorder((time(10), time(10, 30)))
    assert w.check() == 0 and re.search("KHÔNG SO ĐƯỢC +thiếu nến 10:00–10:29.*LONG 13:01:.*→ 14:20", capsys.readouterr().out)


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
    """Đổi chiến lược giữa chừng: phiên bot không chạy tính theo chiến lược đang dùng lúc đó."""
    first, gap, second = date(2026, 12, 16), date(2026, 12, 17), date(2026, 12, 18)
    for day in (first, gap, second, DAY):
        w.put(day, morning=1.0, after=5.0)
    for day in (first, second):
        Bot(w, day).play(until=time(9, 5))
    renamed(w, "Chiến lược sau", second)
    w.check("--to", str(DAY))
    words = dict(re.findall(r"^(\d\d)/12/2026 +(KHỚP|KHÔNG SO ĐƯỢC)", capsys.readouterr().out, re.M))
    assert words == {"16": "KHỚP", "17": "KHỚP", "18": "KHÔNG SO ĐƯỢC", "21": "KHÔNG SO ĐƯỢC"}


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
                                             (("--from", "2026-12-21"), datetime(2026, 12, 21, 16), ["21"]), (("--from", "2026-01-05"), datetime(2026, 12, 21, 16), ["18", "21"])])
def test_which_sessions_are_compared(w, capsys, args, now, listed):
    """Từ phiên đầu tiên có log tới phiên gần nhất đã xong, không có thứ Bảy, Chủ nhật. Trước đó không có gì để so, mà lại có quãng ngày để dành."""
    for day in (date(2026, 12, 18), DAY):
        w.put(day, morning=1.0, after=5.0)
        Bot(w, day).play(until=time(9, 5))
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
    with open(w.logs / f"bot_{DAY}.jsonl", "ab") as h:
        h.write('{"event": "fill", "symbol"\n{"event": "notify", "msg": "đ'.encode("utf-8")[:-1] + b"\n")      # mất điện giữa một chữ có dấu
    log_event(logging.getLogger("x"), "fill")
    assert w.check() == 0
