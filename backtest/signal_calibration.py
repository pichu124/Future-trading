"""Hiệu chuẩn một tín hiệu trên dữ liệu NGẪU NHIÊN — chạy TRƯỚC khi đo tín hiệu trên dữ liệu thật.

    python -m backtest.signal_calibration --signal strategy.signals:basis_deviation --horizon 30 --expected-sign -1 \\
        --threshold 0.10 --n-trials 12 --days 54 --sims 1000

Luật (research/log.md, "Sửa phương pháp đo tín hiệu"): chạy CHÍNH hàm tín hiệu qua CHÍNH thống kê của
`backtest.signal_study` trên dữ liệu không có gì để dự báo, để biết (a) phép đo có lệch không (thống kê t trung bình ≈ 0,
lợi thế thô trung bình ≈ 0), (b) tỉ lệ báo động giả thật ở mức đã đăng ký, (c) độ phân tán của lợi thế thô ⇒ lợi thế nhỏ
nhất bắt được với số ngày đó.

Dữ liệu giả: mỗi ngày 240 nến 1 phút (09:00–11:29, 13:00–14:29); HĐ là bước ngẫu nhiên (bước chuẩn `sd_bar` điểm, làm tròn
bước giá 0,1), nối liền qua ngày; chỉ số = HĐ − basis, basis là nhiễu AR(1) dừng (độ lệch chuẩn `basis_sd`, hệ số `basis_phi`)
ĐỘC LẬP với HĐ ⇒ basis không dự báo HĐ; mỗi phút chỉ số thiếu với xác suất `missing_ref`. Lịch sử đưa cho tín hiệu là
một nến tóm tắt mỗi ngày (mở, đỉnh, đáy, đóng của ngày) — đủ cho ADR (`adr_before` chỉ dùng đỉnh/đáy theo ngày), nhanh hơn
nhiều lần. Đây là đo lường công cụ, KHÔNG phải lần thử: không tính `n_trials`.
"""
from __future__ import annotations

import argparse
import importlib
import math
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from statistics import NormalDist
from typing import Optional, Sequence

import numpy as np

from backtest.signal_study import StudyRules, forward_observations, signal_quantile, study

# Hiệu chuẩn chạy hàng nghìn bộ ⇒ 2.000 lần lật mỗi bộ (đủ phân giải ở α/n_trials); lần chạy ra quyết định dùng
# 20.000 (luật 3, 03/12/2026). Kiểm phụ thuộc (luật 4) bật như lần đo thật.
CALIBRATION_RULES = StudyRules(mc_sims=2000)
from core.models import Bar



def _session_minutes(day: date) -> list[datetime]:
    am = [datetime.combine(day, time(9, 0)) + timedelta(minutes=i) for i in range(150)]
    pm = [datetime.combine(day, time(13, 0)) + timedelta(minutes=i) for i in range(90)]
    return am + pm


@dataclass(frozen=True)
class SimSpec:
    n_days: int = 54
    sd_bar: float = 1.34          # điểm/nến ⇒ độ lệch chuẩn lợi suất 60 nến ≈ 10,4 điểm (đo trên nến SSI tới 2025)
    basis_sd: float = 2.0         # điểm
    basis_phi: float = 0.97       # mỗi phút
    missing_ref: float = 0.02     # tỉ lệ phút thiếu nến chỉ số
    start_px: float = 1300.0
    tick: float = 0.1


def synthetic_day(rng: np.random.Generator, day: date, start_px: float, spec: SimSpec) -> tuple[list[Bar], list[Bar]]:
    """(nến HĐ, nến chỉ số) của một ngày giả."""
    minutes = _session_minutes(day)
    n = len(minutes)
    steps = rng.normal(0.0, spec.sd_bar, n)
    close = np.round((start_px + np.cumsum(steps)) / spec.tick) * spec.tick
    open_ = np.concatenate(([start_px], close[:-1]))
    wick_hi = np.round(np.abs(rng.normal(0.0, spec.sd_bar / 2, n)) / spec.tick) * spec.tick
    wick_lo = np.round(np.abs(rng.normal(0.0, spec.sd_bar / 2, n)) / spec.tick) * spec.tick
    eps = rng.normal(0.0, spec.basis_sd * math.sqrt(1 - spec.basis_phi ** 2), n)
    basis = np.empty(n)
    b = rng.normal(0.0, spec.basis_sd)
    for i in range(n):
        b = spec.basis_phi * b + eps[i]
        basis[i] = b
    keep = rng.random(n) >= spec.missing_ref
    fut, ref = [], []
    for i, ts in enumerate(minutes):
        o, c = round(float(open_[i]), 1), round(float(close[i]), 1)
        fut.append(Bar("VN30F_SIM", ts, o, round(max(o, c) + float(wick_hi[i]), 1),
                       round(min(o, c) - float(wick_lo[i]), 1), c, 100))
        if keep[i]:
            x = round(float(close[i] - basis[i]), 2)
            ref.append(Bar("VN30", ts, x, x, x, x, 0))
    return fut, ref


def day_summary(bars: Sequence[Bar]) -> Bar:
    """Một nến tóm tắt cả ngày (mở đầu, đỉnh cao nhất, đáy thấp nhất, đóng cuối)."""
    return Bar(bars[0].symbol, bars[0].start, bars[0].open, max(b.high for b in bars), min(b.low for b in bars),
               bars[-1].close, sum(b.volume for b in bars))


def signal_rows(fn, rng: np.random.Generator, spec: SimSpec) -> list[tuple[Bar, Optional[float]]]:
    """Chạy tín hiệu trên `spec.n_days` ngày giả liên tiếp — cùng cách gọi như `SignalProbe`."""
    n_hist = int(getattr(fn, "history_days", 0) or 0)
    needs_ref = getattr(fn, "ref_series", None) is not None
    rows: list[tuple[Bar, Optional[float]]] = []
    summaries: list[Bar] = []
    px = spec.start_px
    day = date(2026, 1, 5)
    for _ in range(spec.n_days):
        fut, ref = synthetic_day(rng, day, px, spec)
        history = tuple(summaries[-n_hist:]) if n_hist else ()
        today: list[Bar] = []
        j = 0
        for b in fut:
            today.append(b)
            if needs_ref:
                while j < len(ref) and ref[j].start <= b.start:
                    j += 1
                v = fn(today, history, ref[:j])
            else:
                v = fn(today, history)
            rows.append((b, v))
        summaries.append(day_summary(fut))
        px = fut[-1].close
        day += timedelta(days=1)
    return rows


def calibrate(fn, n_sims: int, spec: SimSpec, horizon: int, expected_sign: int, n_trials: int,
              threshold: Optional[float] = None, threshold_quantile: Optional[float] = None,
              rules: StudyRules = CALIBRATION_RULES, seed: int = 0, entry_from: time = time(9, 15),
              entry_until: time = time(14, 15), exit_by: time = time(14, 25)) -> dict:
    """Chạy `n_sims` bộ dữ liệu giả qua `study` (chi phí 0) ⇒ tỉ lệ báo động giả, độ lệch, độ phân tán lợi thế thô."""
    if threshold is not None and threshold_quantile is not None:
        raise ValueError("chỉ dùng một trong threshold và threshold_quantile")
    rng = np.random.default_rng(seed)
    ps, padj, ts, gross, verdicts = [], [], [], [], Counter()
    for _ in range(n_sims):
        obs = forward_observations(signal_rows(fn, rng, spec), horizon, entry_from, entry_until, exit_by)
        thr = threshold or 0.0
        if threshold_quantile is not None:
            thr = signal_quantile(obs, threshold_quantile) or 0.0
        r = study(obs, expected_sign, n_trials, 0.0, thr, rules)
        verdicts[r["verdict"]] += 1
        ps.append(r["p"])
        padj.append(r["p_adj"])
        if r["ic_tstat"] is not None:
            ts.append(r["ic_tstat"])
        if r["gross_edge"] is not None:
            gross.append(r["gross_edge"])
    alarm = [p is not None and p < rules.p_value_max for p in ps]
    alarm_adj = [p is not None and p < rules.p_value_max for p in padj]
    gsd = float(np.std(gross, ddof=1)) if len(gross) >= 2 else None
    z = NormalDist().inv_cdf
    mde = None if gsd is None else (z(1 - rules.p_value_max / max(1, n_trials)) + z(0.8)) * gsd
    return {"n_sims": n_sims, "n_days": spec.n_days, "horizon": horizon, "expected_sign": expected_sign,
            "n_trials": n_trials, "threshold": threshold, "threshold_quantile": threshold_quantile,
            "false_alarm": float(np.mean(alarm)) if alarm else 0.0,
            "false_alarm_adj": float(np.mean(alarm_adj)) if alarm_adj else 0.0,
            "nominal": rules.p_value_max, "nominal_adj": rules.p_value_max / max(1, n_trials),
            "mean_t": float(np.mean(ts)) if ts else None, "sd_t": float(np.std(ts, ddof=1)) if len(ts) >= 2 else None,
            "gross_mean": float(np.mean(gross)) if gross else None, "gross_sd": gsd, "mde_gross": mde,
            "verdicts": dict(sorted(verdicts.items()))}


def _vn(x: Optional[float], d: int = 3) -> str:
    return "—" if x is None else f"{x:.{d}f}".replace(".", ",")


def render(r: dict, title: str = "") -> str:
    thr = (f"ngưỡng phân vị {r['threshold_quantile']:.0%}" if r["threshold_quantile"] is not None
           else f"ngưỡng |tín hiệu| ≥ {_vn(r['threshold'] or 0.0, 2)}")
    se = lambda p: math.sqrt(p * (1 - p) / r["n_sims"]) if r["n_sims"] else 0.0  # noqa: E731
    return "\n".join([
        f"{title + ' — ' if title else ''}hiệu chuẩn trên dữ liệu ngẫu nhiên: {r['n_sims']} bộ × {r['n_days']} ngày, kỳ "
        f"{r['horizon']} nến, chiều {'+1' if r['expected_sign'] > 0 else '−1'}, {thr}",
        f"Thống kê t trung bình {_vn(r['mean_t'], 2)} (độ lệch chuẩn {_vn(r['sd_t'], 2)}; không lệch ⇒ ≈ 0 và ≈ 1)",
        f"Tỉ lệ báo động giả: p < {_vn(r['nominal'], 2)} ở {_vn(100 * r['false_alarm'], 1)}% ± {_vn(200 * se(r['false_alarm']), 1)} "
        f"(danh nghĩa {_vn(100 * r['nominal'], 1)}%); sau × {r['n_trials']} cấu hình: {_vn(100 * r['false_alarm_adj'], 2)}% ± "
        f"{_vn(200 * se(r['false_alarm_adj']), 2)} (danh nghĩa {_vn(100 * r['nominal_adj'], 2)}%)",
        f"Lợi thế thô khi không có gì để dự báo: trung bình {_vn(r['gross_mean'])}, độ lệch chuẩn giữa các bộ "
        f"{_vn(r['gross_sd'])} điểm ⇒ lợi thế thô nhỏ nhất bắt được (lực 80%) ≈ {_vn(r['mde_gross'], 2)} điểm/lượt",
        "Kết luận theo bộ: " + "; ".join(f"{k}: {v}" for k, v in r["verdicts"].items()),
    ])


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Hiệu chuẩn tín hiệu trên dữ liệu ngẫu nhiên")
    ap.add_argument("--signal", required=True)
    ap.add_argument("--horizon", type=int, required=True)
    ap.add_argument("--expected-sign", type=int, choices=(1, -1), required=True)
    ap.add_argument("--threshold", type=float)
    ap.add_argument("--threshold-quantile", type=float)
    ap.add_argument("--n-trials", type=int, required=True)
    ap.add_argument("--days", type=int, default=54)
    ap.add_argument("--sims", type=int, default=500)
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args(argv)
    try:
        mod, _, name = args.signal.partition(":")
        fn = getattr(importlib.import_module(mod), name)
        r = calibrate(fn, args.sims, SimSpec(n_days=args.days), args.horizon, args.expected_sign, args.n_trials,
                      args.threshold, args.threshold_quantile, seed=args.seed)
    except (ValueError, ImportError, AttributeError) as exc:
        print(f"❌ {exc}")
        return 2
    print(render(r, name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
