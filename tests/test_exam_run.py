"""Chạy thi trọn đường: diễn tập → khoá → chấm trong tiến trình riêng → một chữ. Kho git cục bộ, nến giả; không đụng GitHub."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from backtest.exam import __main__ as cli
from backtest.exam import child as grader
from backtest.exam import bars, idea_process, lock, registry
from backtest.exam import run as R
from backtest.exam.rules import DAT, KHONG, RULES
from tests.exam_tools import FIRST, IDEA, LAST, REPO, WINDOWS, edit, exam_store, sessions, small_tree, write_manifest
from tests.test_template import IDEA as TEMPLATE_IDEA

NOW = datetime(2027, 2, 1, 9)
TODAY = NOW.date()
SMALL = replace(RULES, first_day=FIRST, windows=WINDOWS, sessions=tuple(len(sessions(d, LAST)) for d in WINDOWS))
YARD = {"days": 230, "trades": 184, "per_day": 0.8, "busy": 0.7, "net_adr": 3.2, "false_alarm": 1.1, "false_alarm_new": 1.1, "bars": "ab",
        "entries": ["2026-04-01 L"]}
TEXT = {"title": "Ý mẫu", "kind": "mẫu", "reason": "để test", "source": "không có", "vn_data": "no", "since_2023": "no"}
NOTE = {"python": R.PYTHON, "frame": 600}
LOG = "# Nhật ký\n\n| Ngày | Chiến lược |\n|---|---|\n" + "".join(f"| 2026-11-{i + 1:02d} | cũ |\n" for i in range(RULES.old_trials))

_SIDE, _FIRST_LINE = "        side = 1 if move > 0 else -1\n", "        day, now = "
IDEAS = {
    "001": IDEA,                                                                                           # theo giờ đầu: kho thi có đà ⇒ ĐẠT
    "002": IDEA.replace(_SIDE, "        side = -1 if move > 0 else 1\n"),                                  # ngược lại ⇒ KHÔNG
    "003": IDEA.replace(_FIRST_LINE, "        if bar.close * 0.01 > 30:\n            raise ValueError(f'giá {bar.close}')\n" + _FIRST_LINE),
    "004": IDEA.replace(_SIDE, "        side = 1 if next(iter({str(bar.close), str(bar.open), 'x'})) == 'x' else -1\n"),       # thứ tự của set
    "005": IDEA.replace(_SIDE, _SIDE + "        side = side / (bar.interval_s - 60)\n"),                   # hỏng trên mọi loại nến
}
NEW = IDEA.replace(_SIDE, _SIDE + "        side = side * 1\n")                                              # luật khác, chưa có trong sổ


def git(root, *args, ok=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k == "GIT_COMMITTER_DATE"}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@x")
    if "GIT_COMMITTER_DATE" in env:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"]          # commit thường thì hai giờ này là một; rebase tự giữ giờ tác giả của commit cũ
    r = subprocess.run(["git", "-C", str(root), *map(str, args)], capture_output=True, encoding="utf-8", env=env)
    assert (r.returncode == 0) is ok, r.stderr
    return r.stdout.strip()


def commit(root, subject="x"):
    git(root, "add", "-A")
    git(root, "commit", "-qm", subject, "--allow-empty")


def with_archive(root, github):
    """Nhánh lưu nến, một commit không dính gì tới code: GitHub thật có nó từ 16/11/2026, và thiếu nó là có người đã xoá."""
    git(root, "push", "-q", github, f"{git(root, 'commit-tree', '-m', 'kho nến', 'HEAD:config')}:refs/heads/{registry.ARCHIVE}")


def unsettle(root, line, value="null"):
    """Kiểm toán chi phí chưa chốt ô này, hoặc người dùng điền sai kiểu."""
    edit(root / "config/settings.yaml", line, line.split(":")[0] + ": " + value)
    commit(root)


def asked(**change):
    """Các tham số bắt buộc của lệnh `register`."""
    return [x for k, v in {**TEXT, **change}.items() for x in ("--" + k.replace("_", "-"), v)]


def enrol(root, idea, spec, yard=YARD, text=TEXT, at=NOW):
    """Đăng ký rồi một phút sau duyệt, mỗi bước một commit."""
    registry.register(root, idea, spec, text, yard, 0.56, at, registry.ready(root, idea, spec))
    commit(root)
    registry.approve(root, idea, "Duyệt", at + timedelta(minutes=1))
    commit(root)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """Kho code thật chép ra, kỳ thi và sân tập thu nhỏ, năm ý đã đăng ký và duyệt, đã đẩy lên một "GitHub" cục bộ. Ý 001 đo sân
    tập thật; các ý khác mang số chép tay, chỉ thi được khi bỏ qua diễn tập."""
    tmp = tmp_path_factory.mktemp("phong_thi")
    root, store = small_tree(tmp / "may1"), exam_store(tmp / "kho")
    for i, text in {**IDEAS, "moi": NEW}.items():
        (root / f"strategy/y_{i}.py").write_text(text, encoding="utf-8", newline="\n")
    (root / "research/exam").mkdir(parents=True)
    (root / "research/log.md").write_text(LOG, encoding="utf-8", newline="\n")
    write_manifest(root, store)
    git(tmp, "init", "-q", "--template=", "-b", "main", root)
    commit(root)
    measured = R.measure(root, "strategy.y_001:FirstHour", store)
    for i in IDEAS:
        enrol(root, i, f"strategy.y_{i}:FirstHour", measured if i == "001" else YARD)
    git(root, "gc", "-q")                                          # vài file thay cho vài trăm object lẻ: Windows chép chậm
    git(tmp, "init", "-q", "--template=", "--bare", "-b", "main", tmp / "github.git")
    git(root, "push", "-q", tmp / "github.git", "main")
    with_archive(root, tmp / "github.git")
    return tmp


class World:
    def __init__(self, built, tmp, monkeypatch):
        self.tmp, self.store, self.reports, self.said = tmp, built / "kho", tmp / "bao_cao", []
        self.bare, self.temp = tmp / "github.git", tmp / "tam"
        shutil.copytree(built / "github.git", self.bare)
        self.temp.mkdir()
        self.built, self.monkeypatch = built, monkeypatch
        self.place = self.machine("may1")
        monkeypatch.setattr(tempfile, "tempdir", str(self.temp))
        monkeypatch.setattr(R, "OFFICIAL", R.plain_url(str(self.bare)))
        monkeypatch.setattr(R, "RULES", SMALL)
        monkeypatch.setattr(cli, "RULES", SMALL)
        monkeypatch.setattr(R, "MIN_TRADES", 10)
        self.waited, self.before = [], None

    def machine(self, name):
        root = self.tmp / name
        shutil.copytree(self.built / "may1", root)
        git(root, "remote", "add", "origin", self.bare)
        git(root, "fetch", "-q", "origin")
        place = lock.Place(root, self.tmp / f"state_{name}", host=name, wait=lambda s: self.waited.append(s))
        self.checked(place)
        return place

    def checked(self, place, store=None):
        """Máy này vừa chạy xong `bars check` trên kho này."""
        want = json.loads((place.root / registry.MANIFEST).read_text(encoding="utf-8"))
        registry.write_json_atomic({"stamp": bars.stamp(store or self.store, want)}, place.state / bars.CHECKED)

    def push(self, place=None, branch="main"):
        commit((place or self.place).root)
        git((place or self.place).root, "push", "-q", "origin", f"HEAD:{branch}")

    def again(self, place, at=NOW, save=True, approve=True, idea="001", spec="strategy.y_001:FirstHour", **text):
        """Đăng ký lại rồi duyệt trên máy này bằng dòng lệnh; `save`: mỗi bước một commit."""
        self.monkeypatch.setattr(R, "measure", lambda *a, **k: dict(YARD))
        for step in (["register", idea, "--strategy", spec, *asked(**text)], ["approve", idea, "--words", "Duyệt"])[:1 + approve]:
            assert cli.main(["--store", str(self.store), *step], place=place, now=at) == 0
            if save:
                commit(place.root)

    def run(self, idea, place=None, **kw):
        if self.before is None:                                    # Windows: hai file tạm của capfd nằm sẵn ở đây
            self.before = set(self.temp.iterdir())
        return R.run(place or self.place, idea, kw.pop("store", self.store), TODAY, self.reports, say=self.said.append, **kw)

    def spoiled(self):
        """Một kho khác bản kê đúng một bước giá."""
        broken = self.tmp / "kho_hong"
        shutil.copytree(self.store, broken)
        f = broken / "VN30F1M" / "2025-06.parquet"
        df = pd.read_parquet(f)
        df.loc[7, "high"] += 0.1
        df.to_parquet(f)
        return broken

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
        self.monkeypatch.setattr(R, "rehearse", lambda *a: 600)

    def same_yard(self, idea, child=None):
        """Đo lại sân tập thì ra đúng số trong hồ sơ (khỏi chạy thật); việc khác do `child` làm."""
        child, yard = child or R.child, registry.load(self.place.root, idea)["yard"]
        self.monkeypatch.setattr(R, "child", lambda tree, mode, *a, **k: (0, json.dumps(yard)) if mode == "yard" else child(tree, mode, *a, **k))

    def note(self, idea, place=None):
        return {"content": registry.content_hash(registry.load((place or self.place).root, idea)), **NOTE}


@pytest.fixture
def w(built, tmp_path, monkeypatch):
    return World(built, tmp_path, monkeypatch)


def silent(w, capfd):
    """Không còn file nào, không chữ nào lọt ra màn hình, không con số nào giống giá trong lời kể."""
    out, err = capfd.readouterr()
    assert (out, err) == ("", "") and set(w.temp.iterdir()) == w.before
    assert not re.search(r"\d[.,]\d|\d{4}", " ".join(w.said))


class TestTheWholeWay:
    def test_a_real_edge_passes_and_the_report_stays_outside_the_repo(self, w, capfd):
        assert w.run("001") == DAT
        silent(w, capfd)
        assert "Ý mẫu" in w.said[0] and "“Duyệt”" in w.said[0] and "09:01 01/02" in w.said[0]      # nói sắp khoá cái gì, khi còn dừng được
        assert sorted(w.tags()) == ["exam-result/001", "exam/001"] and lock.results(w.place) == {"001": DAT}
        page = (w.reports / "001.html").read_text(encoding="utf-8")
        assert "KHÔNG dán vào phiên AI" in page and "Win rate" in page
        assert re.search("KHÔNG</t[dh]>", page) and "không phải chữ của phòng thi" in page      # bảng lẻ vẫn có dòng "Đạt: KHÔNG"
        assert git(w.place.root, "status", "--porcelain") == ""
        w.no_child()
        assert w.run("001") == DAT                                 # gõ lại thì đọc chữ cũ, không chấm lại

    def test_the_answer_comes_at_a_set_time_whatever_happened(self, w, monkeypatch):
        """Ý hỏng ở nến đầu xong trong vài giây, ý thua lỗ mất vài phút: giờ công bố mà khác nhau là lộ lý do trượt."""
        w.no_rehearsal()
        clock = iter([0, 5, 100, 100 + 599, 200, 200 + 1150])
        monkeypatch.setattr(R, "time", SimpleNamespace(monotonic=lambda: next(clock)))
        codes = iter([grader.FAILED, grader.PASSED, grader.FAILED])

        def child(tree, mode, idea, store, report, **kw):
            assert w.tags().count("exam-result/" + idea) == 0
            Path(report).write_text("báo cáo", encoding="utf-8")
            return next(codes), ""
        monkeypatch.setattr(R, "child", child)
        words = [w.run(i) for i in ("001", "002", "003")]
        assert words == [KHONG, DAT, KHONG] and w.waited == [595, 1, 50]
        assert [f.name for f in w.reports.iterdir()] == ["002.html"]

    def test_a_report_that_cannot_be_saved_does_not_lose_the_answer(self, w, monkeypatch):
        """Trên Windows, báo cáo cũ đang mở trong trình duyệt thì không ghi đè được."""
        w.no_rehearsal()

        def child(tree, mode, idea, store, report, **kw):
            Path(report).write_text("báo cáo", encoding="utf-8")
            return grader.PASSED, ""
        monkeypatch.setattr(R, "child", child)
        (w.reports / "001.html").mkdir(parents=True)
        with pytest.raises(R.NotGraded, match="001.html.*gõ lại"):
            w.run("001")
        (w.reports / "001.html").rmdir()
        assert w.run("001") == DAT

    @pytest.mark.parametrize("slowest,minutes", [(3, 10), (290, 10), (301, 15), (800, 30)])
    def test_the_set_time_fits_the_speed_of_this_machine(self, w, monkeypatch, slowest, minutes):
        assert R._frame(slowest) == minutes * 60

    @pytest.mark.parametrize("slowest", [1, 300, 301, 900])
    def test_an_idea_that_hangs_is_cut_before_the_first_set_time(self, slowest):
        """Treo ở nến cuối cùng: trọn một lượt chơi, một phút nạp nến, rồi máy chấm chờ hết mức. Lỡ mốc đầu thì giờ của hai tag nói
        ra lý do trượt."""
        assert slowest + 60 + idea_process.BAR_TICKS * idea_process.TICK < R._frame(slowest)

    @pytest.mark.parametrize("idea", ["002", "003"])               # 003: code của ý ném lỗi kèm giá, chỉ trên nến thật
    def test_a_failure_is_one_word_and_leaves_nothing_behind(self, w, capfd, idea):
        w.no_rehearsal()
        assert w.run(idea) == KHONG
        silent(w, capfd)
        assert list(w.reports.iterdir()) == [] and lock.results(w.place) == {idea: KHONG}


class TestRehearsal:
    """Nến giả, trước khi khoá: hỏng ở đây không tốn lượt."""

    def test_an_answer_that_depends_on_the_order_of_a_set_is_refused(self, w):
        w.same_yard("004")
        with pytest.raises(registry.NotAllowed, match="hai lượt"):
            w.run("004")
        assert w.tags() == []

    def test_yard_numbers_that_this_machine_cannot_repeat_are_refused(self, w):
        """Hồ sơ là file JSON sửa tay được: lần nào thi cũng đo lại bằng đúng code đã đăng ký."""
        x = registry.load(w.place.root, "001")
        for change, why in (({"net_adr": x["yard"]["net_adr"] + 0.5}, "ra khác.*net_adr"), ({"false_alarm": 9.0}, "ra khác.*false_alarm"),
                            ({"trades": 1}, "ra khác.*trades"), ({"bars": "khac"}, "nến sân tập")):
            with pytest.raises(registry.NotAllowed, match=why):
                R.compare_yard({**x["yard"], **change}, x["yard"])
        R.compare_yard({**x["yard"], "net_adr": x["yard"]["net_adr"] + 0.004}, x["yard"])      # sai số làm tròn giữa hai máy
        with pytest.raises(registry.NotAllowed, match="nến sân tập"):
            w.run("002")                                           # số chép tay
        assert w.tags() == []

    def test_ctrl_c_stops_every_process_at_once(self, w, monkeypatch):
        stopped = []

        def child(tree, mode, *args, stop, **kw):
            while not stop():
                time.sleep(0.01)
            stopped.append(mode)
            return None, ""
        monkeypatch.setattr(R, "child", child)
        monkeypatch.setattr(R, "time", SimpleNamespace(monotonic=time.monotonic, sleep=lambda s: (_ for _ in ()).throw(KeyboardInterrupt)))
        with pytest.raises(KeyboardInterrupt):
            w.run("001")
        assert sorted(stopped) == ["rehearse", "rehearse", "yard"] and w.tags() == []

    def test_ctrl_c_between_two_starts_leaves_no_process_running(self, w, monkeypatch):
        """Ba tiến trình được mở lần lượt; Ctrl+C rơi vào giữa thì tiến trình đã mở phải dừng, không chạy nốt nửa giờ."""
        stopped, pool = [], R.ThreadPoolExecutor

        class Interrupted(pool):
            def submit(self, *a, **k):
                if self._work_queue.qsize() or stopped or getattr(self, "one", False):
                    raise KeyboardInterrupt
                self.one = True
                return super().submit(*a, **k)

        def child(tree, mode, *args, stop, **kw):
            end = time.monotonic() + 5
            while not stop() and time.monotonic() < end:
                time.sleep(0.01)
            stopped.append(stop())
            return None, ""
        monkeypatch.setattr(R, "child", child)
        monkeypatch.setattr(R, "ThreadPoolExecutor", Interrupted)
        with pytest.raises(KeyboardInterrupt):
            w.run("001")
        assert stopped == [True] and w.tags() == []

    def test_a_crash_is_shown_in_full_because_the_bars_are_fake(self, w):
        with pytest.raises(registry.NotAllowed, match="ZeroDivisionError"):
            w.run("005")
        assert w.tags() == []

    @pytest.mark.parametrize("code,said,why", [(grader.FAILED, '{"trades": 3, "fingerprint": "x"}', "3 lệnh"), (None, "", "quá lâu")])
    def test_too_few_trades_or_too_slow(self, w, code, said, why):
        w.same_yard("001", lambda *a, **k: (code, said))
        with pytest.raises(registry.NotAllowed, match=why):
            w.run("001")
        assert w.tags() == []


    def test_a_rehearsal_that_never_ends_is_stopped(self, w, monkeypatch):
        monkeypatch.setattr(R, "REHEARSAL_SECONDS", 0.2)
        with pytest.raises(registry.NotAllowed, match="quá lâu"):
            w.run("001")
        assert w.tags() == []


class TestInterrupted:
    def test_bars_that_differ_by_one_tick_are_refused_and_the_same_command_works_after_repair(self, w, capfd, monkeypatch):
        """Lớp thứ hai: dấu đối chiếu còn đúng mà ruột file khác (đĩa hỏng, file bị thay mà giữ nguyên giờ ghi)."""
        broken = w.spoiled()
        w.checked(w.place, broken)
        w.no_rehearsal()
        with pytest.raises(R.NotGraded, match="VN30F1M/2025-06") as e:
            w.run("002", store=broken)
        assert not re.search(r"\d\.\d", str(e.value))
        assert w.tags() == ["exam/002"]
        monkeypatch.setattr(R, "rehearse", lambda *a: pytest.fail("đã khoá thì không diễn tập lại"))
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

    def test_scoring_that_never_ends_is_stopped_and_is_not_a_no(self, w, monkeypatch):
        w.no_rehearsal()
        monkeypatch.setattr(R, "SCORING_SECONDS", 0.2)
        with pytest.raises(R.NotGraded, match="quá .* giờ"):
            w.run("002")
        assert w.tags() == ["exam/002"]

    def test_a_fault_of_the_grader_is_not_a_no(self, w, monkeypatch):
        w.no_rehearsal()
        monkeypatch.setattr(R, "child", lambda *a, **k: (64, "ZeroDivisionError ở backtest/engine.py:12\n"))
        with pytest.raises(R.NotGraded, match=r"backtest/engine\.py:12"):
            w.run("001")
        assert w.tags() == ["exam/001"]


class TestANumberIsUsedOnce:
    """Số đã khoá thuộc về đúng hồ sơ đã khoá: hồ sơ khác mang cùng số không bao giờ được nhận chữ của nó."""

    @pytest.fixture
    def done(self, w):
        lock.publish(w.place, "001", lock.acquire(w.place, "001", git(w.place.root, "rev-parse", "HEAD"), w.note("001")), DAT)
        w.no_child()
        return w

    def test_another_idea_under_a_number_that_passed(self, done, capfd):
        enrol(done.place.root, "001", "strategy.y_002:FirstHour", text={**TEXT, "title": "Ý khác hẳn"})
        done.push()
        with pytest.raises(registry.NotAllowed, match="hồ sơ KHÁC.*“Ý mẫu” .*, đã có chữ.*số chưa dùng") as e:
            done.run("001")
        assert "git checkout" not in str(e.value) and DAT not in str(e.value)
        assert TestCommandLine().go(done, "list") == 0
        row = next(ln for ln in capfd.readouterr().out.splitlines() if ln.startswith("001"))
        assert "KHÁC" in row and DAT not in row

    def test_an_interrupted_exam_whose_record_was_replaced_here_can_be_finished(self, w, monkeypatch):
        """Khoá xong thì mất điện, mở máy đang đứng ở nhánh có bản khác của ý 001 (hoặc pull về một bản mới hơn)."""
        lock.acquire(w.place, "001", git(w.place.root, "rev-parse", "HEAD"), w.note("001"))
        locked = w.note("001")
        enrol(w.place.root, "001", "strategy.y_moi:FirstHour", text={**TEXT, "title": "Bản khác"})
        monkeypatch.setattr(R, "score", lambda *a: KHONG)
        with pytest.raises(registry.NotAllowed, match="hồ sơ KHÁC.*“Ý mẫu” .*, chưa có chữ") as e:
            w.run("001")
        git(w.place.root, *re.search(r"git (checkout \w+ -- \S+\.json)", str(e.value))[1].split())       # làm đúng lời báo
        assert w.note("001") == locked and w.run("001") == KHONG

    def test_a_used_number_can_be_neither_registered_nor_approved_again(self, done, capfd):
        for cmd in (["register", "001", "--strategy", "strategy.y_002:FirstHour", *asked()], ["approve", "001", "--words", "ok"]):
            assert TestCommandLine().go(done, *cmd) == 1
            assert "001 đã khoá" in capfd.readouterr().err

    def test_a_word_replaced_on_github_is_not_read_back(self, done):
        sha = lock._remote(done.place)["exam/001"]
        other = lock._object(done.place, "exam-result/001", sha, "tag", {"id": "001", "lock": sha, "result": KHONG})
        git(done.place.root, "push", "-qf", "origin", f"{other}:refs/tags/exam-result/001")
        with pytest.raises(lock.Tampered, match="exam-result/001 đã bị ghi đè"):
            done.run("001")

    def test_a_locked_idea_whose_file_is_on_another_branch_is_still_listed(self, done, capfd):
        (done.place.root / registry.IDEAS / "001.json").unlink()
        commit(done.place.root)
        assert TestCommandLine().go(done, "list") == 0
        assert re.search(rf"^001  Ý mẫu \(nhánh main\): {DAT}; chưa bắt đầu chạy thử$", capfd.readouterr().out, re.M)

    def test_a_tag_made_by_hand_stops_everything_and_is_named(self, w, capfd):
        git(w.bare, "tag", "exam/006", "main")
        for cmd in (["register", "007", "--strategy", "strategy.y_001:FirstHour", *asked()], ["approve", "001", "--words", "ok"], ["list"]):
            assert TestCommandLine().go(w, *cmd) == 1
            assert "exam/006 không phải do phòng thi tạo" in "".join(capfd.readouterr())

    def test_two_numbers_of_one_rule_scored_at_the_same_time_get_one_word(self, w, monkeypatch):
        """Hai cửa sổ: 001 đã khoá, đang chấm; 006 là chính luật đó đăng ký lại. Lúc 006 bắt đầu thì 001 chưa có chữ."""
        sha = lock.acquire(w.place, "001", git(w.place.root, "rev-parse", "HEAD"), w.note("001"))
        w.no_rehearsal()
        enrol(w.place.root, "006", "strategy.y_001:FirstHour")
        w.push()

        def score(place, tree, *_):
            lock.publish(w.place, "001", sha, KHONG)
            (tree / R.REPORT).write_text("x", encoding="utf-8")
            return DAT
        monkeypatch.setattr(R, "score", score)
        for _ in range(2):
            with pytest.raises(registry.NotAllowed, match="006.*cùng một luật với ý 001"):
                w.run("006")
        assert "exam-result/006" not in w.tags() and not list(w.reports.iterdir())

    def test_another_window_that_finishes_the_same_idea_first_is_no_conflict(self, w, monkeypatch):
        w.no_rehearsal()

        def score(place, *_):
            lock.publish(place, "001", lock._remote(place)["exam/001"], KHONG)
            return KHONG
        monkeypatch.setattr(R, "score", score)
        assert w.run("001") == KHONG

    def test_an_older_python_does_not_finish_the_work(self, w, monkeypatch):
        """Ý dùng hàm mà Python cũ không có thì hỏng vì máy, không phải vì ý. 3.10: dự án không hỗ trợ, nên không trùng bản đang chạy test."""
        lock.acquire(w.place, "001", git(w.place.root, "rev-parse", "HEAD"), {**w.note("001"), "python": "3.10"})
        w.no_child()
        with pytest.raises(R.NotGraded, match=r"3\.10"):
            w.run("001")


class TestNothingIsReadUnlessTheLockIsOnGitHub:
    """Mọi lời từ chối đều xảy ra trước khi tiến trình chấm được chạy."""

    @pytest.fixture(autouse=True)
    def _no_reading(self, w):
        w.no_child()

    def refused(self, w, error=registry.NotAllowed, match=None, idea="001", **kw):
        with pytest.raises(error, match=match):
            w.run(idea, **kw)
        assert w.tags() == []

    def test_the_push_is_rejected(self, w):
        w.no_rehearsal()
        hook = w.bare / "hooks" / "pre-receive"
        hook.parent.mkdir()
        hook.write_text("#!/bin/sh\nexit 1\n", newline="\n")
        hook.chmod(0o755)
        self.refused(w, lock.Unsure, "chưa đẩy được tag")

    def test_another_machine_opened_it(self, w):
        w.no_rehearsal()
        other = w.machine("may2")
        lock.acquire(other, "001", git(other.root, "rev-parse", "HEAD"),
                     w.note("001"))
        with pytest.raises(lock.Refused, match="may2"):
            w.run("001")

    def test_a_deleted_lock_stops_everything(self, w):
        w.no_rehearsal()
        lock.acquire(w.place, "001", git(w.place.root, "rev-parse", "HEAD"),
                     w.note("001"))
        git(w.bare, "update-ref", "-d", "refs/tags/exam/001")
        self.refused(w, lock.Tampered, "xoá", idea="002")

    def test_origin_is_not_the_official_repo(self, w, monkeypatch):
        monkeypatch.setattr(R, "OFFICIAL", "github.com/pichu124/future-trading")
        self.refused(w, match="origin")

    def test_a_second_address_of_origin_is_named(self, w):
        """Địa chỉ đẩy phụ để sao lưu: `git remote -v` cho thấy origin đúng, nên phải nói thừa cái nào. Token trong địa chỉ thì không in."""
        for url in (w.bare, "https://ten:khoa-bi-mat@github.com/ai-do/sao-luu.git"):
            git(w.place.root, "remote", "set-url", "--add", "--push", "origin", url)
        with pytest.raises(registry.NotAllowed, match=r"github\.com/ai-do/sao-luu") as e:
            w.run("001")
        assert "khoa-bi-mat" not in str(e.value) and str(w.bare).lower() not in str(e.value).split("đang có", 1)[1]

    def test_the_commit_is_not_on_github_yet(self, w):
        commit(w.place.root)
        self.refused(w, match="git push -u origin main")

    def test_no_branch_at_all(self, w):
        """Sau `git checkout <commit>` thì `git push` không đẩy được gì: phải nói cách lập nhánh."""
        git(w.place.root, "checkout", "-q", "--detach")
        assert R.preflight(w.place, "001", w.store, TODAY)          # commit này có trên GitHub thì vẫn thi được
        commit(w.place.root)
        self.refused(w, match="không đứng ở nhánh nào.*git switch -c thi-001.*git push -u origin thi-001")

    def test_a_month_is_missing_from_the_store(self, w):
        store = w.tmp / "kho_thieu"
        shutil.copytree(w.store, store)
        (store / "VN30F2M" / "2025-06.parquet").unlink()
        self.refused(w, match="VN30F2M/2025-06", store=store)

    def test_a_store_that_was_never_compared_with_the_manifest(self, w):
        """Kho khác bản kê mà chỉ biết sau khi khoá thì lượt thi bị treo tới lúc sửa xong kho."""
        broken = w.spoiled()
        self.refused(w, match="bars check", store=broken)
        assert TestCommandLine().go(w, "bars", "check", store=broken) == 1
        self.refused(w, match="bars check", store=broken)
        (w.place.state / bars.CHECKED).unlink()
        self.refused(w, match="bars check")
        assert TestCommandLine().go(w, "bars", "check") == 0
        assert R.preflight(w.place, "001", w.store, TODAY)

    def test_code_changed_after_the_approval(self, w):
        edit(w.place.root / "strategy/y_001.py", "min_move: float = 0.02", "min_move: float = 0.03")
        self.refused(w, match="chưa commit")
        commit(w.place.root)
        git(w.place.root, "push", "-q", "origin", "main")
        self.refused(w, match="strategy khác bản đăng ký.*đăng ký và duyệt lại")

    def test_the_file_asks_for_fewer_trades_than_the_rule(self, w):
        f = w.place.root / registry.IDEAS / "001.json"
        x = json.loads(f.read_text(encoding="utf-8")) | {"min_per_day": 0.1}
        x["approval"]["of"] = registry.content_hash(x)
        f.write_text(json.dumps(x), encoding="utf-8")
        w.push()
        self.refused(w, match="số lệnh/phiên tối thiểu")

    def test_the_two_years_are_over(self, w, monkeypatch):
        monkeypatch.setattr(registry, "time_is_up", lambda *a: True)
        self.refused(w, match="hai năm")

    @pytest.mark.parametrize("hours", [-5, 5])
    def test_two_versions_that_do_not_know_each_other_stop_both_machines(self, w, hours):
        """Bản ở nhà duyệt xong mà chưa đẩy được, phiên AI đăng ký và duyệt một bản khác. Đồng hồ hai máy lệch nhau nên giờ trong hồ sơ không
        phân xử được: hai bên cùng dừng, và đăng ký lại ở bên nào thì bên đó thi được."""
        ai = w.machine("may2")
        enrol(ai.root, "001", "strategy.y_moi:FirstHour", text={**TEXT, "title": "Bản hai"}, at=NOW + timedelta(hours=hours))
        w.push(ai, "claude/phien-7")
        w.push()                                                   # hai nhánh rẽ ra: bên nào cũng có commit mà bên kia không có
        self.refused(w, match="^nhánh claude/phien-7 .*“Bản hai” .*, đã duyệt.*đăng ký lại")
        with pytest.raises(registry.NotAllowed, match="^nhánh main .*“Ý mẫu” .*, đã duyệt.*đăng ký lại"):
            R.preflight(ai, "001", w.store, TODAY)
        w.again(w.place)
        w.push()
        assert R.preflight(w.place, "001", w.store, TODAY)[1]["content"] == w.note("001")["content"]
        with pytest.raises(registry.NotAllowed, match="^nhánh main .*mới hơn.*git switch main rồi git pull --rebase"):
            R.preflight(ai, "001", w.store, TODAY)

    @pytest.mark.parametrize("step,why", [(1, "chưa được duyệt"), (0, "chưa đăng ký")])
    def test_the_approval_sits_on_the_branch_of_the_ai_session(self, w, capfd, step, why):
        """Phiên AI không được tự đẩy lên main nên lời duyệt nằm ở nhánh của nó: `git pull` ở đây không lấy được, phải nêu tên nhánh."""
        root = w.place.root
        git(root, "push", "-q", "origin", "HEAD:refs/heads/claude/phien-7")
        git(root, "reset", "-q", "--hard", git(root, "rev-list", "--reverse", "HEAD").split()[step])
        git(root, "push", "-qf", "origin", "HEAD:main")
        self.refused(w, match=f"^nhánh claude/phien-7 .*git switch claude/phien-7 rồi git pull --rebase.*ý 001 {why}")
        assert TestCommandLine().go(w, "approve", "001", "--words", "ok") == 1      # duyệt lần nữa ở đây thì gộp nhánh sẽ thừa một dòng lần thử
        assert "git switch claude/phien-7 rồi git pull --rebase" in capfd.readouterr().err

    def test_the_commands_it_names_work_when_both_sides_have_a_new_commit(self, w):
        """Máy thi còn một commit chưa đẩy (sổ sân tập của ý bị từ chối) thì `git pull` trơn báo "Need to specify how to reconcile divergent
        branches", và gõ lại thì máy vẫn chỉ đúng lệnh đó."""
        w.again(w.place, approve=False)
        w.push()
        ai, root = w.machine("may2"), w.place.root
        git(ai.root, "reset", "-q", "--hard", "origin/main")
        assert TestCommandLine().go(w, "approve", "001", "--words", "Duyệt", place=ai) == 0
        w.push(ai)
        registry.log_yard(root, "002", "strategy.y_002:FirstHour", "abc", {"refused": "ít lệnh"}, TODAY)
        commit(root)
        git(root, "branch", "-q", "--set-upstream-to", "origin/main")
        for _ in range(2):                                         # lời duyệt nằm ở GitHub; lấy về rồi thì commit ở đây phải đẩy
            with pytest.raises(registry.NotAllowed) as e:
                R.preflight(w.place, "001", w.store, TODAY)
            for command in re.findall(r"git [a-z]+(?: (?!rồi )[-\w/]+)*", str(e.value).split(";")[0]):
                git(root, *command.split()[1:])
        assert R.preflight(w.place, "001", w.store, TODAY)

    @pytest.mark.parametrize("hours", [-5, 5])
    def test_the_newer_version_is_the_one_that_knows_the_other_whatever_the_clocks_say(self, w, capfd, hours):
        ai = w.machine("may2")
        w.again(ai, at=NOW + timedelta(hours=hours), title="Bản hai")
        w.push(ai, "claude/phien-7")
        self.refused(w, match="^nhánh claude/phien-7 .*mới hơn.*“Bản hai” .*, đã duyệt.*git switch claude/phien-7 rồi git pull --rebase")
        assert R.preflight(ai, "001", w.store, TODAY)               # sang nhánh đó thì thi được, không bị chỉ ngược về main
        capfd.readouterr()
        assert TestCommandLine().go(w, "approve", "001", "--words", "ok") == 1      # lời duyệt không được rơi vào bản cũ
        assert "“Bản hai”" in capfd.readouterr().err
        w.again(w.place, at=NOW + timedelta(minutes=2))
        w.push()
        assert R.preflight(w.place, "001", w.store, TODAY)

    def test_an_approval_that_came_after_the_registration_is_not_passed_over(self, w):
        """Bản ở đây đăng ký khi bản kia chưa duyệt; người dùng đổi ý, duyệt bản kia sau cùng, lúc bản ở đây chưa đẩy lên."""
        ai = w.machine("may2")
        w.again(ai, title="Bản một", approve=False)
        w.push(ai, "claude/phien-7")
        w.again(w.place, title="Bản hai")
        assert TestCommandLine().go(w, "approve", "001", "--words", "Thôi, duyệt bản một", place=ai) == 0
        w.push(ai, "claude/phien-7")
        w.push()
        self.refused(w, match="^nhánh claude/phien-7 .*“Bản một” .*, đã duyệt, mà bản ở đây chưa biết.*đăng ký lại")
        with pytest.raises(registry.NotAllowed, match="^nhánh main .*“Bản hai” .*, đã duyệt, mà bản ở đây chưa biết.*đăng ký lại"):
            R.preflight(ai, "001", w.store, TODAY)
        w.again(w.place, title="Bản hai")
        w.push()
        assert R.preflight(w.place, "001", w.store, TODAY)

    @pytest.mark.parametrize("hours", [-5, 5])
    def test_an_approved_copy_is_found_among_copies_that_are_not(self, w, hours):
        """Cùng một bản ở ba nhánh, chỉ một nhánh có lời duyệt; đồng hồ của máy ghi lời duyệt lệch."""
        w.again(w.place, approve=False)
        w.push()
        ai = w.machine("may2")
        git(ai.root, "reset", "-q", "--hard", "origin/main")
        w.push(ai, "claude/a")
        w.push(ai, "claude/c")
        assert TestCommandLine().go(w, "approve", "001", "--words", "Duyệt", place=ai, now=NOW + timedelta(hours=hours)) == 0
        w.push(ai, "claude/b")
        self.refused(w, match="^nhánh claude/b trên GitHub có lời duyệt của chính bản này: git switch claude/b rồi git pull --rebase")

    @pytest.mark.parametrize("knows,why", [(True, "mới hơn"), (False, "mà bản ở đây chưa biết")])
    def test_merging_and_keeping_the_old_side_does_not_hide_the_other_version(self, w, knows, why):
        """Gộp nhánh kia vào đây, hồ sơ xung đột, giữ nhầm bên cũ: bản kia vẫn là bản được duyệt sau cùng."""
        ai = w.machine("may2")
        if not knows:
            w.again(w.place, title="Bản ở nhà")                    # chưa đẩy: phiên AI không thấy nó
        w.again(ai, title="Bản hai")
        w.push(ai, "claude/phien-7")
        git(w.place.root, "fetch", "-q", "origin")
        git(w.place.root, "merge", "-q", "-s", "ours", "--no-edit", "origin/claude/phien-7")
        w.push()
        self.refused(w, match=f"^nhánh claude/phien-7 .*{why}")
        w.again(w.place)
        w.push()
        assert R.preflight(w.place, "001", w.store, TODAY)

    def test_an_older_copy_that_shows_up_later_is_not_news(self, w):
        """Lúc đăng ký bản ở đây, bản cũ đã duyệt nằm trên GitHub; sau đó phiên AI mới đẩy một nhánh còn giữ bản cũ ấy từ hồi chưa duyệt."""
        ai = w.machine("may2")
        w.again(w.place, title="Bản hai")
        w.push()
        git(ai.root, "reset", "-q", "--hard", git(ai.root, "rev-list", "--reverse", "HEAD").split()[1])
        assert registry.load(ai.root, "001")["approval"] is None
        w.push(ai, "claude/cu")
        assert R.preflight(w.place, "001", w.store, TODAY)

    def test_a_record_deleted_here_is_not_offered_again(self, w):
        """Máy bảo xoá hồ sơ để một luật chỉ giữ một số; nhánh cũ đã gộp vào đây vẫn còn file đó."""
        git(w.place.root, "push", "-q", "origin", "HEAD:refs/heads/claude/phien-7")
        (w.place.root / registry.IDEAS / "001.json").unlink()
        w.push()
        self.refused(w, match="^ý 001 chưa đăng ký")

    def test_of_several_branches_the_one_that_knows_the_others_is_named(self, w):
        ai = w.machine("may2")
        for minutes, branch in ((9, "a-truoc"), (3, "b-sau")):      # đồng hồ nói ngược
            w.again(ai, at=NOW + timedelta(minutes=minutes), title=branch)
            w.push(ai, branch)
        with pytest.raises(registry.NotAllowed) as e:
            w.run("001")
        assert "git switch b-sau rồi git pull --rebase" in str(e.value) and "a-truoc" not in str(e.value)

    def test_the_version_saved_last_is_named_first_even_when_an_older_branch_has_it_too(self, w):
        """Không có hồ sơ ở đây thì người dùng làm theo lệnh đứng đầu: bản vừa duyệt phải đứng trước bản chỉ mới đăng ký."""
        x = registry.load(w.place.root, "001")
        a = {**x, "approval": None}
        b = {**a, "title": "Bản hai", "registered": (NOW + timedelta(minutes=30)).isoformat()}
        approved = {**a, "approval": {**x["approval"], "at": (NOW + timedelta(hours=1)).isoformat()}}
        assert [branch for branch, _ in R.latest({"cu": a, "khac": b, "vua-duyet": approved})] == ["vua-duyet", "khac"]

    def test_a_version_that_is_not_committed_yet_is_called_that(self, w):
        """Đăng ký lại và duyệt đúng như máy bảo mà quên commit: không được chỉ sang nhánh có bản cũ."""
        ai = w.machine("may2")
        w.again(ai)
        w.push(ai, "claude/phien-7")
        w.again(w.place, save=False)
        self.refused(w, match="^chưa commit: research/exam/ideas/001.json")

    def test_a_version_on_a_branch_merged_before_registering_is_known_too(self, w):
        """Nhánh cũ đã nằm trong nhánh đăng ký, rồi nhánh đó được gộp squash vào main: main không chứa commit nào của nhánh cũ."""
        ai = w.machine("may2")
        for title, branch in (("Bản hai", "cu"), ("Bản ba", "claude/phien-7")):
            w.again(ai, title=title)
            w.push(ai, branch)
        git(w.place.root, "fetch", "-q", "origin")
        git(w.place.root, "merge", "-q", "--squash", "origin/claude/phien-7")
        w.push()
        assert R.preflight(w.place, "001", w.store, TODAY) and registry.load(w.place.root, "001")["title"] == "Bản ba"

    @pytest.mark.parametrize("text", ["<<<<<<< HEAD\n{}\n=======\n", "[]", '{"approval": {"date": "2027-02-01"}}',
                                      '{"approval": null, "registered": "hôm qua"}', '{"approval": null, "registered": 5}',
                                      '{"approval": null, "registered": "2027-02-01T09:00:00", "id": "001", "title": "a"}'])
    def test_a_broken_record_on_another_branch_is_named(self, w, text):
        other = w.machine("may2")
        (other.root / registry.IDEAS / "001.json").write_text(text, encoding="utf-8")
        w.push(other, "nhanh-hong")
        self.refused(w, match="001.json ở nhánh nhanh-hong .*xoá")

    def test_a_record_repaired_but_not_committed(self, w):
        f = w.place.root / registry.IDEAS / "001.json"
        good = f.read_text(encoding="utf-8")
        f.write_text("<<<<<<< HEAD\n", encoding="utf-8")
        w.push()
        f.write_text(good, encoding="utf-8")                           # đã sửa nhưng chưa commit
        self.refused(w, match="^chưa commit: research/exam/ideas/001.json$")

    def test_a_branch_that_only_lags_behind_is_no_reason_to_stop(self, w):
        """Kể cả khi nó giữ một bản mà bản ở đây không ghi là đã thấy: đăng ký hai lần liền, sau đó bản đầu mới được đẩy lên nhánh khác."""
        w.again(w.place, title="Bản bỏ", approve=False)
        git(w.place.root, "branch", "nhanh-cu")
        w.again(w.place)
        w.push()
        git(w.place.root, "push", "-q", "origin", "nhanh-cu")
        assert R.preflight(w.place, "001", w.store, TODAY)[1]["content"] == w.note("001")["content"]

    def test_a_branch_that_gave_the_number_away_is_no_reason_to_stop(self, w):
        """Hai phiên AI cùng lấy số 001 rồi phiên kia nhường: sang nhánh đó chỉ gặp "chưa đăng ký", về đây lại bị bảo sang đó."""
        other = w.machine("may2")
        (other.root / registry.IDEAS / "001.json").unlink()
        w.push(other, "nhanh-nhuong")
        assert R.preflight(w.place, "001", w.store, TODAY)

    def test_a_branch_name_that_is_now_a_folder(self, w):
        """Nhánh claude/viec đã xoá trên GitHub, nay có claude/viec/phan-2: máy này còn nhớ tên cũ thì `git fetch` hỏng mãi."""
        git(w.bare, "update-ref", "refs/heads/claude/viec", "main")
        git(w.place.root, "fetch", "-q", "origin")
        git(w.bare, "update-ref", "-d", "refs/heads/claude/viec")
        git(w.bare, "update-ref", "refs/heads/claude/viec/phan-2", "main")
        assert R.preflight(w.place, "001", w.store, TODAY)

    def test_a_branch_deleted_on_github_does_not_count(self, w):
        other = w.machine("may2")
        enrol(other.root, "001", "strategy.y_002:FirstHour")
        w.push(other, "nhanh-khac")
        git(w.place.root, "fetch", "-q", "origin")
        git(w.bare, "update-ref", "-d", "refs/heads/nhanh-khac")
        assert R.preflight(w.place, "001", w.store, TODAY)

    def test_too_few_sessions_in_the_manifest(self, w, monkeypatch):
        """Xoá vài tháng xấu khỏi kho rồi lập lại bản kê thì hai bên vẫn khớp nhau."""
        monkeypatch.setattr(R, "RULES", RULES)
        self.refused(w, match="1255 phiên")

    def test_the_same_rule_was_examined_under_another_number(self, w):
        w.no_rehearsal()
        lock.publish(w.place, "001", lock.acquire(w.place, "001", git(w.place.root, "rev-parse", "HEAD"), w.note("001")), KHONG)
        (w.place.root / "strategy/y_006.py").write_text(IDEA.replace("0.4 * adr", "0.8 * adr"), encoding="utf-8", newline="\n")
        commit(w.place.root)
        enrol(w.place.root, "006", "strategy.y_006:FirstHour")
        w.push()
        with pytest.raises(registry.NotAllowed, match="cùng một luật với ý 001"):
            w.run("006")
        assert "exam/006" not in w.tags()

    def test_a_locked_idea_whose_rule_got_its_word_under_another_number_is_not_graded(self, w):
        """Máy hỏng sau khi khoá 001, ý được đăng ký lại bằng số 006 và thi xong. Gõ lại `run 001` thì cùng một luật được chấm hai lần."""
        head = git(w.place.root, "rev-parse", "HEAD")
        lock.acquire(w.place, "001", head, w.note("001"))
        w.no_rehearsal()
        enrol(w.place.root, "006", "strategy.y_001:FirstHour")
        w.push()
        lock.publish(w.place, "006", lock.acquire(w.place, "006", git(w.place.root, "rev-parse", "HEAD"), w.note("006")), KHONG)
        with pytest.raises(registry.NotAllowed, match="001.*cùng một luật với ý 006"):
            w.run("001")
        assert "exam-result/001" not in w.tags()

    def test_two_waiting_ideas_that_share_a_rule_file_are_stopped_before_the_first_lock(self, w):
        """Ý 006 mượn một hàm ở file chính của ý 001: ý nào có chữ trước thì ý kia bị coi là đã thi."""
        (w.place.root / "strategy/y_006.py").write_text(
            NEW.replace("from strategy.indicators", "from strategy.y_001 import FirstHour as Cu\nfrom strategy.indicators"), encoding="utf-8")
        commit(w.place.root)
        for i, name in (("001", "y_001"), ("006", "y_006")):
            enrol(w.place.root, i, f"strategy.{name}:FirstHour")
        w.push()
        self.refused(w, match="ý 006.*chép")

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
    def go(self, w, *args, store=None, place=None, now=NOW):
        return cli.main(["--store", str(store or w.store), "--reports", str(w.reports), *args], place=place or w.place, now=now)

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

    def test_an_old_windows_code_page_cannot_break_the_last_line(self):
        """Đầu ra bị chuyển vào file trên Windows dùng bảng mã cũ, không có chữ "Đ" hay "Ạ"."""
        done = subprocess.run([sys.executable, "-m", "backtest.exam", "--help"], cwd=REPO, capture_output=True,
                              env={**os.environ, "PYTHONIOENCODING": "cp1252"})
        assert done.returncode == 0, done.stderr.decode("utf-8", "replace")[-400:]

    def test_a_refusal_is_one_line_without_a_traceback(self, w, capfd):
        assert self.go(w, "run", "009") == 1
        out, err = capfd.readouterr()
        assert out == "" and "009 chưa đăng ký" in err and "Traceback" not in err

    @pytest.mark.parametrize("args", [["register", "006", "--strategy", "strategy.y_moi:FirstHour", *asked()], ["approve", "001", "--words", "ok"],
                                      ["run", "001"], ["list"], ["bars", "check"]], ids=lambda a: a[0])
    def test_a_half_finished_merge_or_rebase_is_named_with_the_way_out(self, w, capfd, args):
        """Kho đang rebase dở thì `git push` báo không ở nhánh nào, `git pull --rebase` cũng vậy: không lời nào khác dẫn ra được."""
        root = w.place.root
        git(root, "switch", "-qc", "khac", "HEAD~1")
        edit(root / "research/log.md", "# Nhật ký", "# Nhật ký khác")
        commit(root)
        git(root, "switch", "-q", "main")
        edit(root / "research/log.md", "# Nhật ký", "# Nhật ký mới")
        commit(root)
        for what, *how in (("rebase",), ("rebase", "--apply"), ("merge",), ("cherry-pick",)):
            git(root, what, *how, "khac", ok=False)              # có khai tên: thiếu tên thì git không chịu bắt đầu, nên không có gì dở
            assert self.go(w, *args) == 1
            err = capfd.readouterr().err
            assert f"đang {what} dở" in err and f"git {what} --continue" in err and f"git {what} --abort" in err
            git(root, what, "--abort")

    def test_a_broken_config_file_is_named(self, w, capfd):
        """Hướng dẫn bảo người dùng điền tay hai ô trong settings.yaml, và lịch nghỉ phải bổ sung mỗi năm: gõ sai một dấu thì mọi lệnh hỏng."""
        settings, holidays = w.place.root / "config/settings.yaml", w.place.root / "config/holidays.yaml"
        good = settings.read_bytes()
        for spoil in ("stop_fill:0.25", "<<<<<<< HEAD", "stop_fill: 0.25: 1"):
            edit(settings, "stop_fill: 0.25", spoil)
            line = next(i for i, ln in enumerate(settings.read_text(encoding="utf-8").splitlines(), 1) if spoil in ln)
            assert self.go(w, "list") == 1
            err = capfd.readouterr().err
            assert int(re.search(r"settings\.yaml: gõ sai ở dòng (\d+)(–\d+)?, ", err)[1]) == line and "Traceback" not in err
            settings.write_bytes(good)
        settings.write_bytes(good.decode("utf-8").encode("utf-16"))      # PowerShell 5.1 ghi file bằng `>`
        assert self.go(w, "list") == 1 and re.search(r"settings\.yaml.*UTF-8", capfd.readouterr().err)
        settings.write_bytes(good)
        w.monkeypatch.setattr("core.settings.DEFAULT_HOLIDAYS_PATH", holidays)
        for text, why in (("2027-01-01: Tết\n2027-02-08 Tết\n", "gõ sai ở dòng"), ('"08/02/2027": Tết\n', "'08/02/2027' không phải một ngày viết kiểu 2027-02-08")):
            holidays.write_text(text, encoding="utf-8")
            for args in (["bars", "check"], ["run", "001"], ["register", "006", "--strategy", "strategy.y_moi:FirstHour", *asked()]):
                assert self.go(w, *args) == 1
                assert re.search(f"holidays\\.yaml.*{why}", capfd.readouterr().err)

    def test_a_manifest_broken_by_a_merge_is_named(self, w, capfd):
        f = w.place.root / registry.MANIFEST
        for text in ("<<<<<<< HEAD\n{}\n", "[]", '{"months": {}}'):
            f.write_text(text, encoding="utf-8")
            commit(w.place.root)
            for args in (["bars", "check"], ["bars", "manifest"], ["run", "001"], ["register", "006", "--strategy", "strategy.y_moi:FirstHour", *asked()]):
                assert self.go(w, *args) == 1
                err = capfd.readouterr().err
                assert "bars_manifest.json bị hỏng" in err and "bản lành gần nhất" in err

    def test_list_says_which_locked_ideas_the_quota_here_leaves_out(self, w, capfd):
        """Ý thi xong ở nhánh khác: quỹ đếm trong log.md của nhánh này thiếu mất nó."""
        lock.acquire(w.place, "001", git(w.place.root, "rev-parse", "HEAD"), w.note("001"))
        assert self.go(w, "list") == 0
        assert re.search("^001  .*: đã khoá, chưa có kết quả$", out := capfd.readouterr().out, re.M) and "chưa kể" not in out
        git(w.place.root, "reset", "-q", "--hard", git(w.place.root, "rev-list", "--reverse", "HEAD").split()[0])
        assert self.go(w, "list") == 0
        assert re.search(r"0/24 lượt.*chưa kể ý 001", capfd.readouterr().out)

    def test_list_shows_the_state_of_every_idea_and_the_quota(self, w, capfd):
        w.no_rehearsal()
        w.run("002")
        assert self.go(w, "list") == 0
        out = capfd.readouterr().out
        assert re.search(r"002.*KHÔNG", out) and re.search(r"001.*đã duyệt", out) and "5/24" in out

    def test_a_store_with_too_few_sessions_gets_no_manifest(self, w, monkeypatch, capfd):
        monkeypatch.setattr(cli, "RULES", RULES)
        assert self.go(w, "bars", "manifest") == 1
        err = capfd.readouterr().err
        assert "1255 phiên" in err and re.search(r"thiếu phiên: 2019-10 \(\d+\)", err) and "xoá" in err

    @pytest.mark.parametrize("what", ["manifest", "check"])
    def test_a_half_downloaded_second_series_is_named_with_the_way_out(self, w, capfd, what):
        """Chạy lại script tải thì file có sẵn bị bỏ qua ⇒ lời báo phải nói xoá file nào."""
        broken = w.tmp / "kho_hong"
        shutil.copytree(w.store, broken)
        f = broken / "VN30F2M" / "2025-06.parquet"
        df = pd.read_parquet(f)
        df[df["ts"].dt.day > 20].to_parquet(f)
        if what == "check":
            write_manifest(w.place.root, broken)
        before = (w.place.root / registry.MANIFEST).read_bytes()
        assert self.go(w, "bars", what, store=broken) == 1
        err = capfd.readouterr().err
        assert "VN30F2M/2025-06" in err and "xoá" in err and "import_entrade_1m.py" in err
        assert (w.place.root / registry.MANIFEST).read_bytes() == before

    def test_manifest_and_check_say_counts_only(self, w, capfd):
        (w.place.root / registry.MANIFEST).unlink()
        assert self.go(w, "bars", "check") == 1 and "python -m backtest.exam bars manifest" in capfd.readouterr().err
        assert self.go(w, "bars", "manifest") == 0
        assert self.go(w, "bars", "check") == 0
        out, err = capfd.readouterr()
        assert err == "" and "phiên có nến" in out and "đo được chênh giá" in out and "khớp bản kê" in out
        assert not re.search(r"\d+\.\d", out) and git(w.place.root, "status", "--porcelain") == ""

    def test_a_second_manifest_never_replaces_the_first_in_silence(self, w, capfd):
        """Lập lại bản kê từ một kho khác thì `bars check` luôn khớp với chính kho đó, và ý sau chấm trên nến khác ý trước."""
        before = (w.place.root / registry.MANIFEST).read_bytes()
        assert self.go(w, "bars", "manifest") == 0                  # cùng nến thì lập lại bao nhiêu lần cũng vậy
        assert self.go(w, "bars", "manifest", store=w.spoiled()) == 1
        err = capfd.readouterr().err
        assert "VN30F1M/2025-06" in err and "bars check" in err and (w.place.root / registry.MANIFEST).read_bytes() == before

    @pytest.mark.parametrize("spoil,why", [(lambda root: (root / "strategy/y_001.py").write_text("x = 1\n", encoding="utf-8"), "chưa commit"),
                                           (lambda root: ((root / registry.MANIFEST).unlink(), commit(root)),
                                            r"chưa có bản kê nến .*người dùng lập.*bars manifest.*docs/phong_thi\.md, bước 4.*AI không tự làm"),
                                           (lambda root: unsettle(root, "fill_cost: measured"), "exam.fill_cost"),
                                           (lambda root: unsettle(root, "stop_fill: 0.25"), "exam.stop_fill"),
                                           (lambda root: unsettle(root, "stop_fill: 0.25", "0,25"), "exam.stop_fill .*dấu chấm.*'0,25'"),
                                           (lambda root: unsettle(root, "fill_cost: measured", "đã đo"), "exam.fill_cost .*measured")])
    def test_what_cannot_be_registered_is_refused_before_the_slow_yard_run(self, w, monkeypatch, capfd, spoil, why):
        monkeypatch.setattr(R, "measure", lambda *a, **k: pytest.fail("đã chạy sân tập"))
        spoil(w.place.root)
        assert self.go(w, "register", "007", "--strategy", "strategy.y_moi:FirstHour", *asked()) == 1
        err = capfd.readouterr().err
        assert re.search(why, err) and "Traceback" not in err

    def test_an_examined_rule_is_refused_before_the_slow_yard_run(self, w, monkeypatch, capfd):
        monkeypatch.setattr(R, "measure", lambda *a, **k: pytest.fail("đã chạy sân tập"))
        lock.publish(w.place, "001", lock.acquire(w.place, "001", git(w.place.root, "rev-parse", "HEAD"), w.note("001")), KHONG)
        assert self.go(w, "register", "006", "--strategy", "strategy.y_001:FirstHour", *asked()) == 1
        assert "cùng một luật với ý 001" in capfd.readouterr().err

    def test_a_rule_already_waiting_under_another_number_is_refused_before_the_slow_yard_run(self, w, monkeypatch, capfd):
        monkeypatch.setattr(R, "measure", lambda *a, **k: pytest.fail("đã chạy sân tập"))
        assert self.go(w, "register", "006", "--strategy", "strategy.y_001:FirstHour", *asked()) == 1
        err = capfd.readouterr().err
        assert "giữ số 001 thì đăng ký lại bằng số 001" in err and "xoá research/exam/ideas/001.json" in err

    @pytest.mark.parametrize("cmd", ["register", "approve"])
    def test_after_two_years_nothing_more_is_registered_or_approved(self, w, monkeypatch, capfd, cmd):
        monkeypatch.setattr(R, "measure", lambda *a, **k: pytest.fail("đã chạy sân tập"))
        monkeypatch.setattr(registry, "time_is_up", lambda *a: True)
        rest = ["--strategy", "strategy.y_moi:FirstHour", *asked()] if cmd == "register" else ["--words", "ok"]
        assert self.go(w, cmd, "001", *rest) == 1
        assert "hai năm" in capfd.readouterr().err
        assert self.go(w, "list") == 0 and "Dừng: đã quá hai năm" in capfd.readouterr().out

    def test_a_new_number_is_not_measured_once_the_quota_is_gone(self, w, monkeypatch, capfd):
        log = w.place.root / registry.LOG
        log.write_text(log.read_text(encoding="utf-8") + "".join(f"| 2027-01-{i + 1:02d} | lần thử khác |\n" for i in range(19)), encoding="utf-8")
        commit(w.place.root)
        monkeypatch.setattr(R, "measure", lambda *a, **k: pytest.fail("đã chạy sân tập"))
        assert self.go(w, "register", "006", "--strategy", "strategy.y_moi:FirstHour", *asked()) == 1
        assert "hết quỹ" in capfd.readouterr().err
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(YARD))                      # số đã có dòng thì đăng ký lại không tốn thêm
        assert self.go(w, "register", "001", "--strategy", "strategy.y_moi:FirstHour", *asked()) == 0

    def test_a_broken_record_is_named_before_the_slow_yard_run(self, w, monkeypatch, capfd):
        """Gộp nhánh dở dang để lại dấu xung đột trong hồ sơ của một ý khác."""
        monkeypatch.setattr(R, "measure", lambda *a, **k: pytest.fail("đã chạy sân tập"))
        (w.place.root / registry.IDEAS / "002.json").write_text("<<<<<<< HEAD\n{}\n", encoding="utf-8")
        commit(w.place.root)
        assert self.go(w, "register", "006", "--strategy", "strategy.y_moi:FirstHour", *asked()) == 1
        assert "002.json" in capfd.readouterr().err
        assert self.go(w, "list") == 1
        text = capfd.readouterr().out
        assert "002.json" in text and re.search("001.*đã duyệt", text)                     # các ý lành vẫn hiện ra

    def test_a_strategy_file_of_another_idea_that_does_not_parse(self, w, monkeypatch, capfd):
        """AI commit bản sửa dở của ý 002 rồi đăng ký ý 006: không phải lỗi của ý 006, mà ý 002 thì tự nó bị chặn."""
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(YARD))
        (w.place.root / "strategy/y_002.py").write_text("class FirstHour\n", encoding="utf-8")
        commit(w.place.root)
        assert self.go(w, "register", "006", "--strategy", "strategy.y_moi:FirstHour", *asked()) == 0
        assert self.go(w, "run", "002") == 1
        assert re.search(r"y_002\.py .*không phải Python hợp lệ", capfd.readouterr().err)

    @pytest.fixture
    def register(self, w, monkeypatch):
        def go(yard, idea="006"):
            monkeypatch.setattr(R, "measure", lambda *a, **k: dict(yard))
            return self.go(w, "register", idea, "--strategy", "strategy.y_moi:FirstHour", *asked())
        return go

    def yard_log(self, w):
        return [json.loads(ln) for ln in (w.place.root / registry.YARD_LOG).read_text(encoding="utf-8").splitlines()]

    def test_register_and_approve(self, w, register, capfd):
        assert register(YARD) == 0
        assert registry.load(w.place.root, "006")["yard"] == YARD
        out = capfd.readouterr().out
        assert "0.8" in out and "entries" not in out                # số ở sân tập thì được in
        commit(w.place.root)
        assert self.go(w, "approve", "006", "--words", "Duyệt ý 006") == 0
        assert registry.load(w.place.root, "006")["approval"]["words"] == "Duyệt ý 006"
        assert re.search(r"ý 006 “Ý mẫu” \(strategy\.y_moi:FirstHour, đăng ký 09:00 01/02\)", capfd.readouterr().out)      # duyệt nhầm bản thì thấy ngay
        row, = self.yard_log(w)
        assert (row["idea"], row["net_adr"], row["title"], row["kind"]) == ("006", 3.2, TEXT["title"], TEXT["kind"])
        assert row["rule"] == registry.rule(w.place.root, "strategy.y_moi:FirstHour")            # để lần thử sau dưới tên khác vẫn được cộng vào
        assert row["code"] == hashlib.sha256((w.place.root / "strategy/y_moi.py").read_bytes()).hexdigest()       # để đo lại y nguyên thì không tính thêm

    def test_two_ideas_can_be_approved_in_one_sitting(self, w, register, capfd):
        """Người dùng duyệt một lượt hai ý, mà hồ sơ và lời duyệt vừa ghi còn chưa commit."""
        root = w.place.root
        (root / "strategy/y_khac.py").write_text(IDEA.replace("bar.close", "bar.open"), encoding="utf-8", newline="\n")
        commit(root)
        assert register(YARD) == 0
        commit(root)
        assert self.go(w, "register", "008", "--strategy", "strategy.y_khac:FirstHour", *asked()) == 0
        for idea in ("006", "008"):
            assert self.go(w, "approve", idea, "--words", "Duyệt cả hai") == 0, capfd.readouterr().err
        assert registry.trials_used(root) == len(registry._logged(root)) - RULES.old_trials and registry.doubled(root) == []
        assert all(registry.load(root, i)["approval"] for i in ("006", "008"))

    def test_an_idea_that_came_in_with_a_merge_is_compared_at_the_approval(self, w, register, capfd):
        """Lúc đăng ký thì ý kia còn ở nhánh khác. Hai ý chung một file luật mà cùng được duyệt là một ý sẽ mất lượt oan."""
        root = w.place.root
        (root / "strategy/y_vay.py").write_text(IDEA.replace("bar.close", "bar.open").replace(
            "from strategy.indicators", "from strategy.y_moi import FirstHour as Cu\nfrom strategy.indicators", 1), encoding="utf-8", newline="\n")
        commit(root)
        assert register(YARD) == 0
        commit(root)
        enrol(root, "007", "strategy.y_vay:FirstHour")
        capfd.readouterr()
        assert self.go(w, "approve", "006", "--words", "Duyệt") == 1
        assert re.search("ý 007 .*chung một file luật", capfd.readouterr().err) and not registry.load(root, "006")["approval"]

    def test_registering_again_is_the_newest_version_too(self, w, register, capfd):
        """Bản cũ đã duyệt ở máy có đồng hồ chạy nhanh: đăng ký bản mới ở đây rồi thì `run` ở máy kia phải biết bản đó đã cũ. Còn người đăng ký
        ở đây phải biết số này đang có chủ, vì đó có thể là một ý khác hẳn."""
        assert register(YARD) == 0 and "trên GitHub đang là" not in capfd.readouterr().out
        fast = w.machine("may2")
        w.again(fast, at=NOW + timedelta(days=5), idea="006", spec="strategy.y_moi:FirstHour", title="Ý của máy hai")
        w.push(fast, "nhanh-cu")
        commit(w.place.root)
        capfd.readouterr()
        assert register(YARD) == 0
        said = capfd.readouterr().out                                                  # dùng lại đúng số là cách không mất thêm lượt (docs/phong_thi.md, bước 5)
        assert re.search(r"số 006 trên GitHub đang là “Ý của máy hai” .*, đã duyệt.*nhanh-cu.*sẽ thay nó\. Muốn giữ cả hai thì .*Ctrl\+C .*số chưa dùng", said)
        w.push()
        with pytest.raises(registry.NotAllowed, match="git switch main"):
            R.preflight(fast, "006", w.store, TODAY)

    def test_a_broken_record_that_is_repaired_here_does_not_stop_a_new_registration(self, w, register):
        f = w.place.root / registry.IDEAS / "006.json"
        f.write_text("<<<<<<< HEAD\n", encoding="utf-8")
        w.push()
        f.unlink()
        commit(w.place.root)
        assert register(YARD) == 0

    def test_every_measurement_is_written_down_even_when_the_idea_is_refused(self, w, register, monkeypatch, capfd):
        measure = R.measure
        assert register({**YARD, "net_adr": -1.0}) == 1
        out, err = capfd.readouterr()
        assert "sân tập phải dương" in err and re.search(r"yard_log\.jsonl.*commit", out)      # chưa commit thì `git switch` bị chặn
        monkeypatch.setattr(R, "child", lambda *a, **k: (1, "ý nhìn trước\n"))
        monkeypatch.setattr(R, "measure", measure)
        assert self.go(w, "register", "006", "--strategy", "strategy.y_moi:FirstHour", *asked()) == 1
        assert registry.load(w.place.root, "006") is None
        one, two = self.yard_log(w)
        assert one["net_adr"] == -1.0 and "ý nhìn trước" in two["refused"]
        monkeypatch.undo()

    def test_the_person_who_approves_sees_how_often_it_was_measured(self, w, register, capfd):
        """Đo rồi sửa rồi đo lại cho tới khi đẹp thì con số cuối nói ít đi: người duyệt phải biết là lần thứ mấy."""
        registry.log_yard(w.place.root, "001", "strategy.y_001:FirstHour", "ab", {"net_adr": 9.0, "kind": "khác"}, TODAY)       # ý khác
        for i, net in enumerate((-1.0, 0.0, 3.2, 3.2)):
            if i < 3:
                edit(w.place.root / "strategy/y_moi.py", f"min_move: float = 0.0{i + 2}", f"min_move: float = 0.0{i + 3}")
                commit(w.place.root)
            register({**YARD, "net_adr": net})                      # lượt cuối: đo lại y nguyên thì không phải một lần thử nữa
        x, out = registry.load(w.place.root, "006"), capfd.readouterr().out
        assert x["measured"] == 3 and x["tried"] == {"times": 4, "rules": 2, "kinds": 2}
        assert "Phải nói với người duyệt: ý này đã được đo 3 lần ở sân tập, trong tổng số 4 lần đo của 2 luật, 2 kiểu" in out

    def test_a_first_measurement_is_told_too(self, w, register, capfd):
        """Ý sửa một chút trên đường sang strategy/ thì trông như mới đo lần đầu: tổng số lần thử vẫn phải nói ra."""
        for i in range(7):
            registry.log_yard(w.place.root, "", f"research/exam/yard/2027-01/y{i}.py", "ab", {"rule": str(i), "kind": "đà"}, TODAY)
        assert register(YARD) == 0
        assert "Phải nói với người duyệt: ý này đã được đo 1 lần ở sân tập, trong tổng số 8 lần đo của 8 luật, 2 kiểu" in capfd.readouterr().out

    def test_what_the_ai_measured_on_a_branch_of_its_own_is_counted(self, w, register, capfd):
        """AI đo trên nhánh của nó rồi chỉ chuyển file ý sang: sổ nằm lại ở nhánh đó, mà người duyệt vẫn phải nghe đủ số lần."""
        ai, rule = w.machine("may2"), registry.rule(w.place.root, "strategy.y_moi:FirstHour")
        for i in range(3):
            registry.log_yard(ai.root, "", "research/exam/yard/2027-01/y.py", "ab", {"rule": rule, "kind": "đà", "code": str(i), "bars": "ab"}, TODAY)
        w.push(ai, "ai/thang-1")
        assert register(YARD) == 0
        assert "ý này đã được đo 4 lần ở sân tập, trong tổng số 4 lần đo của 1 luật" in capfd.readouterr().out
        assert len(self.yard_log(w)) == 4 and registry.load(w.place.root, "006")["measured"] == 4

    def test_the_person_who_approves_is_told_when_the_way_in_and_out_is_not_the_common_one(self, w, register, monkeypatch, capfd):
        """Bạn chỉ duyệt khuôn chung một lần: ý tự viết cách vào, ra thì phải đọc cả phần đó."""
        assert register(YARD) == 0
        assert registry.load(w.place.root, "006")["off_template"] == ["lớp FirstHour không kế thừa Template (strategy/template.py)"]
        assert re.search("Phải nói với người duyệt: ý này không theo khuôn .*không kế thừa Template", capfd.readouterr().out)
        (w.place.root / "strategy/y_khuon.py").write_text(TEMPLATE_IDEA, encoding="utf-8", newline="\n")
        commit(w.place.root)
        assert self.go(w, "register", "007", "--strategy", "strategy.y_khuon:FirstHour", *asked()) == 0
        assert registry.load(w.place.root, "007")["off_template"] == [] and "không theo khuôn" not in capfd.readouterr().out

    def test_the_person_who_approves_is_told_about_a_lookalike(self, w, register, capfd):
        lock.acquire(w.place, "002", git(w.place.root, "rev-parse", "HEAD"), w.note("002"))
        edit(w.place.root / "config/settings.yaml", "  max_consecutive_losses: 2", "  max_consecutive_losses: 3")
        commit(w.place.root)
        assert register(YARD) == 0
        out, x = capfd.readouterr().out, registry.load(w.place.root, "006")
        told = [ln for ln in out.splitlines() if ln.startswith("Phải nói với người duyệt")]
        assert x["alike"]["002"] == 1.0 and any(re.search(r"100 ?%.*ý 002", ln) for ln in told)
        assert x["ruler"] == ["config/settings.yaml: risk.max_consecutive_losses 2 → 3"] and any("max_consecutive_losses 2 → 3" in ln for ln in told)

    def test_the_two_questions_have_no_default_answer(self, w, monkeypatch, capfd):
        monkeypatch.setattr(R, "measure", lambda *a, **k: pytest.fail("đã chạy sân tập"))
        with pytest.raises(SystemExit):
            self.go(w, "register", "006", "--strategy", "strategy.y_moi:FirstHour", *asked()[:-2])
