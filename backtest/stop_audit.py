"""Stop khớp ở đâu trong nến 1 phút? Đo từ tick recorder để điền `exam.stop_fill`, và kết luận hai ô của phòng thi.

Mô hình nến (`BacktestEngine(stop_depth=d)`) cho stop khớp ở: giá stop − 1 bước trượt − d × (giá stop − cực trị nến), theo chiều vị thế.
Ở đây đặt stop GIẢ cách giá một khoảng cố định, giờ cố định, cả hai chiều (không có tín hiệu, không tính lãi lỗ), xem lúc giá khớp
chạm stop thì lệnh thị trường khớp ở đâu, rồi tính d = tổng chênh / tổng quãng, riêng cho từng khoảng cách. Luật chốt trước khi chạy
trên số thật: research/log.md, "Kiểm toán chi phí lần 2" (24/12/2026). Lệnh chạy: `python -m backtest.cost_audit`.
"""
from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta
from typing import Optional, Sequence

import numpy as np

from backtest.cost_audit import NS, AuditConfig, DayBook, Segment, _inside, _ns, _pool, _vn

STOP_POINTS = (2.5, 7.5)            # khoảng 0,1 và 0,3 biên độ ngày cuối 2026
EVERY, WATCH = timedelta(minutes=5), timedelta(minutes=60)
FRESH_FROM, MIN_SESSIONS = date(2026, 11, 28), 10
MARKET_BOUND = 0.1                  # điểm mỗi chiều: trượt 1 bước, spread giả 0
ASSUMED = 0.2                       # điểm mỗi chiều mà `assumed` tính: trượt 1 bước, spread giả 1 bước
LOOP_S = 0.5                        # stop DNSE do bot giữ và chỉ được xét mỗi vòng lặp 1 giây (`live/runner.py`): trung bình trễ thêm nửa vòng
STEP = 0.05


def stop_events(b: DayBook, segments: Sequence[Segment], cfg: AuditConfig, flatten: time) -> dict[float, list[tuple[float, float]]]:
    """{khoảng cách stop: [(giá stop − 1 bước − giá khớp thật, giá stop − cực trị nến)]} theo chiều vị thế, cho mọi stop giả bị chạm trong ngày."""
    out: dict[float, list[tuple[float, float]]] = {dist: [] for dist in STOP_POINTS}
    ok = _inside(b.trade_ns, segments)
    ns, px = b.trade_ns[ok], b.trade_px[ok]                                     # giá đếm bằng số bước
    if not len(ns):
        return out
    first = np.flatnonzero(np.r_[True, np.diff(ns // (60 * NS)) > 0])           # lần khớp mở đầu mỗi nến phút
    low, high = np.minimum.reduceat(px, first), np.maximum.reduceat(px, first)
    tick, stale = cfg.tick_size, cfg.max_quote_age_s
    sent, delay = int(cfg.latency_s * NS), int((cfg.latency_s + LOOP_S) * NS)
    for s, e in segments:
        t, last_out = s, datetime.combine(s.date(), flatten)
        while t < e:
            ref = int(np.searchsorted(ns, _ns(t), side="right")) - 1
            age = b.quote_age_s(_ns(t))
            if cfg.entry_from <= t.time() < cfg.entry_until and ref >= 0 and age is not None and age <= stale:
                lo = int(np.searchsorted(ns, _ns(t) + sent, side="right"))
                hi = int(np.searchsorted(ns, _ns(min(t + WATCH, last_out)), side="left"))
                for dist in STOP_POINTS:
                    for side in (1, -1):
                        stop = int(px[ref]) - side * round(dist / tick)
                        hit = np.flatnonzero((px[lo:hi] - stop) * side <= 0)
                        if not len(hit):
                            continue
                        k = lo + int(hit[0])
                        bar = int(np.searchsorted(first, k, side="right")) - 1
                        arrive = int(ns[k]) + delay
                        if k == first[bar] or b.quote_age_s(arrive) > stale:    # nến mở đã vượt stop: mô hình khớp ở giá mở, không dùng d
                            continue
                        bid, ask = b.quote_at(arrive)[:2]
                        worst = int(low[bar] if side > 0 else high[bar])
                        out[dist].append((side * (stop * tick - (bid if side > 0 else ask)) - tick, side * (stop - worst) * tick))
            t += EVERY
    return out


def stop_depth(days: Sequence[Sequence[tuple[float, float]]]) -> Optional[dict]:
    """d = tổng chênh / tổng quãng; sai số chuẩn bỏ lần lượt từng ngày. Không đo được ⇒ None."""
    sums = np.array([np.sum(d, axis=0) for d in days if len(d)])
    if len(sums) < 2:
        return None
    x, y = sums.T
    if (y.sum() - y <= 0).any():
        return None
    left, n = (x.sum() - x) / (y.sum() - y), len(sums)
    return {"depth": float(x.sum() / y.sum()), "se": float(math.sqrt((n - 1) / n * ((left - left.mean()) ** 2).sum())),
            "n": sum(map(len, days)), "n_days": n}


def fill_value(depth: float, se: float) -> float:
    """Cận trên (d + 2 sai số chuẩn) làm tròn LÊN bội của 0,05, kẹp trong 0..1."""
    return round(min(1.0, max(0.0, math.ceil((depth + 2 * se) / STEP - 1e-9) * STEP)), 2)


def exam_values(days: Sequence[dict]) -> dict:
    """Hai ô `exam.fill_cost`, `exam.stop_fill` theo luật 24/12/2026. Chưa đủ điều kiện ⇒ cả hai None, `why` nói vì sao.

    `days`: kết quả `cost_audit.audit_day` của từng phiên dùng được, thêm "stops" = `stop_events`."""
    market, depth = _pool([d["market"]["values"] for d in days]), {k: stop_depth([d["stops"][k] for d in days]) for k in STOP_POINTS}
    out = {"fill_cost": None, "stop_fill": None, "why": "", "n_days": len(days), "depth": depth,
           "market_upper": None if market["se"] is None else market["mean"] + 2 * market["se"]}
    old = [d["day"] for d in days if d["day"] < FRESH_FROM]
    thin = [k for k, d in depth.items() if d is None or d["n_days"] < MIN_SESSIONS]
    if old:
        out["why"] = f"có phiên trước {FRESH_FROM} ({old[0]}), luật chỉ nhận phiên mới"
    elif len(days) < MIN_SESSIONS:
        out["why"] = f"mới có {len(days)} phiên dùng được, cần ít nhất {MIN_SESSIONS}"
    elif thin:
        out["why"] = f"chưa tới {MIN_SESSIONS} phiên có stop cách {_vn(thin[0], 1)} điểm bị chạm nên không đo được giá khớp stop"
    elif out["market_upper"] > ASSUMED + 1e-9:
        out["why"] = (f"lệnh thị trường tốn tới {_vn(out['market_upper'], 4)} điểm mỗi chiều, hơn cả mức {_vn(ASSUMED, 1)} mà `assumed` tính: phải "
                      "nâng giả định chi phí của backtest trước")
    else:
        out["fill_cost"] = "measured" if out["market_upper"] <= MARKET_BOUND + 1e-9 else "assumed"
        out["stop_fill"] = max(fill_value(d["depth"], d["se"]) for d in depth.values())
    return out


def exam_text(v: dict) -> str:
    """Hai dòng YAML cho `exam:` của config/settings.yaml, hoặc vì sao chưa điền được; rồi các con số đứng sau."""
    lines = [f"Stop cách {_vn(k, 1)} điểm: " + ("không đo được" if d is None else f"chạm {d['n']} lần trong {d['n_days']} phiên, d = {_vn(d['depth'], 3)} ± "
                                                f"{_vn(2 * d['se'], 3)}") for k, d in v["depth"].items()]
    if v["fill_cost"] is None:
        return "\n".join((*lines, f"PHÒNG THI (luật 24/12/2026): chưa điền được hai ô trong mục exam: của settings.yaml, vì {v['why']}."))
    side = "không vượt" if v["fill_cost"] == "measured" else "vượt"
    return "\n".join((
        *lines, "PHÒNG THI (luật 24/12/2026): hai dòng cho mục exam: của config/settings.yaml",
        f"  fill_cost: {v['fill_cost']}",
        f"  stop_fill: {v['stop_fill']}",
        f"Vì: lệnh thị trường có cận trên {_vn(v['market_upper'], 4)} điểm mỗi chiều, {side} mốc {_vn(MARKET_BOUND, 1)}, trên {v['n_days']} phiên; stop thì "
        f"lấy số lớn hơn trong {len(v['depth'])} khoảng cách, cộng 2 sai số chuẩn rồi làm tròn lên."))
