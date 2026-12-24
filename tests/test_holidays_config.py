"""config/holidays.yaml — 2026 đã đối chiếu với dữ liệu ngày VN30 (DNSE, 10/11/2025–06/11/2026).

Dữ liệu thật: đúng 13 ngày thường dưới đây KHÔNG có phiên, mọi ngày thường khác trong khoảng đó đều có phiên.
Sửa danh sách 2026 mà test này đỏ ⇒ đang làm lệch lịch đã được kiểm.
"""
import hashlib
from datetime import date, timedelta

from core import contracts
from core.calendar import TradingCalendar
from core.settings import load_holidays

NO_SESSION_2026 = {date(2026, 1, 1), date(2026, 1, 2), date(2026, 2, 16), date(2026, 2, 17), date(2026, 2, 18),
                   date(2026, 2, 19), date(2026, 2, 20), date(2026, 4, 27), date(2026, 4, 30), date(2026, 5, 1),
                   date(2026, 8, 31), date(2026, 9, 1), date(2026, 9, 2)}


def test_2026_matches_observed_sessions():
    cal = TradingCalendar.default()
    d, end = date(2025, 11, 10), date(2026, 11, 6)
    closed = set()
    while d <= end:
        if d.weekday() < 5 and not cal.is_trading_day(d):
            closed.add(d)
        d += timedelta(days=1)
    assert closed == NO_SESSION_2026


def test_feb_2026_expiry_moves_before_tet():
    cal = TradingCalendar.default()
    assert contracts.contract_expiry("VN30F2602", cal) == date(2026, 2, 13)


class TestExamYears:
    """2018–2024 cho phòng thi. Đối chiếu 23/12/2026 với cột giờ (không đọc giá) của nến Entrade: 1.603 ngày có nến đều là ngày
    giao dịch theo lịch; 130 ngày giao dịch không có nến đều là lỗ đã biết của Entrade (123 ngày trong 03–09/2023)."""

    def test_number_of_sessions_in_the_exam_window(self):
        cal, d, n = TradingCalendar.default(), date(2018, 8, 13), 0
        while d <= date(2025, 7, 21):
            n += cal.is_trading_day(d)
            d += timedelta(days=1)
        assert n == 1603 + 130

    def test_the_exact_dates_are_frozen(self):
        """Hai test đếm ở đây không thấy lỗi dời một ngày nghỉ sang ngày kề; test này thấy."""
        days = sorted(d.isoformat() for d in load_holidays() if d <= date(2025, 7, 21))
        assert len(days) == 78
        assert hashlib.sha256("\n".join(days).encode()).hexdigest() == \
            "4cf40429b26208dc0f3a72bd3ad04e042baa70ea6aed24ad65b0fcd8e912b453"

    def test_only_one_expiry_moved_because_of_a_holiday(self):
        cal = TradingCalendar.default()
        moved = {contracts.contract_name(y, m): contracts.expiry_date(y, m, cal) for y in range(2018, 2026) for m in range(1, 13)
                 if contracts.expiry_date(y, m, cal) != contracts.third_thursday(y, m)}
        assert moved == {"VN30F2404": date(2024, 4, 17)}                 # Giỗ Tổ 18/04/2024


def test_a_year_is_known_only_when_its_holidays_are_filled_in():
    """Thiếu Tết, Giỗ Tổ hay ngày nghỉ bù thì số phiên và ngày đáo hạn đều sai mà không có gì báo. Ngày cuối tuần khai thừa không tính."""
    eight = [date(2030, 1, d) for d in (1, 2, 3, 4, 7, 8, 9, 10)]
    assert not TradingCalendar.from_dates([*eight, date(2030, 1, 5), date(2031, 1, 1)]).known(2030)
    assert TradingCalendar.from_dates([*eight, date(2030, 1, 11)]).known(2030)
    assert TradingCalendar.default().known(2026)
