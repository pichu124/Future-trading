"""#13 — theo xu hướng đa thị trường (vàng, dầu, tiền tệ) — CHỈ NGHIÊN CỨU / PAPER, không có đường live.

Quy tắc đăng ký TRƯỚC (research/log.md, mục 2026-12-03 — #13), lấy nguyên Moskowitz–Ooi–Pedersen (2012):
- tín hiệu cuối tháng t: chiều = dấu(ln P_t / P_s), s = phiên cuối có ngày ≤ t − 12 tháng lịch;
- biến động: EWMA bình phương lợi suất log ngày, δ = 60/61, × √261, cần ≥ 60 lợi suất;
- danh nghĩa_i = vốn × chiều × (0,40 / σ_i) / N_hoạt_động; tổng gộp ≤ 5 × vốn (vượt thì co đều);
- khớp ở giá MỞ phiên kế tiếp: mua ở ASK, bán ở BID; chỉ giao dịch phần chênh;
- hoa hồng 0,005 %/lượt; phí qua đêm 2,5 %/năm trên danh nghĩa gộp, theo ngày lịch;
- P&L theo đơn vị nắm giữ; cặp USDxxx (USDJPY/CAD/CHF): đơn vị là USD, P&L theo xxx chia cho giá đóng cửa cùng ngày.

    python -m backtest.tsmom                    # lịch sử 2004 → 30/11/2026 — CHỈ MÔ TẢ (đăng ký: không đổi tham số)
    python -m backtest.tsmom --orders           # bảng lệnh paper sau mỗi cuối tháng (vốn 100.000 USD từ 01/2027)

Diễn giải ghi rõ (không phải tham số mới):
- "12 tháng + 60 phiên": có phiên s và ≥ 60 lợi suất ngày tới t;
- thị trường không có giá trong 7 ngày lịch trước t ⇒ không đủ điều kiện (dữ liệu hỏng/ngừng), vị thế đích = 0;
- lịch chung = hợp các ngày có giá; thị trường thiếu giá ngày nào thì P&L ngày đó = 0 và lệnh chờ tới phiên có giá.
"""
from __future__ import annotations

import argparse
import math
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Mapping, Optional, Sequence

import numpy as np
import pandas as pd

from backtest.validation import daily_pvalue


@dataclass(frozen=True)
class Rules:
    target_vol: float = 0.40
    gross_cap: float = 5.0
    delta: float = 60 / 61
    ann_days: int = 261
    min_returns: int = 60
    commission: float = 0.00005          # 0,005 %/lượt
    financing: float = 0.025             # %/năm trên danh nghĩa gộp
    stale_days: int = 7


RULES = Rules()
PAPER_EQUITY = 100_000
PAPER_START = date(2027, 1, 1)
HISTORY = (date(2004, 1, 1), date(2026, 11, 30))
PUBLICATION_SPLIT = date(2013, 1, 1)
USD_BASE = ("USDJPY", "USDCAD", "USDCHF")
SYMBOLS = ("XAUUSD", "BRENTCMDUSD", "LIGHTCMDUSD", "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF",
           "NZDUSD")
UNIT_NAME = {"XAUUSD": "oz", "BRENTCMDUSD": "thùng", "LIGHTCMDUSD": "thùng"}
DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "ext" / "dukascopy" / "daily"


# ----------------------------------------------------------------- dữ liệu ----

def load_panel(data_dir: Path = DATA_DIR, symbols: Sequence[str] = SYMBOLS) -> dict[str, pd.DataFrame]:
    out = {}
    for s in symbols:
        p = Path(data_dir) / f"{s}.parquet"
        if p.exists():
            df = pd.read_parquet(p)
            df["date"] = pd.to_datetime(df["date"]).dt.date
            out[s] = df.sort_values("date").reset_index(drop=True)
    return out


def month_ends(dates: Sequence[date]) -> list[date]:
    """Phiên cuối mỗi tháng trên lịch. Tháng cuối chỉ tính nếu ngày cuối = ngày làm việc cuối của tháng lịch."""
    ds = sorted(set(dates))
    out = [a for a, b in zip(ds, ds[1:]) if (a.year, a.month) != (b.year, b.month)]
    if ds:
        last = ds[-1]
        bme = (pd.Timestamp(last) + pd.offsets.BMonthEnd(0)).date()
        if last == bme:
            out.append(last)
    return out


def r12(closes: pd.Series, t: date) -> Optional[float]:
    """ln(P_t / P_s), s = phiên cuối có ngày ≤ t − 12 tháng lịch; thiếu ⇒ None. `closes` đánh chỉ số theo ngày."""
    idx = list(closes.index)
    upto = [i for i, d in enumerate(idx) if d <= t]
    if not upto:
        return None
    back = (pd.Timestamp(t) - pd.DateOffset(months=12)).date()
    before = [i for i in upto if idx[i] <= back]
    if not before:
        return None
    return float(math.log(closes.iloc[upto[-1]] / closes.iloc[before[-1]]))


def ewma_vol(log_returns: np.ndarray, rules: Rules = RULES) -> Optional[float]:
    """√(ann_days × Σ δ^i r²_{T−i} / Σ δ^i) — bình phương lợi suất (không trừ trung bình), theo đăng ký."""
    r = np.asarray(log_returns, dtype=float)
    if len(r) < rules.min_returns:
        return None
    w = rules.delta ** np.arange(len(r))[::-1]
    return float(math.sqrt(rules.ann_days * np.sum(w * r * r) / np.sum(w)))


def targets(panel: Mapping[str, pd.DataFrame], t: date, equity: float, rules: Rules = RULES) -> dict[str, dict]:
    """Danh nghĩa đích (USD, có dấu) cho mỗi thị trường đủ điều kiện tại đóng phiên t. Chỉ dùng dữ liệu ngày ≤ t."""
    sig = {}
    for sym, df in panel.items():
        h = df[df["date"] <= t]
        if h.empty or (t - h["date"].iloc[-1]).days > rules.stale_days:
            continue
        s = pd.Series(h["close"].to_numpy(dtype=float), index=list(h["date"]))
        r = r12(s, t)
        vol = ewma_vol(np.diff(np.log(s.to_numpy())), rules)
        if r is None or vol is None or vol <= 0:
            continue
        sig[sym] = {"r12": r, "sigma": vol, "dir": int(np.sign(r))}
    n = len(sig)
    for x in sig.values():
        x["usd"] = equity * x["dir"] * (rules.target_vol / x["sigma"]) / n if n else 0.0
    gross = sum(abs(x["usd"]) for x in sig.values())
    if gross > rules.gross_cap * equity:
        k = rules.gross_cap * equity / gross
        for x in sig.values():
            x["usd"] *= k
    return sig


# --------------------------------------------------------------- mô phỏng ----

@dataclass
class SimResult:
    daily: pd.DataFrame                      # theo ngày: pnl (ròng), ret, cost_ret, equity, spread_cost, commission,
    contrib: pd.DataFrame                    #   financing, gross_prev, traded; contrib: P&L giá từng thị trường / vốn
    rebalances: list = field(default_factory=list)
    positions: dict = field(default_factory=dict)       # đơn vị cuối kỳ (USD với cặp USDxxx)
    pending: dict = field(default_factory=dict)         # danh nghĩa đích chưa khớp (tín hiệu cuối cùng)
    signal_date: Optional[date] = None


def _align(panel: Mapping[str, pd.DataFrame]):
    cal = sorted(set().union(*[set(df["date"]) for df in panel.values()]))
    A = {}
    for sym, df in panel.items():
        x = df.set_index("date").reindex(cal)
        has = x["close"].notna().to_numpy()
        A[sym] = {"has": has, "close": x["close"].ffill().to_numpy(dtype=float),
                  "open": x["open"].to_numpy(dtype=float), "bid": x["bid_open"].to_numpy(dtype=float),
                  "ask": x["ask_open"].to_numpy(dtype=float)}
    return cal, A


def simulate(panel: Mapping[str, pd.DataFrame], start: date, end: Optional[date] = None,
             equity0: float = PAPER_EQUITY, rules: Rules = RULES) -> SimResult:
    """Tín hiệu đầu tiên = cuối tháng gần nhất TRƯỚC phiên đầu ≥ start; báo cáo các phiên trong [start, end]."""
    cal, A = _align(panel)
    end = end or cal[-1]
    ends = [d for d in month_ends(cal) if d <= end]
    first_sig = max([d for d in ends if d < start], default=None)
    sig_set = {d for d in ends if first_sig is not None and d >= first_sig}
    syms = list(panel)
    q = {s: 0.0 for s in syms}
    pending: dict[str, float] = {}
    equity, rows, contrib, rebal = float(equity0), [], [], []
    last_sig = None
    for k, d in enumerate(cal):
        if d > end:
            break
        if k > 0 and d >= start:
            dp = cal[k - 1]
            gross_prev = sum(abs(q[s]) * (1.0 if s in USD_BASE else A[s]["close"][k - 1]) for s in syms if q[s])
            fin = rules.financing * gross_prev * (d - dp).days / 365
            spread = comm = traded = 0.0
            per = {}
            for s in syms:
                a = A[s]
                c_prev, c = a["close"][k - 1], a["close"][k]
                if np.isnan(c_prev):
                    per[s] = 0.0
                    continue
                if s in pending and a["has"][k]:
                    o = a["open"][k]
                    q_new = pending.pop(s) / (1.0 if s in USD_BASE else o)
                    dq = q_new - q[s]
                    f = a["ask"][k] if dq > 0 else a["bid"][k]
                    loc = q[s] * (o - c_prev) + q_new * (c - o) - dq * (f - o)
                    t_usd = abs(dq) * (1.0 if s in USD_BASE else o)
                    traded += t_usd
                    comm += rules.commission * t_usd
                    sp = dq * (f - o)
                    spread += sp / c if s in USD_BASE else sp
                    q[s] = q_new
                else:
                    loc = q[s] * (c - c_prev)
                per[s] = loc / c if s in USD_BASE else loc
            pnl = sum(per.values()) - comm - fin
            rows.append({"date": d, "pnl": pnl, "ret": pnl / equity, "cost_ret": (comm + fin) / equity,
                         "equity": equity + pnl, "spread_cost": spread, "commission": comm, "financing": fin,
                         "gross_prev": gross_prev, "traded": traded, "turnover": traded / equity})
            contrib.append({"date": d, **{s: v / equity for s, v in per.items()}})
            equity += pnl
        if d in sig_set:
            tg = targets({s: df for s, df in panel.items()}, d, equity, rules)
            pending = {s: tg[s]["usd"] if s in tg else 0.0 for s in syms if s in tg or q[s] != 0}
            last_sig = d
            rebal.append({"signal_date": d, "equity": equity,
                          **{s: (tg[s]["dir"], tg[s]["sigma"], tg[s]["usd"]) for s in tg}})
    daily = pd.DataFrame(rows).set_index("date") if rows else pd.DataFrame(
        columns=["pnl", "ret", "cost_ret", "equity", "spread_cost", "commission", "financing", "gross_prev",
                 "traded", "turnover"])
    cdf = pd.DataFrame(contrib).set_index("date").reindex(columns=syms).fillna(0.0) if contrib else pd.DataFrame()
    return SimResult(daily, cdf, rebal, dict(q), dict(pending), last_sig)


# ------------------------------------------------------------------ báo cáo ----

def _stats(daily: pd.DataFrame, ann: int, n_sim: int) -> dict:
    r = daily["ret"].to_numpy(dtype=float)
    if len(r) < 2:
        return {"n_days": len(r)}
    eq = np.cumprod(1 + r)
    years = max((daily.index[-1] - daily.index[0]).days / 365.25, 1e-9)
    dd = float(np.min(eq / np.maximum.accumulate(eq) - 1))
    sd = float(np.std(r, ddof=1))
    dp = daily_pvalue(list(r), n_sim=n_sim)
    eq_prev = daily["equity"] - daily["pnl"]
    costs = (daily["spread_cost"] + daily["commission"] + daily["financing"]) / eq_prev
    gross_ret = r.sum() + costs.sum()
    return {"n_days": len(r), "start": daily.index[0], "end": daily.index[-1], "cagr": float(eq[-1] ** (1 / years) - 1),
            "vol": sd * math.sqrt(ann), "sharpe": float(np.mean(r) / sd * math.sqrt(ann)) if sd > 0 else None,
            "max_dd": dd, "p": dp["p"], "rho1": dp["rho1"], "block_used": dp["block_used"],
            "turnover": float(daily["turnover"].sum() / years),
            "cost_ret_year": float(costs.sum() / years),
            "gross_ret_year": float(gross_ret / years),
            "spread_year": float((daily["spread_cost"] / eq_prev).sum() / years),
            "commission_year": float((daily["commission"] / eq_prev).sum() / years),
            "financing_year": float((daily["financing"] / eq_prev).sum() / years),
            "avg_gross_lev": float((daily["gross_prev"] / eq_prev).mean()),
            "cost_share": float(costs.sum() / gross_ret) if gross_ret > 0 else None}


def describe(res: SimResult, n_sim: int = 20_000, rules: Rules = RULES) -> dict:
    d = res.daily
    pre = d[[x < PUBLICATION_SPLIT for x in d.index]]
    post = d[[x >= PUBLICATION_SPLIT for x in d.index]]
    by_year = {y: float(np.prod(1 + g["ret"].to_numpy()) - 1) for y, g in d.groupby([x.year for x in d.index])}
    by_market = {s: float(res.contrib[s].sum()) for s in res.contrib.columns} if not res.contrib.empty else {}
    return {"full": _stats(d, rules.ann_days, n_sim),
            "periods": {"2004–2012": _stats(pre, rules.ann_days, n_sim), "2013–": _stats(post, rules.ann_days, n_sim)},
            "by_year": by_year, "by_market": by_market}


def orders(panel: Mapping[str, pd.DataFrame], paper_start: date = PAPER_START,
           equity0: float = PAPER_EQUITY) -> dict:
    """Bảng lệnh cho tín hiệu cuối tháng gần nhất: vị thế đích của mô hình, đơn vị đang giữ, phần cần giao dịch."""
    res = simulate(panel, start=paper_start, equity0=equity0)
    eq = float(res.daily["equity"].iloc[-1]) if not res.daily.empty else float(equity0)
    rows = []
    for s, usd in sorted(res.pending.items()):
        last = panel[s]["close"].iloc[-1]
        units = usd if s in USD_BASE else usd / last
        cur = res.positions.get(s, 0.0)
        delta = units - cur
        rows.append({"symbol": s, "side": "MUA" if delta > 0 else ("BÁN" if delta < 0 else "GIỮ"),
                     "target_usd": usd, "target_units": units, "current_units": cur, "delta_units": delta,
                     "unit": UNIT_NAME.get(s, s[:3]), "fx_lots": delta / 100_000 if s not in UNIT_NAME else None})
    first = (pd.Timestamp(paper_start) - pd.offsets.BMonthEnd(1)).date()        # tín hiệu đầu tiên của paper
    return {"signal_date": res.signal_date, "equity": eq, "rows": rows,
            "data_end": max(df["date"].iloc[-1] for df in panel.values()),
            "preview": res.signal_date is None or res.signal_date < first, "first_signal": first}


def render(rep: dict) -> str:
    def line(name, s):
        if s.get("n_days", 0) < 2:
            return f"  {name}: không đủ dữ liệu"
        sh = "—" if s["sharpe"] is None else f"{s['sharpe']:.2f}"
        cs = "—" if s["cost_share"] is None else f"{s['cost_share']:.0%}"
        return (f"  {name} ({s['start']} → {s['end']}, {s['n_days']} phiên): CAGR {s['cagr']:+.1%}, vol {s['vol']:.1%}, "
                f"Sharpe {sh}, DD sâu nhất {s['max_dd']:.1%}, vòng quay {s['turnover']:.1f}×/năm, chi phí "
                f"{s['cost_ret_year']:.2%}/năm ({cs} lợi nhuận gộp) = spread {s['spread_year']:.2%} + hoa hồng "
                f"{s['commission_year']:.2%} + qua đêm {s['financing_year']:.2%}; lợi nhuận gộp {s['gross_ret_year']:+.2%}/năm; "
                f"đòn bẩy gộp TB {s['avg_gross_lev']:.1f}×; ρ₁ {s['rho1']:+.3f}"
                f"{' (khối 5 ngày)' if s['block_used'] else ''}, p tham khảo {s['p']:.4f}")
    out = ["#13 TSMOM — LỊCH SỬ CHỈ MÔ TẢ (không phải lần thử; không đổi tham số sau khi xem)",
           line("Toàn kỳ", rep["full"])]
    out += [line(k, v) for k, v in rep["periods"].items()]
    out.append("  Từng năm: " + ", ".join(f"{y} {v:+.1%}" for y, v in rep["by_year"].items()))
    out.append("  Đóng góp (cộng dồn lợi suất ngày, trước hoa hồng/phí qua đêm): "
               + ", ".join(f"{s} {v:+.0%}" for s, v in sorted(rep["by_market"].items(), key=lambda kv: -kv[1])))
    return "\n".join(out)


def render_orders(sh: dict) -> str:
    out = [f"#13 PAPER — tín hiệu đóng phiên {sh['signal_date']} (dữ liệu tới {sh['data_end']}); vốn mô hình "
           f"{sh['equity']:,.0f} USD. Đặt trên TradingView Paper Trading lúc MỞ phiên kế tiếp."]
    if sh.get("preview"):
        out.append(f"  ⚠️ XEM TRƯỚC — chưa tới tín hiệu paper đầu tiên ({sh['first_signal']}); KHÔNG đặt lệnh theo bảng này.")
    if not sh["rows"]:
        out.append("  Không có lệnh chờ (chưa tới cuối tháng hoặc chưa tới ngày bắt đầu paper).")
    for r in sh["rows"]:
        lots = "" if r["fx_lots"] is None else f" ≈ {r['fx_lots']:+.2f} lot chuẩn"
        out.append(f"  {r['symbol']:<12} {r['side']:<4} đích {r['target_usd']:+12,.0f} USD = {r['target_units']:+14,.2f} "
                   f"{r['unit']}; đang giữ {r['current_units']:+14,.2f}; giao dịch {r['delta_units']:+14,.2f}{lots}")
    return "\n".join(out)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--orders", action="store_true", help="bảng lệnh paper cho tín hiệu cuối tháng gần nhất")
    ap.add_argument("--data", default=str(DATA_DIR))
    ap.add_argument("--paper-start", default=str(PAPER_START))
    a = ap.parse_args(argv)
    panel = load_panel(Path(a.data))
    missing = [s for s in SYMBOLS if s not in panel]
    if missing:
        print(f"❌ thiếu dữ liệu: {', '.join(missing)} — chạy scripts/import_dukascopy_daily.py")
        return 1
    if a.orders:
        print(render_orders(orders(panel, date.fromisoformat(a.paper_start))))
        return 0
    res = simulate(panel, start=HISTORY[0], end=HISTORY[1])
    print(render(describe(res)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
