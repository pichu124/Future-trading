"""Tiến trình chấm: ý làm gì cũng chỉ ra được ĐẠT hoặc KHÔNG đúng luật; lỗi của máy thì không bao giờ là KHÔNG. Nến giả."""
import json
import re
import shutil
import subprocess
import sys
from dataclasses import replace

import pytest

from backtest.exam import child, registry
from backtest.exam.child import BAD_BARS, BROKEN, FAILED, PASSED
from backtest.exam.idea_process import IdeaDied, IdeaFault
from backtest.exam.run import child as run_child
from backtest.exam.rules import RULES
from tests.exam_tools import IDEA, LAST, REPO, WINDOWS, edit, exam_store, sessions, small_tree, write_manifest

START = "        day, now = "


def idea(line, top=""):
    """Ý mẫu (theo đà, kho thi có đà ⇒ ĐẠT) thêm `line` ở đầu `on_bar`; bỏ qua bộ soát code."""
    return IDEA.replace("from datetime import", f"{top}\nfrom datetime import", 1).replace(START, f"        {line}\n{START}")


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("cham")
    root, store = small_tree(tmp / "cay"), exam_store(tmp / "kho")
    edit(root / "backtest/exam/idea_process.py", "BAR_TICKS = 120", "BAR_TICKS = 3")
    write_manifest(root, store)
    return root, store


@pytest.fixture
def grade(world, tmp_path):
    root, store = world

    def go(code, mode="score", root=root, store=store):
        name = f"z_{tmp_path.name}"
        (root / f"strategy/{name}.py").write_text(code, encoding="utf-8")
        f = root / registry.IDEAS / "001.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        record = {"id": "001", "title": "Ý mẫu", "strategy": f"strategy.{name}:FirstHour", "min_per_day": 0.56, "yard": {"entries": []},
                  "frozen": dict.fromkeys(("trees", "bars", "rules")), "seen": [], "registered": "2027-01-05T09:00:00", "approval": None}
        f.write_text(json.dumps(record), encoding="utf-8")
        return run_child(root, mode, "001", *([store, tmp_path / "bao_cao.html"] if mode == "score" else []))
    return go


class TestScoring:
    def test_a_real_edge_passes_and_only_then_there_is_a_report(self, grade, tmp_path):
        assert grade(IDEA) == (PASSED, "")
        page = (tmp_path / "bao_cao.html").read_text(encoding="utf-8")
        assert "KHÔNG dán vào phiên AI" in page and "Win rate" in page
        need = replace(RULES, sessions=tuple(len(sessions(d, LAST)) for d in WINDOWS)).busy_days
        assert re.findall(r"ngày có lệnh \(cần ít nhất (\d+)\)", page) == [str(n) for n in need]

    def test_an_idea_that_loses_leaves_no_report_behind(self, grade, tmp_path):
        assert grade(IDEA.replace("side = 1 if move > 0 else -1", "side = -1 if move > 0 else 1")) == (FAILED, "")
        assert not (tmp_path / "bao_cao.html").exists()

    @pytest.mark.parametrize("line,top", [
        ("os._exit(61)", "import os"), ("raise SystemExit(61)", ""), ("raise ValueError(f'giá {bar.close}')", ""),
        ("print(bar.close, flush=True); os.write(1, b'4000.1'); raise MemoryError", "import os"),
        ("while True: pass", ""),
        ("return [Signal(SignalAction.ENTER_LONG, bar.start, bar.symbol, stop_loss=float('nan'), qty=1)]", ""),
        ("return [Signal(SignalAction.ENTER_LONG, bar.start, 'VN30F2509', stop_loss=1.0, qty=1)]", ""),
    ], ids=["mã thoát của ĐẠT", "SystemExit", "lỗi kèm giá", "hết bộ nhớ", "lặp vô tận", "stop NaN", "hợp đồng khác"])
    def test_an_idea_that_misbehaves_on_real_bars_has_failed_and_nothing_is_said(self, grade, tmp_path, line, top):
        """Trượt trong im lặng: thoát ra bằng cách khác thì ý thua lỗ có đường né chữ KHÔNG."""
        assert grade(idea(line, top)) == (FAILED, "")
        assert not (tmp_path / "bao_cao.html").exists()

    def test_dying_at_a_different_place_each_time_is_the_machines_fault(self, grade):
        code, said = grade(idea("os.dem = getattr(os, 'dem', 0) + 1\n        if os.dem == 1 + os.getpid() % 997: os._exit(1)", "import os"))
        assert code == BROKEN and "hai chỗ khác nhau" in said and not re.search(r"\d", said)

    def test_a_fault_of_the_grader_names_a_line_and_no_price(self, grade, world, tmp_path):
        root = tmp_path / "cay_hong"
        shutil.copytree(world[0], root)
        edit(root / "backtest/exam/rules.py", "        width = adr.get(d)\n", "        width = 1 / 0 if t.exit_price else 0\n")
        code, said = grade(IDEA, root=root)
        assert code == BROKEN and re.fullmatch(r"máy chấm hỏng: ZeroDivisionError ở backtest/exam/rules\.py:\d+", said)

    def test_nothing_but_the_told_line_leaves_the_process(self):
        """Thư viện in cảnh báo, máy chấm in nhầm, tiến trình con in: không chữ nào ra tới màn hình."""
        code = ("import os, sys, warnings\nfrom backtest.exam import child\ntell = child._mute()\nprint('giá 1', flush=True)\n"
                "warnings.warn('giá 2')\nos.write(1, b'3'), os.write(2, b'4'), os.system('echo 5')\ntell('xong')")
        done = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=REPO, capture_output=True)
        assert (done.stdout.decode(), done.stderr, done.returncode) == ("xong", b"", 0)

    @pytest.mark.skipif(sys.platform == "win32", reason="Windows không có RLIMIT_CORE")
    def test_a_crash_leaves_no_copy_of_the_memory(self):
        """Bản chụp bộ nhớ có đủ giá của kỳ thi."""
        code = ("import resource as r\nfrom backtest.exam import child\nhard = r.getrlimit(r.RLIMIT_CORE)[1]\n"
                "r.setrlimit(r.RLIMIT_CORE, (hard, hard))\nchild._no_crash_dump()\nprint(hard != 0, r.getrlimit(r.RLIMIT_CORE))")
        done = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=REPO, capture_output=True, encoding="utf-8")
        if done.stdout.startswith("False"):
            pytest.skip("máy này vốn đã cấm bản chụp bộ nhớ")
        assert done.stdout.strip() == "True (0, 0)", done.stderr

    def test_a_crash_outside_the_grading_names_only_its_kind(self, grade, world, tmp_path):
        root = tmp_path / "cay_hong"
        shutil.copytree(world[0], root)
        edit(root / "backtest/exam/bars.py", "class BarsError(", "raise ValueError('giá 1234.5')\n\n\nclass BarsError(")
        assert grade(IDEA, root=root) == (1, "ValueError")

    def test_an_idea_that_cannot_even_start_was_not_examined(self, grade):
        code, said = grade(IDEA + "\nraise ImportError('thiếu thư viện')\n")
        assert code == BROKEN and "thiếu thư viện" in said

    def test_other_bars_than_the_registered_ones(self, grade, world, tmp_path):
        store = tmp_path / "kho_thieu"
        shutil.copytree(world[1], store)
        (store / "VN30F1M/2025-06.parquet").unlink()
        code, said = grade(IDEA, store=store)
        assert code == BAD_BARS and "VN30F1M/2025-06" in said and not re.search(r"\d\.\d", said)


class TestRehearsal:
    """Cùng một đường với chấm thật, chỉ khác là nến giả ⇒ lỗi được kể hết."""

    def test_the_last_line_is_the_answer_even_when_the_idea_prints(self, grade):
        code, said = grade(idea("print('ồn ào', flush=True)"), "rehearse")
        assert code in (PASSED, FAILED) and set(json.loads(said.splitlines()[-1])) == {"trades", "fingerprint"}

    @pytest.mark.parametrize("line", ["x = 1 / (bar.interval_s - 60)", "raise SystemExit(61)"])
    def test_an_error_is_shown_in_full(self, grade, line):
        code, said = grade(idea(line), "rehearse")
        assert code == BROKEN and line in said

    def test_an_error_before_the_grading_is_shown_too(self, grade, world, tmp_path):
        root = tmp_path / "cay_hong"
        shutil.copytree(world[0], root)
        edit(root / "backtest/exam/fake.py", "def write_store(", "def write_store_(")
        code, said = grade(IDEA, "rehearse", root=root)
        assert code not in (PASSED, FAILED) and "write_store" in said


class TestDeathOfTheIdea:
    """Tiến trình của ý chết: do ý thì lần nào cũng chết ở đúng nến đó."""

    @pytest.mark.parametrize("ends,want", [(["ok"], "ok"), ([IdeaDied(5), "ok"], "ok"), ([IdeaDied(5), IdeaDied(5)], IdeaFault),
                                           ([IdeaDied(5), IdeaDied(6)], IdeaDied), ([IdeaFault("x")], IdeaFault)])
    def test_played_again_once(self, ends, want):
        left = list(ends)

        def play():
            x = left.pop(0)
            if isinstance(x, Exception):
                raise x
            return x
        if want == "ok":
            assert child._twice(play) == "ok"
        else:
            with pytest.raises(IdeaFault) as e:
                child._twice(play)
            assert type(e.value) is want
        assert left == []
