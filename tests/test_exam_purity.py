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
from collections import defaultdict, deque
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
        ("MODULE", "_A = frozenset({0, 1, 2})"), ("MODULE", "_A: Final = frozenset([0, 1])"), ("MODULE", "_A = tuple([time(9), time(9, 30)])"),
        ("CLASS", "thu: frozenset = frozenset({0, 1})"), ("MODULE", "def _la(x, thu=frozenset({0, 1})):\n    return x in thu"),
        ("MODULE", "_A = math.sqrt(240)"), ("MODULE", "_A = int(60 / 5)"), ("MODULE", "_A = round(min(0.1, 0.25), 1)"),
        ("CLASS", "thap: float = math.inf"), ("CLASS", "exit: time = time(14, 20)"), ("MODULE", "Chieu = Literal[-1, 1]"),
        ("MODULE", "Muc = tuple[float, float]"), ("MODULE", "_GIO = (time(9, 15), time(9, 30))\n_DAU = _GIO[0]"),
        ("MODULE", "Cach = Callable[[Bar, float], Optional[Signal]]"), ("MODULE", "from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence"),
        ("MODULE", "from typing import DefaultDict, Deque, Dict, FrozenSet, List, Set, Tuple, TypeAlias"), ("MODULE", "from dataclasses import replace"),
        ("MODULE", "from statistics import StatisticsError, correlation, covariance, linear_regression"),
        ("MODULE", "from enum import Enum, auto\n\n\nclass Pha(Enum):\n    CHO = auto()\n    XONG = auto()")])
    def test_ordinary_names_and_forms_are_not_tricks(self, slot, line):
        assert P.problems(_with(slot, line)) == []

    def test_a_bar_class_of_its_own_has_an_open(self):
        """Nến 5 phút tự gộp: trường tên `open` không phải lệnh mở file."""
        own = _with("MODULE", "@dataclass(frozen=True)\nclass Nen5:\n    open: float\n    close: float")
        assert P.problems(own.replace("#BODY", "x = Nen5(open=m, close=m).open")) == []
        (why,) = P.problems(own.replace("#BODY", "x = open"))
        assert "đặt tên khác" in why                                       # biến tự đặt tên open thì biết phải làm gì

    DAY = "day: Optional[date] = None\n    max: float = 0.0"

    @pytest.mark.parametrize("line", ["x = self.max", "x = max(d.max for d in self.cac_ngay)", "for day in self.cac_ngay:\n            x = day.max",
                                      "self.day = x", "x = self.phu.day == x.date()", "day = self.phu\n        x = day.max",
                                      "p = self.phu\n        x = p.day == x", "x = [p.day for p in self.cac_phu]", "p = DaMoCua(x)\n        x = p.day",
                                      "x = self.theo_thu[x.weekday()].day", "x = self._tim(x).day", "for i, p in enumerate(self.cac_phu):\n            x = p.day",
                                      "for _, p in self.kho.items():\n            x = p.day", "p = self.phu if x else None\n        x = p.day",
                                      "p = max(self.cac_phu, key=len)\n        x = p.day", "x = [p for p in self.cac_phu if p.day != x][-1].day",
                                      "p = None\n        for q in reversed(self.cac_phu):\n            p = p or q\n        x = p.day"])
    def test_its_own_fields_may_be_called_day_or_max(self, line):
        assert P.problems(_with("CLASS", f"{self.DAY}\n\n    def _phu(self, x):\n        {line}")) == []

    @pytest.mark.parametrize("line", [
        "now = bar.start + timedelta(minutes=1)\n        x = now.day", "now = bar.start\n        x = now.day > 15", "d = bar.start.date()\n        x = d.day",
        "now = bar.start if m else None\n        sau = now\n        x = sau.day", "x = (bar.start + timedelta(minutes=1)).day", "x = self.day.day",
        "x = bar.start.replace(minute=0).day", "x = datetime.combine(bar.start.date(), time(9)).day", "now, x = bar.start, m\n        x = now.day",
        "if (now := bar.start) and now.day > 3:\n            return []", "x = min(b.start for b in ctx.history).day", "x = _MOC.day",
        "x = [t.day for t in (b.start for b in ctx.history)]", "for d in {b.start.date() for b in ctx.history}:\n            x = d.day",
        "cu = [b.start for b in ctx.history]\n        x = cu[0].day", "x = sorted(b.start.date() for b in ctx.history)[-1].day",
        "x = (lambda t: t.day)(bar.start)", "x = next(b.start for b in ctx.history).day", "luc = {0: bar.start}\n        x = luc[0].day",
        "luc = (bar.start, m)\n        x = luc[0].day", "self.luc = bar.start\n        x = self.luc.day", "x = self.luc_vao.day", "x = self.cac_luc[0].day",
        "x = {b.start: b.close for b in ctx.history}\n        y = [t.day for t in x]", "p = self.phu if m else day\n        x = p.day",
        "for i, d in enumerate({b.start.date() for b in ctx.history}):\n            x = d.day", "p = self.phu\n        p = p or bar.start\n        x = p.day"])
    def test_a_day_of_the_month_is_refused_whatever_the_fields_are_called(self, line):
        """`now.day <= 3` là luật đầu tháng. Ngày là ngày giả nên luật đó chỉ đốt một lượt thi: phải từ chối lúc đăng ký."""
        own = self.DAY + "\n    luc_vao: Optional[datetime] = None\n    cac_luc: list[datetime] = field(default_factory=list)"
        assert any("ngày giả" in p for p in P.problems(_with("CLASS", own).replace("#BODY", line)))

    @pytest.mark.parametrize("kind,refused", [(": datetime", True), (": Optional[date]", True), (": date", True), ("", True), (": 'DaMoCua'", False), (": DaMoCua", False)])
    def test_a_date_handed_to_a_helper_is_still_a_date(self, kind, refused):
        helper = f"\n\n    def _dau_thang(self, luc{kind}) -> bool:\n        return luc.day == self.day"
        assert any("ngày giả" in p for p in P.problems(_with("CLASS", self.DAY + helper))) is refused

    @pytest.mark.parametrize("helper", [
        "def _nho(self, luc: datetime):\n        self.moc = luc\n        return self.moc.day", "def _xem(self, cap: tuple[DaMoCua, datetime]):\n        return cap[1].day"])
    def test_a_date_in_a_parameter_stays_a_date_under_another_name(self, helper):
        assert any("ngày giả" in p for p in P.problems(_with("CLASS", f"{self.DAY}\n\n    {helper}")))

    @pytest.mark.parametrize("line,refused", [
        ("x = [t.day for t in map(_ngay, ctx.history)]", True), ("theo = defaultdict(_ngay)\n        x = theo[0].day", True),
        ("for d, p in zip(map(_ngay, ctx.history), self.cac_phu):\n            x = d.day", True),
        ("for i, (p, d) in enumerate(zip(self.cac_phu, map(_ngay, ctx.history))):\n            x = d.day", True),
        ("for d, p in zip(map(_ngay, ctx.history), self.cac_phu):\n            x = p.day == d", False)])
    def test_a_date_is_followed_through_map_zip_and_enumerate(self, line, refused):
        own = _with("MODULE", "def _ngay(b):\n    return b.start.date()").replace("#CLASS", self.DAY).replace("#BODY", line)
        assert any("ngày giả" in p for p in P.problems(own)) if refused else P.problems(own) == []

    @pytest.mark.parametrize("helper,line,refused", [
        ("def _ngay(self, b):\n        return b.start.date()", "x = self._ngay(bar).day", True), ("def _ngay(self, b) -> date:\n        return b", "x = self._ngay(bar).day", True),
        ("def _gan(self, ds):\n        for b in ds:\n            yield b.start", "x = [t.day for t in self._gan(ctx.history)]", True),
        ("def _nho(self, b):\n        self.ds.append(b.start)", "x = self.ds[0].day", True), ("def _nho(self, b):\n        self.ds[0] = b.start", "x = self.ds[0].day", True),
        ("def _nho(self, b):\n        self.theo[b.start.date()] = self.phu", "x = self.theo[day].day", False),
        ("def _nho(self, b):\n        self.phu.them(b.start, b.close)", "x = self.phu.day == day", False),
        ("@classmethod\n    def moi(cls, b):\n        return cls()", "p = DaMoCua.moi(bar)\n        x = p.day == day\n        p.max = m", False),
        ("def _nho(self, b):\n        self.tim(b)[0] = b.start", "x = self.phu.day", False)])
    def test_a_date_is_followed_through_the_helpers_of_the_file(self, helper, line, refused):
        found = P.problems(_with("CLASS", f"{self.DAY}\n\n    {helper}").replace("#BODY", line))
        assert any("ngày giả" in p for p in found) if refused else found == []

    def test_a_field_may_be_called_today(self):
        own = _with("CLASS", "today: float = 0.0")
        assert P.problems(own.replace("#BODY", "self.today += m\n        x = self.phu.today")) == []
        assert P.problems(_with("BODY", "self.now = ts\n        x = self.now")) == []
        for line in ("x = datetime.today()", "x = date.today()", "x = bar.start.today()", "x = day.today()", "x = timedelta.today()",
                     "x = SignalAction.today", "gio = datetime\n        x = gio.today()"):
            assert P.problems(own.replace("#BODY", line)), line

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

    @pytest.mark.parametrize("line", ["p = self.phu\n        p.dinh = m", "p = self.cac_phu[0]\n        p.dinh += 1", "p = Phu(m)\n        p.dinh = m",
                                      "for p in self.cac_phu:\n            p.dinh = m", "p: Phu = self.phu\n        p.dinh = m",
                                      "if p := self.phu:\n            p.dinh = m", "for p, q in self.doi:\n            p.dinh = m",
                                      "p = None\n        for q in self.cac_phu:\n            p = p or q\n        p.dinh = m",
                                      "p = self.phu if m else Phu(m)\n        p.dinh = m", "p = self.tim(m)\n        p.dinh = m",
                                      "self.tim(m).dinh = m", "p, x = self.phu, bar.close\n        p.dinh = x",
                                      "p = [q for q in self.cac_phu if q.dinh][0]\n        p.dinh = m",
                                      "theo = defaultdict(Phu)\n        for b in ctx.history:\n            p = theo[b.start.date()]\n            p.dinh = b.high",
                                      "ds = list(map(Phu, [m]))\n        ds[0].dinh = m", "for p, b in zip(self.cac_phu, ctx.bars_today):\n            p.dinh = b.high",
                                      "for i, (p, b) in enumerate(zip(self.cac_phu, ctx.history)):\n            p.dinh = b.high",
                                      "for (p, b), c in zip(zip(self.cac_phu, ctx.history), ctx.bars_today):\n            p.dinh = b.high - c.low",
                                      "for p in filter(lambda q: q.dinh > m, self.cac_phu):\n            p.dinh = m"])
    def test_a_short_name_for_a_state_object_of_its_own(self, line):
        assert P.problems(_with("MODULE", self.PHU).replace("#BODY", line)) == []

    @pytest.mark.parametrize("line", ["for p in enumerate():\n            x = p", "x = [p for p in zip()]", "x = max()", "x = defaultdict()[0]"])
    def test_a_call_without_arguments_does_not_break_the_scanner(self, line):
        """Gọi thiếu đối số thì Python báo lúc chạy ở sân tập."""
        assert P.problems(_with("BODY", line)) == []

    def test_a_state_object_of_a_class_from_another_file(self):
        own = _with("MODULE", "from strategy.phu import Phu").replace("#BODY", "p = Phu(bar)\n        p.dinh = m")
        assert P.problems(own, frozenset({"dinh"})) == []

    def test_a_helper_function_may_update_a_state_object(self):
        assert P.problems(_with("MODULE", f"{self.PHU}\n\n\ndef _nang(p: Phu, x: float) -> None:\n    p.dinh = x")) == []

    @pytest.mark.parametrize("line", ["bar.dinh = m", "Bar.dinh = m", "phu.dinh = m", "ctx.history[0].dinh = m", "self.phu.khac = m",
                                      "self.phu._khac(m)", "p = math\n        p.dinh = m", "p = Phu\n        p.dinh = m",
                                      "p = self.phu\n        p = Phu\n        p.dinh = m", "p = self.phu\n        p.khac = m",
                                      "for p in (math, Phu):\n            p.dinh = m", "p = self.phu\n        for p in (Phu,):\n            p.dinh = m",
                                      "p = self.phu or timedelta\n        p.dinh = m", "q = SignalAction\n        p = q if m else None\n        p.dinh = m",
                                      "p = ctx.history[0]\n        p.dinh = m", "p = [timedelta][0]\n        p.dinh = m", "p = _CUA_SO\n        p.dinh = m",
                                      "p = [*(Phu, 1)]\n        p.dinh = m", "x = (p := Phu)\n        p.dinh = m",
                                      "p = [q for q in (Phu,)][0]\n        p.dinh = m", "p = {1: Phu}[1]\n        p.dinh = m",
                                      "x, p = self.phu, Phu\n        p.dinh = m", "*p, x = Phu, 1\n        p[0].dinh = m",
                                      "for b, p in zip(self.cac_phu, ctx.bars_today):\n            p.dinh = m",
                                      "for p, q in zip((Phu,), self.cac_phu):\n            p.dinh = m", "for p in zip(self.cac_phu, ctx.history):\n            p[1].dinh = m",
                                      "p, q = zip(self.cac_phu, ctx.history)\n        p[1].dinh = m", "ds = list(map(self.tim, ctx.history))\n        ctx.history[0].dinh = m",
                                      "p = max((Phu,))\n        p.dinh = m", "p = max(Phu, Phu)\n        p.dinh = m", "ds = list(map(max, ctx.history))\n        ds[0].dinh = m",
                                      "type(self).dinh = m", "lop = type(self)\n        lop.dinh = m", "p, x = *(Phu,), self.phu\n        p.dinh = m"])
    def test_other_objects_stay_closed(self, line):
        """Ghi vào một module hay một lớp là nhớ ở chỗ người duyệt không ngờ tới."""
        assert P.problems(_with("MODULE", self.PHU).replace("#BODY", line))

    def test_a_class_method_may_not_keep_state_in_the_class(self):
        assert P.problems(_with("MODULE", self.PHU + "\n\n    @classmethod\n    def nho(cls, x):\n        cls.dinh = x"))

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
        "_NHO = {}", "_DA_THAY = []", "_TAP = set()", "_GIO = (1, 2)\n_DAU = _GIO[_kho()]", "_CHO = timedelta(minutes=_kho())", "_HAI = 2 * _kho()", "_A = tuple([[]])", "_A = frozenset(_kho())", "_A = math.sqrt(_kho())", "Bar.close = 1.0", "Signal.reason = property(lambda s: 'x')",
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
        ("CLASS", "def them(cls):\n        cls.n = 1"), ("MODULE", "from strategy.indicators import adr_before as self"),
        ("BODY", "def self():\n            return 1"), ("BODY", "try:\n            m += 1\n        except ValueError as self:\n            pass")])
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
        assert "ngày giả" in why and "đặt tên khác" in why                                 # và nói cách viết khi không phải thế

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
        assert P.constants(_with("MODULE", "_BANG = ('22-01-05L', '23-01-30S', 7, -2.5)")) == n + 8
        assert P.constants(_with("BODY", "if m == 1:\n            raise ValueError('vì sao')")) == n + 1
        assert P.constants(HONEST.replace('reason=f"đà', 'reason="vì " + f"đà')) == n

    @pytest.mark.parametrize("line,more", [
        ("_A = (0.25, 14.75, 0.0125, 250.0, 120, 'LEN', 'nua cuoi')", 8), ("_A = 'LSLLSLSSLLSLSLSLSLLSLSLSLSLS'", 7), ("_A = 0.1234567890123", 4),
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

    @pytest.mark.parametrize("line,more", [
        ("_A = _hang(L, S, S, L, S, S, L, L, S, S)", 10), ("_A = dict(a=L, b=S, c=L, d=S, e=L, f=S, g=L, h=S, i=L, j=0.5)", 10),
        ("_A = _hang(L, S, S, L, S, a=S, b=L, c=True, d=None, e=0.5)", 10), ("_A = _hang((L, S), (S, L), 1, 2, 3, 4, 5, 6, 7, 8)", 12),
        ("_A = _hang(L, S, S, L, S, S, L, L, S)", 0), ("_A = Signal(act, ts, ma, stop_loss=a, take_profit=b, reason=c, qty=d, take_profits=e, breakeven_after_first_tp=f)", 0)])
    def test_a_table_written_as_calls_is_a_table_too(self, line, more):
        """Bảng 5 thứ × 61 khung giờ, mỗi thứ một lời gọi `hang(L, S, …)`: không câu nào quá rộng mà chẳng có con số nào để đếm."""
        assert P.constants(_with("MODULE", line)) == P.constants(HONEST) + more

    @pytest.mark.parametrize("slot,line", [
        ("BODY", "x = (" + " + ".join("LS" * 65) + ")[2]"), ("BODY", "x = self.bang(" + ", ".join("LS" * 65) + ")"),
        ("BODY", "x = L" + "".join(f"[{c}]" for c in "LS" * 65)), ("BODY", "x = dict(" + ", ".join(f"o{i}=L" for i in range(65)) + ")"),
        ("BODY", "if (" + " or ".join("LS" * 65) + "):\n            return []"),
        ("MODULE", "class Bang(NamedTuple):\n" + "\n".join(f"    o{i}: L" for i in range(65))),
        ("MODULE", "def _bang(" + ", ".join(f"o{i}" for i in range(65)) + "):\n    return o0")])
    def test_a_table_in_a_shape_nobody_would_write_a_rule_in(self, slot, line):
        """Bảng 270 ô nối bằng dấu cộng, bằng đối số, bằng tên trường: không có hằng số nào để đếm. Ý thật thà rộng nhất có 27 tên và số
        trong một câu lệnh, chiến lược cũ 57, lớp nhiều dòng nhất 19."""
        assert any("bảng" in p for p in P.problems(_with(slot, line)))

    def test_a_long_condition_is_still_a_rule(self):
        assert P.problems(_with("BODY", "x = (" + " and ".join(f"self.dieu_kien_{i}(m, bar.close)" for i in range(25)) + ")")) == []

    def test_each_line_of_a_long_block_is_counted_on_its_own(self):
        assert P.problems(_with("BODY", "if m:\n" + "\n".join(f"            self.a{i} = max(m, bar.high, bar.low, self.b{i})" for i in range(30)))) == []

    @pytest.mark.parametrize("line", ["x = bar.start.weekday() == 0", "x = m > 0.35 * 25", "x = f'{m:.1f} điểm'"])
    def test_calendar_effects_and_ordinary_numbers_are_fine(self, line):
        assert P.problems(_with("BODY", line)) == []


class TestProblemText:
    def test_it_names_the_line_and_the_reason(self):
        text = P.problems(_with("MODULE", "import os"))[0]
        assert "dòng 16" in text and "os" in text

    @pytest.mark.parametrize("line,why", [
        ("import numpy as np", "math, bisect, itertools, strategy"), ("from collections.abc import Hashable", "collections.abc chỉ cho lấy.*Sequence"),
        ("from typing import Protocol", "typing chỉ cho lấy.*Sequence"), ("_A = 1e9", "math.inf"), ("_A = 585", r"time\(9, 45\)"), ("_A = timedelta(seconds=900)", r"timedelta\(minutes=15\)"),
        ("_A = {1: 2}", "tuple"), ("_A = [1, 2]", "tuple"), ("_A = _kho()", "hằng số"),
        ("import strategy.indicators as ind", "viết: from strategy.indicators import <tên hàm>"),
        ("from strategy import indicators", "viết: from strategy.indicators import <tên hàm>")])
    def test_it_says_what_to_write_instead(self, line, why):
        assert any(re.search(why, p) for p in P.problems(_with("MODULE", line)))

    @pytest.mark.parametrize("line,why", [
        ("match m:\n            case 0:\n                return []", "if/elif"), ("p = self.tim(m)\n        p.dinh = m", r"self\.<tên>\.dinh"),
        ("x = '{:.1f}'.format(m)", "f-string"), ("x = self.ma.format()", "đặt tên khác"), ("print(m)", "print.*không dùng được trong ý"), ("x = day.day <= 3", "trường của mình.*đặt tên khác"),
        ("for day in self.cac_phu:\n            x = day.max", "trường của một lớp.*khai kiểu")])
    def test_it_says_how_to_rewrite_a_line_of_the_rule(self, line, why):
        assert any(re.search(why, p) for p in P.problems(_with("BODY", line)))

    @pytest.mark.parametrize("source,why", [
        ("x = 1\ny = (\n", "dòng 2: không phải Python"), ("x = 1\0", "không phải Python"), (b"# coding: khong-co\nx = 1\n", "không phải Python"),
        (b"x = '\xff'\n", "không phải Python"), ("x = " + "a.b + " * 3000 + "a", "lồng quá 100 tầng"), ("x = " + "a + " * 100_000 + "a", "lồng quá 100 tầng"),
        ("x = " + "-" * 900 + "a", "lồng quá 100 tầng")], ids=["cú pháp", "byte 0", "bảng mã lạ", "byte lạ", "nối 3.000", "nối 100.000", "900 dấu trừ"])
    def test_broken_python_is_a_problem_not_a_crash(self, source, why):
        assert re.search(why, P.problems(source)[0])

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
        ("đà {m:+.1f}", "vào lệnh {m:.2f}"), ("0.4", "-0.4"),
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
