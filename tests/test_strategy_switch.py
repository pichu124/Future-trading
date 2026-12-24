"""Lệnh người dùng gõ cho luật trần sụt giảm (scripts/strategy_switch.py): bật từng chiến lược, xem tổng lãi."""
import json
import logging
import os
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

from core.models import StrategyTotal
from core.settings import Settings, load_settings
from live.instance_lock import InstanceLock
from live.strategy_file import Held, StrategyFile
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

    def type(self, *args, now=NOW, settings=None):
        """(mã thoát, chữ in ra) khi người dùng gõ lệnh."""
        self.capfd.readouterr()
        code = S.main([*args], settings=settings or self.settings, now=now)
        out, err = self.capfd.readouterr()
        return code, out + err

    def bot(self, spec=SPEC, mode="paper", held=(), **total):
        """Bot chạy một ngày rồi ghi file."""
        f = StrategyFile(self.state, spec, mode)
        f.load()
        f.save(StrategyTotal(**total), held)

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
    assert code == 0 and "Đã bật (chạy thật)" in said
    assert w.total(mode="live").unusable == "" and "chưa bật" in w.total().unusable


def test_it_says_how_to_start_a_bot_that_already_quit_today(w):
    """Bot đọc file lúc khởi động; sáng nay nó đã thoát vì chưa bật thì phải khởi động lại."""
    _, said = w.type("on", SPEC)
    assert 'Start-ScheduledTask -TaskName "VN30F Paper Runner"' in said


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


def test_a_folder_that_syncs_between_two_machines_is_refused(w, tmp_path):
    paths = {**w.settings._data["paths"], "state_dir": str(tmp_path / "Dropbox" / "state")}
    code, said = w.type("on", SPEC, settings=Settings({**w.settings._data, "paths": paths}))
    assert code == 1 and "Dropbox" in said and not (tmp_path / "Dropbox").exists()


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
    w.bot(net=1.0, peak=1.0, held=(Held("dnse", "VN30F2701", -1, 1700.5, 1712.0),))
    said = w.type("status")[1]
    assert "VN30F2701" in said and "-1" in said and "giá 1700,5, stop 1712" in said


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


# ------------------------------------------------------------------ lệnh ----

def test_an_unknown_command_is_refused(w):
    for args in ([], ["off", SPEC], ["on"], ["status", SPEC]):
        with pytest.raises(SystemExit):
            S.main(args, settings=w.settings, now=NOW)


def test_output_survives_a_windows_pipe():
    root = Path(S.__file__).resolve().parents[1]
    p = subprocess.run([sys.executable, "scripts/strategy_switch.py", "--help"], cwd=root, capture_output=True, timeout=60,
                       env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"})
    assert p.returncode == 0 and "chiến lược" in p.stdout.decode("utf-8"), p.stderr.decode("utf-8", "replace")


def test_the_command_the_bot_prints_is_a_real_one(w):
    """Lệnh mà bot nhắn qua Telegram phải gõ được đúng như thế."""
    for mode in ("paper", "live"):
        exe, script, *args = StrategyFile(w.state, SPEC, mode).command("on").split()
        assert exe.endswith("python.exe") and (Path(S.__file__).resolve().parents[1] / script.replace("\\", "/")).is_file()
        assert w.type(*args)[0] == 0 and w.total(mode=mode).unusable == ""


def test_the_log_is_left_as_it_was(w):
    """Gõ lệnh trong cùng tiến trình với test khác thì không để lại chỗ ghi log nào."""
    before = list(logging.getLogger().handlers)
    w.type("on", SPEC)
    assert logging.getLogger().handlers == before
    rows = [json.loads(x) for f in w.logs.glob("strategy_*.jsonl") for x in f.read_text(encoding="utf-8").splitlines()]
    assert [r["event"] for r in rows] == ["strategy_total"]
