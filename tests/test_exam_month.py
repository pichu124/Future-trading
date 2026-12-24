"""Tin tháng của bộ tìm chiến lược (scripts/exam_month.py). Kho git cục bộ, nến giả, Telegram giả."""
import os
import re
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

from backtest.exam import registry
from backtest.exam import run as R
from backtest.exam.rules import DAT, KHONG
from core.settings import Settings, load_settings
from scripts import exam_month as M
from tests.test_exam_forward import FRI, NEXT, SAT, WEEK, World, built, git, w  # noqa: F401

NOW = datetime(2027, 5, 2, 9)


@pytest.fixture
def sent(monkeypatch):
    out = []
    monkeypatch.setattr(M, "send_message", lambda text, channel, parse_mode: out.append((text, channel, parse_mode)))
    return out


def tell(w, *args, code=0, now=NOW, **exam):
    """Chạy lệnh như người dùng gõ. `exam`: hai ô chi phí trong settings.yaml."""
    raw = load_settings(w.root / "config/settings.yaml")._data
    return M.main([*args], place=w.place, now=now, settings=Settings({**raw, "exam": {**raw["exam"], **exam}})) == code


def measured(w, day, rule, kind, idea="", code=None):
    registry.log_yard(w.root, idea, f"strategy.{rule}:X", "c" * 40, {"kind": kind, "rule": rule, "code": code or rule, "bars": "b"}, date.fromisoformat(day))


class TestTheMessage:
    def test_it_has_everything_the_approved_design_lists(self, w, capfd):
        """Số ý và số kiểu ý đã thử, ý xin thi, quỹ còn lại, số lệnh chạy thử, lỗi dữ liệu, chi phí khớp, số phiên còn lại tới mỗi lần nhìn."""
        for day, rule, kind in (("2027-04-10", "a", "Đà"), ("2027-05-03", "b", "Đà"), ("2027-05-04", "c", "đà "), ("2027-05-09", "d", "Đảo chiều")):
            measured(w, day, rule, kind)
        w.pass_exam("002", KHONG)
        w.started("001")
        assert w.week(1, "--gone", WEEK[0][0], skip=[f"{NEXT}/{WEEK[0][0]}.parquet"]) == 0
        registry.write_json_atomic(registry.load(w.root, "003") | {"approval": None}, w.root / registry.IDEAS / "003.json")
        w.push()
        capfd.readouterr()
        assert tell(w, "--month", "2027-05", fill_cost="measured", stop_fill=0.5)
        out = capfd.readouterr().out
        assert out.splitlines()[0] == "🧪 Tìm chiến lược, tháng 05/2027"
        assert "Sân tập: trong tháng 3 ý, 2 kiểu, 3 lần đo; từ đầu tới nay 4 ý, 2 kiểu, 4 lần đo." in out
        assert re.search(f"^001  .+: {DAT}; chạy thử từ 26/04/2027, đã chơi 3 phiên, 3 lệnh; thiếu dữ liệu 1 phiên; "
                         "còn 2 phiên tới lần nhìn sau 5 phiên, 5 tới lần sau 8; sổ ghi tới phiên 29/04/2027$", out, re.M)
        assert re.search(f"^002  .+: {KHONG}$", out, re.M) and re.search("^003  .+: chờ duyệt$", out, re.M)
        assert "Quỹ: đã dùng 3/24 lượt" in out and "Chi phí khớp: 0,1 điểm mỗi chiều" in out and "còn nguyên" in out

    def test_profit_or_loss_is_never_in_it(self, w, capfd):
        """Lần nhìn đầu đã qua: sổ có p-value và lãi ròng, tin tháng thì không."""
        w.monkeypatch.setattr(R, "child", w.quick({n: 0.4 for n in (3, 5, 8)}))
        w.started()
        w.week(1)
        assert any("net_adr" in r for r in w.rows())
        capfd.readouterr()
        assert tell(w)
        out = capfd.readouterr()
        assert "đã chơi 4 phiên" in out.out and not re.search(r"ADR|net|p =|1[.,]5\b|0[.,]4\b|lãi|lỗ", out.out + out.err)

    @pytest.mark.parametrize("cells,words", [({"fill_cost": "measured", "stop_fill": 0.5}, "0,1 điểm mỗi chiều"), ({"fill_cost": "assumed", "stop_fill": 0.5}, "0,2 điểm mỗi chiều"),
                                             ({"fill_cost": None, "stop_fill": None}, "chưa có kết quả"), ({"fill_cost": "measured", "stop_fill": None}, "chưa có kết quả")])
    def test_the_cost_in_use(self, w, capfd, cells, words):
        assert tell(w, **cells) and re.search(f"Chi phí khớp: .*{words}", capfd.readouterr().out)

    @pytest.mark.parametrize("cells,words", [({"fill_cost": "rẻ", "stop_fill": 0.5}, "exam.fill_cost.*'rẻ'"), ({"fill_cost": "measured", "stop_fill": "0,25"}, "exam.stop_fill.*'0,25'")])
    def test_a_cost_cell_filled_in_wrongly_is_named(self, w, capfd, cells, words):
        """Gõ sai khác với chưa có kết quả: người dùng cần biết phải sửa ô nào."""
        assert tell(w, code=1, **cells)
        out = capfd.readouterr().out
        assert re.search(f"Chi phí khớp: .*{words}", out) and "chưa có kết quả" not in out

    def test_a_month_without_any_trial(self, w, capfd):
        """Mặc định là tháng này."""
        measured(w, "2027-04-10", "a", "Đà")
        assert tell(w)
        out = capfd.readouterr().out
        assert "tháng 05/2027" in out and "Sân tập: trong tháng chưa thử ý nào; từ đầu tới nay 1 ý, 1 kiểu, 1 lần đo." in out

    def test_trials_on_a_branch_that_was_never_merged_are_counted(self, w, capfd):
        """Phiên AI làm việc ở nhánh riêng, người dùng gõ lệnh ở nhánh chính. Lệnh chỉ đọc nên không chép gì vào sổ ở đây."""
        before = git(w.root, "rev-parse", "HEAD")
        measured(w, "2027-05-03", "b", "Đà")
        w.push("phien-ai")
        git(w.root, "reset", "-q", "--hard", before)
        assert tell(w) and "Sân tập: trong tháng 1 ý, 1 kiểu, 1 lần đo; từ đầu tới nay 1 ý, 1 kiểu, 1 lần đo." in capfd.readouterr().out
        assert git(w.root, "status", "--porcelain") == ""

    def test_trouble_is_said_and_the_rest_is_still_there(self, w, capfd):
        w.started("001", "002")
        w.meddle("không phải sổ", "001")
        assert tell(w, code=1)
        out = capfd.readouterr().out
        assert "forward/001.jsonl" in out and re.search("^002 .*chạy thử từ", out, re.M) and "Chi phí khớp" in out

    @pytest.mark.parametrize("bad", ["2027", "2027-13", "05/2027"])
    def test_a_mistyped_month(self, w, capfd, bad):
        with pytest.raises(SystemExit):
            tell(w, "--month", bad)
        assert "YYYY-MM" in capfd.readouterr().err


class TestTelegram:
    def test_only_when_asked_and_exactly_what_is_on_the_screen(self, w, capfd, sent):
        """Chữ thường, không HTML: tên ý có thể chứa dấu < hay &."""
        assert tell(w) and sent == []
        capfd.readouterr()
        assert tell(w, "--telegram")
        assert sent == [(capfd.readouterr().out.strip(), "trading", "")]

    def test_trouble_goes_out_too(self, w, capfd, sent):
        w.started()
        w.meddle("không phải sổ")
        assert tell(w, "--telegram", code=1) and "forward/001.jsonl" in sent[0][0]

    def test_a_message_that_did_not_go_out_is_an_error(self, w, capfd, monkeypatch):
        def fails(*a, **k):
            raise RuntimeError("Thiếu TELEGRAM_TRADING_BOT_TOKEN trong .env, https://api.telegram.org/bot12:MAT/sendMessage")
        monkeypatch.setattr(M, "send_message", fails)
        assert tell(w, "--telegram", code=1)
        out = capfd.readouterr()
        assert "Sân tập" in out.out and re.search("chưa gửi được.*Thiếu TELEGRAM", out.err) and "12:MAT" not in out.err


class TestOldCopies:
    def test_a_copy_behind_github_says_nothing(self, w, capfd, sent):
        """Sổ sân tập và quỹ đếm theo bản ở máy này: bản cũ thì số sai mà trông vẫn như thật."""
        git(w.root, "push", "-qu", "origin", "HEAD:main")
        measured(w, "2027-05-03", "b", "Đà")
        w.push()
        git(w.root, "reset", "-q", "--hard", "HEAD~1")
        assert tell(w, "--telegram", code=1)
        out = capfd.readouterr()
        assert re.search("cũ hơn GitHub 1 commit.*git pull --rebase", out.err) and not out.out and sent == []

    def test_a_merge_that_is_not_finished(self, w, capfd):
        (w.root / ".git/MERGE_HEAD").write_text(git(w.root, "rev-parse", "HEAD") + "\n", encoding="utf-8")
        assert tell(w, code=1) and "git merge --continue" in capfd.readouterr().err


def test_settings_that_cannot_be_read_end_in_one_line(w, capfd):
    """Gộp dở mà đụng đúng settings.yaml: phải nghe chuyện gộp dở, không phải một trang lỗi Python."""
    f = w.root / "config/settings.yaml"
    f.write_text("<<<<<<< HEAD\n" + f.read_text(encoding="utf-8"), encoding="utf-8")
    assert M.main([], place=w.place, now=NOW) == 1
    out = capfd.readouterr()
    assert "settings.yaml" in out.err and out.out == ""
    (w.root / ".git/MERGE_HEAD").write_text(git(w.root, "rev-parse", "HEAD") + "\n", encoding="utf-8")
    assert M.main([], place=w.place, now=NOW) == 1 and "merge" in capfd.readouterr().err


def test_output_survives_a_windows_pipe():
    root = Path(M.__file__).resolve().parents[1]
    p = subprocess.run([sys.executable, "scripts/exam_month.py", "--help"], cwd=root, capture_output=True, timeout=60,
                       env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"})
    assert p.returncode == 0 and "mặc định: tháng này" in p.stdout.decode("utf-8"), p.stderr.decode("utf-8", "replace")
