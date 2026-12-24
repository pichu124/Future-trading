"""Sổ ý của phòng thi: điều kiện được thi, quỹ 24, người dùng duyệt, đóng băng code. Kho git tạm, không có giá nào."""
import json
import os
import re
import subprocess
from datetime import date, datetime
from pathlib import Path

import pytest

from backtest.exam import lock, registry as G
from backtest.exam.rules import RULES

REPO = Path(__file__).resolve().parent.parent
BASE = (REPO / "strategy" / "base.py").read_text(encoding="utf-8")
IDEA = '''"""Đà giờ đầu."""
from strategy.helper import half
from strategy.base import StrategyContext


class FirstHour:
    history_days = 10

    def on_bar(self, bar, ctx):
        return [] if half(bar.close) > 0.3 else []
'''
HELPER = "def half(x):\n    return x / 2\n"
LOG = ("# Nhật ký\n\n| Ngày | Chiến lược | Ghi chú |\n|---|---|---|\n"
       + "".join(f"| 2026-11-{i + 1:02d} | cũ #{i + 1} | trượt |\n" for i in range(RULES.old_trials))
       + "\n## Mục sau\n\n| 2004–11/2026 | không phải lần thử |\n")
YARD = {"days": 230, "trades": 184, "per_day": 0.8, "busy": 0.7, "net_adr": 3.2, "false_alarm": 1.1, "false_alarm_new": 1.1, "bars": "ab",
        "entries": [f"2026-04-{d:02d} L" for d in range(1, 11)]}
SPEC = "strategy.first_hour:FirstHour"
TEXT = {"title": "Đà giờ đầu", "kind": "đà trong ngày", "reason": "Lệnh tổ chức chia nhỏ cả ngày", "source": "arXiv 0000.00000",
        "vn_data": "no", "since_2023": "no"}


def _git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@x")
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, encoding="utf-8", env=env)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def _commit(root):
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "x", "--allow-empty")


def _write(root, name, text):
    f = root / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8", newline="\n")


@pytest.fixture
def root(tmp_path):
    for d in G.CODE_DIRS:
        _write(tmp_path, f"{d}/__init__.py", "")
    _write(tmp_path, "config/settings.yaml", "risk: {max_contracts: 1}\n")
    _write(tmp_path, "strategy/base.py", BASE)
    _write(tmp_path, "strategy/first_hour.py", IDEA)
    _write(tmp_path, "strategy/helper.py", HELPER)
    _write(tmp_path, "research/log.md", LOG)
    _write(tmp_path, G.MANIFEST, json.dumps({"last_day": "2025-07-21", "months": {}, "sha256": "ab" * 32}))
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path)
    return tmp_path


def _registered(root, idea="001", spec=SPEC, yard=YARD, text=TEXT, need=0.56):
    G.register(root, idea, spec, text, yard, need, datetime(2027, 1, 4, 8, 30), G.ready(root, idea, spec))
    _commit(root)


def _approved(root, idea="001", **kw):
    _registered(root, idea, **kw)
    G.approve(root, idea, "Duyệt cho thi ý này", datetime(2027, 1, 5, 9, 15))
    _commit(root)


class TestRegister:
    def test_a_good_idea_is_written_with_everything_frozen(self, root):
        _registered(root)
        x = G.load(root, "001")
        assert x["title"] == "Đà giờ đầu" and x["yard"] == YARD and x["approval"] is None
        assert set(x["frozen"]) == {"commit", "trees", "bars", "rules"}
        assert set(x["frozen"]["trees"]) == set(G.CODE_DIRS)

    @pytest.mark.parametrize("field", ["title", "kind", "reason", "source"])
    def test_every_explanation_is_required(self, root, field):
        with pytest.raises(G.NotAllowed, match=field):
            _registered(root, text={**TEXT, field: "  "})

    @pytest.mark.parametrize("question", ["vn_data", "since_2023"])
    def test_two_kinds_of_ideas_do_not_belong_in_the_exam(self, root, question):
        """Luật 2: nguồn đã dùng dữ liệu Việt Nam 2018–2025 thì phòng thi chỉ soi lại dữ liệu cũ; lý do chỉ đúng từ 2023 thì các năm
        trước là nhiễu. Cả hai vẫn đăng ký và trừ vào quỹ, nhưng đi thẳng bước chạy thử."""
        with pytest.raises(G.NotAllowed, match="yes hoặc no"):
            _registered(root, text={**TEXT, question: ""})
        _approved(root, text={**TEXT, question: "yes"})
        assert G.skips_exam(G.load(root, "001")) == G.QUESTIONS[question] and G.trials_used(root) == 1
        assert any("không vào phòng thi" in why for why in G.obstacles(root, "001"))
        _approved(root, "002")
        assert G.skips_exam(G.load(root, "002")) == "" and not any("không vào phòng thi" in why for why in G.obstacles(root, "002"))
        assert G.load(root, "002")["answers"] == {"vn_data": "no", "since_2023": "no"}

    def test_an_idea_that_skips_the_exam_is_measured_against_the_test_it_will_face(self, root):
        """Kiểu lãi lỗ không được làm báo động giả quá 1,5 lần mức định của chính phép thử mà ý sẽ gặp."""
        for text, bad in ((TEXT, "false_alarm"), ({**TEXT, "vn_data": "yes"}, "false_alarm_new")):
            for value in (1.51, None):
                with pytest.raises(G.NotAllowed, match="báo động giả"):
                    _registered(root, text=text, yard={**YARD, bad: value})
        _registered(root, text={**TEXT, "vn_data": "yes"}, yard={**YARD, "false_alarm": 9.0})
        _registered(root, "002", yard={**YARD, "false_alarm_new": 9.0})

    @pytest.mark.parametrize("change,why", [({"net_adr": 0.0}, "sân tập"), ({"net_adr": -1.0}, "sân tập"),
                                            ({"per_day": 0.55}, "0.56"), ({"false_alarm": 1.51}, "báo động giả"),
                                            ({"busy": 0.2799}, "28 % số phiên"), ({"busy": None}, "28 % số phiên"),
                                            ({"false_alarm": None}, "báo động giả"), ({"net_adr": float("nan")}, "sân tập")])
    def test_yard_conditions(self, root, change, why):
        with pytest.raises(G.NotAllowed, match=why):
            _registered(root, yard={**YARD, **change})
        assert not (root / G.IDEAS).exists()

    def test_an_idea_right_at_the_minimum_share_of_days_may_register(self, root):
        _registered(root, yard={**YARD, "busy": 0.28})
        assert G.load(root, "001")["yard"]["busy"] == 0.28

    def test_the_stricter_frequency_applies_when_costs_are_still_assumed(self, root):
        with pytest.raises(G.NotAllowed, match="0.87"):
            _registered(root, need=0.87)

    @pytest.mark.parametrize("idea", ["025", "000", "1", "../x"])
    def test_only_numbers_001_to_024_exist(self, root, idea):
        with pytest.raises(G.NotAllowed, match="001"):
            _registered(root, idea)

    def test_code_with_a_shortcut_is_refused_even_in_a_helper_module(self, root):
        _write(root, "strategy/helper.py", HELPER + "\nseen = {}\n")
        _commit(root)
        with pytest.raises(G.NotAllowed, match=r"strategy/helper.py.*ở mức module"):
            _registered(root)

    def test_a_class_written_in_another_file_of_the_idea_is_its_own_too(self, root):
        _write(root, "strategy/helper.py", HELPER + "\n\nclass Bien:\n    def __init__(self):\n        self.min = self.max = 0.0\n")
        idea = IDEA.replace("import half", "import Bien, half").replace("half(bar.close)", "half(self.bien.max - self.bien.min)")
        _write(root, "strategy/first_hour.py", idea)
        _commit(root)
        assert "self.bien.max" in idea and G.code_problems(root, SPEC) == []

    def test_a_helper_file_that_is_not_python_is_named(self, root):
        _write(root, "strategy/helper.py", "def half(:\n")
        _commit(root)
        assert any("strategy/helper.py" in p and "Python hợp lệ" in p for p in G.code_problems(root, SPEC))

    def test_a_table_split_over_several_files_is_still_one_table(self, root):
        table = f"BANG = ({', '.join(['1'] * 35)})\n"
        _write(root, "strategy/helper.py", HELPER + table)
        _commit(root)
        assert G.code_problems(root, SPEC) == []
        _write(root, "strategy/more.py", table)
        _write(root, "strategy/first_hour.py", IDEA.replace("from strategy.base", "from strategy.more import BANG\nfrom strategy.base"))
        _commit(root)
        with pytest.raises(G.NotAllowed, match="hằng số"):
            _registered(root)

    @pytest.mark.parametrize("name,line", [
        ("strategy/kit/__init__.py", "from strategy.kit import half"),            # gói con: `__init__` chạy mà không ai soát
        ("strategy/kit/tool.py", "from strategy.kit.tool import half"),
        ("strategy/other.txt", "from strategy.other import half"),                # không có file .py nào để soát
    ])
    def test_every_strategy_module_it_uses_must_be_a_plain_scanned_file(self, root, name, line):
        _write(root, name, HELPER)
        _write(root, "strategy/first_hour.py", IDEA.replace("from strategy.helper import half", line))
        _commit(root)
        with pytest.raises(G.NotAllowed, match="strategy"):
            _registered(root)

    def test_the_package_file_of_strategy_is_scanned_too(self, root):
        _write(root, "strategy/__init__.py", "import os\n")
        _commit(root)
        with pytest.raises(G.NotAllowed, match=r"strategy/__init__.py.*import os"):
            _registered(root)

    @pytest.mark.parametrize("name", ["strategy/first_hour/__init__.py", "strategy/helper.cpython-313-x86_64-linux-gnu.so",
                                      "strategy/helper.pyd", "strategy/đà.py"])
    def test_nothing_else_may_lie_in_the_strategy_folder(self, root, name):
        """Python chạy gói con hoặc file máy dịch sẵn THAY cho file .py cùng tên đã soát."""
        _write(root, name, "")
        _commit(root)
        with pytest.raises(G.NotAllowed, match="chỉ được có file"):
            _registered(root)

    def test_two_files_that_differ_only_in_case(self, root):
        """Trên Windows hai tên là một file: chép cây ra thì bản sau đè bản đã soát."""
        sha = _git(root, "rev-parse", "HEAD:strategy/helper.py")
        _git(root, "update-index", "--add", "--cacheinfo", f"100644,{sha},strategy/Helper.py")
        _git(root, "commit", "-qm", "x")
        assert any("hoa thường" in p for p in G.code_problems(root, SPEC))

    def test_the_interface_file_that_nobody_scans_must_be_the_known_one(self, root):
        _write(root, "strategy/base.py", BASE + "\nimport os\n")
        _commit(root)
        with pytest.raises(G.NotAllowed, match=r"strategy/base\.py"):
            _registered(root)

    def test_line_endings_of_the_interface_file_do_not_matter(self, root):
        (root / "strategy/base.py").write_bytes(BASE.encode("utf-8").replace(b"\n", b"\r\n"))
        _commit(root)
        assert G.code_problems(root, SPEC) == []

    def test_a_file_is_scanned_the_way_python_will_read_it(self, root):
        (root / "strategy/helper.py").write_bytes(b"# coding: utf-7\n# x +AAo-import os\n" + HELPER.encode())
        _commit(root)
        with pytest.raises(G.NotAllowed, match="import os"):
            _registered(root)

    def test_the_scan_reads_the_committed_code_not_the_disk(self, root):
        _write(root, "strategy/helper.py", HELPER + "\nseen = {}\n")
        _commit(root)
        _write(root, "strategy/helper.py", HELPER)
        assert any("ở mức module" in p for p in G.code_problems(root, SPEC))

    @pytest.mark.parametrize("spec", ["strategy.first_hour", "backtest.x:Y", "strategy.nope:Y", "strategy.first_hour:Nope",
                                      "strategy.first_hour:half", "strategy.base:StrategyContext"])
    def test_the_strategy_must_be_a_class_in_the_strategy_folder(self, root, spec):
        with pytest.raises(G.NotAllowed, match="strategy"):
            _registered(root, spec=spec)

    def test_a_file_that_is_not_here_yet_says_how_to_fetch_it(self, root):
        """AI viết file trong phiên của nó rồi đẩy; người dùng gõ `register` trên máy mình khi chưa lấy file về."""
        with pytest.raises(G.NotAllowed, match="chưa có strategy/y_moi.py.*git pull --rebase.*git switch"):
            _registered(root, spec="strategy.y_moi:YMoi")

    @pytest.mark.parametrize("name,text", [("strategy/first_hour.py", IDEA + "# sửa\n"), ("core/new.py", "x = 1\n")])
    def test_uncommitted_code_cannot_be_registered(self, root, name, text):
        _write(root, name, text)
        with pytest.raises(G.NotAllowed, match="commit"):
            _registered(root)

    def test_registering_again_replaces_the_old_version_and_cancels_the_approval(self, root):
        _approved(root)
        _registered(root)
        assert G.load(root, "001")["approval"] is None

    def test_the_versions_known_when_registering_are_part_of_the_record(self, root):
        """Bản nào mới hơn thì xem bản nào biết bản nào, không xem giờ: danh sách đó sửa được sau khi duyệt thì vô nghĩa."""
        G.register(root, "001", SPEC, TEXT, YARD, 0.56, datetime(2027, 1, 4, 8, 30), G.ready(root, "001", SPEC), seen={"bb", "aa"})
        x = G.load(root, "001")
        assert x["seen"] == ["aa", "bb"] and G.content_hash(x) != G.content_hash({**x, "seen": []})

    @pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
    def test_a_record_written_by_old_powershell_is_read_too(self, root, encoding):
        """PowerShell 5.1: `git show … > 001.json` ra UTF-16."""
        _registered(root)
        x, f = G.load(root, "001"), root / G.IDEAS / "001.json"
        f.write_bytes(json.dumps(x, ensure_ascii=False).encode(encoding))
        assert G.load(root, "001") == x

    @pytest.mark.parametrize("gone", ["id", "title", "strategy", "min_per_day", "seen", "yard", "yard.entries", "frozen", "frozen.trees", "frozen.bars",
                                      "frozen.rules", "approval", "approval.at", "approval.words", "registered"])
    def test_a_record_with_a_missing_part_is_called_broken(self, root, gone):
        _approved(root)
        x, f = G.load(root, "001"), root / G.IDEAS / "001.json"
        *box, key = gone.split(".")
        del (x[box[0]] if box else x)[key]
        if gone == "registered":
            x["approval"] = None
        f.write_text(json.dumps(x), encoding="utf-8")
        with pytest.raises(G.NotAllowed, match="001.json bị hỏng"):
            G.load(root, "001")

    def test_the_files_that_registering_writes_do_not_block_the_next_try(self, root):
        commit = G.ready(root, "001", SPEC)
        G.register(root, "001", SPEC, TEXT, YARD, 0.56, datetime(2027, 1, 4, 8, 30), commit)
        G.log_yard(root, "001", SPEC, commit, {"refused": "x"}, date(2027, 1, 4))
        assert G.ready(root, "001", SPEC) == commit
        with pytest.raises(G.NotAllowed, match="001.json"):                 # hồ sơ của ý KHÁC thì vẫn phải commit
            G.ready(root, "002", SPEC)

    def test_the_commit_that_was_measured_is_the_one_that_is_frozen(self, root):
        """Đo mất vài phút; commit chen giữa lúc đó thì hồ sơ vẫn thuộc về bản đã đo, và bản mới không được thi."""
        measured = G.ready(root, "001", SPEC)
        _write(root, "strategy/helper.py", HELPER + "\n\nOTHER = 1\n")
        _commit(root)
        x = G.register(root, "001", SPEC, TEXT, YARD, 0.56, datetime(2027, 1, 4, 8, 30), measured)
        assert x["frozen"]["commit"] == measured
        _commit(root)
        assert any("strategy khác bản đăng ký" in p for p in G.obstacles(root, "001"))

    def test_the_manifest_must_reach_the_last_day_of_the_exam(self, root):
        """Bản kê dừng sớm thì nến sau ngày đó đổi tuỳ ý mà không ai báo."""
        _write(root, G.MANIFEST, json.dumps({"last_day": "2025-05-31", "months": {}, "sha256": "ab" * 32}))
        _commit(root)
        with pytest.raises(G.NotAllowed, match="2025-07-21"):
            _registered(root)

    def test_every_yard_run_leaves_a_line(self, root):
        for i, result in enumerate(({"refused": "ý nhìn trước"}, {k: v for k, v in YARD.items() if k != "entries"})):
            G.log_yard(root, "001", SPEC, "abc", result, date(2027, 1, 4 + i))
        rows = [json.loads(ln) for ln in (root / G.YARD_LOG).read_text(encoding="utf-8").splitlines()]
        assert [r["date"] for r in rows] == ["2027-01-04", "2027-01-05"] and rows[0]["refused"] == "ý nhìn trước"
        assert rows[1]["net_adr"] == 3.2 and rows[1]["strategy"] == SPEC and rows[1]["commit"] == "abc"

    def test_a_yard_log_broken_by_a_merge_still_counts(self, root):
        """Dấu xung đột hay dòng trống không được ném lỗi SAU vài phút đo. Một dòng có ở cả hai bên vẫn là một lần đo."""
        for commit in ("abc", "def"):
            G.log_yard(root, "001", SPEC, commit, {}, date(2027, 1, 4))
        f = root / G.YARD_LOG
        one, two = f.read_text(encoding="utf-8").splitlines()
        f.write_text(f"<<<<<<< HEAD\n{one}\n=======\n{one}\n{two}\n\n[]\n>>>>>>> abc\n", encoding="utf-8")
        assert G.times_measured(root, "001", "strategy.other:Y") == 2 and G.times_measured(root, "002", "strategy.other:Y") == 0

    def test_a_line_cut_short_swallows_nothing(self, root):
        """Mất điện giữa lúc ghi, hoặc trình soạn thảo bỏ dấu xuống dòng cuối file: dòng sau không được dính vào, và dòng cụt vẫn là một lần đo."""
        f = root / G.YARD_LOG
        for i, cut in enumerate((1, 30, 0)):
            G.log_yard(root, f"00{i}", SPEC, "abc", {}, date(2027, 1, 4))
            f.write_bytes(f.read_bytes()[:-cut or None])
        assert [G.times_measured(root, f"00{i}", "") for i in range(3)] == [1, 0, 1] and G.yard_totals(root)["times"] == 3

    def test_a_title_cannot_split_its_line(self, root):
        G.log_yard(root, "001", SPEC, "abc", {"title": "một\u2028hai\x85ba\x0cbốn"}, date(2027, 1, 4))
        assert G.times_measured(root, "001", "") == 1

    def test_a_book_locked_for_a_moment_by_another_program(self, root, monkeypatch):
        """Windows: phần mềm diệt virus hay trình soạn thảo giữ file vài chục mili giây."""
        real, left = open, [3]

        def busy(f, *a, **k):
            if str(f).endswith("yard_log.jsonl") and left[0]:
                left[0] -= 1
                raise PermissionError(13, "đang bị khoá", str(f))
            return real(f, *a, **k)
        monkeypatch.setattr("builtins.open", busy)
        G.log_yard(root, "001", SPEC, "abc", {}, date(2027, 1, 4))
        monkeypatch.undo()
        assert left == [0] and G.times_measured(root, "001", "") == 1
        left[0] = 99
        monkeypatch.setattr("builtins.open", busy)
        with pytest.raises(G.NotAllowed, match="yard_log.jsonl.*không ghi được"):
            G.log_yard(root, "001", SPEC, "abc", {}, date(2027, 1, 4))

    def test_a_rule_that_changes_its_number_keeps_its_count(self, root):
        """Máy bảo bỏ số 001 để dùng số 002: người duyệt vẫn phải biết luật đó đã đo mấy lần."""
        G.log_yard(root, "001", SPEC, "abc", {}, date(2027, 1, 4))
        G.log_yard(root, "003", "strategy.other:Y", "abc", {}, date(2027, 1, 4))
        assert G.times_measured(root, "002", SPEC) == 1
        _registered(root, "002")
        assert G.load(root, "002")["measured"] == 1

    @pytest.mark.parametrize("name", [G.LOG, G.YARD_LOG])
    def test_a_log_that_is_not_utf_8_is_named(self, root, name):
        """PowerShell 5.1 ghi thêm bằng `>>` thì phần thêm vào là UTF-16."""
        _write(root, G.YARD_LOG, "")
        with open(root / name, "ab") as h:
            h.write("| 2027-01-04 | thêm tay |".encode("utf-16"))
        _commit(root)
        with pytest.raises(G.NotAllowed, match=name.rsplit("/", 1)[1] + " .*UTF-8"):
            _approved(root)


class TestApprove:
    def test_approval_keeps_the_words_and_adds_one_trial_row(self, root):
        _approved(root)
        x, log = G.load(root, "001"), (root / "research/log.md").read_text(encoding="utf-8")
        assert x["approval"]["words"] == "Duyệt cho thi ý này" and x["approval"]["at"] == "2027-01-05T09:15:00"
        assert G.trials_used(root) == 1
        rows = [ln for ln in log.splitlines() if "Phòng thi ý 001" in ln]
        assert len(rows) == 1 and rows[0].startswith("| 2027-01-05 |")
        assert log.index("cũ #15") < log.index("Phòng thi ý 001") < log.index("## Mục sau")   # cuối bảng, không lạc chỗ khác

    def test_approving_again_after_a_change_does_not_add_a_second_row(self, root):
        _approved(root)
        _approved(root)
        assert G.trials_used(root) == 1

    def test_what_could_not_be_examined_is_not_offered_for_approval(self, root):
        """AI thêm một file code sau khi đăng ký: để người dùng duyệt rồi lệnh thi mới từ chối thì phải xin duyệt hai lần."""
        _registered(root)
        _write(root, "strategy/khac.py", "X = 1\n")
        _commit(root)
        with pytest.raises(G.NotAllowed, match="strategy khác bản đăng ký.*đăng ký và duyệt lại"):
            G.approve(root, "001", "ok", datetime(2027, 1, 5))
        assert G.trials_used(root) == 0
        _approved(root)
        assert G.trials_used(root) == 1

    @pytest.mark.parametrize("words", ["", "   "])
    def test_words_are_required(self, root, words):
        _registered(root)
        with pytest.raises(G.NotAllowed, match="lời duyệt"):
            G.approve(root, "001", words, datetime(2027, 1, 5))

    def test_a_pipe_or_newline_in_the_title_cannot_break_the_table(self, root):
        _registered(root, text={**TEXT, "title": "a | b\n| 2027-01-01 | lậu |"})
        G.approve(root, "001", "ok", datetime(2027, 1, 5))
        assert G.trials_used(root) == 1


class TestReadyToRun:
    def test_an_approved_unchanged_idea_is_ready(self, root):
        _approved(root)
        assert G.obstacles(root, "001") == []

    def test_not_registered(self, root):
        assert any("chưa đăng ký" in x for x in G.obstacles(root, "001"))

    def test_not_approved(self, root):
        _registered(root)
        assert any("chưa được duyệt" in x for x in G.obstacles(root, "001"))

    def test_edited_after_approval(self, root):
        _approved(root)
        f = root / G.IDEAS / "001.json"
        x = json.loads(f.read_text(encoding="utf-8"))
        x["reason"] = "lý do khác"
        f.write_text(json.dumps(x), encoding="utf-8")
        _commit(root)
        assert any("sau khi duyệt" in p for p in G.obstacles(root, "001"))

    @pytest.mark.parametrize("name,text", [
        ("strategy/first_hour.py", IDEA.replace("0.3", "0.4")), ("strategy/helper.py", HELPER + "\n\nOTHER = 1\n"),
        ("config/settings.yaml", "risk: {max_contracts: 2}\n"), ("config/holidays.yaml", '"2027-01-01": nghỉ\n'),
        ("core/__init__.py", "x = 1\n"), ("backtest/new.py", "x = 1\n")])
    def test_any_change_of_code_parameters_config_or_holidays(self, root, name, text):
        _approved(root)
        _write(root, name, text)
        _commit(root)
        assert any(name.split("/")[0] in p and "khác bản đăng ký" in p and "duyệt lại" in p for p in G.obstacles(root, "001"))

    def test_changed_bars_manifest(self, root):
        _approved(root)
        _write(root, G.MANIFEST, json.dumps({"last_day": "2025-07-21", "months": {}, "sha256": "cd" * 32}))
        _commit(root)
        assert any("bản kê nến" in p for p in G.obstacles(root, "001"))

    @pytest.mark.parametrize("text", ["<<<<<<< HEAD\n{}\n", "[]", "5", '{"months": {}}'])
    def test_a_manifest_that_cannot_be_read(self, root, text):
        _approved(root)
        _write(root, G.MANIFEST, text)
        _commit(root)
        for ask in (lambda: G.obstacles(root, "001"), lambda: G.ready(root, "001", SPEC), lambda: G.bars_manifest(root)):
            with pytest.raises(G.NotAllowed, match=r"bars_manifest\.json bị hỏng.*bản lành gần nhất.*git log -- research/exam/bars_manifest\.json"):
                ask()

    def test_changed_rules(self, root, monkeypatch):
        _approved(root)
        monkeypatch.setattr(G, "_rules_hash", lambda: "khác")
        assert any("luật chấm" in p for p in G.obstacles(root, "001"))

    def test_dirty_tree(self, root):
        _approved(root)
        _write(root, "strategy/first_hour.py", IDEA + "\n")
        assert any("chưa commit" in p for p in G.obstacles(root, "001"))
        _git(root, "checkout", "-q", "--", "strategy/first_hour.py")
        _write(root, "core/lạ.py", "x = 1\n")
        assert any("chưa commit" in p for p in G.obstacles(root, "001"))

    def test_the_registration_itself_must_be_committed(self, root):
        """Bản chấm lấy từ commit: hồ sơ chưa commit thì máy chấm không thấy, mà lúc đó khoá đã đẩy rồi."""
        _approved(root)
        _write(root, f"{G.IDEAS}/002.json", "{}")
        assert any("002.json" in p for p in G.obstacles(root, "001"))

    def test_a_stray_untracked_file_outside_the_code_folders_is_fine(self, root):
        _approved(root)
        _write(root, "ghi chú.txt", "x")
        assert G.obstacles(root, "001") == []

    @pytest.mark.parametrize("name,said", [("secrets.py", "secrets.py"), ("json/__init__.py", "json"), ("yaml.pyd", "yaml.pyd"),
                                           ("numpy.cpython-313-x86_64-linux-gnu.so", "numpy.cpython-313-x86_64-linux-gnu.so"),
                                           ("core/settings.cp313-win_amd64.pyd", "core/settings.cp313-win_amd64.pyd")])
    def test_a_module_that_python_would_import_before_the_real_one(self, root, name, said):
        """`python -m backtest.exam` tìm module ở gốc repo trước thư viện, và file máy dịch sẵn trước file .py cùng tên."""
        _write(root, ".gitignore", "*.so\n*.pyd\n")
        _commit(root)
        _approved(root)
        _write(root, name, "")
        assert any(p.startswith(f"{said} sẽ chạy thay") for p in G.obstacles(root, "001"))
        with pytest.raises(G.NotAllowed, match="chạy thay"):
            G.ready(root, "001", SPEC)

    def test_changes_hidden_from_git_status_are_seen(self, root):
        """`git update-index --skip-worktree/--assume-unchanged` giấu file sửa khỏi `git status`."""
        _approved(root)
        for flag in ("--assume-unchanged", "--skip-worktree"):
            _git(root, "update-index", flag, "strategy/helper.py")
            assert any("giấu" in p for p in G.obstacles(root, "001"))
            _git(root, "update-index", flag.replace("--", "--no-"), "strategy/helper.py")
        assert G.obstacles(root, "001") == []

    def test_hand_written_registration_with_bad_yard_numbers(self, root):
        _approved(root)
        f = root / G.IDEAS / "001.json"
        x = json.loads(f.read_text(encoding="utf-8"))
        x["yard"]["net_adr"] = -2
        x["approval"]["of"] = G.content_hash(x)
        f.write_text(json.dumps(x), encoding="utf-8")
        _commit(root)
        assert any("sân tập" in p for p in G.obstacles(root, "001"))

    def test_hand_written_registration_of_code_with_a_shortcut(self, root):
        _approved(root)
        _write(root, "strategy/first_hour.py", "import os\n" + IDEA)
        _commit(root)
        f = root / G.IDEAS / "001.json"
        x = json.loads(f.read_text(encoding="utf-8"))
        x["frozen"] = G._frozen(root, "HEAD")
        x["approval"]["of"] = G.content_hash(x)
        f.write_text(json.dumps(x), encoding="utf-8")
        _commit(root)
        said = G.obstacles(root, "001")
        assert said and all("first_hour.py" in p for p in said)

    def test_a_file_renamed_to_another_number(self, root):
        _approved(root)
        (root / G.IDEAS / "001.json").rename(root / G.IDEAS / "002.json")
        _commit(root)
        assert any("002.json ghi mã '001'" in p for p in G.obstacles(root, "002"))

    def test_every_number_has_only_one_row(self, root):
        """Gộp hai nhánh cùng duyệt một ý mà giữ cả hai dòng: quỹ mất hai lượt, và khoá rồi thì không bớt dòng được nữa."""
        _approved(root)
        log = root / "research/log.md"
        row = next(ln for ln in log.read_text(encoding="utf-8").splitlines() if "Phòng thi ý 001" in ln)
        for extra, idea in ((row.replace("2027-01-05", "2027-01-06"), "001"), (row.replace("ý 001", "ý 007") + "\n" + row.replace("ý 001", "ý 007"), "007")):
            _write(root, "research/log.md", log.read_text(encoding="utf-8").replace(row, f"{row}\n{extra}"))
            _commit(root)
            assert [p for p in G.obstacles(root, "001") if "dòng" in p] == [f"{G.LOG} có 2 dòng lần thử của ý {idea}, mỗi dòng trừ một lượt: xoá bớt, "
                                                                            "chỉ giữ một dòng"]
            _git(root, "reset", "-q", "--hard", "HEAD~1")
        assert G.obstacles(root, "001") == []

    def test_the_row_must_still_be_in_the_log(self, root):
        _approved(root)
        _write(root, "research/log.md", LOG)
        _commit(root)
        assert any("research/log.md" in p for p in G.obstacles(root, "001"))


class TestQuota:
    def _fill(self, root, n):
        rows = "".join(f"| 2027-02-{i % 28 + 1:02d} | lần thử khác {i} | x |\n" for i in range(n))
        _write(root, "research/log.md", LOG.replace("\n## Mục sau", f"{rows}\n## Mục sau"))
        _commit(root)

    def test_the_24th_idea_may_run(self, root):
        self._fill(root, 23)
        _approved(root)
        assert G.trials_used(root) == 24 and G.obstacles(root, "001") == []

    def test_the_25th_idea_cannot_be_approved(self, root):
        """Mọi lần thử mới ghi trong log.md đều trừ quỹ, không riêng ý phòng thi."""
        self._fill(root, 24)
        _registered(root)
        with pytest.raises(G.NotAllowed, match="hết quỹ"):
            G.approve(root, "001", "ok", datetime(2027, 1, 5))

    def test_turns_spent_on_a_branch_not_merged_here_count_too(self, root):
        """Hai phiên AI ở hai nhánh không biết nhau: nhánh nào cũng tưởng mình được lượt cuối."""
        self._fill(root, 23)
        _git(root, "checkout", "-q", "-b", "phien-khac")
        _registered(root, "002")
        _commit(root)
        G.approve(root, "002", "ok", datetime(2027, 1, 5))
        _commit(root)
        _git(root, "checkout", "-q", "main")
        _registered(root)
        _commit(root)
        with pytest.raises(G.NotAllowed, match="hết quỹ 24 ý: .* có 23 lần thử mới, chưa kể ý 002 ở nhánh phien-khac ở máy này .*git (branch -D phien-khac)") as e:
            G.approve(root, "001", "ok", datetime(2027, 1, 5))
        assert not any("hết quỹ" in p for p in G.no_room(root, "002"))                                    # lượt của chính nó thì không tính
        _git(root, *re.search(r"git (branch -D \S+?)\)", str(e.value))[1].split())
        G.approve(root, "001", "ok", datetime(2027, 1, 5))

    def _elsewhere(self, root, *rows, branch="hai", name="origin/hai"):
        """Các dòng `rows` có ở nhánh `branch`; bản tải về từ GitHub của nhánh đó đúng bằng bản ở máy này."""
        _git(root, "config", "remote.origin.url", "x")
        _git(root, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
        _git(root, "checkout", "-q", "-B", branch)
        log = (root / "research/log.md").read_text(encoding="utf-8")
        _write(root, "research/log.md", log.replace("\n## Mục sau", "".join(f"{r}\n" for r in rows) + "\n## Mục sau"))
        _commit(root)
        _git(root, "update-ref", f"refs/remotes/{name}", "HEAD")
        _git(root, "checkout", "-q", "main")

    def test_the_copy_on_github_decides(self, root):
        """Người dùng gỡ dòng, hay xoá cả nhánh, trên GitHub: bản cũ còn nằm ở máy này không được giữ lượt nữa."""
        row = "| 2027-02-01 | Phòng thi ý 005: thử — cấu hình #19 | x |"
        self._elsewhere(root, row)
        _git(root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/hai")
        assert G.astray(root) == [("005", "nhánh hai")]                # đã đẩy lên thì chỉ kể một lần, theo tên trên GitHub
        _git(root, "checkout", "-q", "hai")
        _commit(root)
        _git(root, "checkout", "-q", "main")
        assert G.astray(root) == [("005", "nhánh hai")]                # ở máy này còn một commit chưa đẩy, không dính gì tới dòng đó
        _git(root, "update-ref", "refs/remotes/origin/hai", _git(root, "commit-tree", "main^{tree}", "-p", "hai", "-m", "gỡ dòng"))
        assert G.astray(root) == []
        _git(root, "config", "branch.hai.remote", "origin")
        _git(root, "config", "branch.hai.merge", "refs/heads/hai")
        _git(root, "update-ref", "-d", "refs/remotes/origin/hai")
        assert G.astray(root) == []

    def test_what_this_machine_has_not_pushed_yet_counts(self, root):
        """Duyệt ở nhánh kia, commit rồi mà chưa đẩy: trên GitHub chưa ai thấy, nhưng lượt thì đã trừ."""
        self._elsewhere(root, "| 2027-02-01 | Phòng thi ý 005: thử — cấu hình #19 | x |")
        _git(root, "update-ref", "refs/remotes/origin/hai", "main")
        assert [t for t, _ in G.astray(root)] == ["005"]
        _git(root, "config", "branch.hai.remote", "origin")            # `git switch -c hai origin/cu`: gắn với một nhánh khác, nhánh đó mất rồi
        _git(root, "config", "branch.hai.merge", "refs/heads/cu")
        _git(root, "update-ref", "-d", "refs/remotes/origin/hai")
        assert [t for t, _ in G.astray(root)] == ["005"]

    def test_trials_that_share_a_date_and_a_name_are_counted_one_by_one(self, root):
        """Một chiến lược thử ba cấu hình cùng ngày: sổ thật có những dòng như thế."""
        rows = [f"| 2027-02-01 | ORB (`strategy/orb.py`) — cấu hình #{19 + i} | biên {15 * i} phút |" for i in range(3)]
        self._elsewhere(root, *rows)
        assert len(G.astray(root)) == 3
        self._elsewhere(root, *rows[:2], branch="ba", name="origin/ba")
        assert [b for _, b in G.astray(root)] == ["nhánh hai"] * 3     # nhánh ba chỉ có lại hai trong ba lần đó
        self._elsewhere(root, "| 2027-02-01 | ORB (`strategy/orb.py`) — cấu hình #16 | biên 0 phút |", branch="main", name="origin/main")
        assert len(G.astray(root)) == 2

    def test_a_name_may_contain_an_escaped_bar(self, root):
        self._elsewhere(root, "| 2027-02-01 | Đà \\|m\\| sáng — cấu hình #19 | x |", "| 2027-02-01 | Đà \\|r\\| chiều — cấu hình #20 | x |")
        assert len(G.astray(root)) == 2
        self._elsewhere(root, "|2027-02-01|Đà \\|m\\| sáng — cấu hình #16|x|", branch="main", name="origin/main")          # vẫn dòng đó, gõ sát hơn
        [(trial, _)] = G.astray(root)
        assert "chiều" in trial

    def test_a_row_kept_twice_by_a_merge_elsewhere_is_one_turn(self, root):
        """Nhánh đó tự bị báo thừa dòng khi đứng ở đó; ở đây thì ý chỉ mất một lượt."""
        self._elsewhere(root, *["| 2027-02-01 | Phòng thi ý 005: thử — cấu hình #19 | x |"] * 2)
        assert len(G.astray(root)) == 1

    def test_turns_elsewhere_are_said_branch_by_branch(self):
        lost = [("a|b", "nhánh x"), ("004", "nhánh x"), ("a|c", "nhánh x"), ("003", "nhánh x"), ("a|d", "nhánh y")]
        assert G.where(lost) == "ý 003, 004 và 2 lần thử khác ở nhánh x, 1 lần thử ở nhánh y"

    def test_a_row_smuggled_in_later_blocks_the_run(self, root):
        self._fill(root, 23)
        _approved(root)
        log = (root / "research/log.md").read_text(encoding="utf-8")
        _write(root, "research/log.md", log.replace("\n## Mục sau", "| 2027-03-01 | thêm nữa | x |\n\n## Mục sau"))
        _commit(root)
        assert any("hết quỹ" in p for p in G.obstacles(root, "001"))


class TestAgainstLockedIdeas:
    """Ý mới so với mọi ý đã khoá, đọc từ chính commit đã khoá: hồ sơ hay sổ trên đĩa sửa thế nào cũng không đổi được nó."""

    @pytest.fixture
    def locks(self, root):
        _approved(root)
        return {"001": {"commit": _git(root, "rev-parse", "HEAD"), "time": "2027-01-10T03:00:00+00:00"}}

    def _new(self, root, **files):
        for name, text in files.items():
            _write(root, f"strategy/{name}.py", text)
        _commit(root)
        return f"strategy.{next(iter(files))}:" + ("FirstHour" if "class FirstHour" in next(iter(files.values())) else "Other")

    @pytest.mark.parametrize("files", [
        {"copy": IDEA.replace("0.3", "0.5").replace("FirstHour", "Other").replace("Đà giờ đầu", "Ý khác hẳn")},
        {"copy": IDEA.replace("strategy.helper import half", "strategy.tool import part").replace("half(", "part("),
         "tool": HELPER.replace("half", "part").replace("/ 2", "/ 3")},
        {"shell": "from strategy.first_hour import FirstHour\n\n\nclass Other(FirstHour):\n    pass\n"},
        {"shell": "from strategy.inner import FirstHour\n\n\nclass Other(FirstHour):\n    pass\n", "inner": IDEA.replace("0.3", "0.7")},
    ], ids=["đổi tên và số", "đổi tên cả module phụ", "bọc vỏ", "bọc vỏ rồi đổi số"])
    def test_an_examined_rule_in_new_clothes(self, root, locks, files):
        spec = self._new(root, **files)
        assert any("cùng một luật với ý 001" in p for p in G.conflicts(root, spec, locks, {"001": "KHÔNG"}))

    @pytest.mark.parametrize("copy", [IDEA.replace("0.3", "0.5").replace("FirstHour", "Other"),
                                      "from strategy.first_hour import FirstHour\n\n\nclass Other(FirstHour):\n    pass\n"], ids=["chép", "bọc vỏ"])
    def test_an_examined_rule_whose_helper_was_rewritten_meanwhile(self, root, locks, copy):
        """Sửa một file dùng chung thì tập file của hai ý khác nhau, mà file chính của ý vẫn là luật đã thi."""
        spec = self._new(root, copy=copy, helper="def half(x):\n    return max(x, 1) / 2\n")
        assert any("cùng một luật với ý 001" in p for p in G.conflicts(root, spec, locks, {"001": "KHÔNG"}))

    def test_an_examined_rule_that_sheds_its_shell(self, root):
        """Ý đã thi chỉ là cái vỏ quanh `first_hour`: đem chính `first_hour` (đổi tên, đổi số) đi thi cũng là thi lại."""
        _write(root, "strategy/shell.py", "from strategy.first_hour import FirstHour\n\n\nclass Other(FirstHour):\n    pass\n")
        _commit(root)
        _approved(root, spec="strategy.shell:Other")
        locks = {"001": {"commit": _git(root, "rev-parse", "HEAD"), "time": "2027-01-10T03:00:00+00:00"}}
        spec = self._new(root, copy=IDEA.replace("0.3", "0.5").replace("FirstHour", "Other"))
        assert any("cùng một luật với ý 001" in p for p in G.conflicts(root, spec, locks, {"001": "KHÔNG"}))

    def test_the_examined_rule_is_the_one_in_the_locked_commit(self, root, locks):
        """Viết lại file của ý đã thi thành luật khác, rồi đem luật cũ đi thi dưới tên mới."""
        _write(root, "strategy/first_hour.py", IDEA.replace("bar.close", "bar.open"))
        spec = self._new(root, copy=IDEA.replace("FirstHour", "Other"))
        assert any("cùng một luật với ý 001" in p for p in G.conflicts(root, spec, locks, {"001": "KHÔNG"}))

    def test_a_different_rule_that_shares_a_helper_is_welcome(self, root, locks):
        spec = self._new(root, other=IDEA.replace("half(bar.close) > 0.3", "half(bar.open) > half(bar.close)"))
        assert G.conflicts(root, spec, locks, {"001": "KHÔNG"}) == []

    def test_a_locked_rule_that_never_got_a_word_may_come_back(self, root, locks):
        """Máy chấm hỏng sau khi khoá: ý chưa được chấm lần nào, nên đăng ký lại bằng số mới (tốn thêm một lượt của quỹ)."""
        assert G.conflicts(root, SPEC, locks, {}) == []

    def test_the_ruler_may_not_change_between_two_ideas(self, root, locks, monkeypatch):
        spec = self._new(root, other=IDEA.replace("bar.close", "bar.open"))
        _write(root, "config/settings.yaml", "risk: {max_contracts: 1}\nexam: {stop_fill: 0}\n")
        _commit(root)
        assert any("stop_fill" in p and "001" in p for p in G.conflicts(root, spec, locks, {}))
        _git(root, "checkout", "-q", "HEAD~1", "--", "config")
        _commit(root)
        assert G.conflicts(root, spec, locks, {}) == []
        monkeypatch.setattr(G, "_rules_hash", lambda: "khác")
        assert any("luật chấm" in p for p in G.conflicts(root, spec, locks, {}))

    def test_rows_cut_out_of_the_log_do_not_give_the_quota_back(self, root, locks):
        spec = self._new(root, other=IDEA.replace("bar.close", "bar.open"))
        log = (root / "research/log.md").read_text(encoding="utf-8")
        _write(root, "research/log.md", log.replace("| 2026-11-01 | cũ #1 | trượt |\n", ""))
        _commit(root)
        assert G.conflicts(root, spec, locks, {}) == ["research/log.md có ít lần thử hơn lúc khoá ý 001"]

    def test_every_locked_idea_still_has_its_row(self, root, locks):
        """Hai nhánh chưa gộp: nhánh này thiếu dòng của ý đã khoá ở nhánh kia thì quỹ bị đếm thiếu, dù số dòng vẫn bằng nhau."""
        spec = self._new(root, other=IDEA.replace("bar.close", "bar.open"))
        _write(root, "research/log.md", LOG.replace("\n## Mục sau", "| 2027-01-09 | lần thử khác | x |\n\n## Mục sau"))
        _commit(root)
        commit, said = locks["001"]["commit"], "research/log.md không có dòng nào chứa '| Phòng thi ý 001: ' của ý đã khoá, nên quỹ đang đếm thiếu: "
        _git(root, "update-ref", "refs/remotes/origin/da-gop", commit)                 # nhánh này có dòng đó, nhưng đã gộp rồi: gộp nữa cũng vậy
        assert G.conflicts(root, spec, locks, {}) == [said + f"trả lại nguyên dòng đó, lấy từ git show {commit[:12]}:research/log.md"]
        lone = _git(root, "-c", "user.name=t", "-c", "user.email=t@x", "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "việc khác").strip()
        _git(root, "update-ref", "refs/remotes/origin/HEAD-cu", lone)                  # nhánh này chưa gộp, nhưng cũng không có dòng đó
        _git(root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/khac")
        row = "\n".join(ln for ln in _git(root, "show", f"{commit}:research/log.md").splitlines() if "ý 001" in ln)
        _git(root, "checkout", "-q", "--detach")
        _write(root, "research/log.md", (root / "research/log.md").read_text(encoding="utf-8").replace("\n## Mục sau", f"{row}\n\n## Mục sau"))
        _commit(root)
        _git(root, "update-ref", "refs/remotes/origin/khac", "HEAD")
        _git(root, "checkout", "-q", "main")
        assert G.conflicts(root, spec, locks, {}) == [said + "nó đang ở nhánh khác, git merge origin/khac"]
        _write(root, "research/log.md", (root / "research/log.md").read_text(encoding="utf-8").replace("\n## Mục sau", f"{row}\n\n## Mục sau"))
        assert G.conflicts(root, spec, locks, {}) == []                                 # chép lại rồi, chưa commit: lệnh duyệt sắp ghi vào đúng file này

    def test_a_new_key_in_the_exam_section_is_not_a_new_ruler(self, root, locks):
        spec = self._new(root, other=IDEA.replace("bar.close", "bar.open"))
        _write(root, "config/settings.yaml", "risk: {max_contracts: 1}\nexam: {note: x}\n")
        _commit(root)
        assert G.conflicts(root, spec, locks, {}) == []

    def test_what_changed_in_the_grader_since_the_last_exam_is_listed(self, root, locks):
        """Sửa engine hay một giới hạn rủi ro giữa hai ý là được phép, nhưng người duyệt phải biết hai ý bị chấm bằng hai thước."""
        assert G.ruler_changes(root, locks) == G.ruler_changes(root, {}) == []
        self._new(root, other=IDEA.replace("bar.close", "bar.open"))
        _write(root, "config/settings.yaml", "risk: {max_contracts: 1, max_trades_per_day: 9}\nmonitoring: {x: 1}\n")
        _commit(root)
        assert G.ruler_changes(root, locks) == ["config/settings.yaml: risk.max_trades_per_day None → 9"]
        _write(root, "backtest/engine.py", "x = 1\n")
        _commit(root)
        assert G.ruler_changes(root, locks) == ["backtest/engine.py", "config/settings.yaml: risk.max_trades_per_day None → 9"]
        _write(root, G.MANIFEST, json.dumps({"last_day": "2025-07-21", "months": {}, "sha256": "cd" * 32}))
        _commit(root)
        assert G.ruler_changes(root, locks)[1] == f"{G.MANIFEST}: ý này chấm trên kho nến khác ý 001"
        _registered(root, "002", spec=self._new(root, third=IDEA))
        later = {"commit": _git(root, "rev-parse", "HEAD"), "time": "2027-03-01T03:00:00+00:00"}
        assert G.ruler_changes(root, {"002": later, **locks}) == []                     # so với ý khoá gần nhất

    def test_yard_trades_shared_with_another_idea_are_pointed_out(self, root, locks):
        old = YARD["entries"]
        assert G.lookalikes(root, "002", old[:9] + ["2026-05-04 S"], locks) == {"001": 0.9}
        assert G.lookalikes(root, "002", old[:3], locks) == {"001": 1.0}                       # tập con: ý cũ thêm một bộ lọc
        assert G.lookalikes(root, "002", [e.replace("L", "S") for e in old], locks) == {}      # cùng ngày nhưng ngược chiều
        (root / G.IDEAS / "001.json").unlink()                                                 # hồ sơ nằm ở nhánh khác: đọc từ bản đã khoá
        assert G.lookalikes(root, "002", old, locks) == {"001": 1.0} and G.lookalikes(root, "002", old, {}) == {}

    def test_ideas_still_waiting_for_their_turn_are_compared_too(self, root):
        """Hai biến thể đăng ký cùng lúc, chưa ý nào khoá: người duyệt phải biết trước khi tốn hai lượt."""
        _registered(root)
        assert G.lookalikes(root, "002", YARD["entries"], {}) == {"001": 1.0}
        assert G.lookalikes(root, "001", YARD["entries"], {}) == {}                            # đăng ký lại chính nó


class TestIdeasThatShareARuleFile:
    """Hai ý chưa có chữ mà file chính của ý này nằm trong code của ý kia: ý nào có chữ trước thì ý kia bị coi là đã thi, dù là hai luật
    khác hẳn. Phải biết từ lúc đăng ký, khi chưa mất gì."""
    BORROWER = IDEA.replace("bar.close", "bar.open").replace("from strategy.base", "from strategy.first_hour import FirstHour as Cu\nfrom strategy.base")

    def _add(self, root, name, text):
        _write(root, f"strategy/{name}.py", text)
        _commit(root)
        return f"strategy.{name}:FirstHour"

    def _lock(self, root):
        return {"001": {"commit": _git(root, "rev-parse", "HEAD"), "time": "2027-01-10T03:00:00+00:00"}}

    def test_a_function_borrowed_from_a_waiting_idea(self, root):
        spec = self._add(root, "second", self.BORROWER)
        _approved(root)
        (why,) = G.entangled(root, "002", spec, {}, {})
        assert "ý 001" in why and "chép" in why
        _registered(root, "002", spec=spec)
        assert len(G.entangled(root, "001", SPEC, {}, {})) == 1        # nhìn từ phía ý cho mượn cũng vậy
        spec = self._add(root, "second", IDEA.replace("bar.close", "bar.open"))
        assert G.entangled(root, "002", spec, {}, {}) == G.entangled(root, "001", SPEC, {}, {}) == []

    def test_the_same_rule_under_a_second_number(self, root):
        """Mỗi luật chỉ được một chữ, nên số thứ hai chỉ tốn thêm một lượt của quỹ."""
        _approved(root)
        spec = self._add(root, "copy", IDEA.replace("0.3", "0.5"))
        (why,) = G.entangled(root, "002", spec, {}, {})
        assert "giữ số 001 thì đăng ký lại bằng số 001" in why and "giữ số 002 thì xoá research/exam/ideas/001.json" in why
        assert G.entangled(root, "001", spec, {}, {}) == []            # đăng ký lại chính số đó
        _registered(root, "002", spec=spec)                            # hai phiên cùng làm một luật rồi gộp nhánh: cả hai số đều có hồ sơ
        for idea, spec_ in (("001", SPEC), ("002", spec)):             # hai số cùng nói một lời, không chỉ qua chỉ lại
            (why,) = G.entangled(root, idea, spec_, {}, {})
            assert "giữ số 001 thì xoá research/exam/ideas/002.json" in why and "giữ số 002 thì xoá research/exam/ideas/001.json" in why
        (root / "research/exam/ideas/002.json").unlink()
        assert G.entangled(root, "001", SPEC, {}, {}) == []

    def test_a_locked_idea_that_never_got_a_word(self, root):
        """Máy chấm hỏng ở ý 001: chính luật đó được đi lại bằng số mới, còn ý khác mượn hàm của nó thì vẫn làm nó mất lượt."""
        _approved(root)
        locks = self._lock(root)
        assert G.entangled(root, "002", SPEC, locks, {}) == []
        spec = self._add(root, "second", self.BORROWER)
        (why,) = G.entangled(root, "002", spec, locks, {})
        assert "chép" in why and "giữ số" not in why and "xoá" not in why                                      # số đã khoá thì không đăng ký lại được
        x = G.load(root, "001")
        G.write_json_atomic({**x, "strategy": "strategy.base:StrategyContext"}, root / G.IDEAS / "001.json")
        assert G.entangled(root, "002", spec, locks, {}) == [why]      # hồ sơ trên đĩa bị thay: so với bản đã khoá
        assert G.entangled(root, "002", spec, locks, {"001": "KHÔNG"}) == []                                 # đã có chữ: `twins` nói
        _write(root, "strategy/first_hour.py", IDEA.replace("half(bar.close)", "half(half(bar.close))"))      # viết lại file sau khi khoá
        _commit(root)
        assert G.entangled(root, "002", spec, locks, {}) == []         # thứ đã khoá là bản cũ, ý mới không chứa nó

    def test_a_record_that_is_not_committed_yet(self, root):
        """Vừa đăng ký ý 002, chưa commit hồ sơ, thì người dùng duyệt ý 001."""
        spec = self._add(root, "second", IDEA.replace("bar.close", "bar.open"))
        _approved(root)
        G.register(root, "002", spec, TEXT, YARD, 0.56, datetime(2027, 1, 4, 8, 30), G.ready(root, "002", spec))
        assert G.entangled(root, "001", SPEC, {}, {}) == []
        (root / "research/exam/ideas/002.json").unlink()
        spec = self._add(root, "second", self.BORROWER)
        G.register(root, "002", spec, TEXT, YARD, 0.56, datetime(2027, 1, 4, 8, 30), G.ready(root, "002", spec))
        assert "ý 002" in G.entangled(root, "001", SPEC, {}, {})[0]

    def test_an_idea_whose_file_is_gone(self, root):
        _approved(root)
        _git(root, "rm", "-q", "strategy/first_hour.py")
        spec = self._add(root, "copy", IDEA.replace("0.3", "0.5"))
        assert G.entangled(root, "002", spec, {}, {}) == []

    @pytest.mark.parametrize("text", ["class FirstHour\n", "x = " + "-" * 200 + "1\n"], ids=["sai cú pháp", "lồng quá sâu"])
    def test_an_idea_whose_file_cannot_be_read_is_left_alone(self, root, text):
        """Ý kia tự bị chặn vì file của nó, và lúc nó sửa xong mà đăng ký lại thì phép so này được làm từ phía nó."""
        _approved(root)
        _write(root, "strategy/first_hour.py", text)
        spec = self._add(root, "copy", IDEA.replace("0.3", "0.5"))
        assert G.entangled(root, "002", spec, {}, {}) == []
        with pytest.raises(G.NotAllowed, match=r"strategy/first_hour\.py dòng \d+: "):
            G.entangled(root, "001", SPEC, {}, {})

    def test_a_git_read_that_fails_is_not_a_missing_file(self, root, monkeypatch):
        """Git hết giờ một nhịp (máy vừa thức dậy): chưa biết gì thì dừng, không bảo thiếu file và không bỏ qua ý kia."""
        _approved(root)
        locks = self._lock(root)
        spec, real = self._add(root, "second", self.BORROWER), lock.git
        monkeypatch.setattr(lock, "git", lambda r, *a, **kw: (None, b"", "hết giờ chờ") if a == ("show", f"{locks['001']['commit']}:strategy/helper.py")
                            else real(r, *a, **kw))
        with pytest.raises(lock.Unsure, match="git show lỗi: hết giờ chờ"):
            G.sources(root, SPEC, locks["001"]["commit"])
        with pytest.raises(lock.Unsure, match="git show lỗi: hết giờ chờ"):
            G.entangled(root, "002", spec, locks, {})


class TestTheRepoItself:
    def test_the_package_file_of_strategy_stays_empty(self):
        """Nó chạy khi import bất cứ file strategy nào. Nhập lại một ý ở đó thì mọi ý sau bị coi là cùng một luật với ý ấy."""
        assert (REPO / "strategy/__init__.py").read_text(encoding="utf-8").strip() == ""

    def test_two_yard_logs_merge_by_themselves(self, root):
        """Máy thi và phiên AI cùng đo thì mỗi bên thêm một dòng vào cuối sổ: `git pull` không được bắt ai gỡ xung đột."""
        _write(root, ".gitattributes", (REPO / ".gitattributes").read_text(encoding="utf-8"))
        _commit(root)
        _git(root, "branch", "khac")
        for n in (1, 2):                                               # lần đầu cả hai bên cùng TẠO file
            for branch, idea in (("main", "001"), ("khac", "002")):
                _git(root, "switch", "-q", branch)
                G.log_yard(root, idea, SPEC, f"commit-{n}", {}, date(2027, 1, 4))
                _commit(root)
            _git(root, "merge", "-q", "--no-edit", "main")
            assert (G.times_measured(root, "001", ""), G.times_measured(root, "002", "")) == (n, n)
            assert "<<<<" not in (root / G.YARD_LOG).read_text(encoding="utf-8")
            _git(root, "switch", "-q", "main")
            _git(root, "merge", "-q", "--ff-only", "khac")


class TestStopRule:
    LOCKS = {"001": {"time": "2027-01-10T03:00:00+00:00"}, "002": {"time": "2027-06-10T03:00:00+00:00"}}

    def test_two_years_after_the_first_exam_without_a_pass_it_is_over(self):
        assert G.time_is_up(self.LOCKS, {"001": "KHÔNG", "002": "KHÔNG"}, date(2029, 1, 10)) is False
        assert G.time_is_up(self.LOCKS, {"001": "KHÔNG", "002": "KHÔNG"}, date(2029, 1, 11)) is True

    def test_not_over_when_one_idea_passed_or_nothing_was_examined(self):
        assert G.time_is_up(self.LOCKS, {"001": "KHÔNG", "002": "ĐẠT"}, date(2030, 1, 1)) is False
        assert G.time_is_up({}, {}, date(2030, 1, 1)) is False
