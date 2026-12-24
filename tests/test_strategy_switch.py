"""Lệnh người dùng gõ cho luật trần sụt giảm (scripts/strategy_switch.py): bật từng chiến lược, xem tổng lãi, mở lại sau khi bị khoá."""
import json
import logging
import os
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

from backtest.exam import forward, lock, registry
from core.models import StrategyTotal
from core.settings import BadSettings, MissingSetting, Settings, load_settings
from live.instance_lock import InstanceLock
from live.strategy_file import Held, StrategyFile
from monitoring.logger import setup_logging
from scripts import strategy_switch as S

SPEC = "strategy.morning_momentum:MorningMomentum"
ORB = "strategy.baseline_orb:OpeningRangeBreakout"
NOW, LATER = datetime(2026, 12, 25, 18, 5, 9), datetime(2027, 1, 12, 10, 31)


class World:
    """Một máy được phép chạy bot, thư mục `state` và `logs` riêng."""

    def __init__(self, tmp, capfd):
        self.capfd, self.state, self.logs = capfd, tmp / "state", tmp / "logs"
        raw = load_settings()._data
        self.settings = Settings({**raw, "paths": {**raw["paths"], "state_dir": str(self.state), "log_dir": str(self.logs)},
                                  "live": {**raw["live"], "allowed_machine": socket.gethostname()}})

    def type(self, *args, now=NOW, settings=None, place=None):
        """(mã thoát, chữ in ra) khi người dùng gõ lệnh."""
        self.capfd.readouterr()
        code = S.main([*args], settings=settings or self.settings, now=now, place=place)
        out, err = self.capfd.readouterr()
        return code, out + err

    def bot(self, spec=SPEC, mode="paper", held=(), **total):
        """Bot chạy một ngày rồi ghi file. Như bot thật, lần ghi nào cũng có trong log ngày của bot."""
        handler, f = setup_logging(self.logs, console=False), StrategyFile(self.state, spec, mode)
        try:
            f.load()
            f.save(StrategyTotal(**total), held)
        finally:
            logging.getLogger().removeHandler(handler)
            handler.close()

    def locked(self, spec=SPEC, mode="paper"):
        self.bot(spec, mode, net=-60.0, peak=140.0, locked="Đã tụt 200,0 điểm (docs/runner.md)", locked_at=LATER)

    def total(self, spec=SPEC, mode="paper"):
        return StrategyFile(self.state, spec, mode).load()[0]


@pytest.fixture
def w(tmp_path, capfd):
    return World(tmp_path, capfd)


# ------------------------------------------------------------------ bật ----

def test_the_bot_can_trade_after_switching_on(w):
    assert "không thấy file" in w.total().unusable
    code, said = w.type("on", SPEC)
    assert code == 0 and "Đã bật (chạy giấy)" in said and "bắt đầu từ 0" in said
    assert (w.total().unusable, w.total().net, w.total().peak) == ("", 0.0, 0.0)
    assert "chưa bật" in w.total(mode="live").unusable              # chạy thật phải bật riêng
    assert not (w.state / "bot.lock").exists()                     # trả khoá phiên lại cho bot


def test_live_is_switched_on_only_when_asked(w):
    code, said = w.type("on", SPEC, "--live")
    assert code == 0 and "Đã bật (chạy thật)" in said and "VN30F Paper Runner" not in said           # việc hẹn giờ đó chạy bản giấy
    assert w.total(mode="live").unusable == "" and "chưa bật" in w.total().unusable


def test_it_says_when_the_bot_must_be_started_again(w):
    """Bot đọc file lúc khởi động. Đang giờ giao dịch thì phải chạy lại nó, dù nó tự thoát hay vừa bị tắt để gõ lệnh này; gõ buổi tối thì khỏi."""
    last = w.type("on", SPEC)[1].splitlines()[-1]
    assert 'Đang trong giờ giao dịch thì cho bot chạy lại ngay: Start-ScheduledTask -TaskName "VN30F Paper Runner"' in last
    assert "Ngoài giờ thì không cần" in last and "08:40" in last


def test_typing_it_again_keeps_the_count(w):
    w.type("on", SPEC)
    w.bot(net=-12.5, peak=3.0)
    code, said = w.type("on", SPEC, now=LATER)
    assert code == 0 and "đã bật từ 18:05 25/12/2026" in said and w.total().net == -12.5


def test_a_lost_file_comes_back_from_the_log(w):
    """Người dùng gõ lệnh, bot ghi tiếp, file mất. Log của lệnh này nằm riêng: log ngày của bot chỉ có việc bot làm."""
    w.type("on", SPEC)
    assert [f.name.split("_")[0] for f in w.logs.iterdir()] == ["strategy"]
    StrategyFile(w.state, SPEC, "paper").path.unlink()
    code, said = w.type("on", SPEC, now=LATER)
    assert code == 0 and "Đã lấy lại số cũ" in said and "đã bật từ 18:05 25/12/2026" in said


def test_a_locked_strategy_is_not_switched_on_again(w):
    w.type("on", SPEC)
    w.locked()
    code, said = w.type("on", SPEC, now=LATER)
    assert code == 1 and "đang bị khoá từ 10:31 12/01/2027" in said and "docs/runner.md" in said
    assert "Đã bật" not in said and "Start-ScheduledTask" not in said
    assert w.type("on", SPEC, "--live", now=LATER)[0] == 1         # khoá chung cho cả hai chế độ
    assert w.total().locked


def test_nothing_is_touched_while_the_bot_runs(w):
    lock = InstanceLock(w.state / "bot.lock", mode="paper").acquire()
    try:
        code, said = w.type("on", SPEC)
        assert code == 1 and "Tắt bot" in said and "gõ lại" in said and "không thấy file" in w.total().unusable
        assert lock.holder().mode == "paper"                       # khoá của bot còn nguyên
    finally:
        lock.release()


def test_only_on_the_machine_that_runs_the_bot(w):
    other = Settings({**w.settings._data, "live": {**w.settings._data["live"], "allowed_machine": "MAY-KHAC"}})
    code, said = w.type("on", SPEC, settings=other)
    assert code == 1 and "MAY-KHAC" in said and "không thấy file" in w.total().unusable


@pytest.mark.parametrize("spec", ["strategy.morning_momentum:MorningMomentm", "strategy.khong_co:X", "strategy.morning_momentum", "strategy.base:Bar",
                                  "MorningMomentum", ":MorningMomentum", "../x:Y"])
def test_a_misspelt_strategy_is_refused(w, spec):
    """Gõ sai tên mà vẫn báo đã bật thì sáng mai bot vẫn không chạy, mà người dùng tưởng là xong."""
    code, said = w.type("on", spec)
    assert code == 1 and spec in said and "Đã bật" not in said and not (w.state / "strategies").exists()


def test_a_strategy_file_left_half_merged_is_one_sentence(w, tmp_path, monkeypatch):
    (tmp_path / "gop_do.py").write_text("<<<<<<< HEAD\nclass Lop:\n    pass\n", encoding="utf-8")
    monkeypatch.syspath_prepend(tmp_path)
    code, said = w.type("on", "gop_do:Lop")
    assert code == 1 and "gop_do:Lop" in said and "gộp nhánh" in said and "SyntaxError" in said and "phiên AI" in said and "Traceback" not in said


@pytest.mark.parametrize("folder", ["state_dir", "log_dir"])
def test_a_folder_that_syncs_between_two_machines_is_refused(w, tmp_path, folder):
    paths = {**w.settings._data["paths"], folder: str(tmp_path / "Dropbox" / "x")}
    code, said = w.type("on", SPEC, settings=Settings({**w.settings._data, "paths": paths}))
    assert code == 1 and "Dropbox" in said and not (tmp_path / "Dropbox").exists() and not (w.state / "bot.lock").exists()


def test_a_disk_that_refuses_the_write_is_said(w, monkeypatch):
    import live.strategy_file as F

    def full(*a, **k):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(F, "write_json_atomic", full)
    code, said = w.type("on", SPEC)
    assert code == 1 and "chưa ghi được" in said and "Đã bật" not in said and not (w.state / "bot.lock").exists()


# ------------------------------------------------------------------ xem ----

def test_status_shows_every_strategy_and_both_modes(w):
    w.type("on", SPEC)
    w.type("on", SPEC, "--live", now=LATER)
    w.type("on", ORB)
    w.bot(net=-12.5, peak=30.0)
    code, said = w.type("status")
    assert code == 0 and SPEC in said and ORB in said
    assert "từ 25/12/2026 (chạy giấy): −12,5 điểm, cao nhất +30." in said and "42,5" in said and "200" in said
    assert "từ 12/01/2027 (chạy thật): 0 điểm" in said
    assert said.count("Chạy thật: chưa bật.") == 1                  # ORB


def test_status_says_a_lock_and_why(w):
    w.type("on", SPEC)
    w.locked()
    code, said = w.type("status")
    assert code == 0 and "ĐANG KHOÁ" in said and "10:31 12/01/2027" in said and "tụt 200,0 điểm" in said and said.count("Khoá từ") == 1


def test_status_says_a_position_the_bot_left_open(w):
    w.type("on", SPEC)
    w.bot(net=1.0, peak=1.0, held=(Held("dnse", "VN30F2701", -1, 1700.5, 1712.0), Held("ssi", "VN30F2701", 1, 1701.0, None)))
    said = w.type("status")[1]
    assert "VN30F2701 -1 giá 1700,5, stop 1712." in said and "VN30F2701 +1 giá 1701, stop chưa có." in said


def test_status_while_the_bot_runs(w):
    w.type("on", SPEC)
    lock = InstanceLock(w.state / "bot.lock", mode="paper").acquire()
    try:
        assert w.type("status")[0] == 0
    finally:
        lock.release()


def test_status_before_anything_is_on(w):
    code, said = w.type("status")
    assert code == 0 and "Chưa bật chiến lược nào" in said


def test_status_says_a_damaged_file(w):
    w.type("on", SPEC)
    w.type("on", ORB)
    f = StrategyFile(w.state, SPEC, "paper").path
    f.write_bytes(b"\0" * 40)
    code, said = w.type("status")
    assert code == 1 and f.name in said and "hỏng" in said and "từ 25/12/2026" in said          # chiến lược kia vẫn xem được
    assert f.read_bytes() == b"\0" * 40


@pytest.mark.parametrize("name", ["{} (2).json", "{} - Copy.json", "{}_cu.json", "máy cũ.json"])
def test_a_copy_under_another_name_is_read_out_before_anyone_moves_it(w, name):
    """Đổi máy: người dùng bật ở máy mới trước, rồi mới chép file của máy cũ sang và chọn giữ cả hai. Windows thêm số vào tên bản vừa chép, mà chính nó mới giữ
    số thật và khoá thật. Bảo người dùng dời nó đi như một bản thừa là xoá mất trần sụt giảm."""
    w.type("on", SPEC)
    f = StrategyFile(w.state, SPEC, "paper").path
    fresh = f.read_bytes()
    w.locked()
    (copy := f.with_name(name.format(f.stem))).write_bytes(f.read_bytes())
    f.write_bytes(fresh)
    code, said = w.type("status")
    blocks = dict(b.split("\n", 1) for b in said.rstrip().replace("\n  ", "\f").replace("\n", "\v").replace("\f", "\n  ").split("\v"))
    assert code == 1 and set(blocks) == {SPEC, copy.name} and "(chạy giấy): 0 điểm" in blocks[SPEC]
    mine = blocks[copy.name]
    assert "không đọc file này" in mine and "−60 điểm" in mine and "ĐANG KHOÁ" in mine and "Khoá từ 10:31 12/01/2027" in mine
    assert "máy cũ" in mine and "tắt bot" in mine and f"đổi tên file này thành {f.name}" in mine and "bản chép thừa" in mine and str(copy.parent) in mine
    f.rename(w.state / "dem_tu_0.json"), copy.rename(f)            # làm đúng như lời dặn
    code, said = w.type("status")
    assert code == 0 and "ĐANG KHOÁ" in said and "không đọc" not in said


@pytest.mark.parametrize("name, text", [("ghi chú.json", "[1, 2]"), ("ghi chú.json", "{"), ("ghi chú.json", '{"a": 1}'), ("ghi chú.json", '{"strategy": 5}'),
                                        ("x (2).json", '{"strategy": "strategy.morning_momentum:MorningMomentum", "paper": 5}')])
def test_a_file_that_holds_no_count_does_not_hide_the_others(w, name, text):
    w.type("on", SPEC)
    (other := w.state / "strategies" / name).write_text(text, encoding="utf-8")
    code, said = w.type("status")
    assert code == 1 and other.name in said and f"ời nó ra khỏi {other.parent}" in said and "từ 25/12/2026 (chạy giấy): 0 điểm" in said
    assert "(on)" not in said and "máy cũ" not in said and other.read_text(encoding="utf-8") == text


# ------------------------------------------------------------------ mở lại ----

EVENING = datetime(2027, 1, 12, 20, 0)


class Run:
    """Đứng thay `forward.second`: lượt chạy thử thứ hai đang ở đâu. Đi hết đường thật thì xem TestASecondRun trong tests/test_exam_forward.py."""

    def __init__(self, monkeypatch):
        self.asked, self.end, self.refuses = [], [], None
        monkeypatch.setattr(forward, "second", self.second)

    def second(self, place, now, spec, locked_at, say=print):
        self.asked.append((spec, now, locked_at))
        if self.refuses:
            raise self.refuses
        return "004", [{"start": "2027-01-13", "looks": [120, 240, 480]}, *self.end]


@pytest.fixture
def run(monkeypatch):
    return Run(monkeypatch)


@pytest.fixture
def shut(w):
    """Chiến lược đã bị khoá lúc 10:31 ngày 12/01/2027."""
    w.type("on", SPEC)
    w.locked()
    return w


LOOK = {"look": 120, "day": "2027-07-05", "p": 0.01, "net_adr": 1.0, "trades": 118}


def test_a_locked_strategy_waits_for_its_new_run(shut, run):
    f = StrategyFile(shut.state, SPEC, "paper").path
    was = f.read_bytes()
    code, said = shut.type("reopen", SPEC, now=EVENING)
    assert code == 1 and run.asked == [(SPEC, EVENING, LATER)]
    assert "Chưa mở lại được" in said and "ý 004" in said and "còn 120 phiên" in said and "gõ lại đúng lệnh này" in said
    assert f.read_bytes() == was and not (shut.state / "bot.lock").exists()


def test_it_opens_when_the_new_run_confirms_the_idea(shut, run):
    run.end = [LOOK | {"word": "XÁC NHẬN"}]
    code, said = shut.type("reopen", SPEC, now=EVENING)
    assert code == 0 and "Đã mở khoá" in said and "đếm lại từ 0" in said and "lần mở lại duy nhất" in said
    assert 'Start-ScheduledTask -TaskName "VN30F Paper Runner"' in said
    total = shut.total()
    assert (total.locked, total.unusable, total.net, total.peak) == ("", "", 0.0, 0.0)
    doc = json.loads(StrategyFile(shut.state, SPEC, "paper").path.read_text(encoding="utf-8"))
    assert doc["reopened"] == {"at": EVENING.isoformat(), "idea": "004"} and doc["past"][0]["paper"]["net"] == -60.0
    assert not (shut.state / "bot.lock").exists()


def test_it_opens_only_once(shut, run):
    run.end = [LOOK | {"word": "XÁC NHẬN"}]
    shut.type("reopen", SPEC, now=EVENING)
    code, said = shut.type("reopen", SPEC, now=EVENING)            # gõ lại khi đã mở: không có gì để mở
    assert code == 1 and "không bị khoá" in said
    shut.locked()
    code, said = shut.type("reopen", SPEC, now=EVENING)
    assert code == 1 and "một lần" in said and len(run.asked) == 1 and shut.total().locked


@pytest.mark.parametrize("end", [[LOOK | {"word": "KHÔNG XÁC NHẬN"}], [{"closed": "2027-02-01", "word": "CODE HỎNG"}]])
def test_a_run_that_did_not_confirm_keeps_it_locked_for_good(shut, run, end):
    run.end = end
    code, said = shut.type("reopen", SPEC, now=EVENING)
    assert code == 1 and "Không mở lại được nữa" in said and end[0]["word"] in said and "gõ lại" not in said and shut.total().locked


@pytest.mark.parametrize("why", [registry.NotAllowed("chưa được XÁC NHẬN"), lock.Tampered("sổ bị xoá"), lock.Unsure("GitHub không trả lời"),
                                 MissingSetting("ô còn trống")])
def test_what_the_new_run_refuses_is_said(shut, run, why):
    run.refuses = why
    code, said = shut.type("reopen", SPEC, now=EVENING)
    assert code == 1 and why.args[0] in said and "Traceback" not in said and shut.total().locked
    assert "phiên AI" in said                                      # người không biết lập trình phải biết làm gì tiếp
    assert ("mạng" in said.lower() and "đăng nhập GitHub" in said and "gõ lại" in said) == isinstance(why, lock.Unsure)


def test_a_misspelt_strategy_is_not_taken_for_a_lost_file(shut, run):
    """Gõ sai tên thì cũng không thấy file. Bảo người dùng lấy lại số cũ bằng `on` với chính cái tên sai là chỉ sai đường."""
    code, said = shut.type("reopen", SPEC[:-1], now=EVENING)
    assert code == 1 and "Không có chiến lược nào tên" in said and "strategy_switch.py on" not in said and run.asked == []


def test_stopping_it_halfway_is_no_harm(shut, run):
    """Hỏi GitHub có thể mất cả phút; bấm Ctrl+C thì được nói là gõ lại được, không phải một trang lỗi."""
    run.refuses = KeyboardInterrupt()
    code, said = shut.type("reopen", SPEC, now=EVENING)
    assert code == 130 and "Đang hỏi GitHub" in said and "Đã dừng" in said and "gõ lại" in said and shut.total().locked


def test_only_the_last_step_needs_the_bot_off(shut, run):
    """Bắt đầu lượt chạy thử và xem nó tới đâu thì không đụng gì tới bot; bỏ khoá thì phải chờ bot tắt."""
    held = InstanceLock(shut.state / "bot.lock", mode="paper").acquire()
    try:
        assert "Chưa mở lại được" in shut.type("reopen", SPEC, now=EVENING)[1]
        run.end = [LOOK | {"word": "XÁC NHẬN"}]
        code, said = shut.type("reopen", SPEC, now=EVENING)
        assert code == 1 and "Tắt bot" in said and shut.total().locked
    finally:
        held.release()
    assert shut.type("reopen", SPEC, now=EVENING)[0] == 0


def test_a_strategy_that_is_not_locked_starts_no_run(w, run):
    w.type("on", SPEC)
    code, said = w.type("reopen", SPEC, now=EVENING)
    assert code == 1 and "không bị khoá" in said and run.asked == []


def test_reopening_only_on_the_machine_that_runs_the_bot(shut, run):
    """Mở lại là quyền của người dùng: phiên AI trên cloud không bắt đầu được lượt chạy thử, dù có chép file sang."""
    other = Settings({**shut.settings._data, "live": {**shut.settings._data["live"], "allowed_machine": "MAY-KHAC"}})
    code, said = shut.type("reopen", SPEC, now=EVENING, settings=other)
    assert code == 1 and "MAY-KHAC" in said and run.asked == []


@pytest.mark.parametrize("harm", [Path.unlink, lambda f: f.write_text("{", encoding="utf-8")])
def test_a_lost_file_is_read_back_from_the_log_first(shut, run, harm):
    harm(StrategyFile(shut.state, SPEC, "paper").path)
    code, said = shut.type("reopen", SPEC, now=EVENING)
    [line] = [ln for ln in said.splitlines() if "strategy_switch.py on " in ln]
    assert code == 1 and run.asked == []
    code, said = shut.type(*line[line.index("strategy_switch.py ") + len("strategy_switch.py "):].split(), now=EVENING)
    assert code == 1 and "Đã lấy lại số cũ" in said and "đang bị khoá" in said
    assert "Chưa mở lại được" in shut.type("reopen", SPEC, now=EVENING)[1] and len(run.asked) == 1


# ------------------------------------------------------------------ lệnh ----

def test_an_unknown_command_is_refused(w):
    for args in ([], ["off", SPEC], ["on"], ["status", SPEC], ["reopen"], ["reopen", SPEC, "--live"]):
        with pytest.raises(SystemExit):
            S.main(args, settings=w.settings, now=NOW)


@pytest.mark.parametrize("args", [["on", SPEC], ["status"], ["reopen", SPEC]])
def test_a_broken_settings_file_is_one_sentence(w, monkeypatch, args):
    """`git pull` xung đột ở config/settings.yaml: một trang lỗi tiếng Anh thì người dùng không biết sửa ở đâu."""
    def broken():
        raise BadSettings("config/settings.yaml: gõ sai ở dòng 287")
    monkeypatch.setattr(S, "load_settings", broken)
    w.capfd.readouterr()
    assert S.main(args, now=NOW) == 1
    assert w.capfd.readouterr() == ("", "config/settings.yaml: gõ sai ở dòng 287\n")


@pytest.mark.parametrize("group, key, value, says", [
    ("risk", "max_strategy_drawdown_points", None, "Chưa điền 'risk.max_strategy_drawdown_points'"),
    ("risk", "max_strategy_drawdown_points", "200,5", "risk.max_strategy_drawdown_points phải là số, nhận '200,5'"),        # dấu phẩy thập phân kiểu Việt Nam
    ("paths", "state_dir", 5, "config/settings.yaml có ô điền sai kiểu"),
])
@pytest.mark.parametrize("args", [["status"], ["on", SPEC]])
def test_a_wrong_setting_is_one_sentence_too(w, args, group, key, value, says):
    w.type("on", SPEC)
    code, said = w.type(*args, settings=Settings({**w.settings._data, group: {**w.settings._data[group], key: value}}))
    if args == ["status"] or group == "paths":
        assert code == 1 and said.startswith(says) and len(said.splitlines()) == 1
    else:
        assert code == 0                                           # lệnh bật không cần biết trần là bao nhiêu


def test_output_survives_a_windows_pipe():
    root = Path(S.__file__).resolve().parents[1]
    p = subprocess.run([sys.executable, "scripts/strategy_switch.py", "--help"], cwd=root, capture_output=True, timeout=60,
                       env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"})
    assert p.returncode == 0 and "chiến lược" in p.stdout.decode("utf-8"), p.stderr.decode("utf-8", "replace")


def test_the_command_the_bot_prints_is_a_real_one(w):
    """Lệnh mà bot nhắn qua Telegram phải gõ được đúng như thế."""
    for mode in ("paper", "live"):
        exe, script, *args = StrategyFile(w.state, SPEC, mode).command().split()
        assert exe.endswith("python.exe") and (Path(S.__file__).resolve().parents[1] / script.replace("\\", "/")).is_file()
        assert w.type(*args)[0] == 0 and w.total(mode=mode).unusable == ""


def test_the_log_is_left_as_it_was(w):
    """Gõ lệnh trong cùng tiến trình với test khác thì không để lại chỗ ghi log nào."""
    before = list(logging.getLogger().handlers)
    w.type("on", SPEC)
    assert logging.getLogger().handlers == before
    rows = [json.loads(x) for f in w.logs.glob("strategy_*.jsonl") for x in f.read_text(encoding="utf-8").splitlines()]
    assert [r["event"] for r in rows] == ["strategy_total"]
