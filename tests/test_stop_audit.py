"""Đo giá khớp của stop trong nến 1 phút từ tick recorder (`backtest/stop_audit.py`), luật chốt trước ở research/log.md mục 24/12/2026.

Mọi con số tính tay. Mô hình nến cho stop khớp ở: giá stop − 0,1 − d × (giá stop − cực trị nến), lấy dấu theo chiều vị thế."""
import math
from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd
import pytest

from backtest.cost_audit import AuditConfig, DayBook
from backtest.stop_audit import LOOP_S, MIN_SESSIONS, STOP_POINTS, exam_text, exam_values, fill_value, stop_depth, stop_events

DAY = date(2026, 12, 1)
CFG = AuditConfig(tick_size=0.1, latency_s=0.5, timeouts=(10,), entry_from=time(9, 15), entry_until=time(14, 15))      # stop: trễ 0,5 + 0,5 giây
SEGS = [(datetime(2026, 12, 1, 9), datetime(2026, 12, 1, 11, 30)), (datetime(2026, 12, 1, 13), datetime(2026, 12, 1, 14, 30))]


def book(rows, carried=lambda bid, ask: (bid, ask)):
    """rows: [(giờ, giá khớp hoặc None, bid, ask)]. Có cả giá khớp lẫn báo giá thì thành hai dòng cùng giờ như feed thật: báo giá, rồi lần khớp
    mang theo báo giá mà bot nhận gần nhất (`carried`)."""
    out = []
    for t, px, bid, ask in rows:
        at = datetime.combine(DAY, time.fromisoformat(t))
        if bid is not None:
            out.append(dict(ts=at, last=None, last_qty=None, bid=bid, ask=ask, bid_qty=5, ask_qty=5))
        if px is not None:
            b, a = carried(bid, ask)
            out.append(dict(ts=at, last=px, last_qty=1, bid=b, ask=a, bid_qty=5, ask_qty=5))
    return DayBook.from_frame(pd.DataFrame(out), 0.1)


def by_distance(rows, flatten=time(14, 25), **kw):
    return stop_events(book(rows, **kw), SEGS, CFG, flatten)


def events(rows, flatten=time(14, 25), **kw):
    return [e for found in by_distance(rows, flatten, **kw).values() for e in found]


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
        got = by_distance(rows)                                            # 1797,5 → 1797,0 và 1792,5 → 1792,0
        assert {k: [y for _, y in v] for k, v in got.items()} == {2.5: [pytest.approx(0.5)], 7.5: [pytest.approx(0.5)]}

    def test_the_bot_itself_holds_the_stop_and_looks_once_a_second(self):
        """Stop DNSE do bot giữ, chỉ được xét mỗi vòng lặp (`live/runner.py`): từ lúc giá chạm tới lúc gửi lệnh trung bình thêm nửa vòng."""
        from live.runner import RunnerConfig
        assert LOOP_S == RunnerConfig().tick_s / 2
        rows = CALM + [("09:16:05", 1799.0, 1798.9, 1799.0), ("09:16:20", 1797.5, 1797.4, 1797.6), ("09:16:20.950000", None, 1796.0, 1796.2),
                       ("09:16:21.050000", None, 1795.0, 1795.2), ("09:16:40", 1796.5, 1796.4, 1796.6)]
        assert events(rows) == [pytest.approx((1797.5 - 0.1 - 1796.0, 1797.5 - 1796.5))]      # 0,5 + 0,5 giây: giá mua lúc 09:16:21,0

    def test_the_quote_carried_by_a_trade_is_not_news(self):
        """Tick khớp mang báo giá bot nhận GẦN NHẤT; kênh báo giá tới muộn thì nó cũ hơn báo giá đã có trong sổ."""
        rows = CALM + [("09:16:05", 1799.0, 1798.9, 1799.0), ("09:16:20", None, 1796.9, 1797.0), ("09:16:20.100000", 1797.0, None, None),
                       ("09:16:40", 1796.5, 1796.4, 1796.6)]
        stale = events(rows, carried=lambda bid, ask: (1798.9, 1799.0))
        assert stale == events(rows) == [pytest.approx((1797.5 - 0.1 - 1796.9, 1797.5 - 1796.5))]

    def test_bar_opening_beyond_the_stop_is_left_out(self):
        """Mô hình nến cho khớp quanh giá mở, không dùng d."""
        rows = CALM + [("09:16:05", 1797.0, 1796.9, 1797.1), ("09:16:20", 1796.0, 1795.9, 1796.1)]
        assert events(rows) == []

    def test_untouched_stop_gives_nothing(self):
        assert events(CALM + [("09:16:05", 1799.0, 1798.9, 1799.1), ("09:16:20", 1797.6, 1797.5, 1797.7)]) == []

    def test_quote_reaching_the_stop_without_a_trade_does_not_trigger(self):
        assert events(CALM + [("09:16:05", 1799.0, 1798.9, 1799.1), ("09:16:20", None, 1797.0, 1799.0), ("09:16:30", 1799.0, 1798.9, 1799.1)]) == []

    @pytest.mark.parametrize("at, triggered", [("09:15:00.400000", 0), ("09:15:00.700000", 1)])
    def test_a_stop_counts_from_the_moment_the_position_exists(self, at, triggered):
        """Vị thế có sau 0,5 giây gửi lệnh vào; phần chờ vòng lặp chỉ cộng vào lệnh cắt lỗ."""
        rows = CALM + [("09:15:00.100000", 1800.0, 1799.9, 1800.1), (at, 1797.0, 1796.9, 1797.1), ("09:15:02", 1799.0, 1798.9, 1799.1)]
        assert len(events(rows)) == triggered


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

    def test_no_stop_starts_outside_the_entry_window(self):
        """Mốc 09:10 còn trong giờ cấm vào, mốc 14:15 đã quá giờ vào cuối cùng: chỉ các mốc 14:00, 14:05, 14:10 có stop đang chờ lúc 14:16."""
        early = [("09:09:50", 1800.0, 1799.9, 1800.1), ("09:14:05", 1799.0, 1798.9, 1799.1), ("09:14:20", 1797.0, 1796.9, 1797.1)]
        assert events(early) == []
        late = [(f"14:{m:02d}:{s:02d}", 1800.0, 1799.9, 1800.1) for m in range(16) for s in (0, 20, 40)]
        late += [("14:16:05", 1799.0, 1798.9, 1799.1), ("14:16:20", 1797.0, 1796.9, 1797.1)]
        assert len(events(late)) == 3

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
        assert stop_events(DayBook.from_frame(pd.DataFrame(), 0.1), SEGS, CFG, time(14, 25)) == {2.5: [], 7.5: []}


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


def day(i, market, near, far=((0.0, 1.0),), n=400, start=date(2026, 11, 30)):
    return {"day": start + timedelta(days=i), "n_decisions": n, "market": {"values": [market] * n, "mean": market}, "stops": {2.5: list(near), 7.5: list(far)}}


class TestExamValues:
    GOOD = [day(i, 0.09 + 0.001 * (i % 3), [(0.02 * (i % 2), 1.0)]) for i in range(MIN_SESSIONS)]

    def test_ten_sessions_with_a_low_bound_say_measured(self):
        v = exam_values(self.GOOD)
        assert MIN_SESSIONS == 10 and v["fill_cost"] == "measured" and v["stop_fill"] == 0.05 and v["why"] == ""
        assert v["market_upper"] == pytest.approx(0.0909 + 2 * np.std([0.09, 0.091, 0.092, 0.09, 0.091, 0.092, 0.09, 0.091, 0.092, 0.09], ddof=1)
                                                  / math.sqrt(10), abs=1e-6)

    @pytest.mark.parametrize("market, want", [(0.1, "measured"), (0.1001, "assumed"), (0.2, "assumed")])
    def test_the_bound_itself_still_counts_as_measured(self, market, want):
        assert exam_values([day(i, market, [(0.0, 1.0)]) for i in range(10)])["fill_cost"] == want

    def test_a_cost_above_what_assumed_charges_says_nothing(self):
        """`assumed` tính 0,2 điểm mỗi chiều. Đo ra cao hơn thì máy chấm sẽ dễ dãi: phải nâng giả định của backtest trước (luật 28/11)."""
        v = exam_values([day(i, 0.21, [(0.0, 1.0)]) for i in range(10)])
        assert v["fill_cost"] is None and v["stop_fill"] is None and "0,2" in v["why"]

    @pytest.mark.parametrize("near, far, want", [(0.1, 0.3, 0.3), (0.3, 0.1, 0.3), (-0.5, 0.2, 0.2)])
    def test_the_worse_of_the_two_distances_is_used(self, near, far, want):
        """Gộp chung thì stop gần che mất stop xa, mà stop xa mới là loại các ý hay dùng."""
        assert exam_values([day(i, 0.09, [(near, 1.0)] * 9, [(far, 1.0)]) for i in range(10)])["stop_fill"] == want

    def test_each_distance_carries_its_own_uncertainty(self):
        """d 0,10 rất chắc và d 0,06 rất lung lay: số lớn hơn SAU khi cộng hai sai số chuẩn mới là số được điền."""
        days = [day(i, 0.09, [(0.1, 1.0)], [(0.06 + 0.3 * (-1) ** i, 1.0)]) for i in range(10)]
        d = stop_depth([x["stops"][7.5] for x in days])
        assert d["depth"] == pytest.approx(0.06) and exam_values(days)["stop_fill"] == fill_value(d["depth"], d["se"]) > 0.2

    def test_too_few_sessions_say_nothing(self):
        v = exam_values(self.GOOD[:9])
        assert v["fill_cost"] is None and v["stop_fill"] is None and "9 phiên" in v["why"] and "10" in v["why"]

    def test_a_session_before_28_11_says_nothing(self):
        v = exam_values([day(0, 0.05, [(0.0, 1.0)], start=date(2026, 11, 27))] + self.GOOD)
        assert v["fill_cost"] is None and v["stop_fill"] is None and "2026-11-27" in v["why"]

    @pytest.mark.parametrize("which", [0, 1])
    def test_unmeasurable_stops_leave_both_open(self, which):
        """Hai ô phải điền cùng lúc từ cùng một lần chạy; mỗi khoảng cách đều phải có đủ phiên."""
        hit = [(0.0, 1.0)]
        for found in ([], hit):                                            # không phiên nào, rồi 9 trong 10 phiên có stop bị chạm
            v = exam_values([day(i, 0.09, *((found if i else []) if k == which else hit for k in (0, 1))) for i in range(10)])
            assert v["fill_cost"] is None and v["stop_fill"] is None and ("2,5", "7,5")[which] in v["why"]

    def test_the_text_never_contradicts_itself_at_the_limit(self):
        """Cận trên 0,1001 in ba chữ số là 0,100: đọc như không vượt mốc mà lại ra `assumed`."""
        for market, word in ((0.1001, "vượt mốc 0,1"), (0.1, "không vượt mốc 0,1")):
            text = exam_text(exam_values([day(i, market, [(0.0, 1.0)]) for i in range(10)]))
            assert f"{market:.4f}".replace(".", ",") in text and word in text and ("không vượt" in text) == (market <= 0.1)

    def test_the_text_shows_both_distances(self):
        text = exam_text(exam_values([day(i, 0.09, [(0.1, 1.0)] * 3, [(0.3, 2.0)]) for i in range(10)]))
        assert "2,5 điểm: chạm 30 lần" in text and "0,100" in text and "7,5 điểm: chạm 10 lần" in text and "0,150" in text


def test_measured_depth_makes_the_bar_model_exit_where_the_paper_broker_does(session_cfg):
    """Cùng các stop đó: `PaperBroker` khớp trên từng tick, `BacktestEngine(stop_depth=d)` khớp trên nến 1 phút dựng từ chính tick đó. Với d đo
    được thì giá thoát trung bình phải bằng nhau."""
    import asyncio

    from backtest.engine import BacktestEngine, bars_from_ticks
    from brokers.paper import PaperBroker, PaperConfig
    from core.clock import FakeClock, TradingCalendar
    from core.models import Bar, Order, OrderType, Side, Tick
    from test_backtest_engine import Script, bt_settings
    sym = "VN30F2612"

    def fall(hour, to, low):
        """Giá 1800 nằm im tới phút 16 của giờ `hour`, rơi qua 1797,5 rồi còn 1 giây nữa mới tới `to` (giá mua lúc lệnh tới sàn), đáy nến là `low`."""
        calm = [(f"{hour:02d}:{m:02d}:{s:02d}", 1800.0, 1799.9, 1800.0) for m in range(14, 16) for s in range(0, 60, 10)]
        return calm + [(f"{hour:02d}:16:{a}", px, px, round(px + 0.1, 1)) for a, px in
                       (("05", 1799.0), ("20", 1797.5), ("20.600000", to), ("21", to), ("21.500000", to - 0.1), ("40", low), ("50", 1799.0))]
    parts = {9: fall(9, 1797.0, 1796.0), 10: fall(10, 1796.8, 1795.5), 13: fall(13, 1797.3, 1797.0)}
    found = stop_events(book([r for h in parts for r in parts[h] if r[0][3:5] >= "14"]), SEGS, CFG, time(14, 25))[2.5]
    assert len(found) == 3
    d = sum(x for x, _ in found) / sum(y for _, y in found)
    assert 0.1 < d < 0.4

    real, model = [], []
    for h, rows in parts.items():
        ticks = [Tick(sym, datetime.combine(DAY, time.fromisoformat(t)) + timedelta(milliseconds=ms), last=last, last_qty=1 if last else None, bid=bid, ask=ask,
                      bid_qty=5, ask_qty=5) for t, px, bid, ask in rows for ms, last in ((0, None), (1, px))]
        clock = FakeClock(datetime.combine(DAY, time(h, 15, 30)))
        paper, fills = PaperBroker(PaperConfig(0.1, 0, 0, int(1000 * (CFG.latency_s + LOOP_S)), 0, 1), clock), []
        paper.on_fill(fills.append)
        asyncio.run(paper.place(Order("s", sym, Side.SELL, 1, OrderType.STOP, clock.now(), price=1797.5, tag="stop")))
        for t in ticks:
            if t.ts > clock.now():
                paper.on_tick(t)
        real.append(fills[0].price)
        s = bt_settings(session_cfg, max_daily_loss_points=5000)
        s.raw["backtest"]["synthetic_spread_ticks"] = 0
        bars = [b for b in bars_from_ticks(ticks) if isinstance(b, Bar)]
        run = BacktestEngine(s, Script({f"{h:02d}:14": ("long", 1797.5)}), calendar=TradingCalendar.from_dates([date(2026, 1, 1)]), stop_depth=d).run_bars(bars)
        trade, = run.trades
        assert trade.exit_reason == "stop"
        model.append(trade.exit_price)
    assert real == [1797.0, 1796.8, 1797.3]
    assert sum(model) == pytest.approx(sum(real), abs=0.16)                # engine làm tròn giá stop về bước 0,1: mỗi lần lệch nhiều nhất 0,05
    assert sum(1797.5 - 0.1 - m for m in model) > 0.5                      # d thật sự được dùng: d = 0 thì cả ba lần đều thoát ở 1797,4
