"""P3 — dự báo biên độ ngày (đỉnh − đáy) của VN30F: HAR / EWMA so với ADR10. CHỈ LÀ DỰ BÁO, không phải tín hiệu.

    python -m backtest.range_forecast --bars data/ssi/ohlc1m
    python -m backtest.range_forecast --bars data/history/ohlc1m data/ssi/ohlc1m

Luật chốt trước 03/12/2026 (research/log.md, mục "P3"):
- Biên độ ngày = đỉnh − đáy của HĐ bot giao dịch ngày đó, phiên liên tục từ `continuous_am_start` tới `close`; ngày chưa
  có nến từ `atc_start` bị bỏ.
- Ứng viên cố định: ADR10 (TB 10 phiên trước), EWMA span 10, HAR mức R(t+1) = b0 + b1·R(t) + b5·TB5(t) + b22·TB22(t)
  (OLS cửa sổ mở rộng, chỉ trên cặp đã biết, ≥ 60 cặp).
- Kết luận: HAR TỐT HƠN ADR10 ⇔ n ≥ 100 VÀ QLIKE TB HAR < ADR10 VÀ Diebold–Mariano một phía (HAC trễ 5) p < 0,05;
  n < 100 ⇒ CHƯA ĐỦ; còn lại ⇒ GIỮ ADR10. Mọi bảng khác chỉ mô tả.
"""
from __future__ import annotations

import argparse
import math
from datetime import date
from typing import Iterable, Optional, Sequence

import numpy as np

from core import contracts
from core.calendar import TradingCalendar
from core.clock import SessionSchedule
from core.models import Bar

HAR_BETTER = "HAR TỐT HƠN ADR10 — chiến lược đăng ký SAU này được chọn HAR thay ADR10 (quyết trước khi chạy)"
KEEP_ADR = "GIỮ ADR10 — HAR không tốt hơn có ý nghĩa"
NOT_ENOUGH = "CHƯA ĐỦ — dưới 100 ngày đánh giá được"
MIN_DAYS, P_THRESHOLD, DM_LAG, MIN_TRAIN = 100, 0.05, 5, 60
LOW_BELOW, HIGH_ABOVE = 0.8, 1.2


# ------------------------------------------------------------------ biên độ ngày ----

def daily_ranges(bars: Iterable[Bar], schedule: SessionSchedule, calendar: TradingCalendar,
                 roll_days: int = 1) -> list[tuple[date, float]]:
    """[(ngày, đỉnh − đáy)] của HĐ bot giao dịch mỗi ngày, phiên liên tục; chỉ ngày đã xong (có nến từ ATC)."""
    by_day: dict[date, list[Bar]] = {}
    wanted: dict[date, str] = {}
    for b in bars:
        d = b.start.date()
        if d not in wanted:
            wanted[d] = contracts.trading_contract(d, calendar, roll_days)
        if not schedule.continuous_am_start <= b.start.time() <= schedule.close:
            continue
        if contracts.resolve_symbol(b.symbol, d, calendar) != wanted[d]:
            continue
        by_day.setdefault(d, []).append(b)
    out = []
    for d in sorted(by_day):
        day = by_day[d]
        if max(b.start for b in day).time() < schedule.atc_start:
            continue
        out.append((d, max(b.high for b in day) - min(b.low for b in day)))
    return out


# ------------------------------------------------------------------ dự báo ----

def adr(history: Sequence[float], n: int = 10) -> Optional[float]:
    return sum(history[-n:]) / n if len(history) >= n else None


def ewma(history: Sequence[float], span: int = 10) -> Optional[float]:
    if not history:
        return None
    a, e = 2.0 / (span + 1), history[0]
    for x in history[1:]:
        e = a * x + (1 - a) * e
    return e


def _har_design(history: Sequence[float]) -> tuple[np.ndarray, np.ndarray]:
    """Cặp (x(t), R(t+1)) với x(t) = [1, R(t), TB5(t), TB22(t)], chỉ khi t ≥ 21 và t+1 còn trong `history`."""
    h = np.asarray(history, dtype=float)
    rows, ys = [], []
    for t in range(21, len(h) - 1):
        rows.append([1.0, h[t], h[t - 4:t + 1].mean(), h[t - 21:t + 1].mean()])
        ys.append(h[t + 1])
    return np.array(rows), np.array(ys)


def har_coef(history: Sequence[float], min_train: int = MIN_TRAIN) -> Optional[np.ndarray]:
    X, y = _har_design(history)
    if len(y) < min_train:
        return None
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    return coef


def har(history: Sequence[float], min_train: int = MIN_TRAIN) -> Optional[float]:
    """Dự báo biên độ phiên KẾ TIẾP chỉ từ `history` (cũ nhất trước)."""
    coef = har_coef(history, min_train)
    if coef is None:
        return None
    h = np.asarray(history, dtype=float)
    x = np.array([1.0, h[-1], h[-5:].mean(), h[-22:].mean()])
    return max(float(x @ coef), 1e-6)


def qlike(y: float, f: float) -> float:
    r = y / f
    return r - math.log(r) - 1.0


# ------------------------------------------------------------------ kiểm định ----

def dm_pvalue(loss_a: Sequence[float], loss_b: Sequence[float], lag: int = DM_LAG) -> float:
    """Diebold–Mariano một phía, H1: b tốt hơn a (TB(loss_a − loss_b) > 0). Phương sai HAC Newey–West, xấp xỉ chuẩn."""
    d = np.asarray(loss_a, dtype=float) - np.asarray(loss_b, dtype=float)
    n = len(d)
    if n < 2:
        return 1.0
    dc = d - d.mean()
    var = float(dc @ dc) / n
    for k in range(1, min(lag, n - 1) + 1):
        var += 2 * (1 - k / (lag + 1)) * float(dc[k:] @ dc[:-k]) / n
    if var <= 0:
        return 1.0 if d.mean() <= 0 else 0.0
    z = d.mean() / math.sqrt(var / n)
    return 0.5 * math.erfc(z / math.sqrt(2))


# ------------------------------------------------------------------ đánh giá ----

def _class(ratio: float) -> str:
    return "low" if ratio < LOW_BELOW else "high" if ratio > HIGH_ABOVE else "normal"


def _class_probs(f: float, adr10: float, residuals: Sequence[float]) -> Optional[dict]:
    """P(lớp biên độ) từ dự báo HAR + phân phối thực nghiệm của ln(R/f) quá khứ (cần ≥ 30 phần dư)."""
    if len(residuals) < 30:
        return None
    res = np.asarray(residuals)
    lo, hi = math.log(LOW_BELOW * adr10 / f), math.log(HIGH_ABOVE * adr10 / f)
    p_low, p_high = float((res < lo).mean()), float((res > hi).mean())
    return {"low": p_low, "normal": 1.0 - p_low - p_high, "high": p_high}


def _brier(probs: dict, outcome: str) -> float:
    return sum((p - (1.0 if c == outcome else 0.0)) ** 2 for c, p in probs.items())


def evaluate(ranges: Sequence[tuple], cost_points: float = 0.87, min_train: int = MIN_TRAIN) -> dict:
    """`ranges` = [(ngày, biên độ)] tăng dần. Mỗi ngày t: dự báo chỉ từ các ngày < t, so với biên độ thực tế ngày t."""
    xs = [float(r) for _, r in ranges]
    rows, residuals, past_classes = [], [], []
    for t in range(len(xs)):
        hist, y = xs[:t], xs[t]
        a10, e10, h = adr(hist, 10), ewma(hist, 10) if len(hist) >= 10 else None, har(hist, min_train)
        if a10 is None or y <= 0:
            continue
        outcome = _class(y / a10)
        row = {"day": ranges[t][0], "y": y, "adr10": a10, "ewma": e10, "har": h, "class": outcome,
               "class_probs": None, "clim_probs": None}
        if h is not None:
            row["class_probs"] = _class_probs(h, a10, residuals)
            k = len(past_classes)
            row["clim_probs"] = {c: (past_classes.count(c) + 1) / (k + 3) for c in ("low", "normal", "high")}
        rows.append(row)
        if h is not None:
            residuals.append(math.log(y / h))
        past_classes.append(outcome)

    ev = [r for r in rows if r["har"] is not None and r["ewma"] is not None]
    n = len(ev)
    rep: dict = {"n": n, "rows": rows, "first": ev[0]["day"] if ev else None, "last": ev[-1]["day"] if ev else None}
    if ev:
        models = ("adr10", "ewma", "har")
        rep["qlike"] = {m: float(np.mean([qlike(r["y"], r[m]) for r in ev])) for m in models}
        rep["mse"] = {m: float(np.mean([(r["y"] - r[m]) ** 2 for r in ev])) for m in models}
        rep["p_har_vs_adr"] = dm_pvalue([qlike(r["y"], r["adr10"]) for r in ev], [qlike(r["y"], r["har"]) for r in ev])
        rep["p_ewma_vs_adr"] = dm_pvalue([qlike(r["y"], r["adr10"]) for r in ev],
                                         [qlike(r["y"], r["ewma"]) for r in ev])
        rep["har_coef"] = [float(c) for c in har_coef(xs, min_train)] if har_coef(xs, min_train) is not None else None
        order = sorted(ev, key=lambda r: r["har"])
        k = len(order)
        rep["terciles"] = []
        for i in range(3):
            part = order[i * k // 3:(i + 1) * k // 3]
            mr = float(np.mean([r["y"] for r in part])) if part else float("nan")
            rep["terciles"].append({"n": len(part), "forecast_lo": part[0]["har"] if part else None,
                                    "forecast_hi": part[-1]["har"] if part else None, "mean_range": mr,
                                    "cost_pct": cost_points / mr * 100 if part else float("nan")})
        cp = [r for r in ev if r["class_probs"] is not None]
        rep["class_brier"] = {
            "har": float(np.mean([_brier(r["class_probs"], r["class"]) for r in cp])) if cp else None,
            "climatology": float(np.mean([_brier(r["clim_probs"], r["class"]) for r in cp])) if cp else None}
        rep["class_n"] = len(cp)
    else:
        rep["class_brier"] = {"har": None, "climatology": None}
    rep["verdict"] = decide(n, rep["qlike"]["har"], rep["qlike"]["adr10"], rep["p_har_vs_adr"]) if ev else NOT_ENOUGH
    return rep


def decide(n: int, qlike_har: float, qlike_adr: float, p: float) -> str:
    """Luật chốt 03/12/2026."""
    if n < MIN_DAYS:
        return NOT_ENOUGH
    return HAR_BETTER if qlike_har < qlike_adr and p < P_THRESHOLD else KEEP_ADR


# ------------------------------------------------------------------ hiển thị / CLI ----

def _vn(x, d=3) -> str:
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{d}f}".replace(".", ",")


def render(rep: dict, n_days: int) -> str:
    lines = [f"P3 — dự báo biên độ ngày: {n_days} phiên có biên độ; đánh giá {rep['n']} ngày"
             + (f" ({rep['first']} → {rep['last']})" if rep["n"] else "")]
    if rep["n"]:
        lines += ["", "  mô hình   QLIKE TB   sai số bình phương TB   p một phía tốt hơn ADR10 (DM, HAC trễ 5)",
                  f"  ADR10     {_vn(rep['qlike']['adr10'], 4):>8}   {_vn(rep['mse']['adr10'], 1):>21}   —",
                  f"  EWMA10    {_vn(rep['qlike']['ewma'], 4):>8}   {_vn(rep['mse']['ewma'], 1):>21}   "
                  f"{_vn(rep['p_ewma_vs_adr'])}  (chỉ mô tả)",
                  f"  HAR       {_vn(rep['qlike']['har'], 4):>8}   {_vn(rep['mse']['har'], 1):>21}   "
                  f"{_vn(rep['p_har_vs_adr'])}"]
        if rep.get("har_coef"):
            b = rep["har_coef"]
            lines.append(f"  Hệ số HAR (toàn mẫu, chỉ để hiểu): b0 {_vn(b[0], 2)}, R(t) {_vn(b[1], 2)}, "
                         f"TB5 {_vn(b[2], 2)}, TB22 {_vn(b[3], 2)}")
        lines += ["", "Theo tercile dự báo HAR (chỉ mô tả — bộ lọc chỉ có giá trị khi đã có chiến lược có lãi):",
                  "  tercile   ngày   dự báo (điểm)     biên độ thực TB   chi phí / biên độ"]
        for i, t in enumerate(rep["terciles"], 1):
            lines.append(f"  {i}         {t['n']:>4}   {_vn(t['forecast_lo'], 1):>6}–{_vn(t['forecast_hi'], 1):<6}"
                         f"   {_vn(t['mean_range'], 1):>15}   {_vn(t['cost_pct'], 2)} %")
        cb = rep["class_brier"]
        lines.append(f"\nLớp biên độ low/normal/high (0,8 / 1,2 × ADR10), Brier trên {rep.get('class_n', 0)} ngày "
                     f"(chỉ mô tả): HAR {_vn(cb['har'], 4)} · tần suất nền {_vn(cb['climatology'], 4)}")
    lines.append(f"\nKẾT LUẬN (luật 03/12/2026): {rep['verdict']}")
    return "\n".join(lines)


def _calendar_and_schedule(settings) -> tuple[TradingCalendar, SessionSchedule]:
    return TradingCalendar.default(), SessionSchedule.from_mapping(settings.get("session", {}))


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bars", nargs="+", required=True, help="thư mục nến 1 phút (đọc đệ quy)")
    a = ap.parse_args(argv)
    from backtest.engine import load_bars_parquet
    from backtest.signal_study import round_trip_cost_points
    from core.settings import load_settings
    settings = load_settings()
    cal, schedule = _calendar_and_schedule(settings)
    try:
        bars, _ = load_bars_parquet(a.bars)
    except ValueError as exc:
        print(f"❌ {exc}")
        return 2
    ranges = daily_ranges(bars, schedule, cal, int(settings.get("contract.roll_days_before_expiry", 1)))
    try:
        cost = round_trip_cost_points(settings)
    except Exception:
        cost = 0.87
    print(render(evaluate(ranges, cost_points=cost), len(ranges)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
