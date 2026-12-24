"""Khuôn vào/ra chung (strategy/template.py): ý chỉ viết hàm tín hiệu và bốn số, mọi thứ còn lại nằm ở khuôn."""
import math
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest

from backtest.exam import bars, fake, purity, room
from backtest.exam.rules import RULES
from core.models import Bar, SignalAction
from core.settings import load_settings
from strategy.base import StrategyContext, history_days
from strategy.template import Template
from tests.exam_tools import CAL, local, sessions
from tests.test_exam_room import repo_settings

LONG, SHORT, EXIT = SignalAction.ENTER_LONG, SignalAction.ENTER_SHORT, SignalAction.EXIT
DAY, PRICE, ADR = date(2026, 9, 9), 1000.0, 20.0
MINUTES = [t for t in ((datetime(2026, 9, 9, 9) + timedelta(minutes=i)).time() for i in range(330)) if not time(11, 30) <= t < time(13)]


@dataclass
class Idea(Template):
    """Tín hiệu đọc từ một bảng cho sẵn: nến thứ i của ngày ⇒ `values[i]`."""
    side: int = 1
    threshold: float = 0.5
    hold: int = 3
    stop_adr: float = 0.4
    values: tuple = ()

    def signal(self, today, history, adr):
        return self.values[len(today) - 1]


def past(day: date = DAY, n: int = 10, spread: float = ADR) -> tuple[Bar, ...]:
    """`n` phiên liền trước, phiên nào cũng có biên độ `spread`."""
    return tuple(Bar("VN30F", datetime.combine(day - timedelta(days=i), time(9)), PRICE, PRICE + spread, PRICE, PRICE, 0, 60, False)
                 for i in range(n, 0, -1))


def walk(idea, values, day=DAY, history=None, net=0, stopped=(), late=0):
    """Cho ý đi qua một ngày, trả về [(giờ ra tín hiệu, lệnh, stop)]. Lệnh khớp ở nến sau; `stopped` là các nến mà stop bị chạm; `late` là số
    nến đầu ngày không có."""
    idea.values, today, out, after = tuple(values), [], [], None
    for i, t in enumerate(MINUTES[late:late + len(values)]):
        net, after = (net if after is None else after), None
        if i in stopped:
            net = 0
        today.append(Bar("VN30F", datetime.combine(day, t), PRICE, PRICE, PRICE, PRICE, 0, 60, False))
        for s in idea.on_bar(today[-1], StrategyContext(net, None, tuple(today), past(day) if history is None else history)):
            assert s.ts == today[-1].start + timedelta(minutes=1) and s.symbol == "VN30F" and s.qty == 1
            assert s.take_profit is None and not s.take_profits                         # khuôn không có chốt lời
            out.append((f"{s.ts:%H:%M}", s.action, s.stop_loss))
            after = {LONG: 1, SHORT: -1, EXIT: 0}[s.action]
    return out


class TestEntry:
    @pytest.mark.parametrize("side,value,action,stop", [(1, 0.5, LONG, 992.0), (1, -0.5, SHORT, 1008.0),
                                                        (-1, 0.5, SHORT, 1008.0), (-1, -0.5, LONG, 992.0)])
    def test_when_the_signal_reaches_the_threshold(self, side, value, action, stop):
        assert walk(Idea(side=side), [0.49, -0.49] * 10 + [value, 0]) == [("09:21", action, stop)]

    def test_a_minute_after_the_risk_manager_allows_one(self):
        """Vượt ngưỡng từ trước thì vào ngay khi được phép, chứ không bỏ lỡ. Đúng phút được phép thì chưa hỏi: nến chốt lúc 09:15:00 mà đồng hồ
        máy còn 09:14:59 thì lệnh bị từ chối, và khuôn đã tính đó là lần vượt của hôm nay."""
        first = datetime(2026, 9, 9, 9) + timedelta(minutes=load_settings().require("risk.no_entry_open_minutes") + 1)
        assert walk(Idea(), [0.9] * 17)[0][:2] == (f"{first:%H:%M}", LONG)

    def test_one_crossing_gives_one_trade(self):
        assert [x[:2] for x in walk(Idea(), [0.9] * 100)] == [("09:16", LONG), ("09:19", EXIT)]

    @pytest.mark.parametrize("gap,again,action", [([0.1], 0.9, LONG), ([None], 0.9, LONG), ([math.nan], 0.9, LONG), ([], -0.9, SHORT)])
    def test_a_new_crossing_gives_a_new_trade(self, gap, again, action):
        """Tụt xuống dưới ngưỡng, mất tín hiệu hay đổi chiều rồi vượt lại thì mới là lần khác."""
        got = walk(Idea(), [0.9] * 30 + gap + [again] * 10)
        assert got[2][:2] == (f"09:{31 + len(gap)}", action) and len(got) == 4

    def test_a_crossing_while_holding_is_skipped(self):
        """09:16 vào, giữ 20 nến; 09:25 tụt, 09:26 vượt lại và còn vượt khi đã thoát ⇒ không vào nữa. Vượt chiều kia cũng không đảo lệnh."""
        for back in (0.9, -0.9):
            got = walk(Idea(hold=20), [0.9] * 24 + [0.1] + [back] * 40)
            assert [x[:2] for x in got] == [("09:16", LONG), ("09:36", EXIT)]

    def test_the_signal_is_followed_even_on_the_bar_of_the_exit(self):
        """Tụt đúng ở nến báo thoát (09:19) rồi vượt lại ngay nến sau: vẫn là một lần vượt mới."""
        got = walk(Idea(), [0.9] * 18 + [0.1] + [0.9] * 10)
        assert [x[:2] for x in got] == [("09:16", LONG), ("09:19", EXIT), ("09:20", LONG), ("09:23", EXIT)]

    @pytest.mark.parametrize("nothing", [None, math.nan, 0, 0.0])
    def test_no_signal_no_trade(self, nothing):
        assert walk(Idea(), [nothing] * 60) == []

    def test_without_ten_sessions_of_history_it_stays_out(self):
        assert walk(Idea(), [0.9] * 60, history=past(n=9)) == []
        assert history_days(Idea()) == 10


class TestExit:
    def test_after_that_many_bars(self):
        for hold in (1, 5, 60):
            got = walk(Idea(hold=hold), [0] * 20 + [0.9] + [0] * 100)
            assert got[0][0] == "09:21" and got[1] == (f"{datetime(2026, 9, 9, 9, 21) + timedelta(minutes=hold):%H:%M}", EXIT, None)

    def test_the_lunch_break_does_not_count(self):
        got = walk(Idea(hold=20), [0] * 139 + [0.9] + [0] * 60)
        assert [x[0] for x in got] == ["11:20", "13:10"]

    def test_a_stopped_position_is_left_alone(self):
        """Stop đã đóng lệnh: không báo thoát nữa, và tín hiệu vẫn còn vượt ngưỡng thì cũng không vào lại."""
        assert len(walk(Idea(hold=20), [0.9] * 90, stopped=(18,))) == 1

    def test_it_keeps_asking_while_a_position_is_left(self):
        idea = Idea(hold=2)
        assert [x[:2] for x in walk(idea, [0] * 20 + [0.9] + [0] * 3)][-1] == ("09:23", EXIT)
        ctx = StrategyContext(1, None, tuple(Bar("VN30F", datetime.combine(DAY, t), PRICE, PRICE, PRICE, PRICE, 0, 60, False)
                                             for t in MINUTES[:24]), past())
        assert [s.action for s in idea.on_bar(ctx.bars_today[-1], ctx)] == [EXIT]

    def test_a_position_it_did_not_open_is_closed_early_never_late(self):
        """Bot khởi động lại giữa phiên thì khuôn không biết lệnh vào từ lúc nào: đếm từ đầu ngày."""
        assert walk(Idea(hold=5), [0] * 10, net=1)[0][:2] == ("09:05", EXIT)
        assert walk(Idea(hold=5), [0] * 10, net=-1, history=())[0][:2] == ("09:05", EXIT)       # kể cả khi hôm đó thiếu ADR10


class TestDays:
    def test_every_day_starts_clean(self):
        """Hôm trước đóng cửa khi tín hiệu còn vượt ngưỡng; hôm sau biên độ đã khác."""
        idea, next_day = Idea(hold=300), DAY + timedelta(days=1)
        walk(idea, [0.9] * 240)
        assert walk(idea, [0.9] * 20, day=next_day, history=past(next_day, spread=30)) == [("09:16", LONG, 988.0)]

    def test_nothing_is_carried_over_when_the_first_bars_are_missing(self):
        """Nến đầu ngày tới lúc 09:20 đã vượt ngưỡng như lúc đóng cửa hôm trước: vẫn là lần vượt của hôm nay."""
        idea, next_day = Idea(hold=300), DAY + timedelta(days=1)
        walk(idea, [0.9] * 240)
        assert [x[:2] for x in walk(idea, [0.9] * 5, day=next_day, late=20)] == [("09:21", LONG)]

    def test_the_time_of_yesterdays_entry_is_forgotten(self):
        idea = Idea(hold=5)
        walk(idea, [0] * 200 + [0.9] * 40)
        assert walk(idea, [0] * 10, day=DAY + timedelta(days=1), net=1)[0][:2] == ("09:05", EXIT)

    def test_heavy_work_is_done_once_a_morning(self):
        calls = []

        class Slow(Idea):
            def morning(self, history, adr):
                calls.append((len(history), adr))
                self.level = adr / 40

            def signal(self, today, history, adr):
                return self.level
        assert walk(Slow(), [None] * 20)[0][0] == "09:16"
        assert calls == [(10, ADR)]
        assert walk(Slow(), [None] * 20, history=past(n=9)) == [] and len(calls) == 1          # chưa có ADR10 thì không hỏi gì ý

    def test_a_morning_that_fails_means_no_trade_that_day_and_one_alarm(self):
        """Bot thật báo Telegram, bỏ qua nến mà ý báo lỗi rồi chạy tiếp: không được vào lệnh theo con số chưa tính xong, cũng không báo lại
        mỗi phút một lần tới hết ngày."""
        class Broken(Idea):
            fails: tuple = (DAY + timedelta(days=1),)

            def morning(self, history, adr):
                if self._today in self.fails:
                    raise ZeroDivisionError

        idea, alarms, out = Broken(values=(0.9,) * 60), 0, []
        for day in (DAY + timedelta(days=i) for i in range(3)):
            today = []
            for t in MINUTES[:40]:
                today.append(Bar("VN30F", datetime.combine(day, t), PRICE, PRICE, PRICE, PRICE, 0, 60, False))
                try:
                    out += idea.on_bar(today[-1], StrategyContext(0, None, tuple(today), past()))
                except ZeroDivisionError:
                    alarms += 1
        assert alarms == 1 and [f"{s.ts:%d %H:%M}" for s in out] == [f"{DAY.day + i:02d} 09:16" for i in (0, 2)]


class TestNumbers:
    @pytest.mark.parametrize("wrong", [{"side": 0}, {"side": 2}, {"side": 0.5}, {"threshold": 0}, {"threshold": -1}, {"threshold": math.nan},
                                       {"hold": 0}, {"hold": 2.5}, {"hold": math.inf}, {"hold": math.nan}, {"stop_adr": 0}, {"stop_adr": -0.4},
                                       {"stop_adr": math.inf}, {"history_days": 9}])
    def test_nonsense_is_refused(self, wrong):
        with pytest.raises(ValueError, match=next(iter(wrong))):
            Idea(**wrong)

    def test_the_stop_never_rounds_onto_the_price(self):
        assert walk(Idea(stop_adr=0.001), [0] * 20 + [0.9])[0][2] == 999.9
        assert walk(Idea(stop_adr=0.001), [0] * 20 + [-0.9])[0][2] == 1000.1


IDEA = '''"""Đà của giờ đầu.

Kiểu: đà trong ngày
Lý do: người mua đuổi cả buổi vì không muốn lỡ.
Nguồn: test
"""
from __future__ import annotations

from dataclasses import dataclass

from strategy.template import Template


@dataclass
class FirstHour(Template):
    side: int = 1
    threshold: float = 0.1
    hold: int = 60
    stop_adr: float = 0.4

    def signal(self, today, history, adr):
        if len(today) != 60:
            return None
        return (today[-1].close - today[0].open) / adr
'''


class TestInTheExam:
    """Ý viết bằng khuôn phải qua được bộ soát code và chạy được trong máy chấm."""

    def test_the_template_is_clean_and_leaves_room_for_the_idea(self):
        files = [Path("strategy") / f"{n}.py" for n in ("template", "indicators")]
        code = [(Path(__file__).resolve().parent.parent / f).read_bytes() for f in files]
        assert [purity.problems(c) for c in code] == [[], []]
        assert purity.MAX_CONSTANTS - sum(map(purity.constants, code)) >= 25

    def test_a_short_idea_is_clean(self):
        assert purity.problems(IDEA) == [] and purity.constants(IDEA) <= 15

    def test_another_signal_is_another_rule_and_other_numbers_are_not(self):
        assert purity.skeleton(IDEA) == purity.skeleton(IDEA.replace("0.1", "0.3").replace("60", "90").replace("FirstHour", "X"))
        assert purity.skeleton(IDEA) == purity.skeleton(IDEA.replace("side: int = 1", "side: int = -1"))
        assert purity.skeleton(IDEA) != purity.skeleton(IDEA.replace("today[0].open", "history[-1].close"))

    def test_the_engine_holds_a_position_for_exactly_that_long(self, tmp_path):
        days, space = sessions(date(2025, 9, 1), date(2025, 10, 31)), {}
        fake.write_store(tmp_path, days, seed=5)
        exec(compile(IDEA, "y.py", "exec", dont_inherit=True), space)
        got = room.play(local(space["FirstHour"]), bars.load(tmp_path, days[0], days[-1], CAL, "research"),
                        room.exam_settings(repo_settings()), CAL, replace(RULES, last_day=days[-1]))
        held = [t.exit_ts - t.entry_ts for t in got.trades]
        assert len(held) >= 20 and {t.entry_ts.time().replace(second=0, microsecond=0) for t in got.trades} == {time(10)}
        assert sum(abs(h - timedelta(minutes=60)) < timedelta(seconds=1) for h in held) >= 10
        assert max(held) < timedelta(minutes=60, seconds=1)
