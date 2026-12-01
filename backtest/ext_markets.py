"""Thị trường ngoài VN30F (BTC, vàng) — đặc tả công cụ, đồng hồ phiên, chi phí, thu quan sát. CHỈ NGHIÊN CỨU.

Không dùng `BacktestEngine` (engine gắn với lịch HOSE, hợp đồng, roll VN30F); chỉ dựng lớp mỏng đưa nến vào cùng phần
thống kê của `backtest.signal_study` (`forward_observations`, `study`). Không có broker, không có đường live.

- **Đồng hồ phiên**: mỗi phiên nằm trọn trong một ngày lịch để `forward_observations` nhóm đúng.
  BTC (24/7): ngày UTC. Vàng (CME, 18:00 → 17:00 giờ New York, nghỉ 17:00–18:00): giờ New York + 7 giờ ⇒ phiên chạy
  01:00 → 24:00 của ngày phiên, tự theo giờ mùa hè/đông Mỹ; tối Chủ nhật thuộc phiên thứ Hai.
- **Giá log (bps)**: nến nghiên cứu dùng 1e4 × ln(giá) ⇒ chênh lệch = lợi suất log tính bằng bps, so được giữa các năm
  giá rất khác nhau (BTC 3 nghìn → 100 nghìn USD). Chi phí cũng quy ra bps (`round_trip_cost_bps`).
- Chi phí khớp với mục "Nghiên cứu BTC + vàng" trong `research/log.md` (chốt 01/12/2026, trước khi có dữ liệu).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from collections.abc import Sequence as _SeqABC
from typing import Optional, Sequence
from zoneinfo import ZoneInfo

from backtest.signal_study import Observation, SignalFn, forward_observations
from core.models import Bar


@dataclass(frozen=True)
class InstrumentSpec:
    symbol: str
    tick_size: float
    session_tz: str                  # múi giờ gốc của phiên
    session_shift_h: int             # đồng hồ phiên = giờ gốc + shift (để phiên nằm trọn một ngày lịch)
    long_only: bool                  # kênh hợp pháp giả định chỉ cho mua
    fee_pct_side: float = 0.0        # % giá trị mỗi lượt
    tax_pct_sell: float = 0.0        # % giá trị mỗi lần bán
    slip_pct_side: float = 0.0       # % giá mỗi lượt
    fee_abs_side: float = 0.0        # đơn vị giá (USD/oz…) mỗi lượt
    slip_abs_side: float = 0.0       # đơn vị giá mỗi lượt


SPECS = {
    # BTC: sàn VN giả định — chỉ mua, phí 0,10 %/lượt ❓, thuế 0,1 %/lần bán, trượt 0,01 %/lượt ⇒ 32 bps khứ hồi.
    "BTCUSDT": InstrumentSpec("BTCUSDT", 0.01, "UTC", 0, True,
                              fee_pct_side=0.10, tax_pct_sell=0.10, slip_pct_side=0.01),
    # Vàng (mỗi oz): phí kiểu MXV 350.000đ/10 oz/lượt ≈ $1,35/oz ❓, trượt $0,10/oz/lượt, + spread đo được; bán khống được.
    "XAUUSD": InstrumentSpec("XAUUSD", 0.01, "America/New_York", 7, False,
                             fee_abs_side=1.35, slip_abs_side=0.10),
}


# Cửa sổ IS / OOS chốt trước 01/12/2026 (research/log.md, mục "Nghiên cứu BTC + vàng").
WINDOWS = {
    "BTCUSDT": {"IS": (date(2018, 1, 1), date(2021, 12, 31)), "OOS-A": (date(2022, 1, 1), date(2023, 12, 31)),
                "OOS-B": (date(2024, 1, 1), date(2026, 11, 30))},
    "XAUUSD": {"IS": (date(2016, 1, 1), date(2020, 12, 31)), "OOS-A": (date(2021, 1, 1), date(2023, 12, 31)),
               "OOS-B": (date(2024, 1, 1), date(2026, 11, 30))},
}


# ------------------------------------------------------------------ đồng hồ ----

def session_clock(ts: datetime, spec: InstrumentSpec) -> datetime:
    """Mốc có múi giờ ⇒ giờ trên đồng hồ phiên (naive)."""
    if ts.tzinfo is None or ts.utcoffset() is None:
        raise ValueError(f"{spec.symbol}: mốc {ts} không có múi giờ — dữ liệu ngoài phải lưu UTC có múi giờ")
    local = ts.astimezone(ZoneInfo(spec.session_tz)).replace(tzinfo=None)
    return local + timedelta(hours=spec.session_shift_h)


def to_research_bars(bars: Sequence[Bar], spec: InstrumentSpec) -> list[Bar]:
    """Nến gốc (UTC, giá thật) ⇒ nến nghiên cứu: đồng hồ phiên + giá 1e4·ln(giá)."""
    def lg(x: float) -> float:
        if x <= 0:
            raise ValueError(f"{spec.symbol}: giá {x} ≤ 0")
        return 1e4 * math.log(x)
    return [replace(b, start=session_clock(b.start, spec), open=lg(b.open), high=lg(b.high), low=lg(b.low),
                    close=lg(b.close)) for b in bars]


# ------------------------------------------------------------------ chi phí ----

def round_trip_cost_bps(spec: InstrumentSpec, price: float, spread: float = 0.0) -> float:
    """Chi phí một lượt khứ hồi (vào + ra) tính bằng bps của giá. `spread` = spread đầy đủ (đơn vị giá): mỗi chiều trả
    nửa spread ⇒ khứ hồi trả một spread."""
    if price <= 0:
        raise ValueError("giá phải > 0")
    pct = 2 * spec.fee_pct_side + spec.tax_pct_sell + 2 * spec.slip_pct_side            # %
    absolute = 2 * spec.fee_abs_side + 2 * spec.slip_abs_side + spread                    # đơn vị giá
    return pct * 100 + absolute / price * 1e4


# --------------------------------------------------------------- quan sát ----

class _Prefix(_SeqABC):
    """Khung nhìn CHỈ ĐỌC n phần tử đầu của một danh sách — không chép (1.440 nến/ngày × hàng nghìn ngày)."""
    __slots__ = ("_seq", "_n")

    def __init__(self, seq: Sequence, n: int):
        self._seq, self._n = seq, n

    def __len__(self) -> int:
        return self._n

    def __getitem__(self, i):
        if isinstance(i, slice):
            return [self._seq[k] for k in range(self._n)[i]]
        if i < 0:
            i += self._n
        if not 0 <= i < self._n:
            raise IndexError(i)
        return self._seq[i]


def collect_ext(fn: SignalFn, bars: Sequence[Bar], horizon: int, entry_from: Optional[time] = None,
                entry_until: Optional[time] = None, exit_by: Optional[time] = None,
                date_from: Optional[date] = None) -> tuple[list[Observation], dict]:
    """Nến nghiên cứu (đã qua `to_research_bars`, MỘT mã, tăng dần) ⇒ quan sát (tín hiệu, lợi suất kỳ sau).

    `fn(bars_today, history)`: `bars_today` = nến đã đóng của phiên tới nến hiện tại (gồm nó); `history` = nến của
    đúng `fn.history_days` phiên TRƯỚC (thuộc tính, mặc định 0), cũ nhất trước. Vào ở GIÁ MỞ nến kế tiếp, ra ở giá đóng
    nến i+horizon, cùng phiên — như `signal_study.forward_observations`. Cửa sổ giờ tính theo đồng hồ phiên.
    Quan sát mà từ nến tín hiệu tới nến ra không liền mạch (thiếu phút) bị bỏ, đếm ở `info["gap_dropped"]`.
    """
    for a, b in zip(bars, bars[1:]):
        if b.start <= a.start:
            raise ValueError(f"nến không tăng dần / trùng: {a.start} rồi {b.start}")
    if len({b.symbol for b in bars}) > 1:
        raise ValueError("collect_ext nhận một mã mỗi lần")
    n_hist = int(getattr(fn, "history_days", 0) or 0)
    days: dict[date, list[Bar]] = {}
    for b in bars:
        days.setdefault(b.start.date(), []).append(b)
    order = sorted(days)
    rows: list[tuple[Bar, Optional[float]]] = []
    gap_dropped = 0
    for k, d in enumerate(order):
        history = tuple(x for dd in order[max(0, k - n_hist):k] for x in days[dd]) if n_hist else ()
        seq = days[d]
        for i in range(len(seq)):
            value = fn(_Prefix(seq, i + 1), history)
            # kỳ tính theo số nến: chỗ thiếu phút (bảo trì sàn, phút không có tick) làm kỳ dài hơn thật ⇒ bỏ
            j = i + horizon
            if value is not None and j < len(seq) and \
                    (seq[j].start - seq[i].start).total_seconds() != horizon * seq[i].interval_s:
                value, gap_dropped = None, gap_dropped + 1
            rows.append((seq[i], value))
    obs = forward_observations(rows, horizon, entry_from, entry_until, exit_by)
    if date_from is not None:
        obs = [o for o in obs if o.day >= date_from]
    return obs, {"days": len(order), "n_bars": len(bars), "gap_dropped": gap_dropped,
                 "first_day": order[0] if order else None, "last_day": order[-1] if order else None}
