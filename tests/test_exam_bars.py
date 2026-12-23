"""Kho nến của phòng thi: đổi mã F1M/F2M, ADR10 từng ngày, bản kê hash. Chỉ nến giả."""
from datetime import date, datetime, time, timedelta

import pandas as pd
import pytest

from backtest.exam import bars as B
from backtest.exam import fake
from backtest.fence import SealedDates
from core import contracts
from core.calendar import TradingCalendar
from core.continuous import HistoryBuilder

CAL = TradingCalendar.from_dates([date(2022, 1, 3)])
VN = "Asia/Ho_Chi_Minh"
# 16/12/2021 là thứ Năm tuần 3 ⇒ đáo hạn VN30F2112
EVE, EXPIRY, AFTER = date(2021, 12, 15), date(2021, 12, 16), date(2021, 12, 17)


def _sessions(first: date, last: date, cal=CAL) -> list[date]:
    out, d = [], first
    while d <= last:
        if cal.is_trading_day(d):
            out.append(d)
        d += timedelta(days=1)
    return out


@pytest.fixture
def store(tmp_path):
    fake.write_store(tmp_path, _sessions(date(2021, 12, 1), date(2022, 1, 14)), CAL, seed=1)
    return tmp_path


class TestLoad:
    def test_rolling_series_become_the_contract_of_that_day(self, store):
        got = B.load(store, date(2021, 12, 14), AFTER, CAL, purpose="exam")
        by_day = {}
        for b in got:
            by_day.setdefault(b.start.date(), set()).add(b.symbol)
        assert by_day[date(2021, 12, 14)] == {"VN30F2112"}
        assert by_day[EVE] == {"VN30F2112", "VN30F2201"}            # cần cả hai để đo chênh roll
        assert by_day[EXPIRY] == {"VN30F2112", "VN30F2201"}         # bot giao dịch F2M hôm đáo hạn
        assert by_day[AFTER] == {"VN30F2201"}

    def test_bars_are_in_time_order_with_vietnam_wall_clock_time(self, store):
        got = B.load(store, EVE, EVE, CAL, purpose="exam")
        assert [b.start for b in got] == sorted(b.start for b in got)
        assert got[0].start == datetime(2021, 12, 15, 9, 0) and got[0].start.tzinfo is None

    def test_volume_is_never_passed_on(self, store):
        """Khối lượng Entrade chưa được kiểm ⇒ ý cần khối lượng không chạy được, ở sân tập cũng như phòng thi."""
        got = B.load(store, EVE, EVE, CAL, purpose="exam")
        assert {(b.volume, b.volume_reliable) for b in got} == {(0, False)}

    def test_only_the_asked_days_come_back(self, store):
        got = B.load(store, EVE, EXPIRY, CAL, purpose="exam")
        assert {b.start.date() for b in got} == {EVE, EXPIRY}

    def test_days_outside_the_purpose_are_refused_before_any_file_is_opened(self, tmp_path):
        with pytest.raises(SealedDates):
            B.load(tmp_path / "không-có-thật", date(2025, 7, 1), date(2025, 7, 31), CAL, purpose="exam")
        with pytest.raises(SealedDates):
            B.load(tmp_path / "không-có-thật", EVE, EXPIRY, CAL, purpose="research")

    def test_missing_store_is_a_clear_error(self, tmp_path):
        with pytest.raises(B.BarsError, match="VN30F1M"):
            B.load(tmp_path, EVE, EXPIRY, CAL, purpose="exam")

    def test_a_price_that_is_not_a_number_is_an_error_not_a_gap(self, store):
        f = store / "VN30F1M" / "2021-12.parquet"
        df = pd.read_parquet(f)
        df.loc[5, "close"] = float("nan")
        df.to_parquet(f)
        with pytest.raises(B.BarsError):
            B.load(store, date(2021, 12, 1), AFTER, CAL, purpose="exam")


    def test_a_bar_on_a_day_the_market_was_closed_is_an_error(self, tmp_path):
        """Lịch nghỉ sai hoặc kho lẫn ngày lạ: dừng, không đoán hợp đồng."""
        fake.write_store(tmp_path, [EVE, EXPIRY, AFTER], TradingCalendar.from_dates([]), seed=1)
        with pytest.raises(B.BarsError, match="2021-12-16"):
            B.load(tmp_path, EVE, AFTER, TradingCalendar.from_dates([EXPIRY]), purpose="exam")


# (ngày trước roll, ngày đáo hạn, phiên sau) của cả ba kỳ có ngày nghỉ chen sát đáo hạn trong cửa sổ thi
HOLIDAY_ROLLS = [("VN30F2301", date(2023, 1, 18), date(2023, 1, 19), date(2023, 1, 27)),
                 ("VN30F2402", date(2024, 2, 7), date(2024, 2, 15), date(2024, 2, 16)),
                 ("VN30F2404", date(2024, 4, 16), date(2024, 4, 17), date(2024, 4, 19))]


class TestRollsNextToHolidays:
    @pytest.mark.parametrize("old,eve,expiry,after", HOLIDAY_ROLLS)
    def test_contract_of_each_day_and_the_roll_gap(self, tmp_path, old, eve, expiry, after):
        cal = TradingCalendar.default()
        assert cal.next_trading_day(eve) == expiry and cal.next_trading_day(expiry) == after
        fake.write_store(tmp_path, [eve, expiry, after], cal, seed=1)
        by_day = {}
        for b in B.load(tmp_path, eve, after, cal, purpose="exam"):
            by_day.setdefault(b.start.date(), set()).add(b.symbol)
        new = (by_day[after]).copy().pop()
        assert by_day == {eve: {old, new}, expiry: {old, new}, after: {new}}
        h = HistoryBuilder(3, lambda d: contracts.trading_contract(d, cal, 1), cal.next_trading_day, gap_minutes=15)
        for b in B.load(tmp_path, eve, after, cal, purpose="exam"):
            h.observe(b)
        r = h.close_day(eve)
        assert r.is_roll_eve and r.gap.gap == pytest.approx(2.0, abs=0.11)        # kho giả đặt F2M cao hơn F1M đúng 2 điểm


class TestAdr:
    def _ranges(self, days, value=20.0):
        return {d: value + i for i, d in enumerate(days)}

    def test_mean_range_of_the_ten_sessions_before(self):
        days = _sessions(date(2021, 11, 1), date(2021, 11, 30))
        adr = B.adr_table(self._ranges(days), CAL)
        assert adr[days[10]] == pytest.approx(sum(20.0 + i for i in range(10)) / 10)
        assert adr[days[11]] == pytest.approx(sum(20.0 + i for i in range(1, 11)) / 10)

    def test_first_ten_sessions_have_none(self):
        days = _sessions(date(2021, 11, 1), date(2021, 11, 30))
        adr = B.adr_table(self._ranges(days), CAL)
        assert [adr[d] for d in days[:10]] == [None] * 10

    def test_after_a_long_hole_it_waits_for_ten_new_sessions(self):
        """Lỗ 03–09/2023: ADR10 của tháng 3 không được dùng cho tháng 9."""
        before, after = _sessions(date(2021, 10, 1), date(2021, 10, 29)), _sessions(date(2021, 12, 1), date(2021, 12, 31))
        adr = B.adr_table(self._ranges(before + after), CAL)
        assert [adr[d] for d in after[:10]] == [None] * 10
        assert adr[after[10]] is not None

    @pytest.mark.parametrize("n_gone,usable", [(1, True), (3, True), (4, False)])
    def test_up_to_three_missing_sessions_are_tolerated(self, n_gone, usable):
        """07/2020 và 03/2024 thủng ba phiên liền hoặc rải rác: mức 3 giữ được 14 ngày chấm mà vẫn không dùng ADR10 cũ."""
        days = _sessions(date(2021, 11, 1), date(2021, 11, 30))
        left = {d: v for d, v in self._ranges(days).items() if d not in days[5:5 + n_gone]}
        assert (B.adr_table(left, CAL)[days[10 + n_gone]] is not None) is usable

    def test_day_ranges_use_the_front_month_only(self, store):
        got = B.load(store, EXPIRY, EXPIRY, CAL, purpose="exam")
        f1 = [b for b in got if b.symbol == "VN30F2112"]
        assert B.day_ranges(got, CAL) == {EXPIRY: pytest.approx(max(b.high for b in f1) - min(b.low for b in f1))}


class TestManifest:
    def test_hash_depends_on_content_not_on_how_parquet_was_written(self, store, tmp_path_factory):
        other = tmp_path_factory.mktemp("kho2")
        for f in store.rglob("*.parquet"):
            g = other / f.relative_to(store)
            g.parent.mkdir(parents=True, exist_ok=True)
            pd.read_parquet(f).sample(frac=1.0, random_state=1).to_parquet(g, compression="gzip", index=False)
        last = date(2022, 1, 14)
        assert B.manifest(store, last) == B.manifest(other, last)

    def test_one_tick_of_difference_is_seen_and_the_month_is_named(self, store):
        last = date(2022, 1, 14)
        want = B.manifest(store, last)
        B.check_manifest(store, want)
        f = store / "VN30F1M" / "2021-12.parquet"
        df = pd.read_parquet(f)
        price = df.loc[7, "high"]
        df.loc[7, "high"] = price + 0.1
        df.to_parquet(f)
        with pytest.raises(B.BarsError) as e:
            B.check_manifest(store, want)
        assert "VN30F1M/2021-12" in str(e.value) and str(price) not in str(e.value)

    def test_missing_and_extra_months_are_seen(self, store):
        want = B.manifest(store, date(2022, 1, 14))
        (store / "VN30F2M" / "2022-01.parquet").unlink()
        with pytest.raises(B.BarsError, match="VN30F2M/2022-01"):
            B.check_manifest(store, want)

    def test_days_after_the_last_day_do_not_matter(self, store):
        """Kho được tải thêm mỗi tháng; phần sau cửa sổ thi không làm đổi bản kê."""
        want = B.manifest(store, date(2021, 12, 31))
        for s in B.SERIES:
            (store / s / "2022-01.parquet").unlink(missing_ok=True)
        B.check_manifest(store, want)

    def test_manifest_holds_counts_and_hashes_only(self, store):
        m = B.manifest(store, date(2022, 1, 14))
        assert set(m) == {"last_day", "months", "sha256"}
        assert m["last_day"] == "2022-01-14"
        for entry in m["months"].values():
            assert set(entry) == {"bars", "days", "sha256"}


class TestFake:
    def test_twin_keeps_time_and_symbol_and_replaces_every_price(self, store):
        real = B.load(store, date(2021, 12, 1), date(2021, 12, 31), CAL, purpose="exam")
        twin = fake.twin(real, seed=7)
        assert [(b.symbol, b.start) for b in twin] == [(b.symbol, b.start) for b in real]
        same = sum(1 for a, b in zip(real, twin) if (a.open, a.high, a.low, a.close) == (b.open, b.high, b.low, b.close))
        assert same < len(real) * 0.02
        assert all(b.low <= min(b.open, b.close) and b.high >= max(b.open, b.close) for b in twin)

    def test_twin_is_repeatable_and_ignores_the_real_prices(self, store):
        real = B.load(store, date(2021, 12, 1), date(2021, 12, 10), CAL, purpose="exam")
        moved = [type(b)(b.symbol, b.start, b.open + 100, b.high + 100, b.low + 100, b.close + 100) for b in real]
        assert [b.close for b in fake.twin(real, seed=7)] == [b.close for b in fake.twin(moved, seed=7)]

    def test_store_has_the_same_shape_as_the_downloaded_one(self, store):
        df = pd.read_parquet(store / "VN30F1M" / "2021-12.parquet")
        assert list(df.columns) == ["ts", "open", "high", "low", "close", "volume"]
        assert str(df["ts"].dt.tz) in (VN, "UTC+07:00")
        labels = set(df[df["ts"].dt.date == EVE]["ts"].dt.time)
        assert {time(9, 0), time(11, 29), time(13, 0), time(14, 29), time(14, 45)} <= labels
        assert time(12, 0) not in labels
