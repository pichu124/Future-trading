"""Nguồn tham chiếu cho kiểm định cuối ngày (`scripts/validate_day.py`) — sửa 11/12/2026.

Trước đây kiểm định chỉ có giá tham chiếu khi người chạy truyền tay `--ref-price`, và chỉ tìm bar tham chiếu ở
`data/imported/` (vnstock-dashboard, đã không còn) ⇒ hằng ngày bỏ qua kiểm biên độ ±% và so OHLC. Nay tự tìm:

- Giá tham chiếu của HĐ trong ngày `day`, theo thứ tự tin cậy:
  1. `basic_price` của DNSE secdef do `recorder/open_interest.py` chụp (`<data>/open_interest/<day>.parquet`), chỉ
     nhận bản có `source_time` trong ngày `day` và TRƯỚC giờ đóng cửa phiên: secdef phát lại buổi tối đã mang giá của
     phiên kế tiếp (fixture thật `dnse_real_20261109.json`: time 19:58 09/11, basicPrice 1828 = đóng cửa 09/11). Còn
     nhiều giá khác nhau ⇒ bỏ secdef (không chọn bừa);
  2. giá đóng cửa (nến cuối, ATC) của phiên giao dịch liền trước, từ `<data>/history/ohlc1m/<HĐ>/<ngày trước>.parquet`
     (`download_history.py`). Đối chiếu 11/12/2026: đóng cửa 10/12 = 1770,0 = `basicPrice` secdef 11/12.
  Không có nguồn nào ⇒ `None` + lý do (không tự đoán).
- Bar tham chiếu: `<data>/imported/<day>.parquet` nếu còn, không thì nến sở `<data>/history/ohlc1m/<HĐ>/<day>.parquet`.
"""
from __future__ import annotations

from datetime import date, time
from pathlib import Path
from typing import Optional

from core.calendar import TradingCalendar

OI_SUBDIR = "open_interest"
HISTORY_BARS = Path("history") / "ohlc1m"


def history_bars_path(data_dir: Path, symbol: str, day: date) -> Path:
    return Path(data_dir) / HISTORY_BARS / symbol / f"{day.isoformat()}.parquet"


def reference_bars_path(data_dir: Path, symbol: str, day: date) -> Optional[Path]:
    """Bar tham chiếu của ngày: dashboard (`imported/`) nếu có, không thì nến sở đã tải; không có ⇒ None."""
    for p in (Path(data_dir) / "imported" / f"{day.isoformat()}.parquet", history_bars_path(data_dir, symbol, day)):
        if p.exists():
            return p
    return None


def _from_secdef(data_dir: Path, symbol: str, day: date, session_close: time) -> Optional[float]:
    import pandas as pd

    path = Path(data_dir) / OI_SUBDIR / f"{day.isoformat()}.parquet"
    if not path.exists():
        return None
    df = pd.read_parquet(path, columns=["contract", "basic_price", "source_time"])
    df = df[(df["contract"] == symbol) & df["basic_price"].notna() & df["source_time"].notna()]
    st = pd.to_datetime(df["source_time"])
    df = df[(st.dt.date == day) & (st.dt.time < session_close)]
    prices = sorted(set(float(p) for p in df["basic_price"]))
    return prices[0] if len(prices) == 1 else None   # không có / nhiều giá trong phiên ⇒ dùng nguồn dự phòng


def _from_previous_close(data_dir: Path, symbol: str, day: date, calendar: TradingCalendar) -> Optional[tuple[float, date]]:
    import pandas as pd

    prev = calendar.previous_trading_day(day)
    path = history_bars_path(data_dir, symbol, prev)
    if not path.exists():
        return None
    df = pd.read_parquet(path, columns=["start", "close"])
    if df.empty:
        return None
    return float(df.sort_values("start")["close"].iloc[-1]), prev


def reference_price(data_dir: Path, symbol: str, day: date, calendar: TradingCalendar,
                    session_close: time = time(14, 45)) -> tuple[Optional[float], str]:
    """(giá tham chiếu, mô tả nguồn) — hoặc (None, lý do không có)."""
    px = _from_secdef(data_dir, symbol, day, session_close)
    if px is not None:
        return px, f"secdef DNSE basicPrice {day}"
    prev = _from_previous_close(data_dir, symbol, day, calendar)
    if prev is not None:
        return prev[0], f"giá đóng cửa {symbol} phiên {prev[1]} (nến sở)"
    return None, (f"không có secdef {OI_SUBDIR}/{day}.parquet cho {symbol} lẫn nến sở phiên trước "
                  f"({HISTORY_BARS.as_posix()}/{symbol}/{calendar.previous_trading_day(day)}.parquet)")
