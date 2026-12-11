"""`scripts/record_oi.py` — chụp OI buổi sáng (dự phòng cho lần chụp 15:30, thêm 11/12/2026). Viết TRƯỚC khi implement.

secdef cập nhật OI ~15:25 sau phiên; task 15:30 chỉ cách ~5 phút. Bản sáng (`time` 08:00 = OI cuối phiên trước) bù khi
15:30 lỡ và cho phép đối chiếu hai bản của cùng một phiên. Ngày nghỉ ⇒ im lặng; lỗi / thiếu / lệch ⇒ Telegram, thoát 1.
"""
from datetime import date, datetime, time

from core.calendar import TradingCalendar
from scripts import record_oi as R

CAL = TradingCalendar.from_dates([date(2026, 12, 14)])
CLOSE = time(14, 45)
SYMS = {date(2026, 12, 11): ["A", "B"], date(2026, 12, 10): ["A"]}


def row(session, sym, conflict=False):
    return {"session": session, "symbol": sym, "contract": f"C{sym}", "open_interest": 1,
            "values": [1, 2] if conflict else [1], "conflict": conflict, "n_snapshots": 2}


def go(now, rows, rec=None, notify_ok=False):
    sent, calls = [], []

    def recorder(at):
        calls.append(at)
        return rec

    code = R.run(now, CAL, recorder=recorder, loader=lambda: rows, symbols_for=lambda d: SYMS.get(d, ["A"]),
                 notify=sent.append, notify_ok=notify_ok)
    return code, sent, calls


def test_holiday_and_weekend_do_nothing():
    for now in (datetime(2026, 12, 14, 8, 15), datetime(2026, 12, 12, 8, 15)):
        code, sent, calls = go(now, [])
        assert (code, sent, calls) == (0, [], [])


def test_ok_is_silent_and_checks_previous_session():
    code, sent, calls = go(datetime(2026, 12, 15, 8, 15), [row(date(2026, 12, 11), "A"), row(date(2026, 12, 11), "B")])
    assert (code, sent) == (0, [])
    assert calls == [datetime(2026, 12, 15, 8, 15)]


def test_notify_ok_sends_summary():
    code, sent, _ = go(datetime(2026, 12, 11, 8, 15), [row(date(2026, 12, 10), "A")], notify_ok=True)
    assert code == 0 and len(sent) == 1 and sent[0].startswith("✅") and "2026-12-10" in sent[0]


def test_record_error_missing_and_conflict_are_reported():
    code, sent, _ = go(datetime(2026, 12, 15, 8, 15), [row(date(2026, 12, 11), "A", conflict=True)], rec="OI lỗi: x")
    assert code == 1 and len(sent) == 1
    msg = sent[0]
    assert msg.startswith("⚠️") and "OI lỗi: x" in msg and "thiếu B" in msg and "lệch" in msg


def test_exceptions_are_caught():
    def boom(*a):
        raise RuntimeError("hỏng")
    sent = []
    code = R.run(datetime(2026, 12, 11, 8, 15), CAL, recorder=boom, loader=boom, symbols_for=lambda d: ["A"],
                 notify=sent.append)
    assert code == 1 and "RuntimeError" in sent[0]
