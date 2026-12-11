"""Tín hiệu cho giai đoạn đo tín hiệu (`backtest/signal_study.py`) — hàm THUẦN `(bars_today, history) -> số | None`.

Nhận đúng hai trường của `StrategyContext`: `bars_today` = nến đã đóng hôm nay của hợp đồng giao dịch, gồm nến hiện
tại; `history` = các phiên trước, back-adjust. Không I/O, không đọc giờ hệ thống. Hàm cần lịch sử khai báo
`fn.history_days`; hàm cần chuỗi tham chiếu (vd chỉ số VN30) khai báo `fn.ref_series` và nhận thêm tham số thứ ba
`ref_today` = nến tham chiếu đã đóng của hôm nay tới phút hiện tại. Định nghĩa từng tín hiệu CHỐT trong research/log.md ("Đăng ký trước #10, #11, #12", 27/11/2026) —
đổi bất kỳ số nào = cấu hình MỚI (thêm dòng bảng, tăng `n_trials`), không sửa tại chỗ.
"""
from __future__ import annotations

from typing import Optional, Sequence

from core.models import Bar
from strategy.indicators import adr_before

FLOW_BARS = 30      # #10: số nến gần nhất của hôm nay
TREND_ADR_DAYS = 10  # #11: số phiên tính ADR
BASIS_LOOKBACK = 30  # #12: số phút khớp được (có cả nến HĐ và nến chỉ số) gần nhất trước phút hiện tại
BASIS_ADR_DAYS = 10  # #12: số phiên tính ADR
EXTREME_ADR_DAYS = 10    # P2: số phiên tính ADR
EXTREME_THRESHOLD = 0.12  # P2: |X| tối thiểu (đơn vị ADR10) để phút được tính là cực mạnh


def volume_flow(bars_today: Sequence[Bar], history: Sequence[Bar]) -> Optional[float]:
    """#10 — dòng tiền theo khối lượng: F = Σ dấu(đóng − mở) × KL / Σ KL trên 30 nến gần nhất của hôm nay, ∈ [−1, 1].

    None khi hôm nay chưa đủ 30 nến, có nến trong cửa sổ mang khối lượng không tin được, hoặc tổng khối lượng bằng 0.
    """
    if len(bars_today) < FLOW_BARS:
        return None
    window = bars_today[-FLOW_BARS:]
    if not all(b.volume_reliable for b in window):
        return None
    total = sum(b.volume for b in window)
    if total <= 0:
        return None
    signed = sum(b.volume * ((b.close > b.open) - (b.close < b.open)) for b in window)
    return signed / total


def intraday_trend(bars_today: Sequence[Bar], history: Sequence[Bar]) -> Optional[float]:
    """#11 — xu hướng trong ngày: T = (đóng nến hiện tại − mở nến đầu tiên hôm nay) / ADR10.

    ADR10 = trung bình (đỉnh − đáy) của đúng 10 phiên trước hôm nay trong `history`; thiếu ⇒ None.
    """
    if not bars_today:
        return None
    adr = adr_before(history, bars_today[-1].start.date(), TREND_ADR_DAYS)
    if adr is None:
        return None
    return (bars_today[-1].close - bars_today[0].open) / adr


intraday_trend.history_days = TREND_ADR_DAYS


def extreme_move(bars_today: Sequence[Bar], history: Sequence[Bar]) -> Optional[float]:
    """P2 — phút biến động cực mạnh: X = (đóng nến hiện tại − đóng nến liền trước) / ADR10; |X| < 0,12 ⇒ 0.

    None khi hôm nay chưa có hai nến liền phút (cách đúng 60 s) ở cuối, hoặc thiếu ADR10. CHƯA đăng ký: trượt tiêu chí lực
    03/12/2026 (research/log.md, "P2") ⇒ chưa được đo trên dữ liệu thật.
    """
    if len(bars_today) < 2:
        return None
    prev, cur = bars_today[-2], bars_today[-1]
    if (cur.start - prev.start).total_seconds() != 60:
        return None
    adr = adr_before(history, cur.start.date(), EXTREME_ADR_DAYS)
    if adr is None:
        return None
    x = (cur.close - prev.close) / adr
    return x if abs(x) >= EXTREME_THRESHOLD - 1e-9 else 0.0


extreme_move.history_days = EXTREME_ADR_DAYS


def basis_deviation(bars_today: Sequence[Bar], history: Sequence[Bar], ref_today: Sequence[Bar]) -> Optional[float]:
    """#12 — basis lệch khỏi mức quen: D = (basis(t) − B(t)) / ADR10.

    basis(t) = đóng HĐ(t) − đóng VN30(t), chỉ ở phút có CẢ HAI nến (cùng giờ mở). B(t) = trung bình basis của 30 phút khớp
    được GẦN NHẤT TRƯỚC t trong hôm nay. None khi: phút hiện tại thiếu nến chỉ số, chưa đủ 30 phút khớp trước đó, hoặc
    thiếu ADR10. `ref_today` = nến chỉ số đã đóng của hôm nay (nến khác ngày bị bỏ qua).
    """
    if not bars_today or not ref_today:
        return None
    cur = bars_today[-1]
    adr = adr_before(history, cur.start.date(), BASIS_ADR_DAYS)
    if adr is None:
        return None
    ref = {b.start: b.close for b in ref_today}          # khoá là giờ mở đầy đủ (có ngày) ⇒ nến khác ngày không khớp
    now = ref.get(cur.start)
    if now is None:
        return None
    prev: list[float] = []
    for b in reversed(bars_today[:-1]):
        c = ref.get(b.start)
        if c is not None:
            prev.append(b.close - c)
            if len(prev) == BASIS_LOOKBACK:
                break
    if len(prev) < BASIS_LOOKBACK:
        return None
    return ((cur.close - now) - sum(prev) / BASIS_LOOKBACK) / adr


basis_deviation.history_days = BASIS_ADR_DAYS
basis_deviation.ref_series = "VN30"
