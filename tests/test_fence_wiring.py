"""Hàng rào ngày nối vào các hàm đọc (backtest/fence.py). File của ngày niêm phong ở đây là RÁC ⇒ mở ra là nổ: qua được nghĩa là
không mở."""
import importlib
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from backtest import fence as F

REPO = Path(__file__).resolve().parent.parent
YARD, OOS_A, C, EXAM_DAY, NEW_DAY = date(2026, 6, 1), date(2026, 1, 5), date(2026, 11, 2), date(2025, 7, 21), date(2027, 4, 1)


def bars(day, sym="VN30F2606", n=3):
    t0 = datetime(day.year, day.month, day.day, 9, 0)
    return pd.DataFrame({"symbol": sym, "start": [t0 + timedelta(minutes=i) for i in range(n)], "open": 1500.0, "high": 1501.0,
                         "low": 1499.0, "close": 1500.0, "volume": 10, "interval_s": 60, "volume_reliable": True})


def store(root, good=(YARD,), junk=(OOS_A, C, EXAM_DAY, NEW_DAY)):
    d = root / "ohlc1m" / "VN30F"
    d.mkdir(parents=True)
    for x in good:
        bars(x).to_parquet(d / f"{x}.parquet")
    for x in junk:
        (d / f"{x}.parquet").write_bytes(b"rac")
    return root / "ohlc1m"


class TestBars:
    def test_sealed_files_are_not_opened_and_it_says_so(self, tmp_path, capsys):
        from backtest.engine import load_bars_parquet
        stats = {}
        got, _ = load_bars_parquet(store(tmp_path), stats)
        assert {b.start.date() for b in got} == {YARD}
        err = capsys.readouterr().err
        assert F.OOS_A in err and F.RESERVED in err and "không mở" in err and stats["sealed"]

    def test_nothing_left_is_an_error_not_an_empty_result(self, tmp_path):
        from backtest.engine import load_bars_parquet
        with pytest.raises(F.SealedDates):
            load_bars_parquet(store(tmp_path, good=()))

    @pytest.mark.parametrize("name", ["gop.parquet", "2026-06-01.parquet"])
    def test_rows_of_a_sealed_day_in_an_undated_or_misnamed_file(self, tmp_path, name):
        from backtest.engine import load_bars_parquet
        pd.concat([bars(YARD), bars(C)]).to_parquet(tmp_path / name)
        with pytest.raises(F.SealedDates):
            load_bars_parquet(tmp_path / name)

    def test_the_bot_against_its_own_replay_reads_the_day_it_ran(self, tmp_path):
        """So lệnh giấy với bản phát lại là kiểm máy, không phải đo chiến lược: phải đọc được phiên bot vừa chạy, kể cả phiên để dành."""
        from scripts.paper_check import _bars
        assert {b.start.date() for b in _bars([*store(tmp_path, good=(C, NEW_DAY), junk=()).rglob("*.parquet")])} == {C, NEW_DAY}

    def test_operations_still_read_everything(self, tmp_path):
        from backtest.engine import load_bars_parquet
        got, _ = load_bars_parquet(store(tmp_path, good=(YARD, OOS_A, C, NEW_DAY), junk=()), purpose="ops")
        assert len({b.start.date() for b in got}) == 4


class TestTicks:
    def test_tick_store_skips_before_reading_the_source_column(self, tmp_path):
        from backtest.ticks import TickStore
        store(tmp_path, good=(), junk=(C,))
        with pytest.raises(F.SealedDates):
            TickStore([tmp_path / "ohlc1m"], tick_size=0.1, spread_ticks=1)

    def test_tick_files_of_sealed_days_are_not_opened_and_content_is_checked_too(self, tmp_path, capsys):
        from backtest.ticks import load_tick_files

        def write(day, name):
            pd.DataFrame({"symbol": "VN30F", "ts": [datetime(day.year, day.month, day.day, 9, 0)], "last": 1500.0}).to_parquet(tmp_path / name)
        write(YARD, f"{YARD}.parquet")
        (tmp_path / f"{C}.parquet").write_bytes(b"rac")
        assert {t.ts.date() for t in load_tick_files([tmp_path])} == {YARD}
        with pytest.raises(F.SealedDates):                                  # chỉ còn ngày niêm phong: nói đúng lý do, không nói "không có file"
            load_tick_files([tmp_path / f"{C}.parquet"])
        assert "không mở" in capsys.readouterr().err
        write(C, "gop.parquet")
        with pytest.raises(F.SealedDates):
            load_tick_files([tmp_path / "gop.parquet"])
        assert len(load_tick_files([tmp_path / "gop.parquet"], purpose="ops")) == 1

    def test_recorder_day_for_research(self, tmp_path):
        from backtest.cost_audit import load_day
        d = tmp_path / str(C)
        d.mkdir()
        (d / "ticks.parquet").write_bytes(b"rac")
        with pytest.raises(F.SealedDates):
            load_day(d, "VN30F2611", "dnse")


class TestEntradeMonths:
    def make(self, root):
        d = root / "VN30F1M"
        d.mkdir(parents=True)
        for y, m, days in ((2025, 6, (2,)), (2025, 7, (21, 22)), (2026, 1, (5,)), (2026, 6, (1,)), (2026, 11, (2,)), (2026, 12, (1,))):
            ts = pd.DatetimeIndex([datetime(y, m, k, 9, 0) for k in days]).tz_localize("Etc/GMT-7")
            pd.DataFrame({"ts": ts, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1}).to_parquet(d / f"{y}-{m:02d}.parquet")
        return root

    def test_research_gets_the_yard_only_and_july_2025_is_cut_by_row(self, tmp_path):
        from scripts.import_entrade_1m import load
        df = load("VN30F1M", self.make(tmp_path))
        assert sorted(set(df["ts"].dt.date)) == [date(2025, 7, 22), date(2026, 6, 1)]

    def test_what_was_left_out_is_said(self, tmp_path, capsys):
        from scripts.import_entrade_1m import load
        load("VN30F1M", self.make(tmp_path))
        err = capsys.readouterr().err
        assert "không đọc" in err and F.EXAM in err and F.OOS_A in err

    def test_counting_downloaded_days_needs_no_permission_and_no_price(self, tmp_path):
        from scripts.import_entrade_1m import count_days
        assert count_days("VN30F1M", self.make(tmp_path)) == 7

    def test_the_closed_overnight_trial_cannot_reopen_the_exam(self, tmp_path, capsys):
        """#15 đã công bố kết quả 09/12/2026. Chạy lại phải lấy commit cũ, không phải cắt cụt còn sân tập mà vẫn in một con số."""
        from backtest.selloff_overnight import main
        root = self.make(tmp_path)
        (tmp_path / "VN30F1M.parquet").write_bytes(b"rac")
        assert main(["--basis-dir", str(tmp_path), "--min-dir", str(root)]) == 2
        assert "niêm phong" in capsys.readouterr().out


class TestTypedWindows:
    @pytest.mark.parametrize("w", ["2026-01-01:2026-03-24", "2026-03-25:2026-10-30", "2026-09-01:"])
    def test_pooled(self, tmp_path, capsys, w):
        from backtest.pooled import main
        assert main(["--bars", str(store(tmp_path)), "--strategy", "strategy.gap_fade:GapFade", "--window", w]) == 2
        assert "niêm phong" in capsys.readouterr().out

    @pytest.mark.parametrize("extra", [["--until", "2026-11-06"], ["--from", "2026-01-01", "--until", "2026-03-24"]])
    def test_signal_study(self, tmp_path, capsys, extra):
        from backtest.signal_study import main
        assert main(["--bars", str(store(tmp_path)), "--signal", "backtest.signal_study:placebo_signal", "--horizon", "5",
                     "--expected-sign", "1", *extra]) == 2
        assert "niêm phong" in capsys.readouterr().out

    def test_power(self, tmp_path, capsys):
        from backtest.power import main
        assert main(["--edge", "1.5", "--n-trades", "60", "--bars", str(store(tmp_path)), "--strategy",
                     "strategy.baseline_orb:OpeningRangeBreakout", "--until", "2026-11-06"]) == 2
        assert "niêm phong" in capsys.readouterr().out

    def test_engine(self, tmp_path, capsys):
        from backtest.engine import main
        assert main(["--bars", str(store(tmp_path)), "--strategy", "strategy.baseline_orb:OpeningRangeBreakout",
                     "--from", "2026-01-01", "--out", str(tmp_path / "r.html")]) == 2
        assert "niêm phong" in capsys.readouterr().out


class TestNothingReadable:
    """Trỏ vào kho chỉ có ngày niêm phong: báo một dòng rồi thoát mã 2, không ném traceback."""
    ORB = "strategy.baseline_orb:OpeningRangeBreakout"

    @pytest.mark.parametrize("module,args", [
        ("backtest.robustness", ["--strategy", ORB, "--split", "2026-09-01"]),
        ("backtest.range_forecast", []),
        ("scripts.is_gate", ["--strategy", "strategy.gap_fade:GapFade"]),
        ("backtest.engine", ["--strategy", ORB]),
    ])
    def test_clean_refusal(self, tmp_path, capsys, module, args):
        main = importlib.import_module(module).main
        assert main(["--bars", str(store(tmp_path, good=())), *args]) == 2
        assert "niêm phong" in capsys.readouterr().out


class TestMorningCalls:
    def test_scoring_them_waits_for_the_user(self, tmp_path, capsys, monkeypatch):
        """Luật 23/12/2026 không kể tên phép chấm nhận định sáng (đăng ký 16/11) ⇒ từ chối rõ ràng, không lặng lẽ chấm 0 phiên."""
        from scripts.score_regime_calls import main
        calls = tmp_path / "calls"
        calls.mkdir()
        same = {"vol": {"low": 0.2, "normal": 0.6, "high": 0.2}, "day_type": {"trend": 0.5, "range": 0.5},
                "direction": {"up": 0.3, "flat": 0.4, "down": 0.3}}
        call = {"trade_date": str(C), "debate": same, "single": same}
        monkeypatch.setattr("scripts.score_regime_calls.load_calls", lambda *a: [call])
        assert main(["--calls", str(calls), "--bars", str(store(tmp_path, good=(YARD, C), junk=()))]) == 2
        assert "người dùng" in capsys.readouterr().out


READS = re.compile(r"\b(read_parquet|read_table|read_schema|ParquetFile|ParquetDataset|dataset\.dataset|load_ticks)\(")
MAY_READ = {
    # có hàng rào
    "backtest/engine.py", "backtest/ticks.py", "backtest/cost_audit.py", "scripts/import_entrade_1m.py", "backtest/exam/bars.py",
    # giá NGÀY / dữ liệu ngoài VN30F: luật 23/12/2026 chỉ áp cho nến trong ngày
    "backtest/foreign_flow.py", "backtest/selloff_overnight.py", "backtest/basis_study.py", "backtest/tsmom.py", "backtest/ext_audit.py",
    # bot, tải và kiểm file — không tính lãi lỗ
    "recorder/tick_recorder.py", "recorder/reference.py", "recorder/open_interest.py", "recorder/validate.py", "live/warmup.py",
    "scripts/compare_bars.py", "scripts/import_dashboard_bars.py", "scripts/check_history.py", "scripts/download_history.py",
    "scripts/audit_revisions.py",
}
# paper_check: phát lại chính chiến lược mà bot chạy hôm đó để tìm lỗi kỹ thuật, không in lãi lỗ và không in giá của bản phát lại
MAY_SAY_OPS = {"backtest/fence.py", "live/history.py", "scripts/validate_day.py", "scripts/paper_check.py"}


def sources():
    for p in sorted(REPO.rglob("*.py")):
        rel = p.relative_to(REPO).as_posix()
        if not rel.startswith(("tests/", ".venv/", "venv/")):
            yield rel, p.read_text(encoding="utf-8")


def test_no_new_reader_slips_past_the_fence():
    """Hàm đọc Parquet mới phải đi qua `load_bars_parquet`/`TickStore`, hoặc được thêm vào danh sách này kèm lý do."""
    assert {rel for rel, text in sources() if READS.search(text)} == MAY_READ


def test_only_operations_claim_the_operations_purpose():
    assert {rel for rel, text in sources() if re.search(r"""["']ops["']""", text)} == MAY_SAY_OPS
