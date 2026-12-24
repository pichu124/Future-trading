"""Hàng rào ngày: ai được đọc giá VN30F của ngày nào (CLAUDE.md mục 6b, research/log.md 23/12/2026).

Mặc định là "research": chỉ sân tập. Đọc ngày khác phải nói rõ mục đích đã đăng ký, ở chỗ gọi, không có cờ dòng lệnh.
- Trỏ vào cả kho: `readable` bỏ file mang tên ngày niêm phong, không mở, và in một dòng nói đã bỏ gì.
- Gõ thẳng ngày niêm phong, không còn file nào, hoặc trong file có ngày niêm phong ⇒ `SealedDates`.
Hàng rào chặn NHẦM LẪN (chạy quên --from/--to, trỏ vào cả kho), không chặn được người cố tình đọc thẳng file.
"""
from __future__ import annotations

import itertools
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable, Optional

EXAM, YARD, OOS_A, RESERVED, NEW = "phòng thi", "sân tập", "OOS-A niêm phong", "để dành cho #12, P1 và kiểm toán chi phí", \
    "phiên mới"

# ngày cuối của từng vùng, theo thứ tự thời gian
_ZONE_ENDS = (
    (date(2025, 7, 21), EXAM),
    (date(2025, 12, 31), YARD),
    (date(2026, 3, 24), OOS_A),
    (date(2026, 10, 14), YARD),
    (date(2027, 3, 31), RESERVED),
    (date.max, NEW),
)

READERS: dict[str, frozenset[str]] = {
    "research": frozenset({YARD}),
    "exam": frozenset({EXAM}),
    "#12": frozenset({YARD, RESERVED}),        # sân tập chỉ để làm lịch sử ADR10 trước 15/10/2026
    "P1": frozenset({YARD, RESERVED}),
    "cost": frozenset({YARD, RESERVED, NEW}),  # chi phí khớp, không đo lãi lỗ
    "forward": frozenset({NEW}),               # chạy thử ý đã ĐẠT. RESERVED: người dùng chưa quyết (research/log.md 23/12/2026)
    "ops": frozenset({EXAM, YARD, OOS_A, RESERVED, NEW}),   # chạy bot, tải và kiểm file — không phải nghiên cứu
}

WINDOWS_12 = ((date(2026, 10, 15), date(2026, 12, 31)), (date(2027, 1, 4), date(2027, 3, 31)))      # IS, OOS của #12


class SealedDates(ValueError):
    """Dữ liệu chạm ngày mà mục đích này không được đọc."""


def zone(d: date) -> str:
    return next(name for last, name in _ZONE_ENDS if d <= last)


def spans(*names: str) -> tuple[tuple[date, date], ...]:
    """((ngày đầu, ngày cuối), …) của các vùng này; các vùng liền nhau gộp thành một khoảng. Đầu để ngỏ là `date.min`, cuối là `date.max`."""
    out, first = [], date.min
    for wanted, zones in itertools.groupby(_ZONE_ENDS, key=lambda z: z[1] in names):
        last = max(end for end, _ in zones)
        if wanted:
            out.append((first, last))
        first = last + timedelta(days=last < date.max)            # sau `date.max` không còn ngày nào
    return tuple(out)


def _between(first: date, last: date) -> str:
    return f"tới {last}" if first == date.min else f"từ {first}" if last == date.max else f"{first} → {last}"


def allowed(d: date, purpose: str = "research") -> bool:
    if purpose not in READERS:
        raise ValueError(f"Mục đích đọc dữ liệu {purpose!r} không có trong hàng rào ({', '.join(READERS)})")
    return zone(d) in READERS[purpose]


def sealed_note(days: Iterable[date], purpose: str = "research") -> str:
    """"vùng: số ngày (đầu → cuối); …" của các ngày không được đọc; "" nếu không có."""
    bad: dict[str, list[date]] = {}
    allowed(date.min, purpose)                                                    # mục đích lạ thì lỗi cả khi `days` rỗng
    for d in sorted(set(days)):
        if not allowed(d, purpose):
            bad.setdefault(zone(d), []).append(d)
    return "; ".join(f"{name}: {len(ds)} ngày ({ds[0]} → {ds[-1]})" for name, ds in bad.items())


def check(days: Iterable[date], purpose: str = "research", what: str = "dữ liệu") -> None:
    """Mọi ngày trong `days` đều được phép với `purpose`, không thì `SealedDates` (nêu vùng, số ngày, cách sửa)."""
    if bad := sealed_note(days, purpose):
        may = " hoặc ".join(_between(*span) for span in spans(*READERS[purpose]))
        raise SealedDates(f"{what}: chạm ngày bị niêm phong — {bad}. Giới hạn bằng --from/--to trong phần {purpose} được đọc ({may}; "
                          "CLAUDE.md mục 6b)")


def name_day(p: Path) -> Optional[date]:
    """Ngày trong TÊN: `2026-10-15.parquet`, thư mục `2026-10-15`, hoặc file nằm trong thư mục ngày; không có ⇒ None."""
    p = Path(p)
    for name in ((p.stem if p.suffix == ".parquet" else p.name), p.parent.name):
        try:
            return date.fromisoformat(name)
        except ValueError:
            continue
    return None


def readable(paths: Iterable[Path], purpose: str = "research", what: str = "dữ liệu",
             stats: Optional[dict] = None) -> list[Path]:
    """Bỏ file mang tên ngày không được đọc, KHÔNG MỞ, và in ra stderr đã bỏ gì; không còn file nào ⇒ `SealedDates`.

    Bỏ qua chứ không ném lỗi vì lệnh #12 cần phiên sân tập trước 15/10/2026 làm lịch sử ADR10, mà kho SSI có cả OOS-A.
    Tên không phải ngày ⇒ giữ; `check` sau khi đọc sẽ soi nội dung.
    """
    days = {p: name_day(p) for p in paths}
    keep = [p for p, d in days.items() if d is None or allowed(d, purpose)]
    if not keep:
        check([d for d in days.values() if d], purpose, what)
    if note := sealed_note([d for d in days.values() if d], purpose):
        print(f"(hàng rào ngày, mục đích {purpose}: không mở {note})", file=sys.stderr)
        if stats is not None:
            stats["sealed"] = note
    return keep


def signal_purpose(signal: str, horizon: int, expected_sign: int, threshold: Optional[float],
                   threshold_quantile: Optional[float] = None, *, date_from: Optional[date], until: Optional[date],
                   today: date) -> str:
    """Phép đo `signal_study` này có đúng là #12 đã đăng ký không: tín hiệu, kỳ, chiều, ngưỡng, và ĐÚNG một trong hai cửa
    sổ (research/log.md dòng 552–563); không ⇒ nghiên cứu thường. Cửa sổ chưa kết thúc ⇒ từ chối (dòng 560)."""
    registered = ("strategy.signals:basis_deviation", 30, -1, 0.10, None)
    if (signal, horizon, expected_sign, threshold, threshold_quantile) != registered or (date_from, until) not in WINDOWS_12:
        return "research"
    if today <= until:
        raise SealedDates(f"#12: cửa sổ {date_from} → {until} chưa kết thúc — chỉ đo một lần, sau ngày {until}")
    return "#12"
