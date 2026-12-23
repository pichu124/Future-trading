"""Kiểm định thống kê kết quả backtest — "chống tự lừa mình" (CLAUDE.md mục 6).

Port từ `vnstock-dashboard/vnstock_strategy.py` (monte_carlo_pvalue,
bootstrap_sharpe_ci, walk_forward_consistency, validate_backtest_quality,
apply_selection_penalty, _bar_high_first). Khác bản gốc:
- thuần, không trạng thái, KHÔNG sửa dict đầu vào (trả bản mới);
- ngưỡng gom vào `Thresholds` để chỉnh có chủ đích, không rải hằng số;
- walk-forward xếp lệnh theo thời điểm vào lệnh (`entry_ts`), không theo chỉ số cửa sổ;
- bỏ cổng "tầm với chốt lời" của chiến lược cổ phiếu nhiều phiên (không áp cho intraday).

Đơn vị P&L: điểm hoặc VNĐ sau phí — miễn nhất quán trong một lần gọi.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist
from typing import Mapping, Optional, Sequence

import numpy as np


@dataclass(frozen=True)
class Thresholds:
    mc_sims: int = 20_000              # luật 3 (03/12/2026): lần chạy ra quyết định ≥ 20.000 lần lật dấu
    p_value_max: float = 0.10          # p ≥ ngưỡng ⇒ không hơn ăn may
    boot_sims: int = 1000
    boot_ci: float = 0.90
    wf_folds: int = 4
    wf_min_positive_frac: float = 0.5  # ≥ nửa số đoạn thời gian phải dương
    min_trades: int = 30               # dưới mức này kết luận "chưa đủ mẫu", không bao giờ passed


DEFAULT = Thresholds()


def _sharpe(pnls: np.ndarray) -> Optional[float]:
    if len(pnls) < 2:
        return None
    sd = pnls.std()
    return None if sd == 0 else float(pnls.mean() / sd)


def monte_carlo_pvalue(pnls: Sequence[float], n_sim: int = DEFAULT.mc_sims,
                       seed: int = 42) -> Optional[float]:
    """p-value sign-flip cho Sharpe per-trade > 0.

    H0: không có edge — P&L mỗi lệnh đối xứng quanh 0. Lật dấu ngẫu nhiên từng lệnh
    `n_sim` lần; p = tỷ lệ mô phỏng có Sharpe ≥ thực (+1 hiệu chỉnh để p không bằng 0).
    None khi < 3 lệnh hoặc độ lệch chuẩn bằng 0.
    """
    arr = np.asarray(pnls, dtype=float)
    if len(arr) < 3 or arr.std() == 0:
        return None
    actual = arr.mean() / arr.std()
    rng = np.random.default_rng(seed)
    signs = rng.choice((-1.0, 1.0), size=(n_sim, len(arr)))
    sims = signs * np.abs(arr)
    stds = sims.std(axis=1)
    stds[stds == 0] = np.inf
    sim_sharpes = sims.mean(axis=1) / stds
    return float((np.sum(sim_sharpes >= actual) + 1) / (n_sim + 1))


def bootstrap_sharpe_ci(pnls: Sequence[float], n_boot: int = DEFAULT.boot_sims,
                        seed: int = 42, ci: float = DEFAULT.boot_ci) -> Optional[tuple[float, float]]:
    """CI percentile cho Sharpe per-trade (lấy mẫu có hoàn lại). lo > 0 ⇒ edge không dựa vào vài lệnh may."""
    arr = np.asarray(pnls, dtype=float)
    if len(arr) < 3:
        return None
    rng = np.random.default_rng(seed)
    samples = arr[rng.integers(0, len(arr), size=(n_boot, len(arr)))]
    stds = samples.std(axis=1)
    stds[stds == 0] = np.inf
    sharpes = samples.mean(axis=1) / stds
    alpha = (1 - ci) / 2
    return float(np.quantile(sharpes, alpha)), float(np.quantile(sharpes, 1 - alpha))


def walk_forward_consistency(trades: Sequence[Mapping], n_folds: int = DEFAULT.wf_folds) -> Optional[dict]:
    """Chia lệnh THEO THỜI GIAN thành n đoạn: hiệu năng đều hay dồn vào một giai đoạn?

    Mỗi trade cần `pnl` và `entry_ts` (so sánh được). None khi ít lệnh hơn số đoạn.
    """
    if len(trades) < n_folds:
        return None
    ordered = sorted(trades, key=lambda t: t["entry_ts"])
    pnls = np.asarray([t["pnl"] for t in ordered], dtype=float)
    fold_pnls = [float(f.sum()) for f in np.array_split(pnls, n_folds)]
    positive = sum(1 for f in fold_pnls if f > 0)
    return {"n_folds": n_folds,
            "positive_frac": round(positive / n_folds, 2),
            "fold_pnls": [round(f, 4) for f in fold_pnls]}


# ------------------------------------------- luật phương pháp 03/12/2026 (research/log.md) ----

def still_valid(p_raw: Optional[float], n_trials_now: int, p_max: float = DEFAULT.p_value_max) -> bool:
    """Luật 1: kết luận dương chỉ còn hiệu lực khi p thô × `n_trials` HIỆN TẠI < ngưỡng (kiểm lại ở mỗi bước chuyển)."""
    return p_raw is not None and p_raw * max(1, n_trials_now) < p_max


def lag1_autocorr(x: Sequence[float]) -> Optional[float]:
    """Tự tương quan bậc 1 (định tâm theo trung bình mẫu). < 3 phần tử hoặc không biến thiên ⇒ None."""
    a = np.asarray(x, dtype=float)
    if len(a) < 3:
        return None
    c = a - a.mean()
    den = float(c @ c)
    return None if den == 0 else float(c[1:] @ c[:-1] / den)


def block_sign_flip_pvalue(x: Sequence[float], block: int = 5, n_sim: int = DEFAULT.mc_sims,
                           seed: int = 42) -> Optional[float]:
    """p một phía cho TB > 0, lật dấu NGUYÊN KHỐI `block` phần tử liền nhau (giữ phụ thuộc trong khối)."""
    a = np.asarray(x, dtype=float)
    if len(a) < 3:
        return None
    n_blocks = -(-len(a) // block)
    rng = np.random.default_rng(seed)
    signs = np.repeat(rng.choice((-1.0, 1.0), size=(n_sim, n_blocks)), block, axis=1)[:, :len(a)]
    sims = (signs * a).mean(axis=1)
    return float((np.sum(sims >= a.mean() - 1e-12) + 1) / (n_sim + 1))


def daily_pvalue(x: Sequence[float], n_sim: int = DEFAULT.mc_sims, block: int = 5, seed: int = 42,
                 dependence_check: bool = True) -> dict:
    """Luật 4: p sign-flip trên chuỗi theo NGÀY (thứ tự thời gian); |ρ₁| > 2/√n ⇒ thêm lật dấu theo khối, lấy p lớn hơn."""
    p_plain = monte_carlo_pvalue(x, n_sim, seed)
    rho = lag1_autocorr(x)
    n = len(x)
    flagged = rho is not None and n > 0 and abs(rho) > 2 / math.sqrt(n)
    p_block = block_sign_flip_pvalue(x, block, n_sim, seed) if flagged else None
    use = dependence_check and flagged and p_block is not None and p_plain is not None
    return {"p_plain": p_plain, "rho1": rho, "p_block": p_block, "block_used": bool(use),
            "p": max(p_plain, p_block) if use else p_plain}


def haircut_edge(edge: float, p_raw: Optional[float], n_trials: int) -> float:
    """Luật 5 (Harvey–Liu): edge × z(1 − p hiệu chỉnh) / z(1 − p thô); p hiệu chỉnh ≥ 0,5 ⇒ 0."""
    if p_raw is None or p_raw >= 0.5:
        return 0.0
    if n_trials <= 1:
        return float(edge)
    p_adj = min(1.0, p_raw * n_trials)
    if p_adj >= 0.5:
        return 0.0
    z = NormalDist().inv_cdf
    return float(edge * z(1 - p_adj) / z(1 - p_raw))


def _daily_pnls(trades: Sequence[Mapping]) -> list[float]:
    """P&L gộp theo NGÀY vào lệnh, theo thứ tự thời gian; lệnh không có `entry_ts` kiểu ngày giờ ⇒ một "ngày" riêng."""
    by: dict = {}
    for i, t in enumerate(trades):
        ts = t.get("entry_ts")
        key = ts.date() if hasattr(ts, "date") and callable(ts.date) else ("_", ts if ts is not None else i)
        by.setdefault(key, []).append(float(t["pnl"]))
    def order(k):
        return (0, k, 0) if not isinstance(k, tuple) else (1, str(type(k[1])), k[1])
    return [sum(by[k]) for k in sorted(by, key=order)]


def validate_trades(trades: Sequence[Mapping], th: Thresholds = DEFAULT) -> dict:
    """Chạy cả ba kiểm định → dict báo cáo.

    `passed` = đủ `min_trades` VÀ p-value < ngưỡng VÀ ≥ `wf_min_positive_frac` đoạn dương.
    CI chỉ để tham khảo (mẫu nhỏ cho CI rộng). Luôn trả dict, kể cả khi 0 lệnh.
    """
    pnls = np.asarray([t["pnl"] for t in trades], dtype=float)
    daily = _daily_pnls(trades)
    dp = daily_pvalue(daily, th.mc_sims)                 # luật 4: p trên P&L gộp theo ngày
    p = dp["p"]
    ci = bootstrap_sharpe_ci(pnls, th.boot_sims, ci=th.boot_ci)
    wf = walk_forward_consistency(trades, th.wf_folds)
    reasons: list[str] = []
    if len(pnls) < th.min_trades:
        reasons.append(f"chỉ {len(pnls)} lệnh < {th.min_trades} — chưa đủ mẫu để kết luận")
    if p is None:
        if len(pnls) >= 3:
            reasons.append("không tính được p-value (P&L không biến thiên)")
    elif p >= th.p_value_max:
        reasons.append(f"p-value {p:.3f} ≥ {th.p_value_max} — Sharpe không hơn ăn may")
    if wf is not None and wf["positive_frac"] < th.wf_min_positive_frac:
        reasons.append(f"chỉ {wf['positive_frac']:.0%} đoạn thời gian dương — hiệu năng dồn cục, không bền")
    return {
        "n_trades": int(len(pnls)),
        "n_days": len(daily),
        "rho1_daily": dp["rho1"],
        "p_block": dp["p_block"],
        "sharpe_per_trade": _sharpe(pnls),
        "p_value_sharpe": p,
        "sharpe_ci": list(ci) if ci else None,
        "walk_forward": wf,
        "passed": not reasons,
        "reasons": reasons,
    }


def apply_selection_penalty(report: Mapping, n_trials: int, th: Thresholds = DEFAULT) -> dict:
    """Hiệu chỉnh đa-thử-nghiệm kiểu Bonferroni cho "chọn cấu hình tốt nhất trong N".

    p_adj = min(1, p × n_trials). Chỉ SIẾT, không nới: p_adj thấp không lật `passed` thành True.
    Trả dict MỚI; `n_trials ≤ 1` hoặc thiếu p ⇒ bản sao không đổi.
    """
    out = dict(report)
    out["reasons"] = list(report.get("reasons", []))
    p = report.get("p_value_sharpe")
    if n_trials <= 1 or p is None:
        return out
    p_adj = min(1.0, p * n_trials)
    out["n_trials"] = n_trials
    out["p_value_adj"] = round(p_adj, 6)
    if p_adj >= th.p_value_max and out.get("passed"):
        out["passed"] = False
        out["reasons"].append(
            f"p hiệu chỉnh {p_adj:.3f} (p {p:.3f} × {n_trials} cấu hình) ≥ {th.p_value_max} "
            "— thắng cuộc thi nội bộ chưa đủ bằng chứng edge")
    return out


def bar_high_first(open_: float, high: float, low: float) -> Optional[bool]:
    """Bar chứa cả TP lẫn SL: cực trị GẦN giá mở hơn coi như chạm trước.

    True = high trước, False = low trước, None = không quyết được (open hỏng hoặc cách đều)
    ⇒ caller phải chọn kịch bản bi quan (SL thắng).
    """
    try:
        o, hi, lo = float(open_), float(high), float(low)
    except (TypeError, ValueError):
        return None
    if any(math.isnan(x) for x in (o, hi, lo)) or o <= 0:
        return None
    d_hi, d_lo = round(abs(hi - o), 6), round(abs(lo - o), 6)      # 1000,3 / 1000,5 / 1000,1: sai số số thực không được quyết thay
    if d_hi == d_lo:
        return None
    return d_hi < d_lo
