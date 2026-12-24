"""Đồ dùng chung của các test phòng thi."""
import re
import shutil
from contextlib import nullcontext
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from backtest.exam import bars, fake, registry
from core.calendar import TradingCalendar

REPO = Path(__file__).resolve().parent.parent
CAL = TradingCalendar.default()
IDEA = (REPO / "tests" / "exam_idea.py").read_text(encoding="utf-8")
FIRST, WINDOWS, LAST = date(2025, 6, 10), (date(2025, 6, 24), date(2025, 7, 1)), date(2025, 7, 21)      # kỳ thi thu nhỏ
YARD_PARTS = (date(2025, 7, 22), date(2025, 8, 8)), (date(2026, 9, 25), date(2026, 10, 14))             # sân tập thu nhỏ


def local(idea):
    """Cửa vào cho một lớp viết ngay trong test: chơi trong cùng tiến trình, mỗi lượt một đối tượng mới."""
    return lambda: nullcontext(idea())


def sessions(first: date, last: date) -> list[date]:
    return [d for d in (first + timedelta(days=i) for i in range((last - first).days + 1)) if CAL.is_trading_day(d)]


def edit(f: Path, old: str, new: str) -> None:
    text = f.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{f.name}: {old}"
    f.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def choose(f: Path, **choices) -> None:
    """Điền các ô của mục `exam:` trong settings.yaml, dù đang trống hay đã có số."""
    text = f.read_text(encoding="utf-8")
    for key, value in choices.items():
        text, n = re.subn(rf"(?m)^(  {key}:)[ \t]*[^ \t#\r\n]+", rf"\1 {value}", text)
        assert n == 1, f"{f.name}: {key}"
    f.write_text(text, encoding="utf-8", newline="\n")


def small_tree(root: Path) -> Path:
    """Bản chép code thật, chỉ thu nhỏ kỳ thi, sân tập và số lần lật dấu để mỗi lượt chấm mất vài giây."""
    for d in registry.CODE_DIRS:
        shutil.copytree(REPO / d, root / d, ignore=shutil.ignore_patterns("__pycache__"))
    rules, room = root / "backtest/exam/rules.py", root / "backtest/exam/room.py"
    edit(rules, "(date(2020, 1, 1), date(2022, 1, 1))", repr(WINDOWS).replace("datetime.", ""))
    edit(rules, "first_day: date = date(2019, 10, 1)", f"first_day: date = {FIRST!r}".replace("datetime.", ""))
    edit(rules, "(1255, 756)", str(tuple(len(sessions(d, LAST)) for d in WINDOWS)))
    edit(rules, "2_000_000", "20_000")
    edit(room, "cuts: int = 10, levels: int = 10", "cuts: int = 1, levels: int = 2")
    edit(room, "round(false_alarm(list(scores.values()), len(scores) / len(days), rules, new), 4)", "1.1")      # tám ngày thì không đo được
    edit(root / "backtest/fence.py", "(date(2025, 12, 31), YARD)", f"({YARD_PARTS[0][1]!r}, YARD)".replace("datetime.", ""))
    edit(root / "backtest/fence.py", "(date(2026, 3, 24), OOS_A)",
         f"({YARD_PARTS[1][0] - timedelta(days=1)!r}, OOS_A)".replace("datetime.", ""))
    choose(root / "config/settings.yaml", fill_cost="measured", stop_fill=0.25)
    return root


def exam_store(store: Path) -> Path:
    """Kho nến giả có đà thật, ở mức giá 4.000 (kho diễn tập ở mức 1.000), phủ kỳ thi và sân tập thu nhỏ."""
    fake.write_store(store, sessions(FIRST, YARD_PARTS[0][1]) + sessions(*YARD_PARTS[1]), seed=21, trend=3.0)
    for f in store.rglob("*.parquet"):
        df = pd.read_parquet(f)
        df[["open", "high", "low", "close"]] += 3000
        df.to_parquet(f)
    return store


def write_manifest(root: Path, store: Path) -> None:
    registry.write_json_atomic(bars.manifest(store, LAST), root / registry.MANIFEST)
