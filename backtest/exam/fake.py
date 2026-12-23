"""Kho nến 1 phút GIẢ, đúng dạng file của `scripts/import_entrade_1m.py`: để test và để diễn tập trước khi khoá."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from utils.atomic_io import write_dataframe_atomic

_DAY_RANGE = 15.0                     # điểm, cỡ biên độ ngày trung bình 2020–2025
_MINUTE_SD = _DAY_RANGE / 1.6 / np.sqrt(240)              # biên độ ngày ≈ 1,6 độ lệch chuẩn của bước đi cả ngày
_FLAT = 0.05                          # tỉ lệ nến đứng giá (mở = cao = thấp = đóng), có thật ở phút ít khớp

_T0 = datetime(2000, 1, 1, 9, 0)
_LABELS = [t for t in ((_T0 + timedelta(minutes=i)).time() for i in range(330)) if not time(11, 30) <= t < time(13, 0)] + [time(14, 45)]
_LATE = [i for i, t in enumerate(_LABELS) if time(14, 25) <= t <= time(14, 29)]


def _paths(new_day: np.ndarray, seed: int, drift: np.ndarray, sd: np.ndarray) -> tuple[np.ndarray, ...]:
    """(mở, cao, thấp, đóng) của bước ngẫu nhiên; `new_day` đánh dấu phút đầu mỗi ngày (có gap)."""
    rng, n = np.random.default_rng(seed), len(new_day)
    step = np.where(rng.random(n) < _FLAT, 0.0, rng.standard_normal(n) * sd + drift)
    gap = np.where(new_day, rng.standard_normal(n) * _DAY_RANGE / 5, 0.0)
    close = 1000.0 + np.cumsum(step + gap)
    open_ = close - step
    wick = np.where(step == 0.0, 0.0, np.abs(rng.standard_normal((2, n))) * sd / 2)
    return open_, np.maximum(open_, close) + wick[0], np.minimum(open_, close) - wick[1], close


def _defects(rng: np.random.Generator, n: int, k: int) -> tuple[np.ndarray, list[np.ndarray]]:
    """(hệ số biên độ từng phiên, nến còn lại của F1M và F2M): tật của kho thật, để diễn tập gặp trước."""
    level, z = np.zeros(n), rng.standard_normal(n) * 0.24
    for i in range(1, n):
        level[i] = 0.97 * level[i - 1] + z[i]                          # lúc êm lúc dữ, kéo dài nhiều tháng
    keep = rng.random((n, k)) > 0.01
    keep[rng.random(n) < 0.1, 0] = False                               # không có nến 09:00
    for i in np.flatnonzero(rng.random(n) < 0.05):
        at = rng.integers(1, 200)
        keep[i, at:at + rng.integers(5, 21)] = False                   # đứt một quãng
    second = keep & (rng.random((n, k)) > 0.04)
    for x in (keep, second):
        x[:, _LATE] = True                                             # kho thật phiên nào cũng có 14:25–14:29
        x[rng.random(n) < 0.03] = False                                # thiếu cả phiên, từng chuỗi một
        x[n // 2:n // 2 + n // 20] = False                             # một lỗ dài như 03–09/2023
    return np.exp(0.4 * level), [keep, second]


def write_store(root: Path, days: Sequence[date], seed: int, trend: float = 0.0, rough: bool = False) -> None:
    """`trend` > 0 ⇒ từ 10:00 giá trôi tiếp theo chiều của giờ đầu, tổng quãng trôi cả ngày = `trend` × biên độ ngày (để có
    một ý chắc chắn đạt). `rough` ⇒ có đủ tật của kho thật."""
    n, k = len(days), len(_LABELS)
    vol, keep = _defects(np.random.default_rng([seed, 1]), n, k) if rough else (np.ones(n), [np.ones((n, k), bool)] * 2)
    sd = np.repeat(vol, k) * _MINUTE_SD
    new_day = np.zeros(n * k, dtype=bool)
    new_day[::k] = True
    drift = np.zeros((n, k))
    if trend:
        o, _, _, c = _paths(new_day, seed, drift.ravel(), sd)
        way = np.sign(c.reshape(n, k)[:, 59] - o.reshape(n, k)[:, 0])
        drift[:, 60:k - 1] = (way * trend * _DAY_RANGE / (k - 61))[:, None]
    o, h, lo, c = _paths(new_day, seed, drift.ravel(), sd)
    base = max(0.0, 500.0 - float(lo.min()))                           # giá không bao giờ xuống gần 0
    ts = pd.to_datetime([datetime.combine(d, t) for d in days for t in _LABELS]).tz_localize("Asia/Ho_Chi_Minh")
    for series, basis, here in (("VN30F1M", 0.0, keep[0]), ("VN30F2M", 2.0, keep[1])):
        df = pd.DataFrame({"ts": ts, **{name: np.round(x + base + basis, 1) for name, x in
                                        (("open", o), ("high", h), ("low", lo), ("close", c))}, "volume": 1})[here.ravel()]
        for month, part in df.groupby(df["ts"].dt.strftime("%Y-%m")):
            write_dataframe_atomic(part.reset_index(drop=True), Path(root) / series / f"{month}.parquet")
