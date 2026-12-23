"""Sổ ý của phòng thi: điều kiện được thi, quỹ 24, người dùng duyệt, đóng băng code. Kho git tạm, không có giá nào."""
import json
import os
import subprocess
from datetime import date

import pytest

from backtest.exam import registry as G
from backtest.exam.rules import RULES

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
YARD = {"days": 230, "trades": 184, "per_day": 0.8, "net_adr": 3.2, "false_alarm": 1.1}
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
    _write(tmp_path, "strategy/base.py", "x = getattr\n")
    _write(tmp_path, "strategy/first_hour.py", IDEA)
    _write(tmp_path, "strategy/helper.py", HELPER)
    _write(tmp_path, "research/log.md", LOG)
    _write(tmp_path, G.MANIFEST, json.dumps({"last_day": "2025-07-21", "months": {}, "sha256": "ab" * 32}))
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path)
    return tmp_path


def _registered(root, idea="001", spec="strategy.first_hour:FirstHour", yard=YARD):
    G.register(root, idea, spec, TEXT, yard, min_per_day=0.56, today=date(2027, 1, 4))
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
        assert set(x["frozen"]) == {"commit", "trees", "bars", "rules", "skeleton"}
        assert set(x["frozen"]["trees"]) == set(G.CODE_DIRS)

    @pytest.mark.parametrize("field", ["title", "kind", "reason", "source"])
    def test_every_explanation_is_required(self, root, field):
        with pytest.raises(G.NotAllowed, match=field):
            G.register(root, "001", "strategy.first_hour:FirstHour", {**TEXT, field: "  "}, YARD, 0.56, date(2027, 1, 4))

    @pytest.mark.parametrize("change,why", [({"net_adr": 0.0}, "sân tập"), ({"net_adr": -1.0}, "sân tập"),
                                            ({"per_day": 0.55}, "0.56"), ({"false_alarm": 1.51}, "báo động giả"),
                                            ({"false_alarm": None}, "báo động giả"), ({"net_adr": float("nan")}, "sân tập")])
    def test_yard_conditions(self, root, change, why):
        with pytest.raises(G.NotAllowed, match=why):
            _registered(root, yard={**YARD, **change})
        assert not (root / G.IDEAS).exists()

    def test_the_stricter_frequency_applies_when_costs_are_still_assumed(self, root):
        with pytest.raises(G.NotAllowed, match="0.87"):
            G.register(root, "001", "strategy.first_hour:FirstHour", TEXT, YARD, min_per_day=0.87, today=date(2027, 1, 4))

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

    def test_the_scan_reads_the_committed_code_not_the_disk(self, root):
        _write(root, "strategy/helper.py", HELPER + "\nseen = {}\n")
        _commit(root)
        _write(root, "strategy/helper.py", HELPER)
        assert any("biến chung" in p for p in G.code_problems(root, "strategy.first_hour:FirstHour"))

    @pytest.mark.parametrize("spec", ["strategy.first_hour", "backtest.x:Y", "strategy.nope:Y", "strategy.first_hour:Nope",
                                      "strategy.first_hour:half"])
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
        G.register(root, "001", "strategy.first_hour:FirstHour", {**TEXT, "title": "a | b\n| 2027-01-01 | lậu |"}, YARD, 0.56,
                   date(2027, 1, 4))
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


class TestStopRule:
    LOCKS = {"001": {"time": "2027-01-10T03:00:00+00:00"}, "002": {"time": "2027-06-10T03:00:00+00:00"}}

    def test_two_years_after_the_first_exam_without_a_pass_it_is_over(self):
        assert G.time_is_up(self.LOCKS, {"001": "KHÔNG", "002": "KHÔNG"}, date(2029, 1, 10)) is False
        assert G.time_is_up(self.LOCKS, {"001": "KHÔNG", "002": "KHÔNG"}, date(2029, 1, 11)) is True

    def test_not_over_when_one_idea_passed_or_nothing_was_examined(self):
        assert G.time_is_up(self.LOCKS, {"001": "KHÔNG", "002": "ĐẠT"}, date(2030, 1, 1)) is False
        assert G.time_is_up({}, {}, date(2030, 1, 1)) is False
