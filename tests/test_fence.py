"""Hàng rào ngày (CLAUDE.md mục 6b, research/log.md 23/12/2026): ai được đọc giá VN30F của ngày nào."""
from datetime import date, timedelta

import pytest

from backtest import fence as F

EXAM = date(2025, 7, 21)
YARD_1, YARD_2 = (date(2025, 7, 22), date(2025, 12, 31)), (date(2026, 3, 25), date(2026, 10, 14))
OOS_A = (date(2026, 1, 1), date(2026, 3, 24))
RESERVED = (date(2026, 10, 15), date(2027, 3, 31))


class TestZones:
    @pytest.mark.parametrize("day,zone", [
        (date(2018, 8, 13), F.EXAM), (EXAM, F.EXAM),
        (YARD_1[0], F.YARD), (YARD_1[1], F.YARD), (YARD_2[0], F.YARD), (YARD_2[1], F.YARD),
        (OOS_A[0], F.OOS_A), (OOS_A[1], F.OOS_A),
        (RESERVED[0], F.RESERVED), (RESERVED[1], F.RESERVED),
        (date(2027, 4, 1), F.NEW), (date(2030, 1, 1), F.NEW),
    ])
    def test_boundaries_are_the_registered_dates(self, day, zone):
        assert F.zone(day) == zone

    def test_every_day_is_in_exactly_one_zone(self):
        d, seen = date(2025, 7, 1), []
        while d < date(2027, 5, 1):
            if not seen or seen[-1] != F.zone(d):
                seen.append(F.zone(d))
            d += timedelta(days=1)
        assert seen == [F.EXAM, F.YARD, F.OOS_A, F.YARD, F.RESERVED, F.NEW]


class TestWhoMayRead:
    def test_research_reads_the_yard_only(self):
        F.check([YARD_1[0], YARD_2[1]])
        for day in (EXAM, OOS_A[0], RESERVED[0], date(2027, 4, 1)):
            with pytest.raises(F.SealedDates):
                F.check([YARD_1[0], day])

    def test_exam_program_reads_the_exam_only(self):
        F.check([date(2018, 8, 13), EXAM], "exam")
        for day in (YARD_1[0], OOS_A[0], RESERVED[0]):
            with pytest.raises(F.SealedDates):
                F.check([day], "exam")

    def test_cost_audit_measures_no_profit_so_it_may_go_on_after_the_reserved_window(self):
        F.check([date(2027, 4, 1)], "cost")
        for purpose in ("research", "#12", "P1"):
            with pytest.raises(F.SealedDates):
                F.check([date(2027, 4, 1)], purpose)

    def test_the_forward_run_reads_new_sessions_only(self):
        """15/10/2026 → 31/03/2027 chỉ cho #12, P1 và kiểm toán chi phí; người dùng chưa quyết ý ĐẠT có được chạy thử trên đó không."""
        F.check([date(2027, 4, 1)], "forward")
        for day in (EXAM, YARD_1[0], OOS_A[0], YARD_2[1], RESERVED[0], RESERVED[1]):
            with pytest.raises(F.SealedDates):
                F.check([day], "forward")

    @pytest.mark.parametrize("purpose", ["#12", "P1", "cost"])
    def test_registered_uses_read_the_reserved_window_and_the_yard_before_it(self, purpose):
        F.check([YARD_2[1], RESERVED[0], RESERVED[1]], purpose)
        for day in (EXAM, OOS_A[1]):
            with pytest.raises(F.SealedDates):
                F.check([day], purpose)

    def test_nobody_reads_oos_a_for_research(self):
        for purpose in F.READERS:
            if purpose != "ops":
                with pytest.raises(F.SealedDates):
                    F.check([OOS_A[0]], purpose)

    def test_running_the_bot_and_keeping_files_healthy_is_not_research(self):
        F.check([EXAM, OOS_A[0], RESERVED[0], date(2027, 4, 1)], "ops")

    def test_unknown_purpose_is_refused(self):
        with pytest.raises(ValueError):
            F.check([YARD_1[0]], "nghiên cứu nhanh")

    def test_no_days_is_fine(self):
        F.check([])


class TestMessage:
    def test_message_names_zone_and_days_and_says_what_to_do(self):
        with pytest.raises(F.SealedDates) as e:
            F.check([YARD_1[0], date(2026, 1, 5), date(2026, 1, 6), date(2026, 11, 2)], what="data/history/ohlc1m")
        text = str(e.value)
        assert "data/history/ohlc1m" in text
        assert F.OOS_A in text and "2 ngày" in text and "2026-01-05" in text
        assert F.RESERVED in text and "2026-11-02" in text
        assert "--from" in text and "--to" in text

    @pytest.mark.parametrize("purpose,days", [
        ("research", "2025-07-22 → 2025-12-31 hoặc 2026-03-25 → 2026-10-14"), ("exam", "tới 2025-07-21"),
        ("#12", "2025-07-22 → 2025-12-31 hoặc 2026-03-25 → 2027-03-31"), ("P1", "hoặc 2026-03-25 → 2027-03-31"),
        ("cost", "2025-07-22 → 2025-12-31 hoặc từ 2026-03-25")])
    def test_message_points_to_the_days_this_purpose_may_read(self, purpose, days):
        with pytest.raises(F.SealedDates) as e:
            F.check([OOS_A[0]], purpose)
        assert f"{days};" in str(e.value)

    def test_it_is_a_value_error_so_old_command_lines_print_it_cleanly(self):
        assert issubclass(F.SealedDates, ValueError)


class TestRegisteredTwelve:
    """Đăng ký #12 (research/log.md): đúng tín hiệu, chân trời, chiều và ngưỡng ⇒ được đọc cửa sổ để dành."""
    ARGS = dict(signal="strategy.signals:basis_deviation", horizon=30, expected_sign=-1, threshold=0.10,
                date_from=date(2026, 10, 15), until=date(2026, 12, 31), today=date(2027, 1, 5))

    def test_the_registered_measurement_is_recognised(self):
        assert F.signal_purpose(**self.ARGS) == "#12"

    @pytest.mark.parametrize("change", [
        dict(signal="strategy.signals:other"), dict(horizon=15), dict(expected_sign=1), dict(threshold=0.2), dict(threshold=None),
        dict(threshold_quantile=0.85), dict(date_from=None), dict(date_from=date(2026, 7, 1)), dict(until=date(2026, 12, 30)), dict(until=None),
    ])
    def test_any_other_measurement_is_plain_research(self, change):
        assert F.signal_purpose(**{**self.ARGS, **change}) == "research"

    def test_the_out_of_sample_window_is_recognised_too(self):
        assert F.signal_purpose(**{**self.ARGS, "date_from": date(2027, 1, 4), "until": date(2027, 3, 31),
                                   "today": date(2027, 4, 1)}) == "#12"

    def test_no_peeking_before_the_window_ends(self):
        with pytest.raises(F.SealedDates, match="chưa kết thúc"):
            F.signal_purpose(**{**self.ARGS, "today": date(2026, 12, 31)})
