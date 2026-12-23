"""Phòng thi đứng riêng: bot không dùng nó, và ngoài nó không code nào xin đọc nến phòng thi (CLAUDE.md mục 6b)."""
import ast
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BOT = ("core", "feeds", "recorder", "strategy", "risk", "brokers", "live", "monitoring", "utils")


def _files(*folders):
    return [f for d in folders for f in sorted((REPO / d).rglob("*.py"))]


def _imports(f):
    """Mọi module mà file này import, kể cả import trong hàm; `from a import b` tính cả a và a.b."""
    out = set()
    for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            out |= {n.module} | {f"{n.module}.{a.name}" for a in n.names}
    return out


def test_no_bot_module_imports_the_exam_room():
    assert len(_files(*BOT)) > 30
    assert [str(f) for f in _files(*BOT) if any(m.startswith("backtest.exam") for m in _imports(f))] == []


def test_only_the_exam_room_asks_for_exam_bars():
    """Mục đích "exam" chỉ được viết trong `backtest/exam/`; nơi định nghĩa hàng rào thì không gọi ai."""
    asks = [f.relative_to(REPO).as_posix() for f in _files(*BOT, "backtest", "scripts")
            if any(isinstance(n, ast.Constant) and n.value == "exam" for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))))]
    assert {a for a in asks if not a.startswith("backtest/exam/")} == {"backtest/fence.py"}
    assert "backtest/exam/child.py" in asks
