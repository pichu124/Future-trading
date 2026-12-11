"""Lần thử #14 — dòng tiền khối ngoại cổ phiếu VN30 → phiên sau (NHIỀU NGÀY). Quy tắc: research/log.md 09/12/2026.

Một lần nhìn duy nhất. Không đổi tham số/nguồn/cách xử lý sau khi xem.
- S_t = Σ `GTDGRong` (CafeF, rổ VN30) 5 phiên t−4..t; thiếu phiên nào ⇒ đứng ngoài.
- Vị thế dấu(S_t) cho khoảng ATC t+1 → ATC t+2 (chỉ số VN30 đóng cửa làm giá), tính lại mỗi ngày.
- P&L = vị thế × ln(C_{t+2}/C_{t+1}) × 10⁴ bp − 2,45 bp × |Δ vị thế| (phí đóng vị thế khi chuyển sang đứng ngoài tính vào
  khoảng có vị thế liền trước — đó là phí thoát của chính vị thế đó).
- CÓ TÍN HIỆU ⇔ TB > 0 và p (`validation.daily_pvalue`, 20.000 lần) × n_trials < 0,1.
- Kiểm chéo MÔ TẢ trên VN30F1M (Entrade ngày) — không vào kết luận.

    python -m backtest.foreign_flow
"""
from __future__ import annotations

import argparse
import math
from datetime import date
from pathlib import Path
from typing import Mapping, Optional, Sequence

import numpy as np
import pandas as pd

from backtest import basis_study
from backtest.validation import (DEFAULT, bootstrap_sharpe_ci, daily_pvalue, still_valid,
                                 walk_forward_consistency)

ROOT = Path(__file__).resolve().parent.parent
FOREIGN_DIR = ROOT / "data" / "ext" / "foreign"
BASIS_DIR = ROOT / "data" / "ext" / "basis"
START = date(2012, 2, 6)
END = date(2026, 11, 30)
WINDOW = 5
ROUND_TRIP_PTS = 0.87
ONE_WAY_BP = 2.45                 # 0,87 điểm khứ hồi ≈ 4,9 bp ⇒ 2,45 bp một chiều
BAD_LOG_RET = 0.2
ANN = 252
N_TRIALS = 15                     # khi đăng ký (research/log.md 09/12/2026)


def _dates(x) -> list[date]:
    return [pd.Timestamp(d).date() for d in x]


def signals(days: Sequence[date], flow: pd.DataFrame, window: int = WINDOW) -> pd.Series:
    """S_t theo lịch phiên `days`; NaN khi thiếu bất kỳ phiên nào trong t−window+1..t."""
    net = pd.Series(flow["net_value"].astype(float).values, index=_dates(flow["date"]))
    net = net[~net.index.duplicated()]
    aligned = pd.Series([net.get(d, np.nan) for d in days], index=list(days), dtype=float)
    return aligned.rolling(window, min_periods=window).sum()


def intervals(days: Sequence[date], price: pd.DataFrame, flow: pd.DataFrame, end: date = END,
              window: int = WINDOW) -> pd.DataFrame:
    days = list(days)
    close = pd.Series(price["close"].astype(float).values, index=_dates(price["date"]))
    s = signals(days, flow, window)
    rows = []
    for i in range(len(days) - 2):
        t, t1, t2 = days[i], days[i + 1], days[i + 2]
        if t2 > end:
            break
        c1, c2 = close.get(t1, np.nan), close.get(t2, np.nan)
        lr = math.log(c2 / c1) if (c1 > 0 and c2 > 0) else float("nan")
        bad = not (abs(lr) <= BAD_LOG_RET)
        st = s.get(t, np.nan)
        pos = 0 if (bad or st != st or st == 0) else int(np.sign(st))
        rows.append({"t": t, "t1": t1, "t2": t2, "signal": st, "pos": pos, "bad_price": bad,
                     "gross_bp": pos * lr * 1e4 if pos else 0.0})
    tab = pd.DataFrame(rows, columns=["t", "t1", "t2", "signal", "pos", "bad_price", "gross_bp"])
    tab["cost_bp"] = 0.0
    prev, last_active = 0, None
    for k in tab.index:
        pos = int(tab.at[k, "pos"])
        if pos != 0:
            tab.at[k, "cost_bp"] += ONE_WAY_BP * abs(pos - prev)
            last_active = k
        elif prev != 0 and last_active is not None:
            tab.at[last_active, "cost_bp"] += ONE_WAY_BP * abs(prev)
        prev = pos
    tab["pnl_bp"] = tab["gross_bp"] - tab["cost_bp"]
    return tab


def verdict(mean: float, p: Optional[float], n_trials: int, p_max: float = DEFAULT.p_value_max) -> dict:
    ok = mean is not None and mean > 0 and still_valid(p, n_trials, p_max)
    return {"signal": bool(ok), "p": p, "p_adj": None if p is None else min(1.0, p * n_trials), "n_trials": n_trials}


def _max_dd(x: np.ndarray) -> float:
    cum = np.cumsum(x)
    peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    return float((cum - peak).min()) if len(x) else 0.0


def summary(act: pd.DataFrame, n_sim: int = DEFAULT.mc_sims, ann: int = ANN, col: str = "pnl_bp") -> dict:
    act = act.sort_values("t1").reset_index(drop=True)
    x = act[col].to_numpy(float)
    n = len(x)
    sd = x.std() if n > 1 else 0.0
    wins, losses = x[x > 0], x[x < 0]
    dp = daily_pvalue(list(x), n_sim=n_sim)
    ci = bootstrap_sharpe_ci(list(x))
    t1 = pd.to_datetime(act["t1"])
    half = n // 2
    trades = [{"pnl": float(v), "entry_ts": d} for v, d in zip(x, act["t1"])]
    return {
        "n": n, "mean_bp": float(x.mean()) if n else None, "sd_bp": float(sd),
        "sharpe_ann": float(x.mean() / sd * math.sqrt(ann)) if sd > 0 else None,
        "win_rate": float(len(wins) / n) if n else None,
        "avg_win": float(wins.mean()) if len(wins) else None, "avg_loss": float(losses.mean()) if len(losses) else None,
        "profit_factor": float(wins.sum() / -losses.sum()) if len(losses) and losses.sum() < 0 else None,
        "total_bp": float(x.sum()), "max_dd_bp": _max_dd(x),
        "by_year": act.groupby(t1.dt.year)[col].agg(["count", "sum", "mean"]).round(2).to_dict("index"),
        "by_weekday": act.groupby(t1.dt.day_of_week)[col].agg(["count", "mean"]).round(2).to_dict("index"),
        "walk_forward": walk_forward_consistency(trades),
        "sharpe_ci": None if ci is None else tuple(round(v * math.sqrt(ann), 2) for v in ci),
        "halves": [{"from": str(act["t1"].iloc[a]), "to": str(act["t1"].iloc[b - 1]), "mean_bp": float(x[a:b].mean()),
                    "sharpe_ann": float(x[a:b].mean() / x[a:b].std() * math.sqrt(ann)) if x[a:b].std() > 0 else None}
                   for a, b in ((0, half), (half, n)) if b > a],
        "p": dp["p"], "p_plain": dp["p_plain"], "p_block": dp["p_block"], "rho1": dp["rho1"],
        "block_used": dp["block_used"],
    }


def futures_check(tab: pd.DataFrame, f1: pd.DataFrame, f2: pd.DataFrame, trading_days: Sequence[date]) -> pd.DataFrame:
    """MÔ TẢ: cùng vị thế trên VN30F1M ATC → ATC (điểm); khoảng bắt đầu ở ngày đáo hạn dùng F2M làm giá đầu."""
    ex = set(basis_study.expiries(list(trading_days)).values())
    c1 = pd.Series(f1["close"].astype(float).values, index=_dates(f1["date"]))
    c2 = pd.Series(f2["close"].astype(float).values, index=_dates(f2["date"]))
    out = []
    for r in tab.itertuples(index=False):
        if r.pos == 0:
            continue
        start = c2.get(r.t1, np.nan) if r.t1 in ex else c1.get(r.t1, np.nan)
        end = c1.get(r.t2, np.nan)
        if not (start > 0 and end > 0):
            continue
        cost_pts = r.cost_bp / ONE_WAY_BP * ROUND_TRIP_PTS / 2
        out.append({"t1": r.t1, "t2": r.t2, "pos": r.pos, "pts": r.pos * (end - start) - cost_pts})
    return pd.DataFrame(out, columns=["t1", "t2", "pos", "pts"])


def render(rep: Mapping) -> str:
    s, v = rep["summary"], rep["verdict"]
    f = lambda x, d=2: "—" if x is None else f"{x:.{d}f}"
    lines = [
        f"#14 dòng tiền khối ngoại VN30 → phiên sau — {rep['start']} → {rep['end']} (một lần nhìn; n_trials = {v['n_trials']})",
        f"  khoảng có vị thế: {s['n']} (mua {rep['n_long']}, bán {rep['n_short']}); đứng ngoài {rep['n_flat']} "
        f"(lỗi giá {rep['n_bad']}); đổi vị thế {rep['n_changes']} lần",
        f"  TB {f(s['mean_bp'])} bp/khoảng sau phí (gộp {f(rep['gross_mean_bp'])}), độ lệch {f(s['sd_bp'], 1)} bp, "
        f"Sharpe năm {f(s['sharpe_ann'])} (CI 90 % {s['sharpe_ci']}), tổng {f(s['total_bp'], 0)} bp, "
        f"DD sâu nhất {f(s['max_dd_bp'], 0)} bp",
        f"  thắng {f(100 * s['win_rate'], 1)} %, TB thắng {f(s['avg_win'], 1)} / thua {f(s['avg_loss'], 1)} bp, "
        f"profit factor {f(s['profit_factor'])}",
        f"  p {f(s['p'], 4)} (thường {f(s['p_plain'], 4)}, khối {f(s['p_block'], 4)}, ρ₁ {f(s['rho1'], 3)}) "
        f"× {v['n_trials']} = {f(v['p_adj'], 4)}",
        f"  KẾT LUẬN: {'CÓ TÍN HIỆU' if v['signal'] else 'KHÔNG CÓ TÍN HIỆU'}",
        f"  walk-forward 4 đoạn (tổng bp): {s['walk_forward']['fold_pnls'] if s['walk_forward'] else '—'}",
        "  nửa đầu / nửa sau (mô tả): " + " · ".join(
            f"{h['from']}→{h['to']}: TB {f(h['mean_bp'])} bp, Sharpe {f(h['sharpe_ann'])}" for h in s["halves"]),
        "  theo năm (số khoảng, tổng bp): " + ", ".join(
            f"{y} {int(d['count'])}/{d['sum']:+.0f}" for y, d in s["by_year"].items()),
        "  theo thứ (T2=0; số khoảng, TB bp): " + ", ".join(
            f"{k} {int(d['count'])}/{d['mean']:+.1f}" for k, d in s["by_weekday"].items()),
    ]
    if rep.get("bad_rows"):
        lines.append(f"  khoảng lỗi giá (đứng ngoài): {rep['bad_rows']}")
    fc = rep.get("futures")
    if fc:
        lines.append(f"  [MÔ TẢ] VN30F1M ATC→ATC {fc['from']}→{fc['to']}: {fc['n']} khoảng, TB {f(fc['mean_pts'], 3)} điểm "
                     f"sau phí, tổng {f(fc['total_pts'], 1)} điểm, Sharpe năm {f(fc['sharpe_ann'])}")
    return "\n".join(lines)


def run(foreign_dir: Path = FOREIGN_DIR, basis_dir: Path = BASIS_DIR, n_trials: int = N_TRIALS,
        n_sim: int = DEFAULT.mc_sims, end: date = END) -> dict:
    price = pd.read_parquet(foreign_dir / "VN30INDEX_price.parquet")
    flow = pd.read_parquet(foreign_dir / "VN30INDEX.parquet")
    days = sorted(d for d in _dates(price["date"]) if d >= START)
    tab = intervals(days, price, flow, end=end)
    act = tab[tab["pos"] != 0]
    s = summary(act, n_sim=n_sim)
    rep = {"start": str(tab["t1"].min()), "end": str(tab["t2"].max()), "summary": s,
           "verdict": verdict(s["mean_bp"], s["p"], n_trials),
           "n_long": int((act["pos"] > 0).sum()), "n_short": int((act["pos"] < 0).sum()),
           "n_flat": int((tab["pos"] == 0).sum()), "n_bad": int(tab["bad_price"].sum()),
           "n_changes": int((tab["pos"].diff().fillna(tab["pos"]) != 0).sum()),
           "gross_mean_bp": float(act["gross_bp"].mean()) if len(act) else None,
           "bad_rows": [(str(r.t1), str(r.t2)) for r in tab[tab["bad_price"]].itertuples()]}
    f1p, f2p = basis_dir / "VN30F1M.parquet", basis_dir / "VN30F2M.parquet"
    if f1p.exists() and f2p.exists():
        f1, f2 = pd.read_parquet(f1p), pd.read_parquet(f2p)
        fdays = sorted(_dates(f1["date"]))
        fc = futures_check(tab, f1, f2, fdays)
        if len(fc) > 1:
            x = fc["pts"].to_numpy(float)
            rep["futures"] = {"from": str(fc["t1"].min()), "to": str(fc["t2"].max()), "n": len(fc),
                              "mean_pts": float(x.mean()), "total_pts": float(x.sum()),
                              "sharpe_ann": float(x.mean() / x.std() * math.sqrt(ANN)) if x.std() > 0 else None}
    return rep


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--foreign-dir", default=str(FOREIGN_DIR))
    ap.add_argument("--basis-dir", default=str(BASIS_DIR))
    a = ap.parse_args(argv)
    fd = Path(a.foreign_dir)
    if not (fd / "VN30INDEX.parquet").exists() or not (fd / "VN30INDEX_price.parquet").exists():
        print("❌ thiếu dữ liệu — chạy: python scripts/import_foreign_flow.py")
        return 2
    print(render(run(fd, Path(a.basis_dir))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
