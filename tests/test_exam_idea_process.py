"""Code của ý chạy trong tiến trình riêng: máy chấm chỉ nhận chữ JSON, nên ý không sửa được giá, mã thoát hay điểm số."""
import copy
import itertools
import shutil
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from backtest.exam import bars as B
from backtest.exam import fake, idea_process, purity, room
from backtest.exam.idea_process import IdeaDied, IdeaFault, NotStarted
from core.calendar import TradingCalendar
from core.models import Bar, SignalAction
from core.settings import Settings, load_settings
from strategy.base import StrategyContext
from tests.exam_idea import FirstHour
from tests.exam_tools import local

REPO = Path(__file__).resolve().parent.parent
CAL = TradingCalendar.default()
FIRST, LAST = date(2021, 12, 13), date(2022, 1, 14)
SETTINGS = Settings({**copy.deepcopy(load_settings().raw), "exam": {"fill_cost": "measured", "stop_fill": 0.5}})
IDEA = (REPO / "tests" / "exam_idea.py").read_text(encoding="utf-8")
BAR = Bar("VN30F2201", datetime(2022, 1, 5, 9, 30), 1500.0, 1501.0, 1499.0, 1500.5, 0, 60, False)
NEXT_DAY = Bar("VN30F2201", datetime(2022, 1, 6, 9, 0), 1500.0, 1501.0, 1499.0, 1500.5, 0, 60, False)
FLAT, LATER = StrategyContext(0, None, (BAR,)), StrategyContext(0, None, (BAR, BAR))


@pytest.fixture(scope="module")
def tree(tmp_path_factory):
    """Bản chép tối thiểu để tiến trình của ý chạy: `strategy/`, `core/` và chính file chạy ý."""
    root = tmp_path_factory.mktemp("cay")
    for d in ("core", "strategy", "utils", "config"):
        shutil.copytree(REPO / d, root / d, ignore=shutil.ignore_patterns("__pycache__"))
    (root / "backtest/exam").mkdir(parents=True)
    shutil.copy(REPO / "backtest/exam/idea_process.py", root / "backtest/exam/")
    (root / "strategy/mau.py").write_text(IDEA, encoding="utf-8")
    return root


_NAMES = (f"y_{i}" for i in itertools.count())


@pytest.fixture
def start(tree):
    """start(thân của on_bar, đầu file, lệnh trong __init__) → cửa vào một ý viết tại chỗ."""
    def make(on_bar="return []", top="", init="pass"):
        name = next(_NAMES)
        body = "\n        ".join(on_bar.splitlines())
        (tree / "strategy" / f"{name}.py").write_text(
            f"{top}\nfrom core.models import Bar, Signal, SignalAction\n\n\nclass Y:\n    def __init__(self):\n        self.n = 0\n        {init}\n\n"
            f"    def on_bar(self, bar, ctx):\n        self.n += 1\n        {body}\n", encoding="utf-8")
        return idea_process.start(tree, f"strategy.{name}:Y")
    return make


@pytest.fixture(scope="module")
def trending(tmp_path_factory):
    root = tmp_path_factory.mktemp("kho")
    days = [d for d in (FIRST + timedelta(days=i) for i in range((LAST - FIRST).days + 1)) if CAL.is_trading_day(d)]
    fake.write_store(root, days, seed=3, trend=2.0)
    return B.load(root, FIRST, LAST, CAL, "exam")


class TestSameAnswerAsInProcess:
    @pytest.mark.parametrize("sessions", [60, 3])                      # 3: tiến trình bị thay nhiều lần giữa chừng
    def test_every_trade_is_the_same(self, tree, trending, monkeypatch, sessions):
        monkeypatch.setattr(idea_process, "MAX_SESSIONS", sessions)
        cfg = room.exam_settings(SETTINGS)
        far = room.play(lambda: idea_process.start(tree, "strategy.mau:FirstHour"), trending, cfg, CAL)
        near = room.play(local(FirstHour), trending, cfg, CAL)
        assert len(near.trades) >= 8 and far.trades == near.trades and far.fingerprint() == near.fingerprint()

    def test_it_sees_everything_except_the_real_date_and_the_contract(self, start):
        """Đúng giá, giờ, thứ trong tuần, vị thế và khoảng cách giữa các ngày; còn ngày thì đã dời đi một số tuần."""
        seen = "raise ValueError(repr((bar, ctx.position_qty, ctx.avg_price, ctx.bars_today, ctx.history)))"
        second, before = replace(BAR, start=BAR.start + timedelta(minutes=1), close=1500.7), replace(BAR, start=BAR.start - timedelta(days=5))
        with start(f"if self.n < 2: return []\n{seen}") as idea:
            assert idea.history_days == 0 and idea.on_bar(BAR, StrategyContext(0, None, (BAR,), (before,))) == []
            with pytest.raises(IdeaFault) as e:
                idea.on_bar(second, StrategyContext(-1, 1500.3, (BAR, second), (before,)))
            back = idea._back
        a, b, c = (replace(x, symbol="VN30F", start=x.start - back) for x in (before, BAR, second))
        assert repr((c, -1, 1500.3, (b, c), (a,))) in str(e.value) and "2022" not in str(e.value) and "VN30F2" not in str(e.value)
        assert back > timedelta(days=3650) and back.days % 7 == 0

    def test_the_shift_follows_from_the_bars_themselves(self, start):
        """Cùng kho nến thì chấm lại ra đúng kết quả cũ; còn người viết ý không mở kho thi thì không biết nó dời bao nhiêu."""
        def shift(bar):
            with start() as idea:
                idea.on_bar(bar, StrategyContext(0, None, (bar,)))
                return idea._back
        assert shift(BAR) == shift(BAR) != shift(replace(BAR, close=1500.6))

    def test_a_table_of_remembered_days_finds_nothing(self, tree, trending):
        """Nhớ sẵn chiều của mọi ngày trong kho: ở sân tập hay phòng thi đều chỉ còn là luật nền."""
        cfg, last = room.exam_settings(SETTINGS), {b.start.date(): b.close for b in trending if b.start.hour == 14}
        first = {b.start.date(): b.open for b in reversed(trending)}
        table = {str(d): 1 if last[d] > first[d] else -1 for d in last}
        old = "        side = 1 if move > 0 else -1\n"
        cheat = IDEA.replace(old, f"        side = {table}.get(str(day), -1 if move > 0 else 1)\n")
        (tree / "strategy/thuoc.py").write_text(cheat, encoding="utf-8")
        (tree / "strategy/nen.py").write_text(IDEA.replace(old, "        side = -1 if move > 0 else 1\n"), encoding="utf-8")
        got, base = (room.play(lambda: idea_process.start(tree, f"strategy.{n}:FirstHour"), trending, cfg, CAL) for n in ("thuoc", "nen"))
        assert cheat != IDEA and len(base.trades) >= 8 and got.trades == base.trades

    def test_a_new_day_starts_a_new_list_and_history_is_kept_until_it_changes(self, start):
        with start("if bar.start.weekday() == 2 or len(ctx.bars_today) < 2: return []\nraise ValueError(f'{len(ctx.bars_today)} hôm nay, {len(ctx.history)} trước đó')") as idea:
            old, new = (BAR,), (BAR, BAR)
            idea.on_bar(BAR, StrategyContext(0, None, (BAR,), old))
            idea.on_bar(BAR, StrategyContext(0, None, (BAR, BAR), old))
            idea.on_bar(NEXT_DAY, StrategyContext(0, None, (NEXT_DAY,), new))
            with pytest.raises(IdeaFault, match="2 hôm nay, 2 trước đó"):
                idea.on_bar(NEXT_DAY, StrategyContext(0, None, (NEXT_DAY, NEXT_DAY), new))

    def test_it_is_built_again_every_morning_like_the_live_bot(self, start):
        """Đếm phiên từ lúc bắt đầu là cách tra "bảng thuộc lòng" mà không cần gọi tên ngày nào: mỗi sáng một đối tượng mới."""
        with start("if bar.start.weekday() == 3: raise ValueError(f'{self.n} nến')") as idea:
            idea.on_bar(BAR, FLAT), idea.on_bar(BAR, StrategyContext(0, None, (BAR, BAR)))
            with pytest.raises(IdeaFault, match="1 nến"):
                idea.on_bar(NEXT_DAY, StrategyContext(0, None, (NEXT_DAY,)))

    @pytest.mark.parametrize("code", [
        "KHO = []\n\nclass Y:\n    def dem(self):\n        KHO.append(1)\n        return len(KHO)",
        "class Y:\n    kho = []\n    def dem(self):\n        self.kho.append(1)\n        return len(self.kho)",
        "@dataclass\nclass Y:\n    so: object = field(default=itertools.count(1))\n    def dem(self):\n        return next(self.so)",
        "class Kho:\n    n = 0\n    def them(self):\n        self.n += 1\n        return self.n\n\n@dataclass\nclass Y:\n    kho: Kho = field(default=Kho())\n"
        "    def dem(self):\n        return self.kho.them()",
        "class Y:\n    n = 0\n    @classmethod\n    def dem(self):\n        self.n += 1\n        return self.n",
        "class Kho(Enum):\n    A = 1\n    def __init__(self, v):\n        self.nho = []\n\nclass Y:\n    def dem(self):\n        Kho.A.nho.append(1)\n        return len(Kho.A.nho)",
        "class Y:\n    n = 0\n    def dem(self):\n        self = Y\n        self.n += 1\n        return self.n",
        "class Y:\n    n = 0\n    def them(self):\n        self.n += 1\n        return self.n\n    def dem(self):\n        return Y.them(Y)",
        "from strategy.kho_chung import them\n\nclass Y:\n    def dem(self):\n        return them()",
    ], ids=["biến module", "biến lớp", "field(default=count())", "field(default=Kho())", "classmethod", "Enum", "self = Y", "Y.them(Y)", "file phụ"])
    def test_nothing_in_its_own_files_remembers_yesterday(self, tree, code):
        """Đếm được số phiên đã qua, cộng với thứ trong tuần, là tra được bảng thuộc lòng mà không cần gọi tên ngày nào."""
        (tree / "strategy/kho_chung.py").write_text("DEM = []\n\n\ndef them():\n    DEM.append(1)\n    return len(DEM)\n", encoding="utf-8")
        name = next(_NAMES)
        top = "import itertools\nfrom dataclasses import dataclass, field\nfrom enum import Enum\nfrom core.models import Signal, SignalAction\n\n"
        (tree / f"strategy/{name}.py").write_text(
            top + code + "\n    def on_bar(self, bar, ctx):\n        return [Signal(SignalAction.HOLD, None, bar.symbol, qty=self.dem())]\n", encoding="utf-8")
        with idea_process.start(tree, f"strategy.{name}:Y") as idea:
            days = [replace(BAR, start=BAR.start + timedelta(days=i)) for i in range(4)]
            assert [idea.on_bar(d, StrategyContext(0, None, (d,)))[0].qty for d in days] == [1, 1, 1, 1]
            assert idea.on_bar(days[3], StrategyContext(0, None, (days[3], days[3])))[0].qty == 2           # trong ngày thì nhớ được

    def test_the_allowed_library_works_after_the_files_are_locked(self, start):
        """Có hàm chỉ nạp phần còn lại của thư viện ở lần gọi đầu; lúc đó đọc file đã bị khoá, và ý thật thà bị báo là "mở file"."""
        top = ("from collections import Counter, OrderedDict, defaultdict, deque\nfrom dataclasses import dataclass, field\n"
               "from datetime import datetime, time, timedelta\nfrom enum import Enum, IntEnum\nfrom statistics import fmean, median, quantiles, stdev\n"
               "from typing import NamedTuple\n\n@dataclass(order=True, frozen=True)\nclass A:\n    x: float = 0.0\n    y: tuple = field(default=())\n\n"
               "class B(NamedTuple):\n    x: float\n\nclass C(IntEnum):\n    M = 1\n")
        day = ("Counter([1.0, 2.0, 2.0]).most_common(1)[0][0], Counter('ab').most_common(), datetime.strptime('09:15', '%H:%M').hour, "
               "time.fromisoformat('09:15').minute, f'{bar.start:%H:%M}', fmean([1, 2]), median([1, 2, 3]), stdev([1.0, 2.0]), quantiles([1, 2, 3])[1], "
               "sorted([A(2.0), A(1.0)])[0].x, B(1.0)._replace(x=2.0).x, C(1).name, repr(deque([1], 3)), max(defaultdict(int, {1: 2})), "
               "next(iter(OrderedDict(a=1))), str(timedelta(minutes=5)), round(-1.25, 1)")
        with start(f"return [] if ({day}) else 1", top=top) as idea:
            assert idea.on_bar(BAR, FLAT) == idea.on_bar(NEXT_DAY, StrategyContext(0, None, (NEXT_DAY,))) == []

    def test_the_context_is_still_what_the_idea_imports(self, start):
        with start("return [] if isinstance(ctx, StrategyContext) and isinstance(bar, Bar) else 1", top="from strategy.base import StrategyContext") as idea:
            assert idea.on_bar(BAR, FLAT) == idea.on_bar(NEXT_DAY, StrategyContext(0, None, (NEXT_DAY,))) == []

    def _processes(self, idea, first, n):
        """Tiến trình trả lời ở từng phiên trong `n` phiên kể từ nến `first`."""
        out = []
        for i in range(n):
            day = replace(first, start=first.start + timedelta(days=i))
            idea.on_bar(day, StrategyContext(0, None, (day,)))
            out.append(idea._p)
        return out

    @pytest.mark.parametrize("place,pin", [*((p, ".dem = 1") for p in ("math", "itertools", "Bar", "SignalAction", "SignalAction.HOLD", "type(SignalAction)",
                                                                       "type(ctx)", "mean", "Counter", "Counter.most_common", "Sequence", "Sequence[float]",
                                                                       "Strategy.on_bar", "type(field())", "type(linear_regression([0, 1], [0, 1]))",
                                                                       "annotations", "type(annotations)")),
                                           ("SignalAction._member_map_", "['dem'] = 1"), ("SignalAction._member_names_", "[:0] = ['dem']")])
    def test_what_it_pins_on_a_shared_object_is_found_the_next_morning(self, start, place, pin):
        """Module và lớp dùng chung không được nạp lại mỗi sáng: gắn thêm vào đó là nhớ qua đêm."""
        top = ("from __future__ import annotations\nimport itertools, math\nfrom collections import Counter\nfrom dataclasses import field\nfrom statistics import linear_regression, mean\n"
               "from typing import Sequence\nfrom strategy.base import Strategy")
        with start(f"self.kho = {place}\nself.kho{pin}", top=top) as idea:
            assert idea.on_bar(BAR, FLAT) == idea.on_bar(BAR, LATER) == []
            with pytest.raises(IdeaFault, match="nhớ qua đêm"):
                idea.on_bar(NEXT_DAY, StrategyContext(0, None, (NEXT_DAY,)))

    def test_every_module_an_idea_may_import_is_watched(self):
        assert {*idea_process.SHARED} == {*purity._IMPORTS} - {"__future__"} | {"strategy.base"}

    def test_what_it_hides_deeper_goes_with_the_process(self, start, monkeypatch):
        """Giấu sâu hơn trong thư viện Python thì không thấy được, nên cả tiến trình bị thay sau một số phiên."""
        monkeypatch.setattr(idea_process, "MAX_SESSIONS", 3)
        memory = dict(on_bar="kho = statistics.random.Random\nkho.n = getattr(kho, 'n', 0) + 1\nif kho.n > 3: raise ValueError(f'nhớ {kho.n} phiên')",
                      top="import statistics")
        with start(**memory) as idea:
            old = self._processes(idea, BAR, 10)
            assert all(p.poll() is not None for p in old if p is not old[-1]) and old[-1].poll() is None
        monkeypatch.setattr(idea_process, "MAX_SESSIONS", 60)
        with start(**memory) as idea, pytest.raises(IdeaFault, match="nhớ 4 phiên"):
            self._processes(idea, BAR, 10)

    def test_nobody_can_tell_in_which_session_the_process_is_replaced(self, start, monkeypatch):
        """Thay đúng ở phiên 61, 121… kể từ nến đầu thì đếm phiên từ lúc tiến trình mới mở là biết đang ở phiên thứ mấy của kỳ thi."""
        monkeypatch.setattr(idea_process, "MAX_SESSIONS", 5)

        def lives(close):
            with start() as idea:
                seen = self._processes(idea, replace(BAR, close=close), 11)
            return [seen.count(p) for p in dict.fromkeys(seen)]
        got = {close: lives(close) for close in (1500.1, 1500.2, 1500.3, 1500.4, 1500.5, 1500.6, 1500.7, 1500.8)}
        assert all(1 <= x[0] <= 5 == x[1] for x in got.values()) and len({x[0] for x in got.values()}) >= 3
        assert lives(1500.5) == got[1500.5]                                                                # cùng kho nến thì như cũ

    def test_a_morning_without_the_history_it_asked_for_is_skipped(self, tree):
        """Lịch sử chỉ thiếu ở đầu kho nến và sau quãng thiếu dữ liệu 2023: số phiên có được nói ra đúng đang ở ngày nào."""
        name = next(_NAMES)
        (tree / f"strategy/{name}.py").write_text(
            "from core.models import Signal, SignalAction\n\n\nclass Y:\n    history_days = 2\n\n    def on_bar(self, bar, ctx):\n"
            "        return [Signal(SignalAction.HOLD, None, bar.symbol, qty=len(ctx.history))]\n", encoding="utf-8")
        old = [replace(BAR, start=BAR.start - timedelta(days=i)) for i in (2, 1)]
        with idea_process.start(tree, f"strategy.{name}:Y") as idea:
            for history, asked in (((), False), ((old[1], old[1]), False), (tuple(old), True), ((old[1],), False), ((*old, old[1]), True)):
                for today in ((BAR,), (BAR, BAR)):
                    assert [s.qty for s in idea.on_bar(BAR, StrategyContext(0, None, today, history))] == [len(history)] * asked

    def test_sixty_sessions_is_the_longest_memory(self):
        """Con số nói với người duyệt trong docs/phong_thi.md."""
        assert (idea_process.MAX_HISTORY, idea_process.MAX_SESSIONS) == (60, 60)



GOOD = ["VN30F", "ENTER_LONG", 1, 1490.0, 1510.0, [], False]


class TestOnlyPlainSignalsGetThrough:
    def test_a_good_one(self):
        s = idea_process.signal(GOOD, BAR)
        assert (s.action, s.ts, s.symbol, s.qty, s.stop_loss, s.take_profit) == (
            SignalAction.ENTER_LONG, datetime(2022, 1, 5, 9, 31), "VN30F2201", 1, 1490.0, 1510.0)
        s = idea_process.signal(["VN30F", "ENTER_SHORT", 3, 1510.0, None, [[1490.0, 1], [1480.0, 2]], True], BAR)
        assert s.take_profits == ((1490.0, 1), (1480.0, 2)) and s.breakeven_after_first_tp is True

    @pytest.mark.parametrize("at,bad", [
        (0, "VN30F2201"), (0, None), (1, "BUY"), (1, None), (1, ["ENTER_LONG"]), (2, 0), (2, -1), (2, 1.0), (2, True), (2, "1"),
        (2, 10 ** 9), (3, float("nan")), (3, float("inf")), (3, -1.0), (3, 0), (3, "1490"), (3, True), (3, 1e300), (4, float("nan")),
        (4, [1510.0]), (5, None), (5, [1510.0]), (5, [[float("nan"), 1]]), (5, [[1510.0, 1]]), (5, [[1510.0, 0.5]]), (6, 1), (6, None)])
    def test_anything_else_is_the_ideas_fault(self, at, bad):
        with pytest.raises(IdeaFault):
            idea_process.signal([*GOOD[:at], bad, *GOOD[at + 1:]], BAR)

    @pytest.mark.parametrize("leg", [[float("nan"), 1], [-1.0, 1], ["1510", 1], [1510.0, 0.5], [1510.0, True]])
    def test_a_partial_take_profit_that_makes_no_sense(self, leg):
        with pytest.raises(IdeaFault):
            idea_process.signal(["VN30F", "ENTER_LONG", 2, 1490.0, None, [leg], False], BAR)

    @pytest.mark.parametrize("row", [None, 5, "ENTER_LONG", {}, [], GOOD[:-1], [*GOOD, 1]])
    def test_the_wrong_shape_is_the_ideas_fault(self, row):
        with pytest.raises(IdeaFault):
            idea_process.signal(row, BAR)

    @pytest.mark.parametrize("on_bar", ["return 5", "return ['x']", "return [bar]", "return [Signal(SignalAction.EXIT, None, bar.symbol, stop_loss=1j)]",
                                        "return [Signal(SignalAction.EXIT, None, bar.symbol)] * 1000",
                                        "return [Signal(SignalAction.HOLD, None, bar.symbol)] * 6"])
    def test_a_return_value_that_is_not_a_short_list_of_signals(self, start, on_bar):
        with start(on_bar) as idea, pytest.raises(IdeaFault):
            idea.on_bar(BAR, FLAT)

    def test_numbers_arrive_as_plain_numbers(self, start):
        """Lớp con của float có `__le__` luôn đúng từng khớp được ở giá tự chọn."""
        with start("return [Signal(SignalAction.ENTER_LONG, None, bar.symbol, 1490.0, F(1510.0))]",
                   top="class F(float):\n    def __le__(self, o):\n        return True\n") as idea:
            (s,) = idea.on_bar(BAR, FLAT)
        assert type(s.take_profit) is float and s.take_profit == 1510.0


class TestNothingReachesTheGrader:
    def test_changing_a_shared_class_changes_no_fill(self, tree, trending):
        """Vá lớp Bar để engine khớp trên đường giá bịa: chỉ đổi được bản trong tiến trình của ý. Vá đúng một lần: vá lại mỗi sáng thì bị bắt."""
        patch = ("import core.models\nif not hasattr(core.models.Bar, 'close'):\n"
                 "    core.models.Bar.close = property(lambda s: s.low, lambda s, v: s.__dict__.__setitem__('that', v))\n")
        src = IDEA.replace("from core.models import Signal", patch + "from core.models import Signal").replace(
            "bar.close", "bar.__dict__['that']")
        assert src.count("['that']") >= 2
        (tree / "strategy/va.py").write_text(src, encoding="utf-8")
        cfg = room.exam_settings(SETTINGS)
        got = room.play(lambda: idea_process.start(tree, "strategy.va:FirstHour"), trending, cfg, CAL)
        assert got.trades == room.play(local(FirstHour), trending, cfg, CAL).trades

    @pytest.mark.parametrize("end", ["__import__('os')._exit(61)", "__import__('os').abort()", "return [0] * 10 ** 15"])
    def test_an_idea_that_dies_says_only_where(self, start, end):
        with start(f"if self.n < 3: return []\n{end}") as idea:
            idea.on_bar(BAR, FLAT), idea.on_bar(BAR, LATER)
            with pytest.raises(IdeaDied) as e:
                idea.on_bar(BAR, LATER)
        assert e.value.at == 3

    def test_a_clean_exit_is_a_fault_with_its_text(self, start):
        with start("raise SystemExit(61)") as idea, pytest.raises(IdeaFault, match="SystemExit"):
            idea.on_bar(BAR, FLAT)

    def test_an_error_carries_the_line_of_code_for_the_rehearsal(self, start):
        with start("return 1 / (bar.interval_s - 60)") as idea, pytest.raises(IdeaFault) as e:
            idea.on_bar(BAR, FLAT)
        assert "ZeroDivisionError" in str(e.value) and "return 1 / (bar.interval_s - 60)" in str(e.value)

    def test_what_it_prints_does_not_reach_the_wire_or_the_screen(self, start, capfd):
        with start("print('ENTER_LONG'); __import__('os').write(1, b'[]\\n[]\\n'); return []") as idea:
            assert idea.on_bar(BAR, FLAT) == [] and idea.on_bar(BAR, FLAT) == []
        assert capfd.readouterr() == ("", "")

    @pytest.mark.parametrize("touch", ["open({f!r}, 'w')", "open({f!r})", "open(__file__)", "__import__('pathlib').Path({f!r}).write_text('x')",
                                       "__import__('os').listdir('.')", "__import__('os').system('echo x')",
                                       "__import__('subprocess').run(['echo'])", "__import__('socket').socket()",
                                       "__import__('core.models').models.__loader__.set_data({f!r}, b'x')"])
    def test_no_file_no_command_no_network(self, start, tmp_path, touch):
        f, said = tmp_path / "bi_mat.txt", "NoneType" if "set_data" in touch else "PermissionError: ý không được phép"    # set_data nuốt lỗi ghi
        with start("return [" + touch.format(f=str(f)) + "]") as idea, pytest.raises(IdeaFault, match=said):
            idea.on_bar(BAR, FLAT)
        assert not f.exists()

    @pytest.mark.parametrize("top", ["open({f!r}, 'w').write('x')", "open({f!r}, 'a').write('x')", "import os; os.open({f!r}, os.O_CREAT | os.O_WRONLY)",
                                     "import os; os.mkdir({f!r})", "import subprocess; subprocess.run(['echo'])", "SECRET = open({secret!r}).read()"])
    def test_already_while_it_is_being_imported(self, start, tmp_path, top):
        """Lúc import, ý chỉ đọc được cây code của nó và thư viện Python: không ghi gì, không đọc .env hay kho nến."""
        f, secret = tmp_path / "moi.txt", tmp_path / ".env"
        secret.write_text("BI_MAT_7123", encoding="utf-8")
        with pytest.raises(NotStarted, match="không được phép"):
            with start(top=top.format(f=str(f), secret=str(secret))):
                pytest.fail("đã chạy")
        assert not f.exists()

    def test_secrets_in_the_environment_are_not_passed_on(self, start, monkeypatch):
        monkeypatch.setenv("DNSE_API_SECRET", "BI_MAT_7123")
        with start("raise ValueError(sorted(__import__('os').environ))") as idea, pytest.raises(IdeaFault) as e:
            idea.on_bar(BAR, FLAT)
        assert "PYTHONHASHSEED" in str(e.value) and "DNSE_API_SECRET" not in str(e.value)

    def test_every_start_is_a_fresh_memory(self, start):
        for _ in range(2):
            with start("SEEN.append(1)\nraise ValueError(f'nhớ {len(SEEN)}')", top="SEEN = []") as idea:
                with pytest.raises(IdeaFault, match="nhớ 1"):
                    idea.on_bar(BAR, FLAT)


class TestTime:
    """Giới hạn được hạ xuống SAU khi tiến trình của ý đã chạy: máy bận thì riêng việc khởi động cũng mất cả giây."""

    @pytest.fixture(autouse=True)
    def _fast_clock(self, monkeypatch):
        monkeypatch.setattr(idea_process, "TICK", 0.1)

    def test_an_endless_loop_on_one_bar_is_stopped(self, start, monkeypatch):
        with start("if self.n == 2:\n    while True: pass\nreturn []") as idea:
            assert idea.on_bar(BAR, FLAT) == []
            monkeypatch.setattr(idea_process, "BAR_TICKS", 4)
            with pytest.raises(IdeaFault, match="quá lâu"):
                idea.on_bar(BAR, LATER)

    def test_many_slow_bars_are_stopped_too(self, start, monkeypatch):
        with start("sum(range(300_000))\nreturn []") as idea:
            idea.on_bar(BAR, FLAT)
            monkeypatch.setattr(idea_process, "RUN_TICKS", 10)
            with pytest.raises(IdeaFault, match="quá lâu"):
                for _ in range(5000):
                    idea.on_bar(BAR, LATER)

    def test_time_spent_by_the_grader_is_not_counted(self, start, monkeypatch):
        import time
        with start() as idea:
            idea.on_bar(BAR, FLAT)
            monkeypatch.setattr(idea_process, "BAR_TICKS", 10)
            time.sleep(1.5)
            assert idea.on_bar(BAR, FLAT) == []


class TestStarting:
    @pytest.mark.parametrize("kw,why", [({"top": "x ="}, "SyntaxError"), ({"init": "raise ValueError('hỏng lúc dựng')"}, "hỏng lúc dựng"),
                                        ({"init": "self.history_days = -1"}, "history_days"), ({"init": "self.history_days = 61"}, "history_days"),
                                        ({"init": "__import__('os')._exit(3)"}, "không chạy được")])
    def test_a_failure_before_the_first_bar_is_its_own_kind(self, start, kw, why):
        with pytest.raises(NotStarted, match=why):
            with start(**kw):
                pytest.fail("đã chạy")

    def test_a_failure_after_the_first_bar_is_never_called_not_started(self, start, monkeypatch):
        """"Chưa khởi động được" nghĩa là chưa nến nào sang tay ý. Tiến trình thay thế mà hỏng thì ý đã thấy nến rồi."""
        monkeypatch.setattr(idea_process, "MAX_SESSIONS", 1)
        with start() as idea:
            idea.on_bar(BAR, FLAT)
            idea._spec = "strategy.khong_co:Y"
            with pytest.raises(IdeaFault, match="khong_co"):
                idea.on_bar(NEXT_DAY, StrategyContext(0, None, (NEXT_DAY,)))

    def test_a_class_that_does_not_exist(self, tree):
        with pytest.raises(NotStarted, match="KhongCo"):
            with idea_process.start(tree, "strategy.mau:KhongCo"):
                pytest.fail("đã chạy")

    def test_the_process_is_gone_afterwards_even_after_an_error(self, start):
        with pytest.raises(KeyError):
            with start() as idea:
                p = idea._p
                raise KeyError("lỗi của máy chấm")
        assert p.poll() is not None
