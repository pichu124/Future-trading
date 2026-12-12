"""Sửa 11/12/2026 cho kiểm định cuối ngày — viết cùng `recorder/reference.py`, `scripts/validate_day.py`,
`scripts/download_today.revalidate_days`, `utils/win_console.py`.

Ba lỗi phát hiện từ báo cáo kiểm định 01–10/12/2026:
1. Kiểm định hằng ngày không có giá tham chiếu (chỉ nhận `--ref-price` tay) và tìm bar tham chiếu ở `data/imported/`
   (không còn) ⇒ chưa từng kiểm biên độ ±% và so OHLC.
2. Từ 02/12 (`recorder.also_record`) `data/bars/<ngày>.parquet` gộp bar VN30F2612 + VN30F2701 ⇒ 241 → 346–396 bar/ngày.
3. 01/12 recorder treo ~83 phút (QuickEdit) ⇒ `data/bars/2026-12-01` chỉ 159 bar, không được thay bằng nến sở.
"""
import json
from datetime import date, datetime, timedelta

import pandas as pd
import pytest

from backtest.engine import load_bars_parquet
from core.calendar import TradingCalendar
from core.clock import FakeClock
from core.models import Bar, Tick
from recorder.reference import reference_bars_path, reference_price
from recorder.tick_recorder import TickRecorder
from recorder.validate import write_bars
from tests.test_validate_day import DAY, SYM, at, full_day_ticks

CAL = TradingCalendar.default()
PREV = date(2026, 11, 6)                       # phiên trước thứ Hai 09/11/2026
NEXT_SYM = "VN30F2612"


def _oi(data, day, rows):
    (data / "open_interest").mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_parquet(data / "open_interest" / f"{day.isoformat()}.parquet")


def _hist(data, symbol, day, closes, start=datetime(2026, 11, 9, 10, 0)):
    start = datetime.combine(day, start.time())
    bars = [Bar(symbol, start + timedelta(minutes=i), c, c + 0.2, c - 0.2, c, 10, 60, True) for i, c in enumerate(closes)]
    write_bars(bars, data / "history" / "ohlc1m" / symbol, day, "dnse_history")
    return bars


# ------------------------------------------------------------- giá tham chiếu ----

class TestReferencePrice:
    def test_secdef_of_same_day_wins(self, tmp_path):
        _oi(tmp_path, DAY, [{"contract": SYM, "basic_price": 1352.4, "source_time": datetime(2026, 11, 9, 8, 0)},
                            {"contract": NEXT_SYM, "basic_price": 1360.0, "source_time": datetime(2026, 11, 9, 8, 0)}])
        _hist(tmp_path, SYM, PREV, [1349.0, 1350.0])
        px, src = reference_price(tmp_path, SYM, DAY, CAL)
        assert px == 1352.4 and "secdef" in src

    def test_secdef_from_previous_session_ignored(self, tmp_path):
        """secdef chụp trước giờ mở phiên mới còn basicPrice của phiên cũ ⇒ không dùng."""
        _oi(tmp_path, DAY, [{"contract": SYM, "basic_price": 1300.0, "source_time": datetime(2026, 11, 6, 15, 0)}])
        _hist(tmp_path, SYM, PREV, [1349.0, 1350.5])
        assert reference_price(tmp_path, SYM, DAY, CAL)[0] == 1350.5

    def test_falls_back_to_previous_session_close(self, tmp_path):
        _hist(tmp_path, SYM, PREV, [1349.0, 1351.0, 1350.5])             # nến cuối = ATC
        px, src = reference_price(tmp_path, SYM, DAY, CAL)
        assert px == 1350.5 and str(PREV) in src

    def test_nothing_found_is_none_not_a_guess(self, tmp_path):
        px, why = reference_price(tmp_path, SYM, DAY, CAL)
        assert px is None and "không có" in why

    def test_two_prices_in_session_fall_back_not_raise(self, tmp_path):
        _oi(tmp_path, DAY, [{"contract": SYM, "basic_price": 1352.4, "source_time": datetime(2026, 11, 9, 8, 0)},
                            {"contract": SYM, "basic_price": 1353.0, "source_time": datetime(2026, 11, 9, 9, 0)}])
        _hist(tmp_path, SYM, PREV, [1350.5])
        px, src = reference_price(tmp_path, SYM, DAY, CAL)
        assert px == 1350.5 and "đóng cửa" in src

    def test_evening_secdef_carries_next_session_price_ignored(self, tmp_path):
        """Thật (fixture 09/11/2026): secdef 19:58 ngày D có basicPrice = đóng cửa D = giá tham chiếu D+1."""
        _oi(tmp_path, DAY, [{"contract": SYM, "basic_price": 1352.4, "source_time": datetime(2026, 11, 9, 8, 0)},
                            {"contract": SYM, "basic_price": 1828.0, "source_time": datetime(2026, 11, 9, 19, 58)}])
        assert reference_price(tmp_path, SYM, DAY, CAL)[0] == 1352.4
        _oi(tmp_path, DAY, [{"contract": SYM, "basic_price": 1828.0, "source_time": datetime(2026, 11, 9, 19, 58)}])
        _hist(tmp_path, SYM, PREV, [1350.5])
        assert reference_price(tmp_path, SYM, DAY, CAL)[0] == 1350.5


def test_reference_bars_prefer_imported_then_history(tmp_path):
    assert reference_bars_path(tmp_path, SYM, DAY) is None
    _hist(tmp_path, SYM, DAY, [1350.0])
    assert reference_bars_path(tmp_path, SYM, DAY).parts[-3:] == ("ohlc1m", SYM, f"{DAY}.parquet")
    write_bars([Bar(SYM, at(10, 0), 1, 1, 1, 1, 0, 60, False)], tmp_path / "imported", DAY, "ref")
    assert reference_bars_path(tmp_path, SYM, DAY).parent.name == "imported"


# ------------------------------------------------------------ validate_day.run ----

def _settings(data, session_cfg, **session_override):
    from core.settings import Settings
    return Settings({"paths": {"data_dir": str(data)}, "session": {**session_cfg, **session_override},
                     "contract": {"tick_size_points": 0.1, "daily_limit_pct": 7.0, "roll_days_before_expiry": 1},
                     "feeds": {"primary": "dnse", "feed_divergence_ticks": 3, "feed_stale_seconds": 5}})


def _record(data, ticks):
    rec = TickRecorder(data, FakeClock(at(10, 0)))
    for t in ticks:
        rec.add(t)
    rec.flush()


def _dnse_only(ticks):
    return [t for t in ticks if t.source == "dnse"]


def _with_extra_contract(ticks):
    extra = [Tick(NEXT_SYM, t.ts, last=t.last + 5, last_qty=1, source="dnse") for t in ticks[::10]]
    return ticks + extra


def test_run_finds_reference_price_and_bars_automatically(tmp_path, session_cfg):
    from scripts.validate_day import run
    data = tmp_path / "data"
    _record(data, _dnse_only(full_day_ticks()))
    _hist(data, SYM, PREV, [1349.0, 1350.0])
    _hist(data, SYM, DAY, [1350.1] * 6)
    _, rep = run(DAY, _settings(data, session_cfg))
    assert rep.ref_price == 1350.0 and "đóng cửa" in rep.ref_price_source
    assert rep.sources["dnse"].out_of_band == 0                       # kiểm biên độ đã chạy
    assert rep.reference is not None and rep.reference["minutes_compared"] == 6
    saved = json.loads((data / "validation" / f"{DAY}.json").read_text(encoding="utf-8"))
    assert saved["ref_price"] == 1350.0 and saved["reference_path"].endswith(f"{DAY}.parquet")


def test_manual_ref_price_still_overrides(tmp_path, session_cfg):
    from scripts.validate_day import run
    data = tmp_path / "data"
    _record(data, _dnse_only(full_day_ticks()))
    _hist(data, SYM, PREV, [1200.0])
    _, rep = run(DAY, _settings(data, session_cfg), ref_price=1350.0)
    assert rep.ref_price == 1350.0 and "tay" in rep.ref_price_source and rep.sources["dnse"].out_of_band == 0


def test_bars_file_holds_only_trading_contract_extras_go_to_subfolder(tmp_path, session_cfg):
    from scripts.validate_day import run
    data = tmp_path / "data"
    _record(data, _with_extra_contract(_dnse_only(full_day_ticks())))
    _, rep = run(DAY, _settings(data, session_cfg))
    main = pd.read_parquet(data / "bars" / f"{DAY}.parquet")
    extra = pd.read_parquet(data / "bars" / "extra" / f"{DAY}.parquet")
    assert set(main["symbol"]) == {SYM} and len(main) == 6
    assert set(extra["symbol"]) == {NEXT_SYM}
    assert rep.bars_written["extra_bars"] == len(extra)
    assert f"6 bar (+{len(extra)} bar HĐ ghi thêm)" in rep.summary()      # không còn cộng gộp hai HĐ
    bars, _ = load_bars_parquet(data / "bars")                         # thư mục vẫn đọc được đủ cả hai HĐ
    assert {b.symbol for b in bars} == {SYM, NEXT_SYM}


def test_stale_combined_file_is_rewritten_without_extras(tmp_path, session_cfg):
    from scripts.validate_day import run
    data = tmp_path / "data"
    _record(data, _dnse_only(full_day_ticks()))
    write_bars([Bar(NEXT_SYM, at(10, 0), 1, 1, 1, 1, 0, 60, True)], data / "bars" / "extra", DAY, "dnse")
    run(DAY, _settings(data, session_cfg))
    assert not (data / "bars" / "extra" / f"{DAY}.parquet").exists()
    assert set(pd.read_parquet(data / "bars" / f"{DAY}.parquet")["symbol"]) == {SYM}


def test_incomplete_recorder_day_uses_exchange_bars(tmp_path, session_cfg):
    """Ticks chỉ 10:00–10:05 trong phiên 09:00–14:30 ⇒ khoảng trống ⇒ thay bằng nến sở (cả ngày, không ghép)."""
    from scripts.validate_day import run
    data = tmp_path / "data"
    _record(data, _dnse_only(full_day_ticks()))
    hist = _hist(data, SYM, DAY, [1350.0] * 20, start=datetime(2026, 11, 9, 9, 0))
    code, rep = run(DAY, _settings(data, session_cfg))
    assert code == 1 and "dnse" in rep.incomplete                      # vấn đề recorder vẫn được báo
    df = pd.read_parquet(data / "bars" / f"{DAY}.parquet")
    assert len(df) == len(hist) and set(df["source"]) == {"history"}
    assert rep.bars_written["source"] == "history"
    assert any("nến sở" in n for n in rep.notes)


def test_partial_exchange_file_does_not_replace_longer_recorder_bars(tmp_path, session_cfg):
    """File nến sở tải giữa phiên (ít nến hơn recorder) ⇒ giữ nến recorder."""
    from scripts.validate_day import run
    data = tmp_path / "data"
    _record(data, _dnse_only(full_day_ticks()))
    _hist(data, SYM, DAY, [1350.0] * 3)
    _, rep = run(DAY, _settings(data, session_cfg))
    assert rep.bars_written["source"] == "dnse" and rep.bars_written["bars"] == 6


def test_incomplete_without_exchange_bars_keeps_recorder_and_says_so(tmp_path, session_cfg):
    from scripts.validate_day import run
    data = tmp_path / "data"
    _record(data, _dnse_only(full_day_ticks()))
    _, rep = run(DAY, _settings(data, session_cfg))
    assert rep.bars_written["source"] == "dnse" and len(pd.read_parquet(data / "bars" / f"{DAY}.parquet")) == 6
    assert any("download_today" in n for n in rep.notes)


def test_complete_recorder_day_keeps_recorder_bars(tmp_path, session_cfg):
    from scripts.validate_day import run
    data = tmp_path / "data"
    _record(data, _dnse_only(full_day_ticks()))
    _hist(data, SYM, DAY, [1350.0] * 6)
    _, rep = run(DAY, _settings(data, session_cfg, continuous_am_start="10:00", lunch_start="10:03",
                                continuous_pm_start="10:04", atc_start="10:05"))
    assert rep.incomplete == [] and rep.bars_written["source"] == "dnse"


# ------------------------------------------------------- download_today kiểm lại ----

class TestRevalidation:
    def _json(self, data, day, **kw):
        (data / "validation").mkdir(parents=True, exist_ok=True)
        rep = {"ref_price": 1350.0, "reference": {"minutes_compared": 1}, "incomplete": [],
               "bars_written": {"source": "dnse"}, **kw}
        (data / "validation" / f"{day}.json").write_text(json.dumps(rep), encoding="utf-8")

    def test_needs_revalidation(self, tmp_path):
        from scripts.download_today import needs_revalidation
        p = tmp_path / "validation" / f"{DAY}.json"
        assert needs_revalidation(p)                                     # chưa có
        self._json(tmp_path, DAY)
        assert not needs_revalidation(p)
        self._json(tmp_path, DAY, ref_price=None)
        assert needs_revalidation(p)
        self._json(tmp_path, DAY, reference=None)
        assert needs_revalidation(p)
        self._json(tmp_path, DAY, incomplete=["dnse"])                   # còn nến recorder bị hụt
        assert needs_revalidation(p)
        self._json(tmp_path, DAY, incomplete=["dnse"], bars_written={"source": "history"})
        assert not needs_revalidation(p)
        p.write_text("{hỏng", encoding="utf-8")
        assert needs_revalidation(p)

    def test_only_days_with_raw_and_missing_checks_rerun(self, tmp_path):
        from scripts.download_today import revalidate_days
        days = [date(2026, 11, 5), PREV, DAY]
        for d in days:
            (tmp_path / "raw" / d.isoformat()).mkdir(parents=True)
        self._json(tmp_path, PREV)                                       # 06/11 đã đủ ⇒ bỏ qua
        seen = []

        class Rep:
            issues = ["3 sai lệch OHLC > 2 bước so với tham chiếu (nguồn dnse)", "dnse: 2 khoảng trống > 5s"]

            def summary(self):
                return "tóm tắt"

        def validate(d):
            seen.append(d)
            return 1, Rep()

        msg = revalidate_days(date(2026, 11, 5), date(2026, 11, 10), CAL, tmp_path, validate)
        assert seen == [date(2026, 11, 5), DAY]                          # 10/11 không có raw
        assert "OHLC" in msg and "khoảng trống" not in msg               # khoảng trống đã báo lúc 14:46

    def test_one_failing_day_does_not_stop_the_rest(self, tmp_path):
        from scripts.download_today import revalidate_days
        for d in (PREV, DAY):
            (tmp_path / "raw" / d.isoformat()).mkdir(parents=True)
        seen = []

        class Rep:
            issues = []

            def summary(self):
                return ""

        def validate(d):
            seen.append(d)
            if d == PREV:
                raise ValueError("parquet hỏng")
            return 0, Rep()

        msg = revalidate_days(PREV, DAY, CAL, tmp_path, validate)
        assert seen == [PREV, DAY] and "parquet hỏng" in msg

    def test_quiet_when_nothing_new(self, tmp_path):
        from scripts.download_today import revalidate_days
        assert revalidate_days(DAY, DAY, CAL, tmp_path, lambda d: pytest.fail("không có raw")) is None


def test_download_today_runs_revalidation_after_oi_and_reports(tmp_path):
    from scripts import download_today as D
    order = []
    code = D.run(datetime(2026, 11, 9, 15, 30), CAL,
                 downloader=lambda s, e: order.append("tải") or {"written": 1},
                 checker=lambda d: None, notify=lambda t: order.append(("tin", t)),
                 oi_recorder=lambda now: order.append("oi"),
                 revalidate=lambda s, e: order.append(("kiểm", s, e)) or "kiểm định lại: 2026-11-09: sai lệch OHLC",
                 backup=lambda: order.append("sao lưu"))
    assert code == 1
    assert order[:2] == ["tải", "oi"] and order[2][0] == "kiểm" and order[2][2] == DAY and order[3] == "sao lưu"
    assert "OHLC" in order[-1][1]


def test_download_today_revalidation_error_does_not_crash():
    from scripts import download_today as D
    sent = []

    def boom(s, e):
        raise RuntimeError("đĩa đầy")
    code = D.run(datetime(2026, 11, 9, 15, 30), CAL, downloader=lambda s, e: {}, checker=lambda d: None,
                 notify=sent.append, revalidate=boom)
    assert code == 1 and "đĩa đầy" in sent[0]


# ------------------------------------------------------------- chống treo ----

class FakeKernel:
    def __init__(self, mode=0x01F7, console=True, ok=True):
        self.mode, self.console, self.ok, self.set_to, self.exec_state = mode, console, ok, None, None

    def GetStdHandle(self, n):
        return 7 if self.console else 0

    def GetConsoleMode(self, h, ref):
        ref._obj.value = self.mode
        return 1

    def SetConsoleMode(self, h, mode):
        self.set_to = mode
        return 1 if self.ok else 0

    def SetThreadExecutionState(self, flags):
        self.exec_state = flags
        return 1 if self.ok else 0


class TestWinConsole:
    def test_quick_edit_cleared_other_flags_kept(self):
        from utils.win_console import ENABLE_EXTENDED_FLAGS, ENABLE_QUICK_EDIT_MODE, disable_quick_edit
        k = FakeKernel(mode=0x01F7)
        assert "đã tắt" in disable_quick_edit(k)
        assert not k.set_to & ENABLE_QUICK_EDIT_MODE and k.set_to & ENABLE_EXTENDED_FLAGS
        assert k.set_to & 0x0001 and k.set_to & 0x0100                  # cờ khác giữ nguyên

    def test_already_off_or_no_console_is_noop(self):
        from utils.win_console import disable_quick_edit
        k = FakeKernel(mode=0x0087)
        assert "sẵn" in disable_quick_edit(k) and k.set_to is None
        k = FakeKernel(console=False)
        assert "không có cửa sổ" in disable_quick_edit(k) and k.set_to is None

    def test_failures_reported_not_raised(self):
        from utils.win_console import disable_quick_edit, keep_awake
        assert "thất bại" in disable_quick_edit(FakeKernel(ok=False))
        assert "thất bại" in keep_awake(FakeKernel(ok=False))

        class Broken:
            def GetStdHandle(self, n):
                raise OSError("x")

            def SetThreadExecutionState(self, f):
                raise OSError("y")
        assert "lỗi" in disable_quick_edit(Broken()) and "lỗi" in keep_awake(Broken())

    def test_keep_awake_requests_system_not_display(self):
        from utils.win_console import ES_CONTINUOUS, ES_SYSTEM_REQUIRED, keep_awake
        k = FakeKernel()
        assert "chặn" in keep_awake(k) and k.exec_state == ES_CONTINUOUS | ES_SYSTEM_REQUIRED

    def test_non_windows_noop(self, monkeypatch):
        import utils.win_console as W
        monkeypatch.setattr(W.sys, "platform", "linux")
        assert all("không phải Windows" in x for x in W.guard_process())
