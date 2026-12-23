"""P1 — chọn lệnh thị trường hay lệnh giới hạn theo mất cân bằng hàng chờ ở giá tốt nhất. PHÉP ĐO CHI PHÍ, không phải tín hiệu.

    python -m backtest.queue_policy --from 2026-11-28 --to 2027-01-15
    python -m backtest.queue_policy --raw D:\\Future-trading\\data\\raw --from 2026-11-28 --to 2027-01-15

Luật chốt trước 03/12/2026 (research/log.md, mục "P1"):
- I = (KL chờ mua − KL chờ bán) / tổng ở giá tốt nhất lúc ra quyết định t; theo chiều lệnh s·I.
- Chính sách: s·I ≥ 1/3 ⇒ lệnh thị trường; còn lại ⇒ lệnh giới hạn ở giá tốt nhất cùng phía, chờ 30 s rồi đuổi.
  Mô phỏng khớp, độ trễ, thời điểm quyết định: y hệt `backtest.cost_audit`.
- So với luôn lệnh giới hạn 30 s. CHÍNH SÁCH RẺ HƠN ⇔ ≥ 20 phiên VÀ TB ngày của (giới hạn − chính sách) > 0 VÀ p một phía
  (sign-flip theo ngày) < 0,05. Chỉ phiên từ 28/11/2026, bỏ ngày đáo hạn; có phiên trước đó ⇒ không kết luận.
"""
from __future__ import annotations

import argparse
import itertools
import math
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional, Sequence

import numpy as np
import pandas as pd

from backtest import fence
from backtest.cost_audit import (NS, AuditConfig, DayBook, Segment, _mid, _ns, decision_times, limit_then_market,
                                 load_day, market_now)

THETA = 1 / 3
TIMEOUT_S = 30
MIN_DAYS, P_THRESHOLD = 20, 0.05
FRESH_FROM = date(2026, 11, 28)
MID_HORIZONS = (10, 30)
BUCKETS = ((-1.01, -0.6), (-0.6, -0.2), (-0.2, 0.2), (0.2, 0.6), (0.6, 1.01))    # nửa mở [lo, hi)

POLICY_CHEAPER = "CHÍNH SÁCH THEO MẤT CÂN BẰNG RẺ HƠN lệnh giới hạn 30 s (chỉ cho chiến lược dùng lệnh giới hạn thật)"
KEEP_LIMIT = "GIỮ LỆNH GIỚI HẠN 30 s — chính sách không rẻ hơn có ý nghĩa"
NOT_ENOUGH = "CHƯA ĐỦ — dưới 20 phiên"
SEEN_DATA = "KHÔNG KẾT LUẬN — khoảng chạy có phiên trước 28/11/2026 (đã dùng ở kiểm toán chi phí)"


# ------------------------------------------------------------------ luật chọn ----

def imbalance(quote: Optional[tuple]) -> Optional[float]:
    """(bid, ask, bid_qty, ask_qty) ⇒ (bq − aq)/(bq + aq); khối lượng không rõ hoặc tổng 0 ⇒ None."""
    if quote is None or quote[2] is None or quote[3] is None or quote[2] + quote[3] <= 0:
        return None
    return (quote[2] - quote[3]) / (quote[2] + quote[3])


def choose(side: int, imb: float, theta: float = THETA) -> str:
    return "market" if side * imb >= theta - 1e-12 else "limit"


# ------------------------------------------------------------------ một ngày ----

def _mid_move_ticks(b: DayBook, t_ns: int, side: int, horizon_s: int, mid0: float) -> Optional[float]:
    qh = b.quote_at(t_ns + horizon_s * NS)
    return None if qh is None else side * (_mid(qh) - mid0) / b.tick_size


def evaluate_day(b: DayBook, day: date, segments: Sequence[Segment], cfg: AuditConfig,
                 theta: float = THETA, timeout_s: int = TIMEOUT_S) -> dict:
    """Mỗi thời điểm quyết định × hai chiều: thiếu hụt lệnh thị trường, lệnh giới hạn (chờ `timeout_s`), của chính sách."""
    if timeout_s not in cfg.timeouts:
        raise ValueError(f"cfg.timeouts phải có {timeout_s}")
    decisions, skipped = [], 0
    for t in decision_times(day, segments, cfg):
        t_ns = _ns(t)
        q0 = b.quote_at(t_ns)
        age = b.quote_age_s(t_ns)
        imb = imbalance(q0)
        for side in (1, -1):
            m = market_now(b, t_ns, side, cfg) if imb is not None and age is not None and age <= cfg.max_quote_age_s \
                else None
            r = limit_then_market(b, t_ns, side, cfg) if m is not None else None
            if m is None or r is None or r[timeout_s]["shortfall"] is None:
                skipped += 1
                continue
            lim = r[timeout_s]["shortfall"]
            mid0 = _mid(q0)
            decisions.append({"side": side, "si": side * imb, "market": m, "limit": lim,
                              "filled": r[timeout_s]["filled"],
                              "policy": m if choose(side, imb, theta) == "market" else lim,
                              **{f"mid{h}": _mid_move_ticks(b, t_ns, side, h, mid0) for h in MID_HORIZONS}})
    return {"day": day, "decisions": decisions, "skipped": skipped}


# ------------------------------------------------------------------ kiểm định ----

def sign_flip_p(diffs: Sequence[float], n_perm: int = 20000, seed: int = 0) -> float:
    """p một phía cho TB > 0: đổi dấu ngẫu nhiên từng phần tử (chính xác khi ≤ 16 phần tử)."""
    x = np.asarray(diffs, dtype=float)
    n = len(x)
    if n == 0:
        return 1.0
    obs = x.mean() - 1e-12
    if n <= 16:
        signs = np.array(list(itertools.product((1.0, -1.0), repeat=n)))
        return float(((signs * x).mean(axis=1) >= obs).mean())
    rng = np.random.default_rng(seed)
    signs = rng.choice((1.0, -1.0), size=(n_perm, n))
    return float((1 + ((signs * x).mean(axis=1) >= obs).sum()) / (n_perm + 1))


def decide(n_days: int, diff_mean: Optional[float], p: Optional[float], seen: bool) -> str:
    if seen:
        return SEEN_DATA
    if n_days < MIN_DAYS or diff_mean is None or p is None:
        return NOT_ENOUGH
    return POLICY_CHEAPER if diff_mean > 0 and p < P_THRESHOLD else KEEP_LIMIT


def _mean(xs) -> Optional[float]:
    xs = [x for x in xs if x is not None]
    return float(np.mean(xs)) if xs else None


def summarize(days: Sequence[dict]) -> dict:
    days = [d for d in days if d["decisions"]]
    allds = [x for d in days for x in d["decisions"]]
    diffs = [float(np.mean([x["limit"] - x["policy"] for x in d["decisions"]])) for d in days]
    diff_mean = float(np.mean(diffs)) if diffs else None
    p = sign_flip_p(diffs) if diffs else None
    seen = any(d["day"] < FRESH_FROM for d in days)
    buckets = []
    for lo, hi in BUCKETS:
        part = [x for x in allds if lo <= x["si"] < hi]
        buckets.append({"lo": max(lo, -1.0), "hi": min(hi, 1.0), "n": len(part),
                        "market": _mean(x["market"] for x in part), "limit": _mean(x["limit"] for x in part),
                        "fill_rate": _mean(float(x["filled"]) for x in part),
                        **{f"mid{h}": _mean(x[f"mid{h}"] for x in part) for h in MID_HORIZONS}})
    se = float(np.std(diffs, ddof=1) / math.sqrt(len(diffs))) if len(diffs) >= 2 else None
    return {"n_days": len(days), "days": [d["day"] for d in days], "n_decisions": len(allds),
            "skipped": sum(d["skipped"] for d in days),
            "share_market": _mean(float(x["si"] >= THETA - 1e-12) for x in allds),
            "means": {k: _mean(x[k] for x in allds) for k in ("market", "limit", "policy")},
            "diff_mean": diff_mean, "diff_se": se, "p": p, "seen": seen, "buckets": buckets,
            "verdict": decide(len(days), diff_mean, p, seen)}


# ------------------------------------------------------------------ hiển thị / CLI ----

def _vn(x: Optional[float], d: int = 3) -> str:
    return "—" if x is None else f"{x:.{d}f}".replace(".", ",")


def render(s: dict, fees_round_trip: Optional[float] = None) -> str:
    d0, d1 = (s["days"][0], s["days"][-1]) if s["days"] else (None, None)
    lines = [f"P1 — LỆNH THỊ TRƯỜNG / GIỚI HẠN THEO MẤT CÂN BẰNG HÀNG CHỜ: {s['n_days']} phiên ({d0} → {d1}), "
             f"{s['n_decisions']} quyết định (bỏ {s['skipped']}: thiếu KL chờ / báo giá cũ)"]
    if s["n_decisions"]:
        m = s["means"]
        rt = (lambda v: "" if fees_round_trip is None or v is None else f" ⇒ mỗi lượt {_vn(fees_round_trip + 2 * v, 2)}")
        lines += ["Thiếu hụt TB mỗi chiều so với mid lúc quyết định (điểm):",
                  f"  luôn lệnh thị trường        {_vn(m['market'])}{rt(m['market'])}   (chỉ mô tả)",
                  f"  luôn giới hạn {TIMEOUT_S} s rồi đuổi  {_vn(m['limit'])}{rt(m['limit'])}",
                  f"  chính sách (s·I ≥ 1/3 ⇒ TT) {_vn(m['policy'])}{rt(m['policy'])}   — lệnh thị trường "
                  f"{_vn(100 * (s['share_market'] or 0), 1)}% số lần",
                  f"  tiết kiệm so với giới hạn: {_vn(s['diff_mean'])}"
                  + ("" if s["diff_se"] is None else f" ± {_vn(2 * s['diff_se'])}")
                  + f" điểm/chiều (TB theo ngày); p một phía {_vn(s['p'])}",
                  "", "Theo s·I (chỉ mô tả; mid sau 10/30 s tính theo chiều lệnh, đơn vị bước giá):",
                  "  s·I            n     thị trường   giới hạn   khớp     mid 10 s   mid 30 s"]
        for b in s["buckets"]:
            lines.append(f"  [{_vn(b['lo'], 1):>4}; {_vn(b['hi'], 1):>4})  {b['n']:>5}   {_vn(b['market']):>9}   "
                         f"{_vn(b['limit']):>8}   {_vn(None if b['fill_rate'] is None else 100 * b['fill_rate'], 0):>3}%"
                         f"   {_vn(b['mid10'], 2):>8}   {_vn(b['mid30'], 2):>8}")
        lines.append("(Quyết định đầu phút, không gắn tín hiệu ⇒ cận dưới cho tín hiệu theo đà; hàng chờ không tính huỷ ⇒ bi quan.)")
    lines.append(f"\nKẾT LUẬN (luật 03/12/2026): {s['verdict']}")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    from brokers.paper import PaperConfig
    from core.calendar import TradingCalendar
    from core.clock import FakeClock, MarketClock, SessionSchedule
    from core.contracts import is_expiry_day
    from core.settings import MissingSetting, load_settings
    from backtest.signal_study import tradable_window

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", help="thư mục data/raw (mặc định: paths.data_dir/raw)")
    ap.add_argument("--from", dest="date_from", type=date.fromisoformat, default=FRESH_FROM)
    ap.add_argument("--to", dest="date_to", type=date.fromisoformat, default=None)
    ap.add_argument("--source", help="nguồn feed (mặc định feeds.primary hoặc dnse)")
    a = ap.parse_args(argv)
    end = a.date_to or min(date.today(), fence.spans(fence.RESERVED)[-1][1])       # P1 chỉ được đọc tới hết phần để dành
    try:
        fence.check(pd.date_range(a.date_from, max(a.date_from, end)).date, "P1", "--from/--to")       # sau 31/03/2027 `end` đứng trước
        s = load_settings()
        raw = Path(a.raw) if a.raw else s.path("paths.data_dir") / "raw"
        source = a.source or s.get("feeds.primary", "dnse") or "dnse"
        paper = PaperConfig.from_settings(s)
        tick = float(s.require("contract.tick_size_points"))
        fees_rt = 2 * paper.fee_vnd_per_contract / float(s.require("contract.multiplier_vnd_per_point"))
        entry_from, entry_until, _ = tradable_window(s)
        cfg = AuditConfig(tick_size=tick, latency_s=paper.latency_ms / 1000.0, timeouts=(TIMEOUT_S,),
                          entry_from=entry_from, entry_until=entry_until)
        sched = SessionSchedule.from_mapping(s.get("session", {}))
        cal = TradingCalendar.default()
        mclock = MarketClock.from_settings(s, clock=FakeClock(datetime(2000, 1, 3)), calendar=cal)
    except (ValueError, MissingSetting) as exc:
        print(f"❌ {exc}")
        return 2
    results = []
    d = a.date_from
    while d <= end:
        day_dir = raw / d.isoformat()
        if cal.is_trading_day(d) and day_dir.is_dir():
            if is_expiry_day(d, cal):
                print(f"{d}: bỏ — ngày đáo hạn (bot không giao dịch)")
            else:
                sym = mclock.trading_contract(d)
                df = load_day(day_dir, sym, source, purpose="P1")
                if not df.empty:
                    segs = [(datetime.combine(d, sched.continuous_am_start), datetime.combine(d, sched.lunch_start)),
                            (datetime.combine(d, sched.continuous_pm_start), datetime.combine(d, sched.atc_start))]
                    r = evaluate_day(DayBook.from_frame(df, tick), d, segs, cfg)
                    results.append(r)
                    dd = r["decisions"]
                    print(f"{d} {sym}: {len(dd)} quyết định; giới hạn {_vn(_mean(x['limit'] for x in dd))}, "
                          f"chính sách {_vn(_mean(x['policy'] for x in dd))}")
        d += timedelta(days=1)
    if not results:
        print(f"❌ không có dữ liệu recorder nào ({source}) trong {raw} từ {a.date_from} tới {end}")
        return 2
    print(render(summarize(results), fees_rt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
