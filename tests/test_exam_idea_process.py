"""Code của ý chạy trong tiến trình riêng: máy chấm chỉ nhận chữ JSON, nên ý không sửa được giá, mã thoát hay điểm số."""
import copy
import itertools
import json
import shutil
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from backtest.exam import bars as B
from backtest.exam import fake, idea_process, room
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
    """start(thân của on_bar, đầu file, lệnh trong __init__, lệnh dùng settings) → cửa vào một ý viết tại chỗ."""
    def make(on_bar="return []", top="", init="pass", settings="pass"):
        name = next(_NAMES)
        body = "\n        ".join(on_bar.splitlines())
        (tree / "strategy" / f"{name}.py").write_text(
            f"{top}\nfrom core.models import Bar, Signal, SignalAction\n\n\nclass Y:\n    def __init__(self, s=None):\n        self.n = 0\n        {init}\n        {settings}\n\n"
            f"    @classmethod\n    def from_settings(cls, s):\n        return cls(s)\n\n"
            f"    def on_bar(self, bar, ctx):\n        self.n += 1\n        {body}\n", encoding="utf-8")
        return idea_process.start(tree, f"strategy.{name}:Y", SETTINGS)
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
        far = room.play(lambda s: idea_process.start(tree, "strategy.mau:FirstHour", s), trending, cfg, CAL)
        near = room.play(local(FirstHour), trending, cfg, CAL)
        assert len(near.trades) >= 8 and far.trades == near.trades and far.fingerprint() == near.fingerprint()

    def test_it_sees_the_bar_the_position_and_todays_bars(self, start):
        seen = "raise ValueError(repr((bar, ctx.position_qty, ctx.avg_price, ctx.bars_today, ctx.history)))"
        with start(f"if self.n < 2: return []\n{seen}") as idea:
            assert idea.history_days == 0 and idea.on_bar(BAR, FLAT) == []
            second = Bar("VN30F2201", datetime(2022, 1, 5, 9, 31), 1500.5, 1500.5, 1500.5, 1500.5, 0, 60, False)
            ctx = StrategyContext(-1, 1500.3, (BAR, second), (BAR,))
            with pytest.raises(IdeaFault) as e:
                idea.on_bar(second, ctx)
        assert repr((second, -1, 1500.3, (BAR, second), (BAR,))) in str(e.value)

    def test_a_new_day_starts_a_new_list_and_history_is_kept_until_it_changes(self, start):
        with start("if bar.start.day == 5 or len(ctx.bars_today) < 2: return []\nraise ValueError(f'{len(ctx.bars_today)} hôm nay, {len(ctx.history)} trước đó')") as idea:
            old, new = (BAR,), (BAR, BAR)
            idea.on_bar(BAR, StrategyContext(0, None, (BAR,), old))
            idea.on_bar(BAR, StrategyContext(0, None, (BAR, BAR), old))
            idea.on_bar(NEXT_DAY, StrategyContext(0, None, (NEXT_DAY,), new))
            with pytest.raises(IdeaFault, match="2 hôm nay, 2 trước đó"):
                idea.on_bar(NEXT_DAY, StrategyContext(0, None, (NEXT_DAY, NEXT_DAY), new))

    def test_it_is_built_again_every_morning_like_the_live_bot(self, start):
        """Đếm phiên từ lúc bắt đầu là cách tra "bảng thuộc lòng" mà không cần gọi tên ngày nào: mỗi sáng một đối tượng mới, cấu hình mới."""
        remember = "self.memo = s.get('risk')\n        self.memo['days'] = self.memo.get('days', 0) + 1"
        with start("if bar.start.day == 6: raise ValueError(f'{self.n} nến, {self.memo[\"days\"]} ngày')", settings=remember) as idea:
            idea.on_bar(BAR, FLAT), idea.on_bar(BAR, StrategyContext(0, None, (BAR, BAR)))
            with pytest.raises(IdeaFault, match="1 nến, 1 ngày"):
                idea.on_bar(NEXT_DAY, StrategyContext(0, None, (NEXT_DAY,)))

    def test_what_it_hides_in_shared_places_lasts_no_longer_than_the_history_it_may_ask_for(self, start, monkeypatch):
        """Biến của module hay của lớp sống qua đêm được, nên cả tiến trình bị thay sau một số phiên."""
        monkeypatch.setattr(idea_process, "MAX_SESSIONS", 3)
        count = "SEEN.append(1)\nif len(SEEN) > 3 or bar.start.day == 13: raise ValueError(f'nhớ {len(SEEN)} phiên, lịch sử {len(ctx.history)} nến')"
        old = (BAR, BAR)
        with start(count, top="SEEN = []") as idea:
            first = idea._p
            for i in range(8):
                day = replace(BAR, start=BAR.start + timedelta(days=i))
                idea.on_bar(day, StrategyContext(0, None, (day,), old))
            last = replace(BAR, start=BAR.start + timedelta(days=8))
            with pytest.raises(IdeaFault, match="nhớ 3 phiên, lịch sử 2 nến"):
                idea.on_bar(last, StrategyContext(0, None, (last,), old))
            assert first.poll() is not None

    def test_settings_arrive_unchanged_and_as_a_copy(self, tree):
        assert json.loads(json.dumps(SETTINGS.raw)) == SETTINGS.raw
        (tree / "strategy/tham.py").write_text(
            "class Y:\n    @classmethod\n    def from_settings(cls, s):\n        assert s.get('exam.stop_fill') == 0.5\n"
            "        s._data['backtest']['slippage_ticks'] = 0\n        return cls()\n\n    def on_bar(self, bar, ctx):\n        return []\n",
            encoding="utf-8")
        with idea_process.start(tree, "strategy.tham:Y", SETTINGS) as idea:
            assert idea.on_bar(BAR, FLAT) == []
        assert SETTINGS.get("backtest.slippage_ticks") != 0


GOOD = ["VN30F2201", "ENTER_LONG", 1, 1490.0, 1510.0, [], False]


class TestOnlyPlainSignalsGetThrough:
    def test_a_good_one(self):
        s = idea_process.signal(GOOD, BAR)
        assert (s.action, s.ts, s.symbol, s.qty, s.stop_loss, s.take_profit) == (
            SignalAction.ENTER_LONG, datetime(2022, 1, 5, 9, 31), "VN30F2201", 1, 1490.0, 1510.0)
        s = idea_process.signal(["VN30F2201", "ENTER_SHORT", 3, 1510.0, None, [[1490.0, 1], [1480.0, 2]], True], BAR)
        assert s.take_profits == ((1490.0, 1), (1480.0, 2)) and s.breakeven_after_first_tp is True

    @pytest.mark.parametrize("at,bad", [
        (0, "VN30F2202"), (0, None), (1, "BUY"), (1, None), (1, ["ENTER_LONG"]), (2, 0), (2, -1), (2, 1.0), (2, True), (2, "1"),
        (2, 10 ** 9), (3, float("nan")), (3, float("inf")), (3, -1.0), (3, 0), (3, "1490"), (3, True), (3, 1e300), (4, float("nan")),
        (4, [1510.0]), (5, None), (5, [1510.0]), (5, [[float("nan"), 1]]), (5, [[1510.0, 1]]), (5, [[1510.0, 0.5]]), (6, 1), (6, None)])
    def test_anything_else_is_the_ideas_fault(self, at, bad):
        with pytest.raises(IdeaFault):
            idea_process.signal([*GOOD[:at], bad, *GOOD[at + 1:]], BAR)

    @pytest.mark.parametrize("row", [None, 5, "ENTER_LONG", {}, [], GOOD[:-1], [*GOOD, 1]])
    def test_the_wrong_shape_is_the_ideas_fault(self, row):
        with pytest.raises(IdeaFault):
            idea_process.signal(row, BAR)

    @pytest.mark.parametrize("on_bar", ["return 5", "return ['x']", "return [bar]", "return [Signal(SignalAction.EXIT, None, bar.symbol, stop_loss=1j)]",
                                        "return [Signal(SignalAction.EXIT, None, bar.symbol)] * 1000"])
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
        """Vá lớp Bar để engine khớp trên đường giá bịa: chỉ đổi được bản trong tiến trình của ý."""
        patch = ("import core.models\n"
                 "core.models.Bar.close = property(lambda s: s.low, lambda s, v: s.__dict__.__setitem__('that', v))\n")
        src = IDEA.replace("from core.models import Signal", patch + "from core.models import Signal").replace(
            "bar.close", "bar.__dict__['that']")
        assert src.count("['that']") >= 2
        (tree / "strategy/va.py").write_text(src, encoding="utf-8")
        cfg = room.exam_settings(SETTINGS)
        got = room.play(lambda s: idea_process.start(tree, "strategy.va:FirstHour", s), trending, cfg, CAL)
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

    @pytest.mark.parametrize("touch", ["open({f!r}, 'w')", "open({f!r})", "__import__('pathlib').Path({f!r}).write_text('x')",
                                       "__import__('os').listdir('.')", "__import__('os').system('echo x')",
                                       "__import__('subprocess').run(['echo'])", "__import__('socket').socket()",
                                       "__loader__.set_data({f!r}, b'x')"])
    def test_no_file_no_command_no_network(self, start, tmp_path, touch):
        f = tmp_path / "bi_mat.txt"
        with start("return [" + touch.format(f=str(f)) + "]") as idea, pytest.raises(IdeaFault, match="Error"):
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
    def test_an_endless_loop_on_one_bar_is_stopped(self, start, monkeypatch):
        monkeypatch.setattr(idea_process, "TICK", 0.05)
        monkeypatch.setattr(idea_process, "BAR_TICKS", 4)
        with start("if self.n == 2:\n    while True: pass\nreturn []") as idea:
            assert idea.on_bar(BAR, FLAT) == []
            with pytest.raises(IdeaFault, match="quá lâu"):
                idea.on_bar(BAR, LATER)

    def test_many_slow_bars_are_stopped_too(self, start, monkeypatch):
        monkeypatch.setattr(idea_process, "TICK", 0.02)
        monkeypatch.setattr(idea_process, "RUN_TICKS", 10)
        with start("sum(range(300_000))\nreturn []") as idea, pytest.raises(IdeaFault, match="quá lâu"):
            for _ in range(5000):
                idea.on_bar(BAR, FLAT)

    def test_time_spent_by_the_grader_is_not_counted(self, start, monkeypatch):
        import time
        monkeypatch.setattr(idea_process, "TICK", 0.02)
        with start() as idea:
            idea.on_bar(BAR, FLAT)
            monkeypatch.setattr(idea_process, "BAR_TICKS", 3)
            time.sleep(0.3)
            assert idea.on_bar(BAR, FLAT) == []


class TestStarting:
    @pytest.mark.parametrize("kw,why", [({"top": "x ="}, "SyntaxError"), ({"init": "raise ValueError('hỏng lúc dựng')"}, "hỏng lúc dựng"),
                                        ({"init": "self.history_days = -1"}, "history_days"), ({"init": "self.history_days = 61"}, "history_days"),
                                        ({"init": "__import__('os')._exit(3)"}, "không chạy được")])
    def test_a_failure_before_the_first_bar_is_its_own_kind(self, start, kw, why):
        with pytest.raises(NotStarted, match=why):
            with start(**kw):
                pytest.fail("đã chạy")

    def test_a_class_that_does_not_exist(self, tree):
        with pytest.raises(NotStarted, match="KhongCo"):
            with idea_process.start(tree, "strategy.mau:KhongCo", SETTINGS):
                pytest.fail("đã chạy")

    def test_the_process_is_gone_afterwards_even_after_an_error(self, start):
        with pytest.raises(KeyError):
            with start() as idea:
                p = idea._p
                raise KeyError("lỗi của máy chấm")
        assert p.poll() is not None
