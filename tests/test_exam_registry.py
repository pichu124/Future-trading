"""Sổ ý của phòng thi: điều kiện được thi, quỹ 24, người dùng duyệt, đóng băng code. Kho git tạm, không có giá nào."""
import json
import os
import subprocess
from datetime import date
from pathlib import Path

import pytest

from backtest.exam import registry as G
from backtest.exam.rules import RULES

BASE = (Path(__file__).resolve().parent.parent / "strategy" / "base.py").read_text(encoding="utf-8")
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
YARD = {"days": 230, "trades": 184, "per_day": 0.8, "net_adr": 3.2, "false_alarm": 1.1, "bars": "ab",
        "entries": [f"2026-04-{d:02d} L" for d in range(1, 11)]}
SPEC = "strategy.first_hour:FirstHour"
TEXT = {"title": "Đà giờ đầu", "kind": "đà trong ngày", "reason": "Lệnh tổ chức chia nhỏ cả ngày", "source": "arXiv 0000.00000"}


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
    G.register(root, idea, spec, text, yard, need, date(2027, 1, 4), G.ready(root, idea, spec))
    _commit(root)


def _approved(root, idea="001", **kw):
    _registered(root, idea, **kw)
    G.approve(root, idea, "Duyệt cho thi ý này", today=date(2027, 1, 5))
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

    @pytest.mark.parametrize("change,why", [({"net_adr": 0.0}, "sân tập"), ({"net_adr": -1.0}, "sân tập"),
                                            ({"per_day": 0.55}, "0.56"), ({"false_alarm": 1.51}, "báo động giả"),
                                            ({"false_alarm": None}, "báo động giả"), ({"net_adr": float("nan")}, "sân tập")])
    def test_yard_conditions(self, root, change, why):
        with pytest.raises(G.NotAllowed, match=why):
            _registered(root, yard={**YARD, **change})
        assert not (root / G.IDEAS).exists()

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
        with pytest.raises(G.NotAllowed, match=r"strategy/helper.py.*biến chung"):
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
        assert any("biến chung" in p for p in G.code_problems(root, SPEC))

    @pytest.mark.parametrize("spec", ["strategy.first_hour", "backtest.x:Y", "strategy.nope:Y", "strategy.first_hour:Nope",
                                      "strategy.first_hour:half", "strategy.base:StrategyContext"])
    def test_the_strategy_must_be_a_class_in_the_strategy_folder(self, root, spec):
        with pytest.raises(G.NotAllowed, match="strategy"):
            _registered(root, spec=spec)

    @pytest.mark.parametrize("name,text", [("strategy/first_hour.py", IDEA + "# sửa\n"), ("core/new.py", "x = 1\n")])
    def test_uncommitted_code_cannot_be_registered(self, root, name, text):
        _write(root, name, text)
        with pytest.raises(G.NotAllowed, match="commit"):
            _registered(root)

    def test_registering_again_replaces_the_old_version_and_cancels_the_approval(self, root):
        _approved(root)
        _registered(root)
        assert G.load(root, "001")["approval"] is None

    def test_the_files_that_registering_writes_do_not_block_the_next_try(self, root):
        commit = G.ready(root, "001", SPEC)
        G.register(root, "001", SPEC, TEXT, YARD, 0.56, date(2027, 1, 4), commit)
        G.log_yard(root, "001", SPEC, commit, {"refused": "x"}, date(2027, 1, 4))
        assert G.ready(root, "001", SPEC) == commit
        with pytest.raises(G.NotAllowed, match="001.json"):                 # hồ sơ của ý KHÁC thì vẫn phải commit
            G.ready(root, "002", SPEC)

    def test_the_commit_that_was_measured_is_the_one_that_is_frozen(self, root):
        """Đo mất vài phút; commit chen giữa lúc đó thì hồ sơ vẫn thuộc về bản đã đo, và bản mới không được thi."""
        measured = G.ready(root, "001", SPEC)
        _write(root, "strategy/helper.py", HELPER + "\n\nOTHER = 1\n")
        _commit(root)
        x = G.register(root, "001", SPEC, TEXT, YARD, 0.56, date(2027, 1, 4), measured)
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


class TestApprove:
    def test_approval_keeps_the_words_and_adds_one_trial_row(self, root):
        _approved(root)
        x, log = G.load(root, "001"), (root / "research/log.md").read_text(encoding="utf-8")
        assert x["approval"]["words"] == "Duyệt cho thi ý này" and x["approval"]["date"] == "2027-01-05"
        assert G.trials_used(root) == 1
        rows = [ln for ln in log.splitlines() if "Phòng thi ý 001" in ln]
        assert len(rows) == 1 and rows[0].startswith("| 2027-01-05 |")
        assert log.index("cũ #15") < log.index("Phòng thi ý 001") < log.index("## Mục sau")   # cuối bảng, không lạc chỗ khác

    def test_approving_again_after_a_change_does_not_add_a_second_row(self, root):
        _approved(root)
        _approved(root)
        assert G.trials_used(root) == 1

    @pytest.mark.parametrize("words", ["", "   "])
    def test_words_are_required(self, root, words):
        _registered(root)
        with pytest.raises(G.NotAllowed, match="lời duyệt"):
            G.approve(root, "001", words, date(2027, 1, 5))

    def test_a_pipe_or_newline_in_the_title_cannot_break_the_table(self, root):
        _registered(root, text={**TEXT, "title": "a | b\n| 2027-01-01 | lậu |"})
        G.approve(root, "001", "ok", date(2027, 1, 5))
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
        assert any(name.split("/")[0] in p and "khác bản đăng ký" in p for p in G.obstacles(root, "001"))

    def test_changed_bars_manifest(self, root):
        _approved(root)
        _write(root, G.MANIFEST, json.dumps({"last_day": "2025-07-21", "months": {}, "sha256": "cd" * 32}))
        _commit(root)
        assert any("bản kê nến" in p for p in G.obstacles(root, "001"))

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
            G.approve(root, "001", "ok", date(2027, 1, 5))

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
        return {"001": {"commit": _git(root, "rev-parse", "HEAD")}}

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
        _write(root, "research/log.md", LOG)
        _commit(root)
        assert any("ít lần thử hơn" in p for p in G.conflicts(root, spec, locks, {}))

    def test_yard_trades_shared_with_an_examined_idea_are_pointed_out(self, root, locks):
        old = YARD["entries"]
        assert G.lookalikes(root, old[:9] + ["2026-05-04 S"], locks) == {"001": 0.9}
        assert G.lookalikes(root, old[:3], locks) == {"001": 1.0}                       # tập con: ý cũ thêm một bộ lọc
        assert G.lookalikes(root, [e.replace("L", "S") for e in old], locks) == {}      # cùng ngày nhưng ngược chiều


class TestStopRule:
    LOCKS = {"001": {"time": "2027-01-10T03:00:00+00:00"}, "002": {"time": "2027-06-10T03:00:00+00:00"}}

    def test_two_years_after_the_first_exam_without_a_pass_it_is_over(self):
        assert G.time_is_up(self.LOCKS, {"001": "KHÔNG", "002": "KHÔNG"}, date(2029, 1, 10)) is False
        assert G.time_is_up(self.LOCKS, {"001": "KHÔNG", "002": "KHÔNG"}, date(2029, 1, 11)) is True

    def test_not_over_when_one_idea_passed_or_nothing_was_examined(self):
        assert G.time_is_up(self.LOCKS, {"001": "KHÔNG", "002": "ĐẠT"}, date(2030, 1, 1)) is False
        assert G.time_is_up({}, {}, date(2030, 1, 1)) is False
