"""Kho nến của phòng thi: đổi mã F1M/F2M, ADR10 từng ngày, bản kê hash. Chỉ nến giả."""
import io
import os
from dataclasses import replace
from datetime import date, datetime, time, timedelta

import pandas as pd
import pytest

from backtest.exam import bars as B
from backtest.exam import fake
from backtest.exam.rules import RULES
from backtest.fence import SealedDates
from core import contracts
from core.calendar import TradingCalendar
from core.continuous import HistoryBuilder
from core.settings import load_settings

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
    fake.write_store(tmp_path, _sessions(date(2021, 12, 1), date(2022, 1, 14)), seed=1)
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
        with pytest.raises(B.BarsError, match=r"Không có file VN30F1M .*python scripts/import_entrade_1m\.py --symbol VN30F1M"):
            B.load(tmp_path, EVE, EXPIRY, CAL, purpose="exam")

    @pytest.mark.parametrize("col,wrong", [("close", float("nan")), ("open", -1.0), ("high", 1.0), ("low", 9e6)])
    def test_an_impossible_price_is_an_error_not_a_gap(self, store, col, wrong):
        f = store / "VN30F1M" / "2021-12.parquet"
        df = pd.read_parquet(f)
        df.loc[5, col] = wrong
        df.to_parquet(f)
        with pytest.raises(B.BarsError) as e:
            B.load(store, date(2021, 12, 1), AFTER, CAL, purpose="exam")
        assert str(e.value) == f"VN30F1M/2021-12: có giá không hợp lệ hoặc phút trùng. {B.RELOAD}"                # không nêu giá nào

    def test_a_file_that_is_unreadable_or_has_no_time_zone_says_how_to_repair_it(self, store):
        f = store / "VN30F1M" / "2021-12.parquet"
        df = pd.read_parquet(f)
        df.assign(ts=df["ts"].dt.tz_localize(None)).to_parquet(f)
        with pytest.raises(B.BarsError, match="2021-12: cột ts không có múi giờ.*xoá"):
            B.load(store, date(2021, 12, 1), AFTER, CAL, purpose="exam")
        f.write_bytes(b"PAR1")
        with pytest.raises(B.BarsError, match="2021-12: không đọc được file.*xoá"):
            B.load(store, date(2021, 12, 1), AFTER, CAL, purpose="exam")

    @pytest.mark.parametrize("read", [lambda s: B.load(s, date(2021, 12, 1), date(2022, 1, 14), CAL, purpose="exam"),
                                      lambda s: B.manifest(s, date(2022, 1, 14))], ids=["chơi", "lập bản kê"])
    def test_a_month_file_with_bars_of_another_month(self, store, read):
        """Hai file cùng có những phút đó thì engine thấy thời gian đi lùi và nổ, sau khi đã khoá."""
        dec, jan = (store / "VN30F1M" / f"{m}.parquet" for m in ("2021-12", "2022-01"))
        early, late = pd.read_parquet(dec), pd.read_parquet(jan)
        pd.concat([early.tail(300), late]).to_parquet(jan)
        with pytest.raises(B.BarsError, match="VN30F1M/2022-01: có nến của tháng khác.*xoá"):
            read(store)
        late.to_parquet(jan)
        pd.concat([early, late.head(5)]).to_parquet(dec)
        with pytest.raises(B.BarsError, match="VN30F1M/2021-12: có nến của tháng khác"):
            read(store)

    def test_the_same_minute_twice_is_an_error(self, store):
        f = store / "VN30F1M" / "2021-12.parquet"
        df = pd.read_parquet(f)
        pd.concat([df, df.iloc[[5]]]).to_parquet(f)
        with pytest.raises(B.BarsError, match="phút trùng"):
            B.load(store, date(2021, 12, 1), AFTER, CAL, purpose="exam")

    def test_a_bar_on_a_day_the_market_was_closed_is_an_error(self, tmp_path):
        """Lịch nghỉ sai hoặc kho lẫn ngày lạ: dừng, không đoán hợp đồng."""
        fake.write_store(tmp_path, [EVE, EXPIRY, AFTER], seed=1)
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
        fake.write_store(tmp_path, [eve, expiry, after], seed=1)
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


class TestArchived:
    """Một file nến của kho SSI. Bản đầu tiên là bản duy nhất được đọc, nên phải biết ngay là dùng được hay không."""
    DAY = date(2027, 4, 26)

    def table(self):
        at = [datetime.combine(self.DAY, time(9)) + timedelta(minutes=i) for i in range(3)]
        return pd.DataFrame({"symbol": "VN30F2705", "start": at, "open": 10.0, "high": 12.0, "low": 9.0, "close": 11.0, "volume": 5, "interval_s": 60,
                             "volume_reliable": False, "source": "ssi"})

    def read(self, df):
        out = io.BytesIO()
        df.to_parquet(out)
        return B.archived(out.getvalue(), "VN30F2705", self.DAY)

    def test_a_good_file(self):
        got = self.read(self.table())
        assert [(b.symbol, b.start, b.open, b.high, b.low, b.close, b.volume, b.interval_s) for b in got] == [
            ("VN30F2705", datetime(2027, 4, 26, 9, i), 10.0, 12.0, 9.0, 11.0, 0, 60) for i in range(3)]

    @pytest.mark.parametrize("change", [
        {"symbol": ["VN30F2705", "VN30F2705", "VN30F2706"]}, {"interval_s": [60, 60, 300]}, {"interval_s": 300},
        {"start": [datetime(2027, 4, 26, 9), datetime(2027, 4, 26, 9, 1), datetime(2027, 4, 27, 9, 2)]},
        {"start": [datetime(2027, 4, 26, 9), datetime(2027, 4, 26, 9, 1), datetime(2027, 4, 26, 9, 1)]},
        {"high": 10.5}, {"low": 10.5}, {"open": 0.0, "low": 0.0}, {"close": [11.0, 11.0, float("nan")]},
    ])
    def test_a_file_with_anything_strange_is_not_used(self, change):
        assert self.read(self.table().assign(**change)) is None

    def test_an_empty_or_torn_file_is_not_used(self):
        assert self.read(self.table().head(0)) is None and self.read(self.table().drop(columns="low")) is None
        assert B.archived(b"PAR1", "VN30F2705", self.DAY) is None and B.archived(b"", "VN30F2705", self.DAY) is None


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

    def test_a_month_that_the_manifest_does_not_know_is_only_deleted(self, store):
        """04/2023 rỗng lúc lập bản kê, sau này nguồn vá lại: xoá rồi tải lại thì lại y như cũ, lời báo quay vòng."""
        f = store / "VN30F1M" / "2022-01.parquet"
        late = f.read_bytes()
        f.unlink()
        want = B.manifest(store, date(2022, 1, 14))
        f.write_bytes(late)
        with pytest.raises(B.BarsError, match="1 tháng: VN30F1M/2022-01.*Riêng VN30F1M/2022-01 thì bản kê không có: chỉ xoá file, đừng tải lại"):
            B.check_manifest(store, want)

    def test_missing_files_are_known_by_name_without_opening_anything(self, store):
        want = B.manifest(store, date(2022, 1, 14))
        assert B.absent(store, want) == []
        for f in store.rglob("*.parquet"):
            f.write_bytes(b"khong phai parquet")
        assert B.absent(store, want) == []
        (store / "VN30F2M" / "2022-01.parquet").unlink()
        assert B.absent(store, want) == ["VN30F2M/2022-01"]

    def test_days_after_the_last_day_do_not_matter(self, store):
        """Kho được tải thêm mỗi tháng; phần sau cửa sổ thi không làm đổi bản kê."""
        want = B.manifest(store, date(2021, 12, 31))
        for s in B.SERIES:
            (store / s / "2022-01.parquet").unlink(missing_ok=True)
        B.check_manifest(store, want)

    def test_a_month_left_out_on_purpose_is_counted(self, store):
        """Bỏ một tháng xấu khỏi kho rồi lập lại bản kê thì hai bên vẫn khớp nhau; chỉ số phiên nói ra."""
        firsts, last = (date(2021, 12, 1), date(2022, 1, 1)), date(2022, 1, 14)
        rules = replace(RULES, first_day=firsts[0], windows=firsts, sessions=tuple(len(_sessions(d, last)) for d in firsts))
        assert B.too_short(B.manifest(store, last), rules, CAL) == []
        (store / "VN30F1M/2021-12.parquet").unlink()                        # F2M còn đủ thì không bù được
        assert B.too_short(B.manifest(store, last), rules, CAL) == ["kho chỉ có 9 phiên từ 12/2021, phải có 32 phiên"]

    def test_one_lost_session_is_enough_to_refuse(self, store):
        """Luật đếm trên kho thật: đúng từng này phiên. Tải lần đầu mà hụt thì mọi ý về sau thi trên kho thủng."""
        first, last = date(2022, 1, 1), date(2022, 1, 14)
        rules = replace(RULES, first_day=date(2021, 12, 1), windows=(first,), sessions=(len(_sessions(first, last)),))
        f = store / "VN30F1M" / "2021-12.parquet"
        df = pd.read_parquet(f)
        df[df["ts"].dt.date != date(2021, 12, 7)].to_parquet(f)             # trước cửa sổ chấm: vẫn cần cho ADR10 và lịch sử
        assert B.too_short(B.manifest(store, last), rules, CAL) == ["kho chỉ có 31 phiên từ 12/2021, phải có 32 phiên"]
        assert B.thin(B.manifest(store, last), date(2021, 12, 1), CAL) == "2021-12 (1)"

    @pytest.mark.parametrize("days,said", [(1255, []), (1254, ["kho chỉ có 1254 phiên từ 01/2020, phải có 1255 phiên"])])
    def test_no_share_of_the_sessions_is_written_off(self, days, said):
        rules = replace(RULES, first_day=RULES.windows[0], windows=RULES.windows[:1], sessions=RULES.sessions[:1])
        assert B.too_short({"months": {"VN30F1M/2020-01": {"days": days}, "VN30F2M/2020-01": {"days": 9999}}}, rules, CAL) == said

    def test_the_mark_of_a_checked_store(self, store):
        """`bars check` ghi dấu, `run` so dấu trước khi khoá: kho hay bản kê đổi thì dấu cũ hết giá trị. Không mở file nào."""
        want, f = B.manifest(store, date(2021, 12, 31)), store / "VN30F1M" / "2021-12.parquet"
        for g in store.rglob("*.parquet"):
            g.write_bytes(b"khong phai parquet")
        mark = B.stamp(store, want)
        (store / "VN30F1M" / "2022-02.parquet").write_bytes(b"x")              # tải thêm tháng mới sau kỳ thi thì không phải kiểm lại
        assert B.stamp(store, want) == mark
        assert B.stamp(store, {**want, "sha256": "khac"}) != mark
        for change in (lambda: os.utime(f, (1, 1)), lambda: f.write_bytes(b"x"), f.unlink):       # chép đè cùng cỡ; khác cỡ; mất
            was = B.stamp(store, want)
            change()
            assert B.stamp(store, want) != was

    def test_manifest_holds_counts_and_hashes_only(self, store):
        m = B.manifest(store, date(2022, 1, 14))
        assert set(m) == {"last_day", "months", "sha256"}
        assert m["last_day"] == "2022-01-14"
        for entry in m["months"].values():
            assert set(entry) == {"bars", "days", "sha256"}


class TestSurvey:
    """Kho đủ phiên, đủ chênh roll, đủ nến cuối ngày chưa: máy đếm trên nhãn giờ, không ai phải nhìn giá."""

    FROM, TO = date(2021, 12, 1), date(2022, 1, 14)

    def survey(self, store):
        return B.survey(B.load(store, self.FROM, self.TO, CAL, "exam"), self.FROM, self.TO, CAL, load_settings())

    def drop(self, store, series, gone):
        """Bỏ các nến mà `gone(cột ts)` chọn."""
        f = store / series / "2021-12.parquet"
        df = pd.read_parquet(f)
        df[~gone(df["ts"].dt.tz_convert(VN))].to_parquet(f)

    def test_full_store(self, store):
        n = len(_sessions(self.FROM, self.TO))
        assert self.survey(store) == {"sessions": n, "missing": 0, "longest": 0, "rolls": 1, "measured": 1, "bad": []}

    def test_missing_sessions_are_counted(self, store):
        self.drop(store, "VN30F1M", lambda t: t.dt.date.isin([date(2021, 12, 6), date(2021, 12, 7), date(2021, 12, 8), date(2021, 12, 21)]))
        n = len(_sessions(self.FROM, self.TO))
        assert self.survey(store) == {"sessions": n - 4, "missing": 4, "longest": 3, "rolls": 1, "measured": 1, "bad": []}

    def test_a_roll_that_the_second_series_leaves_blind(self, store):
        """F2M tải dở: không đo được chênh giá thì lịch sử bị cắt ở đó, ý cần lịch sử im cả tháng và nhận KHÔNG oan."""
        self.drop(store, "VN30F2M", lambda t: t.dt.date == EVE)
        got = self.survey(store)
        assert got["measured"] == 0 and got["bad"] == ["VN30F2M/2021-12 (ngày 15: không đo được chênh giá lúc đổi hợp đồng)"]

    def test_a_roll_inside_a_real_hole_is_no_fault_of_the_download(self, store):
        """04–09/2023 nguồn không có nến nào của cả hai chuỗi: sáu lần đổi hợp đồng không đo được, tải lại cũng vậy."""
        for series in B.SERIES:
            self.drop(store, series, lambda t: t.dt.date == EVE)
        got = self.survey(store)
        assert got["measured"] == 0 and got["bad"] == []

    def test_a_roll_after_the_last_day_needs_no_gap(self, store):
        """Sân tập hết đúng 14/10/2026, hôm trước ngày đáo hạn: sau đó không chơi nữa thì không cần chênh giá."""
        self.drop(store, "VN30F2M", lambda t: t.dt.date == EVE)
        got = B.survey(B.load(store, self.FROM, EVE, CAL, "exam"), self.FROM, EVE, CAL, load_settings())
        assert (got["rolls"], got["bad"]) == (0, [])

    @pytest.mark.parametrize("day,series", [(date(2021, 12, 21), "VN30F1M"), (EXPIRY, "VN30F2M")])
    def test_a_session_that_breaks_off_before_the_position_can_be_closed(self, store, day, series):
        """Kho thật phiên nào cũng có nến 14:25–14:29. Thiếu thì ý đang giữ vị thế hôm đó khoá xong không chấm được."""
        self.drop(store, series, lambda t: (t.dt.date == day) & (t.dt.time >= time(14, 25)) & (t.dt.time < time(14, 30)))
        assert self.survey(store)["bad"] == [f"{series}/2021-12 (ngày {day.day}: đứt nến trước giờ đóng vị thế 14:25)"]

    @pytest.mark.parametrize("a,b,torn", [((9, 0), (10, 0), True), ((9, 0), (9, 59), False), ((10, 1), (11, 1), True), ((13, 0), (14, 20), True),
                                          ((11, 0), (13, 29), True), ((11, 0), (13, 28), False), ((9, 0), (11, 30), True)])
    def test_an_hour_without_bars_inside_a_session(self, store, a, b, torn):
        """Kho thật: lỗ dài nhất 35 phút. Từ một tiếng trở lên thì máy chấm coi là mất dữ liệu và tự đóng vị thế; nghỉ trưa không tính.
        Cũng bắt được một tháng bị lệch đúng một tiếng."""
        self.drop(store, "VN30F1M", lambda t: (t.dt.date == date(2021, 12, 21)) & (t.dt.time >= time(*a)) & (t.dt.time < time(*b)))
        assert self.survey(store)["bad"] == (["VN30F1M/2021-12 (ngày 21: có lỗ từ một tiếng trở lên)"] if torn else [])


class TestFake:
    def test_store_has_the_same_shape_as_the_downloaded_one(self, store):
        df = pd.read_parquet(store / "VN30F1M" / "2021-12.parquet")
        assert list(df.columns) == ["ts", "open", "high", "low", "close", "volume"]
        assert str(df["ts"].dt.tz) in (VN, "UTC+07:00")
        labels = set(df[df["ts"].dt.date == EVE]["ts"].dt.time)
        assert {time(9, 0), time(11, 29), time(13, 0), time(14, 29), time(14, 45)} <= labels
        assert time(12, 0) not in labels

    def test_rough_store_has_the_defects_of_the_real_one(self, tmp_path):
        """Diễn tập phải gặp đủ thứ có trong kho thật: thiếu phiên, lỗ dài, thiếu 09:00, thiếu phút, lúc êm lúc dữ."""
        days = _sessions(date(2020, 1, 2), date(2021, 6, 30))
        fake.write_store(tmp_path, days, seed=3, rough=True)
        got = B.load(tmp_path, days[0], days[-1], CAL, purpose="exam")
        minutes = {}
        for b in got:
            minutes.setdefault(b.start.date(), set()).add(b.start.time())
        gone = [d for d in days if d not in minutes]
        assert 0.03 < len(gone) / len(days) < 0.25
        assert any(all(d in gone for d in days[i:i + 15]) for i in range(len(days)))
        assert 0.02 < sum(time(9, 0) not in m for m in minutes.values()) / len(minutes) < 0.3
        assert min(map(len, minutes.values())) < 235 and all(time(14, m) in x for x in minutes.values() for m in range(25, 30))
        width = sorted(B.day_ranges(got, CAL).values())
        assert width[-len(width) // 20] > 3 * width[len(width) // 20]
