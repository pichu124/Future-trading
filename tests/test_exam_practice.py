"""Sân tập: thử nhiều ý một lượt bằng máy chấm của phòng thi, mỗi lần đo một dòng trong sổ riêng. Chỉ nến giả."""
import hashlib
import io
import json
import re
import shutil
import time
from contextlib import redirect_stdout
from datetime import date, datetime

import pandas as pd
import pytest

from backtest import fence
from backtest.exam import __main__ as cli
from backtest.exam import bars, fake, lock, practice, registry, room
from backtest.exam import run as R
from backtest.robustness import count_logged_trials
from scripts import import_entrade_1m
from tests.exam_tools import CAL, REPO, edit, exam_store, sessions, small_tree, write_manifest
from tests.test_exam_run import LOG, commit, enrol, git, unsettle
from tests.test_template import IDEA

NOW = datetime(2027, 1, 9, 9)
FOLDER = "research/exam/yard/2027-01"
OFTEN = IDEA.replace("0.1", "0.01")                                                                        # gần như ngày nào cũng có lệnh
IDEAS = {
    "chieu_nguoc": OFTEN.replace("side: int = 1", "side: int = -1").replace("Kiểu: đà trong ngày", "Kiểu: Đảo chiều."),
    "gio_dau": OFTEN,                                                                                      # kho giả có đà ⇒ lãi
    "im_lang": OFTEN.replace("today[0].open", "today[-1].close"),                                           # tín hiệu luôn bằng 0
}


def write(root, name, text):
    f = root / FOLDER / f"{name}.py"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8", newline="\n")
    commit(root)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("san_tap")
    root = small_tree(tmp / "repo")
    exam_store(tmp / "kho")
    (root / "research/log.md").parent.mkdir()
    (root / "research/log.md").write_text(LOG, encoding="utf-8", newline="\n")
    git(tmp, "init", "-q", "--template=", "-b", "main", root)
    for name, text in IDEAS.items():
        write(root, name, text)
    return tmp


@pytest.fixture
def root(built, tmp_path):
    shutil.copytree(built / "repo", tmp_path / "repo")
    return tmp_path / "repo"


@pytest.fixture
def go(built, root):
    def go(*what, store=built / "kho"):
        return cli.main(["--store", str(store), "try", *map(str, what)], place=lock.Place(root, root.parent / "state"), now=NOW)
    return go


def rows(root):
    return [json.loads(ln) for ln in (root / registry.YARD_LOG).read_text(encoding="utf-8").splitlines()]


@pytest.fixture(scope="module")
def tried(built, tmp_path_factory):
    """Cả ba ý một lượt, bằng máy chấm thật: (kho code, mã thoát, màn hình)."""
    root = tmp_path_factory.mktemp("mot_luot") / "repo"
    shutil.copytree(built / "repo", root)
    with redirect_stdout(io.StringIO()) as said:
        code = cli.main(["--store", str(built / "kho"), "try", f"{root}/{FOLDER}"], place=lock.Place(root, root.parent / "state"), now=NOW)
    return root, code, said.getvalue()


class TestABatch:
    def test_every_measurement_is_a_line_in_its_own_book(self, tried):
        root, code, _ = tried
        assert code == 0
        got = {r["strategy"]: r for r in rows(root)}
        assert set(got) == {f"{FOLDER}/{n}.py" for n in IDEAS}
        bad, good, silent = (got[f"{FOLDER}/{n}.py"] for n in IDEAS)
        assert good["net_adr"] > 0 > bad["net_adr"] and good["trades"] == bad["trades"] > 0
        assert good["date"] == "2027-01-09" and good["idea"] == "" and good["commit"] == git(root, "rev-parse", "HEAD")
        assert good["title"] == "Đà của giờ đầu." and good["kind"] == "đà trong ngày"
        assert good["numbers"] == {"side": "1", "threshold": "0.01", "hold": "60", "stop_adr": "0.4"} and bad["numbers"]["side"] == "-1"
        assert "không ra tín hiệu nào" in silent["refused"] and "entries" not in good
        for r in got.values():                                                                              # biết chắc đã thử file nào
            assert r["code"] == hashlib.sha256((root / r["strategy"]).read_bytes()).hexdigest()

    def test_the_book_of_trials_is_untouched(self, tried):
        root, _, _ = tried
        assert (root / "research/log.md").read_text(encoding="utf-8") == LOG
        assert count_logged_trials(root / "research/log.md") == registry.RULES.old_trials

    def test_the_screen_says_which_ones_may_be_registered_and_why_not(self, tried):
        _, _, said = tried
        line = {n: next(ln for ln in said.splitlines() if ln.startswith(n + " ")) for n in IDEAS}
        assert [ln.split()[0] for ln in said.splitlines()[2:-2]] == ["chieu_nguoc", "gio_dau", "im_lang"]             # không xếp theo lãi
        assert "1/3 ý đủ điều kiện đăng ký" in said and "đủ điều kiện đăng ký" in line["gio_dau"]
        assert "lãi ròng ở sân tập phải dương" in line["chieu_nguoc"] and "đủ điều kiện" not in line["chieu_nguoc"]
        assert "không ra tín hiệu nào" in line["im_lang"]
        assert "3 lần đo, 2 luật, 2 kiểu" in said and "không phải bằng chứng" in said and registry.YARD_LOG in said

    def test_registering_the_same_file_measures_the_same_numbers(self, tried, built, tmp_path):
        """Thử nhanh bỏ hai phép soi (nhìn trước, nhớ giá) chứ không đo khác."""
        root, tree = tried[0], tmp_path / "cay"
        R.export(lock.Place(root, tmp_path / "state"), "HEAD", tree)
        shutil.copyfile(root / FOLDER / "gio_dau.py", tree / "strategy/gio_dau.py")
        full, quick = R.measure(tree, "strategy.gio_dau:FirstHour", built / "kho"), rows(root)
        quick = next(r for r in quick if r["strategy"].endswith("gio_dau.py"))
        assert {k: quick[k] for k in full if k != "entries"} == {k: v for k, v in full.items() if k != "entries"}


def test_the_sample_in_the_guide_is_accepted(root):
    guide = (REPO / "docs/san_tap.md").read_text(encoding="utf-8")
    write(root, "mau", guide.split("```python\n")[1].split("```")[0])
    x, = practice.ideas(root, [root / FOLDER / "mau.py"], "HEAD")
    assert x.spec == "strategy.mau:FirstHour" and x.note["kind"] == "đà trong ngày" and practice.FOLDER in guide


class TestRefusedBeforeMeasuring:
    @pytest.fixture(autouse=True)
    def never_measured(self, monkeypatch):
        monkeypatch.setattr(R, "measure", lambda *a, **k: pytest.fail("đo khi chưa đủ điều kiện"))

    @pytest.mark.parametrize("change,why", [
        (("Kiểu: đà trong ngày\n", ""), "thiếu dòng 'Kiểu: …'"),
        (("Lý do: người mua đuổi cả buổi vì không muốn lỡ.\n", "Lý do:\n"), "thiếu dòng 'Lý do: …'"),
        (("Nguồn: test\n", ""), "thiếu dòng 'Nguồn: …'"),
        (("Đà của giờ đầu.\n", "\n"), "thiếu tên ý ở dòng đầu"),
        (("    def signal", "    nho = []\n\n    def signal"), "ở cấp lớp chỉ đặt được hằng số"),
        (("0.1\n", "1650.5\n"), "giống mức giá"),
        (("@dataclass\n", "class Hai:\n    pass\n\n\n@dataclass\n"), "đúng một lớp"),
        (("(Template)", ""), "không kế thừa Template"),
        (("(Template)", "(Template, dict)"), "không kế thừa Template"),
        (("from strategy.template import", "from strategy.trend_day import"), "không kế thừa Template"),
        (("@dataclass\nclass", "class"), "thiếu @dataclass"),
        (("def signal", "def tin_hieu"), "thiếu hàm signal"),
        (("    stop_adr: float = 0.4\n", ""), "thiếu số stop_adr"),
        (("    stop_adr: float = 0.4\n", "    stop_adr: float\n"), "thiếu số stop_adr"),
        (("    threshold: float = 0.1\n", "    threshold: float = NGUONG\n"), "số threshold phải viết thẳng ra"),
        (("    def signal", "    history_days = 30\n\n    def signal"), "viết kèm kiểu: `history_days: int = 30`"),        # không thì vẫn là 10
        (("    hold: int = 60\n", "    hold = 60\n"), "viết kèm kiểu: `hold: int = 60`"),
        (("    def signal", "    _adr: float = 0.5\n\n    def signal"), "đặt lại _adr"),
        (("    def signal", "    on_bar = khac\n\n    def signal"), "đặt lại on_bar"),
        (("    def signal", "    def on_bar(self, bar, ctx):\n        return []\n\n    def signal"), "đặt lại on_bar"),
        (("    def signal", "    def __init__(self):\n        self.k = 1\n\n    def signal"), "đặt lại __init__"),
        (("    def signal", "    def __post_init__(self):\n        self.k = 1\n\n    def signal"), "đặt lại __post_init__"),
        (("            return None\n", "            self.hold = 1\n            return None\n"), "dòng 23: sửa .hold"),            # chốt lời
        (("            return None\n", "            del self.hold\n            return None\n"), "dòng 23: sửa .hold"),
        (("            return None\n", "            toi = self\n            toi.stop_adr *= 2\n            return None\n"), "sửa .stop_adr"),
        (("            return None\n", "            self._today = today\n            return None\n"), "sửa ._today"),
        (("def signal", "def signal("), "không phải Python hợp lệ"),
        (("from strategy.template import Template\n", "from strategy.template import Template\nfrom strategy.chua_co import x\n"),
         "chưa có strategy/chua_co.py"),
    ])
    def test_what_the_file_lacks_is_named(self, root, go, capsys, change, why):
        assert IDEA.count(change[0]) >= 1
        write(root, "gio_dau", IDEA.replace(*change, 1))
        assert go(root / FOLDER) == 1
        err = capsys.readouterr().err
        assert why in err and f"{FOLDER}/gio_dau.py" in err and "Chưa đo ý nào" in err and not ("viết kèm kiểu" in why and "thiếu số" in err)
        assert "chieu_nguoc" not in err and not (root / registry.YARD_LOG).exists()

    def test_an_idea_may_keep_things_of_its_own(self, root):
        """Trường riêng, hàm riêng, `morning`, `history_days` đều của ý: khuôn chỉ giữ phần vào và ra."""
        write(root, "rieng", IDEA.replace("    def signal", "    history_days: int = 2 * 15\n    rong: float = 0.0\n\n    def morning(self, history, adr):\n"
                                                            "        self.rong, self.cao = adr, self.dinh(history)\n\n    def dinh(self, history):\n"
                                                            "        return max(b.high for b in history)\n\n    def signal"))
        assert practice.ideas(root, [root / FOLDER / "rieng.py"], "HEAD")[0].note["numbers"]["hold"] == "60"

    def test_a_template_that_nobody_approved(self, root, go, capsys):
        """Bạn duyệt khuôn một lần, nên khuôn đổi dù một chữ thì cũng phải hỏi lại."""
        edit(root / "strategy/template.py", "_FROM = time(9, 16)", "_FROM = time(9, 30)")
        commit(root)
        assert go(root / FOLDER) == 1 and re.search("template.py khác bản .*duyệt", capsys.readouterr().err)

    def test_a_name_that_a_strategy_already_has(self, root, go, capsys):
        """Khác nhau ở chữ hoa thôi thì Windows vẫn coi là một file."""
        for mine, there in ("trend_day", "trend_day"), ("Trend_Week", "trend_week"), ("trend_month", "Trend_Month"):
            shutil.copyfile(root / "strategy/trend_day.py", root / "strategy/x.py")
            (root / "strategy/x.py").replace(root / f"strategy/{there}.py")
            write(root, mine, IDEA)
            assert go(f"{root}/{FOLDER}/{mine}.py") == 1 and f"đã có strategy/{there}.py" in capsys.readouterr().err

    def test_a_name_python_cannot_import(self, root, go, capsys):
        write(root, "gio-dau", IDEA)
        assert go(f"{root}/{FOLDER}/gio-dau.py") == 1 and "Chưa đo ý nào" in (err := capsys.readouterr().err) and "gio-dau" in err

    def test_two_files_of_one_name(self, root, go, capsys):
        """Máy đo đặt cả lượt vào một thư mục: hai tháng cùng một tên thì ý này đè ý kia."""
        for month, name in ("2027-02", "gio_dau"), ("2027-03", "Gio_Dau"):                      # Windows coi Gio_Dau.py và gio_dau.py là một file
            write(root, f"../{month}/{name}", IDEA)
            assert go(root / FOLDER, root / "research/exam/yard" / month) == 1
            assert f"{month}/{name}.py: trùng tên" in (err := capsys.readouterr().err) and "2027-01/gio_dau.py: trùng tên" in err

    def test_an_idea_that_is_not_committed(self, root, go, capsys):
        """Sổ chỉ ghi commit: sửa mà chưa commit thì sau này không ai biết đã thử cái gì."""
        (root / FOLDER / "gio_dau.py").write_text(IDEA.replace("0.1", "0.2"), encoding="utf-8")
        assert go(root / FOLDER) == 1 and "chưa commit" in capsys.readouterr().err

    @pytest.mark.parametrize("where", ["strategy/trend_day.py", "research/exam/yard/chua_co", "research/log.md"])
    def test_files_outside_the_yard_folder(self, root, go, capsys, where):
        assert go(root / where) == 1 and "research/exam/yard/" in capsys.readouterr().err

    @pytest.mark.parametrize("line", ["fill_cost: measured", "stop_fill: 0.25"])
    def test_before_the_cost_audit(self, root, go, capsys, line):
        unsettle(root, line)
        assert go(root / FOLDER) == 1
        err = capsys.readouterr().err
        assert "exam." + line.split(":")[0] in err and "python -m backtest.cost_audit" in err and "không tự điền" in err


class TestTheBook:
    FAKE = {"days": 235, "trades": 188, "per_day": 0.8, "busy": 0.7, "net_adr": 3.0, "false_alarm": 1.0, "false_alarm_new": 1.0, "bars": "ab",
            "entries": ["2026-04-01 L"]}

    def test_an_interrupted_batch_keeps_what_was_measured(self, root, go, monkeypatch, capsys):
        def measure(tree, spec, store, *how, **k):
            if "im_lang" in spec:
                raise KeyboardInterrupt
            return dict(self.FAKE)
        monkeypatch.setattr(R, "measure", measure)
        monkeypatch.setattr(practice, "WORKERS", 1)
        assert go(root / FOLDER) == 130
        assert [r["strategy"] for r in rows(root)] == [f"{FOLDER}/chieu_nguoc.py", f"{FOLDER}/gio_dau.py"]

    def test_ctrl_c_also_stops_the_measurements_that_are_running(self, root, go, monkeypatch):
        """Không dừng thì cửa sổ lệnh treo thêm tới nửa tiếng, chờ các ý đang đo dở."""
        told = []

        def measure(tree, mode, spec, store, *how, stop, **k):
            if "im_lang" in spec:
                raise KeyboardInterrupt
            until = time.monotonic() + 20
            while not stop() and time.monotonic() < until:
                time.sleep(0.01)
            told.append(stop())
            return 0, json.dumps(self.FAKE)
        monkeypatch.setattr(R, "child", measure)
        monkeypatch.setattr(practice, "WORKERS", 3)
        assert go(root / FOLDER) == 130 and set(told) == {True}

    def test_ctrl_c_while_the_work_is_still_being_queued(self, root, go, monkeypatch):
        """Ctrl+C rơi đúng lúc đang xếp việc thì ý đã bắt đầu đo cũng phải dừng."""
        told = []

        class Pool(practice.ThreadPoolExecutor):
            def submit(self, *a):
                if told:
                    raise KeyboardInterrupt
                told.append(None)
                return super().submit(*a)

        def measure(tree, spec, store, *how, stop):
            until = time.monotonic() + 20
            while not stop() and time.monotonic() < until:
                time.sleep(0.01)
            told.append(stop())
            return dict(self.FAKE)
        monkeypatch.setattr(R, "measure", measure)
        monkeypatch.setattr(practice, "ThreadPoolExecutor", Pool)
        assert go(root / FOLDER) == 130 and told == [None, True]

    def test_a_measurement_killed_by_the_machine_says_nothing_about_the_idea(self, root, go, monkeypatch, capsys):
        """Máy hết bộ nhớ thì hệ điều hành giết tiến trình đo, không kèm chữ nào: đó không phải là "ý đo quá lâu"."""
        monkeypatch.setattr(R, "child", lambda *a, **k: (-9, ""))
        assert go(root / FOLDER / "gio_dau.py") == 1
        assert re.search("bị ngắt .*bộ nhớ", capsys.readouterr().err) and not (root / registry.YARD_LOG).exists()
        monkeypatch.setattr(R, "child", lambda *a, **k: (None, ""))
        assert go(root / FOLDER / "gio_dau.py") == 0 and rows(root)[0]["refused"] == "đo quá lâu"

    def test_a_book_that_cannot_be_used_is_found_before_the_slow_part(self, root, go, monkeypatch, capsys):
        monkeypatch.setattr(R, "measure", lambda *a, **k: pytest.fail("đo khi sổ chưa dùng được"))
        (root / registry.YARD_LOG).write_bytes('{"idea": "", "strategy": "x"}\n'.encode("utf-16"))
        assert go(root / FOLDER) == 1 and "không phải UTF-8" in capsys.readouterr().err
        (root / registry.YARD_LOG).unlink()
        (root / registry.YARD_LOG).mkdir()                       # không mở được để ghi
        assert go(root / FOLDER) == 1 and re.search("yard_log.jsonl.*không ghi được", capsys.readouterr().err)

    def test_the_two_slow_checks_are_left_to_register(self, root, go, monkeypatch):
        """Soi nhìn trước và nhớ mức giá chiếm gần hết thời gian đo: mười ý mà soi cả thì mất cả buổi."""
        asked = []
        monkeypatch.setattr(R, "child", lambda tree, mode, *args, **k: asked.append((mode, *args[2:])) or (0, json.dumps(self.FAKE)))
        assert go(root / FOLDER) == 0 and asked == [("yard", "quick")] * 3

    def test_the_number_of_trades_asked_for_follows_the_cost_audit(self, root, go, monkeypatch, capsys):
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(self.FAKE))                      # 0,8 lệnh/phiên
        assert go(root / FOLDER / "gio_dau.py") == 0 and "1/1 ý đủ điều kiện" in capsys.readouterr().out
        unsettle(root, "fill_cost: measured", "assumed")
        assert go(root / FOLDER / "gio_dau.py") == 0
        assert "0.87 lệnh/phiên" in (out := capsys.readouterr().out) and "0/1 ý đủ điều kiện" in out

    def test_an_idea_that_could_only_go_to_the_exam_is_told_so(self, root, go, monkeypatch, capsys):
        """«Thắng nhỏ, hiếm khi thua to» đánh lừa ba lần nhìn ngắn dễ hơn một kỳ thi dài, nên ý không vào phòng thi bị `register` đo chặt hơn."""
        monkeypatch.setattr(R, "measure", lambda *a, **k: {**self.FAKE, "false_alarm": 1.2, "false_alarm_new": 2.66})
        assert go(root / FOLDER / "gio_dau.py") == 0
        line = next(ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("gio_dau "))
        assert "đủ điều kiện đăng ký để thi" in line and "không vào phòng thi" in line and "2.66" in line

    def test_a_second_batch_runs_while_the_book_is_not_committed(self, root, go, monkeypatch, capsys):
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(self.FAKE))
        assert go(root / FOLDER) == go(root / FOLDER / "gio_dau.py") == 0
        assert len(rows(root)) == 4

    def test_measuring_the_same_file_again_is_not_another_try(self, root, go, monkeypatch, capsys):
        """Cùng code, cùng nến thì ra đúng số cũ: không có thêm cơ may nào. Sửa một con số, hay đo trên nến khác, là một lần thử nữa."""
        bars = ["ab"]
        monkeypatch.setattr(R, "measure", lambda *a, **k: {**self.FAKE, "bars": bars[0]})
        last = lambda: capsys.readouterr().out.splitlines()[-2]   # noqa: E731
        assert go(root / FOLDER) == go(root / FOLDER) == 0 and "3 lần đo, 2 luật, 2 kiểu" in last()
        write(root, "gio_dau", OFTEN.replace("0.4", "0.3"))
        assert go(root / FOLDER) == 0 and "4 lần đo, 2 luật, 2 kiểu" in last()
        bars[0] = "cd"
        assert go(root / FOLDER / "gio_dau.py") == 0 and "5 lần đo, 2 luật, 2 kiểu" in last()

    def test_an_idea_polished_step_by_step_is_one_idea_measured_often(self, root, go, monkeypatch):
        """Mỗi lần thêm một điều kiện thì bộ xương đổi, nhưng vẫn là một file được vặn cho tới khi đẹp."""
        monkeypatch.setattr(R, "measure", lambda *a, **k: {**self.FAKE, "bars": "ab"})
        for i in range(4):
            write(root, "gio_dau", OFTEN.replace("            return None\n", "            return None\n" + "        if adr < 0:\n            return None\n" * i))
            assert go(root / FOLDER / "gio_dau.py") == 0
        assert registry.yard_totals(root)["rules"] == 4
        assert registry.times_measured(root, "001", "strategy.gio_dau:FirstHour", "luật mới tinh") == 4

    def test_what_was_measured_cannot_be_swept_away_by_git(self, root, go, monkeypatch, capsys):
        """Sổ luôn ở trạng thái "đã sửa" ngay sau một lượt đo, nên một lệnh dọn cây git là mất các dòng vừa ghi."""
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(self.FAKE))
        assert go(root / FOLDER / "gio_dau.py") == 0
        commit(root)
        assert go(root / FOLDER / "chieu_nguoc.py") == 0
        git(root, "checkout", "--", ".")
        assert len(rows(root)) == 1
        assert go(root / FOLDER / "im_lang.py") == 0 and "3 lần đo" in capsys.readouterr().out
        assert [r["strategy"].rsplit("/", 1)[1] for r in rows(root)] == ["gio_dau.py", "chieu_nguoc.py", "im_lang.py"]
        (root / registry.YARD_LOG).unlink()
        shutil.rmtree(root.parent / "state")                     # dòng đã commit thì còn trong git
        assert go(root / FOLDER / "im_lang.py") == 0
        assert [r["strategy"].rsplit("/", 1)[1] for r in rows(root)] == ["gio_dau.py", "im_lang.py"]

    def test_a_book_whose_line_ends_were_changed_is_still_the_same_book(self, root, go, monkeypatch):
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(self.FAKE))
        assert go(root / FOLDER / "gio_dau.py") == 0
        text = (root / registry.YARD_LOG).read_bytes()
        (root / registry.YARD_LOG).write_bytes(text.replace(b"\n", b"\r\n"))              # một trình soạn thảo trên Windows
        commit(root)
        (root / registry.YARD_LOG).write_bytes(text)
        assert go(root / FOLDER / "im_lang.py") == 0 and len(rows(root)) == 2

    def test_what_was_measured_on_a_branch_that_was_never_merged_counts_too(self, root, go, monkeypatch, capsys):
        """Nhánh mà ý nào cũng hỏng là nhánh ít được gộp nhất, nên thiếu nó thì số lần thử báo thấp hơn thật."""
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(self.FAKE))
        shutil.copyfile(REPO / ".gitattributes", root / ".gitattributes")
        commit(root)
        git(root, "switch", "-q", "-c", "ai/thang-1")
        assert go(root / FOLDER) == 0
        commit(root)
        git(root, "switch", "-q", "-c", "ai/thang-2")            # tháng sau rẽ ra từ đó: hai nhánh có cùng các dòng ấy
        (root / "ghi_chu.md").write_text("tháng 2\n", encoding="utf-8")
        commit(root)
        git(root, "switch", "-q", "main")
        shutil.rmtree(root.parent / "state")                     # máy khác: chỉ có những gì git tải về
        write(root, "gio_dau", OFTEN.replace("0.4", "0.3"))
        assert go(root / FOLDER / "gio_dau.py") == 0 and "4 lần đo, 2 luật, 2 kiểu" in capsys.readouterr().out.splitlines()[-2]
        assert len(rows(root)) == 4
        commit(root)
        git(root, "merge", "-q", "--no-edit", "ai/thang-1")
        assert registry.yard_totals(root)["times"] == 4          # gộp nhánh sau đó không làm một lần đo thành hai

    def test_an_idea_like_one_in_the_register_is_pointed_out(self, built, root, go, monkeypatch, capsys):
        """Đổi tên, đổi số một ý đã thi rồi mang ra thử: `register` sẽ chặn, nhưng nên biết ngay ở đây."""
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(self.FAKE))
        (root / "strategy/da_co.py").write_text(OFTEN.replace("FirstHour", "Cu").replace("0.4", "0.3"), encoding="utf-8", newline="\n")
        write_manifest(root, built / "kho")
        commit(root)
        enrol(root, "003", "strategy.da_co:Cu")
        assert go(root / FOLDER) == 0
        line = {ln.split()[0]: ln for ln in capsys.readouterr().out.splitlines() if ln}
        assert "đủ điều kiện đăng ký, nhưng cùng một luật với ý 003" in line["gio_dau"] and "ý 003" not in line["im_lang"]
        (root / registry.IDEAS / "003.json").write_text("<<<<<<< HEAD", encoding="utf-8")           # hồ sơ hỏng: việc của `register`
        commit(root)
        assert go(root / FOLDER) == 0

    def test_a_broken_store_is_not_a_measurement(self, root, go, built, tmp_path, capsys):
        """Kho nến thiếu thì chưa ý nào được đo: không có dòng nào trong sổ, và lời báo nói về kho chứ không về ý."""
        shutil.copytree(built / "kho", tmp_path / "kho")
        (tmp_path / "kho/VN30F1M/2026-10.parquet").unlink()
        assert go(root / FOLDER, store=tmp_path / "kho") == 1
        assert "2026-10" in capsys.readouterr().err and not (root / registry.YARD_LOG).exists()

    @pytest.mark.parametrize("slash", ["/", "\\"])
    def test_a_fault_is_kept_short_but_says_where(self, root, go, monkeypatch, capsys, slash):
        def measure(*a, **k):
            at = f'  File "C:{slash}tam{slash}strategy{slash}'
            raise registry.NotAllowed("sân tập: Traceback\n" + "x\n" * 900 + f'{at}template.py", line 61, in on_bar\n{at}gio_dau.py", line 21, in signal\n'
                                      f'{at}gio_dau.py", line 24, in _cua_toi\n{at}indicators.py", line 7, in f\nZeroDivisionError: division by zero')
        monkeypatch.setattr(R, "measure", measure)
        assert go(root / FOLDER / "gio_dau.py") == 0
        assert rows(root)[0]["refused"] == "dòng 24: ZeroDivisionError: division by zero" and "dòng 24: Zero" in capsys.readouterr().out

    def test_the_fault_of_a_real_idea_names_the_line_of_its_file(self, root, go, capsys):
        write(root, "gio_dau", IDEA.replace("            return None\n", "            return 1 / (len(today) - len(today))\n"))
        assert go(root / FOLDER / "gio_dau.py") == 0
        assert rows(root)[0]["refused"] == "dòng 23: ZeroDivisionError: division by zero"

    def test_the_approver_hears_about_every_earlier_try_of_the_rule(self, root):
        """Thử ở sân tập dưới tên khác, số khác, rồi mới đăng ký: vẫn là một luật đã đo nhiều lần."""
        rule = registry.purity.skeleton(IDEA)
        for i in range(3):
            registry.log_yard(root, "", f"{FOLDER}/gio_dau.py", "ab", {"rule": rule, "kind": "đà", "code": f"bản {i}", "bars": "ab"}, NOW.date())
        registry.log_yard(root, "", f"{FOLDER}/khac.py", "ab", {"rule": "khác", "kind": "Đà. "}, NOW.date())
        shutil.copyfile(root / FOLDER / "gio_dau.py", root / "strategy/gio_dau.py")
        edit(root / "strategy/gio_dau.py", "0.01", "0.3")
        commit(root)
        assert registry.rule(root, "strategy.gio_dau:FirstHour") == rule
        assert registry.times_measured(root, "001", "strategy.gio_dau:FirstHour", rule) == 3
        assert registry.yard_totals(root) == {"times": 4, "rules": 2, "kinds": 1}


def test_a_header_may_run_over_several_lines():
    doc = "Tên ý.\n\nKiểu: đà\nLý do: người mua đuổi\n  cả buổi: không muốn lỡ.\n\nNguồn: sách A,\ntrang 5"
    assert practice.header(doc) == {"title": "Tên ý.", "kind": "đà", "reason": "người mua đuổi cả buổi: không muốn lỡ.", "source": "sách A, trang 5"}


def test_the_quick_measurement_skips_only_the_two_slow_checks(monkeypatch):
    from backtest.exam import child
    asked = []
    monkeypatch.setattr(room, "yard", lambda *a, **k: asked.append(k) or {})
    assert child.yard("strategy.x:Y", "kho", lambda s: None) == child.yard("strategy.x:Y", "kho", lambda s: None, "quick") == 0
    assert asked == [{}, {"cuts": 0, "levels": 0}]


def test_what_try_skips_register_still_looks_at(built, root, tmp_path):
    """Ý thuộc lòng một mức giá: đo nhanh thì lọt, vì hai phép soi chậm để dành cho `register`. Hai lần đo đều bằng tiến trình thật."""
    opens = sorted(b.open for part in fence.spans(fence.YARD) for b in bars.load(built / "kho", *part, CAL, "research", 1))
    tree = tmp_path / "cay"
    R.export(lock.Place(root, tmp_path / "state"), "HEAD", tree)
    (tree / "strategy/muc_gia.py").write_text(OFTEN.replace(
        "        if ", f"        if today[-1].close * 0.001 < {opens[len(opens) // 2] / 1000:.4f}:\n            return None\n        if ", 1), encoding="utf-8")
    assert R.measure(tree, "strategy.muc_gia:FirstHour", built / "kho", "quick")["trades"] > 0
    with pytest.raises(registry.NotAllowed, match="mức giá"):
        R.measure(tree, "strategy.muc_gia:FirstHour", built / "kho")


def test_a_command_without_a_store_goes_to_the_right_one(root, tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(R, "measure", lambda tree, spec, store, *a, **k: asked.append(store) or dict(TestTheBook.FAKE))
    edit(root / "config/settings.yaml", "data_dir: data", f"data_dir: {tmp_path.as_posix()}/du lieu")
    commit(root)
    (tmp_path / "du lieu/ext/entrade_yard").mkdir(parents=True)
    (tmp_path / "du lieu/ext/entrade_1m").mkdir()
    assert cli.main(["try", f"{root}/{FOLDER}/gio_dau.py"], place=lock.Place(root, root.parent / "state"), now=NOW) == 0
    assert asked == [tmp_path / "du lieu/ext/entrade_yard"]


def test_which_store_is_measured_on(tmp_path):
    """Phiên AI chỉ có kho sân tập, máy thi có kho đầy đủ. Máy có cả hai mà hai kho lệch nhau một nến: đăng ký ở kho này rồi thi ở kho kia thì
    lần nào cũng bị đòi đăng ký lại, nên `register` phải dùng đúng kho mà `run` sẽ dùng."""
    yard, full = tmp_path / "ext/entrade_yard", tmp_path / "ext/entrade_1m"
    store = lambda: [cli.default_store(tmp_path, cmd) for cmd in ("try", "register", "run", "bars")]   # noqa: E731
    assert store() == [yard, yard, full, full]
    yard.mkdir(parents=True)
    assert store() == [yard, yard, full, full]
    full.mkdir()
    assert store() == [yard, full, full, full]
    yard.rmdir()
    assert store() == [full, full, full, full]


class TestTheAiNeverFetchesExamBars:
    """Lời báo ở sân tập mà bảo tải kho đầy đủ thì phiên AI cầm luôn nến phòng thi."""

    @pytest.mark.parametrize("spoil", [lambda store: shutil.rmtree(store), lambda store: shutil.rmtree(store / "VN30F2M"),
                                       lambda store: (store / "VN30F1M/2026-10.parquet").unlink(),
                                       lambda store: (store / "VN30F1M/2026-10.parquet").write_bytes(b"hong")])
    def test_a_yard_store_is_mended_with_yard_bars(self, root, go, built, tmp_path, capsys, spoil):
        store = tmp_path / "kho san tap"
        shutil.copytree(built / "kho", store)
        for f in store.rglob("2025-0[67].parquet"):
            f.unlink()
        spoil(store)
        assert go(root / FOLDER, store=store) == 1
        err = capsys.readouterr().err
        assert f'python scripts/import_entrade_1m.py --yard --out "{store}"' in err and err.count("import_entrade_1m") == 1

    def test_the_full_store_of_the_exam_machine_is_mended_as_before(self, root, go, built, tmp_path, capsys):
        """Tải `--yard` vào kho đầy đủ thì tháng 07/2025 mất các ngày phòng thi."""
        shutil.copytree(built / "kho", tmp_path / "kho")
        (tmp_path / "kho/VN30F1M/2026-10.parquet").write_bytes(b"hong")
        assert go(root / FOLDER, store=tmp_path / "kho") == 1
        err = capsys.readouterr().err
        assert "import_entrade_1m.py" in err and "--yard" not in err


def test_a_yard_only_store_holds_the_same_bars_as_the_full_one(tmp_path):
    """Phiên AI chỉ có kho sân tập, máy thi có kho đầy đủ: phải ra cùng dấu nến, không thì ý nào cũng phải đăng ký lại."""
    full, yard = tmp_path / "full", tmp_path / "yard"
    fake.write_store(full, sessions(date(2025, 7, 1), date(2025, 7, 31)) + sessions(date(2026, 3, 2), date(2026, 3, 31))
                     + sessions(date(2026, 10, 1), date(2026, 10, 30)), seed=3)

    def server(url, params):
        month = full / params["symbol"] / f"{datetime.fromtimestamp(params['from'], import_entrade_1m.VN):%Y-%m}.parquet"
        df = pd.read_parquet(month) if month.is_file() else import_entrade_1m.parse({"t": []})
        t = [int(x.timestamp()) for x in df["ts"]]
        return {"t": t, **{k[0]: df[k].tolist() for k in ("open", "high", "low", "close", "volume")}}
    import_entrade_1m.run_yard(yard, server, pause=0)
    for first, last in fence.spans(fence.YARD):
        got, want = (bars.load(store, first, last, CAL, "research", 1) for store in (yard, full))
        assert got == want != []
    assert not list(yard.rglob("2026-01*")) and len(pd.read_parquet(yard / "VN30F1M/2025-07.parquet")["ts"].dt.date.unique()) == 8
