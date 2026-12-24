"""Đo giá khớp của stop trong nến 1 phút từ tick recorder (`backtest/stop_audit.py`), luật chốt trước ở research/log.md mục 24/12/2026.

Mọi con số tính tay. Mô hình nến cho stop khớp ở: giá stop − 0,1 − d × (giá stop − cực trị nến), lấy dấu theo chiều vị thế."""
import math
from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd
import pytest

from backtest.cost_audit import AuditConfig, DayBook
from backtest.stop_audit import MIN_SESSIONS, STOP_POINTS, exam_values, fill_value, stop_depth, stop_events

DAY = date(2026, 12, 1)
CFG = AuditConfig(tick_size=0.1, latency_s=1.0, timeouts=(10,), entry_from=time(9, 15), entry_until=time(14, 15))
SEGS = [(datetime(2026, 12, 1, 9), datetime(2026, 12, 1, 11, 30)), (datetime(2026, 12, 1, 13), datetime(2026, 12, 1, 14, 30))]


def book(rows):
    """rows: [(giờ, giá khớp hoặc None, bid, ask)]."""
    df = pd.DataFrame([dict(ts=datetime.combine(DAY, time.fromisoformat(t)), last=px, last_qty=1 if px else None, bid=b, ask=a,
                            bid_qty=5, ask_qty=5) for t, px, b, a in rows])
    return DayBook.from_frame(df, 0.1)


def events(rows, flatten=time(14, 25)):
    return stop_events(book(rows), SEGS, CFG, flatten)


CALM = [("09:14:50", 1800.0, 1799.9, 1800.1)]                             # giá tham chiếu lúc 09:15


class TestOneStop:
    def test_long_stop_fills_at_the_bid_standing_when_the_order_arrives(self):
        # stop Long cách 2,5 ⇒ 1797,5; chạm lúc 09:16:20, tới sàn 09:16:21 khi giá mua là 1797,2; đáy nến 1796,5
        rows = CALM + [("09:16:05", 1799.0, 1798.9, 1799.0), ("09:16:20", 1797.5, 1797.4, 1797.6), ("09:16:20.800000", None, 1797.2, 1797.4),
                       ("09:16:21.500000", 1796.9, 1796.8, 1797.0), ("09:16:40", 1796.5, 1796.4, 1796.6), ("09:17:00", 1799.0, 1798.9, 1799.1)]
        assert events(rows) == [pytest.approx((1797.5 - 0.1 - 1797.2, 1797.5 - 1796.5))]

    def test_short_stop_is_the_mirror_image(self):
        rows = CALM + [("09:16:05", 1801.0, 1800.9, 1801.1), ("09:16:20", 1802.6, 1802.5, 1802.7), ("09:16:40", 1803.5, 1803.4, 1803.6),
                       ("09:17:00", 1801.0, 1800.9, 1801.1)]
        assert events(rows) == [pytest.approx((1802.7 - 1802.5 - 0.1, 1803.5 - 1802.5))]

    def test_both_distances_are_watched(self):
        rows = CALM + [("09:16:05", 1799.0, 1798.9, 1799.0), ("09:16:20", 1797.0, 1796.9, 1797.1), ("09:18:05", 1795.0, 1794.9, 1795.1),
                       ("09:18:30", 1792.0, 1791.9, 1792.1)]
        assert STOP_POINTS == (2.5, 7.5)
        assert [y for _, y in events(rows)] == pytest.approx([0.5, 0.5])   # 1797,5 → 1797,0 và 1792,5 → 1792,0

    def test_bar_opening_beyond_the_stop_is_left_out(self):
        """Mô hình nến cho khớp quanh giá mở, không dùng d."""
        rows = CALM + [("09:16:05", 1797.0, 1796.9, 1797.1), ("09:16:20", 1796.0, 1795.9, 1796.1)]
        assert events(rows) == []

    def test_untouched_stop_gives_nothing(self):
        assert events(CALM + [("09:16:05", 1799.0, 1798.9, 1799.1), ("09:16:20", 1797.6, 1797.5, 1797.7)]) == []

    def test_quote_reaching_the_stop_without_a_trade_does_not_trigger(self):
        assert events(CALM + [("09:16:05", 1799.0, 1798.9, 1799.1), ("09:16:20", None, 1797.0, 1799.0), ("09:16:30", 1799.0, 1798.9, 1799.1)]) == []

    def test_trades_before_the_order_reaches_the_exchange_do_not_trigger(self):
        rows = CALM + [("09:15:00.100000", 1800.0, 1799.9, 1800.1), ("09:15:00.900000", 1797.0, 1796.9, 1797.1), ("09:15:02", 1799.0, 1798.9, 1799.1)]
        assert events(rows) == []


class TestWindow:
    def fall(self, at):
        h, m = map(int, at.split(":"))
        return CALM + [(f"{h:02d}:{m:02d}:05", 1799.0, 1798.9, 1799.1), (f"{h:02d}:{m:02d}:20", 1797.0, 1796.9, 1797.1)]

    def test_watched_for_an_hour(self):
        assert len(events(self.fall("10:14"))) == 1 and events(self.fall("10:15")) == []

    def test_not_past_the_flatten_time(self):
        late = [("14:09:50", 1800.0, 1799.9, 1800.1), ("14:20:05", 1799.0, 1798.9, 1799.1), ("14:20:20", 1797.0, 1796.9, 1797.1)]
        assert len(events(late)) == 1 and events(late, flatten=time(14, 20)) == []

    def test_starts_every_five_minutes_inside_the_entry_window(self):
        # giá nằm im rồi rơi một lần lúc 09:31: chỉ các mốc 09:15, 09:20, 09:25, 09:30 có stop đang chờ
        rows = [(f"09:{m:02d}:{s:02d}", 1800.0, 1799.9, 1800.1) for m in range(31) for s in (0, 20, 40)]
        rows += [("09:31:05", 1799.0, 1798.9, 1799.1), ("09:31:20", 1797.0, 1796.9, 1797.1)]
        assert len(events(rows)) == 4

    def test_stale_quotes_are_left_out(self):
        rows = [("09:14:00", 1800.0, 1799.9, 1800.1), ("09:16:05", 1799.0, 1798.9, 1799.1), ("09:16:20", 1797.0, 1796.9, 1797.1)]
        assert events(rows) == []                                          # báo giá cuối trước 09:15 đã cũ 60 giây
        rows = CALM + [("09:16:05", 1799.0, 1798.9, 1799.1), ("09:16:20", 1797.0, None, None)]
        assert len(events(rows)) == 1                                      # báo giá lúc tới sàn mới cũ 16 giây
        rows = CALM + [("09:16:05", 1799.0, None, None), ("09:16:20", 1797.0, None, None)]
        assert events(rows) == []                                          # cũ 91 giây: không biết khớp ở đâu

    def test_prints_outside_continuous_trading_do_not_count(self):
        assert events([("11:24:50", 1800.0, 1799.9, 1800.1), ("11:45:05", 1799.0, 1798.9, 1799.1), ("11:45:20", 1797.0, 1796.9, 1797.1)]) == []

    def test_empty_day(self):
        assert stop_events(DayBook.from_frame(pd.DataFrame(), 0.1), SEGS, CFG, time(14, 25)) == []


class TestDepth:
    def test_ratio_of_sums_and_leave_one_day_out_error(self):
        days = [[(0.1, 1.0), (0.2, 1.0)], [(0.0, 2.0)], [], [(0.5, 1.0)]]
        d = stop_depth(days)
        sums = np.array([[0.3, 2.0], [0.0, 2.0], [0.5, 1.0]])
        left = np.array([0.5 / 3, 0.8 / 3, 0.3 / 4])
        assert d["depth"] == pytest.approx(sums[:, 0].sum() / sums[:, 1].sum()) and (d["n"], d["n_days"]) == (4, 3)
        assert d["se"] == pytest.approx(math.sqrt(2 / 3 * ((left - left.mean()) ** 2).sum()))

    @pytest.mark.parametrize("days", [[], [[]], [[(0.1, 1.0)]], [[(0.1, 0.0)], [(0.2, 0.0)]], [[(0.1, 1.0)], [(0.1, 0.0)]]])
    def test_unmeasurable_is_none(self, days):
        assert stop_depth(days) is None

    @pytest.mark.parametrize("depth, se, want", [(0.03, 0.01, 0.05), (0.03, 0.02, 0.1), (0.05, 0.0, 0.05), (0.1, 0.0, 0.1), (0.15, 0.0, 0.15),
                                                 (-0.2, 0.05, 0.0), (-0.01, 0.005, 0.0), (0.9, 0.2, 1.0), (0.3, 0.0, 0.3)])
    def test_filled_value_is_the_upper_bound_rounded_up(self, depth, se, want):
        got = fill_value(depth, se)
        assert got == want and repr(got) == repr(want)                      # đúng chữ số để chép thẳng vào settings.yaml


def day(i, market, stops, n=400, start=date(2026, 11, 30)):
    return {"day": start + timedelta(days=i), "n_decisions": n, "market": {"values": [market] * n, "mean": market}, "stops": stops}


class TestExamValues:
    GOOD = [day(i, 0.09 + 0.001 * (i % 3), [(0.02 * (i % 2), 1.0)]) for i in range(MIN_SESSIONS)]

    def test_ten_sessions_with_a_low_bound_say_measured(self):
        v = exam_values(self.GOOD)
        assert MIN_SESSIONS == 10 and v["fill_cost"] == "measured" and v["stop_fill"] == 0.05 and v["why"] == ""
        assert v["market_upper"] == pytest.approx(0.0909 + 2 * np.std([0.09, 0.091, 0.092, 0.09, 0.091, 0.092, 0.09, 0.091, 0.092, 0.09], ddof=1)
                                                  / math.sqrt(10), abs=1e-6)

    @pytest.mark.parametrize("market, want", [(0.1, "measured"), (0.1001, "assumed"), (0.3, "assumed")])
    def test_the_bound_itself_still_counts_as_measured(self, market, want):
        assert exam_values([day(i, market, [(0.0, 1.0)]) for i in range(10)])["fill_cost"] == want

    def test_too_few_sessions_say_nothing(self):
        v = exam_values(self.GOOD[:9])
        assert v["fill_cost"] is None and v["stop_fill"] is None and "9 phiên" in v["why"] and "10" in v["why"]

    def test_a_session_before_28_11_says_nothing(self):
        v = exam_values([day(0, 0.05, [(0.0, 1.0)], start=date(2026, 11, 27))] + self.GOOD)
        assert v["fill_cost"] is None and v["stop_fill"] is None and "2026-11-27" in v["why"]

    def test_unmeasurable_stops_leave_both_open(self):
        """Hai ô phải điền cùng lúc từ cùng một lần chạy."""
        for stops in ([], [(0.0, 1.0)]):                                   # không phiên nào, rồi 9 trong 10 phiên có stop bị chạm
            v = exam_values([day(i, 0.09, stops if i else []) for i in range(10)])
            assert v["fill_cost"] is None and v["stop_fill"] is None and "stop" in v["why"]


def test_measured_depth_makes_the_bar_model_agree_with_the_ticks():
    """Giá ngẫu nhiên, spread 1–3 bước: với d đo được (chưa làm tròn), giá thoát trung bình của mô hình nến bằng giá thoát trên tick."""
    rng = np.random.default_rng(5)
    pairs = []
    for _ in range(12):
        t = np.concatenate([np.arange(9 * 3600, 11.5 * 3600, 0.5), np.arange(13 * 3600, 14.5 * 3600, 0.5)])
        p = 18000 + np.cumsum(rng.standard_normal(len(t)) * 0.9)
        sp = rng.choice((1, 2, 3), size=len(t))
        bid = np.floor(p - sp / 2 + 0.5)
        ask = bid + sp
        last = np.where(rng.random(len(t)) < 0.5, ask, bid)
        ts = pd.Timestamp(DAY).value + (t * 1e9).astype(np.int64)
        df = pd.DataFrame({"ts": pd.to_datetime(ts), "last": last / 10, "last_qty": 1, "bid": bid / 10, "ask": ask / 10, "bid_qty": 3, "ask_qty": 3})
        pairs.append(stop_events(DayBook.from_frame(df, 0.1), SEGS, CFG, time(14, 25)))
    d = stop_depth(pairs)
    assert d["n"] > 200 and -0.6 < d["depth"] < 0.3 and 0 < d["se"] < 0.2
    x, y = np.array([e for day_ in pairs for e in day_]).T
    assert abs((x - d["depth"] * y).mean()) < 1e-9 and (y >= 0).all()
