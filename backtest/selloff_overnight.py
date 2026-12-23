"""Lần thử #15 — đảo chiều qua đêm sau phiên bán tháo, VN30F1M, CHỈ MUA (NHIỀU NGÀY). Quy tắc: research/log.md 09/12/2026.

Một lần nhìn duy nhất. Không đổi tham số/nguồn/cách xử lý sau khi xem.
- P_1429(t) = đóng nến 1 phút muộn nhất có nhãn trong [14:25, 14:29] (Entrade). Ngày hợp lệ khi có P_1429 và
  |đóng nến 1 phút cuối − đóng ngày| ≤ 0,5 điểm.
- ADR10(t) = TB (cao − thấp) nến ngày F1M phiên t−10..t−1. C(t−1) = đóng F1M; t−1 là ngày đáo hạn ⇒ đóng F2M.
- Sự kiện: P_1429(t) − C(t−1) ≤ −1,0 × ADR10(t), t không phải ngày đáo hạn.
- Mua ATC t (đóng ngày t), bán ATO t+1 (mở ngày t+1): P&L = mở(t+1) − đóng(t) − 0,87 điểm.
- < 150 sự kiện hợp lệ ⇒ CHƯA ĐỦ MẪU. CÓ TÍN HIỆU ⇔ TB > 0 và p × n_trials < 0,1.

    python -m backtest.selloff_overnight
"""
from __future__ import annotations

import argparse
import math
from datetime import date
from pathlib import Path
from typing import Mapping, Optional, Sequence

import numpy as np
import pandas as pd

from backtest import basis_study, fence
from backtest.foreign_flow import N_TRIALS, summary
from backtest.validation import DEFAULT, still_valid

ROOT = Path(__file__).resolve().parent.parent
BASIS_DIR = ROOT / "data" / "ext" / "basis"
MIN_DIR = ROOT / "data" / "ext" / "entrade_1m"
END = date(2026, 11, 30)
K_ADR = 1.0
ADR_DAYS = 10
ROUND_TRIP_PTS = 0.87
MAX_CLOSE_DIFF = 0.5
MIN_EVENTS = 150
CHUA_DU, CO, KHONG = "CHƯA ĐỦ MẪU", "CÓ TÍN HIỆU", "KHÔNG CÓ TÍN HIỆU"


def _dates(x) -> list[date]:
    return [pd.Timestamp(d).date() for d in x]


def day_stats(mins: pd.DataFrame) -> pd.DataFrame:
    """date → p1429 (NaN nếu không có nến 14:25–14:29), last_close (đóng nến cuối ngày)."""
    if mins.empty:
        return pd.DataFrame(columns=["p1429", "last_close"])
    m = mins.sort_values("ts")
    d = m["ts"].dt.date
    hm = m["ts"].dt.strftime("%H:%M")
    last = m.groupby(d)["close"].last()
    w = m[(hm >= "14:25") & (hm <= "14:29")]
    p = w.groupby(w["ts"].dt.date)["close"].last()
    out = pd.DataFrame({"last_close": last})
    out["p1429"] = p.reindex(out.index)
    return out


def events(f1: pd.DataFrame, f2: pd.DataFrame, mins: pd.DataFrame, end: date = END, k: float = K_ADR) -> dict:
    f1 = f1.assign(date=_dates(f1["date"])).sort_values("date").reset_index(drop=True)
    days = list(f1["date"])
    ex = set(basis_study.expiries(days).values())
    c2 = pd.Series(f2["close"].astype(float).values, index=_dates(f2["date"]))
    st = day_stats(mins)
    rng = (f1["high"] - f1["low"]).astype(float)
    counts = {"days_checked": 0, "no_minutes": 0, "no_1429": 0, "close_mismatch": 0, "expiry_skipped": 0,
              "no_next_open": 0, "events": 0}
    rows = []
    for i in range(ADR_DAYS, len(days) - 1):
        t, tp, tn = days[i], days[i - 1], days[i + 1]
        if tn > end:
            break
        counts["days_checked"] += 1
        win = rng.iloc[i - ADR_DAYS:i]
        if (win <= 0).any() or win.isna().any():
            continue
        adr = float(win.mean())
        if t not in st.index:
            counts["no_minutes"] += 1
            continue
        p1429, last = st.at[t, "p1429"], st.at[t, "last_close"]
        close_t = float(f1.at[i, "close"])
        if p1429 != p1429:
            counts["no_1429"] += 1
            continue
        if abs(last - close_t) > MAX_CLOSE_DIFF:
            counts["close_mismatch"] += 1
            continue
        cprev = float(c2.get(tp, np.nan)) if tp in ex else float(f1.at[i - 1, "close"])
        if not (cprev > 0):
            continue
        if p1429 - cprev > -k * adr:
            continue
        if t in ex:
            counts["expiry_skipped"] += 1
            continue
        o_next = float(f1.at[i + 1, "open"])
        if not (o_next > 0):
            counts["no_next_open"] += 1
            continue
        counts["events"] += 1
        pnl = o_next - close_t - ROUND_TRIP_PTS
        rows.append({"t": t, "t1": t, "t_exit": tn, "p1429": p1429, "c_prev": cprev, "adr10": adr,
                     "move_adr": (p1429 - cprev) / adr, "close_t": close_t, "open_next": o_next,
                     "pnl_pts": pnl, "pnl_bp": pnl / close_t * 1e4})
    cols = ["t", "t1", "t_exit", "p1429", "c_prev", "adr10", "move_adr", "close_t", "open_next", "pnl_pts", "pnl_bp"]
    return {"trades": pd.DataFrame(rows, columns=cols), "counts": counts}


def status(n: int, mean: Optional[float], p: Optional[float], n_trials: int,
           p_max: float = DEFAULT.p_value_max) -> dict:
    if n < MIN_EVENTS:
        label = CHUA_DU
    elif mean is not None and mean > 0 and still_valid(p, n_trials, p_max):
        label = CO
    else:
        label = KHONG
    return {"label": label, "p": p, "p_adj": None if p is None else min(1.0, p * n_trials), "n_trials": n_trials}


def render(rep: Mapping) -> str:
    s, v, c = rep["summary"], rep["status"], rep["counts"]
    f = lambda x, d=2: "—" if x is None else f"{x:.{d}f}"
    lines = [
        f"#15 đảo chiều qua đêm sau phiên bán tháo (VN30F1M, chỉ mua) — {rep['start']} → {rep['end']} "
        f"(một lần nhìn; n_trials = {v['n_trials']})",
        f"  phiên xét {c['days_checked']}: thiếu nến 1 phút {c['no_minutes']}, thiếu nến 14:25–14:29 {c['no_1429']}, "
        f"lệch đóng cửa > {MAX_CLOSE_DIFF} {c['close_mismatch']}, sự kiện ngày đáo hạn bỏ {c['expiry_skipped']}, "
        f"thiếu giá mở t+1 {c['no_next_open']}",
        f"  sự kiện hợp lệ: {s['n']} (cần ≥ {MIN_EVENTS})",
        f"  TB {f(s['mean_bp'], 3)} điểm/lần sau phí (gộp {f(rep['gross_mean_pts'], 3)}; ≈ {f(rep['mean_bp'], 1)} bp), "
        f"độ lệch {f(s['sd_bp'], 2)} điểm, Sharpe mỗi lần {f(rep['sharpe_event'], 3)}, Sharpe năm {f(s['sharpe_ann'])} "
        f"(CI 90 % {s['sharpe_ci']}), tổng {f(s['total_bp'], 1)} điểm, DD sâu nhất {f(s['max_dd_bp'], 1)} điểm",
        f"  thắng {f(100 * s['win_rate'], 1) if s['win_rate'] is not None else '—'} %, TB thắng {f(s['avg_win'])} / "
        f"thua {f(s['avg_loss'])} điểm, profit factor {f(s['profit_factor'])}",
        f"  p {f(s['p'], 4)} (thường {f(s['p_plain'], 4)}, khối {f(s['p_block'], 4)}, ρ₁ {f(s['rho1'], 3)}) "
        f"× {v['n_trials']} = {f(v['p_adj'], 4)}",
        f"  KẾT LUẬN: {v['label']}",
        f"  walk-forward 4 đoạn (tổng điểm): {s['walk_forward']['fold_pnls'] if s['walk_forward'] else '—'}",
        "  nửa đầu / nửa sau (mô tả): " + " · ".join(
            f"{h['from']}→{h['to']}: TB {f(h['mean_bp'], 3)} điểm" for h in s["halves"]),
        "  theo năm (số lần, tổng điểm): " + ", ".join(
            f"{y} {int(d['count'])}/{d['sum']:+.1f}" for y, d in s["by_year"].items()),
        "  theo thứ của ngày vào (T2=0; số lần, TB điểm): " + ", ".join(
            f"{k} {int(d['count'])}/{d['mean']:+.2f}" for k, d in s["by_weekday"].items()),
    ]
    return "\n".join(lines)


def run(basis_dir: Path = BASIS_DIR, min_dir: Path = MIN_DIR, n_trials: int = N_TRIALS,
        n_sim: int = DEFAULT.mc_sims, end: date = END) -> dict:
    from scripts.import_entrade_1m import load
    fence.check((date(2018, 8, 13), end), what="#15 đã công bố và đóng; muốn chạy lại thì lấy commit 09/12/2026")
    f1 = pd.read_parquet(basis_dir / "VN30F1M.parquet")
    f2 = pd.read_parquet(basis_dir / "VN30F2M.parquet")
    mins = load("VN30F1M", min_dir)
    res = events(f1, f2, mins, end=end)
    tr = res["trades"]
    years = max(1e-9, (pd.Timestamp(end) - pd.Timestamp(min(_dates(f1["date"])))).days / 365.25)
    n = len(tr)
    s = summary(tr, n_sim=n_sim, ann=max(1, round(n / years)), col="pnl_pts") if n >= 3 else \
        {"n": n, "mean_bp": None, "sd_bp": None, "sharpe_ann": None, "sharpe_ci": None, "total_bp": 0.0,
         "max_dd_bp": 0.0, "win_rate": None, "avg_win": None, "avg_loss": None, "profit_factor": None, "p": None,
         "p_plain": None, "p_block": None, "rho1": None, "walk_forward": None, "halves": [], "by_year": {},
         "by_weekday": {}}
    sd = s.get("sd_bp")
    return {"start": str(min(_dates(f1["date"]))), "end": str(end), "summary": s, "counts": res["counts"],
            "status": status(n, s["mean_bp"], s["p"], n_trials),
            "gross_mean_pts": float((tr["pnl_pts"] + ROUND_TRIP_PTS).mean()) if n else None,
            "mean_bp": float(tr["pnl_bp"].mean()) if n else None,
            "sharpe_event": float(s["mean_bp"] / sd) if n and sd else None, "trades": tr}


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--basis-dir", default=str(BASIS_DIR))
    ap.add_argument("--min-dir", default=str(MIN_DIR))
    a = ap.parse_args(argv)
    if not (Path(a.basis_dir) / "VN30F1M.parquet").exists() or not (Path(a.min_dir) / "VN30F1M").exists():
        print("❌ thiếu dữ liệu — chạy: python scripts/import_basis_daily.py và python scripts/import_entrade_1m.py")
        return 2
    try:
        print(render(run(Path(a.basis_dir), Path(a.min_dir))))
    except fence.SealedDates as exc:
        print(f"❌ {exc}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
