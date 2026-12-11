"""Đo basis VN30F1M theo ngày — CHỈ MÔ TẢ, chuẩn bị cho việc đăng ký một chiến lược nhiều ngày (CLAUDE.md mục 5b).

Cố ý KHÔNG tính lợi suất có điều kiện theo tín hiệu (vd "basis sâu ⇒ phiên sau lãi bao nhiêu"): đó chính là kiểm định,
phải đăng ký trước. Ở đây chỉ đo: độ lớn, độ bền (AR(1)), hội tụ theo số phiên tới đáo hạn, tỷ lệ basis dương, và tỷ lệ
"phần basis thu được" so với "nhiễu do chỉ số biến động" nếu giữ tới đáo hạn — đủ để tính lực trước khi đăng ký.

    python -m backtest.basis_study          # dữ liệu từ scripts/import_basis_daily.py
"""
from __future__ import annotations

import math
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable, Mapping, Optional, Sequence

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data" / "ext" / "basis"
OUTLIER_B = 0.03            # |basis| > 3 % chỉ số ⇒ coi là lỗi dữ liệu, loại và báo
UNCERTAIN_TOL = 0.5         # hai nguồn chỉ số lệch > 0,5 điểm ⇒ ngày không chắc, loại và báo
DTE_BUCKETS = ((0, 0), (1, 5), (6, 10), (11, 15), (16, 25))


def _third_thursday(y: int, m: int) -> date:
    d = date(y, m, 1)
    return d + timedelta(days=(3 - d.weekday()) % 7 + 14)


def expiries(trading_days: Iterable[date]) -> dict[tuple[int, int], date]:
    """Ngày đáo hạn (y, m) = phiên giao dịch cuối cùng ≤ thứ Năm tuần 3 (lịch suy ra từ chính dữ liệu)."""
    days = sorted(set(trading_days))
    out = {}
    for y, m in sorted({(d.year, d.month) for d in days}):
        tt = _third_thursday(y, m)
        before = [d for d in days if d <= tt and (d.year, d.month) == (y, m)]
        if before:
            out[(y, m)] = before[-1]
    return out


def front(d: date, ex: Mapping[tuple[int, int], date]) -> tuple[int, int]:
    y, m = d.year, d.month
    if (y, m) in ex and d > ex[(y, m)]:
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return y, m


def basis_frame(fut: pd.DataFrame, idx: pd.DataFrame, trading_days: Sequence[date],
                uncertain: Iterable[date] = ()) -> pd.DataFrame:
    """date, F, S, basis (F − S), b (= basis/S), contract (y, m), dte (số phiên tới đáo hạn), expiry."""
    days = sorted(set(trading_days))
    pos = {d: i for i, d in enumerate(days)}
    ex = expiries(days)
    m = fut[["date", "close"]].rename(columns={"close": "F"}).merge(
        idx[["date", "close"]].rename(columns={"close": "S"}), on="date")
    m["basis"] = m["F"] - m["S"]
    m["b"] = m["basis"] / m["S"]
    unc = set(uncertain)
    bad = m["date"].isin(unc) | (m["b"].abs() > OUTLIER_B)
    excluded = sorted(m.loc[bad, "date"])
    m = m[~bad].copy()
    m["contract"] = [front(d, ex) for d in m["date"]]
    m["expiry"] = [ex.get(c) for c in m["contract"]]
    m["dte"] = [pos[e] - pos[d] if e in pos and d in pos else np.nan for d, e in zip(m["date"], m["expiry"])]
    m = m.dropna(subset=["dte"]).reset_index(drop=True)
    m["dte"] = m["dte"].astype(int)
    m.attrs["excluded"] = excluded
    return m


def ar1(x: np.ndarray) -> tuple[Optional[float], Optional[float]]:
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) < 10:
        return None, None
    a, b = x[:-1] - x[:-1].mean(), x[1:] - x[1:].mean()
    phi = float(np.dot(a, b) / np.dot(a, a))
    hl = float(math.log(0.5) / math.log(phi)) if 0 < phi < 1 else None
    return phi, hl


def ar1_within_contract(tab: pd.DataFrame) -> tuple[Optional[float], Optional[float]]:
    """AR(1) của b trên các cặp ngày liền nhau CÙNG hợp đồng (bỏ bước nhảy lúc roll)."""
    a, b = [], []
    for _, g in tab.groupby("contract"):
        v = g["b"].to_numpy()
        a += list(v[:-1])
        b += list(v[1:])
    if len(a) < 10:
        return None, None
    a, b = np.array(a) - np.mean(a), np.array(b) - np.mean(b)
    phi = float(np.dot(a, b) / np.dot(a, a))
    return phi, (float(math.log(0.5) / math.log(phi)) if 0 < phi < 1 else None)


def hold_to_expiry(tab: pd.DataFrame) -> pd.DataFrame:
    """Mỗi ngày dte ≥ 1: capture = −basis_t (phần basis hội tụ nếu giữ tới đáo hạn, chưa phí);
    index_move = S_T − S_t (phần rủi ro chỉ số của một vị thế mua F không phòng hộ)."""
    s_at = dict(zip(tab["date"], tab["S"]))
    h = tab[tab["dte"] >= 1].copy()
    h["S_T"] = [s_at.get(e) for e in h["expiry"]]
    h = h.dropna(subset=["S_T"])
    h["capture"] = -h["basis"]
    h["index_move"] = h["S_T"] - h["S"]
    return h.reset_index(drop=True)


def describe(tab: pd.DataFrame) -> dict:
    by_year = {}
    for y, g in tab.groupby([d.year for d in tab["date"]]):
        by_year[y] = {"n": len(g), "mean_bp": g["b"].mean() * 1e4, "median_bp": g["b"].median() * 1e4,
                      "sd_bp": g["b"].std() * 1e4, "neg_share": float((g["b"] < 0).mean()),
                      "p10_pts": g["basis"].quantile(0.1), "p90_pts": g["basis"].quantile(0.9)}
    by_dte = {}
    for lo, hi in DTE_BUCKETS:
        g = tab[(tab["dte"] >= lo) & (tab["dte"] <= hi)]
        if len(g):
            by_dte[f"{lo}–{hi}"] = {"n": len(g), "mean_pts": g["basis"].mean(), "mean_abs_pts": g["basis"].abs().mean(),
                                    "mean_bp": g["b"].mean() * 1e4}
    e = tab[tab["dte"] == 0]
    h = hold_to_expiry(tab)
    noise = {}
    for lo, hi in DTE_BUCKETS[1:]:
        g = h[(h["dte"] >= lo) & (h["dte"] <= hi)]
        if len(g) > 2:
            noise[f"{lo}–{hi}"] = {"n": len(g), "mean_capture_pts": g["capture"].mean(),
                                   "mean_abs_capture_pts": g["capture"].abs().mean(),
                                   "sd_index_move_pts": g["index_move"].std(),
                                   "ratio": g["capture"].abs().mean() / g["index_move"].std()}
    phi, hl = ar1_within_contract(tab)
    return {"n": len(tab), "start": tab["date"].min(), "end": tab["date"].max(),
            "excluded": list(tab.attrs.get("excluded", [])), "by_year": by_year, "by_dte": by_dte,
            "expiry_day": {"n": len(e), "mean_pts": e["basis"].mean() if len(e) else None,
                           "max_abs_pts": e["basis"].abs().max() if len(e) else None},
            "ar1": {"phi": phi, "half_life_days": hl}, "noise": noise,
            "positive_share": {"b>0": float((tab["b"] > 0).mean()), "b>+0.5%": float((tab["b"] > 0.005).mean()),
                               "b<-0.5%": float((tab["b"] < -0.005).mean()), "b<-1%": float((tab["b"] < -0.01).mean())}}


def render(rep: dict, spread: Optional[dict] = None) -> str:
    out = [f"Basis VN30F1M theo ngày — CHỈ MÔ TẢ ({rep['start']} → {rep['end']}, {rep['n']} phiên; "
           f"loại {len(rep['excluded'])} ngày dữ liệu không chắc / ngoại lai)", "",
           "| Năm | Phiên | b TB (bp) | b trung vị (bp) | độ lệch b (bp) | % ngày âm | P10 (điểm) | P90 (điểm) |",
           "|---|---|---|---|---|---|---|---|"]
    for y, v in rep["by_year"].items():
        out.append(f"| {y} | {v['n']} | {v['mean_bp']:+.0f} | {v['median_bp']:+.0f} | {v['sd_bp']:.0f} | "
                   f"{v['neg_share']:.0%} | {v['p10_pts']:+.1f} | {v['p90_pts']:+.1f} |")
    out += ["", "| Phiên tới đáo hạn | Phiên | basis TB (điểm) | \\|basis\\| TB (điểm) | b TB (bp) |", "|---|---|---|---|---|"]
    for k, v in rep["by_dte"].items():
        out.append(f"| {k} | {v['n']} | {v['mean_pts']:+.2f} | {v['mean_abs_pts']:.2f} | {v['mean_bp']:+.0f} |")
    e = rep["expiry_day"]
    out += ["", f"Ngày đáo hạn: {e['n']} ngày, basis TB {e['mean_pts']:+.2f} điểm, lớn nhất |{e['max_abs_pts']:.2f}| điểm.",
            f"AR(1) của b trong cùng hợp đồng: φ = {rep['ar1']['phi']:.3f}, nửa đời ≈ "
            + (f"{rep['ar1']['half_life_days']:.1f} phiên." if rep['ar1']['half_life_days'] else "—"),
            "Tỷ lệ ngày: " + ", ".join(f"{k} {v:.0%}" for k, v in rep["positive_share"].items()), "",
            "Giữ tới đáo hạn, KHÔNG phòng hộ: phần basis thu được so với nhiễu chỉ số",
            "| Phiên tới đáo hạn | Phiên | capture TB (điểm) | \\|capture\\| TB | độ lệch S_T − S_t (điểm) | tỷ lệ |",
            "|---|---|---|---|---|---|"]
    for k, v in rep["noise"].items():
        out.append(f"| {k} | {v['n']} | {v['mean_capture_pts']:+.2f} | {v['mean_abs_capture_pts']:.2f} | "
                   f"{v['sd_index_move_pts']:.1f} | {v['ratio']:.3f} |")
    if spread:
        out += ["", f"Chênh F2M − F1M (chi phí roll), phiên trước đáo hạn: TB {spread['mean_pts']:+.2f} điểm, "
                f"trung vị {spread['median_pts']:+.2f}, n = {spread['n']}."]
    return "\n".join(out)


def roll_spread(f1: pd.DataFrame, f2: pd.DataFrame, tab: pd.DataFrame) -> dict:
    d1 = tab[tab["dte"] == 1]["date"]
    m = f1.merge(f2, on="date", suffixes=("_1", "_2"))
    m = m[m["date"].isin(set(d1))]
    sp = m["close_2"] - m["close_1"]
    return {"n": int(len(sp)), "mean_pts": float(sp.mean()), "median_pts": float(sp.median())}


def uncertain_days(idx: pd.DataFrame, other: Optional[pd.DataFrame], tol: float = UNCERTAIN_TOL) -> set:
    if other is None or other.empty:
        return set()
    m = idx.merge(other, on="date", suffixes=("_a", "_b"))
    return set(m.loc[(m["close_a"] - m["close_b"]).abs() > tol, "date"])


def main(argv: Optional[Sequence[str]] = None) -> int:
    f1 = pd.read_parquet(DATA / "VN30F1M.parquet")
    f2 = pd.read_parquet(DATA / "VN30F2M.parquet")
    idx = pd.read_parquet(DATA / "VN30.parquet")
    alt = pd.read_parquet(DATA / "VN30_entrade.parquet") if (DATA / "VN30_entrade.parquet").exists() else None
    for df in (f1, f2, idx) + ((alt,) if alt is not None else ()):
        df["date"] = pd.to_datetime(df["date"]).dt.date
    days = sorted(set(f1["date"]))
    tab = basis_frame(f1, idx, days, uncertain_days(idx, alt))
    print(render(describe(tab), roll_spread(f1, f2, tab)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
