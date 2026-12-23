"""Nến giả cho phòng thi: kho giả để test, và "bản sinh đôi" (đúng phút, đúng mã, giá bịa) để diễn tập trước khi khoá."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from core import contracts
from core.calendar import TradingCalendar
from core.models import Bar
from utils.atomic_io import write_dataframe_atomic

_DAY_RANGE = 15.0                     # điểm, cỡ biên độ ngày trung bình 2020–2025
_FLAT = 0.05                          # tỉ lệ nến đứng giá (mở = cao = thấp = đóng), có thật ở phút ít khớp


def _paths(new_day: np.ndarray, rng: np.random.Generator, drift: np.ndarray, start: float) -> tuple[np.ndarray, ...]:
    """(mở, cao, thấp, đóng) của bước ngẫu nhiên; `new_day` đánh dấu phút đầu mỗi ngày (có gap)."""
    n = len(new_day)
    sd = _DAY_RANGE / 1.6 / np.sqrt(240)                  # biên độ ngày ≈ 1,6 độ lệch chuẩn của bước đi cả ngày
    step = np.where(rng.random(n) < _FLAT, 0.0, rng.standard_normal(n) * sd + drift)
    gap = np.where(new_day, rng.standard_normal(n) * _DAY_RANGE / 5, 0.0)
    close = start + np.cumsum(step + gap)
    open_ = close - step
    wick = np.where(step == 0.0, 0.0, np.abs(rng.standard_normal((2, n))) * sd / 2)
    return open_, np.maximum(open_, close) + wick[0], np.minimum(open_, close) - wick[1], close


def twin(bars: Sequence[Bar], seed: int) -> list[Bar]:
    """Cùng phút, cùng mã, giá bịa. Chỉ đọc `start` và `symbol` của nến đưa vào."""
    minutes = sorted({b.start for b in bars})
    at = {t: i for i, t in enumerate(minutes)}
    new_day = np.array([i == 0 or t.date() != minutes[i - 1].date() for i, t in enumerate(minutes)])
    o, h, lo, c = _paths(new_day, np.random.default_rng(seed), np.zeros(len(minutes)), 1000.0)
    shift = max(0.0, 500.0 - float(lo.min())) if len(lo) else 0.0
    out = []
    for b in bars:
        i = at[b.start]
        basis = shift + sum(contracts.contract_ym(b.symbol)) % 7 - 3
        px = [round(float(x[i]) + basis, 1) for x in (o, h, lo, c)]
        out.append(replace(b, open=px[0], high=max(px), low=min(px), close=px[3]))
    return out


def _labels() -> list[time]:
    t0 = datetime(2000, 1, 1, 9, 0)
    every = [(t0 + timedelta(minutes=i)).time() for i in range(330)]
    return [t for t in every if not time(11, 30) <= t < time(13, 0)] + [time(14, 45)]


def write_store(root: Path, days: Sequence[date], cal: TradingCalendar, seed: int, trend: float = 0.0) -> None:
    """Kho giả đúng dạng file `scripts/import_entrade_1m.py`. `trend` > 0 ⇒ từ 10:00 giá trôi tiếp theo chiều của giờ đầu,
    tổng quãng trôi cả ngày = `trend` × biên độ ngày (để có một ý chắc chắn đạt)."""
    labels = _labels()
    ts = [datetime.combine(d, t) for d in days for t in labels]
    n, k = len(days), len(labels)
    new_day = np.zeros(n * k, dtype=bool)
    new_day[::k] = True
    first_hour, later = slice(0, 60), slice(60, k - 1)
    drift = np.zeros((n, k))
    if trend:
        way = np.sign(_paths(new_day, np.random.default_rng(seed), drift.ravel(), 1000.0)[3].reshape(n, k)[:, first_hour][:, -1]
                      - _paths(new_day, np.random.default_rng(seed), drift.ravel(), 1000.0)[0].reshape(n, k)[:, 0])
        drift[:, later] = (way * trend * _DAY_RANGE / (k - 61))[:, None]
    o, h, lo, c = _paths(new_day, np.random.default_rng(seed), drift.ravel(), 1000.0)
    base = 500.0 - min(0.0, float(lo.min()) - 500.0)
    for series, basis in (("VN30F1M", 0.0), ("VN30F2M", 2.0)):
        df = pd.DataFrame({"ts": pd.to_datetime(ts).tz_localize("Asia/Ho_Chi_Minh"),
                           **{name: np.round(x + base + basis, 1) for name, x in
                              (("open", o), ("high", h), ("low", lo), ("close", c))}, "volume": 1})
        for month, part in df.groupby(df["ts"].dt.strftime("%Y-%m")):
            write_dataframe_atomic(part.reset_index(drop=True), Path(root) / series / f"{month}.parquet")
