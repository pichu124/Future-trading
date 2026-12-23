"""Chạy thi trọn đường: diễn tập → khoá → chấm trong tiến trình riêng → một chữ. Kho git cục bộ, nến giả; không đụng GitHub."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

from backtest.exam import __main__ as cli
from backtest.exam import bars as B
from backtest.exam import fake, lock, registry
from backtest.exam import run as R
from backtest.exam.rules import DAT, KHONG, RULES
from core.calendar import TradingCalendar
from utils.atomic_io import write_json_atomic

REPO = Path(__file__).resolve().parent.parent
CAL, TODAY = TradingCalendar.default(), date(2027, 2, 1)
FIRST, LAST = date(2025, 5, 20), RULES.last_day                    # kỳ thi rút gọn còn hai tháng để test chạy nhanh
YARD = {"days": 230, "trades": 184, "per_day": 0.8, "net_adr": 3.2, "false_alarm": 1.1}
TEXT = {"title": "Ý mẫu", "kind": "mẫu", "reason": "để test", "source": "không có"}
LOG = "# Nhật ký\n\n| Ngày | Chiến lược |\n|---|---|\n" + "".join(f"| 2026-11-{i + 1:02d} | cũ |\n" for i in range(RULES.old_trials))

_IDEA = (REPO / "tests" / "exam_idea.py").read_text(encoding="utf-8")
_SIDE, _FIRST_LINE = "        side = 1 if move > 0 else -1\n", "        day, now = "
IDEAS = {
    "001": _IDEA,                                                                                          # theo giờ đầu: kho thi có đà ⇒ ĐẠT
    "002": _IDEA.replace(_SIDE, "        side = -1 if move > 0 else 1\n"),                                 # ngược lại ⇒ KHÔNG
    "003": _IDEA.replace(_FIRST_LINE, "        if bar.close * 0.01 > 30:\n            raise ValueError(f'giá {bar.close}')\n" + _FIRST_LINE),
    "004": _IDEA.replace(_SIDE, "        side = 1 if next(iter({str(bar.close), str(bar.open), 'x'})) == 'x' else -1\n"),      # thứ tự của set
    "005": _IDEA.replace(_SIDE, _SIDE + "        side = side / (bar.interval_s - 60)\n"),                  # hỏng trên mọi loại nến
}


def git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@x")
    r = subprocess.run(["git", "-C", str(root), *map(str, args)], capture_output=True, encoding="utf-8", env=env)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def commit(root):
    git(root, "add", "-A")
    git(root, "commit", "-qm", "x", "--allow-empty")


def edit(f, old, new):
    text = f.read_text(encoding="utf-8")
    assert old in text, f"{f.name}: {old}"
    f.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """Kho code thật chép ra, cửa sổ thi rút gọn, năm ý đã đăng ký và duyệt, đã đẩy lên một "GitHub" cục bộ."""
    tmp = tmp_path_factory.mktemp("phong_thi")
    root, store = tmp / "may1", tmp / "kho"
    fake.write_store(store, [d for d in (FIRST + timedelta(days=i) for i in range((LAST - FIRST).days + 1)) if CAL.is_trading_day(d)],
                     seed=21, trend=3.0)
    for f in store.rglob("*.parquet"):                             # kho thi ở mức giá 4.000, kho diễn tập ở mức 1.000
        df = pd.read_parquet(f)
        df[["open", "high", "low", "close"]] += 3000
        df.to_parquet(f)
    for d in registry.CODE_DIRS:
        shutil.copytree(REPO / d, root / d, ignore=shutil.ignore_patterns("__pycache__"))
    edit(root / "backtest/exam/rules.py", "(date(2020, 1, 1), date(2022, 1, 1))", "(date(2025, 6, 3), date(2025, 6, 16))")
    edit(root / "backtest/exam/rules.py", "first_day: date = date(2019, 10, 1)", "first_day: date = date(2025, 5, 20)")
    edit(root / "config/settings.yaml", "fill_cost: null", "fill_cost: measured")
    edit(root / "config/settings.yaml", "stop_fill: null", "stop_fill: 0.25")
    for i, text in IDEAS.items():
        (root / f"strategy/y_{i}.py").write_text(text, encoding="utf-8", newline="\n")
    (root / "research/exam").mkdir(parents=True)
    (root / "research/log.md").write_text(LOG, encoding="utf-8", newline="\n")
    write_json_atomic(B.manifest(store, LAST), root / registry.MANIFEST)
    git(tmp, "init", "-q", "-b", "main", root)
    commit(root)
    for i in IDEAS:
        registry.register(root, i, f"strategy.y_{i}:FirstHour", TEXT, YARD, 0.56, TODAY)
        commit(root)
        registry.approve(root, i, "Duyệt", TODAY)
        commit(root)
    git(tmp, "init", "-q", "--bare", "-b", "main", tmp / "github.git")
    return tmp


class World:
    def __init__(self, built, tmp, monkeypatch):
        self.tmp, self.store, self.reports, self.said = tmp, built / "kho", tmp / "bao_cao", []
        self.bare, self.temp = tmp / "github.git", tmp / "tam"
        shutil.copytree(built / "github.git", self.bare)
        self.temp.mkdir()
        self.built, self.monkeypatch = built, monkeypatch
        self.place = self.machine("may1")
        git(self.place.root, "push", "-q", "origin", "main")
        monkeypatch.setattr(tempfile, "tempdir", str(self.temp))
        monkeypatch.setattr(R, "OFFICIAL", R.plain_url(str(self.bare)))

    def machine(self, name):
        root = self.tmp / name
        shutil.copytree(self.built / "may1", root)
        git(root, "remote", "add", "origin", self.bare)
        return lock.Place(root, self.tmp / f"state_{name}", host=name, wait=lambda s: None)

    def run(self, idea, place=None, **kw):
        return R.run(place or self.place, idea, kw.pop("store", self.store), TODAY, self.reports, say=self.said.append, **kw)

    def tags(self):
        return git(self.bare, "for-each-ref", "--format=%(refname:strip=2)", "refs/tags").split()

    def no_child(self, only_for=None):
        """Từ đây, gọi tiến trình chấm (hoặc diễn tập) là hỏng test."""
        real = R.child

        def refuse(tree, mode, *args, **kw):
            assert only_for is not None and mode != only_for, f"không được chạy {mode}"
            return real(tree, mode, *args, **kw)
        self.monkeypatch.setattr(R, "child", refuse)

    def no_rehearsal(self):
        self.monkeypatch.setattr(R, "rehearse", lambda *a: None)


@pytest.fixture
def w(built, tmp_path, monkeypatch):
    return World(built, tmp_path, monkeypatch)


def silent(w, capfd):
    """Không còn file nào, không chữ nào lọt ra màn hình, không con số nào giống giá trong lời kể."""
    out, err = capfd.readouterr()
    assert (out, err) == ("", "") and list(w.temp.iterdir()) == []
    assert not re.search(r"\d[.,]\d|\d{4}", " ".join(w.said))


class TestTheWholeWay:
    def test_a_real_edge_passes_and_the_report_stays_outside_the_repo(self, w, capfd):
        assert w.run("001") == DAT
        silent(w, capfd)
        assert sorted(w.tags()) == ["exam-result/001", "exam/001"] and lock.results(w.place) == {"001": DAT}
        page = (w.reports / "001.html").read_text(encoding="utf-8")
        assert "KHÔNG dán vào phiên AI" in page and "Win rate" in page
        assert git(w.place.root, "status", "--porcelain") == ""
        w.no_child()
        assert w.run("001") == DAT                                 # gõ lại thì đọc chữ cũ, không chấm lại

    @pytest.mark.parametrize("idea", ["002", "003"])               # 003: code của ý ném lỗi kèm giá, chỉ trên nến thật
    def test_a_failure_is_one_word_and_leaves_nothing_behind(self, w, capfd, idea):
        w.no_rehearsal()
        assert w.run(idea) == KHONG
        silent(w, capfd)
        assert not w.reports.exists() and lock.results(w.place) == {idea: KHONG}


class TestRehearsal:
    """Nến giả, trước khi khoá: hỏng ở đây không tốn lượt."""

    def test_an_answer_that_depends_on_the_order_of_a_set_is_refused(self, w):
        with pytest.raises(registry.NotAllowed, match="hai lượt"):
            w.run("004")
        assert w.tags() == []

    def test_a_crash_is_shown_in_full_because_the_bars_are_fake(self, w):
        with pytest.raises(registry.NotAllowed, match="ZeroDivisionError"):
            w.run("005")
        assert w.tags() == []

    @pytest.mark.parametrize("code,said,why", [(0, '{"trades": 3, "fingerprint": "x"}', "3 lệnh"), (None, "", "quá lâu")])
    def test_too_few_trades_or_too_slow(self, w, monkeypatch, code, said, why):
        monkeypatch.setattr(R, "child", lambda *a, **k: (code, said))
        with pytest.raises(registry.NotAllowed, match=why):
            w.run("001")
        assert w.tags() == []


class TestInterrupted:
    def test_bars_that_differ_by_one_tick_are_refused_and_the_same_command_works_after_repair(self, w, capfd):
        broken = w.tmp / "kho_hong"
        shutil.copytree(w.store, broken)
        f = broken / "VN30F1M" / "2025-06.parquet"
        df = pd.read_parquet(f)
        df.loc[7, "high"] += 0.1
        df.to_parquet(f)
        w.no_rehearsal()
        with pytest.raises(R.NotGraded, match="VN30F1M/2025-06") as e:
            w.run("002", store=broken)
        assert not re.search(r"\d\.\d", str(e.value))
        assert w.tags() == ["exam/002"]
        w.no_child(only_for="rehearse")                            # đã khoá thì không diễn tập lại
        assert w.run("002") == KHONG
        silent(w, capfd)

    def test_killed_after_the_lock_then_run_again_gives_the_answer(self, w, monkeypatch):
        w.no_rehearsal()
        real = R.child
        monkeypatch.setattr(R, "child", lambda *a, **k: (-9, ""))
        with pytest.raises(R.NotGraded, match="gõ lại"):
            w.run("001")
        monkeypatch.setattr(R, "child", real)
        (w.place.root / "strategy/y_001.py").write_text("hỏng", encoding="utf-8")          # cây làm việc đổi thì vẫn chấm bản đã khoá
        assert w.run("001") == DAT

    def test_the_other_machine_can_finish_only_when_told_to(self, w, monkeypatch):
        w.no_rehearsal()
        real = R.child
        monkeypatch.setattr(R, "child", lambda *a, **k: (-9, ""))
        with pytest.raises(R.NotGraded):
            w.run("002")
        monkeypatch.setattr(R, "child", real)
        other = w.machine("may2")
        with pytest.raises(lock.Refused, match="nơi khác"):
            w.run("002", place=other)
        assert w.run("002", place=other, take_over=True) == KHONG

    def test_a_fault_of_the_grader_is_not_a_no(self, w, monkeypatch):
        w.no_rehearsal()
        monkeypatch.setattr(R, "child", lambda *a, **k: (64, "ZeroDivisionError ở backtest/engine.py:12\n"))
        with pytest.raises(R.NotGraded, match=r"backtest/engine\.py:12"):
            w.run("001")
        assert w.tags() == ["exam/001"]


class TestNothingIsReadUnlessTheLockIsOnGitHub:
    """Mọi lời từ chối đều xảy ra trước khi tiến trình chấm được chạy."""

    @pytest.fixture(autouse=True)
    def _no_reading(self, w):
        w.no_child()

    def refused(self, w, error=registry.NotAllowed, match="", idea="001", **kw):
        with pytest.raises(error, match=match):
            w.run(idea, **kw)
        assert w.tags() == []

    def test_the_push_is_rejected(self, w):
        w.no_rehearsal()
        hook = w.bare / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", newline="\n")
        hook.chmod(0o755)
        self.refused(w, lock.Unsure)

    def test_another_machine_opened_it(self, w):
        w.no_rehearsal()
        other = w.machine("may2")
        x = registry.load(other.root, "001")
        lock.acquire(other, "001", git(other.root, "rev-parse", "HEAD"),
                     {"content": registry.content_hash(x), "skeleton": x["frozen"]["skeleton"]})
        with pytest.raises(lock.Refused, match="may2"):
            w.run("001")

    def test_a_deleted_lock_stops_everything(self, w):
        w.no_rehearsal()
        x = registry.load(w.place.root, "001")
        lock.acquire(w.place, "001", git(w.place.root, "rev-parse", "HEAD"),
                     {"content": registry.content_hash(x), "skeleton": x["frozen"]["skeleton"]})
        git(w.bare, "update-ref", "-d", "refs/tags/exam/001")
        self.refused(w, lock.Tampered, "xoá", idea="002")

    def test_origin_is_not_the_official_repo(self, w, monkeypatch):
        monkeypatch.setattr(R, "OFFICIAL", "github.com/pichu124/future-trading")
        self.refused(w, match="origin")

    def test_the_commit_is_not_on_github_yet(self, w):
        commit(w.place.root)
        self.refused(w, match="push")

    @pytest.mark.parametrize("name", ["fill_cost: measured", "stop_fill: 0.25"])
    def test_the_cost_audit_has_not_settled_the_two_choices(self, w, name):
        key = name.split(":")[0]
        edit(w.place.root / "config/settings.yaml", name, f"{key}: null")
        self.refused(w, match=f"exam.{key}")

    def test_a_month_is_missing_from_the_store(self, w):
        store = w.tmp / "kho_thieu"
        shutil.copytree(w.store, store)
        (store / "VN30F2M" / "2025-05.parquet").unlink()
        self.refused(w, match="VN30F2M/2025-05", store=store)

    def test_code_changed_after_the_approval(self, w):
        edit(w.place.root / "strategy/y_001.py", "min_move: float = 0.02", "min_move: float = 0.03")
        self.refused(w, match="chưa commit")
        commit(w.place.root)
        git(w.place.root, "push", "-q", "origin", "main")
        self.refused(w, match="strategy khác bản đăng ký")

    def test_the_two_years_are_over(self, w, monkeypatch):
        monkeypatch.setattr(registry, "time_is_up", lambda *a: True)
        self.refused(w, match="hai năm")

    def test_ids_outside_the_quota(self, w):
        self.refused(w, match="001 tới 024", idea="025")


class TestExport:
    def test_exact_bytes_of_the_commit_and_only_the_grading_folders(self, w, tmp_path):
        root = w.place.root
        (root / "strategy/__pycache__").mkdir()
        (root / "strategy/__pycache__/y_001.cpython-313.pyc").write_bytes(b"ma may")          # chạy thay mã nguồn đã duyệt ⇒ không chép
        (root / ".gitattributes").write_text("*.py text eol=crlf export-ignore\n", encoding="utf-8")
        (root / "live").mkdir()
        (root / "live/x.py").write_text("x = 1\n", encoding="utf-8")
        commit(root)
        git(root, "config", "core.autocrlf", "true")
        R.export(w.place, "HEAD", tmp_path / "ban_sao")
        names = {f.relative_to(tmp_path / "ban_sao").as_posix() for f in (tmp_path / "ban_sao").rglob("*") if f.is_file()}
        assert {n.split("/")[0] for n in names} == {*registry.CODE_DIRS, "research"}
        assert "research/log.md" not in names and "research/exam/ideas/001.json" in names
        listed = set(git(root, "ls-tree", "-r", "--name-only", "HEAD", "--", *registry.CODE_DIRS, "research/exam").splitlines())
        assert names == {n for n in listed if not n.endswith(".pyc")} != listed
        data = (tmp_path / "ban_sao/strategy/y_001.py").read_bytes()
        assert data == IDEAS["001"].encode("utf-8")


class TestChildProcess:
    def _tree(self, tmp_path, code):
        f = tmp_path / "cay" / "backtest" / "exam" / "child.py"
        f.parent.mkdir(parents=True)
        f.write_text(code, encoding="utf-8")
        return tmp_path / "cay"

    def test_no_secret_and_no_personal_setting_reaches_it(self, tmp_path, monkeypatch):
        for k in ("TELEGRAM_BOT_TOKEN", "DNSE_API_SECRET", "PYTHONPATH", "PYTHONSTARTUP", "TRADING_MODE"):
            monkeypatch.setenv(k, "BI_MAT_7123")
        tree = self._tree(tmp_path, "import os, sys\nprint(dict(os.environ), sys.path, os.getcwd())")
        code, said = R.child(tree, "x")
        assert code == 0 and "BI_MAT_7123" not in said and "PYTHONHASHSEED" in said
        assert str(REPO) not in said.replace(sys.prefix, "")

    def test_a_warning_on_the_error_stream_does_not_hide_the_answer(self, tmp_path):
        tree = self._tree(tmp_path, "import sys\nprint('xong', flush=True)\nprint('cảnh báo', file=sys.stderr)")
        assert R.child(tree, "x")[1].splitlines()[-1] == "xong"

    def test_hash_seed_and_time_limit(self, tmp_path):
        tree = self._tree(tmp_path, "import sys, time\nprint(sys.flags.hash_randomization, hash('a'))\ntime.sleep(float(sys.argv[1]))")
        one, two, again = (R.child(tree, 0, hash_seed=s)[1] for s in (0, 1, 0))
        assert one != two and one == again
        assert R.child(tree, 60, timeout=1)[0] is None


@pytest.mark.parametrize("url", ["https://github.com/pichu124/Future-trading.git", "https://github.com/pichu124/future-trading",
                                 "git@github.com:pichu124/Future-trading.git", "ssh://git@github.com/pichu124/Future-trading",
                                 "https://x-access-token:abc@github.com/pichu124/Future-trading.git/"])
def test_every_spelling_of_the_official_address(url):
    assert R.plain_url(url) == R.OFFICIAL


class TestCommandLine:
    def go(self, w, *args):
        return cli.main(["--store", str(w.store), "--reports", str(w.reports), *args], place=w.place, today=TODAY)

    @pytest.mark.parametrize("word,here", [(DAT, True), (DAT, False), (KHONG, False)])
    def test_run_ends_with_one_word_and_the_same_exit_code(self, w, monkeypatch, capfd, word, here):
        """Ý ĐẠT mà báo cáo nằm ở máy khác thì không chỉ tới một file không có."""
        monkeypatch.setattr(R, "run", lambda *a, **k: word)
        if here:
            w.reports.mkdir()
            (w.reports / "001.html").write_text("x", encoding="utf-8")
        assert self.go(w, "run", "001") == 0
        out, err = capfd.readouterr()
        assert out.splitlines()[0] == word and err == ""
        assert (str(w.reports / "001.html") in out) is here

    def test_ctrl_c_says_how_to_go_on(self, w, monkeypatch, capfd):
        monkeypatch.setattr(R, "run", lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt))
        assert self.go(w, "run", "001") == 130
        out, err = capfd.readouterr()
        assert "gõ lại" in err and "Traceback" not in err

    def test_a_refusal_is_one_line_without_a_traceback(self, w, capfd):
        assert self.go(w, "run", "009") == 1
        out, err = capfd.readouterr()
        assert out == "" and "009 chưa đăng ký" in err and "Traceback" not in err

    def test_list_shows_the_state_of_every_idea_and_the_quota(self, w, capfd):
        w.no_rehearsal()
        w.run("002")
        assert self.go(w, "list") == 0
        out = capfd.readouterr().out
        assert re.search(r"002.*KHÔNG", out) and re.search(r"001.*đã duyệt", out) and "5/24" in out

    def test_manifest_and_check_say_counts_only(self, w, capfd):
        (w.place.root / registry.MANIFEST).unlink()
        assert self.go(w, "bars", "manifest") == 0
        assert self.go(w, "bars", "check") == 0
        out, err = capfd.readouterr()
        assert err == "" and "phiên có nến" in out and "đo được chênh giá" in out and "khớp bản kê" in out
        assert not re.search(r"\d+\.\d", out) and git(w.place.root, "status", "--porcelain") == ""

    def test_register_and_approve(self, w, monkeypatch, capfd):
        monkeypatch.setattr(cli.room, "yard", lambda *a, **k: YARD)
        monkeypatch.syspath_prepend(str(REPO / "tests"))
        args = [x for k, v in TEXT.items() for x in (f"--{k}", v)]
        (w.place.root / "strategy/y_006.py").write_text(IDEAS["001"] + "\n\nX = 1\n", encoding="utf-8")
        commit(w.place.root)
        monkeypatch.setattr(cli, "idea_class", lambda spec: object)
        assert self.go(w, "register", "006", "--strategy", "strategy.y_006:FirstHour", *args) == 0
        assert registry.load(w.place.root, "006")["yard"] == YARD
        commit(w.place.root)
        assert self.go(w, "approve", "006", "--words", "Duyệt ý 006") == 0
        assert registry.load(w.place.root, "006")["approval"]["words"] == "Duyệt ý 006"
        assert "0.8" in capfd.readouterr().out                      # số ở sân tập thì được in
