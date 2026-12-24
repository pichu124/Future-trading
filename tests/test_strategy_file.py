"""Test cho live/strategy_file.py: file ghi tổng lãi nhiều ngày của từng chiến lược (CLAUDE.md mục 5, trần sụt giảm)."""
import json
import logging
from datetime import datetime

import pytest

import live.strategy_file as F
from core.models import StrategyTotal
from live.strategy_file import Held, NotNow, StrategyFile
from monitoring.logger import setup_logging

SPEC = "strategy.morning_momentum:MorningMomentum"
NOW = datetime(2026, 12, 28, 8, 41, 7)
LATER = datetime(2027, 1, 5, 14, 31)


@pytest.fixture
def logs(tmp_path):
    """Log của bot, ghi như lúc chạy thật."""
    root, handler = logging.getLogger(), None
    level = root.level
    handler = setup_logging(tmp_path / "logs", console=False, env={})
    yield tmp_path / "logs"
    root.removeHandler(handler)
    handler.close()
    root.setLevel(level)


@pytest.fixture
def make(tmp_path):
    def _make(mode="paper", spec=SPEC):
        return StrategyFile(tmp_path / "state", spec, mode)
    return _make


def on(f, now=NOW, logs=None):
    return f.switch_on(now, logs)


# ------------------------------------------------------------------ bật ----

def test_without_the_file_the_total_is_unknown(make):
    """Chưa từng bật hay file bị mất thì bot không phân biệt được, nên cả hai đều là không biết."""
    f = make()
    total, held = f.load()
    assert "không thấy file" in total.unusable and f.path.name in total.unusable and held == ()
    assert not f.path.exists()                                     # bot không tự bật chiến lược


def test_switching_on_starts_the_count_at_zero(make):
    assert "bắt đầu từ 0" in on(make())
    total, held = make().load()
    assert (total.net, total.peak, total.locked, total.unusable, held) == (0.0, 0.0, "", "", ())


def test_the_name_is_safe_on_windows_and_says_which_strategy(make):
    f = make()
    assert ":" not in f.path.name and "morning_momentum" in f.path.name and f.path.parent.name == "strategies"


def test_switching_on_twice_keeps_the_count(make):
    f = make()
    on(f)
    f.load()
    f.save(StrategyTotal(net=-12.5, peak=3.0), ())
    assert "đã bật từ" in on(make(), LATER)
    assert make().load()[0].net == -12.5


def test_paper_and_live_are_switched_on_and_counted_apart(make):
    on(make())
    total, _ = make("live").load()
    assert "chưa bật" in total.unusable and "live" in total.unusable
    on(make("live"), LATER)
    paper, live = make(), make("live")
    paper.load(), live.load()
    paper.save(StrategyTotal(net=-50.0), ())
    live.save(StrategyTotal(net=7.0, peak=9.0), ())
    assert (make().load()[0].net, make("live").load()[0].net) == (-50.0, 7.0)


# ------------------------------------------------------------------ ghi, đọc lại ----

def test_numbers_and_open_positions_come_back(make):
    f = make()
    on(f)
    f.load()
    held = (Held("dnse", "VN30F2701", 1, 1700.1, 1695.0), Held("ssi", "VN30F2701", -1, 1699.0, None))
    f.save(StrategyTotal(net=-12.34, peak=5.5), held)
    total, back = make().load()
    assert (total.net, total.peak, total.locked, total.unusable) == (-12.34, 5.5, "", "")
    assert back == held


def test_a_lock_comes_back_with_its_time_and_locks_the_other_mode_too(make):
    on(make()), on(make("live"))
    f = make()
    f.load()
    f.save(StrategyTotal(net=-201.0, locked="tụt 201 điểm", locked_at=LATER), ())
    for mode in ("paper", "live"):
        total, _ = make(mode).load()
        assert (total.locked, total.locked_at) == ("tụt 201 điểm", LATER)
    assert make("live").load()[0].net == 0.0


def test_the_bot_writes_on_without_touching_an_old_lock(make):
    """Bị khoá khi chạy thật; hôm sau bản chạy giấy khởi động, tính nốt một lệnh cũ rồi ghi. Khoá vẫn nói đúng lúc nào, chế độ nào, vì sao."""
    on(make()), on(make("live"))
    f = make("live")
    f.load()
    f.save(StrategyTotal(net=-201.0, locked="tụt 201 điểm", locked_at=LATER), ())
    was = json.loads(f.path.read_text(encoding="utf-8"))["lock"]
    f = make()
    total, _ = f.load()
    total.net = -10.5
    f.save(total, ())
    now = json.loads(f.path.read_text(encoding="utf-8"))
    assert now["lock"] == was and was["mode"] == "live" and now["paper"]["net"] == -10.5


def test_a_later_save_cannot_undo_a_lock(make):
    on(make()), on(make("live"))
    paper, live = make(), make("live")
    paper.load(), live.load()
    live.save(StrategyTotal(net=-201.0, locked="khoá", locked_at=LATER), ())
    paper.save(StrategyTotal(net=1.0, peak=1.0), ())               # bản trong bộ nhớ của bên này chưa biết là đã khoá
    assert make().load()[0].locked == "khoá"


def test_switching_on_the_other_mode_survives_the_running_bot(make):
    """Bot chạy giấy đang giữ bản cũ trong bộ nhớ; người dùng bật thêm live rồi bot mới ghi."""
    on(make())
    paper = make()
    paper.load()
    on(make("live"), LATER)
    paper.save(StrategyTotal(net=-3.0), ())
    assert not make("live").load()[0].unusable


def test_a_save_that_changes_nothing_leaves_the_disk_alone(make, monkeypatch):
    """Bot gọi ghi ở mỗi nhịp tim."""
    on(make())
    f = make()
    f.load()
    f.save(StrategyTotal(net=-3.0), ())
    monkeypatch.setattr(F, "write_json_atomic", lambda *a: pytest.fail("ghi lại dù không có gì mới"))
    f.save(StrategyTotal(net=-3.0), ())


def test_a_file_that_vanishes_while_the_bot_runs_is_written_again(make):
    on(make())
    f = make()
    f.load()
    on(make("live"))
    f.save(StrategyTotal(net=-3.0), ())
    f.path.unlink()
    f.save(StrategyTotal(net=-4.0), ())
    assert make().load()[0].net == -4.0 and not make("live").load()[0].unusable
    f.path.write_bytes(b"\0" * 200)
    f.save(StrategyTotal(net=-5.0), ())
    assert make().load()[0].net == -5.0
    f.path.write_text(json.dumps(changed(paper=None)), encoding="utf-8")       # ai đó chép đè một file chưa bật chạy giấy
    f.save(StrategyTotal(net=-6.0), ())
    assert make().load()[0].net == -6.0


def test_a_file_the_bot_could_not_read_is_never_overwritten(make):
    f = make()
    on(f)
    f.load()
    f.path.write_text("{hỏng", encoding="utf-8")
    assert f.load()[0].unusable                                    # lần trước đọc được cũng không tính
    with pytest.raises(RuntimeError):
        f.save(StrategyTotal(net=1.0, peak=1.0), ())
    assert f.path.read_text(encoding="utf-8") == "{hỏng"


def good() -> dict:
    return {"strategy": SPEC, "paper": {"since": "2026-12-28T08:41:07", "net": -1.5, "peak": 2.0, "held": []}, "live": None, "lock": None,
            "reopened": None, "past": []}


def test_the_example_above_is_a_good_file(make):
    f = make()
    f.path.parent.mkdir(parents=True)
    f.path.write_text(json.dumps(good()), encoding="utf-8")
    assert f.load()[0] == StrategyTotal(net=-1.5, peak=2.0)


def changed(**new) -> dict:
    return good() | new


def part(**new) -> dict:
    return good() | {"paper": good()["paper"] | new}


HELD = {"broker": "dnse", "symbol": "VN30F2701", "qty": 1, "price": 1700.0, "stop": 1695.0}


@pytest.mark.parametrize("content", [
    b"", b"\0" * 300, b"{", b"[]", b"null", "{\"strategy\": \"ch\u01b0a xong".encode("utf-8")[:-1],
    json.dumps(changed(strategy="strategy.khac:Khac")).encode(),
    json.dumps({k: v for k, v in good().items() if k != "lock"}).encode(),
    json.dumps(changed(paper=[1])).encode(),
    json.dumps(part(net=None)).encode(), json.dumps(part(net="-1.5")).encode(), json.dumps(part(net=float("nan"))).encode(),
    json.dumps(part(net=True)).encode(), json.dumps(part(peak=float("inf"))).encode(),
    json.dumps(part(net=-5.0, peak=-3.0)).encode(),                # mức cao nhất không bao giờ dưới 0
    json.dumps(part(net=5.0)).encode(),                            # tổng cao hơn mức cao nhất
    json.dumps(part(since="hôm qua")).encode(),
    json.dumps(part(held=[HELD | {"qty": 0}])).encode(), json.dumps(part(held=[HELD | {"qty": True}])).encode(),
    json.dumps(part(held=[HELD | {"qty": 1.5}])).encode(), json.dumps(part(held=[HELD | {"price": None}])).encode(),
    json.dumps(part(held=[HELD | {"stop": "x"}])).encode(), json.dumps(part(held=[{"symbol": "x"}])).encode(), json.dumps(part(held=None)).encode(),
    json.dumps(changed(lock={"at": "2027-01-05T14:31:00", "mode": "paper", "why": ""})).encode(),
    json.dumps(changed(lock={"at": None, "mode": "paper", "why": "x"})).encode(),
    json.dumps(changed(lock={"at": "2027-01-05T14:31:00", "mode": "khác", "why": "x"})).encode(),
    json.dumps(changed(lock=True)).encode(), json.dumps(changed(past=None)).encode(), json.dumps(changed(reopened="có")).encode(),
    json.dumps(changed(reopened={"at": "hôm qua", "idea": "004"})).encode(),
])
def test_a_damaged_file_is_unknown_and_left_as_it_is(make, content):
    f = make()
    f.path.parent.mkdir(parents=True)
    f.path.write_bytes(content)
    total, held = f.load()
    assert "hỏng" in total.unusable and f.path.name in total.unusable and held == ()
    assert f.path.read_bytes() == content


# ------------------------------------------------------------------ lấy lại số từ log ----

def test_a_lost_file_gets_its_numbers_back_from_the_log(make, logs):
    f = make()
    on(f)
    f.load()
    f.save(StrategyTotal(net=-150.0, peak=4.0), (Held("dnse", "VN30F2701", 1, 1700.0, 1690.0),))
    f.save(StrategyTotal(net=-151.0, peak=4.0), ())
    f.path.unlink()
    said = on(make(), LATER, logs)
    assert "lấy lại" in said and "−151" in said
    total, held = make().load()
    assert (total.net, total.peak, held) == (-151.0, 4.0, ())


def test_losing_the_file_does_not_lose_the_lock(make, logs):
    f = make()
    on(f)
    f.load()
    f.save(StrategyTotal(net=-200.0, locked="tụt 200 điểm", locked_at=LATER), ())
    f.path.unlink()
    with pytest.raises(NotNow, match="khoá"):
        on(make(), LATER, logs)
    assert make().load()[0].locked == "tụt 200 điểm"               # đã ghi lại file, vẫn khoá


def test_a_damaged_file_is_kept_aside_and_restored_from_the_log(make, logs):
    f = make()
    on(f)
    f.load()
    f.save(StrategyTotal(net=-20.0, peak=1.0), ())
    f.path.write_bytes(b"\0" * 99)
    said = on(make(), LATER, logs)
    assert make().load()[0].net == -20.0
    [kept] = [p for p in f.path.parent.iterdir() if p != f.path]
    assert kept.read_bytes() == b"\0" * 99 and kept.name in said


def test_a_number_the_disk_refused_is_still_in_the_log(make, logs, monkeypatch):
    """Ghi trượt thì bot thử lại mỗi nhịp tim: số đó phải nằm trong log từ lần đầu, và chỉ một dòng."""
    f = make()
    on(f)
    f.load()

    def full(*a):
        raise OSError(28, "No space left on device")
    with monkeypatch.context() as m:
        m.setattr(F, "write_json_atomic", full)
        for _ in range(3):
            with pytest.raises(OSError):
                f.save(StrategyTotal(net=-42.0), ())
    assert "".join(p.read_text(encoding="utf-8") for p in logs.iterdir()).count('"net": -42.0') == 1
    f.path.unlink()
    assert "−42 điểm" in on(make(), LATER, logs)


def test_what_is_switched_on_after_a_rescue_is_in_the_log_too(make, logs):
    """Mất file, lấy lại phần chạy thật từ log rồi bật thêm chạy giấy; mất file lần nữa thì cả hai vẫn lấy lại được."""
    on(make("live"))
    for _ in range(2):
        make().path.unlink()
        said = on(make(), LATER, logs)
    assert "đã bật từ" in said and not make("live").load()[0].unusable


def test_the_log_of_another_strategy_is_not_used(make, logs):
    other = make(spec="strategy.trend_day:TrendDay")
    on(other)
    other.load()
    other.save(StrategyTotal(net=-80.0), ())
    assert "bắt đầu từ 0" in on(make(), LATER, logs)
    assert make().load()[0].net == 0.0


def write_log(folder, name, *rows):
    """Một file log ngày: `rows` là (giờ, dữ liệu); xen kẽ dòng khác và một dòng cụt, như log thật."""
    folder.mkdir(exist_ok=True)
    lines = [json.dumps({"ts": f"{name[-10:]}T{at}:00.000+07:00", "event": "strategy_total", "strategy": SPEC, "data": data}) for at, data in rows]
    (folder / f"{name}.jsonl").write_text("\n".join([json.dumps({"ts": "x", "event": "fill"}), *lines]) + "\n{cụt", encoding="utf-8")


def test_the_newest_good_record_in_the_logs_wins(make, tmp_path):
    folder = tmp_path / "logs"
    for day, net in (("2026-12-28", -10.0), ("2026-12-30", -30.0), ("2026-12-29", -20.0)):
        write_log(folder, f"bot_{day}", ("10:00", part(net=net - 1)), ("11:00", part(net=net)), ("12:00", {"hỏng": 1}))
    on(make(), LATER, folder)
    assert make().load()[0].net == -30.0


@pytest.mark.parametrize("at, net", [("16:00", -7.0), ("09:00", -30.0)])
def test_what_the_user_typed_is_a_record_too(make, tmp_path, at, net):
    """Lệnh của người dùng ghi vào log riêng (`strategy_…`): log của bot chỉ có việc bot làm. Bản nào mới hơn thì lấy bản đó."""
    write_log(tmp_path / "logs", "bot_2026-12-30", ("11:00", part(net=-30.0)))
    write_log(tmp_path / "logs", "strategy_2026-12-30", (at, part(net=-7.0)))
    on(make(), LATER, tmp_path / "logs")
    assert make().load()[0].net == net


def test_with_no_file_and_no_record_the_user_is_told_it_starts_from_zero(make, tmp_path):
    said = on(make(), NOW, tmp_path / "không có thư mục này")
    assert "bắt đầu từ 0" in said and "máy khác" in said


def test_a_damaged_file_without_any_record_says_the_old_number_is_gone(make, tmp_path):
    f = make()
    f.path.parent.mkdir(parents=True)
    f.path.write_bytes(b"\0" * 99)
    assert "không tìm thấy số cũ" in on(f, NOW, tmp_path)


# ------------------------------------------------------------------ khoá, mở lại ----

def locked_file(make, net=-200.0):
    f = make()
    on(f)
    f.load()
    f.save(StrategyTotal(net=net, peak=0.0, locked="tụt 200 điểm", locked_at=NOW), ())
    return f


def test_switching_on_does_not_unlock(make):
    locked_file(make)
    for mode in ("paper", "live"):                                 # khoá chung: nói rõ bị khoá lúc chạy giấy hay chạy thật
        with pytest.raises(NotNow, match=r"đang bị khoá từ 08:41 28/12/2026 \(chạy giấy\): tụt 200 điểm"):
            on(make(mode), LATER)
    assert make().load()[0].locked


def test_reopening_starts_again_from_zero_and_keeps_the_old_count(make):
    locked_file(make)
    make().reopen("004", LATER)
    total, _ = make().load()
    assert (total.net, total.peak, total.locked, total.unusable) == (0.0, 0.0, "", "")
    saved = json.loads(make().path.read_text(encoding="utf-8"))
    assert saved["reopened"] == {"at": LATER.isoformat(), "idea": "004"} and saved["paper"]["since"] == LATER.isoformat()
    [old] = saved["past"]
    assert old["paper"]["net"] == -200.0 and old["lock"]["why"] == "tụt 200 điểm"
    assert saved["live"] is None                                   # chưa từng bật live thì mở lại không bật giùm


def test_reopening_is_only_for_a_locked_strategy_and_only_once(make):
    f = make()
    on(f)
    with pytest.raises(NotNow, match="không bị khoá"):
        make().reopen("004", LATER)
    locked_file(make)
    make().reopen("004", LATER)
    f = make()
    f.load()
    f.save(StrategyTotal(net=-200.0, locked="lần hai", locked_at=LATER), ())
    with pytest.raises(NotNow, match="một lần"):
        make().reopen("004", LATER)
    assert make().load()[0].locked == "lần hai"


def test_reopening_needs_a_readable_file(make):
    with pytest.raises(NotNow, match="không thấy file"):
        make().reopen("004", NOW)
    f = locked_file(make)
    f.path.write_text("{", encoding="utf-8")
    with pytest.raises(NotNow, match="hỏng"):
        make().reopen("004", NOW)


# ------------------------------------------------------------------ lời cho người dùng ----

def test_the_line_for_people(make):
    f = make()
    on(f)
    total, _ = f.load()
    assert f.line(total, 200) == "Tổng lãi từ 28/12/2026 (chạy giấy): 0 điểm, cao nhất 0. Tụt tới 200 điểm so với mức cao nhất thì khoá."
    total.net, total.peak = -35.25, 12.0
    assert f.line(total, 200) == ("Tổng lãi từ 28/12/2026 (chạy giấy): −35,25 điểm, cao nhất +12. Đang tụt 47,25 điểm, tới 200 thì khoá.")
    total.unusable = "chưa ghi được file"                          # số trong bộ nhớ vẫn đúng: vẫn nói, kèm vì sao không mở lệnh mới
    assert "−35,25" in f.line(total, 200) and "chưa ghi được file" in f.line(total, 200)
    total.locked = "x"
    assert "ĐANG KHOÁ" in f.line(total, 200)


def test_the_line_when_the_total_is_unknown(make):
    f = make()
    total, _ = f.load()
    assert "chưa biết" in f.line(total, 200) and "không thấy file" in f.line(total, 200)


def test_only_known_modes(tmp_path):
    with pytest.raises(ValueError):
        StrategyFile(tmp_path, SPEC, "that")
