"""Chạy thử trên phiên mới: phát lại phiên thật sau giờ, sổ chỉ ghi thêm trên nhánh lưu nến, ba lần nhìn. Kho git cục bộ, nến giả; không đụng GitHub."""
import hashlib
import json
import re
import shlex
import shutil
import tempfile
from collections import Counter
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from backtest.exam import __main__ as cli
from backtest.exam import child as grader
from backtest.exam import fake, forward, ledger, lock, registry, room
from backtest.exam import run as R
from backtest.exam.rules import DAT, KHONG, RULES, window_pvalue
from core import contracts
from core.calendar import TradingCalendar
from core.models import Bar
from core.settings import load_settings
from live.strategy_file import StrategyFile
from tests.exam_idea import FirstHour
from tests.exam_tools import IDEA, REPO, edit, local, small_tree
from tests.test_exam_run import LOG, TEXT, YARD, asked, commit, enrol, git, with_archive
from tests.test_strategy_switch import World as Bot

# 30/04 là ngày nghỉ duy nhất trong các tuần của test; chín ngày cuối năm chỉ để lịch 2027 trông như đã khai đủ
OFF = [date(2027, 4, 30), *(date(2027, 12, d) for d in (1, 2, 3, 6, 7, 8, 9, 10, 13))]
CAL = TradingCalendar.from_dates(OFF)
LOOKS = (3, 5, 8)
# thứ Sáu cuối tuần đã lưu nến, thứ Bảy chạy lệnh
FRI = [date(2027, 4, 23) + timedelta(weeks=i) for i in range(5)]
SAT = [d + timedelta(days=1) for d in FRI]
ARCHIVE_GUIDE = (REPO / "docs/ssi_archive.md").read_text(encoding="utf-8")


def days(first, last):
    return [d for d in (first + timedelta(days=i) for i in range((last - first).days + 1)) if CAL.is_trading_day(d)]


BEFORE = [str(d) for d in days(date(2027, 4, 5), FRI[0])]                      # 15 phiên nạp trước; đổi hợp đồng ở 14 → 15/04
WEEK = [[str(d) for d in days(SAT[i], FRI[i + 1])] for i in range(4)]            # tuần đầu bốn phiên (30/04 nghỉ), các tuần sau năm phiên
OLD, NEXT = "VN30F2704", "VN30F2705"
_SIDE, _FIRST_LINE = "        side = 1 if move > 0 else -1\n", "        day, now = "
IDEAS = {
    "001": IDEA,                                                               # theo giờ đầu, nến giả có đà ⇒ lãi mọi phiên
    "002": IDEA.replace(_SIDE, "        side = -1 if move > 0 else 1\n"),      # ngược lại ⇒ lỗ mọi phiên
    "003": IDEA.replace(_FIRST_LINE, "        if ctx.history and bar.close > 2 * ctx.history[-1].close:\n"          # báo lỗi khi giá nhảy vọt
                                     "            raise ValueError(f'giá {bar.close}')\n" + _FIRST_LINE),
}
NEW = IDEA.replace(_SIDE, _SIDE + "        side = side * 1\n")


def calendar_file(*more, but=()):
    """config/holidays.yaml với các ngày `OFF`, thêm `more`, bớt `but`."""
    return "".join(f'"{d}": nghỉ\n' for d in sorted({*map(str, OFF), *more} - {*but}))


def write_days(folder, first, last, seed=18):
    """Nến giả xếp đúng như nhánh lưu nến SSI: mỗi hợp đồng một thư mục, mỗi ngày một file."""
    with tempfile.TemporaryDirectory() as tmp:
        fake.write_store(Path(tmp), days(first, last), seed=seed, trend=3.0)
        for series in ("VN30F1M", "VN30F2M"):
            for f in (Path(tmp) / series).glob("*.parquet"):
                df = pd.read_parquet(f)
                df = df.assign(start=df["ts"].dt.tz_localize(None), interval_s=60, volume_reliable=False, source="ssi")
                for day, rows in df.groupby(df["start"].dt.date):
                    symbol = contracts.listed_contracts(day, CAL)[series]
                    out = folder / symbol / f"{day}.parquet"
                    out.parent.mkdir(parents=True, exist_ok=True)
                    rows.assign(symbol=symbol)[["symbol", "start", "open", "high", "low", "close", "volume", "interval_s", "volume_reliable",
                                                "source"]].reset_index(drop=True).to_parquet(out)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """Kho code thật chép ra, ba ý đã đăng ký và duyệt, đã đẩy lên một "GitHub" cục bộ; nến giả mỗi ngày một file ở `nen`."""
    tmp = tmp_path_factory.mktemp("chay_thu")
    root = small_tree(tmp / "may")
    edit(root / "backtest/exam/rules.py", "(120, 240, 480)", str(LOOKS))
    (root / "config/holidays.yaml").write_text(calendar_file(), encoding="utf-8", newline="\n")
    for i, text in {**IDEAS, "moi": NEW}.items():
        (root / f"strategy/y_{i}.py").write_text(text, encoding="utf-8", newline="\n")
    registry.write_json_atomic({"last_day": str(RULES.last_day), "months": {}, "sha256": "x"}, root / registry.MANIFEST)
    (root / "research/log.md").write_text(LOG, encoding="utf-8", newline="\n")
    git(tmp, "init", "-q", "--template=", "-b", "main", root)
    commit(root)
    for i in IDEAS:
        enrol(root, i, f"strategy.y_{i}:FirstHour")
    git(root, "gc", "-q")
    git(tmp, "init", "-q", "--template=", "--bare", "-b", "main", tmp / "github.git")
    git(root, "push", "-q", tmp / "github.git", "main")
    with_archive(root, tmp / "github.git")
    write_days(tmp / "nen", date(2027, 3, 22), FRI[4])
    return tmp


class World:
    """Một "GitHub" cục bộ, một kho code (`root`), một bản chép của nhánh lưu nến (`saved`)."""

    def __init__(self, built, tmp, monkeypatch, ps=None):
        self.tmp, self.bare, self.root, self.days = tmp, tmp / "github.git", tmp / "may", tmp / "nen"
        for name in ("github.git", "may", "nen"):
            shutil.copytree(built / name, tmp / name)
        git(self.root, "remote", "add", "origin", self.bare)
        self.saved = tmp / "kho_ssi"
        git(tmp, "init", "-q", "--template=", "-b", "nen", self.saved)
        git(self.saved, "remote", "add", "origin", self.bare)
        self.place = lock.Place(self.root, tmp / "state", host="may", wait=lambda s: None)
        self.reports, self.trees, self.given, self.monkeypatch = tmp / "bao_cao", [], [], monkeypatch
        if ps:
            monkeypatch.setattr(R, "child", self.quick(ps))

    def quick(self, ps, looks=LOOKS, fault=None):
        """Thay tiến trình chấm cho nhanh: đủ 10 phiên trước đó thì mỗi phiên một lệnh, hash là của đúng những nến được đưa vào. `fault`: gặp nến
        của phiên này thì code của ý hỏng."""
        def child(tree, mode, job, out, **kw):
            assert mode == "forward"
            job, by = json.loads(Path(job).read_text(encoding="utf-8")), {}
            idea = job["idea"]
            assert lock.valid_id(idea)
            assert job["bars"] == sorted(job["bars"], key=lambda row: (row[1], row[0]))
            for row in job["bars"]:
                by.setdefault(row[1][:10], []).append(row)
            self.given.append(by)
            self.trees.append({f: (Path(tree) / f).read_text(encoding="utf-8") for f in ("config/holidays.yaml", f"strategy/y_{idea}.py")
                               if (Path(tree) / f).is_file()})
            got = [{"day": d, "ready": i >= 10, "trades": 1, "hash": hashlib.sha256(repr(by[d]).encode()).hexdigest()[:16]}
                   for i, d in enumerate(sorted(by)) if job["start"] <= d < (fault or "9")]
            played = [x for x in got if x["ready"]]
            seen = [{"after": n, "day": played[n - 1]["day"], "p": ps[n], "net_adr": 1.5, "trades": n} for n in looks if len(played) >= n]
            for x in seen:
                (Path(out) / f"{x['after']}.html").write_text(f"báo cáo {x['after']}", encoding="utf-8")
            return 0, json.dumps({"history": 10, "alpha": 0.1 / 3, "looks": looks, "days": got, "seen": seen, "fault": fault if fault in by else None})
        return child

    def pass_exam(self, idea, word=DAT):
        """Khoá ý ở commit hiện tại; `word` = None thì chưa có chữ."""
        note = {"content": registry.content_hash(registry.load(self.root, idea)), "python": R.PYTHON, "frame": 600}
        sha = lock.acquire(self.place, idea, head := git(self.root, "rev-parse", "HEAD"), note)
        if word:
            lock.publish(self.place, idea, sha, word)
        return head

    # ---- nhánh lưu nến
    def tip(self):
        return git(self.bare, "rev-parse", "--verify", "-q", forward.ARCHIVE)

    def pull(self):
        """Bước 1 của docs/ssi_archive.md: bản chép theo kịp nhánh trên GitHub."""
        git(self.saved, "fetch", "-q", "origin", forward.ARCHIVE)
        git(self.saved, "reset", "-q", "--hard", "FETCH_HEAD")

    def push_bars(self, day, at="16:00:00", push=True, subject="x"):
        self.monkeypatch.setenv("GIT_COMMITTER_DATE", f"{day}T{at}+07:00")
        commit(self.saved, subject)
        self.monkeypatch.delenv("GIT_COMMITTER_DATE")
        if push:
            git(self.saved, "push", "-q", "origin", f"HEAD:refs/heads/{forward.ARCHIVE}")

    def add_bars(self, upto, skip=(), **changed):
        for f in sorted(self.days.rglob("*.parquet")):
            name = f"{f.parent.name}/{f.name}"
            out = self.saved / forward.BARS / name
            if date.fromisoformat(f.stem) <= upto and name not in skip and not out.exists():
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f, out)
                if change := changed.get("d" + f.stem[5:].replace("-", "")):
                    change(pd.read_parquet(f)).to_parquet(out)

    def save(self, upto, skip=(), again=(), **changed):
        """Phiên lưu nến, chiều `upto`: thêm mọi file tới hết `upto` mà nhánh chưa có, trừ `skip`; `again`: file có rồi mà tải lại;
        `changed`: {tháng+ngày: hàm sửa bảng nến}."""
        self.pull()
        for name in again:
            (self.saved / forward.BARS / name).unlink()
        self.add_bars(upto, skip, **changed)
        self.push_bars(upto)

    # ---- nhánh code
    def push(self, branch="main"):
        commit(self.root)
        git(self.root, "push", "-q", "origin", f"HEAD:{branch}")

    def holidays(self, *more, but=()):
        (self.root / "config/holidays.yaml").write_text(calendar_file(*more, but=but), encoding="utf-8", newline="\n")
        self.push()

    def another_machine(self, *flags):
        """Kho code tải mới từ "GitHub". Kho cũ dời đi chứ không xoá: file trong .git là chỉ đọc, Windows không cho xoá."""
        self.root.rename(self.tmp / "may_cu")
        git(self.tmp, "-c", "protocol.file.allow=always", "clone", "-q", *flags, self.bare.as_uri(), self.root)

    # ---- lệnh `forward`
    def go(self, day, *flags, at=time(9)):
        return cli.main(["--reports", str(self.reports), "forward", *flags], place=self.place, now=datetime.combine(day, at))

    def started(self, *ideas):
        """Các ý đã ĐẠT, sổ đã có dòng đầu, trước tuần đầu tiên."""
        for idea in ideas or ("001",):
            self.pass_exam(idea)
        self.save(FRI[0])
        assert self.go(SAT[0]) == 0

    def week(self, i, *flags, **kw):
        self.save(FRI[i], **kw)
        return self.go(SAT[i], *flags)

    # ---- sổ, đọc từ "GitHub"
    def text(self, idea="001"):
        name = f"{registry.FORWARD}/{idea}.jsonl"
        return git(self.bare, "show", f"{forward.ARCHIVE}:{name}") + "\n" if git(self.bare, "ls-tree", "--name-only", forward.ARCHIVE, "--", name) else ""

    def rows(self, idea="001"):
        return [json.loads(ln) for ln in self.text(idea).splitlines()]

    def frozen_is(self, commit, idea="004"):
        """Code mà sổ giữ là đúng code ở `commit`, và không kéo theo chút lịch sử nào của nhánh code."""
        kept = self.rows(idea)[0]["commit"]
        return (git(self.bare, "rev-parse", f"{kept}^{{tree}}") == git(self.root, "rev-parse", f"{commit}^{{tree}}")
                and git(self.bare, "rev-list", "--count", kept) == "1")

    def states(self, idea="001"):
        return {r["day"]: r["state"] for r in self.rows(idea) if "state" in r}

    def meddle(self, text, idea="001", subject="x"):
        """Có người sửa sổ bằng tay trên nhánh lưu nến rồi đẩy lên; `text` = "" là xoá."""
        self.pull()
        f = self.saved / registry.FORWARD / f"{idea}.jsonl"
        f.parent.mkdir(exist_ok=True)
        f.write_text(text, encoding="utf-8", newline="\n") if text else f.unlink()
        self.push_bars(FRI[0], subject=subject)

    def machine(self, text, idea="001"):
        """Sổ như thể chính máy đã ghi thế này: máy ghi sai, hoặc nay chơi lại ra khác."""
        self.meddle(text, idea, f"Sổ chạy thử ý {idea}: thêm tới phiên nào đó")

    def forget(self):
        """Máy đang gõ chưa từng thấy nhánh lưu nến."""
        for ref in (R.KEPT, f"refs/remotes/origin/{forward.ARCHIVE}"):
            git(self.root, "update-ref", "-d", ref)

    def top(self):
        """Những gì nằm ở gốc nhánh lưu nến."""
        return {*git(self.bare, "ls-tree", "--name-only", forward.ARCHIVE).split("\n")}

    def folder(self):
        """Thư mục ssi-archive cạnh kho code, mở và cập nhật bằng đúng các lệnh ở bước 1 của docs/ssi_archive.md."""
        out = self.root.parent / "ssi-archive"
        for line in ARCHIVE_GUIDE.split("```bash\n")[1].split("```")[0].splitlines():
            if not (line.startswith("[ -e ") and (out / ".git").exists()):
                git(self.root, *shlex.split(line.split("|| ")[-1])[1:])
        return out

    def forge(self, idea="001", **change):
        """Dòng đầu trên GitHub sai ở `change`, dù do máy ghi. Máy đang gõ chưa từng thấy dòng đúng, không thì nó đã báo nhánh bị đẩy đè."""
        head = {**self.rows(idea)[0], **change}
        self.forget()
        git(self.saved, "push", "-qf", "origin", f"HEAD:refs/heads/{forward.ARCHIVE}")      # `saved` còn ở bản trước khi có sổ
        self.machine(json.dumps(head, ensure_ascii=False) + "\n", idea)


DULL = {3: 0.5, 5: 0.4, 8: 0.3}


@pytest.fixture
def w(built, tmp_path, monkeypatch):
    """Thế giới dùng tiến trình chấm thay thế, không lần nhìn nào đạt."""
    return World(built, tmp_path, monkeypatch, DULL)


@pytest.fixture
def real(built, tmp_path, monkeypatch):
    return World(built, tmp_path, monkeypatch)


R_MINUTES = [time(9 + i // 60, i % 60) for i in range(150)] + [time(13 + i // 60, i % 60) for i in range(90)]


def said(capfd):
    out, err = capfd.readouterr()
    return out + err


class TestTheStart:
    def test_without_an_idea_nothing_happens(self, w, capfd):
        w.pass_exam("001", KHONG)
        w.save(FRI[0])
        was = w.tip()
        assert w.go(SAT[0]) == 0
        assert "Chưa có ý nào ở bước chạy thử" in said(capfd) and w.tip() == was

    def test_the_first_run_only_writes_down_where_the_count_begins(self, w, capfd):
        """Dòng này lên GitHub ngay, nên không ai lập lại được sổ từ một ngày đẹp hơn."""
        head = w.pass_exam("001")
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0
        [row] = w.rows()
        assert (row["start"], row["from"]) == ("2027-04-26", BEFORE[0])
        assert (row["commit"], row["looks"], row["alpha"]) == (head, [3, 5, 8], pytest.approx(0.1 / 3))
        assert w.given == [{}]                                     # chưa đưa cây nến nào cho ý
        assert "đếm từ phiên 26/04/2027" in said(capfd) and git(w.root, "status", "--porcelain") == ""

    def test_the_count_never_begins_on_a_session_that_already_has_bars(self, w):
        """Máy chạy sai giờ, hoặc lưu nến giữa tuần: phiên nào kho đã có nến thì không còn là phiên mới."""
        w.pass_exam("001")
        w.save(FRI[0])
        assert w.go(date(2027, 4, 20)) == 0
        assert w.rows()[0]["start"] == "2027-04-26"

    def test_the_count_never_begins_before_the_moment_of_registration(self, w):
        """Kho lưu nến chậm vài hôm: các phiên từ thứ Sáu tới hôm nay ai cũng đã thấy rồi, dù kho chưa có."""
        w.pass_exam("001")
        w.save(FRI[0])
        assert w.go(date(2027, 4, 28)) == 0
        assert w.rows()[0]["start"] == "2027-04-29"

    def test_an_archive_without_a_single_bar_is_not_a_wrong_clock(self, w):
        w.pass_exam("001")
        assert w.go(SAT[0]) == 0
        assert w.rows()[0]["start"] == "2027-04-26"

    def test_running_again_before_the_first_session_changes_nothing(self, w, capfd):
        w.started()
        was = w.tip()
        said(capfd)
        assert w.go(SAT[0]) == 0
        assert "chưa có phiên mới nào" in said(capfd) and w.tip() == was

    @pytest.mark.parametrize("history,n", [(0, 15), (3, 15), (10, 15), (12, 17)])
    def test_enough_sessions_are_loaded_first(self, history, n):
        """Đủ lịch sử cho ý và đủ 10 phiên cho ADR10 (lãi lỗ và giới hạn lỗ ngày chia cho nó), dư năm phiên phòng khi thiếu."""
        start = date(2027, 5, 31)
        assert len(days(forward._load_from(start, history, CAL), start)) == n + 1

    def test_the_user_is_asked_before_the_count_skips_the_reserved_sessions(self, w, capfd):
        """15/10/2026 → 31/03/2027 chỉ cho #12, P1 và kiểm toán chi phí; người dùng chưa quyết có được chạy thử trên đó không. Dòng đầu mà ghi
        01/04 thì ngày bắt đầu không dời lại được nữa, tức là máy đã quyết thay."""
        w.pass_exam("001")
        w.save(date(2027, 3, 26))
        assert w.go(date(2027, 3, 27)) == 1
        text = said(capfd)
        assert "31/03/2027" in text and "hỏi người dùng" in text and w.text() == ""
        assert w.go(date(2027, 3, 31), at=time(20)) == 0           # không cho, hoặc chưa trả lời: tới hạn thì tự bắt đầu
        assert (w.rows()[0]["start"], w.rows()[0]["from"]) == ("2027-04-01", "2027-04-01")
        w.save(date(2027, 4, 9))
        assert w.go(date(2027, 4, 10)) == 0
        assert min(w.given[-1]) == "2027-04-01" and set(w.states().values()) == {"chưa đủ lịch sử"}

    def test_a_deleted_archive_is_not_made_anew(self, w, capfd):
        """Máy vừa chép kho code về nên không còn bản nào của nhánh đã bị xoá."""
        w.pass_exam("001")
        git(w.bare, "update-ref", "-d", f"refs/heads/{forward.ARCHIVE}")
        assert w.go(SAT[0]) == 1 and git(w.bare, "branch", "--list", forward.ARCHIVE) == ""
        text = said(capfd)
        assert re.search(f"{forward.ARCHIVE}.*[Bb]áo người dùng.*máy khác", text) and "git push" not in text

    def test_the_calendar_of_the_year_must_be_filled_in_first(self, w, capfd):
        """Ngày nghỉ thêm vào sau có thể dời ngày đáo hạn, tức là đổi hợp đồng của những phiên đã ghi."""
        w.pass_exam("001")
        w.save(FRI[0])
        w.holidays(but=["2027-12-10", "2027-12-13"])
        assert w.go(SAT[0]) == 1 and re.search(r"holidays.yaml.*2027", said(capfd)) and w.text() == ""
        w.holidays()
        assert w.go(SAT[0]) == 0 and len(w.rows()) == 1
        w.holidays(but=["2027-12-10", "2027-12-13"])               # sang năm mới mà chưa ai điền: sổ đang chạy cũng phải đợi
        assert w.week(1) == 1 and re.search(r"holidays.yaml.*2027", said(capfd)) and len(w.rows()) == 1
        w.holidays()
        assert w.go(SAT[1]) == 0 and len(w.states()) == 15 + 4


class TestEveryWeek:
    def test_new_sessions_are_added_after_the_old_ones(self, w, capfd):
        w.started()
        first = w.text()
        said(capfd)
        w.save(date(2027, 4, 27))
        assert w.go(date(2027, 4, 28)) == 0
        out = said(capfd)
        assert re.search(r"2 phiên.*2 lệnh", out) and re.search(r"còn 1 phiên", out)
        assert not re.search(r"\d[.,]\d", out)                     # chưa tới lần nhìn thì không con số lãi lỗ nào
        assert w.states() == {**dict.fromkeys(BEFORE, "nạp trước"), **dict.fromkeys(WEEK[0][:2], "đã chơi")}
        assert w.text().startswith(first) and not w.reports.exists()
        head = w.rows()[0]["commit"]
        for r in w.rows()[1:]:                                     # mỗi dòng kèm dấu của code, cấu hình (cùng một commit) và nến
            assert r["commit"] == head and set(map(len, r["bars"].values())) == {40}
        assert [set(r["bars"]) for r in w.rows() if r.get("day") in ("2027-04-13", "2027-04-14", "2027-04-15", "2027-04-16")] == [
            {OLD}, {OLD, NEXT}, {OLD, NEXT}, {NEXT}]             # đủ để đo chênh giá lúc đổi hợp đồng và biên độ của tháng gần nhất

    def test_running_again_changes_nothing(self, w, capfd):
        w.started()
        w.week(1)
        was = w.tip()
        assert w.go(SAT[1]) == 0 and w.tip() == was
        assert git(w.root, "status", "--porcelain") == "" and git(w.root, "branch", "--list").split() == ["*", "main"]

    def test_the_ledger_and_the_bars_do_not_disturb_each_other(self, w):
        """Mỗi lần ghi sổ là một commit thường trên nhánh lưu nến: phiên lưu nến sau chỉ cần theo kịp nhánh."""
        w.started()
        before = git(w.bare, "ls-tree", "-r", forward.ARCHIVE, "--", "ssi")
        w.week(1)
        assert set(before.splitlines()) < set(git(w.bare, "ls-tree", "-r", forward.ARCHIVE, "--", "ssi").splitlines())
        git(w.saved, "fetch", "-q", "origin", forward.ARCHIVE)
        git(w.saved, "merge", "-q", "--ff-only", "FETCH_HEAD")
        assert (w.saved / registry.FORWARD / "001.jsonl").read_text(encoding="utf-8") == w.text()

    def test_a_week_that_is_not_saved_yet_is_pointed_out(self, w, capfd):
        w.started()
        said(capfd)
        assert w.go(SAT[1]) == 0
        assert re.search(r"nến mới lưu tới 23/04/2027", said(capfd))

    def test_the_frozen_code_plays_on_todays_calendar(self, w):
        """Code của ý và của máy chấm lấy từ bản đã khoá; lịch nghỉ thì mỗi năm một dài thêm nên lấy bản mới nhất."""
        w.started()
        edit(w.root / "strategy/y_001.py", "min_move: float = 0.02", "min_move: float = 0.5")
        w.holidays("2027-09-02")
        assert w.week(1) == 0
        assert w.trees[-1]["strategy/y_001.py"] == IDEA and "2027-09-02" in w.trees[-1]["config/holidays.yaml"]

    def test_ssi_changing_an_old_session_changes_nothing(self, w):
        """SSI có sửa ngược nến đã công bố: chỉ bản ghi đầu tiên của mỗi file là dữ liệu của bước này."""
        w.started()
        w.week(1)
        was = w.rows()
        w.save(date(2027, 5, 3), again=[f"{NEXT}/{WEEK[0][0]}.parquet"],
               d0426=lambda df: df.assign(close=df["close"] + 0.1, high=df["high"] + 0.1))
        assert w.week(2) == 0
        assert w.rows()[:len(was)] == was and len(w.states()) == 15 + 8      # lần nhìn thứ ba, sau phiên thứ tám, đóng sổ

    def first(self, w, day):
        """Dấu của file nến đang có trên nhánh."""
        return git(w.bare, "rev-parse", f"{forward.ARCHIVE}:{forward.BARS}/{NEXT}/{day}.parquet")

    def used(self, w, day):
        return next(r for r in w.rows() if r.get("day") == day)["bars"]

    def test_the_first_version_counts_even_when_it_was_changed_before_the_first_look_at_it(self, w):
        w.started()
        w.save(FRI[1])
        first, name = self.first(w, WEEK[0][1]), f"{NEXT}/{WEEK[0][1]}.parquet"
        w.save(FRI[1], again=[name], d0427=lambda df: df.assign(low=df["low"] - 0.1))
        assert self.first(w, WEEK[0][1]) != first
        assert w.go(SAT[1]) == 0 and self.used(w, WEEK[0][1]) == {NEXT: first}

    def test_bars_deleted_and_saved_again_are_still_the_first_ones(self, w):
        w.started()
        w.save(FRI[1])
        first = self.first(w, WEEK[0][1])
        (w.saved / forward.BARS / NEXT / f"{WEEK[0][1]}.parquet").unlink()
        w.push_bars(FRI[1])                                        # một commit xoá, rồi một commit thêm lại
        w.save(FRI[1], d0427=lambda df: df.assign(low=df["low"] - 0.1))
        assert w.go(SAT[1]) == 0 and self.used(w, WEEK[0][1]) == {NEXT: first}

    def test_bars_saved_before_the_session_is_over_are_not_its_bars(self, w, capfd):
        """Lưu lúc 11 giờ thì file mới có nửa phiên; bản lưu sau giờ đóng cửa mới là bản đầu tiên của phiên."""
        w.started()
        w.save(date(2027, 4, 26))
        w.pull()
        w.add_bars(date(2027, 4, 27), d0427=lambda df: df[df["start"].dt.time < time(11)])
        w.push_bars(date(2027, 4, 27), at="11:00:00")
        w.save(FRI[1])
        assert w.go(SAT[1]) == 1 and re.search(rf"{WEEK[0][1]} \(.*trước khi hết phiên: xoá nó, commit và push, rồi mới tải lại", said(capfd)) and len(w.rows()) == 1
        (w.saved / forward.BARS / NEXT / f"{WEEK[0][1]}.parquet").unlink()                    # làm đúng lời máy: một commit xoá, một commit tải lại
        w.push_bars(FRI[1])
        assert w.go(SAT[1]) == 1 and f"{NEXT}/{WEEK[0][1]}. Tải lại" in said(capfd)
        w.save(FRI[1])
        assert w.go(SAT[1]) == 0
        assert self.used(w, WEEK[0][1]) == {NEXT: self.first(w, WEEK[0][1])} and w.states()[WEEK[0][1]] == "đã chơi"

    def test_a_file_dated_in_the_future_by_mistake_changes_nothing(self, w, capfd):
        """Không thì máy tưởng kho đã lưu tới ngày đó, và `--gone` ghi cả những phiên chưa diễn ra."""
        w.started()
        w.save(FRI[1])
        wrong = w.saved / forward.BARS / NEXT / f"{WEEK[1][3]}.parquet"                     # 06/05, đặt nhầm tên cho nến 26/04
        shutil.copyfile(w.days / NEXT / f"{WEEK[0][0]}.parquet", wrong)
        w.push_bars(FRI[1])
        assert w.go(SAT[1]) == 0 and max(w.states()) == WEEK[0][3]
        w.save(FRI[2], again=[f"{NEXT}/{wrong.name}"])
        assert w.go(SAT[2]) == 0 and w.states()[WEEK[1][3]] == "đã chơi"

    def test_two_lines_of_saved_bars_can_be_merged(self, w, capfd):
        """Hai phiên cùng lưu nến rồi `git merge` là chuyện thường. Mặc định `git log` bỏ qua nhánh con mà nó cho là không đổi gì, nên bản đầu tiên của
        một file biến thành bản khác."""
        w.started()
        w.save(FRI[1])
        name, first = f"{NEXT}/{WEEK[0][1]}.parquet", self.first(w, WEEK[0][1])
        side = git(w.saved, "rev-parse", "HEAD")
        w.save(FRI[1], again=[name], d0427=lambda df: df.assign(low=df["low"] - 0.1))
        second = self.first(w, WEEK[0][1])
        assert w.go(SAT[1]) == 0 and self.used(w, WEEK[0][1]) == {NEXT: first}
        w.pull()
        git(w.saved, "checkout", "-q", "-b", "phu", side + "~1")    # phiên kia đứng ở tuần trước, tự lưu cả tuần, với đúng bản sau của file đó
        w.add_bars(FRI[1], skip={name})
        w.add_bars(FRI[1], d0427=lambda df: df.assign(low=df["low"] - 0.1))
        w.push_bars(date(2027, 4, 28), push=False)
        assert git(w.saved, "rev-parse", f"HEAD:{forward.BARS}/{name}") == second
        assert git(w.saved, "rev-parse", f"HEAD:{forward.BARS}") == git(w.saved, "rev-parse", f"nen:{forward.BARS}")
        git(w.saved, "merge", "-q", "-m", "gộp", "nen")
        git(w.saved, "push", "-q", "origin", f"HEAD:refs/heads/{forward.ARCHIVE}")
        git(w.saved, "checkout", "-q", "-B", "nen")
        was = w.rows()
        assert w.week(2) == 0 and w.rows()[:len(was)] == was and len(w.states()) == 15 + 8

    def test_a_clone_cut_short_is_completed_first(self, w):
        """Phiên cloud chỉ tải vài chục commit gần nhất: ở đó mọi file nến đều trông như mới thêm lần đầu."""
        w.started()
        w.save(FRI[1])
        first = self.first(w, WEEK[0][0])
        w.save(FRI[1], again=[f"{NEXT}/{WEEK[0][0]}.parquet"], d0426=lambda df: df.assign(low=df["low"] - 0.1))
        w.another_machine("--depth", "1", "--no-single-branch")
        assert git(w.root, "rev-parse", "--is-shallow-repository") == "true"
        assert w.go(SAT[1]) == 0 and self.used(w, WEEK[0][0]) == {NEXT: first}


class TestWhichFiles:
    """Hôm đổi hợp đồng (15/04/2027, ngày đáo hạn) cần hai hợp đồng; phiên liền trước chỉ cần hợp đồng sau để đo chênh giá."""
    CFG = load_settings()

    def day(self, d, **files):
        full = [Bar("X", datetime.combine(d, t), 1, 1, 1, 1, 0) for t in R_MINUTES]
        kinds = {"đủ": full, "đứt": full[:200], "hỏng": None}
        read = {(s, d): kinds[k] for s, k in files.items()}
        return forward._new_day(d, {key: key[0][-1] * 40 for key in read}, read, CAL, self.CFG)

    def test_the_contract_of_the_bot_is_written_down(self):
        """Nhờ vậy lịch nghỉ sửa về sau mà dời ngày đáo hạn thì biết ngay phiên nào đã chơi bằng hợp đồng khác."""
        assert [self.day(date(2027, 4, d), **{OLD: "đủ", NEXT: "đủ"}).contract for d in (14, 15, 16)] == [OLD, NEXT, NEXT]

    def test_on_the_day_of_the_change_both_contracts_must_be_whole(self):
        d = date(2027, 4, 15)
        assert self.day(d, **{OLD: "đủ", NEXT: "đủ"}).files == {OLD: "4" * 40, NEXT: "5" * 40}
        for broken in (OLD, NEXT):
            for how in ("đứt", "hỏng"):
                got = self.day(d, **{OLD: "đủ", NEXT: "đủ", broken: how})
                assert got.gone and got.files == {} and got.why.startswith(broken)      # thiếu một là bỏ cả phiên, không đưa nửa phiên cho ý

    def test_the_day_before_the_next_contract_is_only_there_to_be_compared(self):
        d = date(2027, 4, 14)
        assert self.day(d, **{OLD: "đủ", NEXT: "đứt"}) == forward.Day(d, OLD, {OLD: "4" * 40, NEXT: "5" * 40})
        got = self.day(d, **{OLD: "đủ", NEXT: "hỏng"})
        assert not got.gone and got.files == {OLD: "4" * 40} and got.why.startswith(NEXT)
        assert self.day(d, **{OLD: "đứt", NEXT: "đủ"}).gone


class TestMissingBars:
    def test_a_file_that_was_never_saved_is_asked_for_first(self, w, capfd):
        """Thường là phiên lưu nến sót: tải lại được thì phải tải, đừng ghi vào sổ là thiếu."""
        w.started()
        lost = f"{NEXT}/{WEEK[0][1]}.parquet"
        assert w.week(1, skip=[lost]) == 1
        text = said(capfd)
        assert lost[:-8] in text and f"--gone {WEEK[0][1]}" in text and "holidays.yaml" in text and "riêng" not in text and len(w.rows()) == 1
        assert w.week(1) == 0 and set(w.states()[d] for d in WEEK[0]) == {"đã chơi"}

    def test_a_session_that_is_gone_for_good_is_not_a_session_without_trades(self, w, capfd):
        w.started()
        lost = f"{NEXT}/{WEEK[0][1]}.parquet"
        assert w.week(1, "--gone", WEEK[0][1], skip=[lost]) == 0
        assert w.states()[WEEK[0][1]] == "thiếu dữ liệu" and "thiếu dữ liệu 1 phiên" in said(capfd)
        row = next(r for r in w.rows() if r.get("day") == WEEK[0][1])
        assert "trades" not in row and WEEK[0][1] not in w.given[-1]
        assert [r["day"] for r in w.rows() if "look" in r] == [WEEK[0][3]]      # lần nhìn đầu sau ba phiên ĐÃ CHƠI
        was = w.rows()
        assert w.week(2) == 0                                       # file tới muộn: nhánh lưu nến giờ có nó
        assert w.rows()[:len(was)] == was and WEEK[0][1] not in w.given[-1]

    def test_only_the_sessions_agreed_on_are_given_up(self, w, capfd):
        """Người dùng đồng ý bỏ phiên thứ Ba tuần trước. Tuần này sót thêm một file nữa, mà file đó còn tải lại được."""
        w.started()
        agreed, new = f"{NEXT}/{WEEK[0][1]}.parquet", f"{NEXT}/{WEEK[1][2]}.parquet"
        w.save(FRI[2], skip=[agreed, new])
        assert w.go(SAT[2], "--gone", WEEK[0][1]) == 1
        text = said(capfd)
        assert new[:-8] in text and agreed[:-8] not in text and len(w.rows()) == 1
        w.save(FRI[2], skip=[agreed])
        assert w.go(SAT[2], "--gone", WEEK[0][1]) == 0
        assert (w.states()[WEEK[0][1]], w.states()[WEEK[1][2]]) == ("thiếu dữ liệu", "đã chơi")

    def test_several_sessions_can_be_given_up_at_once(self, w, capfd):
        w.started()
        w.save(FRI[1], skip=[f"{NEXT}/{d}.parquet" for d in WEEK[0][1:3]])
        assert w.go(SAT[1]) == 1
        [days] = re.findall(r"--gone ([\d -]+),", said(capfd))        # chép đúng lệnh máy đưa ra
        assert w.go(SAT[1], "--gone", *days.split()) == 0
        assert [w.states()[d] for d in WEEK[0]] == ["đã chơi", "thiếu dữ liệu", "thiếu dữ liệu", "đã chơi"]

    def test_what_giving_up_costs_is_said_before_the_user_agrees(self, real, capfd):
        """Thiếu nến của hợp đồng mới ở phiên cuối trước khi đổi hợp đồng: phiên đó không mất, mà mất mười phiên sau nó."""
        w, lost = real, f"{NEXT}/2027-04-14.parquet"
        w.pass_exam("001")
        w.save(FRI[0], skip=[lost])
        assert w.go(SAT[0]) == 0 and w.week(1, skip=[lost]) == 1
        text = said(capfd)
        assert "--gone 2027-04-14, " in text and re.search(
            "riêng 14/04/2027 là phiên cuối trước khi đổi hợp đồng: phiên đó vẫn được chơi, nhưng .*ít nhất 10 phiên đầu của hợp đồng mới không được đếm", text)
        assert w.go(SAT[1], "--gone", "2027-04-14") == 0
        assert (w.states()["2027-04-14"], w.states()[WEEK[0][0]]) == ("nạp trước", "chưa đủ lịch sử")

    def test_losing_the_old_contract_on_that_day_costs_the_same(self, w, capfd):
        w.pass_exam("001")
        lost = [f"{OLD}/2027-04-14.parquet"]
        w.save(FRI[0], skip=lost)
        assert w.go(SAT[0]) == 0 and w.week(1, skip=lost) == 1
        text = said(capfd)
        assert re.search("riêng 14/04/2027 là phiên cuối.*ít nhất 10 phiên đầu", text) and "vẫn được chơi" not in text

    def test_half_a_day_rebased_after_the_close_is_not_the_first_version(self, w, capfd):
        """Lưu lúc 11 giờ, chưa đẩy được; thứ Bảy `git pull --rebase` đóng cho commit đó giờ của thứ Bảy. Tin giờ đó thì phiên này mất hẳn, dù file đủ đã
        có trên nhánh."""
        w.started()
        w.save(date.fromisoformat(WEEK[0][0]))
        day, name = date.fromisoformat(WEEK[0][1]), f"{NEXT}/{WEEK[0][1]}.parquet"
        w.pull()
        w.add_bars(day, d0427=lambda df: df[df["start"].dt.time < time(11, 0)])
        w.push_bars(day, at="11:00:00", push=False)
        other = git(w.saved, "commit-tree", "-p", "HEAD~1", "-m", "lưu trữ ngày", "HEAD~1^{tree}")
        git(w.saved, "push", "-q", "origin", f"{other}:refs/heads/{forward.ARCHIVE}")
        w.monkeypatch.setenv("GIT_COMMITTER_DATE", f"{SAT[1]}T09:01:00+07:00")
        git(w.saved, "pull", "-q", "--rebase", "origin", forward.ARCHIVE)
        w.monkeypatch.delenv("GIT_COMMITTER_DATE")
        git(w.saved, "push", "-q", "origin", f"HEAD:refs/heads/{forward.ARCHIVE}")
        w.save(FRI[1], again=[name])
        assert w.go(SAT[1]) == 0 and w.states()[WEEK[0][1]] == "đã chơi", said(capfd)

    @pytest.mark.parametrize("what", [
        lambda df: df[df["start"].dt.time < time(14, 0)],                                                     # đứt trước giờ đóng vị thế
        lambda df: df[(df["start"].dt.time < time(10, 0)) | (df["start"].dt.time > time(11, 10))],            # lỗ hơn một tiếng
        lambda df: df.assign(low=df["high"] + 1),                                                              # giá không hợp lệ
        lambda df: df.assign(symbol=OLD),                                                                      # nến của hợp đồng khác
        lambda df: df.assign(start=df["start"] + pd.Timedelta(days=1)),                                        # nến của ngày khác
        lambda df: pd.concat([df, df.tail(1)]),                                                                # phút trùng
        lambda df: df.drop(columns="low"),
        lambda df: df.head(0),
    ])
    def test_a_file_that_cannot_be_used_is_missing_for_good(self, w, what):
        """Bản đầu tiên của file là bản duy nhất được đọc, nên tải lại cũng vô ích: ghi luôn là thiếu, không cần --gone."""
        w.started()
        assert w.week(1, d0427=what) == 0
        assert [w.states()[d] for d in WEEK[0]] == ["đã chơi", "thiếu dữ liệu", "đã chơi", "đã chơi"]
        assert WEEK[0][1] not in w.given[-1] and next(r for r in w.rows() if r.get("day") == WEEK[0][1])["why"]

    BOTH = [f"{s}/{WEEK[0][0]}.parquet" for s in (NEXT, "VN30F2706")]

    def test_a_holiday_that_the_calendar_does_not_know_is_added_to_it(self, w, capfd):
        w.started()
        assert w.week(1, skip=self.BOTH) == 1
        w.holidays("2027-04-26")
        assert w.go(SAT[1]) == 0
        assert WEEK[0][0] not in w.states() and len(w.states()) == 15 + 3

    def test_bars_on_a_day_off_are_refused(self, w, capfd):
        """Lịch nghỉ sai thì ngày đáo hạn và hợp đồng của mọi phiên sau cũng sai."""
        w.started()
        w.holidays("2027-04-27")
        assert w.week(1) == 1
        assert re.search(r"27/04/2027.*holidays.yaml", said(capfd)) and len(w.rows()) == 1

    def test_a_file_dated_on_a_day_off_can_be_removed(self, w, capfd):
        """Không phải lịch sai mà là file đặt sai ngày: xoá khỏi nhánh là đi tiếp được, dù lịch sử nhánh vẫn còn nó."""
        w.started()
        w.save(FRI[1])
        wrong = w.saved / forward.BARS / NEXT / "2027-04-30.parquet"
        shutil.copyfile(w.days / NEXT / f"{WEEK[0][3]}.parquet", wrong)
        w.push_bars(FRI[1])
        assert w.go(SAT[1]) == 1 and re.search(r"30/04/2027.*xoá", said(capfd))
        wrong.unlink()
        w.push_bars(SAT[1])
        assert w.go(SAT[1]) == 0 and len(w.states()) == 15 + 4

    def test_a_day_written_down_stays_as_it_was_written(self, w, capfd):
        """Ghi `thiếu dữ liệu` rồi mới biết hôm đó sàn nghỉ: lịch cứ sửa cho đúng, sổ giữ nguyên. Không ai phải để lịch sai cho khớp với sổ."""
        w.started()
        assert w.week(1, "--gone", WEEK[0][0], skip=self.BOTH) == 0
        was = w.rows()
        w.holidays("2027-04-26")
        assert w.week(2, skip=self.BOTH) == 0
        assert w.rows()[:len(was)] == was and w.states()[WEEK[0][0]] == "thiếu dữ liệu" and len(w.states()) > 15 + 4
        given = w.trees[-1]["config/holidays.yaml"]
        assert "2027-04-26" not in given and "2027-04-30" in given            # máy chấm cũng tính ngày đó là một phiên, như lúc ghi

    @pytest.mark.parametrize("more,but", [(["2027-04-28"], []), ([], ["2027-04-30"])])
    def test_a_calendar_changed_later_does_not_touch_what_is_written(self, w, more, but):
        """Phiên đã chơi nay thành ngày nghỉ, hay ngày nghỉ nay thành phiên: chỉ các phiên chưa ghi mới theo lịch mới."""
        w.started()
        w.week(1)
        w.save(date(2027, 5, 4))
        assert w.go(date(2027, 5, 4), at=time(16)) == 0
        was = w.rows()
        w.holidays(*more, but=but)
        for day in but:                                            # sửa lịch xong thì nến ngày đó cũng được tải về
            w.pull()
            shutil.copyfile(w.days / NEXT / f"{WEEK[0][3]}.parquet", w.saved / forward.BARS / NEXT / f"{day}.parquet")
            w.push_bars(date(2027, 5, 4))
        assert w.week(2) == 0 and w.rows()[:len(was)] == was and len(w.rows()) > len(was)
        assert "2027-04-30" not in w.states() and w.states()["2027-04-28"] == "đã chơi"

    @pytest.mark.parametrize("before,after,last", [([], ["2027-05-19", "2027-05-20"], date(2027, 5, 18)), (["2027-05-20"], [], date(2027, 5, 19))])
    def test_a_calendar_that_moves_the_expiry_is_named_as_the_cause(self, w, capfd, before, after, last):
        """Đáo hạn VN30F2705 là 20/05. Ghi tới 18/05 rồi mới khai 19 và 20/05 là ngày nghỉ thì đáo hạn lùi về đúng 18/05, và phiên đó đáng ra đã phải
        chuyển sang hợp đồng tháng sau; khai thừa 20/05 rồi sửa lại thì ngược lại. Không phải sổ bị sửa, cũng không phải máy chấm sai."""
        w.monkeypatch.setattr(R, "child", w.quick({n: 0.9 for n in LOOKS}, looks=(30,)))
        w.pass_exam("001")
        w.holidays(*before)
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0
        w.save(last)
        assert w.go(last, at=time(16)) == 0 and max(w.states()) == str(last)
        was = w.text()
        w.holidays(*after)
        w.save(FRI[4], skip=[f"{s}/{d}.parquet" for s in (NEXT, "VN30F2706") for d in after])
        assert w.go(SAT[4]) == 1 and re.search(rf"{last:%d/%m/%Y}.*đáo hạn", said(capfd)) and w.text() == was

    def test_a_moved_expiry_does_not_matter_for_a_session_without_bars(self, w):
        """Phiên đã ghi là thiếu dữ liệu thì chưa chơi bằng hợp đồng nào."""
        w.monkeypatch.setattr(R, "child", w.quick({n: 0.9 for n in LOOKS}, looks=(30,)))
        w.started()
        gone = f"{NEXT}/2027-05-18.parquet"
        w.save(date(2027, 5, 18), skip=[gone])
        assert w.go(date(2027, 5, 18), "--gone", "2027-05-18", at=time(16)) == 0 and w.states()["2027-05-18"] == "thiếu dữ liệu"
        w.holidays("2027-05-19", "2027-05-20")
        w.save(FRI[4], skip=[gone, *(f"{s}/2027-05-{d}.parquet" for s in (NEXT, "VN30F2706") for d in (19, 20))])
        assert w.go(SAT[4]) == 0 and w.states()["2027-05-21"] == "đã chơi"


class TestTheLooks:
    @pytest.mark.parametrize("ps,words", [
        ({3: 0.034, 5: 0.033, 8: 0.9}, {3: "CHƯA", 5: "XÁC NHẬN"}),
        ({3: 0.001, 5: 0.9, 8: 0.9}, {3: "XÁC NHẬN"}),
        ({3: 0.5, 5: 0.5, 8: 0.0333}, {3: "CHƯA", 5: "CHƯA", 8: "XÁC NHẬN"}),
        ({3: 0.5, 5: 0.5, 8: 0.0334}, {3: "CHƯA", 5: "CHƯA", 8: "KHÔNG XÁC NHẬN"}),
        ({3: None, 5: None, 8: None}, {3: "CHƯA", 5: "CHƯA", 8: "KHÔNG XÁC NHẬN"}),
    ])
    def test_three_looks_at_a_third_of_ten_percent_each(self, built, tmp_path, monkeypatch, capfd, ps, words):
        w = World(built, tmp_path, monkeypatch, ps)
        w.started()
        for i in (1, 2, 3):
            assert w.week(i) == 0
        looks = {r["look"]: r for r in w.rows() if "look" in r}
        assert {n: r["word"] for n, r in looks.items()} == words
        assert {f.name for f in w.reports.iterdir()} == {f"001-{n}.html" for n in words}
        last = max(words)
        assert w.rows()[-1] == looks[last]                         # có chữ cuối thì sổ đóng, phiên sau không ghi nữa
        assert looks[last]["day"] == [*WEEK[0], *WEEK[1]][last - 1]
        assert words[last] in said(capfd)

    def test_a_look_uses_exactly_its_sessions_and_the_ledger_goes_on(self, w, capfd):
        w.started()
        w.week(1)
        days_and_looks = [r.get("look") or r["day"] for r in w.rows()[1 + 15:]]
        assert days_and_looks == [*WEEK[0][:3], 3, WEEK[0][3]]
        text = said(capfd)
        assert "p = 0,5" in text and "001-3.html" in text

    def test_a_p_value_equal_to_the_level_is_not_enough(self, w):
        """Luật viết p < 0,1/3."""
        job, got = forward.Job("c", registry.load(w.root, "001")), {"alpha": 0.1 / 3, "looks": [1, 2], "fault": None}
        got |= {"days": [{"day": "2027-04-26", "ready": True, "trades": 1, "hash": "h"}],
                "seen": [{"after": 1, "day": "2027-04-26", "p": 0.1 / 3, "net_adr": 1.0, "trades": 1}]}
        word = lambda: forward._rows("2027-04-26", "2027-04-26", "3", job, [forward.Day(date(2027, 4, 26), NEXT, {})], got)[-1]["word"]
        assert word() == "CHƯA"
        got["seen"][0]["p"] = 0.0333
        assert word() == "XÁC NHẬN"

    def test_a_closed_ledger_is_never_played_again(self, built, tmp_path, monkeypatch, capfd):
        w = World(built, tmp_path, monkeypatch, {3: 0.001})
        w.started()
        w.week(1)
        was, n = w.text(), len(w.given)
        said(capfd)
        assert w.week(2) == 0 and w.text() == was and len(w.given) == n
        assert re.search("XÁC NHẬN, đã đóng sổ.*forward --report 001", said(capfd))                               # lần nhìn cuối còn xem lại được

    def test_an_old_report_is_left_alone(self, w):
        """Người dùng có thể đang mở nó, mà trên Windows thì file đang mở không ghi đè được."""
        w.started()
        w.week(1)
        (page := w.reports / "001-3.html").write_text("đang mở", encoding="utf-8")
        assert w.week(2) == 0 and page.read_text(encoding="utf-8") == "đang mở" and (w.reports / "001-5.html").exists()

    def test_a_report_of_an_idea_that_broke_later_can_be_made_again(self, w, monkeypatch):
        w.started()
        w.week(1)
        monkeypatch.setattr(R, "child", w.quick(DULL, fault=WEEK[1][0]))
        assert w.week(2) == 0 and w.rows()[-1]["word"] == "CODE HỎNG"
        (page := w.reports / "001-3.html").unlink()
        assert w.go(SAT[2], "--report", "001") == 0 and page.exists()

    @pytest.mark.parametrize("ps", [DULL, {3: 0.001}])
    def test_a_lost_report_can_be_made_again(self, built, tmp_path, monkeypatch, capfd, ps):
        """Báo cáo chỉ nằm trên máy đã chạy lần nhìn đó; máy ấy bị thu hồi thì sổ vẫn còn đủ để làm lại đúng nó."""
        w = World(built, tmp_path, monkeypatch, ps)
        w.started()
        assert w.go(SAT[0], "--report", "001") == 1 and "chưa tới lần nhìn nào" in said(capfd)
        w.week(1)
        page, was = w.reports / "001-3.html", w.tip()
        first = page.read_text(encoding="utf-8")
        page.unlink()
        w.save(FRI[2])                                             # nến tuần sau có rồi mà sổ chưa ghi: lệnh này không được chơi tới đó
        tip = w.tip()
        assert w.go(SAT[2], "--report", "001") == 0
        assert page.read_text(encoding="utf-8") == first and w.tip() == tip != was and max(w.given[-1]) == (WEEK[0][3] if ps == DULL else WEEK[0][2])
        assert "001-3.html" in said(capfd)
        assert w.go(SAT[2], "--report", "002") == 1 and "002" in said(capfd)


class TestNobodyRewritesTheLedger:
    """Sổ nằm trên nhánh lưu nến của GitHub, máy tự ghi. Bản đúng là bản máy đã ghi; ai sửa, xoá, chép hay chèn gì vào đều bị thấy."""

    @pytest.mark.parametrize("how", ["dòng cuối", "bớt dòng cuối", "dòng đầu sớm hơn", "làm lại dài hơn", "xoá", "cụt", "rác", "thêm dòng"])
    def test_what_was_published_first_stays_true(self, w, capfd, how):
        w.started()
        w.week(1)
        text, good = w.text(), w.tip()
        lines = text.splitlines(True)
        w.meddle({"dòng cuối": "".join(lines[:-1]) + lines[-1].replace('"trades": 1', '"trades": 0'),
                  "bớt dòng cuối": "".join(lines[:-1]), "dòng đầu sớm hơn": lines[0].replace("2027-04-26", "2027-04-19") + "".join(lines[1:]),
                  "làm lại dài hơn": lines[0].replace("2027-04-26", "2027-04-19") + "".join(lines[1:]) + lines[-1],
                  "xoá": "", "cụt": text[:-30], "rác": "không phải sổ",
                  # phiên tuần sau có đủ nến, nhưng có người muốn bỏ nó khỏi phép đếm
                  "thêm dòng": text + json.dumps({**w.rows()[-1], "day": WEEK[1][0], "state": "thiếu dữ liệu"}, ensure_ascii=False) + "\n"}[how])
        was = w.tip()
        assert w.go(SAT[1]) == 1 and w.tip() == was
        [todo] = re.findall("gõ (git pull .*)$", said(capfd), re.M)
        assert f"git checkout {good[:12]} -- forward/001.jsonl" in todo
        self.type(w, todo)
        assert w.text() == text and w.week(2) == 0 and w.text().startswith(text) and len(w.states()) == 15 + 8

    def type(self, w, todo):
        """Gõ đúng từng lệnh trong lời báo, ở một thư mục còn commit chưa đẩy và chưa gắn với nhánh trên GitHub."""
        w.pull()
        git(w.saved, "reset", "-q", "--hard", "HEAD~1")
        (w.saved / "ghi.txt").write_text("commit chưa đẩy", encoding="utf-8")
        commit(w.saved)
        for step in re.split(", rồi |, ", todo):
            git(w.saved, *step.removeprefix("git ").split())

    def test_a_first_line_cannot_be_exchanged_before_the_first_session_either(self, w, capfd):
        """Lúc này sổ mới có đúng một dòng, chưa bản nào dài hơn để so."""
        w.started()
        w.meddle(w.text().replace("2027-04-26", "2027-04-19"))
        was = w.tip()
        assert w.week(1) == 1 and "git checkout" in said(capfd) and len(w.rows()) == 1 and git(w.bare, "merge-base", was, w.tip()) == was

    def test_a_ledger_below_a_merge_is_still_the_one_the_machine_wrote(self, w):
        """Phiên lưu nến có commit chưa đẩy, lúc đẩy thì gộp thay vì rebase: lần ghi của máy nằm ở nhánh phụ của lần gộp."""
        w.started()
        w.week(1)
        w.pull()
        text = w.text()
        git(w.saved, "checkout", "-q", "-B", "nen", "HEAD~1")
        (w.saved / "ghi.txt").write_text("commit chưa đẩy", encoding="utf-8")
        commit(w.saved)
        git(w.saved, "merge", "-q", "--no-edit", "FETCH_HEAD")
        git(w.saved, "push", "-q", "origin", f"HEAD:refs/heads/{forward.ARCHIVE}")
        assert w.go(SAT[1]) == 0 and w.text() == text
        assert w.week(2) == 0 and w.text().startswith(text) and len(w.states()) == 15 + 8

    def test_a_file_that_came_in_with_a_merge_is_seen_too(self, w, capfd):
        """`git log` không kể file được thêm ngay trong commit gộp. Bỏ qua nó thì số 009 trông như còn trống."""
        w.started()
        w.pull()
        git(w.saved, "checkout", "-q", "-B", "nen", "HEAD~1")
        (w.saved / "ghi.txt").write_text("commit chưa đẩy", encoding="utf-8")
        commit(w.saved)
        git(w.saved, "merge", "-q", "--no-commit", "FETCH_HEAD")
        (w.saved / registry.FORWARD / "009.jsonl").write_text(w.text(), encoding="utf-8", newline="\n")
        commit(w.saved, "gộp")
        git(w.saved, "push", "-q", "origin", f"HEAD:refs/heads/{forward.ARCHIVE}")
        assert git(w.bare, "rev-list", "--merges", "--count", forward.ARCHIVE) == "1"
        said(capfd)
        assert w.go(SAT[0]) == 1 and re.search("forward/009.jsonl.*không phải do máy ghi", said(capfd))

    def test_other_files_beside_the_ledgers_are_left_alone(self, w, capfd):
        w.started()
        w.pull()
        for name in ("doc.md", "nhap.jsonl", "cu/001.jsonl"):
            (f := w.saved / registry.FORWARD / name).parent.mkdir(exist_ok=True)
            f.write_text("ghi chú\n", encoding="utf-8")
        w.push_bars(FRI[0])
        said(capfd)
        assert w.week(1) == 0 and "nhap" not in said(capfd) and len(w.states()) == 15 + 4
        assert "forward/doc.md" in git(w.bare, "ls-tree", "-r", "--name-only", forward.ARCHIVE)

    def test_only_a_whole_ledger_is_read(self):
        """Thiếu một mục thì coi như hỏng ngay lúc đọc, không để hỏng giữa chừng lúc tính."""
        head = {"start": "2027-04-26", "from": "2027-04-05", "commit": "c", "content": "x", "alpha": 0.1, "looks": [3]}
        day = {"day": "2027-04-26", "state": "đã chơi", "trades": 1, "contract": NEXT, "bars": {}}
        look = {"look": 3, "day": "2027-04-28", "p": 0.5, "net_adr": 0.1, "trades": 3, "word": "CHƯA"}
        closed = {"closed": "2027-04-29", "word": "CODE HỎNG", "contract": NEXT, "bars": {}}
        read = lambda *rows: ledger.parse("".join(json.dumps(r) + "\n" for r in rows).encode())
        whole = [head, day, look, closed]
        assert read(*whole) == whole
        for i, row in enumerate(whole):
            for k in row:
                short = {a: b for a, b in row.items() if a != k}
                assert read(*whole[:i], short, *whole[i + 1:]) is None, (i, k)
        assert [ledger.parse(x) for x in (b"", b"[1]\n", b"\xff", json.dumps(head | {"start": "26/04"}).encode())] == [None] * 4

    def test_the_moment_of_the_first_line_is_kept(self):
        """Máy chấm đổi gì "từ lần khoá gần nhất" tính theo mốc này; lấy mốc của dòng mới nhất thì ý đang chạy tuần nào cũng thành gần nhất."""
        head = {"start": "2027-04-26", "from": "2027-04-05", "commit": "c", "content": "x", "alpha": 0.1, "looks": [3]}
        more = [head, {"day": "2027-04-26", "state": "đã chơi", "trades": 1, "contract": NEXT, "bars": {}}]
        data = lambda rows: "".join(json.dumps(r) + "\n" for r in rows).encode()
        past = [("a" * 40, "2027-04-24T09:00:00+07:00", ledger.parse(data([head]))), ("b" * 40, "2027-05-01T09:00:00+07:00", ledger.parse(data(more)))]
        book = ledger._book("001", past, data(more))
        assert (book.rows, book.began, book.trouble) == (more, "2027-04-24T09:00:00+07:00", "")
        assert ledger.taken({"001": book}) == ({"001": {"commit": "c", "time": "2027-04-24T09:00:00+07:00"}}, {"001": "đang chạy thử"})

    def test_of_two_ledgers_written_by_the_machine_the_first_one_counts(self):
        """Nhánh lưu nến bị xoá, người ta đẩy lại một bản cũ chưa có sổ, máy lập sổ mới; về sau bản đầy đủ được gộp vào thì sổ nào có trước là sổ đúng."""
        head = {"start": "2027-04-26", "from": "2027-04-05", "commit": "c", "content": "x", "alpha": 0.1, "looks": [3]}
        late = [head | {"start": "2027-05-10"}, {"day": "2027-05-10", "state": "đã chơi", "trades": 1, "contract": NEXT, "bars": {}}]
        past = [("a" * 40, "2027-04-24T09:00:00+07:00", [head]), ("b" * 40, "2027-05-08T09:00:00+07:00", late[:1]), ("c" * 40, "2027-05-15T09:00:00+07:00", late)]
        book = ledger._book("001", past, "".join(json.dumps(r) + "\n" for r in late).encode())
        assert (book.rows, book.began) == ([head], "2027-04-24T09:00:00+07:00") and "từ dòng đầu. Bản máy đã ghi là bản đúng" in book.trouble
        assert f"git checkout {'a' * 12} -- forward/001.jsonl" in book.trouble

    def test_an_editor_that_drops_the_last_line_break_does_no_harm(self, w):
        w.started()
        w.week(1)
        was = w.rows()
        w.meddle(w.text().rstrip("\n"))
        assert w.week(2) == 0 and w.rows()[:len(was)] == was and len(w.states()) == 15 + 8

    def test_a_result_that_does_not_come_out_again_stops_the_idea(self, w, capfd):
        """Tuần nào cũng chơi lại cả sổ: máy chấm nay ra khác hôm trước thì các con số sau đó cũng không tin được."""
        w.started()
        w.save(date(2027, 4, 26))
        w.go(date(2027, 4, 26), at=time(16))
        w.save(FRI[1])
        sha = git(w.bare, "rev-parse", f"{forward.ARCHIVE}:{forward.BARS}/{NEXT}/{WEEK[0][1]}.parquet")
        w.machine(w.text() + json.dumps({**w.rows()[-1], "day": WEEK[0][1], "trades": 0, "bars": {NEXT: sha}}, ensure_ascii=False) + "\n")
        was = w.text()
        assert w.go(SAT[1]) == 1 and re.search(r"27/04/2027.*trades", said(capfd)) and w.text() == was

    def test_a_replay_that_ends_before_the_ledger_does_is_not_the_same(self, w, monkeypatch, capfd):
        """Dòng cuối của sổ mà chơi lại không ra thì cũng là khác sổ, dù mọi dòng trước nó đều giống."""
        w.started()
        w.week(1)
        assert w.week(2) == 0 and w.rows()[-1]["look"] == 8
        fine = R.child

        def short(*a, **k):
            code, text = fine(*a, **k)
            got = json.loads(text)
            return code, json.dumps({**got, "seen": got["seen"][:-1]})
        monkeypatch.setattr(R, "child", short)
        said(capfd)
        assert w.go(SAT[2], "--report", "001") == 1 and "ra khác sổ ở look" in said(capfd)

    def test_a_field_added_to_the_rows_later_does_not_stop_running_ideas(self, w, monkeypatch):
        """Bản máy chấm mới ghi thêm một mục vào mỗi dòng: dòng cũ không có mục đó vẫn là dòng đúng."""
        w.started()
        w.week(1)
        was, rows = w.rows(), forward._rows
        monkeypatch.setattr(forward, "_rows", lambda *a: [r | {"moi": 1} for r in rows(*a)])
        assert w.week(2) == 0 and w.rows()[:len(was)] == was and w.rows()[-1]["moi"] == 1

    @pytest.mark.parametrize("change", [{"alpha": 0.5}, {"looks": [2, 5, 8]}, {"content": "ab"}])
    def test_the_first_line_is_worked_out_again_too(self, w, capfd, change):
        """α, mốc nhìn, dấu hồ sơ: chỉ ngày bắt đầu là do sổ nói, và ngày đó đã được GitHub giữ."""
        w.started()
        w.forge(**change)
        assert w.week(1) == 1 and re.search(f"tính lại dòng đầu ra khác sổ ở {[*change][0]}", said(capfd)) and len(w.rows()) == 1

    def test_a_first_line_cannot_open_the_reserved_sessions(self, w, capfd):
        w.started()
        w.forge(start="2027-03-29", **{"from": "2027-03-22"})
        assert w.week(1) == 1 and len(w.rows()) == 1 and w.given == [{}]
        text = said(capfd)                                         # hoặc người dùng đã cho, mà chỗ sửa hàng rào nằm ở nhánh của phiên AI tuần trước
        assert re.search("29/03/2027.*để dành.*gộp nhánh.*backtest/fence.py", text) and "--from" not in text

    def test_a_first_line_that_names_another_commit_than_the_lock_is_refused(self, w, capfd):
        w.started()
        edit(w.root / "strategy/y_001.py", "min_move: float = 0.02", "min_move: float = 0.5")
        w.push()
        w.forge(commit=git(w.root, "rev-parse", "HEAD"))
        assert w.week(1) == 1 and re.search("001.*khoá", said(capfd)) and len(w.rows()) == 1

    def rewritten(self, w, subject, **changed):
        """Nhánh lưu nến bị viết lại thành một commit mới tinh, rồi đẩy đè lên bản cũ."""
        w.started()
        w.week(1)
        w.pull()
        git(w.saved, "checkout", "-q", "--orphan", "moi")
        (w.saved / forward.BARS / NEXT / f"{WEEK[0][0]}.parquet").unlink()
        w.add_bars(FRI[2], **changed)
        w.push_bars(FRI[2], push=False, subject=subject)
        git(w.saved, "push", "-qf", "origin", f"HEAD:refs/heads/{forward.ARCHIVE}")
        w.forget()                                                 # máy thấy bản cũ rồi thì báo sớm hơn, xem dưới
        return w.text()

    def test_bars_that_were_replaced_by_rewriting_the_archive_are_noticed(self, w, capfd):
        was = self.rewritten(w, "Sổ chạy thử ý 001: thêm tới phiên 30/04/2027", d0426=lambda df: df.assign(low=df["low"] - 0.1))
        assert w.go(SAT[2]) == 1 and re.search(r"26/04/2027.*nhánh", said(capfd)) and w.text() == was

    def test_an_archive_that_lost_what_the_machine_wrote_is_noticed(self, w, capfd):
        """Gom cả nhánh thành một commit thì không còn biết dòng nào do máy ghi. Đừng xui ai xoá sổ: đó có thể là bản duy nhất còn lại."""
        was = self.rewritten(w, "dọn lịch sử")
        assert w.go(SAT[2]) == 1 and w.text() == was
        assert re.search("forward/001.jsonl.*viết lại lịch sử.*[Bb]áo người dùng", said(capfd))

    def test_a_deleted_archive_stops_every_command_and_can_be_put_back(self, w, capfd):
        """Nến và mọi sổ nằm ở đó. Không thấy nhánh mà coi như chưa có sổ nào thì ý đang chạy bị quên, và số của nó lại đăng ký được."""
        w.started()
        w.week(1)
        was = w.tip()
        git(w.bare, "update-ref", "-d", f"refs/heads/{forward.ARCHIVE}")
        for cmd in (["forward"], ["list"], ["register", "005", "--strategy", "strategy.y_moi:FirstHour", *asked()], ["approve", "002", "--words", "ok"]):
            said(capfd)
            assert cli.main(cmd, place=w.place, now=datetime.combine(SAT[1], time(9))) == 1
            text = said(capfd)
            assert re.search(f"{forward.ARCHIVE}.*[Bb]áo người dùng", text), text
        [back] = re.findall(r"git (push origin \S+:refs/heads/[\w/-]+)", text)       # máy này còn giữ bản tải lần trước: làm đúng lời báo là có lại
        git(w.root, *back.split())
        assert w.tip() == was and w.week(2) == 0 and len(w.states()) == 15 + 8

    def test_a_deleted_archive_can_be_put_back_after_a_pull_that_forgot_it(self, w, capfd):
        """Máy bật `fetch.prune` thì chỉ một lần `git pull` là bản tải về của nhánh đã xoá cũng mất theo."""
        w.started()
        was = w.tip()
        git(w.bare, "update-ref", "-d", f"refs/heads/{forward.ARCHIVE}")
        git(w.root, "fetch", "-q", "--prune", "origin")
        said(capfd)
        assert w.go(SAT[1]) == 1
        [back] = re.findall(r"git (push origin \S+:refs/heads/[\w/-]+)", said(capfd))
        git(w.root, *back.split())
        assert w.tip() == was and w.week(1) == 0

    def test_an_archive_put_back_to_an_older_copy_is_noticed(self, w, capfd):
        """Ai đó đẩy đè từ một thư mục cũ: sổ biến mất như chưa từng có, và ý đã bị loại lại được đếm từ đầu. Một lần `git pull` thì bản tải về cũng bị thay."""
        w.pass_exam("001")
        w.save(FRI[0])
        old = w.tip()                                              # trước khi có sổ
        assert w.go(SAT[0]) == 0 and w.week(1) == 0
        good, text = w.tip(), w.text()
        git(w.bare, "update-ref", f"refs/heads/{forward.ARCHIVE}", old)
        git(w.root, "fetch", "-q", "origin")
        w.save(FRI[2])                                             # nến tuần sau đẩy lên bản cũ đó
        now = w.tip()
        for cmd in (["forward"], ["list"], ["forward"]):
            said(capfd)
            assert cli.main(cmd, place=w.place, now=datetime.combine(SAT[2], time(9))) == 1
            [todo] = re.findall(rf"{forward.ARCHIVE}.*đẩy đè.*mất 3 commit.*[Bb]áo người dùng.*gõ (git merge .* {good[:12]}, git pull .*, rồi git push .*?)\. Đừng đẩy đè", said(capfd))
            assert w.tip() == now
        git(w.saved, "fetch", "-q", w.root, R.KEPT)                # thư mục ssi-archive thật là worktree của kho code nên có sẵn commit cũ
        self.type(w, todo)
        assert w.go(SAT[2]) == 0 and w.text().startswith(text) and len(w.states()) == 15 + 8

    def test_the_same_for_an_archive_made_anew(self, w, capfd):
        """Gom cả nhánh thành một commit mới tinh thì hai bản không còn gốc chung, và file nến nào cũng có ở cả hai bên: bản cũ là bản đúng."""
        w.started()
        w.week(1)
        good, text = w.tip(), w.text()
        w.pull()
        git(w.saved, "checkout", "-q", "--orphan", "moi")
        bars = f"{forward.BARS}/{NEXT}/{WEEK[0][0]}.parquet"
        (w.saved / bars).unlink()
        w.add_bars(FRI[2], d0426=lambda df: df.assign(low=df["low"] - 0.1))
        w.push_bars(FRI[2], push=False, subject="dọn lịch sử")
        git(w.saved, "push", "-qf", "origin", f"HEAD:refs/heads/{forward.ARCHIVE}")
        said(capfd)
        assert w.go(SAT[2]) == 1
        [todo] = re.findall(rf"đẩy đè.*gõ (git merge .* {good[:12]}, git pull .*, rồi git push .*?)\. Đừng đẩy đè", said(capfd))
        git(w.saved, "fetch", "-q", w.root, R.KEPT)
        git(w.saved, "commit", "-q", "--allow-empty", "-m", "để `type` bỏ đi")
        git(w.saved, "push", "-q", "origin", f"HEAD:refs/heads/{forward.ARCHIVE}")
        self.type(w, todo)
        assert git(w.bare, "rev-parse", f"{forward.ARCHIVE}:{bars}") == git(w.bare, "rev-parse", f"{good}:{bars}")
        assert w.go(SAT[2]) == 0 and w.text().startswith(text) and len(w.states()) == 15 + 8

    @pytest.mark.parametrize("before", [True, False], ids=["đã gõ list", "chưa gõ lệnh nào"])
    def test_a_longer_copy_that_came_with_a_plain_fetch_counts_as_seen(self, w, capfd, before):
        """Bước 1 của docs/ssi_archive.md chỉ là git fetch: sổ máy khác ghi đã nằm ở máy này mà chưa lệnh nào của phòng thi chạy sau đó."""
        w.pass_exam("001")
        w.save(FRI[0])
        old = w.tip()                                              # trước khi có sổ
        if before:
            assert cli.main(["list"], place=w.place, now=datetime.combine(SAT[0], time(9))) == 0
        git(w.tmp, "clone", "-q", w.bare, w.tmp / "may2")
        assert cli.main(["forward"], place=lock.Place(w.tmp / "may2", w.tmp / "state2", host="may2", wait=lambda s: None),
                        now=datetime.combine(SAT[0], time(9))) == 0
        assert (w.folder() / "forward/001.jsonl").is_file()
        git(w.bare, "update-ref", f"refs/heads/{forward.ARCHIVE}", old)
        for cmd in (["list"], ["forward"]):
            said(capfd)
            assert cli.main(cmd, place=w.place, now=datetime.combine(SAT[1], time(9))) == 1 and "đẩy đè" in said(capfd) and w.tip() == old

    def test_the_user_may_accept_the_shorter_archive(self, w, capfd):
        """Người dùng cố ý viết lại nhánh: máy báo rồi thì bỏ điều nó nhớ đi (bảng cuối docs/chay_thu.md)."""
        w.pass_exam("001")
        w.save(FRI[0])
        old = w.tip()
        assert w.go(SAT[0]) == 0
        git(w.bare, "update-ref", f"refs/heads/{forward.ARCHIVE}", old)
        assert w.go(SAT[0]) == w.go(SAT[0]) == 1
        [step] = re.findall(r"`git (update-ref -d \S+)`", (REPO / "docs/chay_thu.md").read_text(encoding="utf-8"))
        git(w.root, *step.split())
        assert w.go(SAT[0]) == 0 and len(w.rows()) == 1

    @pytest.mark.parametrize("anew", [False, True], ids=["bản cũ", "gốc mới"])
    def test_the_way_back_when_git_no_longer_knows_the_old_copy(self, w, monkeypatch, capfd, anew):
        """Nhánh bị xoá, máy này dọn bản tải về rồi người khác mới tạo lại nhánh: git hết biết commit nào ở thư mục ssi-archive đã đẩy. Sổ của ý không phải
        thi giữ cả cây code, và cây đó không được rơi ra gốc nhánh lưu nến."""
        TestIdeasThatSkipTheExam().enrolled(w, monkeypatch, capfd)
        w.push()
        w.save(FRI[0])
        old = w.tip()
        assert w.go(SAT[0]) == 0 and w.week(1) == 0
        text, top, folder = w.text("004"), w.top(), w.folder()
        git(w.bare, "update-ref", "-d", f"refs/heads/{forward.ARCHIVE}")
        git(w.root, "fetch", "-q", "--prune", "origin")
        git(w.saved, "checkout", "-q", *(["--orphan", "moi"] if anew else ["-B", "moi", old]))
        bars = f"{forward.BARS}/{NEXT}/{WEEK[0][0]}.parquet"
        if anew:
            (w.saved / bars).unlink()
        w.add_bars(FRI[2], d0426=lambda df: df.assign(low=df["low"] - 0.1))
        w.push_bars(FRI[2])
        said(capfd)
        assert w.go(SAT[2]) == 1
        [todo] = re.findall(r"đẩy đè.*gõ (git merge .*, git pull .*, rồi git push .*?)\. Đừng đẩy đè", said(capfd))
        for step in re.split(", rồi |, ", todo):
            git(folder, *step.removeprefix("git ").split())
        assert w.top() == top and w.go(SAT[2]) == 0 and w.text("004").startswith(text) and len(w.states("004")) == 15 + 8

    @pytest.mark.parametrize("which", [0, 1])
    def test_the_guide_can_be_typed_in_a_clone_of_one_branch(self, w, monkeypatch, which):
        """Phiên cloud chỉ tải một nhánh code: `git pull --rebase` trơn ở thư mục ssi-archive là dời nến lên đầu nhánh code, rồi không đẩy được nữa."""
        w.started()
        w.another_machine("--single-branch")
        top, w.saved = w.top(), w.folder()
        w.add_bars(FRI[1])
        w.push_bars(FRI[1], push=False)                            # ở đây còn commit chưa đẩy, còn GitHub thì đi trước
        other = w.tmp / "khac"
        git(w.tmp, "clone", "-q", "-b", forward.ARCHIVE, w.bare, other)
        (other / "ghi.txt").write_text("x", encoding="utf-8")
        commit(other)
        git(other, "push", "-q", "origin", forward.ARCHIVE)
        steps = re.findall(r"`git (-C ../ssi-archive pull [^`]+)`", ARCHIVE_GUIDE)
        assert len(steps) == 2
        with monkeypatch.context() as m:
            m.setenv("GIT_COMMITTER_DATE", f"{FRI[1]}T17:00:00+07:00")
            git(w.root, *steps[which].split())
        git(w.saved, "push", "-q", "origin", f"HEAD:refs/heads/{forward.ARCHIVE}")
        assert w.top() == top | {"ghi.txt"} and w.go(SAT[1]) == 0 and len(w.states()) == 15 + 4

    def test_not_knowing_is_not_the_same_as_unchanged(self, w, monkeypatch, capfd):
        """Máy bận nên git không trả lời kịp: chưa biết nhánh có bị đẩy đè không thì chưa làm gì cả."""
        w.started()
        w.save(FRI[1])
        was, git_ = w.tip(), lock.git
        with monkeypatch.context() as m:
            m.setattr(lock, "git", lambda root, *a, **k: (None, b"", "hết giờ chờ") if a[0] == "merge-base" else git_(root, *a, **k))
            said(capfd)
            assert w.go(SAT[1]) == 1
            text = said(capfd)
            assert "hết giờ chờ" in text and "đẩy đè" not in text and w.tip() == was
        assert w.go(SAT[1]) == 0 and w.tip() != was

    def test_the_copy_to_put_back_is_the_longer_one(self, w, capfd):
        """Bị đẩy đè rồi mới bị xoá, giữa hai lần đó máy này lại `git fetch`: bản tải về là bản ngắn."""
        w.pass_exam("001")
        w.save(FRI[0])
        old = w.tip()
        assert w.go(SAT[0]) == 0
        good = w.tip()
        git(w.bare, "update-ref", f"refs/heads/{forward.ARCHIVE}", old)
        git(w.root, "fetch", "-q", "origin")
        git(w.bare, "update-ref", "-d", f"refs/heads/{forward.ARCHIVE}")
        said(capfd)
        assert w.go(SAT[1]) == 1
        [back] = re.findall(r"git (push origin \S+:refs/heads/[\w/-]+)", said(capfd))
        git(w.root, *back.split())
        assert w.tip() == good and w.week(1) == 0

    def test_other_changes_in_the_tree_must_be_committed_first(self, w, capfd):
        """Code đọc nến và so sổ chạy từ cây này: phải đúng bản đã commit."""
        w.started()
        with open(w.root / "utils/atomic_io.py", "a", encoding="utf-8") as h:
            h.write("# sửa dở\n")
        assert w.week(1) == 1 and "atomic_io.py" in said(capfd)
        git(w.root, "checkout", "-q", "--", "utils/atomic_io.py")
        assert w.go(SAT[1]) == 0

    def test_the_locks_are_checked_too(self, w, capfd):
        w.started()
        git(w.bare, "update-ref", "-d", "refs/tags/exam/001")
        assert w.go(SAT[1]) == 1 and "exam" in said(capfd)


class TestWritingToGithub:
    def meanwhile(self, w, monkeypatch, do):
        """Đúng lúc máy này đang chơi các phiên thì `do` xảy ra ở nơi khác (một lần)."""
        fine, todo = R.child, [do]

        def child(*a, **k):
            answer = fine(*a, **k)
            if todo:
                todo.pop()()
            return answer
        monkeypatch.setattr(R, "child", child)

    def other(self, w):
        """Máy thứ hai: một bản chép khác của kho code."""
        git(w.tmp, "clone", "-q", w.bare, w.tmp / "may2")
        return lock.Place(w.tmp / "may2", w.tmp / "state2", host="may2", wait=lambda s: None)

    def test_two_machines_at_the_same_moment_write_each_session_once(self, w, monkeypatch):
        w.started()
        w.save(FRI[1])
        place = self.other(w)
        self.meanwhile(w, monkeypatch, lambda: cli.main(["--reports", str(w.reports), "forward"], place=place,
                                                       now=datetime.combine(SAT[1], time(9))))
        assert w.go(SAT[1]) == 0
        written = [r.get("day") for r in w.rows() if "state" in r]
        assert len(written) == len({*written}) == 15 + 4 and [r["look"] for r in w.rows() if "look" in r] == [3]
        assert w.week(2) == 0

    def test_another_machine_that_wrote_something_else_wins(self, w, monkeypatch, capfd):
        """Máy kia ghi trước là bản đúng. Máy này không ghi đè, chỉ bảo gõ lại."""
        w.started()
        w.save(FRI[1])
        self.meanwhile(w, monkeypatch, lambda: w.meddle(w.text() + json.dumps({"day": BEFORE[0], "state": "nạp trước", "bars": {}}) + "\n"))
        assert w.go(SAT[1]) == 1 and "gõ lại" in said(capfd) and len(w.rows()) == 2

    def test_bars_saved_meanwhile_are_kept(self, w, monkeypatch):
        w.started()
        w.save(FRI[1])
        self.meanwhile(w, monkeypatch, lambda: w.save(date(2027, 5, 3)))
        assert w.go(SAT[1]) == 0 and len(w.states()) == 15 + 4
        assert "2027-05-03.parquet" in git(w.bare, "ls-tree", "-r", "--name-only", forward.ARCHIVE)

    def test_github_refusing_the_push_loses_nothing(self, w, capfd):
        w.started()
        w.save(FRI[1])
        was, hook = w.tip(), w.bare / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho khong >&2\nexit 1\n", encoding="utf-8", newline="\n")
        hook.chmod(0o755)
        said(capfd)
        waits = []
        w.place = replace(w.place, wait=waits.append)
        assert w.go(SAT[1]) == 1 and w.tip() == was and waits == [2.0, 4.0, 8.0]                                 # lỗi mạng thì thử lại thưa dần
        assert re.search("chưa ghi được: forward/001.jsonl.*gõ lại", said(capfd), re.S)                           # lần nào cũng đã nhìn lại GitHub, nên nói chắc
        hook.unlink()
        assert w.go(SAT[1]) == 0 and len(w.states()) == 15 + 4 and (w.reports / "001-3.html").is_file()

    def cut(self, monkeypatch, times):
        """Đẩy lên được, rồi mất mạng: `times` lần tải về kế tiếp đều hỏng."""
        git_, left = lock.git, []

        def cable(root, *args, **k):
            if args[0] == "fetch" and left:
                left.pop()
                return 128, b"", "Could not resolve host: github.com"
            answer = git_(root, *args, **k)
            if args[0] == "push":
                left[:] = [1] * times
            return answer
        monkeypatch.setattr(lock, "git", cable)

    def test_a_connection_lost_for_a_moment_after_the_push_is_waited_out(self, w, monkeypatch, capfd):
        w.started()
        w.save(FRI[1])
        self.cut(monkeypatch, 2)
        said(capfd)
        assert w.go(SAT[1]) == 0 and len(w.states()) == 15 + 4 and "Lần nhìn sau 3 phiên" in said(capfd)

    def test_a_connection_lost_after_the_push_does_not_hide_the_look(self, w, monkeypatch, capfd):
        """Sổ đã có lần nhìn nên lần gõ sau không còn gì mới để in: nó phải chỉ ra chỗ xem lại."""
        w.started()
        w.save(FRI[1])
        said(capfd)
        with monkeypatch.context() as m:
            self.cut(m, 99)
            assert w.go(SAT[1]) == 1
        text = said(capfd)
        assert re.search("chưa biết.*forward/001.jsonl.*gõ lại", text) and "Lần nhìn" not in text and len(w.states()) == 15 + 4
        assert w.go(SAT[1]) == 0 and "forward --report 001" in said(capfd)
        assert w.week(2) == 0 and re.search("Xem lại lần nhìn sau 3 phiên: .*forward --report 001", said(capfd))        # tuần sau mới gõ lại thì cũng vậy

    def test_a_push_without_permission_is_tried_once(self, w, monkeypatch, capfd):
        w.started()
        w.save(FRI[1])
        git_, pushes = lock.git, []

        def refused(root, *args, **k):
            if args[0] != "push":
                return git_(root, *args, **k)
            pushes.append(args)
            return 128, b"", "The requested URL returned error: 403"
        monkeypatch.setattr(lock, "git", refused)
        assert w.go(SAT[1]) == 1 and len(pushes) == 1 and "403" in said(capfd)

    def test_a_login_lost_after_the_push_is_not_waited_for(self, w, monkeypatch, capfd):
        """Hết hạn đăng nhập thì có đợi cũng vậy; và lần đẩy vừa rồi tới nơi hay chưa thì không biết."""
        w.started()
        w.save(FRI[1])
        git_, asked_for = lock.git, []

        def expired(root, *args, **k):
            asked_for.append(args[0])
            return (128, b"", "fatal: Authentication failed") if args[0] == "fetch" and "push" in asked_for else git_(root, *args, **k)
        monkeypatch.setattr(lock, "git", expired)
        said(capfd)
        assert w.go(SAT[1]) == 1 and re.search("chưa biết đã ghi được chưa: forward/001.jsonl.*Authentication failed", said(capfd))
        assert asked_for[asked_for.index("push"):].count("fetch") == 1

    def test_a_push_that_arrived_but_was_reported_as_failed_is_not_repeated(self, w, monkeypatch):
        w.started()
        w.save(FRI[1])
        git_ = lock.git

        def lossy(root, *args, **k):
            rc, out, err = git_(root, *args, **k)
            return (128, b"", "mất mạng") if args[0] == "push" else (rc, out, err)
        monkeypatch.setattr(lock, "git", lossy)
        was = w.tip()
        assert w.go(SAT[1]) == 0 and len(w.states()) == 15 + 4
        assert git(w.bare, "rev-list", "--count", f"{was}..{forward.ARCHIVE}") == "1"

    def test_it_needs_no_git_name_on_the_machine_and_leaves_the_checkout_alone(self, w, monkeypatch):
        for k, v in (("HOME", w.tmp), ("XDG_CONFIG_HOME", w.tmp), ("USERPROFILE", w.tmp), ("GIT_CONFIG_NOSYSTEM", "1")):
            monkeypatch.setenv(k, str(v))
        head = git(w.root, "rev-parse", "HEAD")
        w.started()
        assert w.week(1) == 0 and git(w.root, "rev-parse", "HEAD") == head and git(w.root, "status", "--porcelain") == ""
        assert git(w.bare, "log", "-1", "--format=%an", forward.ARCHIVE) == "phong-thi"
        assert git(w.bare, "log", "-1", "--format=%s", forward.ARCHIVE) != ""


class TestTrouble:
    def test_the_ledger_waits_until_the_report_is_written(self, w, capfd):
        """Lần nhìn đã vào sổ thì không tính lại nữa, nên báo cáo phải ghi được trước."""
        w.started()
        w.reports.write_text("một file nằm đúng chỗ của thư mục", encoding="utf-8")
        assert w.week(1) == 1 and "báo cáo" in said(capfd) and len(w.rows()) == 1
        w.reports.unlink()
        assert w.go(SAT[1]) == 0 and (w.reports / "001-3.html").is_file()

    def test_trouble_with_one_idea_does_not_stop_the_others(self, w, monkeypatch, capfd):
        w.started("001", "002")
        fine = R.child
        monkeypatch.setattr(R, "child", lambda tree, mode, job, *a, **k: (grader.BROKEN, "máy chấm hỏng: MemoryError ở room.py:9")
                            if json.loads(job.read_text(encoding="utf-8"))["idea"] == "001" else fine(tree, mode, job, *a, **k))
        said(capfd)
        assert w.week(1) == 1
        text = said(capfd)
        assert re.search(r"001.*máy chấm hỏng", text) and len(w.rows("001")) == 1 and len(w.states("002")) == 15 + 4

    def test_a_damaged_ledger_does_not_stop_the_others(self, w, capfd):
        w.started("001", "002")
        w.meddle("không phải sổ", "001")
        said(capfd)
        assert w.week(1) == 1 and "forward/001.jsonl" in said(capfd) and len(w.states("002")) == 15 + 4

    def test_a_file_that_never_was_a_ledger_is_named(self, w, capfd):
        w.started()
        w.meddle("không phải sổ", "002")
        said(capfd)
        assert w.week(1) == 1 and re.search("forward/002.jsonl.*không phải do máy ghi", said(capfd)) and len(w.states()) == 15 + 4
        w.meddle("", "002")
        assert w.week(2) == 0 and len(w.states()) == 15 + 8

    def test_trouble_is_not_read_as_nothing_to_do(self, w, capfd):
        w.save(FRI[0])
        w.meddle("không phải sổ", "002")
        said(capfd)
        assert w.go(SAT[0]) == 1 and "Chưa có ý nào" not in said(capfd)

    def test_a_ledger_copied_to_another_number_is_no_ledger(self, w, capfd):
        """Chép nhầm sổ 001 thành 009, kể cả chép luôn lời commit của máy: ý 009 chưa hề chạy thử, nên không chiếm số, không chiếm luật; nhưng còn file đó
        thì chưa dùng số 009 được."""
        w.started()
        w.meddle(w.text(), "009", "Sổ chạy thử ý 001: đếm từ phiên 2027-04-26")
        said(capfd)
        assert w.week(1) == 1 and re.search("forward/009.jsonl.*không phải do máy ghi", said(capfd))
        assert len(w.states()) == 15 + 4 and len(w.rows("009")) == 1
        books = ledger.books(w.place, R.branches(w.place))
        assert [*ledger.taken(books)[0]] == ["001"] and "không phải do máy ghi" in ledger.used(books, "009")
        assert "chạy thử" in ledger.used(books, "001") and ledger.used(books, "010") == ""
        assert cli.main(["list"], place=w.place, now=datetime.combine(SAT[1], time(9))) == 1
        assert re.search("^009  không còn hồ sơ trên nhánh nào: forward/009.jsonl .*không phải do máy ghi", said(capfd), re.M)
        w.meddle("", "009")
        assert w.week(2) == 0 and ledger.used(ledger.books(w.place, R.branches(w.place)), "009") == ""

    def test_a_damaged_record_does_not_stop_the_others(self, w, capfd):
        w.started("001")
        (w.root / registry.IDEAS / "002.json").write_text("<<<<<<< HEAD\n", encoding="utf-8")
        w.push()
        said(capfd)
        assert w.week(1) == 1 and "002.json" in said(capfd) and len(w.states("001")) == 15 + 4

    def test_bars_that_can_no_longer_be_read_are_named(self, w, monkeypatch, capfd):
        """Hàm đọc nến đổi điều kiện nhận file thì phiên cũ không tự biến thành thiếu dữ liệu."""
        w.started()
        w.week(1)
        was = w.rows()
        fine = forward.bars.archived
        monkeypatch.setattr(forward.bars, "archived", lambda data, symbol, day: None if str(day) == WEEK[0][1] else fine(data, symbol, day))
        assert w.week(2) == 1 and f"{NEXT}/{WEEK[0][1]}" in said(capfd) and w.rows() == was

    def test_a_player_that_hangs_or_dies_is_not_a_result(self, w, monkeypatch, capfd):
        w.started()
        for answer in ((None, ""), (-9, "")):
            monkeypatch.setattr(R, "child", lambda *a, **k: answer)
            assert w.week(1) == 1 and len(w.rows()) == 1 and "gõ lại" in said(capfd)


class TestWithTheRealPlayer:
    """Tiến trình chấm thật, từ bản chép của commit đã khoá."""

    def test_the_rules_are_those_of_the_locked_commit(self, real):
        """Sau này người dùng đổi luật cho các ý mới thì ý đang chạy thử vẫn theo luật lúc nó được khoá."""
        w = real
        w.started()
        for was, now in ((str(LOOKS), "(4, 5, 8)"), ("    alpha: float = 0.1\n", "    alpha: float = 0.2\n")):
            edit(w.root / "backtest/exam/rules.py", was, now)
        w.push()
        assert w.week(1) == 0
        head = w.rows()[0]
        assert head["looks"] == [*LOOKS] and head["alpha"] == pytest.approx(0.1 / 3) and [r["look"] for r in w.rows() if "look" in r] == [3]

    def test_a_locked_idea_runs_from_any_machine(self, real):
        """Code đã khoá nằm trong tag; nhánh từng chứa nó có thể đã bị xoá sau khi gộp."""
        w = real
        with open(w.root / "docs.md", "w", encoding="utf-8") as h:
            h.write("commit này không có trên nhánh nào ở GitHub\n")
        commit(w.root)
        head = w.pass_exam("001")
        w.save(FRI[0])
        w.another_machine("--no-tags")
        assert w.go(SAT[0]) == 0 and w.rows()[0]["commit"] == head

    def test_an_edge_is_confirmed_with_the_same_trades_as_an_independent_replay(self, real, monkeypatch, capfd):
        w, raw, child = real, [], R.child
        monkeypatch.setattr(R, "child", lambda *a, **k: raw.append(child(*a, **k)) or raw[-1])
        w.started()
        for i in (1, 2, 3):
            assert w.week(i) == 0
        rows = w.rows()
        bars = []
        for d in (date.fromisoformat(x) for x in BEFORE + WEEK[0] + WEEK[1]):
            for symbol in {contracts.front_month(d, CAL), contracts.trading_contract(d, CAL), contracts.trading_contract(CAL.next_trading_day(d), CAL)}:
                df = pd.read_parquet(w.days / symbol / f"{d}.parquet")
                bars += [Bar(symbol, t.to_pydatetime(), *map(float, px), 0, 60, False)
                         for t, *px in df[["start", "open", "high", "low", "close"]].itertuples(index=False)]
        cfg = room.exam_settings(load_settings(w.root / "config/settings.yaml"))
        rules = replace(RULES, windows=(date(2027, 4, 26),) * 2, last_day=FRI[2], flips=20_000)
        played = room.play(local(FirstHour), sorted(bars, key=lambda b: (b.start, b.symbol)), cfg, CAL, rules)
        five = [str(d) for d in played.scores][:5]
        assert five == WEEK[0] + WEEK[1][:1]                       # phiên nào cũng có lệnh, và lãi
        scores = list(played.scores.values())[:5]
        assert min(scores) > 0 and played.trades
        look = rows[-1]
        assert (look["look"], look["word"], look["day"]) == (5, "XÁC NHẬN", WEEK[1][0])
        assert look["p"] == window_pvalue(scores, rules) and look["net_adr"] == pytest.approx(sum(scores), abs=1e-3)
        n = Counter(str(t.entry_ts.date()) for t in played.trades)
        assert {r["day"]: r["trades"] for r in rows if r.get("state") == "đã chơi"} == {d: n[d] for d in five}
        assert look["trades"] == sum(n[d] for d in five)
        page = (w.reports / "001-5.html").read_text(encoding="utf-8")
        assert "Win rate" in page and "sau 5 phiên" in page and git(w.root, "status", "--porcelain") == ""
        for code, text in raw:                                     # ra khỏi tiến trình chấm chỉ có số lệnh, dấu, và lần nhìn
            x = json.loads(text)
            assert code == 0 and set(x) == {"history", "alpha", "looks", "days", "seen", "fault"}
            assert all(set(d) == {"day", "ready", "trades", "hash"} and d["day"] >= WEEK[0][0] for d in x["days"])
        assert [len(json.loads(text)["seen"]) for _, text in raw] == [0, 1, 3]   # tuần hai chơi tới phiên thứ chín; sổ đóng ở lần nhìn thứ hai

    def test_the_look_comes_with_the_last_session_it_needs(self, real):
        w = real
        w.started()
        w.save(date.fromisoformat(WEEK[0][2]))
        assert w.go(date.fromisoformat(WEEK[0][2]), at=time(16)) == 0
        assert [w.rows()[-1][k] for k in ("look", "day")] == [3, WEEK[0][2]]

    def test_an_idea_that_breaks_on_a_new_session_is_finished(self, real, capfd):
        """Bot chạy thật mà code của ý báo lỗi thì ý đó cũng không giao dịch nữa. Sửa code là một ý mới."""
        w = real
        w.started("003")
        assert w.week(1, d0428=lambda df: df.assign(**{c: df[c] + 3000 for c in ("open", "high", "low", "close")})) == 0
        assert [w.states("003")[d] for d in WEEK[0][:2]] == ["đã chơi"] * 2
        last = w.rows("003")[-1]
        assert (last["closed"], last["word"], last["commit"], {*last["bars"]}) == (WEEK[0][2], "CODE HỎNG", w.rows("003")[0]["commit"], {NEXT})
        text = said(capfd)
        assert "28/04/2027" in text and "CODE HỎNG" in text
        assert w.go(SAT[1], "--report", "003") == 1 and "chưa tới lần nhìn nào" in said(capfd)      # chơi lại vẫn ra đúng chữ đó
        assert w.week(2) == 0 and "closed" in w.rows("003")[-1]

    def test_sessions_after_a_roll_that_cannot_be_measured_do_not_count(self, real, capfd):
        """Thiếu nến hợp đồng mới ở phiên trước ngày đổi ⇒ lịch sử cũ không nối được ⇒ ý chưa được hỏi, tới khi đủ 10 phiên của hợp đồng mới."""
        w = real
        w.pass_exam("001")
        w.save(FRI[0], skip=[f"{NEXT}/2027-04-14.parquet"])
        w.go(SAT[0])
        w.save(FRI[1], skip=[f"{NEXT}/2027-04-14.parquet"])
        said(capfd)
        assert w.go(SAT[1]) == 1 and "2027-04-14" in said(capfd)
        assert w.go(SAT[1], "--gone", "2027-04-14") == 0
        assert [w.states()[d] for d in WEEK[0]] == ["chưa đủ lịch sử"] * 3 + ["đã chơi"]
        assert "chưa đủ lịch sử 3 phiên" in said(capfd)


def test_the_mark_of_a_session_covers_every_side_of_a_trade():
    """Tuần sau tính lại mà giá, giờ, chiều hay khối lượng khác đi thì phải thấy."""
    one = SimpleNamespace(symbol=NEXT, side="LONG", qty=1, entry_ts=datetime(2027, 4, 26, 10), entry_price=1700.0,
                          exit_ts=datetime(2027, 4, 26, 14, 20), exit_price=1705.0)
    marks = {grader._mark([]), grader._mark([one]), grader._mark([one, one])}
    for change in ({"symbol": OLD}, {"side": "SHORT"}, {"qty": 2}, {"entry_ts": datetime(2027, 4, 26, 10, 1)}, {"entry_price": 1700.1},
                   {"exit_ts": datetime(2027, 4, 26, 14, 21)}, {"exit_price": 1705.1}):
        marks.add(grader._mark([SimpleNamespace(**{**vars(one), **change})]))
    assert len(marks) == 3 + 7


class TestIdeasThatSkipTheExam:
    """Luật 2 (23/12/2026): nguồn đã dùng dữ liệu Việt Nam 2018–2025, hoặc lý do chỉ đúng từ 2023."""

    def cli(self, w, *args):
        return cli.main([*args], place=w.place, now=datetime(2027, 4, 20, 9))

    def enrolled(self, w, monkeypatch, capfd):
        """Ý 004 đã đăng ký và duyệt, chưa commit lời duyệt."""
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(YARD))
        assert self.cli(w, "register", "004", "--strategy", "strategy.y_moi:FirstHour", *asked(vn_data="yes")) == 0
        assert re.search("Phải nói với người duyệt.*không vào phòng thi", said(capfd))
        commit(w.root)
        assert self.cli(w, "approve", "004", "--words", "Duyệt") == 0

    def running(self, w, monkeypatch, capfd, branch="main"):
        """Ý 004 đã có dòng đầu trên GitHub."""
        self.enrolled(w, monkeypatch, capfd)
        w.push(branch)
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0 and len(w.rows("004")) == 1
        said(capfd)

    def test_they_go_straight_to_new_sessions_at_a_level_39_times_stricter(self, real, monkeypatch, capfd):
        w = real
        self.running(w, monkeypatch, capfd)
        log = (w.root / registry.LOG).read_text(encoding="utf-8")
        [row] = [ln for ln in log.splitlines() if "| Phòng thi ý 004: " in ln]
        assert "không thi" in row and "forward/004.jsonl" in row and forward.ARCHIVE in row
        assert registry.trials_used(w.root) == 4                   # vẫn trừ vào quỹ
        [first] = w.rows("004")
        assert first["alpha"] == pytest.approx(0.1 / 39 / 3) and w.frozen_is("HEAD")
        assert w.week(1) == 0 and w.states("004")[WEEK[0][0]] == "đã chơi"
        line = git(w.bare, "log", "--first-parent", "--format=%s", forward.ARCHIVE).splitlines()       # đường chính của nhánh vẫn là các lần lưu nến
        assert line[1:3] == ["x", line[2]] and line[3].startswith("Giữ lại code") and line[4] == "x" and "Code đã đóng băng" not in "".join(line)

    def test_the_exam_does_not_take_them(self, w, monkeypatch, capfd):
        self.enrolled(w, monkeypatch, capfd)
        w.push()
        monkeypatch.setattr(R, "OFFICIAL", R.plain_url(str(w.bare)))
        assert self.cli(w, "--store", str(w.tmp), "run", "004") == 1 and "không vào phòng thi" in said(capfd)
        assert "exam/004" not in git(w.bare, "for-each-ref", "refs/tags")

    def test_the_approval_must_be_on_github_before_the_count_begins(self, w, monkeypatch, capfd):
        """Mốc đăng ký là giờ có mặt trên GitHub, không phải giờ commit."""
        self.enrolled(w, monkeypatch, capfd)
        commit(w.root)
        w.save(FRI[0])
        assert w.go(SAT[0]) == 1 and re.search("004.*GitHub.*push", said(capfd)) and w.text("004") == ""

    def test_an_approval_on_any_branch_counts(self, w, monkeypatch, capfd):
        """Phiên AI duyệt ở nhánh của nó, phiên thứ Bảy đứng ở nhánh khác."""
        before = git(w.root, "rev-parse", "HEAD")
        self.enrolled(w, monkeypatch, capfd)
        w.push("phien-ai")
        head = git(w.root, "rev-parse", "HEAD")
        git(w.root, "reset", "-q", "--hard", before)
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0 and w.frozen_is(head)
        assert w.week(1) == 0 and len(w.states("004")) == 15 + 4

    def test_the_code_outlives_its_branch(self, w, monkeypatch, capfd):
        """GitHub gộp kiểu squash rồi xoá nhánh thì commit chứa code đã duyệt không còn nằm trên nhánh nào. Dòng đầu của sổ giữ nó lại."""
        before = git(w.root, "rev-parse", "HEAD")
        self.running(w, monkeypatch, capfd, "phien-ai")
        head = w.rows("004")[0]["commit"]
        git(w.root, "reset", "-q", "--soft", before)
        (w.root / "utils/moi.py").write_text("# việc khác, gộp cùng lúc\n", encoding="utf-8")
        w.push()
        git(w.bare, "update-ref", "-d", "refs/heads/phien-ai")
        git(w.bare, "-c", "gc.pruneExpire=now", "gc", "-q", "--prune=now")
        w.another_machine()
        assert w.week(1) == 0 and len(w.states("004")) == 15 + 4 and w.rows("004")[0]["commit"] == head

    def test_the_archive_can_never_be_merged_into_the_code(self, w, monkeypatch, capfd):
        """Nhánh lưu nến không có file code nào. Nó mà chung gốc với nhánh code thì bấm "Compare & pull request" trên GitHub rồi gộp là mất cả code."""
        w.pass_exam("001")
        self.running(w, monkeypatch, capfd)
        assert len(w.rows("001")) == 1
        git(w.bare, "merge-base", "main", forward.ARCHIVE, ok=False)
        git(w.root, "fetch", "-q", "origin")
        git(w.root, "merge", "-q", "--no-edit", f"origin/{forward.ARCHIVE}", ok=False)
        assert git(w.root, "status", "--porcelain") == "" and (w.root / "backtest").is_dir()

    def test_a_squashed_approval_is_enough_when_the_code_is_the_same(self, w, monkeypatch, capfd):
        before = git(w.root, "rev-parse", "HEAD")
        self.enrolled(w, monkeypatch, capfd)
        commit(w.root)
        git(w.root, "reset", "-q", "--soft", before)
        w.push()
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0 and w.frozen_is("HEAD")

    def test_a_squash_together_with_other_work_leaves_the_measured_code(self, w, monkeypatch, capfd):
        """Commit gộp có đúng hồ sơ nhưng thêm code khác, nên bản để chạy là commit đã đo, còn nằm ở nhánh cũ."""
        before = git(w.root, "rev-parse", "HEAD")
        self.enrolled(w, monkeypatch, capfd)
        w.push("phien-ai")
        head = git(w.root, "rev-parse", "HEAD")
        git(w.root, "reset", "-q", "--soft", before)
        (w.root / "utils/moi.py").write_text("# việc khác, gộp cùng lúc\n", encoding="utf-8")
        w.push()
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0 and w.frozen_is(head)

    def test_work_that_went_on_after_the_approval_is_not_what_runs(self, w, monkeypatch, capfd):
        """Duyệt thứ Ba, thứ Tư code đổi vì việc khác, thứ Bảy mới chạy lần đầu: chạy đúng commit đã đo."""
        self.enrolled(w, monkeypatch, capfd)
        w.push()
        head = git(w.root, "rev-parse", "HEAD")
        (w.root / "utils/moi.py").write_text("# việc khác\n", encoding="utf-8")
        w.push()
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0 and w.frozen_is(head)

    def test_an_idea_that_is_not_approved_does_not_run(self, w, monkeypatch, capfd):
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(YARD))
        assert self.cli(w, "register", "004", "--strategy", "strategy.y_moi:FirstHour", *asked(since_2023="yes")) == 0
        w.push()
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0 and "Chưa có ý nào" in said(capfd)

    def test_an_approval_that_was_replaced_does_not_run(self, w, monkeypatch, capfd):
        """Đăng ký lại sau khi duyệt là rút lại bản cũ, dù bản cũ còn nằm nguyên ở một nhánh khác."""
        self.enrolled(w, monkeypatch, capfd)
        w.push("cu")
        w.push()
        assert self.cli(w, "register", "004", "--strategy", "strategy.y_moi:FirstHour", *asked(vn_data="yes", title="Bản mới")) == 0
        w.push()
        w.save(FRI[0])
        said(capfd)
        assert w.go(SAT[0]) == 0 and "Chưa có ý nào" in said(capfd) and w.text("004") == ""

    def test_the_code_is_taken_from_the_version_in_force(self, w, monkeypatch, capfd):
        """Bản cũ đã bị thay nhưng nằm ở một commit mới hơn, vì đồng hồ máy kia chạy nhanh."""
        before = git(w.root, "rev-parse", "HEAD")
        self.enrolled(w, monkeypatch, capfd)
        monkeypatch.setenv("GIT_COMMITTER_DATE", "2035-01-01T09:00:00+07:00")
        w.push("cu")
        monkeypatch.delenv("GIT_COMMITTER_DATE")
        git(w.root, "reset", "-q", "--hard", before)
        assert self.cli(w, "register", "004", "--strategy", "strategy.y_moi:FirstHour", *asked(vn_data="yes", title="Bản mới")) == 0
        commit(w.root)
        assert self.cli(w, "approve", "004", "--words", "Duyệt bản mới") == 0
        w.push()
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0 and w.frozen_is("HEAD") and w.week(1) == 0

    def test_a_replaced_approval_left_on_this_machine_does_not_hold_up_the_new_one(self, w, monkeypatch, capfd):
        """Máy chạy thứ Bảy còn đứng ở bản cũ. Bản cũ từng có trên GitHub rồi bị thay, nên không phải là "chưa push"."""
        self.enrolled(w, monkeypatch, capfd)
        w.push("cu")
        old = git(w.root, "rev-parse", "HEAD")
        assert self.cli(w, "register", "004", "--strategy", "strategy.y_moi:FirstHour", *asked(vn_data="yes", title="Bản mới")) == 0
        commit(w.root)
        assert self.cli(w, "approve", "004", "--words", "Duyệt bản mới") == 0
        w.push("moi")
        new = git(w.root, "rev-parse", "HEAD")
        git(w.root, "reset", "-q", "--hard", old)
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0 and w.frozen_is(new)

    def test_two_versions_that_do_not_know_each_other_are_not_chosen_between(self, w, monkeypatch, capfd):
        before = git(w.root, "rev-parse", "HEAD")
        self.enrolled(w, monkeypatch, capfd)
        commit(w.root)                                             # chưa đẩy, nên phiên kia không biết
        mine = git(w.root, "rev-parse", "HEAD")
        git(w.root, "reset", "-q", "--hard", before)
        assert self.cli(w, "register", "004", "--strategy", "strategy.y_moi:FirstHour", *asked(vn_data="yes", title="Bản kia")) == 0
        w.push("kia")
        git(w.root, "reset", "-q", "--hard", mine)
        w.push()
        w.save(FRI[0])
        said(capfd)
        assert w.go(SAT[0]) == 1 and w.text("004") == ""
        assert re.search("004.*“Ý mẫu”.*“Bản kia”|004.*“Bản kia”.*“Ý mẫu”", said(capfd))

    def rewrite(self, w, **change):
        f = w.root / registry.IDEAS / "004.json"
        f.write_text(json.dumps({**json.loads(f.read_text(encoding="utf-8")), **change}, ensure_ascii=False), encoding="utf-8")
        w.push()

    def test_a_record_changed_after_the_approval_does_not_start(self, w, monkeypatch, capfd):
        self.enrolled(w, monkeypatch, capfd)
        self.rewrite(w, reason="lý do khác")
        w.save(FRI[0])
        assert w.go(SAT[0]) == 1 and "sửa sau khi duyệt" in said(capfd) and w.text("004") == ""

    @pytest.mark.parametrize("how", ["sửa", "xoá", "hỏng"])
    def test_what_happens_to_the_record_later_changes_nothing(self, w, monkeypatch, capfd, how):
        """Sổ chỉ tới đúng commit đã duyệt, nên sửa hay xoá hồ sơ trên nhánh không đụng được vào ý đang chạy. `list` thì phải nói ra."""
        self.running(w, monkeypatch, capfd)
        f = w.root / registry.IDEAS / "004.json"
        if how == "sửa":
            self.rewrite(w, reason="lý do khác")
        else:
            f.unlink() if how == "xoá" else f.write_text("{", encoding="utf-8")
            w.push()
        assert w.week(1) == 0 and len(w.states("004")) == 15 + 4
        said(capfd)
        self.cli(w, "list")
        [line] = [ln for ln in said(capfd).splitlines() if ln.startswith("004")]
        assert {"sửa": "KHÁC bản đang chạy thử", "xoá": "không còn hồ sơ trên nhánh nào", "hỏng": "004.json"}[how] in line and "đã chơi 4 phiên" in line

    def test_an_approval_without_its_row_in_the_log_does_not_start(self, w, monkeypatch, capfd):
        """Dòng đó trừ một lượt trong quỹ 24 ý."""
        self.enrolled(w, monkeypatch, capfd)
        git(w.root, "checkout", "-q", "--", registry.LOG)
        w.push()
        w.save(FRI[0])
        assert w.go(SAT[0]) == 1 and re.search("004.*log.md", said(capfd)) and w.text("004") == ""

    def twice(self, w):
        """Gộp tay hai nhánh cùng duyệt một ý, giữ cả hai dòng."""
        log = w.root / registry.LOG
        text = log.read_text(encoding="utf-8")
        [row] = [ln for ln in text.splitlines(True) if "| Phòng thi ý 004: " in ln]
        log.write_text(text.replace(row, row + row.replace("2027-04-20", "2027-04-19")), encoding="utf-8", newline="\n")

    def test_a_log_that_counts_an_idea_twice_is_never_frozen(self, w, monkeypatch, capfd):
        """Dòng thừa mà vào sổ rồi thì về sau xoá nó đi lại bị coi là giấu một lần thử, và không ý nào đăng ký được nữa."""
        self.enrolled(w, monkeypatch, capfd)
        self.twice(w)
        w.push()
        w.save(FRI[0])
        said(capfd)
        assert w.go(SAT[0]) == 1 and re.search("Ý 004: .*log.md.*có 2 dòng lần thử của ý 004.*chỉ giữ một dòng", said(capfd)) and w.text("004") == ""

    def test_an_earlier_commit_that_counts_it_once_is_used(self, w, monkeypatch, capfd):
        self.enrolled(w, monkeypatch, capfd)
        w.push()
        once = git(w.root, "rev-parse", "HEAD")
        self.twice(w)
        w.push()
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0 and w.frozen_is(once), said(capfd)

    def test_the_row_may_come_in_a_later_commit(self, w, monkeypatch, capfd):
        """Lời báo bảo commit thêm file ấy rồi push: làm đúng như vậy thì phải chạy được."""
        self.enrolled(w, monkeypatch, capfd)
        git(w.root, "commit", "-qm", "chỉ hồ sơ", "--", registry.IDEAS)
        git(w.root, "push", "-q", "origin", "HEAD:refs/heads/main")
        row = (w.root / registry.LOG).read_text(encoding="utf-8")
        git(w.root, "checkout", "-q", "--", registry.LOG)
        w.save(FRI[0])
        assert w.go(SAT[0]) == 1 and re.search("004.*log.md", said(capfd)) and w.text("004") == ""
        (w.root / registry.LOG).write_text(row, encoding="utf-8", newline="\n")
        w.push()
        assert w.go(SAT[0]) == 0 and w.frozen_is("HEAD")

    def test_what_is_wrong_with_the_newest_version_is_what_is_said(self, w, monkeypatch, capfd):
        """Commit ghi lời duyệt có kèm code lạ; bản mới nhất đã bỏ code đó đi nhưng lại thiếu dòng trừ quỹ. Chỉ sửa được ở bản mới nhất."""
        self.enrolled(w, monkeypatch, capfd)
        (w.root / "utils/moi.py").write_text("# việc khác\n", encoding="utf-8")
        w.push()
        (w.root / "utils/moi.py").unlink()
        log = w.root / registry.LOG
        log.write_text("".join(ln for ln in log.read_text(encoding="utf-8").splitlines(True) if "ý 004: " not in ln), encoding="utf-8")
        w.push()
        w.save(FRI[0])
        assert w.go(SAT[0]) == 1
        text = said(capfd)
        assert re.search("Ý 004: .*log.md", text) and "utils" not in text

    def test_a_number_that_failed_the_exam_never_runs(self, w, monkeypatch, capfd):
        """Sửa tay câu trả lời của một ý đã KHÔNG thành «bỏ qua phòng thi» cũng không đưa nó vào đây được."""
        self.enrolled(w, monkeypatch, capfd)
        w.push()
        w.pass_exam("004", KHONG)
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0 and "Chưa có ý nào" in said(capfd) and w.text("004") == ""

    def test_code_changed_between_the_measurement_and_the_approval_is_refused(self, w, monkeypatch, capfd):
        self.enrolled(w, monkeypatch, capfd)
        edit(w.root / "strategy/y_moi.py", "min_move: float = 0.02", "min_move: float = 0.5")
        w.push()
        w.save(FRI[0])
        assert w.go(SAT[0]) == 1 and re.search("004.*strategy", said(capfd)) and w.text("004") == ""

    def test_a_first_line_that_names_other_code_is_refused(self, w, monkeypatch, capfd):
        """Ý loại này không có khoá nào để so, chỉ có dấu của code trong chính hồ sơ."""
        self.running(w, monkeypatch, capfd)
        edit(w.root / "strategy/y_moi.py", "min_move: float = 0.02", "min_move: float = 0.5")
        w.push()
        w.forge("004", commit=git(w.root, "rev-parse", "HEAD"))
        assert w.week(1) == 1 and re.search("004.*strategy", said(capfd)) and len(w.rows("004")) == 1


class TestTheNumbersOfRunningIdeas:
    """Ý đang hay đã chạy thử chiếm một số, một luật và một lượt trong quỹ, như ý đã thi."""
    skip = TestIdeasThatSkipTheExam()

    def ask(self, w, idea, spec="strategy.y_moi:FirstHour", **change):
        return self.skip.cli(w, "register", idea, "--strategy", spec, *asked(**change))

    @pytest.fixture
    def on(self, w, monkeypatch, capfd):
        self.skip.running(w, monkeypatch, capfd)
        return w

    def test_a_number_with_a_ledger_is_taken(self, on, capfd):
        w = on
        assert self.ask(w, "004") == 1 and "chạy thử" in said(capfd)
        assert self.skip.cli(w, "approve", "004", "--words", "Duyệt") == 1 and "chạy thử" in said(capfd)

    def test_the_exam_does_not_take_that_number_either(self, on, monkeypatch, capfd):
        """Máy khác đăng ký số này để thi trước khi ý kia bắt đầu chạy thử."""
        w = on
        enrol(w.root, "004", "strategy.y_moi:FirstHour")
        w.push()
        monkeypatch.setattr(R, "OFFICIAL", R.plain_url(str(w.bare)))
        assert self.skip.cli(w, "--store", str(w.tmp), "run", "004") == 1 and re.search("004 đã có sổ chạy thử", said(capfd))
        assert "exam/004" not in git(w.bare, "for-each-ref", "refs/tags")

    def test_the_same_rule_under_another_number_is_refused(self, on, capfd):
        w = on
        edit(w.root / "strategy/y_moi.py", "min_move: float = 0.02", "min_move: float = 0.5")
        w.push()
        assert self.ask(w, "005") == 1
        text = said(capfd)
        assert re.search("cùng một luật với ý 004", text) and "xoá" not in text

    def test_the_exam_does_not_take_the_same_rule_either(self, on, monkeypatch, capfd):
        """Ý 005 đăng ký và duyệt ở máy khác, lúc ý 004 chưa bắt đầu chạy thử."""
        w = on
        enrol(w.root, "005", "strategy.y_moi:FirstHour")
        w.push()
        monkeypatch.setattr(R, "OFFICIAL", R.plain_url(str(w.bare)))
        assert self.skip.cli(w, "--store", str(w.tmp), "run", "005") == 1 and "cùng một luật với ý 004" in said(capfd)

    def test_repaired_code_may_come_back_under_a_new_number(self, on, capfd):
        """Đổi mỗi con số thì máy thấy vẫn là một luật; code hỏng thì chưa có kết quả nào nên không phải thi lại."""
        w = on
        closed = {"closed": WEEK[0][0], "word": "CODE HỎNG", "contract": NEXT, "bars": {}}
        w.machine(w.text("004") + json.dumps(closed, ensure_ascii=False) + "\n", "004")
        edit(w.root / "strategy/y_moi.py", "min_move: float = 0.02", "min_move: float = 0.5")
        w.push()
        assert self.ask(w, "005", vn_data="yes") == 0, said(capfd)

    def other_number(self, w, monkeypatch, capfd):
        """Ý 004 (không phải thi) đã duyệt, chưa chạy thử; ý 005 (phải thi) đăng ký ở máy khác, đúng luật đó với con số khác."""
        self.skip.enrolled(w, monkeypatch, capfd)
        w.push()
        shutil.copyfile(w.root / "strategy/y_moi.py", w.root / "strategy/y_005.py")
        edit(w.root / "strategy/y_005.py", "min_move: float = 0.02", "min_move: float = 0.5")
        commit(w.root)
        enrol(w.root, "005", "strategy.y_005:FirstHour")
        w.push("may-khac")

    @pytest.mark.parametrize("word", [KHONG, DAT, None])
    def test_a_rule_locked_for_the_exam_does_not_start_under_another_number(self, w, monkeypatch, capfd, word):
        """Trượt phòng thi rồi thì không được thử lại trên phiên mới. Khoá rồi mà chưa có chữ cũng vậy: chữ có thể ra ngay sau đó."""
        self.other_number(w, monkeypatch, capfd)
        w.pass_exam("005", word)
        w.save(FRI[0])
        said(capfd)
        assert w.go(SAT[0]) == 1 and w.text("004") == ""
        assert re.search("Ý 004: .*cùng một luật với ý 005.*Chưa ghi gì.*số 004 cho ý khác thì không mất thêm lượt.*004.json ở mọi nhánh", said(capfd))
        (w.root / registry.IDEAS / "004.json").unlink()            # gỡ ở một nhánh thôi thì nhánh kia vẫn xin chạy
        w.push("may-khac")
        assert w.go(SAT[0]) == 1 and w.text("004") == ""
        w.push()
        assert w.go(SAT[0]) == 0 and w.text("004") == ""

    def test_nor_is_it_approved(self, w, monkeypatch, capfd):
        """Hỏi lại lúc duyệt: đỡ tốn một lượt trong quỹ và một lời duyệt của người dùng."""
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(YARD))
        assert self.ask(w, "004", vn_data="yes") == 0
        w.push()
        enrol(w.root, "005", "strategy.y_moi:FirstHour")
        w.push()
        w.pass_exam("005", KHONG)
        log = (w.root / registry.LOG).read_text(encoding="utf-8")
        said(capfd)
        assert self.skip.cli(w, "approve", "004", "--words", "Duyệt") == 1 and "cùng một luật với ý 005" in said(capfd)
        assert (w.root / registry.LOG).read_text(encoding="utf-8") == log and not registry.load(w.root, "004")["approval"]

    def test_two_numbers_of_one_rule_do_not_both_start(self, w, monkeypatch, capfd):
        """Hai phiên AI ở hai nhánh không biết nhau. Cùng một lần gõ `forward` hay lần sau thì cũng chỉ một số được chạy."""
        before = git(w.root, "rev-parse", "HEAD")
        self.skip.enrolled(w, monkeypatch, capfd)
        w.push("mot")
        git(w.root, "reset", "-q", "--hard", before)
        assert self.ask(w, "005", vn_data="yes") == 0
        commit(w.root)
        assert self.skip.cli(w, "approve", "005", "--words", "Duyệt") == 0
        w.push("hai")
        w.save(FRI[0])
        for _ in range(2):
            said(capfd)
            assert w.go(SAT[0]) == 1 and re.search("Ý 005: .*cùng một luật với ý 004", said(capfd))
            assert len(w.rows("004")) == 1 and w.text("005") == ""

    def test_the_last_turn_is_not_spent_by_two_ideas(self, w, monkeypatch, capfd):
        """Hai phiên AI ở hai nhánh cùng xin lời duyệt trước khi đẩy lên: nhánh nào cũng thấy mình là ý thứ 24."""
        with open(w.root / registry.LOG, "a", encoding="utf-8", newline="\n") as h:
            h.write("".join(f"| 2027-04-{i:02d} | Việc khác {i} — cấu hình #{18 + i} | chưa chạy |\n" for i in range(1, 21)))
        w.push()
        before = git(w.root, "rev-parse", "HEAD")
        self.skip.enrolled(w, monkeypatch, capfd)
        commit(w.root)
        mine = git(w.root, "rev-parse", "HEAD")
        git(w.root, "reset", "-q", "--hard", before)
        f = w.root / "strategy/y_moi.py"
        f.write_text(f.read_text(encoding="utf-8").replace("bar.close", "bar.open"), encoding="utf-8", newline="\n")
        commit(w.root)
        assert self.ask(w, "005", vn_data="yes") == 0
        commit(w.root)
        assert self.skip.cli(w, "approve", "005", "--words", "Duyệt") == 0
        w.push("hai")
        git(w.root, "push", "-q", "origin", f"{mine}:refs/heads/mot")
        w.save(FRI[0])
        said(capfd)
        assert w.go(SAT[0]) == 1 and w.text("004") == w.text("005") == ""
        text = said(capfd)
        assert re.search("Ý 004: đã hết quỹ 24 ý: .*có 24 lần thử mới.*[Hh]ỏi người dùng.*ở mọi nhánh", text), text      # đang đứng ở nhánh hai
        assert re.search("Ý 005: đã hết quỹ 24 ý: .*chưa kể ý 004 ở nhánh mot.*[Hh]ỏi người dùng.*ở mọi nhánh", text), text
        git(w.root, "branch", "-q", "hai")                         # máy này sẽ còn bản cũ của nhánh hai
        git(w.root, "reset", "-q", "--hard", before)
        assert w.go(SAT[0]) == 1 and w.text("004") == "" and "chưa kể ý 005 ở nhánh hai. Chưa ghi gì" in said(capfd)
        git(w.root, "switch", "-q", "--detach", "hai")             # người dùng chọn ý 004: gỡ ý 005 ở nhánh hai trên GitHub
        (w.root / registry.IDEAS / "005.json").unlink()
        log = w.root / registry.LOG
        log.write_text("".join(ln for ln in log.read_text(encoding="utf-8").splitlines(True) if "ý 005: " not in ln), encoding="utf-8", newline="\n")
        w.push("hai")
        git(w.root, "switch", "-q", "main")
        assert w.go(SAT[0]) == 0 and len(w.rows("004")) == 1

    def test_a_rule_whose_code_broke_may_start_again(self, on, capfd):
        """Như `test_repaired_code_may_come_back_under_a_new_number`, đi tiếp tới dòng đầu của sổ."""
        w = on
        w.machine(w.text("004") + json.dumps({"closed": WEEK[0][0], "word": "CODE HỎNG", "contract": NEXT, "bars": {}}, ensure_ascii=False) + "\n", "004")
        edit(w.root / "strategy/y_moi.py", "min_move: float = 0.02", "min_move: float = 0.5")
        w.push()
        assert self.ask(w, "005", vn_data="yes") == 0
        commit(w.root)
        assert self.skip.cli(w, "approve", "005", "--words", "Duyệt") == 0
        w.push()
        assert w.go(SAT[0]) == 0 and len(w.rows("005")) == 1, said(capfd)

    def test_its_row_in_the_log_cannot_disappear(self, on, capfd):
        w = on
        log = w.root / registry.LOG
        log.write_text("".join(ln for ln in log.read_text(encoding="utf-8").splitlines(True) if "ý 004: " not in ln), encoding="utf-8")
        w.push()
        assert self.ask(w, "005", "strategy.y_002:FirstHour") == 1 and re.search("log.md.*ý 004", said(capfd))

    def test_its_row_on_a_branch_that_was_not_merged_is_found(self, w, monkeypatch, capfd):
        """Ý chạy thử được duyệt ở nhánh của một phiên AI; phiên sau làm ở nhánh khác nên quỹ ở đó đếm thiếu một lượt. Làm đúng lời báo là xong."""
        before = git(w.root, "rev-parse", "HEAD")
        self.skip.enrolled(w, monkeypatch, capfd)
        w.push("phien-ai")
        git(w.root, "reset", "-q", "--hard", before)
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0 and self.ask(w, "005", "strategy.y_002:FirstHour") == 1
        [how] = re.findall(r"log.md.*ý 004.*git (merge [\w/-]+)", said(capfd))
        git(w.root, how.split()[0], "-q", "--no-edit", how.split()[1])
        assert self.ask(w, "005", "strategy.y_002:FirstHour") == 1 and "log.md" not in said(capfd)

    def test_the_approver_hears_what_changed_since_it_began(self, on, capfd):
        """Như với ý đã khoá: máy chấm đổi gì từ đó tới nay, và lệnh của ý mới trùng với ý đang chạy tới đâu."""
        w = on
        with open(w.root / "utils/atomic_io.py", "a", encoding="utf-8") as h:
            h.write("# đổi máy chấm\n")
        (w.root / "strategy/y_khac.py").write_text(IDEA.replace("move = ", "move = 1 * 1 * "), encoding="utf-8")
        w.push()
        assert self.ask(w, "005", "strategy.y_khac:FirstHour") == 0, said(capfd)
        text = said(capfd)
        assert re.search("trùng ngày và chiều với ý 004", text) and "utils/atomic_io.py" in text


class TestASecondRun:
    """Chiến lược chạm trần sụt giảm thì bị khoá. Muốn mở lại phải qua một lượt chạy thử mới trên phiên mới, mỗi ý một lần (CLAUDE.md mục 5)."""
    SPEC = "strategy.y_001:FirstHour"

    @pytest.fixture
    def done(self, built, tmp_path, monkeypatch):
        """Ý 001 đã được XÁC NHẬN, đóng sổ ở tuần đầu."""
        w = World(built, tmp_path, monkeypatch, {3: 0.001, 5: 0.4, 8: 0.3})
        w.started()
        assert w.week(1) == 0 and w.rows()[-1]["word"] == "XÁC NHẬN"
        return w

    def begin(self, w, day=SAT[1], spec=SPEC, locked=None):
        """Người dùng xin mở lại tối `day`; chiến lược bị khoá sáng `locked`."""
        return forward.second(w.place, datetime.combine(day, time(20)), spec, datetime.combine(locked or day, time(10, 31)))

    def test_it_plays_new_sessions_with_the_same_code_and_the_same_rules(self, done, capfd):
        w, was = done, done.text()
        assert w.go(SAT[1], "--report", "001") == 0 and "strategy_switch" not in said(capfd)      # lượt đầu XÁC NHẬN thì chưa có gì để mở lại
        idea, rows = self.begin(w)
        assert idea == "001" and rows == w.rows("001-2") and len(rows) == 1 and w.text() == was
        assert rows[0]["start"] == WEEK[1][0] and rows[0].items() >= {k: w.rows()[0][k] for k in ("commit", "content", "alpha", "looks")}.items()
        tip = w.tip()
        assert self.begin(w) == (idea, rows) and w.tip() == tip    # gõ lại thì chỉ xem
        said(capfd)
        assert w.week(2) == 0
        text = said(capfd)
        assert re.search("Ý 001 “.+”, lượt chạy thử thứ hai: .*XÁC NHẬN, đã đóng sổ.*001-2-3.html", text, re.S)
        assert text.count("Người dùng mở lại được chiến lược") == 1                                # phiên AI thứ Bảy phải nhắn lại câu này
        assert [w.states("001-2")[d] for d in WEEK[1][:3]] == ["đã chơi"] * 3 and w.text() == was
        assert self.begin(w, SAT[2], locked=SAT[1])[1][-1]["word"] == "XÁC NHẬN"

    def test_a_look_that_did_not_confirm_opens_nothing(self, done, monkeypatch, capfd):
        w = done
        self.begin(w)
        monkeypatch.setattr(R, "child", w.quick(DULL))
        assert w.week(2) == w.week(3) == 0
        assert [r["word"] for r in w.rows("001-2") if "look" in r] == ["CHƯA", "CHƯA", "KHÔNG XÁC NHẬN"] and "strategy_switch" not in said(capfd)

    def test_a_session_cut_off_before_it_could_tell_the_user(self, done, capfd):
        """Sổ đã lên GitHub thì lệnh bị ngắt. Gõ lại chỉ thấy "đã đóng sổ" và lệnh xem lại: chính lệnh đó phải nói lại câu cho người dùng."""
        w = done
        self.begin(w), w.week(2), said(capfd)
        assert w.go(SAT[2]) == 0
        [again] = re.findall(r"python -m backtest\.exam (forward --report 001-2)", said(capfd))
        assert w.go(SAT[2], *again.split()[1:]) == 0 and said(capfd).count("Người dùng mở lại được chiến lược") == 1

    def test_each_strategy_has_its_own_run(self, built, tmp_path, monkeypatch):
        """Hai ý cùng được XÁC NHẬN: xin mở lại chiến lược nào thì đúng ý của chiến lược đó chạy lại."""
        w = World(built, tmp_path, monkeypatch, {3: 0.001})
        w.started("001", "002")
        assert w.week(1) == 0
        for i in ("001", "002"):
            assert self.begin(w, spec=f"strategy.y_{i}:FirstHour")[0] == i and len(w.rows(f"{i}-2")) == 1

    def test_the_first_line_is_remembered_at_once(self, done):
        """Dòng đầu vừa ghi mà nhánh bị đẩy đè, rồi máy này `git pull`: lần gõ sau vẫn phải biết, không được lặng lẽ bắt đầu lại từ một ngày khác."""
        w, ref = done, f"refs/heads/{forward.ARCHIVE}"
        old = w.tip()
        self.begin(w)
        git(w.bare, "update-ref", ref, old)
        git(w.root, "fetch", "-q", "origin", f"+{ref}:refs/remotes/origin/{forward.ARCHIVE}")
        with pytest.raises(lock.Tampered, match="đẩy đè"):
            self.begin(w, SAT[2])

    @pytest.mark.parametrize("today,locked,words", [
        (date(2027, 1, 1), date(2027, 5, 5), "ngày giờ.*Chưa ghi gì"),                     # hết pin: đồng hồ về đầu năm, kho nến mới tới 29/04
        (date(2027, 5, 4), date(2027, 5, 5), "ngày giờ.*Chưa ghi gì"),
        (date(2027, 5, 5), date(2027, 8, 5), "ngày giờ.*Chưa ghi gì"),                     # lúc khoá đồng hồ chạy nhanh ba tháng
        (date(2027, 11, 5), date(2027, 5, 5), "kho nến mới lưu tới 29/04/2027.*05/11/2027.*Chưa ghi gì"),
    ])
    def test_a_wrong_clock_does_not_use_up_the_only_run(self, done, today, locked, words):
        """Ngày bắt đầu lên GitHub rồi thì không sửa được, mà mỗi ý chỉ có một lượt: nghi đồng hồ sai thì phải dừng trước khi ghi."""
        w = done
        tip = w.tip()
        with pytest.raises(registry.NotAllowed, match=f"(?is){words}"):
            self.begin(w, today, locked=locked)
        assert w.tip() == tip
        assert self.begin(w, date(2027, 5, 5))[1][0]["start"] == "2027-05-06"               # sửa đồng hồ rồi thì vẫn còn nguyên lượt

    def test_a_long_holiday_is_not_a_wrong_clock(self, done):
        """Nến lưu mỗi thứ Bảy. Gặp kỳ nghỉ Tết thì kho nến cũ tới ba tuần là chuyện thường."""
        assert self.begin(done, date(2027, 5, 20))[1][0]["start"] == "2027-05-21"

    def test_each_run_keeps_its_own_reports(self, done, capfd):
        w = done
        self.begin(w), w.week(2)
        first, second = w.reports / "001-3.html", w.reports / "001-2-3.html"
        assert first.exists() and second.exists()
        first.unlink(), second.unlink()
        assert w.go(SAT[2], "--report", "001-2") == 0 and second.exists() and not first.exists()
        assert max(w.given[-1]) == WEEK[1][2]

    def test_it_uses_no_number_and_no_turn(self, done, capfd):
        """Vẫn là ý đó: sổ thứ hai không chiếm số, không chiếm lượt, và không che chữ của lượt đầu."""
        w = done
        there = R.branches(w.place)
        before = ledger.taken(ledger.books(w.place, there))
        self.begin(w)
        books = ledger.books(w.place, R.branches(w.place))
        assert {*books} == {"001", "001-2"} and ledger.taken(books) == before and before[1] == {"001": "XÁC NHẬN"}
        assert re.search("chạy thử từ 26/04.*XÁC NHẬN.*lượt thứ hai: chạy thử từ 03/05", TestStatus().list(w, capfd)["001"])

    @pytest.mark.parametrize("ps,fault,words", [
        (None, None, "không có sổ chạy thử"),
        (DULL, None, "Ý 001 chưa.*còn 1 phiên"),
        ({3: 0.5, 5: 0.5, 8: 0.5}, None, "Ý 001 chưa.*; KHÔNG XÁC NHẬN"),
        ({3: 0.001}, WEEK[0][1], "Ý 001 chưa.*CODE HỎNG"),
    ])
    def test_only_a_confirmed_idea_gets_one(self, built, tmp_path, monkeypatch, ps, fault, words):
        w = World(built, tmp_path, monkeypatch)
        monkeypatch.setattr(R, "child", w.quick(ps or DULL, fault=fault))
        if ps is None:
            w.save(FRI[0])
        else:
            w.started()
            for i in (1, 2, 3)[:3 if "KHÔNG" in words else 1]:
                assert w.week(i) == 0
        tip = w.tip()
        with pytest.raises(registry.NotAllowed, match=words):
            self.begin(w, SAT[3])
        assert w.tip() == tip and w.text("001-2") == ""

    def test_the_bot_must_run_the_code_that_was_confirmed(self, done):
        """Lượt mới chơi bằng code đã đóng băng. Code bot đang chạy đã sửa thì chữ của lượt đó không nói gì về nó."""
        w = done
        edit(w.root / "strategy/y_001.py", _SIDE, _SIDE + "        side = side * 1\n")
        w.push()
        with pytest.raises(registry.NotAllowed, match="strategy/y_001.py.*khác bản đã được XÁC NHẬN"):
            self.begin(w)
        assert w.text("001-2") == ""

    def test_a_run_that_began_before_the_lock_proves_nothing(self, done):
        """Khoá lần nữa sau khi lượt đó đã bắt đầu: đó không phải phiên mới, và ý đã hết lượt."""
        w = done
        self.begin(w), w.week(2)
        with pytest.raises(registry.NotAllowed, match="bắt đầu từ 03/05/2027.*trước.*khoá.*một lần"):
            self.begin(w, SAT[2], locked=date(2027, 5, 3))

    def test_nothing_begins_on_a_damaged_ledger(self, done, capfd):
        w, was = done, done.text()
        w.meddle(was.replace("XÁC NHẬN", "CHƯA"))
        with pytest.raises(lock.Tampered, match="forward/001.jsonl"):
            self.begin(w)
        w.meddle(was)
        self.begin(w)
        w.meddle("", "001-2")                                      # sổ thứ hai bị xoá: máy đã ghi nó nên không có chuyện bắt đầu lại
        with pytest.raises(lock.Tampered, match="forward/001-2.jsonl.*đã bị xoá"):
            self.begin(w)
        said(capfd)
        assert w.week(2) == 1 and "forward/001-2.jsonl" in said(capfd)
        assert "forward/001-2.jsonl" in TestStatus().list(w, capfd, 1)["001"]

    def test_an_idea_without_an_exam_goes_on_with_the_copy_of_its_code(self, w, monkeypatch, capfd):
        skip = TestIdeasThatSkipTheExam()
        skip.running(w, monkeypatch, capfd)
        monkeypatch.setattr(R, "child", w.quick({3: 0.0001}))
        assert w.week(1) == 0 and w.rows("004")[-1]["word"] == "XÁC NHẬN"
        log = lambda: git(w.bare, "log", "--format=%s", forward.ARCHIVE).splitlines()
        kept = [x for x in log() if x.startswith("Giữ lại code")]
        idea, rows = self.begin(w, spec="strategy.y_moi:FirstHour")
        assert idea == "004" and rows[0]["commit"] == w.rows("004")[0]["commit"] and [x for x in log() if x.startswith("Giữ lại code")] == kept

    def test_from_the_lock_to_the_reopening(self, done, capfd):
        """Đúng các lệnh người dùng gõ trên máy chạy bot, từ lúc bị khoá."""
        w, bot = done, Bot(done.tmp, capfd)
        StrategyFile(bot.state, self.SPEC, "paper").switch_on(datetime(2027, 1, 4, 18), None)
        bot.locked(self.SPEC)
        ask = lambda day: bot.type("reopen", self.SPEC, now=datetime.combine(day, time(20)), place=w.place)
        code, text = ask(SAT[1])
        assert code == 1 and "lượt chạy thử thứ hai: đếm từ phiên 03/05/2027" in text and "Chưa mở lại được" in text and "còn 3 phiên" in text
        assert len(w.rows("001-2")) == 1 and bot.total(self.SPEC).locked
        assert w.week(2) == 0
        [line] = [x for x in said(capfd).splitlines() if "Người dùng mở lại được" in x]
        exe, script, *args = line.split(" gõ ")[1].split()             # câu mà phiên AI nhắn lại phải gõ được đúng như thế trên máy Windows
        assert exe == r".venv\Scripts\python.exe" and (REPO / script.replace("\\", "/")).is_file()
        code, text = bot.type(*args, now=datetime.combine(SAT[2], time(20)), place=w.place)
        assert code == 0 and "Đã mở khoá" in text and not bot.total(self.SPEC).locked and bot.total(self.SPEC).net == 0

    def test_the_weekly_command_never_begins_one(self, done):
        """Chỉ người dùng xin mở lại mới bắt đầu được lượt thứ hai."""
        w = done
        assert w.week(2) == 0 and w.text("001-2") == ""

    def test_with_the_real_player(self, real):
        w = real
        w.started()
        assert w.week(1) == w.week(2) == 0 and w.rows()[-1]["word"] == "XÁC NHẬN"
        self.begin(w, SAT[2])
        assert w.week(3) == 0 and [r["look"] for r in w.rows("001-2") if "look" in r] == [3, 5]
        assert w.states("001-2")[WEEK[2][0]] == "đã chơi"


class TestStatus:
    def list(self, w, capfd, code=0, day=SAT[1]):
        said(capfd)
        assert cli.main(["list"], place=w.place, now=datetime.combine(day, time(9))) == code
        return {ln[:3]: ln for ln in said(capfd).splitlines()}

    def test_list_shows_how_far_each_run_is(self, w, capfd):
        w.started("001", "002")
        w.week(1, "--gone", WEEK[0][0], skip=[f"{NEXT}/{WEEK[0][0]}.parquet"])
        line = self.list(w, capfd)["001"]
        assert DAT in line and "chạy thử" in line and "3 phiên" in line and "còn 2 phiên tới lần nhìn sau 5 phiên, 5 tới lần sau 8" in line
        assert line.endswith("sổ ghi tới phiên 29/04/2027")

    def test_a_run_that_stopped_moving_is_named(self, w, capfd):
        """Không ai gõ lệnh, hay tuần nào lệnh cũng dừng vì một lỗi: tin phải nói ra, không để người đọc tự so ngày. Tuần đang chạy thì chưa tính."""
        w.started()
        stuck, sunday = "; chạy thử đang kẹt, chưa ghi phiên ", timedelta(days=1)
        w.holidays(*WEEK[0])                                                                        # sau dòng đầu mới biết cả tuần đó nghỉ: không có gì để ghi
        assert stuck not in self.list(w, capfd, day=SAT[1] + sunday)["001"]
        w.holidays()
        assert stuck not in self.list(w, capfd, day=SAT[1])["001"]                                  # sáng thứ Bảy, có thể chưa ai gõ lệnh
        assert self.list(w, capfd, 1, SAT[1] + sunday)["001"].endswith(f"{stuck}26/04/2027")
        w.week(1)
        assert stuck not in self.list(w, capfd, day=SAT[1] + sunday)["001"]                         # ghi tới thứ Năm là đủ: thứ Sáu 30/04 nghỉ
        assert stuck not in self.list(w, capfd, day=SAT[2])["001"]
        assert self.list(w, capfd, 1, SAT[2] + sunday)["001"].endswith(f"sổ ghi tới phiên 29/04/2027{stuck}03/05/2027")

    def test_an_idea_that_should_be_running_is_named(self, w, capfd):
        """Mỗi tuần chưa có dòng đầu là mất hẳn năm phiên."""
        w.pass_exam("001")
        w.save(FRI[0])
        assert self.list(w, capfd)["001"].endswith(f": {DAT}; chưa bắt đầu chạy thử")
        w.pull()
        w.meddle("không phải sổ")
        assert "chưa bắt đầu" not in (line := self.list(w, capfd, 1)["001"]) and "forward/001.jsonl" in line    # đã có gì đó ở đấy: xem lời báo về sổ

    def test_the_last_session_is_only_said_while_it_means_something(self, built, tmp_path, monkeypatch, capfd):
        """Sổ mới có dòng đầu thì chưa ghi phiên nào; sổ đã đóng thì không ghi thêm nữa."""
        w = World(built, tmp_path, monkeypatch, {3: 0.001, 5: 0.4, 8: 0.3})
        w.started()
        assert "đã chơi 0 phiên" in (line := self.list(w, capfd)["001"]) and "ghi tới" not in line
        w.week(1)
        assert "đã đóng sổ" in (line := self.list(w, capfd, day=SAT[4])["001"]) and "ghi tới" not in line and "kẹt" not in line

    def test_ideas_of_other_branches_are_shown_too(self, w, monkeypatch, capfd):
        before, skip = git(w.root, "rev-parse", "HEAD"), TestIdeasThatSkipTheExam()
        skip.enrolled(w, monkeypatch, capfd)
        w.push("phien-ai")
        git(w.root, "reset", "-q", "--hard", before)
        lines = self.list(w, capfd)
        assert re.search(r"Ý mẫu.*\(nhánh phien-ai\): đã duyệt, không phải thi; chưa bắt đầu chạy thử$", lines["004"])
        assert lines["Quỹ"] == (quota := "Quỹ: đã dùng 3/24 lượt, chưa kể ý 004 ở nhánh phien-ai.")
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0
        lines = self.list(w, capfd)
        assert "chạy thử từ 26/04/2027" in lines["004"] and lines["Quỹ"] == quota          # dòng trừ quỹ của nó cũng nằm ở nhánh kia

    def test_the_quota_line_still_names_it_when_that_branch_is_gone(self, w, monkeypatch, capfd):
        before, skip = git(w.root, "rev-parse", "HEAD"), TestIdeasThatSkipTheExam()
        skip.running(w, monkeypatch, capfd, "phien-ai")
        git(w.root, "reset", "-q", "--hard", before)
        git(w.bare, "update-ref", "-d", "refs/heads/phien-ai")
        lines = self.list(w, capfd)
        assert "không còn hồ sơ trên nhánh nào" in lines["004"]
        [show] = re.findall(r"đã dùng 3/24 lượt, chưa kể ý 004: không nhánh nào còn dòng lần thử của nó, chép lại từ git (show \w+:research/log.md)\.$", lines["Quỹ"])
        [row] = [ln for ln in git(w.root, *show.split()).splitlines() if "| Phòng thi ý 004: " in ln]
        with open(w.root / registry.LOG, "a", encoding="utf-8", newline="\n") as h:
            h.write(row + "\n")
        assert self.list(w, capfd)["Quỹ"] == "Quỹ: đã dùng 4/24 lượt."

    def test_trials_logged_on_other_branches_are_mentioned(self, w, monkeypatch, capfd):
        """Mọi lần thử mới đều trừ vào quỹ (CLAUDE.md mục 6b), kể cả của một phiên nghiên cứu khác chưa gộp về đây."""
        before, log = git(w.root, "rev-parse", "HEAD"), w.root / registry.LOG

        def add(row, branch):
            log.write_text(log.read_text(encoding="utf-8") + row + "\n", encoding="utf-8", newline="\n")
            w.push(branch)
        add("| 2027-04-20 | Giữ qua đêm — cấu hình #19 | chưa chạy |", "nghien-cuu")
        assert self.list(w, capfd)["Quỹ"] == "Quỹ: đã dùng 4/24 lượt."                                # đứng ngay ở nhánh đó
        add("| 2027-04-21 | Cặp hợp đồng — cấu hình #20 | chưa chạy |", "nghien-cuu-2")               # đi tiếp từ nhánh trước: mỗi lần thử chỉ kể một lần
        git(w.root, "reset", "-q", "--hard", before)
        assert self.list(w, capfd)["Quỹ"] == "Quỹ: đã dùng 3/24 lượt, chưa kể 2 lần thử ở nhánh nghien-cuu-2."
        TestIdeasThatSkipTheExam().enrolled(w, monkeypatch, capfd)
        w.push("phien-ai")
        git(w.root, "reset", "-q", "--hard", before)
        assert self.list(w, capfd)["Quỹ"] == "Quỹ: đã dùng 3/24 lượt, chưa kể 2 lần thử ở nhánh nghien-cuu-2, ý 004 ở nhánh phien-ai."
        add("| 2027-04-20 | Giữ qua đêm — cấu hình #16 | đã chạy, không đạt |", "main")               # đánh số lại, điền kết quả rồi thì vẫn là lần thử đó
        assert self.list(w, capfd)["Quỹ"] == "Quỹ: đã dùng 4/24 lượt, chưa kể 1 lần thử ở nhánh nghien-cuu-2, ý 004 ở nhánh phien-ai."

    def test_an_approved_idea_registered_again_elsewhere_has_still_used_its_turn(self, w, monkeypatch, capfd):
        """Tháng sau thêm file chiến lược nên ý đã duyệt phải đăng ký lại: hồ sơ quay về `chờ duyệt`, còn lượt thì đã trừ từ lời duyệt trước."""
        before, skip = git(w.root, "rev-parse", "HEAD"), TestIdeasThatSkipTheExam()
        skip.enrolled(w, monkeypatch, capfd)
        w.push("phien-ai")
        assert skip.cli(w, "register", "004", "--strategy", "strategy.y_moi:FirstHour", *asked(vn_data="yes")) == 0
        w.push("phien-ai")
        git(w.root, "reset", "-q", "--hard", before)
        lines = self.list(w, capfd)
        assert lines["004"].endswith("(nhánh phien-ai): chờ duyệt") and lines["Quỹ"] == "Quỹ: đã dùng 3/24 lượt, chưa kể ý 004 ở nhánh phien-ai."

    def test_an_idea_counted_twice_is_said(self, w, monkeypatch, capfd):
        skip = TestIdeasThatSkipTheExam()
        skip.enrolled(w, monkeypatch, capfd)
        skip.twice(w)
        w.push()
        assert self.list(w, capfd, 1)["Quỹ"] == "Quỹ: đã dùng 5/24 lượt. research/log.md có 2 dòng lần thử của ý 004, mỗi dòng trừ một lượt: xoá bớt, " \
                                                "chỉ giữ một dòng."

    def replaced(self, w, monkeypatch, capfd, approved=True):
        """Ý 004 ở nhánh thang-1, rồi ở thang-2 một bản khác thay vào đúng số đó. Trả về commit của thang-1."""
        skip = TestIdeasThatSkipTheExam()
        if approved:
            skip.enrolled(w, monkeypatch, capfd)
        else:
            monkeypatch.setattr(R, "measure", lambda *a, **k: dict(YARD))
            assert skip.cli(w, "register", "004", "--strategy", "strategy.y_moi:FirstHour", *asked(vn_data="yes")) == 0
        w.push("thang-1")
        old = git(w.root, "rev-parse", "HEAD")
        assert skip.cli(w, "register", "004", "--strategy", "strategy.y_moi:FirstHour", *asked(title="Ý thay", vn_data="yes")) == 0
        w.push("thang-2")
        return old

    @pytest.mark.parametrize("approved", [True, False])
    def test_a_machine_on_an_old_branch_shows_the_version_that_replaced_its_own(self, w, monkeypatch, capfd, approved):
        """Laptop gửi tin tháng còn đứng ở nhánh tháng trước: bản ở đó đã bị thay, nói theo nó là sai cả tên ý lẫn trạng thái."""
        old = self.replaced(w, monkeypatch, capfd, approved)
        git(w.root, "reset", "-q", "--hard", old)
        assert self.list(w, capfd)["004"] == "004  Ý thay (nhánh thang-2): chờ duyệt"

    def test_what_is_locked_is_shown_whatever_was_registered_after_it(self, w, monkeypatch, capfd):
        """Bản thay đẩy lên sau lúc khoá thì không thay được gì nữa."""
        old, new = self.replaced(w, monkeypatch, capfd), git(w.root, "rev-parse", "HEAD")
        git(w.root, "reset", "-q", "--hard", old)
        w.pass_exam("004", KHONG)
        assert self.list(w, capfd)["004"] == f"004  Ý mẫu: {KHONG}"
        git(w.root, "reset", "-q", "--hard", new)
        assert "KHÁC bản đã khoá" in self.list(w, capfd)["004"]
        git(w.root, "reset", "-q", "--hard", f"{old}~2")               # nhánh chưa từng có hồ sơ này
        assert self.list(w, capfd)["004"] == f"004  Ý mẫu (nhánh thang-1): {KHONG}"

    def test_an_idea_waiting_on_another_branch_has_used_nothing_yet(self, w, monkeypatch, capfd):
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(YARD))
        before = git(w.root, "rev-parse", "HEAD")
        assert TestIdeasThatSkipTheExam().cli(w, "register", "004", "--strategy", "strategy.y_moi:FirstHour", *asked()) == 0
        w.push("phien-ai")
        git(w.root, "reset", "-q", "--hard", before)
        lines = self.list(w, capfd)
        assert lines["004"].endswith(" (nhánh phien-ai): chờ duyệt") and lines["Quỹ"] == "Quỹ: đã dùng 3/24 lượt."

    def test_an_approval_that_is_only_on_another_branch_is_seen(self, w, monkeypatch, capfd):
        """Laptop vừa đăng ký và đẩy lên, phiên AI ghi lời duyệt ở nhánh của nó: hồ sơ ở đây vẫn là bản chưa duyệt."""
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(YARD))
        skip = TestIdeasThatSkipTheExam()
        assert skip.cli(w, "register", "004", "--strategy", "strategy.y_moi:FirstHour", *asked()) == 0
        w.push()
        assert re.fullmatch("004  Ý mẫu[^()]*: chờ duyệt", self.list(w, capfd)["004"])     # bản y hệt trên GitHub cũng chưa duyệt: không phải của nhánh khác
        assert skip.cli(w, "approve", "004", "--words", "Duyệt") == 0
        w.push("duyet")
        git(w.root, "reset", "-q", "--hard", "HEAD~1")
        lines = self.list(w, capfd)
        assert lines["004"].endswith(" (nhánh duyet): đã duyệt, chưa thi")
        assert lines["Quỹ"] == "Quỹ: đã dùng 3/24 lượt, chưa kể ý 004 ở nhánh duyet."

    def test_another_record_approved_under_the_same_number_is_not_this_one(self, w, monkeypatch, capfd):
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(YARD))
        before, skip = git(w.root, "rev-parse", "HEAD"), TestIdeasThatSkipTheExam()
        skip.enrolled(w, monkeypatch, capfd)
        w.push("phien-ai")
        git(w.root, "reset", "-q", "--hard", before)
        assert skip.cli(w, "register", "004", "--strategy", "strategy.y_moi:FirstHour", *asked(title="Ý khác")) == 0
        lines = self.list(w, capfd)
        assert lines["004"] == "004  Ý khác: chờ duyệt"
        assert lines["Quỹ"] == "Quỹ: đã dùng 3/24 lượt, chưa kể ý 004 ở nhánh phien-ai."       # số đó đã mất một lượt, dù là cho bản kia

    def test_a_damaged_ledger_alone_is_trouble_too(self, w, capfd):
        w.started()
        w.meddle("không phải sổ")
        assert "forward/001.jsonl" in self.list(w, capfd, 1)["001"]

    def test_a_damaged_record_alone_is_trouble_too(self, w, capfd):
        """Và không che mất việc ý đó đang chạy thử tới đâu."""
        w.started("002")
        (w.root / registry.IDEAS / "002.json").write_text("{", encoding="utf-8")
        w.push()
        lines = self.list(w, capfd, 1)
        assert re.search("002.json.*; chạy thử từ", lines["002"]) and "đã duyệt, chưa thi" in lines["003"]

    def test_one_damaged_ledger_or_record_does_not_hide_the_rest(self, w, capfd):
        w.started("001", "002")
        w.meddle("không phải sổ", "001")
        (w.root / registry.IDEAS / "003.json").write_text("{", encoding="utf-8")
        w.push()
        lines = self.list(w, capfd, 1)
        assert "forward/001.jsonl" in lines["001"] and "chạy thử từ" in lines["002"] and "003.json" in lines["003"]

    def test_progress_counts_what_the_monthly_message_needs(self, w):
        w.started()
        w.week(1, "--gone", WEEK[0][0], skip=[f"{NEXT}/{WEEK[0][0]}.parquet"])
        assert ledger.progress(w.rows()) == {"start": "2027-04-26", "played": 3, "trades": 3, "missing": 1, "short": 0, "left": {5: 2, 8: 5},
                                             "word": None, "last": WEEK[0][3]}


def test_the_words_in_the_plain_text_of_the_law():
    """α và mốc nhìn là con số người dùng đã duyệt: 120 / 240 / 480 phiên, mỗi lần 0,1/3."""
    assert RULES.looks == (120, 240, 480) and TEXT["vn_data"] == "no"
