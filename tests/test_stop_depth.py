"""`BacktestEngine(stop_depth=…)`: giá khớp của stop trên nến 1 phút. Mọi con số tính tay (nửa spread 0,1 + trượt 0,1);
paper broker làm tròn giá khớp tới bước gần nhất."""
import math
from datetime import date, datetime, timedelta

import numpy as np
import pytest

from backtest.engine import BacktestEngine
from core.models import Bar, Signal, SignalAction
from test_backtest_engine import SYM, Script, bt_settings, flat, mk


def go(session_cfg, cal, bars, plan, depth, **over):
    return BacktestEngine(bt_settings(session_cfg, **over), Script(plan), calendar=cal, stop_depth=depth).run_bars(bars)


LONG = [mk("10:00", 1350), mk("10:01", 1350), mk("10:02", 1350, h=1351, l=1340.1, c=1342)] + flat("10:03", 3, 1342)
SHORT = [mk("10:00", 1350), mk("10:01", 1350), mk("10:02", 1350, h=1359.9, l=1349, c=1358)] + flat("10:03", 3, 1358)


@pytest.mark.parametrize("depth, px", [(None, 1339.9), (0, 1343.9), (0.5, 1341.9), (1, 1339.9)])
def test_long_stop(session_cfg, cal, depth, px):
    t = go(session_cfg, cal, LONG, {"10:00": ("long", 1344.0)}, depth).trades[0]
    assert (t.exit_reason, t.exit_price) == ("stop", pytest.approx(px))


@pytest.mark.parametrize("depth, px", [(None, 1360.1), (0, 1356.1), (0.5, 1358.1), (1, 1360.1)])
def test_short_stop(session_cfg, cal, depth, px):
    t = go(session_cfg, cal, SHORT, {"10:00": ("short", 1356.0)}, depth).trades[0]
    assert (t.exit_reason, t.exit_price) == ("stop", pytest.approx(px))


def test_bar_opens_beyond_stop_fills_at_open_not_at_better_extreme(session_cfg, cal):
    bars = [mk("10:00", 1350), mk("10:01", 1350), mk("10:02", 1341, h=1342, l=1335, c=1336)] + flat("10:03", 3, 1336)
    px = {d: go(session_cfg, cal, bars, {"10:00": ("long", 1344.0)}, d).trades[0].exit_price for d in (None, 0, 0.2, 1)}
    assert px[None] == pytest.approx(1341.8)                        # cách cũ: khớp ở đỉnh 1342, TỐT hơn giá mở
    assert [px[d] for d in (0, 0.2, 1)] == pytest.approx([1340.8] * 3)


def test_stop_placed_after_entry_at_same_bar_open(session_cfg, cal):
    bars = [mk("10:00", 1350), mk("10:01", 1350, h=1350.5, l=1340, c=1341)] + flat("10:02", 3, 1341)
    t = go(session_cfg, cal, bars, {"10:00": ("long", 1344.0)}, 0).trades[0]
    assert t.entry_ts == datetime(2026, 11, 9, 10, 1, 1) and t.exit_ts.minute == 1
    assert t.exit_price == pytest.approx(1343.9)


@pytest.mark.parametrize("depth, px", [(None, 1335.1), (0, 1345.1), (0.5, 1340.1)])
def test_daily_loss_limit_is_a_second_stop(session_cfg, cal, depth, px):
    # vào 1350,2, phí 0,1 ⇒ lỗ ngày chạm 5 điểm khi giá = 1345,3
    bars = [mk("10:00", 1350), mk("10:01", 1350), mk("10:02", 1350, h=1350.5, l=1335.3, c=1336)] + flat("10:03", 3, 1336)
    t = go(session_cfg, cal, bars, {"10:00": ("long", 1330.0)}, depth, max_daily_loss_points=5).trades[0]
    assert (t.exit_reason, t.exit_price) == ("flatten", pytest.approx(px))


class Chop:
    """Đang phẳng thì vào theo màu nến, stop 0,6 và chốt lời 0,9 điểm; thoát sau 5 nến."""

    def on_bar(self, bar, ctx):
        ts = bar.start + timedelta(minutes=1)
        if ctx.position_qty:
            return [Signal(SignalAction.EXIT, ts, bar.symbol)] if bar.start.minute % 5 == 0 else []
        up = bar.close >= bar.open
        s = 1 if up else -1
        return [Signal(SignalAction.ENTER_LONG if up else SignalAction.ENTER_SHORT, ts, bar.symbol,
                       stop_loss=round(bar.close - 0.6 * s, 1), take_profit=round(bar.close + 0.9 * s, 1))]


def wide_bars(day, n, seed):
    rng, out, p = np.random.default_rng(seed), [], 13500
    for i in range(n):
        path = p + np.concatenate(([0], np.cumsum(rng.integers(-1, 2, 60))))
        t0 = datetime.combine(day, datetime.min.time()) + timedelta(hours=9, minutes=i)
        out.append(Bar(SYM, t0, *(round(int(v) / 10, 1) for v in (path[0], path.max(), path.min(), path[-1])), 10))
        p = int(path[-1])
    return out


def test_depth_changes_only_stop_prices_and_never_beyond_extreme(session_cfg, cal):
    bars = [b for i in range(5) for b in wide_bars(date(2026, 11, 9) + timedelta(days=i), 140, i)]
    s = bt_settings(session_cfg, max_daily_loss_points=500, max_consecutive_losses=99, max_trades_per_day=99)
    runs = {d: BacktestEngine(s, Chop(), calendar=cal, stop_depth=d).run_bars(bars).trades for d in (None, 1, 0.2, 0)}
    first = {(b.start): b for b in bars}
    stops = [t for t in runs[0] if t.exit_reason == "stop"]
    assert len(stops) > 50 and any(t.exit_reason == "take_profit" for t in runs[0])
    key = lambda ts: [(t.entry_ts, t.side, t.entry_price, t.exit_reason) for t in ts]
    assert key(runs[None]) == key(runs[1]) == key(runs[0.2]) == key(runs[0])      # cùng lệnh, cùng lý do thoát
    for a, b, c in zip(runs[1], runs[0.2], runs[0]):
        assert a.gross_points <= b.gross_points + 1e-6 and b.gross_points <= c.gross_points + 1e-6
        if c.exit_reason != "stop":
            assert a.exit_price == b.exit_price == c.exit_price
        else:
            bar = first[c.exit_ts.replace(second=0, microsecond=0)]
            assert bar.low - 0.2 - 1e-6 <= b.exit_price <= bar.high + 0.2 + 1e-6


@pytest.mark.parametrize("latency", [0, 900, 4000, 9000])
def test_any_latency_keeps_time_order_and_never_beyond_extreme(session_cfg, cal, latency):
    s = bt_settings(session_cfg)
    s.raw["paper"]["latency_ms"] = latency
    t = BacktestEngine(s, Script({"10:00": ("long", 1344.0)}), calendar=cal, stop_depth=0.2).run_bars(LONG).trades[0]
    assert t.exit_reason == "stop" and 1339.9 - 1e-6 <= t.exit_price <= 1343.9 + 1e-6


@pytest.mark.parametrize("bad", [-0.1, 1.01, math.nan])
def test_bad_depth_rejected(session_cfg, cal, bad):
    with pytest.raises(ValueError):
        BacktestEngine(bt_settings(session_cfg), Script({}), calendar=cal, stop_depth=bad)


def test_reported_only_when_set(session_cfg, cal):
    assert "stop_depth" not in go(session_cfg, cal, LONG, {}, None).assumptions
    assert go(session_cfg, cal, LONG, {}, 0.2).assumptions["stop_depth"] == 0.2


def test_uses_the_loss_limit_of_the_day(session_cfg, cal):
    """Phòng thi co giới hạn lỗ ngày theo ADR10 (`daily_loss_points`): mức dừng phải theo giới hạn của chính phiên đó."""
    bars = [mk("10:00", 1350), mk("10:01", 1350), mk("10:02", 1350, h=1350.5, l=1335.3, c=1336)] + flat("10:03", 3, 1336)
    t = BacktestEngine(bt_settings(session_cfg), Script({"10:00": ("long", 1330.0)}), calendar=cal, stop_depth=0,
                       daily_loss_points=lambda d: 5.0).run_bars(bars).trades[0]
    assert (t.exit_reason, t.exit_price) == ("flatten", pytest.approx(1345.1))


@pytest.mark.parametrize("depth", [0, 0.25, 1])
def test_bar_opens_beyond_the_daily_loss_limit_fills_at_open(session_cfg, cal, depth):
    """Risk khoá ngày ngay ở tick mở ⇒ mức lỗ ngày phải đọc TRƯỚC tick đó, nếu không lệnh đóng khớp ở cực trị gần giá mở."""
    bars = [mk("10:00", 1350), mk("10:01", 1350), mk("10:02", 1341, h=1342, l=1335, c=1336)] + flat("10:03", 3, 1336)
    t = go(session_cfg, cal, bars, {"10:00": ("long", 1330.0)}, depth, max_daily_loss_points=5).trades[0]
    assert (t.exit_reason, t.exit_price) == ("flatten", pytest.approx(1340.8))
