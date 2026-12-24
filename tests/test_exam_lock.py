"""Khoá mở một lần của phòng thi, thử trên kho git CỤC BỘ (không đụng GitHub)."""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from backtest.exam import lock as L

REPO = Path(__file__).resolve().parent.parent
NOTE = {"content": "c1", "frame": 600}


def _git(repo, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@x")
    r = subprocess.run(["git", "-C", str(repo), *map(str, args)], capture_output=True, encoding="utf-8", env=env)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


@pytest.fixture(scope="module")
def template(tmp_path_factory):
    """Dựng một lần, mỗi test chép một bản: Windows mở mỗi lệnh git mất gần 0,1 giây."""
    tmp = tmp_path_factory.mktemp("mau")
    bare, seed = tmp / "origin.git", tmp / "seed"
    _git(tmp, "init", "-q", "--template=", "--bare", "-b", "main", bare)
    _git(tmp, "init", "-q", "--template=", "-b", "main", seed)
    (seed / "a.txt").write_text("a\n", newline="\n")
    _git(seed, "add", ".")
    _git(seed, "commit", "-qm", "đăng ký")
    _git(seed, "push", "-q", bare, "main")
    _git(tmp, "clone", "-q", "--template=", bare, tmp / "clone")
    return tmp


class Origin:
    """Kho bare đóng vai GitHub; `machine(tên)` = một máy có bản clone và thư mục state riêng."""

    def __init__(self, template, tmp):
        self.tmp, self.bare = tmp, tmp / "origin.git"
        shutil.copytree(template, tmp, dirs_exist_ok=True)
        self.commit = (self.bare / "refs" / "heads" / "main").read_text().strip()

    def machine(self, name, **kw):
        d = self.tmp / name
        if not d.exists():
            shutil.copytree(self.tmp / "clone", d)
            _git(d, "remote", "set-url", "origin", self.bare)
        return L.Place(root=d, state=self.tmp / f"state_{name}", host=name, wait=lambda s: None, **kw)

    def ref(self, name):
        return _git(self.bare, "for-each-ref", "--format=%(objectname)", f"refs/tags/{name}") or None

    def delete(self, name):
        _git(self.bare, "update-ref", "-d", f"refs/tags/{name}")

    def hook(self, body):
        """Kho phía GitHub chạy `body` trước khi nhận một lần đẩy."""
        h = self.bare / "hooks" / "pre-receive"
        h.parent.mkdir(exist_ok=True)
        h.write_text("#!/bin/sh\n" + body, newline="\n")
        h.chmod(0o755)
        return h


@pytest.fixture
def origin(template, tmp_path):
    return Origin(template, tmp_path)


class TestCall:
    """Chạy một tiến trình con: thu đủ đầu ra, không treo, giết được cả cháu."""

    def test_output_and_exit_code(self):
        rc, out, err = L.call([sys.executable, "-c", "import sys; print(sys.stdin.read()); print('e', file=sys.stderr); sys.exit(7)"],
                              dict(os.environ), data=b"xin chao")
        assert (rc, out.strip(), err.strip()) == (7, b"xin chao", b"e")

    def test_time_limit(self):
        assert L.call([sys.executable, "-c", "import time; time.sleep(60)"], dict(os.environ), timeout=0.5)[0] is None

    def test_told_to_stop(self):
        """Ctrl+C hay một lượt diễn tập hỏng thì lượt kia dừng ngay, không chạy nốt mấy phút."""
        t0 = time.monotonic()
        assert L.call([sys.executable, "-c", "import time; time.sleep(60)"], dict(os.environ), stop=lambda: True)[0] is None
        assert time.monotonic() - t0 < 10

    def test_a_git_call_that_ran_out_of_time_says_so(self, origin):
        """Để trống thì lời báo cụt "git show lỗi: ". Chữ git đã kịp in ra trước khi bị ngắt thì không kể (máy Windows của CI)."""
        rc, _, err = L.git(origin.machine("may1").root, "show", timeout=0)
        assert (rc, err) == (None, "hết giờ chờ")


class TestOnlyOneMachine:
    def test_the_second_machine_is_refused(self, origin):
        a, b = origin.machine("may1"), origin.machine("may2")
        sha = L.acquire(a, "001", origin.commit, NOTE)
        assert origin.ref("exam/001") == sha
        with pytest.raises(L.Refused, match="nơi khác.*--take-over"):
            L.acquire(b, "001", origin.commit, NOTE)
        assert origin.ref("exam/001") == sha

    def test_eight_machines_pushing_at_the_same_moment(self, origin, monkeypatch):
        """Rào chắn đặt sau khi mọi máy đã đọc "chưa ai giữ" ⇒ tất cả cùng đẩy; đúng một máy thắng."""
        gate, real = threading.Barrier(8, timeout=60), L._push
        monkeypatch.setattr(L, "_push", lambda *a: (gate.wait(), real(*a))[1])
        got = [None] * 8

        def go(i):
            try:
                got[i] = L.acquire(origin.machine(f"m{i}"), "001", origin.commit, NOTE)
            except L.Refused as exc:
                got[i] = exc
        places = [threading.Thread(target=go, args=(i,)) for i in range(8)]
        for i in range(8):
            origin.machine(f"m{i}")
        [t.start() for t in places]
        [t.join() for t in places]
        winners = [x for x in got if isinstance(x, str)]
        assert winners == [origin.ref("exam/001")]
        assert sum(isinstance(x, L.Refused) for x in got) == 7

    def test_a_claim_file_copied_to_another_machine_is_refused(self, origin):
        a, b = origin.machine("may1"), origin.machine("may2")
        L.acquire(a, "001", origin.commit, NOTE)
        b.state.mkdir()
        (b.state / "001.json").write_bytes((a.state / "001.json").read_bytes())
        with pytest.raises(L.Refused, match="may1.*--take-over"):
            L.acquire(b, "001", origin.commit, NOTE)

    def test_a_folder_copied_from_a_dead_machine_can_be_taken_over(self, origin):
        """Máy cũ hỏng, người dùng chép cả thư mục bot (có state/) sang máy mới, hoặc Windows đổi tên máy: không được kẹt mãi."""
        a, b = origin.machine("may1"), origin.machine("may2")
        sha = L.acquire(a, "001", origin.commit, NOTE)
        shutil.copytree(a.state, b.state)
        assert L.acquire(b, "001", origin.commit, NOTE, take_over=True) == sha
        assert L.acquire(b, "001", origin.commit, NOTE) == sha          # từ đây máy 2 chạy tiếp như bình thường

    def test_a_copied_claim_that_never_reached_github_is_no_claim(self, origin):
        """Máy cũ chưa đẩy được khoá thì chưa có gì để nhận tiếp: máy mới tự khoá bằng tên mình."""
        hook = origin.hook("exit 1\n")
        a, b = origin.machine("may1"), origin.machine("may2")
        with pytest.raises(L.Unsure):
            L.acquire(a, "001", origin.commit, NOTE)
        hook.unlink()
        shutil.copytree(a.state, b.state)
        assert L.acquire(b, "001", origin.commit, NOTE) == origin.ref("exam/001")
        assert L.locked(b)["001"]["host"] == "may2"

    def test_a_machine_that_lost_its_claim_can_take_over_only_when_asked(self, origin):
        a, b = origin.machine("may1"), origin.machine("may2")
        sha = L.acquire(a, "001", origin.commit, NOTE)
        with pytest.raises(L.Refused, match="nội dung"):
            L.acquire(b, "001", origin.commit, {**NOTE, "content": "khác"}, take_over=True)
        assert L.acquire(b, "001", origin.commit, NOTE, take_over=True) == sha
        assert L.acquire(b, "001", origin.commit, NOTE) == sha          # từ đây máy 2 chạy tiếp như bình thường


class TestNothingIsOpenWithoutTheLock:
    def test_unreachable_server(self, origin):
        a = origin.machine("may1", remote=str(origin.tmp / "không-có.git"))
        with pytest.raises(L.Unsure):
            L.acquire(a, "001", origin.commit, NOTE)

    def test_server_refuses_the_push_then_works_again(self, origin):
        hook = origin.hook("echo khong >&2\nexit 1\n")
        a = origin.machine("may1")
        with pytest.raises(L.Unsure):
            L.acquire(a, "001", origin.commit, NOTE)
        assert origin.ref("exam/001") is None
        hook.unlink()
        assert L.acquire(a, "001", origin.commit, NOTE) == origin.ref("exam/001")

    def test_a_push_reported_as_failed_but_received_is_still_ours(self, origin, monkeypatch):
        """Mất mạng sau khi GitHub đã nhận: git báo lỗi, tag vẫn có trên máy chủ và là của mình."""
        real = L._push
        monkeypatch.setattr(L, "_push", lambda *a: (real(*a), "RPC failed")[1])
        a = origin.machine("may1")
        assert L.acquire(a, "001", origin.commit, NOTE) == origin.ref("exam/001")

    def test_a_push_reported_as_done_but_not_ours_is_refused(self, origin, monkeypatch):
        b = origin.machine("may2")
        real = L._push
        seen = []

        def other_first(place, ref, sha):
            if not seen:
                seen.append(1)
                L.acquire(b, "001", origin.commit, NOTE)
            real(place, ref, sha)
            return ""
        monkeypatch.setattr(L, "_push", other_first)
        with pytest.raises(L.Refused, match="nơi khác"):
            L.acquire(origin.machine("may1"), "001", origin.commit, NOTE)

    def test_a_forbidden_push_is_not_repeated(self, origin, monkeypatch):
        n = []
        monkeypatch.setattr(L, "_push", lambda *a: n.append(1) or "error: RPC failed; HTTP 403 curl 22 The requested URL returned error: 403")
        with pytest.raises(L.Unsure, match="403"):
            L.acquire(origin.machine("may1"), "001", origin.commit, NOTE)
        assert len(n) == 1

    def test_a_network_failure_is_never_read_as_a_deleted_lock(self, origin):
        """`ls-remote` lỗi (mã 128, không in gì) khác hẳn "chưa có khoá nào" (mã 0, không in gì)."""
        a = origin.machine("may1")
        sha = L.acquire(a, "001", origin.commit, NOTE)
        lost = origin.machine("may1", remote=str(origin.tmp / "không-có.git"))
        for call in (lambda: L.audit(lost), lambda: L.acquire(lost, "001", origin.commit, NOTE), lambda: L.publish(lost, "001", sha, "ĐẠT")):
            with pytest.raises(L.Unsure):
                call()

    @pytest.mark.parametrize("bad", ["025", "000", "1", "001 ", "../x", "001/x", "٠٠١", ""])
    def test_only_the_24_registered_numbers_can_be_locked(self, origin, bad):
        with pytest.raises(L.Refused, match="001"):
            L.acquire(origin.machine("may1"), bad, origin.commit, NOTE)


class TestResume:
    @pytest.mark.parametrize("point", ["_save", "_push", "_remote"])
    def test_killed_anywhere_then_run_again_on_the_same_machine(self, origin, point):
        """Tiến trình tự kết liễu ngay SAU khi ghi file nhận chỗ / đẩy / đọc lại lần cuối; chạy lại ra đúng khoá cũ."""
        a = origin.machine("may1")
        code = (f"import os, sys; sys.path.insert(0, {str(REPO)!r})\n"
                "from pathlib import Path\nfrom backtest.exam import lock as L\n"
                f"real, n = L.{point}, []\n"
                f"def die(*a, **k):\n    r = real(*a, **k); n.append(1)\n"
                f"    if len(n) == {2 if point == '_remote' else 1}: os._exit(9)\n    return r\n"
                f"L.{point} = die\n"
                f"L.acquire(L.Place(root=Path({str(a.root)!r}), state=Path({str(a.state)!r}), host='may1'), '001', "
                f"{origin.commit!r}, {NOTE!r})\n")
        assert subprocess.run([sys.executable, "-B", "-c", code]).returncode == 9
        claimed = json.loads((a.state / "001.json").read_text(encoding="utf-8"))["sha"]
        assert (origin.ref("exam/001") is None) == (point == "_save")
        assert L.acquire(a, "001", origin.commit, NOTE) == claimed == origin.ref("exam/001")

    def test_a_claim_file_is_whole_or_absent(self, origin, monkeypatch):
        """Mất điện giữa lúc ghi file nhận chỗ thì không được để lại file rỗng: file hỏng nghĩa là "không biết", và ý kẹt ở đó."""
        a = origin.machine("may1")
        monkeypatch.setattr(L.os, "fsync", lambda fd: (_ for _ in ()).throw(KeyboardInterrupt))
        with pytest.raises(KeyboardInterrupt):
            L.acquire(a, "001", origin.commit, NOTE)
        assert not list(a.state.glob("0??.json")) and origin.ref("exam/001") is None
        monkeypatch.undo()
        assert L.acquire(a, "001", origin.commit, NOTE) == origin.ref("exam/001")
        assert [f.name for f in a.state.iterdir()] == ["001.json"]      # không để lại file tạm

    def test_a_rerun_learns_which_commit_was_locked(self, origin):
        """Sau khi khoá, nhánh có thể đã đi tiếp ⇒ chạy lại phải lấy commit và nội dung ĐÃ KHOÁ, không lấy HEAD."""
        a, b = origin.machine("may1"), origin.machine("may2")
        assert L.opened(a, "001") is None
        L.acquire(a, "001", origin.commit, NOTE)
        want = {"commit": origin.commit, "note": NOTE}
        assert L.opened(a, "001") == L.opened(b, "001") == want
        origin.delete("exam/001")
        assert L.opened(a, "001") == want                                # máy đã nhận chỗ thì nhớ, để `acquire` báo khoá bị xoá

    def test_two_processes_on_one_machine_do_not_burn_the_idea(self, origin, monkeypatch):
        """Tiến trình kia nhận chỗ, đẩy xong rồi chết đúng lúc ta sắp ghi file nhận chỗ ⇒ ta bị từ chối, chạy lại thì nhận đúng khoá."""
        a, real, n = origin.machine("may1"), L._save, []

        def save(*args, **kw):
            n.append(1)
            if len(n) == 1:                                          # tiến trình kia chen vào ngay trước lần ghi đầu tiên của ta
                with pytest.raises(KeyboardInterrupt):
                    L.acquire(a, "001", origin.commit, NOTE)
            elif len(n) == 3:                                        # … nó chết sau khi đẩy, trước khi ghi "held"
                raise KeyboardInterrupt
            real(*args, **kw)
        monkeypatch.setattr(L, "_save", save)
        with pytest.raises(L.Refused, match="tiến trình khác"):
            L.acquire(a, "001", origin.commit, NOTE)
        monkeypatch.undo()
        assert L.acquire(a, "001", origin.commit, NOTE) == origin.ref("exam/001")

    def test_a_claim_that_never_reached_github_does_not_freeze_the_idea(self, origin):
        """Lần đầu hỏng đăng nhập ⇒ chưa có khoá nào: ý vẫn được sửa, duyệt lại rồi thi bản mới."""
        hook = origin.hook("exit 1\n")
        a, new = origin.machine("may1"), {"content": "c2"}
        with pytest.raises(L.Unsure):
            L.acquire(a, "001", origin.commit, NOTE)
        hook.unlink()
        assert L.opened(a, "001") is None
        assert L.acquire(a, "001", origin.commit, new) == origin.ref("exam/001")
        assert L.opened(a, "001")["note"] == new

    def test_a_claim_that_never_reached_github_does_not_block_a_take_over(self, origin):
        """Máy 1 đẩy hỏng rồi máy 2 khoá bản mới: máy 1 phải thấy khoá trên GitHub, không thấy mẩu giấy cũ của mình."""
        hook = origin.hook("exit 1\n")
        a, b, new = origin.machine("may1"), origin.machine("may2"), {"content": "c2"}
        with pytest.raises(L.Unsure):
            L.acquire(a, "001", origin.commit, NOTE)
        hook.unlink()
        sha = L.acquire(b, "001", origin.commit, new)
        assert L.opened(a, "001") == {"commit": origin.commit, "note": new}
        with pytest.raises(L.Refused, match="nơi khác"):
            L.acquire(a, "001", origin.commit, new)
        assert L.acquire(a, "001", origin.commit, new, take_over=True) == sha

    def test_a_claim_whose_tag_git_has_swept_away_is_made_again(self, origin):
        """Đẩy hỏng rồi để đó vài tuần: git dọn object không ai trỏ tới, và tag cũ không bao giờ đẩy được nữa."""
        hook = origin.hook("exit 1\n")
        a = origin.machine("may1")
        with pytest.raises(L.Unsure):
            L.acquire(a, "001", origin.commit, NOTE)
        hook.unlink()
        _git(a.root, "prune", "--expire=now")
        assert L.acquire(a, "001", origin.commit, NOTE) == origin.ref("exam/001")

    def test_a_claim_file_held_for_a_moment_by_a_virus_scanner(self, origin, monkeypatch):
        """Windows: file vừa ghi bị quét thì đổi tên hỏng một lần. Lúc này đã diễn tập xong 15 phút, đừng bỏ đi."""
        name, n = "rename" if os.name == "nt" else "link", []
        real = getattr(os, name)

        def busy(*args):
            n.append(1)
            if len(n) == 1:
                raise PermissionError(13, "file đang được dùng")
            return real(*args)
        monkeypatch.setattr(os, name, busy)
        a = origin.machine("may1")
        assert L.acquire(a, "001", origin.commit, NOTE) == origin.ref("exam/001") and len(n) == 2

    def test_a_wrong_commit_does_not_burn_the_idea(self, origin):
        a = origin.machine("may1")
        with pytest.raises(L.Unsure):
            L.acquire(a, "001", "1" * 40, NOTE)
        assert L.acquire(a, "001", origin.commit, NOTE) == origin.ref("exam/001")

    def test_changed_content_after_the_lock_is_refused(self, origin):
        a = origin.machine("may1")
        L.acquire(a, "001", origin.commit, NOTE)
        with pytest.raises(L.Refused, match="nội dung"):
            L.acquire(a, "001", origin.commit, {**NOTE, "content": "c2"})
        _git(a.root, "commit", "-qm", "code khác", "--allow-empty")
        with pytest.raises(L.Refused, match="nội dung"):
            L.acquire(a, "001", _git(a.root, "rev-parse", "HEAD"), NOTE)

    def test_a_broken_claim_file_is_not_taken_as_absent(self, origin):
        a = origin.machine("may1")
        L.acquire(a, "001", origin.commit, NOTE)
        (a.state / "001.json").write_bytes(b"\0" * 40)
        with pytest.raises(L.Unsure, match="001.json"):
            L.acquire(a, "001", origin.commit, NOTE)


class TestResult:
    def test_one_word_is_published_and_read_back_by_any_machine(self, origin):
        a, b = origin.machine("may1"), origin.machine("may2")
        sha = L.acquire(a, "001", origin.commit, NOTE)
        assert L.results(b).get("001") is None
        L.publish(a, "001", sha, "KHÔNG")
        assert L.results(a).get("001") == L.results(b).get("001") == "KHÔNG"

    def test_publishing_the_same_word_again_is_fine_another_word_is_not(self, origin):
        a = origin.machine("may1")
        sha = L.acquire(a, "001", origin.commit, NOTE)
        L.publish(a, "001", sha, "KHÔNG")
        L.publish(a, "001", sha, "KHÔNG")
        with pytest.raises(L.Tampered, match="khác lần trước"):
            L.publish(a, "001", sha, "ĐẠT")

    @pytest.mark.parametrize("word", ["ĐẠT p=0.0004", "", "PASS", None])
    def test_only_the_two_words_can_be_published(self, origin, word):
        """Kho công khai: một con số lọt vào đây là lộ vĩnh viễn."""
        a = origin.machine("may1")
        sha = L.acquire(a, "001", origin.commit, NOTE)
        with pytest.raises(ValueError):
            L.publish(a, "001", sha, word)
        assert origin.ref("exam-result/001") is None

    def test_nothing_is_published_when_the_lock_disappeared_meanwhile(self, origin):
        a = origin.machine("may1")
        sha = L.acquire(a, "001", origin.commit, NOTE)
        origin.delete("exam/001")
        with pytest.raises(L.Tampered):
            L.publish(a, "001", sha, "ĐẠT")
        assert origin.ref("exam-result/001") is None

    def test_result_tag_holds_the_word_and_nothing_else_about_the_score(self, origin):
        a = origin.machine("may1")
        L.publish(a, "001", L.acquire(a, "001", origin.commit, NOTE), "KHÔNG")
        text = _git(origin.bare, "cat-file", "-p", origin.ref("exam-result/001"))
        assert set(json.loads(text.splitlines()[-1])) == {"id", "lock", "result"}


class TestTampering:
    def _three(self, origin):
        a = origin.machine("may1")
        shas = [L.acquire(a, f"00{i}", origin.commit, {"content": f"c{i}"}) for i in (1, 2, 3)]
        return a, shas

    def test_untouched_history_is_clean(self, origin):
        a, _ = self._three(origin)
        assert L.audit(a) == [] and L.audit(origin.machine("may2")) == []

    def test_a_deleted_lock_is_noticed_from_any_machine(self, origin):
        a, _ = self._three(origin)
        origin.delete("exam/001")
        b = origin.machine("may2")
        assert any("001" in x and "xoá" in x for x in L.audit(b))
        with pytest.raises(L.Tampered, match="001"):                     # xoá rồi mở lại: bị chặn
            L.acquire(b, "001", origin.commit, NOTE)
        with pytest.raises(L.Tampered, match="001"):                     # chính máy đã mở cũng không tự đẩy lại
            L.acquire(a, "001", origin.commit, NOTE)

    def test_an_overwritten_lock_is_noticed(self, origin):
        _, shas = self._three(origin)
        _git(origin.bare, "update-ref", "refs/tags/exam/001", shas[1])
        assert any("001" in x and "ghi đè" in x for x in L.audit(origin.machine("may2")))

    def test_deleting_the_newest_lock_is_noticed_by_its_own_machine_or_by_its_result(self, origin):
        a, shas = self._three(origin)
        origin.delete("exam/003")
        assert any("003" in x for x in L.audit(a))
        assert L.audit(origin.machine("may2")) == []                     # giới hạn đã biết: chưa có kết quả thì máy khác không thấy
        a2 = origin.machine("may1")
        _git(origin.bare, "update-ref", "refs/tags/exam/003", shas[2])
        L.publish(a2, "003", shas[2], "KHÔNG")
        origin.delete("exam/003")
        assert any("003" in x for x in L.audit(origin.machine("may2")))

    @pytest.mark.parametrize("how", ["ghi đè", "xoá"])
    def test_a_changed_or_deleted_result_is_noticed(self, origin, how):
        """Đổi KHÔNG thành ĐẠT: khoá sau đã chép lại kết quả trước nên máy nào cũng thấy; chưa có khoá sau thì máy đã chấm thấy."""
        a = origin.machine("may1")
        lock = L.acquire(a, "001", origin.commit, NOTE)
        L.publish(a, "001", lock, "KHÔNG")
        real = origin.ref("exam-result/001")

        def spoil():
            if how == "xoá":
                return origin.delete("exam-result/001")
            fake = L._object(a, "exam-result/001", lock, "tag", {"id": "001", "lock": lock, "result": "ĐẠT"})
            _git(a.root, "push", "-q", "--force", "origin", f"{fake}:refs/tags/exam-result/001")
        spoil()
        assert any("exam-result/001" in x and how in x for x in L.audit(a))
        _git(origin.bare, "update-ref", "refs/tags/exam-result/001", real)
        L.acquire(a, "002", origin.commit, {"content": "c2"})
        spoil()
        assert any("exam-result/001" in x and how in x for x in L.audit(origin.machine("may2")))

    def test_a_look_alike_tag_is_not_a_lock(self, origin):
        """Mẫu của `ls-remote` khớp cả đuôi tên: refs/heads/x/refs/tags/exam/001 không phải khoá 001."""
        _git(origin.bare, "update-ref", "refs/heads/x/refs/tags/exam/001", origin.commit)
        a = origin.machine("may1")
        assert L.locked(a) == {} and L.acquire(a, "001", origin.commit, NOTE) == origin.ref("exam/001")

    @pytest.mark.parametrize("how", [(), ("-a", "-m", "tự gõ")], ids=["trỏ thẳng vào commit", "có chú thích"])
    def test_a_tag_not_made_by_the_exam_room_is_noticed(self, origin, how):
        _git(origin.bare, "tag", *how, "exam/007", origin.commit)
        assert L.audit(origin.machine("may1")) == ["exam/007 không phải do phòng thi tạo"]

    def test_a_tag_that_git_could_not_read_is_not_called_a_fake(self, origin, monkeypatch):
        """Máy ngủ hay hết giờ đúng lúc git đọc một tag: chưa biết gì, chứ không phải có người làm giả."""
        a, real = origin.machine("may1"), L.git
        L.publish(a, "001", L.acquire(a, "001", origin.commit, NOTE), "KHÔNG")
        monkeypatch.setattr(L, "git", lambda root, *args, **kw: (None, b"", "") if args[:2] == ("cat-file", "tag") else real(root, *args, **kw))
        with pytest.raises(L.Unsure):
            L.audit(a)


class TestOddMachines:
    def test_signing_hooks_and_git_variables_do_not_matter(self, origin, monkeypatch, tmp_path):
        cfg = tmp_path / "gitconfig"
        cfg.write_text("[push]\n\tgpgSign = true\n\tfollowTags = true\n[tag]\n\tgpgSign = true\n[gpg]\n\tprogram = false\n"
                       "[core]\n\tautocrlf = true\n[user]\n\tname =\n")
        a = origin.machine("may1")
        hook = a.root / ".git" / "hooks" / "pre-push"
        hook.parent.mkdir()
        hook.write_text("#!/bin/sh\nexit 1\n", newline="\n")
        hook.chmod(0o755)
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg))
        monkeypatch.setenv("GIT_DIR", str(tmp_path / "seed" / ".git"))
        sha = L.acquire(a, "001", origin.commit, NOTE)
        monkeypatch.undo()
        assert origin.ref("exam/001") == sha
        assert _git(a.root, "tag", "-l") == ""                           # không để lại tag cục bộ

    def test_the_history_of_a_file_is_told_the_same_on_every_machine(self, origin):
        """Cấu hình git giấu được commit đầu tiên và đổi được bảng mã; còn lời commit thì ai viết gì vào cũng được, kể cả byte không phải chữ."""
        a = origin.machine("may1")
        _git(a.root, "config", "log.showRoot", "false")
        _git(a.root, "config", "i18n.logOutputEncoding", "UTF-16LE")
        (a.root / "a.txt").write_text("b\n", newline="\n")
        _git(a.root, "commit", "-qam", "Sổ ý 001:\u2028thêm\x85nữa")
        _git(a.root, "rm", "-q", "a.txt")
        _, sha, _ = L.git(a.root, "-c", "user.name=t", "-c", "user.email=t@x", "-c", "i18n.commitEncoding=VNI", "commit-tree", _git(a.root, "write-tree"),
                          "-p", "HEAD", data=b"\xff xoa")
        _git(a.root, "reset", "-q", "--hard", sha.decode().strip())
        got = L.history(a, ["HEAD"], "a.txt")
        assert [(said, file) for _, _, said, file, _ in got] == [("đăng ký", "a.txt"), ("Sổ ý 001:\u2028thêm\x85nữa", "a.txt"), ("\ufffd xoa", "a.txt")]
        assert [L.blobs(a, [x[4]])[0] for x in got[:2]] == [b"a\n", b"b\n"] and not got[2][4].strip("0")
        assert [x[0] for x in got] == _git(a.root, "rev-list", "--reverse", "HEAD").split()

    @pytest.mark.parametrize("wrote, committed, at", [
        ("2027-04-27T11:02:00+07:00", "2027-04-27T09:00:00+00:00", "2027-04-27T11:02:00+07:00"),      # rebase lúc 16 giờ, máy để giờ UTC
        ("2027-04-27T16:00:00+07:00", "2027-04-27T04:02:00+00:00", "2027-04-27T04:02:00+00:00"),      # đồng hồ hai máy lệch nhau
    ])
    def test_a_commit_is_as_old_as_the_older_of_its_two_times(self, origin, wrote, committed, at):
        a = origin.machine("may1")
        who = [f"t <t@x> {int((t := datetime.fromisoformat(x)).timestamp())} {t:%z}" for x in (wrote, committed)]
        raw = f"tree {_git(a.root, 'rev-parse', 'HEAD^{tree}')}\nauthor {who[0]}\ncommitter {who[1]}\n\nlưu nến\n"
        _, sha, _ = L.git(a.root, "hash-object", "-t", "commit", "-w", "--stdin", data=raw.encode())
        [got] = L.history(a, [sha.decode().strip()], "a.txt")
        assert datetime.fromisoformat(got[1]) == datetime.fromisoformat(at) and got[2] == "lưu nến"

    def test_two_ideas_locked_in_the_same_second_differ(self, origin):
        a, b = origin.machine("may1"), origin.machine("may2")
        x = L.acquire(a, "001", origin.commit, NOTE)
        origin.delete("exam/001")
        y = L.acquire(replace(b, state=origin.tmp / "mới"), "001", origin.commit, NOTE)
        assert x != y

    def test_git_never_opens_a_password_box(self, origin, monkeypatch):
        monkeypatch.setenv("GIT_ASKPASS", "hop-hoi-mat-khau")            # VS Code và Git GUI đặt sẵn biến này
        rc, out, _ = L.git(origin.machine("may1").root, "-c",
                           "alias.xem=!echo \"[$GIT_ASKPASS][$GIT_TERMINAL_PROMPT][$GCM_INTERACTIVE]\"", "xem")
        assert (rc, out.decode().strip()) == (0, "[][0][never]")

    @pytest.mark.skipif(os.name == "nt", reason="dùng ps")
    def test_a_timed_out_push_leaves_no_process_behind(self, origin):
        origin.hook("sleep 4\n")
        a = origin.machine("may1")
        assert L.git(a.root, "push", "-q", "origin", f"{origin.commit}:refs/heads/x", timeout=1.0)[0] is None
        left = [x for x in subprocess.run(["ps", "-eo", "stat,args"], capture_output=True, text=True).stdout.splitlines()
                if str(origin.bare) in x and not x.startswith("Z")]
        assert left == []
