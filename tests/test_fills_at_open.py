"""Lệnh vừa đặt hoặc vừa kích hoạt ở giá mở nến phải gặp lại GIÁ MỞ trước khi gặp cực trị, ở cả hai chế độ `stop_depth`.

Lỗi cũ (phản biện 23/12/2026): ngay sau giá mở, tick giả kế tiếp đã là cực trị gần. LO chốt lời đặt tại giá đang có bán được ở đỉnh khi đỉnh
tới trước; khi đáy tới trước thì nằm chờ và vẫn được đúng giá của nó ⇒ quyền chọn miễn phí, ý không lợi thế vẫn có lãi.
Mọi con số tính tay: trượt 0,1 mỗi chiều, spread giả 0 trừ khi ghi khác.
"""
import math
from datetime import date, datetime, time, timedelta

import numpy as np
import pytest

from backtest.engine import BacktestEngine
from core.models import Bar, Signal, SignalAction
from test_backtest_engine import SYM, Script, bt_settings, flat, mk

DEPTHS = [None, 0, 0.5]
FAR = 1330.0                                                    # stop không bao giờ chạm trong các nến dưới đây


def play(session_cfg, cal, bar, tp, stop=FAR, depth=0, short=False, latency=300, spread=0, after=1346.0):
    """Mua cuối nến 10:00 (đóng 1350), vào ở nến 10:01 = `bar` (mở, cao, thấp, đóng). `short`: soi gương mọi giá quanh 1350."""
    m = (lambda p: round(2700 - p, 1)) if short else (lambda p: p)
    o, h, l, c = (m(x) for x in bar)
    s = bt_settings(session_cfg)
    s.raw["backtest"]["synthetic_spread_ticks"], s.raw["paper"]["latency_ms"] = spread, latency
    plan = {"10:00": ("short" if short else "long", m(stop), None if tp is None else m(tp))}
    bars = [mk("10:00", 1350), mk("10:01", o, max(h, l), min(h, l), c)] + flat("10:02", 3, m(after))
    res = BacktestEngine(s, Script(plan), calendar=cal, stop_depth=depth).run_bars(bars)
    assert [f.price for f in res.fills[:1]] == [pytest.approx(m(bar[0]) + (-0.1 if short else 0.1) * (1 + (spread > 0)))]
    return res, m


# nến vào lệnh, mức chốt lời, giá ra, giây ra
TAKE_PROFIT = {
    "tại giá đang có, đỉnh tới trước: chỉ được đúng giá LO": ((1350, 1352, 1345, 1346), 1350.0, 1350.0, 15),
    "kém giá đang có một bước: khớp ngay ở giá mở trừ trượt": ((1350, 1352, 1345, 1346), 1349.9, 1349.9, 2),
    "nến mở nhảy qua mức chốt lời: khớp ngay ở giá mở trừ trượt": ((1353, 1355, 1345, 1346), 1351.0, 1352.9, 2),
    "tại giá đang có, đáy tới trước: nằm chờ, khớp khi giá quay lại xuyên qua": ((1350, 1355, 1349, 1352), 1350.0, 1350.0, 30),
}


@pytest.mark.parametrize("short", [False, True], ids=["mua", "bán"])
@pytest.mark.parametrize("depth", DEPTHS)
@pytest.mark.parametrize("bar, tp, px, second", TAKE_PROFIT.values(), ids=TAKE_PROFIT)
def test_fresh_take_profit_meets_the_open_first(session_cfg, cal, bar, tp, px, second, depth, short):
    res, m = play(session_cfg, cal, bar, tp, depth=depth, short=short)
    (t,) = res.trades
    assert (t.exit_reason, t.exit_price) == ("take_profit", pytest.approx(m(px)))
    assert t.exit_ts == datetime(2026, 11, 9, 10, 1, second)


@pytest.mark.parametrize("depth", DEPTHS)
def test_take_profit_at_the_open_is_not_filled_by_a_mere_touch(session_cfg, cal, depth):
    res, _ = play(session_cfg, cal, (1350, 1350, 1349, 1349.5), 1350.0, depth=depth, after=1350.0)
    assert res.trades == [] and len(res.open_trades) == 1


@pytest.mark.parametrize("depth", DEPTHS)
def test_take_profit_resting_since_an_earlier_bar_gets_its_own_price(session_cfg, cal, depth):
    """LO đã nằm trên sổ từ nến trước: nến mở nhảy qua thì người đối ứng hưởng phần giá tốt hơn, LO chỉ được đúng giá của nó."""
    bars = flat("10:00", 2) + [mk("10:02", 1360, h=1362, l=1355.5, c=1361)] + flat("10:03", 3, 1361)
    (t,) = BacktestEngine(bt_settings(session_cfg), Script({"10:00": ("long", FAR, 1355.0)}), calendar=cal, stop_depth=depth).run_bars(bars).trades
    assert (t.exit_price, t.exit_ts) == (pytest.approx(1355.0), datetime(2026, 11, 9, 10, 2, 1))


@pytest.mark.parametrize("depth", DEPTHS)
@pytest.mark.parametrize("tp, second", [(1349.9, 15), (1349.8, 2)])
def test_take_profit_with_half_spread(session_cfg, cal, tp, second, depth):
    """Spread 1 bước: bid ở giá mở là 1349,9; sau trượt còn 1349,8 ⇒ LO 1349,9 phải chờ, LO 1349,8 khớp ngay."""
    (t,) = play(session_cfg, cal, (1350, 1352, 1345, 1346), tp, depth=depth, spread=1)[0].trades
    assert (t.exit_price, t.exit_ts.second) == (pytest.approx(tp), second)


@pytest.mark.parametrize("short", [False, True], ids=["mua", "bán"])
@pytest.mark.parametrize("depth", DEPTHS)
def test_fresh_stop_already_crossed_fills_around_the_open(session_cfg, cal, depth, short):
    """Nến mở 1348 đã dưới stop 1349: khớp quanh giá mở, không chờ tới đỉnh 1349 (gần giá mở hơn đáy)."""
    res, m = play(session_cfg, cal, (1348, 1349, 1340, 1342), None, stop=1349.0, depth=depth, short=short)
    (t,) = res.trades
    assert (t.exit_reason, t.exit_price) == ("stop", pytest.approx(m(1347.9)))


@pytest.mark.parametrize("latency", [0, 900, 1500, 3000, 3900])
@pytest.mark.parametrize("depth", DEPTHS)
def test_latency_below_four_seconds_changes_no_price(session_cfg, cal, depth, latency):
    """Độ trễ dài thì lệnh vào cũng lỡ tick mở; cả lệnh vào, chốt lời và stop vẫn khớp quanh giá mở."""
    go = lambda bar, tp, stop=FAR: play(session_cfg, cal, bar, tp, stop, depth, latency=latency)[0].trades[0].exit_price  # noqa: E731
    got = [go(bar, tp) for bar, tp, _, _ in TAKE_PROFIT.values()] + [go((1348, 1349, 1340, 1342), None, 1349.0)]
    assert got == pytest.approx([px for _, _, px, _ in TAKE_PROFIT.values()] + [1347.9])


@pytest.mark.parametrize("depth", DEPTHS)
def test_bars_without_fresh_orders_keep_six_ticks(session_cfg, cal, depth):
    res = BacktestEngine(bt_settings(session_cfg), Script({}), calendar=cal, stop_depth=depth).run_bars(flat("10:00", 5))
    assert res.data_quality["n_ticks"] == 6 * 5


# ------------------------------------------------- không có bữa trưa miễn phí ----

class Scalp:
    """Đang phẳng thì vào, chiều đổi theo phút (không theo giá); chốt lời cách giá đóng `tp` điểm, stop rất xa, thoát sau 5 nến."""

    def __init__(self, tp):
        self.tp, self.age = tp, 0

    def on_bar(self, bar, ctx):
        ts, self.age = bar.start + timedelta(minutes=1), self.age + 1
        if ctx.position_qty:
            return [Signal(SignalAction.EXIT, ts, bar.symbol)] if self.age >= 5 else []
        self.age, s = 0, 1 if (bar.start.minute * 7 + bar.start.day) % 2 else -1
        return [Signal(SignalAction.ENTER_LONG if s > 0 else SignalAction.ENTER_SHORT, ts, bar.symbol,
                       stop_loss=round(bar.close - 50 * s, 1), take_profit=round(bar.close + self.tp * s, 1))]


def lattice(seed, steps=178):
    """Nến gộp từ đường giá đi từng bước ±0,1, không xu hướng (độ lệch chuẩn mỗi phút ~1,3 điểm)."""
    rng, out, p = np.random.default_rng(seed), [], 13500
    for day in (9, 10, 11, 12, 13, 16, 17):
        for start, n in ((time(9), 150), (time(13), 90)):
            for i in range(n):
                path = p + np.concatenate(([0], np.cumsum(rng.choice((-1, 1), steps))))
                p = int(path[-1])
                out.append(Bar(SYM, datetime.combine(date(2026, 11, day), start) + timedelta(minutes=i),
                               *(int(v) / 10 for v in (path[0], path.max(), path.min(), p)), 10))
    return out


@pytest.mark.parametrize("tp, depth", [(0.0, None), (0.0, 0), (-0.1, 0), (0.3, 0)])
def test_no_take_profit_beats_the_cost_on_a_random_walk(session_cfg, cal, tp, depth):
    """Giá không xu hướng ⇒ mọi cách chốt lời đều mất đúng tiền trượt hai chiều (−0,2 trước phí). Trước khi sửa: ~0,0 khi đặt tại giá đóng.

    Trừ chiều × (giá lúc ra − giá mở lúc vào), kỳ vọng 0, để sai số nhỏ hơn."""
    s = bt_settings(session_cfg, max_daily_loss_points=10**6, max_trades_per_day=10**6, max_consecutive_losses=10**6)
    s.raw["backtest"]["synthetic_spread_ticks"] = 0
    x = []
    for seed in range(2):
        bars = lattice(seed)
        by = {b.start: b for b in bars}
        for t in BacktestEngine(s, Scalp(tp), calendar=cal, stop_depth=depth).run_bars(bars).trades:
            enter, leave = (by[ts.replace(second=0, microsecond=0)] for ts in (t.entry_ts, t.exit_ts))
            at = leave.open if t.exit_ts.second < 14 else leave.close
            x.append(t.gross_points - (1 if t.side == "LONG" else -1) * (at - enter.open))
    mean, se = np.mean(x), np.std(x, ddof=1) / math.sqrt(len(x))
    assert len(x) > 600 and se < 0.04
    assert abs(mean + 0.2) < 4 * se, f"{mean:+.3f} ± {se:.3f}"
