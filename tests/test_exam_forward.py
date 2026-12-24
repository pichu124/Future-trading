"""Chạy thử trên phiên mới: phát lại phiên thật sau giờ, sổ chỉ ghi thêm trên nhánh lưu nến, ba lần nhìn. Kho git cục bộ, nến giả; không đụng GitHub."""
import hashlib
import json
import re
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
from tests.exam_idea import FirstHour
from tests.exam_tools import IDEA, edit, local, small_tree
from tests.test_exam_run import LOG, TEXT, YARD, asked, commit, enrol, git

# 30/04 là ngày nghỉ duy nhất trong các tuần của test; chín ngày cuối năm chỉ để lịch 2027 trông như đã khai đủ
OFF = [date(2027, 4, 30), *(date(2027, 12, d) for d in (1, 2, 3, 6, 7, 8, 9, 10, 13))]
CAL = TradingCalendar.from_dates(OFF)
LOOKS = (3, 5, 8)
# thứ Sáu cuối tuần đã lưu nến, thứ Bảy chạy lệnh
FRI = [date(2027, 4, 23) + timedelta(weeks=i) for i in range(5)]
SAT = [d + timedelta(days=1) for d in FRI]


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

    def quick(self, ps, looks=LOOKS):
        """Thay tiến trình chấm cho nhanh: đủ 10 phiên trước đó thì mỗi phiên một lệnh, hash là của đúng những nến được đưa vào."""
        def child(tree, mode, job, out, **kw):
            assert mode == "forward"
            job, by = json.loads(Path(job).read_text(encoding="utf-8")), {}
            idea = job["idea"]
            assert job["bars"] == sorted(job["bars"], key=lambda row: (row[1], row[0]))
            for row in job["bars"]:
                by.setdefault(row[1][:10], []).append(row)
            self.given.append(by)
            self.trees.append({f: (Path(tree) / f).read_text(encoding="utf-8") for f in ("config/holidays.yaml", f"strategy/y_{idea}.py")
                               if (Path(tree) / f).is_file()})
            got = [{"day": d, "ready": i >= 10, "trades": 1, "hash": hashlib.sha256(repr(by[d]).encode()).hexdigest()[:16]}
                   for i, d in enumerate(sorted(by)) if d >= job["start"]]
            played = [x for x in got if x["ready"]]
            seen = [{"after": n, "day": played[n - 1]["day"], "p": ps[n], "net_adr": 1.5, "trades": n} for n in looks if len(played) >= n]
            for x in seen:
                (Path(out) / f"{x['after']}.html").write_text(f"báo cáo {x['after']}", encoding="utf-8")
            return 0, json.dumps({"history": 10, "alpha": 0.1 / 3, "looks": looks, "days": got, "seen": seen, "fault": None})
        return child

    def pass_exam(self, idea, word=DAT):
        note = {"content": registry.content_hash(registry.load(self.root, idea)), "python": R.PYTHON, "frame": 600}
        sha = lock.acquire(self.place, idea, head := git(self.root, "rev-parse", "HEAD"), note)
        lock.publish(self.place, idea, sha, word)
        return head

    # ---- nhánh lưu nến
    def tip(self):
        return git(self.bare, "rev-parse", "--verify", "-q", forward.ARCHIVE)

    def pull(self):
        """Bước 1 của docs/ssi_archive.md: bản chép theo kịp nhánh trên GitHub."""
        if git(self.saved, "ls-remote", "--heads", "origin", forward.ARCHIVE):
            git(self.saved, "fetch", "-q", "origin", forward.ARCHIVE)
            git(self.saved, "reset", "-q", "--hard", "FETCH_HEAD")

    def push_bars(self, day, at="16:00:00", push=True):
        self.monkeypatch.setenv("GIT_COMMITTER_DATE", f"{day}T{at}+07:00")
        commit(self.saved)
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
        there = git(self.bare, "ls-tree", "--name-only", forward.ARCHIVE, "--", name) if git(self.bare, "branch", "--list", forward.ARCHIVE) else ""
        return git(self.bare, "show", f"{forward.ARCHIVE}:{name}") + "\n" if there else ""

    def rows(self, idea="001"):
        return [json.loads(ln) for ln in self.text(idea).splitlines()]

    def states(self, idea="001"):
        return {r["day"]: r["state"] for r in self.rows(idea) if "state" in r}

    def meddle(self, text, idea="001"):
        """Có người sửa sổ bằng tay trên nhánh lưu nến rồi đẩy lên; `text` = "" là xoá."""
        self.pull()
        f = self.saved / registry.FORWARD / f"{idea}.jsonl"
        f.parent.mkdir(exist_ok=True)
        f.write_text(text, encoding="utf-8", newline="\n") if text else f.unlink()
        self.push_bars(FRI[0])

    def forge(self, idea="001", **change):
        """Dòng đầu giả nằm sẵn trên nhánh trước khi máy kịp ghi: như dòng thật, chỉ khác `change`."""
        head = {**self.rows(idea)[0], **change}
        git(self.saved, "push", "-qf", "origin", f"HEAD:refs/heads/{forward.ARCHIVE}")      # `saved` còn ở bản trước khi có sổ
        self.meddle(json.dumps(head, ensure_ascii=False) + "\n", idea)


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

    def test_the_archive_branch_must_be_there(self, w, capfd):
        w.pass_exam("001")
        assert w.go(SAT[0]) == 1 and forward.ARCHIVE in said(capfd) and git(w.bare, "branch", "--list", forward.ARCHIVE) == ""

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
        assert w.go(SAT[1]) == 1 and re.search(rf"{WEEK[0][1]} \(.*trước khi hết phiên: xoá nó rồi tải lại", said(capfd)) and len(w.rows()) == 1
        w.save(FRI[1], again=[f"{NEXT}/{WEEK[0][1]}.parquet"])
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
        shutil.rmtree(w.root)
        git(w.tmp, "-c", "protocol.file.allow=always", "clone", "-q", "--depth", "1", "--no-single-branch", w.bare.as_uri(), w.root)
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
        assert lost[:-8] in text and "--gone" in text and "holidays.yaml" in text and len(w.rows()) == 1
        assert w.week(1) == 0 and set(w.states()[d] for d in WEEK[0]) == {"đã chơi"}

    def test_a_session_that_is_gone_for_good_is_not_a_session_without_trades(self, w, capfd):
        w.started()
        lost = f"{NEXT}/{WEEK[0][1]}.parquet"
        assert w.week(1, "--gone", skip=[lost]) == 0
        assert w.states()[WEEK[0][1]] == "thiếu dữ liệu" and "thiếu dữ liệu 1 phiên" in said(capfd)
        row = next(r for r in w.rows() if r.get("day") == WEEK[0][1])
        assert "trades" not in row and WEEK[0][1] not in w.given[-1]
        assert [r["day"] for r in w.rows() if "look" in r] == [WEEK[0][3]]      # lần nhìn đầu sau ba phiên ĐÃ CHƠI
        was = w.rows()
        assert w.week(2) == 0                                       # file tới muộn: nhánh lưu nến giờ có nó
        assert w.rows()[:len(was)] == was and WEEK[0][1] not in w.given[-1]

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
        assert w.week(1, "--gone", skip=self.BOTH) == 0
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
        assert w.go(date(2027, 5, 18), "--gone", at=time(16)) == 0 and w.states()["2027-05-18"] == "thiếu dữ liệu"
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

    def test_a_closed_ledger_is_never_played_again(self, built, tmp_path, monkeypatch):
        w = World(built, tmp_path, monkeypatch, {3: 0.001})
        w.started()
        w.week(1)
        was, n = w.text(), len(w.given)
        assert w.week(2) == 0 and w.text() == was and len(w.given) == n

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
    """Sổ nằm trên nhánh lưu nến của GitHub, máy tự ghi. Bản nào lên đó trước là bản đúng; ai sửa, xoá hay chèn gì vào sau đều bị thấy."""

    @pytest.mark.parametrize("how", ["dòng cuối", "bớt dòng cuối", "dòng đầu sớm hơn", "làm lại dài hơn", "xoá", "cụt", "rác"])
    def test_what_was_published_first_stays_true(self, w, capfd, how):
        w.started()
        w.week(1)
        text, good = w.text(), w.tip()
        lines = text.splitlines(True)
        w.meddle({"dòng cuối": "".join(lines[:-1]) + lines[-1].replace('"trades": 1', '"trades": 0'),
                  "bớt dòng cuối": "".join(lines[:-1]), "dòng đầu sớm hơn": lines[0].replace("2027-04-26", "2027-04-19") + "".join(lines[1:]),
                  "làm lại dài hơn": lines[0].replace("2027-04-26", "2027-04-19") + "".join(lines[1:]) + lines[-1],
                  "xoá": "", "cụt": text[:-30], "rác": "không phải sổ"}[how])
        was = w.tip()
        assert w.go(SAT[1]) == 1 and w.tip() == was
        [back] = re.findall(rf"git checkout ({good[:12]}) -- (forward/001.jsonl)", said(capfd))
        w.pull()
        git(w.saved, "checkout", "-q", *back[:1], "--", back[1])    # làm đúng lời báo là chạy tiếp được
        w.push_bars(FRI[1])
        assert w.text() == text and w.week(2) == 0 and w.text().startswith(text) and len(w.states()) == 15 + 8

    def test_a_first_line_cannot_be_exchanged_before_the_first_session_either(self, w, capfd):
        """Lúc này sổ mới có đúng một dòng, chưa bản nào dài hơn để so."""
        w.started()
        w.meddle(w.text().replace("2027-04-26", "2027-04-19"))
        was = w.tip()
        assert w.week(1) == 1 and "git checkout" in said(capfd) and len(w.rows()) == 1 and git(w.bare, "merge-base", was, w.tip()) == was

    def test_a_ledger_put_together_by_a_merge_is_read_too(self, w):
        """Gộp tay hai nhánh thì có bản sổ chỉ nằm trong chính commit gộp, `git log` không kể ra."""
        w.started()
        first = w.text()
        w.week(1)
        w.pull()
        text = w.text()
        for name, body in (("mot", first), ("hai", first + "\n")):
            git(w.saved, "checkout", "-q", "-B", name, "HEAD~1" if name == "mot" else "mot~1")
            (w.saved / "ghi.txt").write_text(name, encoding="utf-8")
            (w.saved / registry.FORWARD / "001.jsonl").write_text(body, encoding="utf-8", newline="\n")
            commit(w.saved)
        git(w.saved, "merge", "-q", "--no-commit", "-s", "ours", "mot")
        (w.saved / registry.FORWARD / "001.jsonl").write_text(text, encoding="utf-8", newline="\n")
        commit(w.saved)
        git(w.saved, "push", "-qf", "origin", f"HEAD:refs/heads/{forward.ARCHIVE}")
        w.add_bars(FRI[1])
        w.push_bars(FRI[1])
        assert w.go(SAT[1]) == 0 and w.text() == text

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

    def test_an_editor_that_drops_the_last_line_break_does_no_harm(self, w):
        w.started()
        w.week(1)
        was = w.rows()
        w.meddle(w.text().rstrip("\n"))
        assert w.week(2) == 0 and w.rows()[:len(was)] == was and len(w.states()) == 15 + 8

    def test_a_row_added_by_hand_is_found_by_playing_again(self, w, capfd):
        """Nối thêm một dòng thì sổ trông vẫn như máy ghi, nên tuần nào cũng tính lại cả sổ."""
        w.started()
        w.save(date(2027, 4, 26))
        w.go(date(2027, 4, 26), at=time(16))
        w.save(FRI[1])
        sha = git(w.bare, "rev-parse", f"{forward.ARCHIVE}:{forward.BARS}/{NEXT}/{WEEK[0][1]}.parquet")
        w.meddle(w.text() + json.dumps({**w.rows()[-1], "day": WEEK[0][1], "trades": 0, "bars": {NEXT: sha}}, ensure_ascii=False) + "\n")
        was = w.text()
        assert w.go(SAT[1]) == 1 and re.search(r"27/04/2027.*trades", said(capfd)) and w.text() == was

    @pytest.mark.parametrize("change", [{"alpha": 0.5}, {"looks": [2, 5, 8]}, {"content": "ab"}])
    def test_the_first_line_is_worked_out_again_too(self, w, capfd, change):
        """α, mốc nhìn, dấu hồ sơ: chỉ ngày bắt đầu là do sổ nói, và ngày đó đã được GitHub giữ."""
        w.started()
        w.forge(**change)
        assert w.week(1) == 1 and re.search(f"tính lại dòng đầu ra khác sổ ở {[*change][0]}", said(capfd)) and len(w.rows()) == 1

    def test_a_first_line_cannot_open_the_reserved_sessions(self, w, capfd):
        w.started()
        w.forge(start="2027-03-29", **{"from": "2027-03-22"})
        assert w.week(1) == 1 and "để dành" in said(capfd) and len(w.rows()) == 1 and w.given == [{}]

    def test_a_first_line_that_names_another_commit_than_the_lock_is_refused(self, w, capfd):
        w.started()
        edit(w.root / "strategy/y_001.py", "min_move: float = 0.02", "min_move: float = 0.5")
        w.push()
        w.forge(commit=git(w.root, "rev-parse", "HEAD"))
        assert w.week(1) == 1 and re.search("001.*khoá", said(capfd)) and len(w.rows()) == 1

    def test_a_ledger_without_an_idea_is_not_forgotten(self, w, capfd):
        w.started()
        w.meddle(w.text(), "009")
        said(capfd)
        assert w.week(1) == 1 and "009" in said(capfd) and len(w.states()) == 15 + 4        # và không cản ý 001

    def test_an_archive_that_was_rewritten_is_noticed(self, w, capfd):
        w.started()
        w.week(1)
        w.pull()
        git(w.saved, "checkout", "-q", "--orphan", "moi")
        (w.saved / forward.BARS / NEXT / f"{WEEK[0][0]}.parquet").unlink()
        w.add_bars(FRI[2], d0426=lambda df: df.assign(low=df["low"] - 0.1))
        w.push_bars(FRI[2], push=False)
        git(w.saved, "push", "-qf", "origin", f"HEAD:refs/heads/{forward.ARCHIVE}")
        was = w.text()
        assert w.go(SAT[2]) == 1 and re.search(r"26/04/2027.*nhánh", said(capfd)) and w.text() == was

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
        assert w.go(SAT[1]) == 1 and "gõ lại" in said(capfd) and w.tip() == was and waits == [2.0, 4.0, 8.0]      # lỗi mạng thì thử lại thưa dần
        hook.unlink()
        assert w.go(SAT[1]) == 0 and len(w.states()) == 15 + 4 and (w.reports / "001-3.html").is_file()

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
        assert w.week(1) == 1 and re.search("forward/002.jsonl.*chưa từng có bản nào đọc được: xoá", said(capfd)) and len(w.states()) == 15 + 4
        w.meddle("", "002")
        assert w.week(2) == 0 and len(w.states()) == 15 + 8

    def test_a_ledger_under_the_wrong_number_is_named(self, w, capfd):
        w.started()
        w.meddle(w.text(), "009")
        said(capfd)
        assert w.week(1) == 1 and re.search("forward/009.jsonl.*không có hồ sơ ý 009: sổ đặt nhầm tên", said(capfd))
        assert len(w.states()) == 15 + 4 and len(w.rows("009")) == 1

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
        shutil.rmtree(w.root)
        git(w.tmp, "clone", "-q", "--no-tags", w.bare, w.root)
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
        assert w.go(SAT[1], "--gone") == 0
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
        assert first["alpha"] == pytest.approx(0.1 / 39 / 3) and first["commit"] == git(w.root, "rev-parse", "HEAD")
        assert w.week(1) == 0 and w.states("004")[WEEK[0][0]] == "đã chơi"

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
        assert w.go(SAT[0]) == 0 and w.rows("004")[0]["commit"] == head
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
        shutil.rmtree(w.root)
        git(w.tmp, "clone", "-q", w.bare, w.root)
        assert w.week(1) == 0 and len(w.states("004")) == 15 + 4 and w.rows("004")[0]["commit"] == head

    def test_a_squashed_approval_is_enough_when_the_code_is_the_same(self, w, monkeypatch, capfd):
        before = git(w.root, "rev-parse", "HEAD")
        self.enrolled(w, monkeypatch, capfd)
        commit(w.root)
        git(w.root, "reset", "-q", "--soft", before)
        w.push()
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0 and w.rows("004")[0]["commit"] == git(w.root, "rev-parse", "HEAD")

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
        assert w.go(SAT[0]) == 0 and w.rows("004")[0]["commit"] == head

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
        assert w.go(SAT[0]) == 0 and w.rows("004")[0]["commit"] == git(w.root, "rev-parse", "HEAD") and w.week(1) == 0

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
        assert w.go(SAT[0]) == 0 and w.rows("004")[0]["commit"] == new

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
        w.meddle(w.text("004") + json.dumps(closed, ensure_ascii=False) + "\n", "004")
        edit(w.root / "strategy/y_moi.py", "min_move: float = 0.02", "min_move: float = 0.5")
        w.push()
        assert self.ask(w, "005", vn_data="yes") == 0, said(capfd)

    def test_its_row_in_the_log_cannot_disappear(self, on, capfd):
        w = on
        log = w.root / registry.LOG
        log.write_text("".join(ln for ln in log.read_text(encoding="utf-8").splitlines(True) if "ý 004: " not in ln), encoding="utf-8")
        w.push()
        assert self.ask(w, "005", "strategy.y_002:FirstHour") == 1 and re.search("log.md.*ý 004", said(capfd))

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


class TestStatus:
    def list(self, w, capfd, code=0):
        said(capfd)
        assert cli.main(["list"], place=w.place, now=datetime.combine(SAT[1], time(9))) == code
        return {ln[:3]: ln for ln in said(capfd).splitlines()}

    def test_list_shows_how_far_each_run_is(self, w, capfd):
        w.started("001", "002")
        w.week(1, "--gone", skip=[f"{NEXT}/{WEEK[0][0]}.parquet"])
        line = self.list(w, capfd)["001"]
        assert DAT in line and "chạy thử" in line and "3 phiên" in line and "còn 2 phiên tới lần nhìn sau 5 phiên, 5 tới lần sau 8" in line

    def test_ideas_of_other_branches_are_shown_too(self, w, monkeypatch, capfd):
        before, skip = git(w.root, "rev-parse", "HEAD"), TestIdeasThatSkipTheExam()
        skip.enrolled(w, monkeypatch, capfd)
        w.push("phien-ai")
        git(w.root, "reset", "-q", "--hard", before)
        lines = self.list(w, capfd)
        assert re.search(r"Ý mẫu.*\(nhánh phien-ai\): đã duyệt, không phải thi$", lines["004"])
        w.save(FRI[0])
        assert w.go(SAT[0]) == 0
        lines = self.list(w, capfd)
        assert "chạy thử từ 26/04/2027" in lines["004"] and "004" in lines["Quỹ"]          # dòng trừ quỹ của nó cũng nằm ở nhánh kia

    def test_one_damaged_ledger_or_record_does_not_hide_the_rest(self, w, capfd):
        w.started("001", "002")
        w.meddle("không phải sổ", "001")
        (w.root / registry.IDEAS / "003.json").write_text("{", encoding="utf-8")
        w.push()
        lines = self.list(w, capfd, 1)
        assert "forward/001.jsonl" in lines["001"] and "chạy thử từ" in lines["002"] and "003.json" in lines["003"]

    def test_progress_counts_what_the_monthly_message_needs(self, w):
        w.started()
        w.week(1, "--gone", skip=[f"{NEXT}/{WEEK[0][0]}.parquet"])
        assert ledger.progress(w.rows()) == {"start": "2027-04-26", "played": 3, "trades": 3, "missing": 1, "short": 0, "left": {5: 2, 8: 5},
                                             "word": None, "last": WEEK[0][3]}


def test_the_words_in_the_plain_text_of_the_law():
    """α và mốc nhìn là con số người dùng đã duyệt: 120 / 240 / 480 phiên, mỗi lần 0,1/3."""
    assert RULES.looks == (120, 240, 480) and TEXT["vn_data"] == "no"
