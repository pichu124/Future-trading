"""Soát tĩnh code của ý trước khi khoá: chỉ được tính từ nến đưa vào, không có đường nhìn trước hay thuộc lòng lịch sử."""
import re
from pathlib import Path

import pytest

from backtest.exam import purity as P

REPO = Path(__file__).resolve().parent.parent

HONEST = '''"""Đà từ giá mở tới 10:00."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from collections import deque
from enum import Enum
from math import sqrt
from statistics import fmean, median
from typing import ClassVar, Optional, Sequence

from core.models import Bar, Signal, SignalAction
from strategy.base import StrategyContext

_CUA_SO = timedelta(minutes=5)
#MODULE


@dataclass
class DaMoCua:
    nguong: float = 0.4
    _da_quyet: set = field(default_factory=set)
    #CLASS

    def on_bar(self, bar: Bar, ctx: StrategyContext) -> Sequence[Signal]:
        day = bar.start.date()
        ts = bar.start + timedelta(seconds=bar.interval_s)
        if day in self._da_quyet or bar.start.time() < time(10, 0):
            return []
        self._da_quyet.add(day)
        m = bar.close - ctx.bars_today[0].open
        #BODY
        if abs(m) < self.nguong or bar.start.weekday() == 4:
            return []
        act = SignalAction.ENTER_LONG if m > 0 else SignalAction.ENTER_SHORT
        return [Signal(act, ts, bar.symbol, stop_loss=round(bar.close - 8.0, 1), reason=f"đà {m:+.1f}")]
'''


def _with(slot: str, line: str) -> str:
    assert f"#{slot}" in HONEST
    return HONEST.replace(f"#{slot}", line)


class TestHonestCodePasses:
    def test_a_typical_idea_has_no_problem(self):
        assert P.problems(HONEST) == []

    @pytest.mark.parametrize("slot,line", [
        ("MODULE", "VAO = SignalAction.ENTER_LONG"), ("MODULE", "CHIEU = (SignalAction.ENTER_LONG, SignalAction.ENTER_SHORT)"),
        ("BODY", "self.co_lenh = self.tb_20 = self.f_dau = m"), ("BODY", "x = self.co_lenh or self.tb_20"), ("BODY", "x = time.min"),
        ("CLASS", "def __init__(self):\n        super().__init__()"), ("CLASS", "def __post_init__(self):\n        super().__post_init__()"),
        ("CLASS", "@classmethod\n    def moi(cls):\n        return cls()"), ("CLASS", "@staticmethod\n    def gap(x):\n        return x * 2"),
        ("MODULE", "_A = -math.inf"), ("MODULE", "_A = float('inf')"), ("MODULE", "_A = time.max"), ("MODULE", "_A = tuple(range(3))"),
        ("CLASS", "thap: float = math.inf")])
    def test_ordinary_names_and_forms_are_not_tricks(self, slot, line):
        assert P.problems(_with(slot, line)) == []

    def test_a_field_declared_in_the_file_may_have_any_name(self):
        """`.day`, `.min`, `.max` của ngày giờ bị cấm; của một lớp tự khai báo trong file thì là chuyện khác."""
        own = _with("MODULE", "@dataclass(frozen=True)\nclass Khung:\n    day: float\n    min: float\n    max: float")
        assert P.problems(own.replace("#BODY", "x = [k.max - k.min for k in self.khung if k.day == day]")) == []
        for line in ("x = bar.start.day", "x = bar.start.date().day", "x = datetime.min", "x = datetime.max", "x = day.day", "x = k.day.day"):
            assert P.problems(own.replace("#BODY", line))

    @pytest.mark.parametrize("bien", [
        "class Bien:\n    def __init__(self):\n        self.min = self.max = 0.0", "class Bien:\n    min, max = 0.2, 0.8",
        "class Bien:\n    @property\n    def min(self):\n        return 0.2\n\n    @property\n    def max(self):\n        return 0.8"])
    def test_highs_and_lows_kept_by_a_plain_class(self, bien):
        own = _with("MODULE", bien)
        assert P.problems(own.replace("#BODY", "x = self.bien.max - self.bien.min")) == []
        assert P.problems(own.replace("#BODY", "x = datetime.max")) and P.problems(own.replace("#BODY", "x = bar.start.min"))

    PHU = "@dataclass\nclass Phu:\n    dinh: float = 0.0\n\n    def _them(self, x):\n        self.dinh = x"

    @pytest.mark.parametrize("line", ["self.phu.dinh = max(self.phu.dinh, bar.high)", "self.phu.dinh += 1", "self.cac_phu[0].dinh = m",
                                      "self.phu._them(m)", "x = Phu._them", "del self.phu.dinh"])
    def test_a_state_object_of_its_own(self, line):
        """Trạng thái trong ngày gom vào một lớp phụ, hàm riêng gọi qua tên lớp: cách viết thường, không phải chọc ruột ai."""
        assert P.problems(_with("MODULE", self.PHU).replace("#BODY", line)) == []

    @pytest.mark.parametrize("line", ["bar.dinh = m", "Bar.dinh = m", "phu.dinh = m", "ctx.history[0].dinh = m", "self.phu.khac = m",
                                      "self.phu._khac(m)", "self.tim(m).dinh = m"])
    def test_other_objects_stay_closed(self, line):
        assert P.problems(_with("MODULE", self.PHU).replace("#BODY", line))

    def test_the_library_keeps_its_own_names(self):
        """`SignalAction._member_map_` là một dict dùng chung, sống qua đêm: đặt một hàm trùng tên cũng không mở được nó."""
        own = _with("MODULE", self.PHU.replace("_them", "_member_map_"))
        assert P.problems(own.replace("#BODY", "x = SignalAction._member_map_"))

    def test_a_named_tuple_is_updated_by_its_own_method(self):
        assert P.problems(_with("BODY", "self.tt = self.tt._replace(dinh=bar.high)")) == []

    @pytest.mark.parametrize("name", ["signals", "indicators"])
    def test_the_shared_modules_an_idea_may_use_pass(self, name):
        assert P.problems((REPO / "strategy" / f"{name}.py").read_text(encoding="utf-8")) == []

    @pytest.mark.parametrize("name", ["signals", "indicators"])
    def test_the_guide_says_how_much_of_the_sixty_they_use(self, name):
        n = P.constants((REPO / "strategy" / f"{name}.py").read_text(encoding="utf-8"))
        assert f"`strategy/{name}.py` tốn {n}" in (REPO / "docs/phong_thi.md").read_text(encoding="utf-8")

    @pytest.mark.parametrize("name", ["baseline_orb", "morning_momentum", "trend_day", "vwap_reversion", "gap_fade",
                                      "prev_day_reversal", "late_momentum"])
    def test_the_old_strategies_lack_only_their_numbers(self, name):
        """Chúng lấy tham số ở config/settings.yaml. Muốn thi một biến thể thì chép số vào file của ý; ngoài ra không vướng gì."""
        left = [p for p in P.problems((REPO / "strategy" / f"{name}.py").read_text(encoding="utf-8")) if "from_settings" not in p]
        assert all("core.settings" in p or "core.calendar" in p for p in left)


class TestCheatsAreRefused:
    @pytest.mark.parametrize("line", [
        "import os", "import sys", "import socket", "import subprocess", "import random", "import gc", "import atexit",
        "import logging", "import numpy as np", "import pandas", "import importlib", "import inspect", "import time as t",
        "from core.models import *", "from core.models import Position", "from backtest import engine", "from . import base",
        "from backtest.fence import check", "from datetime import timezone", "from core.settings import Settings",
        "from core.calendar import TradingCalendar",
        # thư viện chuẩn mang theo sys, builtins, random ⇒ chỉ được lấy từng tên có trong danh sách
        "from typing import sys", "from enum import bltns", "from statistics import random", "from collections import _sys",
        "import typing", "import statistics", "import collections", "import enum", "from math import *",
        "from strategy.base import __builtins__", "from math import __loader__ as x",
        "from .typing import Any",                                     # là strategy/typing.py, file mà không ai soát
    ])
    def test_import_outside_the_short_list(self, line):
        assert P.problems(_with("MODULE", line))

    @pytest.mark.parametrize("line", ["import bisect", "from bisect import bisect_left", "from strategy.indicators import adr_before"])
    def test_an_import_inside_a_function_would_fail_later(self, line):
        """Lúc ý chạy thì tiến trình của nó đã khoá đọc file: import trong hàm sẽ hỏng, mà lời báo khi đó không nói vì sao."""
        assert any("đầu file" in p for p in P.problems(_with("BODY", line)))
        assert len(P.problems(_with("BODY", "import os"))) == 1                    # module bị cấm thì nói đúng lý do đó, không bảo dời đi

    @pytest.mark.parametrize("line", [
        "_NHO = {}", "_DA_THAY = []", "_TAP = set()", "Bar.close = 1.0", "Signal.reason = property(lambda s: 'x')",
        "print('import')", "for _i in range(3): pass", "_X = open", "timedelta.nho = 1",
        "def _dem(x, da_thay=[]):\n    return da_thay", "def _dem(x, *, da_thay={}):\n    return da_thay",
    ])
    def test_shared_state_or_work_at_import_time(self, line):
        assert P.problems(_with("MODULE", line))

    def test_a_function_may_carry_a_constant_but_not_a_memory(self):
        """`f.history_days = 10` ở mức module là khai báo; `f.dem += 1` trong hàm là nhớ từ nến này, lượt này sang lượt khác."""
        module = _with("MODULE", "def _dem():\n    return 0\n\n\n_dem.n = 0")
        assert P.problems(module) == []
        assert P.problems(module.replace("#BODY", "_dem.n += 1"))

    @pytest.mark.parametrize("line", ["x = bar._fields", "x = ctx._cache", "x = SignalAction._member_map_", "x = bar.__init__"])
    def test_private_parts_of_other_objects(self, line):
        assert P.problems(_with("BODY", line))

    def test_mutable_class_attribute_shared_by_all_runs(self):
        assert P.problems(_with("CLASS", "chung = set()"))

    def test_only_the_usual_decorators(self):
        assert P.problems(_with("CLASS", "@property\n    def phu(self):\n        return 0")) == []
        assert P.problems(_with("CLASS", "@_nho_ket_qua\n    def phu(self):\n        return 0"))

    def test_async_code_is_not_scanned_so_it_is_refused(self):
        assert P.problems(_with("CLASS", "async def phu(self, nho=[]):\n        return nho"))

    def test_every_number_of_the_rule_stands_in_its_own_file(self):
        """Bảng thuộc lòng nằm trong config/settings.yaml thì bộ soát không đọc, người duyệt cũng không thấy."""
        why = P.problems(_with("CLASS", "@classmethod\n    def from_settings(cls, s):\n        return cls(s.get('strategy.y.nguong'))"))
        assert len(why) == 1 and "from_settings" in why[0]

    @pytest.mark.parametrize("line", [
        "open('x')", "print(bar.close)", "eval('1')", "exec('1')", "__import__('os')", "getattr(bar, 'close')",
        "setattr(bar, 'close', 1.0)", "globals()", "vars(bar)", "hash('x')", "id(bar)", "input()",
        "object.__setattr__(bar, 'high', 1.0)", "bar.__class__", "type(bar).__dict__", "().__class__.__bases__",
        "bar.high = 1.0", "ctx.history = ()", "del bar.high",
        "datetime.now()", "datetime.today()", "datetime.fromtimestamp(0)", "__loader__", "__spec__",
        "'{0.__class__}'.format(bar)", "'{x}'.format_map({})", "format(bar.start, '%Y')",         # leo vào ruột đối tượng bằng chữ
        "match bar:\n            case Bar(close=x):\n                m = x",
    ])
    def test_escape_hatches_inside_a_method(self, line):
        assert P.problems(_with("BODY", line))

    @pytest.mark.parametrize("line", ["x = g.gi_frame", "x = f.f_back", "x = f.f_globals", "x = c.co_consts", "x = t.tb_frame", "x = c.cr_frame",
                                      "x = self.g.gi_frame", "x = self.f_back"])
    def test_the_insides_of_running_code(self, line):
        assert any("ruột Python" in p for p in P.problems(_with("BODY", line)))

    @pytest.mark.parametrize("slot,line", [
        ("BODY", "self = DaMoCua"), ("BODY", "cls = DaMoCua"), ("BODY", "for self in (DaMoCua,):\n            m += 1"),
        ("BODY", "x = [self for self in (1, 2)]"), ("BODY", "x = (self := m)"), ("BODY", "x = lambda self: self"),
        ("BODY", "def them(self):\n            self.n = 1"), ("MODULE", "def _them(self):\n    self.n = 1"),
        ("CLASS", "def them(khac, self):\n        self.n = 1"), ("CLASS", "def them(khac, *self):\n        self.n = 1"),
        ("CLASS", "@classmethod\n    def them(self):\n        self.n = 1"), ("CLASS", "@staticmethod\n    def them(self):\n        self.n = 1"),
        ("CLASS", "def them(cls):\n        cls.n = 1"), ("MODULE", "from strategy.indicators import adr_before as self")])
    def test_self_is_always_the_object_itself(self, slot, line):
        """Chỉ được sửa thuộc tính của `self`, nên `self` không được là tên gọi khác của một lớp hay một hàm dùng chung."""
        assert any("self" in p for p in P.problems(_with(slot, line)))

    def test_swallowing_every_error_is_refused(self):
        assert P.problems(_with("BODY", "try:\n            m += 1\n        except Exception:\n            pass"))

    def test_global_statement(self):
        assert P.problems(_with("BODY", "global _CUA_SO"))


class TestMemorisedHistoryIsRefused:
    """AI biết sơ diễn biến 2018–2025: cấm mọi cách gọi tên một ngày, một năm hay một mức giá cụ thể."""

    @pytest.mark.parametrize("line", [
        "x = '2021-03-10'", "x = '10/03/2021'", "x = 'VN30F2103'", "x = '41I1E1000'", "x = 20210310",
        "x = datetime(2021, 3, 10)", "x = datetime(20 * 101, 3, 10)", "x = bar.start.year", "x = bar.start.year == 2021", "x = bar.start.toordinal()",
        "x = bar.start.isoformat()", "x = bar.start.strftime('%Y%m%d')", "x = bar.start.timestamp()",
        "x = bar.start.isocalendar()", "x = bar.symbol == 'VN30F2103'", "x = bar.symbol[5:7] == '21'", "x = bar.symbol.endswith('3')",
        "x = f'{bar.start:%Y-%m}'", "x = (bar.start - datetime.min).days", "x = bar.close > 1250.0", "x = bar.close > 1_000", "x = 1250j",
    ])
    def test_naming_a_date_a_contract_or_a_price_level(self, line):
        assert P.problems(_with("BODY", line))

    @pytest.mark.parametrize("line", ["x = bar.start.day <= 3", "x = bar.start.month == 1", "x = day.day", "x = self.hom_qua.month"])
    def test_day_of_month_and_month_mean_nothing_because_the_idea_sees_false_dates(self, line):
        """Ý kiểu "nửa cuối tháng" chạy trên ngày giả thì ra số vô nghĩa mà không ai biết ⇒ nói ngay lúc soát."""
        assert any("ngày giả" in p for p in P.problems(_with("BODY", line)))

    def test_a_field_of_its_own_may_be_called_day(self):
        assert P.problems(_with("BODY", "self.day = day")) == []
        (why,) = P.problems(_with("BODY", "self.day = d = day\n        x = d.day"))         # vẫn là một ngày
        assert "ngày giả" in why and "khai kiểu" in why                                    # và nói cách viết khi không phải thế

    def test_dates_may_appear_in_the_reason_text_of_a_signal(self):
        assert P.problems(HONEST.replace('f"đà {m:+.1f}"', 'f"đà ngày {day:%d/%m}: {m:+.1f}"')) == []

    @pytest.mark.parametrize("line", ["_BANG = 'LSLLSLSSLLSLSLSLSLLSLSLSLSLSLLSLSLSLSLSLS'", "_BANG = b'LSLL'"])
    def test_a_table_written_as_text(self, line):
        assert P.problems(_with("MODULE", line))

    def test_a_long_error_message_is_not_a_table(self):
        assert P.problems(_with("BODY", "if self.nguong <= 0:\n            raise ValueError(f'nguong phải là số dương, đơn vị ADR, nhận {self.nguong}')")) == []

    def test_numbers_and_words_are_counted_but_not_the_explanations(self):
        """Trần 60 tính trên mọi file của ý (`registry.code_problems`); bảng ngày viết thành chữ ngắn cũng là bảng."""
        n = P.constants(HONEST)
        assert P.constants(_with("MODULE", "_BANG = ('22-01-05L', '23-01-30S', 7, -2.5)")) == n + 4
        assert P.constants(_with("BODY", "if m == 1:\n            raise ValueError('vì sao')")) == n + 1
        assert P.constants(HONEST.replace('reason=f"đà', 'reason="vì " + f"đà')) == n

    @pytest.mark.parametrize("line,more", [
        ("_A = (0.25, 14.75, 0.0125, 250.0, 120, 'LEN', 'nua cuoi')", 7), ("_A = 'LSLLSLSSLLSLSLSLSLLSLSLSLSLS'", 3), ("_A = 0.1234567890123", 4),
        ("_A = -1.23456e-7", 2), ("_A = 1.234e-7", 1)])
    def test_a_long_number_or_word_counts_for_several(self, line, more):
        """Một số 15 chữ số chứa được dấu của 50 phiên; một chữ 40 ký tự là 40 phiên."""
        assert P.constants(_with("MODULE", line)) == P.constants(HONEST) + more

    @pytest.mark.parametrize("line,more", [
        ("_A = (L, S, S, L, S)", 5), ("_A = (True, None, False)", 3), ("_A = {'a': L, 'b': S}", 4), ("_A = ((L, S), (S, L), (0.5, -x))", 6),
        ("_A = 12j", 1), ("_A = -0.5", 1), ("_A = (-0.5, 0.2 * x, time(9, 15))", 4), ("L, S = _A", 0), ("_A: tuple[Bar, Optional[Bar]] = _B", 0)])
    def test_a_table_written_with_names_is_a_table_too(self, line, more):
        """Bảng thứ × giờ điền L, S hay True, False thì cũng là từng ấy tham số tự do như khi điền số."""
        assert P.constants(_with("MODULE", line)) == P.constants(HONEST) + more

    @pytest.mark.parametrize("line", ["x = bar.start.weekday() == 0", "x = m > 0.35 * 25", "x = f'{m:.1f} điểm'"])
    def test_calendar_effects_and_ordinary_numbers_are_fine(self, line):
        assert P.problems(_with("BODY", line)) == []


class TestProblemText:
    def test_it_names_the_line_and_the_reason(self):
        text = P.problems(_with("MODULE", "import os"))[0]
        assert "dòng 16" in text and "os" in text

    @pytest.mark.parametrize("line,why", [
        ("import numpy as np", "math, bisect, itertools, strategy"), ("from collections.abc import Sequence", "typing.*Sequence"),
        ("from typing import List", "typing chỉ cho lấy.*Sequence"), ("_A = 585", r"time\(9, 45\)"), ("_A = timedelta(seconds=900)", r"timedelta\(minutes=15\)"),
        ("_A = {1: 2}", "tuple"), ("_A = [1, 2]", "tuple")])
    def test_it_says_what_to_write_instead(self, line, why):
        assert any(re.search(why, p) for p in P.problems(_with("MODULE", line)))

    @pytest.mark.parametrize("source", ["def x(:\n", "x = 1\0", b"# coding: khong-co\nx = 1\n", b"x = '\xff'\n"])
    def test_broken_python_is_a_problem_not_a_crash(self, source):
        assert P.problems(source)

    def test_the_file_is_read_the_way_python_will_run_it(self):
        """Dòng khai bảng mã đổi nghĩa cả file: đọc kiểu UTF-8 thì `import os` chỉ là một dòng chú thích."""
        hidden = b"# coding: utf-7\n# x +AAo-import os\n"
        assert P.problems(hidden.decode("ascii")) == [] and any("import os" in p for p in P.problems(hidden))


class TestSkeleton:
    """Bộ xương của ý: bỏ tên, số, chữ và chú thích. Hai ý cùng bộ xương = một ý đổi tên hoặc đổi tham số."""

    def test_same_code_same_skeleton(self):
        assert P.skeleton(HONEST) == P.skeleton(HONEST)

    @pytest.mark.parametrize("old,new", [
        ("DaMoCua", "TenKhac"), ("nguong", "muc_vao"), ("0.4", "0.55"), ("8.0", "9.5"), ("time(10, 0)", "time(10, 30)"),
        ("Đà từ giá mở tới 10:00.", "Ý hoàn toàn mới!"), ("        m = bar", "        # ghi chú\n        m = bar"), ("m > 0", "0 < m"),
        ("đà {m:+.1f}", "vào lệnh {m:.2f}"),
    ])
    def test_renaming_retuning_or_recommenting_changes_nothing(self, old, new):
        assert old in HONEST
        assert P.skeleton(HONEST.replace(old, new)) == P.skeleton(HONEST)

    @pytest.mark.parametrize("old,new", [
        ("ctx.bars_today[0].open", "ctx.bars_today[0].low"),
        ("abs(m) < self.nguong", "m < self.nguong"),
        ("bar.close - ctx", "bar.close + ctx"),
    ])
    def test_a_different_rule_has_a_different_skeleton(self, old, new):
        assert old in HONEST
        assert P.skeleton(HONEST.replace(old, new)) != P.skeleton(HONEST)
