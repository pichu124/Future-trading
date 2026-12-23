"""Soát tĩnh code của ý trước khi khoá: chỉ được tính từ nến đưa vào, không có đường nhìn trước hay thuộc lòng lịch sử."""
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
from core.settings import Settings
from strategy.base import StrategyContext

_CUA_SO = timedelta(minutes=5)
#MODULE


@dataclass
class DaMoCua:
    nguong: float = 0.4
    _da_quyet: set = field(default_factory=set)
    #CLASS

    @classmethod
    def from_settings(cls, s: Settings) -> "DaMoCua":
        #SETTINGS
        return cls()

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

    @pytest.mark.parametrize("name", ["baseline_orb", "morning_momentum", "trend_day", "vwap_reversion", "gap_fade",
                                      "prev_day_reversal", "late_momentum", "signals", "indicators"])
    def test_strategies_already_in_the_repo_pass(self, name):
        assert P.problems((REPO / "strategy" / f"{name}.py").read_text(encoding="utf-8")) == []


class TestCheatsAreRefused:
    @pytest.mark.parametrize("line", [
        "import os", "import sys", "import socket", "import subprocess", "import random", "import gc", "import atexit",
        "import logging", "import numpy as np", "import pandas", "import importlib", "import inspect", "import time as t",
        "from core.models import *", "from core.models import Position", "from backtest import engine", "from . import base",
        "from backtest.fence import check", "from datetime import timezone",
        # thư viện chuẩn mang theo sys, builtins, random ⇒ chỉ được lấy từng tên có trong danh sách
        "from typing import sys", "from enum import bltns", "from statistics import random", "from collections import _sys",
        "import typing", "import statistics", "import collections", "import enum", "from math import *",
        "from strategy.base import __builtins__", "from math import __loader__ as x",
    ])
    def test_import_outside_the_short_list(self, line):
        assert P.problems(_with("MODULE", line))

    @pytest.mark.parametrize("line", [
        "_NHO = {}", "_DA_THAY = []", "_TAP = set()", "Bar.close = 1.0", "Signal.reason = property(lambda s: 'x')",
        "print('import')", "for _i in range(3): pass", "_X = open", "timedelta.nho = 1",
    ])
    def test_shared_state_or_work_at_import_time(self, line):
        assert P.problems(_with("MODULE", line))

    def test_a_function_may_carry_a_constant_but_not_a_memory(self):
        """`f.history_days = 10` ở mức module là khai báo; `f.dem += 1` trong hàm là nhớ từ nến này, lượt này sang lượt khác."""
        module = _with("MODULE", "def _dem():\n    return 0\n\n\n_dem.n = 0")
        assert P.problems(module) == []
        assert P.problems(module.replace("#BODY", "_dem.n += 1"))

    @pytest.mark.parametrize("line", ["x = bar._fields", "x = ctx._cache", "x = SignalAction._member_map_"])
    def test_private_parts_of_other_objects(self, line):
        assert P.problems(_with("BODY", line))

    def test_mutable_class_attribute_shared_by_all_runs(self):
        assert P.problems(_with("CLASS", "chung = set()"))

    @pytest.mark.parametrize("line", [
        "s.raw['fees'].update(tax_vnd_per_contract=0)", "s.raw = {}",
    ])
    def test_touching_the_shared_settings(self, line):
        assert P.problems(_with("SETTINGS", line))

    @pytest.mark.parametrize("line", [
        "open('x')", "print(bar.close)", "eval('1')", "exec('1')", "__import__('os')", "getattr(bar, 'close')",
        "setattr(bar, 'close', 1.0)", "globals()", "vars(bar)", "hash('x')", "id(bar)", "input()",
        "object.__setattr__(bar, 'high', 1.0)", "bar.__class__", "type(bar).__dict__", "().__class__.__bases__",
        "bar.high = 1.0", "ctx.history = ()", "del bar.high",
        "datetime.now()", "datetime.today()", "datetime.fromtimestamp(0)", "__loader__", "__spec__",
        "'{0.__class__}'.format(bar)", "'{x}'.format_map({})", "format(bar.start, '%Y')", "ctx.path('x')",         # leo vào ruột đối tượng bằng chữ
        "match bar:\n            case Bar(close=x):\n                m = x",
    ])
    def test_escape_hatches_inside_a_method(self, line):
        assert P.problems(_with("BODY", line))

    def test_swallowing_every_error_is_refused(self):
        assert P.problems(_with("BODY", "try:\n            m += 1\n        except Exception:\n            pass"))

    def test_global_statement(self):
        assert P.problems(_with("BODY", "global _CUA_SO"))


class TestMemorisedHistoryIsRefused:
    """AI biết sơ diễn biến 2018–2025: cấm mọi cách gọi tên một ngày, một năm hay một mức giá cụ thể."""

    @pytest.mark.parametrize("line", [
        "x = '2021-03-10'", "x = '10/03/2021'", "x = 'VN30F2103'", "x = '41I1E1000'", "x = 20210310",
        "x = datetime(2021, 3, 10)", "x = bar.start.year", "x = bar.start.year == 2021", "x = bar.start.toordinal()",
        "x = bar.start.isoformat()", "x = bar.start.strftime('%Y%m%d')", "x = bar.start.timestamp()",
        "x = bar.start.isocalendar()", "x = bar.symbol == 'VN30F2103'", "x = bar.symbol[5:7] == '21'", "x = bar.symbol.endswith('3')",
        "x = f'{bar.start:%Y-%m}'", "x = (bar.start - datetime.min).days", "x = bar.close > 1250.0", "x = bar.close > 1_000",
    ])
    def test_naming_a_date_a_contract_or_a_price_level(self, line):
        assert P.problems(_with("BODY", line))

    def test_month_and_day_together_name_a_date(self):
        """Từng cái riêng là hiệu ứng lịch (đầu tháng, tháng Giêng); ghép lại thì né được đúng tuần sập năm 2022."""
        assert P.problems(_with("BODY", "x = bar.start.month == 5 and bar.start.day > 10"))
        assert P.problems(_with("BODY", "x = day.month\n        y = bar.start.day"))

    def test_dates_may_appear_in_the_reason_text_of_a_signal(self):
        assert P.problems(HONEST.replace('f"đà {m:+.1f}"', 'f"đà ngày {day:%d/%m}: {m:+.1f}"')) == []

    @pytest.mark.parametrize("line", ["_BANG = 'LSLLSLSSLLSLSLSLSLLSLSLSLSLSLLSLSLSLSLSLS'", "_BANG = b'LSLL'"])
    def test_a_table_written_as_text(self, line):
        assert P.problems(_with("MODULE", line))

    def test_a_long_error_message_is_not_a_table(self):
        assert P.problems(_with("BODY", "if self.nguong <= 0:\n            raise ValueError(f'nguong phải là số dương, đơn vị ADR, nhận {self.nguong}')")) == []

    def test_a_long_table_of_numbers(self):
        table = ", ".join(str(i % 7) for i in range(P.MAX_NUMBERS + 1))
        assert P.problems(_with("MODULE", f"_BANG = ({table})"))

    @pytest.mark.parametrize("line", ["x = bar.start.weekday() == 0", "x = bar.start.day <= 3", "x = bar.start.month == 1",
                                      "x = m > 0.35 * 25", "x = f'{m:.1f} điểm'"])
    def test_calendar_effects_and_ordinary_numbers_are_fine(self, line):
        assert P.problems(_with("BODY", line)) == []


class TestProblemText:
    def test_it_names_the_line_and_the_reason(self):
        text = P.problems(_with("MODULE", "import os"))[0]
        assert "dòng 17" in text and "os" in text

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
