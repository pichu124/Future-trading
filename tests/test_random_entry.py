"""`backtest/random_entry.py` — đối chứng vào lệnh NGẪU NHIÊN khớp cặp (CHỈ MÔ TẢ, thêm 12/12/2026). Viết TRƯỚC.

arXiv 2612.14486 §8.1 / 2612.13072: tách "thiên về một phía + drift" khỏi "chọn thời điểm". Mỗi lệnh thật được thay bằng
lệnh cùng chiều, cùng số HĐ, cùng số nến giữ, cùng chi phí khứ hồi, vào ở nến ngẫu nhiên trong giờ được vào lệnh và ra
trước giờ đóng vị thế:
- `same_day`: cùng ngày, cùng hợp đồng ⇒ chỉ còn kỹ năng chọn thời điểm trong ngày;
- `any_day` : ngày ngẫu nhiên trong giai đoạn ⇒ kỹ năng chọn ngày + thời điểm, trừ phần do thiên về một phía + drift.
Giá: open của nến vào và nến ra (như quy ước khớp ở nến kế tiếp). Lệnh qua đêm / còn mở / không khớp được nến ⇒ bỏ.
"""
from datetime import date, datetime, time, timedelta

import pytest

from backtest.random_entry import random_entry_core, render
from backtest.report import TradeRecord
from core.models import Bar

E_FROM, E_UNTIL, EXIT_BY = time(9, 15), time(14, 0), time(14, 25)


def day_bars(d: date, opens, sym="F1", start=time(9, 15)):
    t0 = datetime.combine(d, start)
    return [Bar(sym, t0 + timedelta(minutes=i), o, o, o, o, 10) for i, o in enumerate(opens)]


def trade(d: date, side: str, i_in: int, i_out: int, pnl: float, qty: int = 1, sym="F1", start=time(9, 15)):
    t0 = datetime.combine(d, start)
    return TradeRecord(sym, side, qty, t0 + timedelta(minutes=i_in), 0.0, t0 + timedelta(minutes=i_out), 0.0,
                       "exit", pnl, 0.0, 0.0, pnl)


def core(trades, bars, cost=0.0, n_sim=2000, **kw):
    return random_entry_core(trades, bars, E_FROM, E_UNTIL, EXIT_BY, cost, n_sim=n_sim, seed=1, **kw)


D = [date(2026, 12, 1) + timedelta(days=k) for k in range(10)]


def test_constant_drift_random_equals_actual():
    bars = [b for d in D[:3] for b in day_bars(d, [float(i) for i in range(10)])]   # lên 1 điểm mỗi nến
    tr = [trade(D[0], "LONG", 1, 3, 2.0), trade(D[1], "SHORT", 4, 5, -1.0)]
    r = core(tr, bars)
    assert r["n_used"] == 2 and r["n_skipped"] == 0 and r["actual_points"] == pytest.approx(1.0)
    for mode in ("same_day", "any_day"):
        m = r[mode]
        assert m["sim_mean"] == pytest.approx(1.0) and m["sim_std"] == pytest.approx(0.0)
        assert m["p"] == pytest.approx(1.0)                   # mọi lần ngẫu nhiên ≥ thực tế


def test_timing_skill_shows_up_in_same_day():
    zig = [0.0, 10.0] * 6                                       # vào ở đáy giữ 1 nến luôn +10; ngẫu nhiên TB ≈ 0
    bars = [b for d in D for b in day_bars(d, zig)]
    tr = [trade(d, "LONG", 2 * k, 2 * k + 1, 10.0) for d in D for k in range(2)]
    r = core(tr, bars)
    m = r["same_day"]
    assert m["sim_mean"] == pytest.approx(20 * 10 / 11, abs=3) and m["p"] < 0.01 and m["percentile"] > 0.99


def test_day_selection_skill_is_seen_only_by_any_day():
    up = [float(i) for i in range(12)]
    flat = [5.0] * 12
    bars = [b for k, d in enumerate(D) for b in day_bars(d, up if k % 2 == 0 else flat)]
    tr = [trade(d, "LONG", 0, 4, 4.0) for k, d in enumerate(D) if k % 2 == 0]   # chỉ vào ngày tăng
    r = core(tr, bars)
    assert r["same_day"]["p"] == pytest.approx(1.0)        # trong ngày: ngẫu nhiên cũng +4 ⇒ không có kỹ năng giờ
    assert r["any_day"]["sim_mean"] == pytest.approx(10.0, abs=1.5)   # ½ ngày tăng × 5 lệnh × 4 điểm
    assert r["any_day"]["p"] < 0.05


def test_cost_and_qty_scale_random_pnl():
    bars = day_bars(D[0], [float(i) for i in range(10)])
    r = core([trade(D[0], "LONG", 1, 3, 3.0, qty=2)], bars, cost=0.5)
    assert r["same_day"]["sim_mean"] == pytest.approx(2 * 2 - 2 * 0.5)


def test_skips_overnight_open_and_unmatched_trades():
    bars = [b for d in D[:2] for b in day_bars(d, [float(i) for i in range(10)])]
    t_over = trade(D[0], "LONG", 1, 3, 1.0)
    t_over = TradeRecord(**{**t_over.__dict__, "exit_ts": datetime.combine(D[1], time(9, 20))})
    t_open = TradeRecord(**{**trade(D[0], "LONG", 1, 3, 1.0).__dict__, "exit_ts": None})
    t_nobar = trade(D[5], "LONG", 1, 3, 1.0)
    r = core([t_over, t_open, t_nobar, trade(D[0], "LONG", 1, 2, 1.0)], bars)
    assert r["n_used"] == 1 and r["n_skipped"] == 3 and r["actual_points"] == pytest.approx(1.0)


def test_entries_respect_window_and_exit_before_flatten():
    pre = day_bars(D[0], [1000.0, -1000.0] * 5, start=time(9, 0))               # 09:00–09:09: trước giờ được vào
    late = day_bars(D[0], [5000.0] * 10, start=time(14, 25))                     # từ giờ đóng vị thế: không bao giờ ra ở đây
    mid = day_bars(D[0], [float(i) for i in range(20)])
    r = core([trade(D[0], "LONG", 0, 1, 1.0)], pre + mid + late)
    assert r["same_day"]["sim_std"] == pytest.approx(0.0) and r["same_day"]["sim_mean"] == pytest.approx(1.0)


def test_render_says_descriptive_only():
    bars = day_bars(D[0], [float(i) for i in range(10)])
    out = render(core([trade(D[0], "LONG", 1, 3, 2.0)], bars))
    assert "CHỈ MÔ TẢ" in out and "same_day" in out and "any_day" in out


def test_empty_trades():
    r = core([], day_bars(D[0], [1.0] * 5))
    assert r["n_used"] == 0 and r["same_day"] is None and r["any_day"] is None
    assert "không có lệnh" in render(r)
