"""Nạp lại nến hôm nay khi runner khởi động GIỮA phiên (sự cố 02/12/2026: reset 12:50, khởi động lại 13:07 ⇒ chiến
lược #3 mất nến buổi sáng trong bộ nhớ và lỡ quyết định duy nhất trong ngày).

Runner chạy lại các nến đã đóng của hôm nay qua chiến lược để dựng lại trạng thái (chiến lược là hàm của chuỗi nến đã
thấy); tín hiệu sinh ra trong lúc chạy lại thuộc QUÁ KHỨ ⇒ chỉ ghi log, KHÔNG đặt lệnh (runner lo phần đó).
Module này thuần: lọc nến, tìm khoảng trống, dựng nến từ recorder / khớp lệnh lịch sử, chọn nguồn đủ nhất.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable, Iterable, Optional, Sequence

from core.clock import SessionSchedule
from core.models import Bar
from recorder.tick_recorder import load_ticks
from recorder.validate import build_bars

Source = tuple[str, Callable[[], Sequence[Bar]]]


def _segments(day: date, sched: SessionSchedule) -> list[tuple[datetime, datetime]]:
    return [(datetime.combine(day, sched.continuous_am_start), datetime.combine(day, sched.lunch_start)),
            (datetime.combine(day, sched.continuous_pm_start), datetime.combine(day, sched.atc_start))]


def closed_session_bars(bars: Iterable[Bar], symbol: str, day: date, now: datetime,
                        sched: SessionSchedule) -> list[Bar]:
    """Nến của `symbol` ngày `day`, mở trong phiên liên tục (sáng/chiều), ĐÃ ĐÓNG tại `now`; không trùng, tăng dần."""
    segs = _segments(day, sched)
    out: dict[datetime, Bar] = {}
    for b in bars:
        if b.symbol != symbol or b.start.date() != day:
            continue
        if b.start + timedelta(seconds=b.interval_s) > now:
            continue
        if not any(a <= b.start < z for a, z in segs):
            continue
        out.setdefault(b.start, b)
    return [out[k] for k in sorted(out)]


def coverage_gaps(bars: Sequence[Bar], now: datetime, sched: SessionSchedule,
                  min_gap_minutes: int = 3) -> list[tuple[datetime, int]]:
    """Các đoạn ≥ `min_gap_minutes` phút liên tiếp KHÔNG có nến, trong phiên liên tục từ đầu ngày tới phút đã đóng
    gần nhất trước `now` ⇒ [(phút đầu đoạn thiếu, số phút)]. HĐ tháng gần khớp lệnh gần như mọi phút."""
    have = {b.start.replace(second=0, microsecond=0) for b in bars}
    last_closed = now.replace(second=0, microsecond=0)
    gaps: list[tuple[datetime, int]] = []
    for a, z in _segments(now.date(), sched):
        run_start, run = None, 0
        t = a
        while t < min(z, last_closed):
            if t in have:
                if run >= min_gap_minutes:
                    gaps.append((run_start, run))
                run_start, run = None, 0
            else:
                run_start = run_start or t
                run += 1
            t += timedelta(minutes=1)
        if run >= min_gap_minutes:
            gaps.append((run_start, run))
    return gaps


def recorder_bars(raw_dir: Path | str, day: date, symbol: str) -> list[Bar]:
    """Nến 1 phút dựng từ tick recorder đã ghi hôm nay (`<raw_dir>/<ngày>/`, gồm part chưa gộp)."""
    d = Path(raw_dir) / day.isoformat()
    if not d.exists():
        return []
    return build_bars([t for t in load_ticks(d) if t.symbol == symbol])


def trade_rows_to_bars(rows: Sequence[dict], symbol: str) -> list[Bar]:
    """Nến 1 phút từ khớp lệnh lịch sử DNSE (`ts`, `matchPrice`, `matchQtty`)."""
    groups: dict[datetime, list[dict]] = {}
    for r in sorted((r for r in rows if r.get("matchPrice") is not None), key=lambda r: r["ts"]):
        groups.setdefault(r["ts"].replace(second=0, microsecond=0), []).append(r)
    out = []
    for start in sorted(groups):
        px = [float(r["matchPrice"]) for r in groups[start]]
        out.append(Bar(symbol, start, px[0], max(px), min(px), px[-1],
                       sum(int(r.get("matchQtty") or 0) for r in groups[start])))
    return out


def choose_bars(sources: Sequence[Source], now: datetime, sched: SessionSchedule, symbol: Optional[str] = None,
                day: Optional[date] = None, min_gap_minutes: int = 3
                ) -> tuple[list[Bar], Optional[str], list[tuple[datetime, int]], list[str]]:
    """Thử lần lượt các nguồn; nguồn đầu tiên không thiếu ⇒ dùng ngay; không nguồn nào đủ ⇒ nguồn thiếu ít phút nhất.
    ⇒ (nến, tên nguồn, khoảng trống, lỗi từng nguồn)."""
    best: tuple[list[Bar], Optional[str], list] = ([], None, coverage_gaps([], now, sched, min_gap_minutes))
    errors: list[str] = []
    for name, load in sources:
        try:
            bars = list(load())
        except Exception as exc:                      # nguồn hỏng không được làm hỏng khởi động
            errors.append(f"{name}: {type(exc).__name__}: {exc}")
            continue
        if symbol is not None and day is not None:
            bars = closed_session_bars(bars, symbol, day, now, sched)
        gaps = coverage_gaps(bars, now, sched, min_gap_minutes)
        if not gaps:
            return bars, name, [], errors
        if sum(n for _, n in gaps) < sum(n for _, n in best[2]):
            best = (bars, name, gaps)
    return best[0], best[1], best[2], errors
