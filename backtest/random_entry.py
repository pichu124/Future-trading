"""Đối chứng vào lệnh NGẪU NHIÊN khớp cặp — CHỈ MÔ TẢ (thêm 12/12/2026; arXiv 2612.14486 §8.1, 2612.13072).

Câu hỏi: P&L của chiến lược đến từ CHỌN THỜI ĐIỂM, hay chỉ từ thiên về một phía + drift của giai đoạn? Mỗi lệnh thật
được thay bằng lệnh cùng chiều, cùng số HĐ, cùng số NẾN giữ, cùng chi phí khứ hồi (`signal_study.round_trip_cost_points`
— phí + thuế hai chiều, trượt + nửa spread mỗi chiều, đúng quy ước engine), vào ở nến ngẫu nhiên có giờ mở trong
[vào sớm nhất, vào muộn nhất) và ra ở nến có giờ mở < `risk.flatten_time`, cùng ngày:

- `same_day`: cùng ngày, cùng hợp đồng với lệnh thật ⇒ còn lại chỉ là kỹ năng chọn giờ trong ngày;
- `any_day` : ngày ngẫu nhiên (đều) trong các ngày có nến, hợp đồng chính của ngày (nhiều nến nhất trong giờ được vào,
  hoà ⇒ khối lượng lớn hơn) ⇒ kỹ năng chọn ngày + giờ, đã trừ phần do thiên một phía + drift.

Giá vào/ra = open của nến (khớp ở nến kế tiếp). Lệnh thật qua đêm, còn mở, hoặc không tìm được nến ⇒ bỏ (đếm
`n_skipped`); P&L thực tế chỉ cộng các lệnh dùng được, lấy `pnl_points` của engine (sau phí, khớp bid/ask + trượt).
`p` = (#mô phỏng ≥ thực tế + 1)/(n_sim + 1) một phía. KHÔNG phải luật kết luận, không cộng `n_trials`.
"""
from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from datetime import date, datetime, time
from typing import Optional, Sequence

import numpy as np

from core.models import Bar

DEFAULT_SIMS = 2000


def _day_groups(bars: Sequence[Bar]) -> dict[tuple[date, str], list[Bar]]:
    g: dict = defaultdict(list)
    for b in bars:
        g[(b.start.date(), b.symbol)].append(b)
    for v in g.values():
        v.sort(key=lambda b: b.start)
    return g


def _diffs(day: list[Bar], n: int, entry_from: time, entry_until: time, exit_by: time) -> np.ndarray:
    """open[i+n] − open[i] cho mọi i hợp lệ của một ngày (một hợp đồng)."""
    out = []
    for i in range(len(day) - n):
        t_in, t_out = day[i].start.time(), day[i + n].start.time()
        if entry_from <= t_in < entry_until and t_out < exit_by:
            out.append(day[i + n].open - day[i].open)
    return np.asarray(out, dtype=float)


def _index(day: list[Bar], ts: datetime) -> Optional[int]:
    ts = ts.replace(second=0, microsecond=0)
    i = bisect_left([b.start for b in day], ts)
    return i if i < len(day) else None


def _stats(sims: np.ndarray, actual: float) -> dict:
    return {"sim_mean": float(sims.mean()), "sim_std": float(sims.std()),
            "q05": float(np.quantile(sims, 0.05)), "q95": float(np.quantile(sims, 0.95)),
            "percentile": float(np.mean(sims < actual - 1e-9)),
            "p": float((np.sum(sims >= actual - 1e-9) + 1) / (len(sims) + 1))}


def random_entry_core(trades, bars: Sequence[Bar], entry_from: time, entry_until: time, exit_by: time,
                      cost_points: float, n_sim: int = DEFAULT_SIMS, seed: int = 42) -> dict:
    groups = _day_groups(bars)
    main_of: dict[date, tuple] = {}                    # ngày → ((số nến trong giờ vào, khối lượng), nến)
    for (d, _sym), day in sorted(groups.items()):
        n_in = sum(entry_from <= b.start.time() < entry_until for b in day)
        key = (n_in, sum(b.volume for b in day))
        if n_in and (d not in main_of or key > main_of[d][0]):
            main_of[d] = (key, day)
    main_days = [v[1] for _, v in sorted(main_of.items())]

    used = []                                           # (side ±1, qty, n nến, mảng same_day, pnl thực)
    skipped = 0
    for t in trades:
        if t.exit_ts is None or t.exit_ts.date() != t.entry_ts.date():
            skipped += 1
            continue
        day = groups.get((t.entry_ts.date(), t.symbol))
        i_in = _index(day, t.entry_ts) if day else None
        i_out = _index(day, t.exit_ts) if day else None
        if i_in is None or i_out is None or i_out < i_in:
            skipped += 1
            continue
        n = i_out - i_in
        same = _diffs(day, n, entry_from, entry_until, exit_by)
        if not len(same):
            skipped += 1
            continue
        used.append((1.0 if t.side == "LONG" else -1.0, t.qty, n, same, float(t.pnl_points)))

    actual = float(sum(u[4] for u in used))
    out = {"n_used": len(used), "n_skipped": skipped, "actual_points": actual, "n_sim": n_sim,
           "cost_points": cost_points, "same_day": None, "any_day": None}
    if not used:
        return out

    rng = np.random.default_rng(seed)
    same_tot = np.zeros(n_sim)
    any_tot = np.zeros(n_sim)
    pool: dict[int, list[np.ndarray]] = {}
    for side, qty, n, same, _ in used:
        same_tot += qty * (side * same[rng.integers(0, len(same), n_sim)] - cost_points)
        if n not in pool:
            pool[n] = [a for a in (_diffs(day, n, entry_from, entry_until, exit_by) for day in main_days) if len(a)]
        days = pool[n] or [same]
        lens = np.array([len(a) for a in days])
        flat = np.concatenate(days)
        starts = np.concatenate(([0], np.cumsum(lens)[:-1]))
        di = rng.integers(0, len(days), n_sim)
        pick = starts[di] + (rng.random(n_sim) * lens[di]).astype(int)
        any_tot += qty * (side * flat[pick] - cost_points)
    out["same_day"] = _stats(same_tot, actual)
    out["any_day"] = _stats(any_tot, actual)
    return out


def random_entry_control(trades, bars: Sequence[Bar], settings, n_sim: int = DEFAULT_SIMS, seed: int = 42) -> dict:
    from backtest.signal_study import round_trip_cost_points, tradable_window

    entry_from, entry_until, exit_by = tradable_window(settings)
    return random_entry_core(trades, bars, entry_from, entry_until, exit_by, round_trip_cost_points(settings),
                             n_sim, seed)


def render(r: dict) -> str:
    head = (f"Đối chứng vào lệnh ngẫu nhiên khớp cặp — CHỈ MÔ TẢ, không phải kiểm định kết luận "
            f"({r['n_used']} lệnh dùng, bỏ {r['n_skipped']}; chi phí {r['cost_points']:.2f} điểm/HĐ/lượt)")
    if not r["n_used"]:
        return head + "\n  không có lệnh trong ngày nào dùng được"
    lines = [head, f"  thực tế: {r['actual_points']:+.1f} điểm sau phí"]
    label = {"same_day": "same_day (cùng ngày — kỹ năng chọn giờ)",
             "any_day": "any_day  (ngày ngẫu nhiên — trừ thiên một phía + drift)"}
    for mode in ("same_day", "any_day"):
        m = r[mode]
        lines.append(f"  {label[mode]}: TB {m['sim_mean']:+.1f} (5–95 %: {m['q05']:+.1f} … {m['q95']:+.1f}), "
                     f"thực tế hơn {m['percentile']:.0%} lần ngẫu nhiên, p {m['p']:.3f}")
    return "\n".join(lines)
