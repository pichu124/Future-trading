"""Luật chấm của phòng thi — hàm thuần, không đọc file (research/log.md 23/12/2026, luật 3).

Chuỗi được chấm: lãi ròng từng lệnh với phí theo GIÁ LÚC ĐÓ, chia cho ADR10 của ngày vào lệnh, cộng theo ngày vào.
ĐẠT ⇔ (p một phía < 0,1/39/2 ở cửa sổ 2020 → hoặc 2022 →) VÀ tổng từ 2022 > 0 VÀ có lệnh ở ≥ 28 % số phiên của cả hai cửa sổ.
Mọi trường hợp khác: KHÔNG.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Iterable, Mapping, Optional, Sequence

import numpy as np

from backtest.report import TradeRecord
from backtest.validation import lag1_autocorr

DAT, KHONG = "ĐẠT", "KHÔNG"


@dataclass(frozen=True)
class Rules:
    """Con số người dùng duyệt 23/12/2026 (`busy_percent`: 24/12). Đổi bất kỳ số nào = luật mới, phải hỏi lại người dùng."""
    old_trials: int = 15
    quota: int = 24
    alpha: float = 0.1
    windows: tuple[date, ...] = (date(2020, 1, 1), date(2022, 1, 1))
    sessions: tuple[int, ...] = (1255, 756)   # số phiên có nến của từng cửa sổ, tới hết `last_day`
    busy_percent: int = 28                    # thưa lệnh hơn ⇒ lần thua to chưa kịp tới, p lật dấu không thấy được
    first_day: date = date(2019, 10, 1)       # nạp nến từ đây để đủ lịch sử và ADR10; trước 2020 không chấm
    last_day: date = date(2025, 7, 21)
    fixed_fee_points: float = 0.0625          # phí cố định mỗi chiều, điểm/HĐ (0,125 một lượt)
    tax_rate: float = 9.24e-5                 # thuế mỗi chiều = 9,24e-5 × giá, điểm/HĐ
    adr_days: int = 10
    day_loss_adr: float = 0.6                 # giới hạn lỗ ngày trong máy chấm = 0,6 × ADR10
    flips: int = 2_000_000                    # luật: ≥ 200.000; nhiều hơn để seed không đổi kết quả sát ngưỡng
    seed: int = 20261223
    block: int = 5
    looks: tuple[int, ...] = (120, 240, 480)  # chạy thử trên phiên mới: nhìn lãi lỗ sau từng này phiên ĐÃ CHƠI, chia đều α cho các lần

    @property
    def idea_alpha(self) -> float:
        return self.alpha / (self.old_trials + self.quota)

    @property
    def window_alpha(self) -> float:
        return self.idea_alpha / len(self.windows)

    @property
    def busy_days(self) -> tuple[int, ...]:
        """Số ngày có lệnh tối thiểu ở từng cửa sổ."""
        return tuple(-(-n * self.busy_percent // 100) for n in self.sessions)


RULES = Rules()


def net_points(t: TradeRecord, rules: Rules = RULES) -> float:
    """Lãi ròng một lệnh (điểm). `gross_points` đã gồm spread + trượt giá vì tính từ giá khớp."""
    return t.gross_points - t.qty * (2 * rules.fixed_fee_points + rules.tax_rate * (t.entry_price + t.exit_price))


def day_scores(trades: Iterable[TradeRecord], adr: Mapping[date, Optional[float]],
               rules: Rules = RULES) -> dict[date, float]:
    """{ngày vào lệnh: Σ lãi ròng / ADR10} theo thứ tự thời gian. Ngày trước 2020 và ngày không có ADR10 ⇒ không chấm."""
    out: dict[date, float] = {}
    for t in trades:
        d = t.entry_ts.date()
        if d > rules.last_day:
            raise ValueError(f"Lệnh ngày {d} nằm sau cửa sổ thi")
        width = adr.get(d)
        if d < rules.windows[0] or width is None:
            continue
        x = net_points(t, rules) / width
        if not (math.isfinite(x) and width > 0):
            raise ValueError("Lãi lỗ hoặc ADR10 không phải số hữu hạn")
        out[d] = out.get(d, 0.0) + x
    return dict(sorted(out.items()))


# hàng b = dấu ±1 của 8 ngày ứng với 8 bit của byte b
_SIGNS = (((np.arange(256)[:, None] >> np.arange(8)) & 1) * 2 - 1).astype(float)


def flip_pvalue(x: Sequence[float], block: int = 1, flips: int = RULES.flips, seed: int = RULES.seed,
                chunk: int = 20_000) -> Optional[float]:
    """p một phía của phép lật dấu: tỉ lệ lần lật có tổng ≥ tổng thật. `block` > 1 ⇒ lật nguyên khối ngày liền nhau.

    Dấu lấy từ bit thô của PCG64 (numpy cam kết không đổi giữa các phiên bản) ⇒ máy nào chạy cũng ra cùng một số.
    Tra bảng 8 ngày một byte thay vì nhân ma trận: 2 triệu lần lật × 1.255 ngày mất vài giây, RAM không đáng kể.
    """
    v = np.asarray(x, dtype=float)
    if len(v) < 3 or not np.any(v):
        return None
    if block > 1:
        v = np.add.reduceat(v, np.arange(0, len(v), block))
    a = np.abs(v)
    n_bytes = -(-len(a) // 8)
    table = (np.pad(a, (0, 8 * n_bytes - len(a))).reshape(n_bytes, 8) @ _SIGNS.T).ravel()
    offset = np.arange(n_bytes) * 256
    target = v.sum() - 1e-9 * a.sum()                     # hoà (sai số làm tròn) tính là "≥"
    bits = np.random.PCG64(seed)
    hits, left = 0, flips
    while left:
        n = min(chunk, left)
        raw = bits.random_raw(-(-n * n_bytes // 8)).view(np.uint8)[:n * n_bytes].reshape(n, n_bytes)
        hits += int(np.count_nonzero(table[raw + offset].sum(axis=1) >= target))
        left -= n
    return (hits + 1) / (flips + 1)


def window_pvalue(x: Sequence[float], rules: Rules = RULES) -> Optional[float]:
    """p của một cửa sổ, theo luật 4 (03/12/2026): |ρ₁| > 2/√n ⇒ thêm lật dấu khối 5 ngày, lấy p lớn hơn."""
    p = flip_pvalue(x, 1, rules.flips, rules.seed)
    rho = lag1_autocorr(x)
    if p is None or rho is None or abs(rho) <= 2 / math.sqrt(len(x)):
        return p
    return max(p, flip_pvalue(x, rules.block, rules.flips, rules.seed))


def verdict(scores: Mapping[date, float], rules: Rules = RULES) -> str:
    """Một chữ: ĐẠT hoặc KHÔNG. Luôn tính đủ mọi cửa sổ, để thời gian chạy không nói ra ý trượt vì điều kiện nào."""
    parts = [[scores[d] for d in sorted(scores) if d >= first] for first in rules.windows]
    ps = [window_pvalue(x, rules) for x in parts]
    busy = all(len(x) >= n for x, n in zip(parts, rules.busy_days))
    return DAT if busy and sum(parts[-1]) > 0 and any(p is not None and p < rules.window_alpha for p in ps) else KHONG


# ------------------------------------------------------------ kiểu lãi lỗ ----

def _fast_pvalue(total: np.ndarray, sq: np.ndarray, fourth: np.ndarray) -> np.ndarray:
    """p lật dấu gần đúng từ Σx, Σx², Σx⁴ (Edgeworth: tổng lật dấu có cumulant bậc bốn −2Σx⁴). Không dùng để chấm."""
    z = total / np.sqrt(np.maximum(sq, 1e-300))
    out, far = np.ones_like(z), z > 2                     # z ≤ 2 ⇒ p > 0,02, không bao giờ vượt ngưỡng
    t = z[far]
    normal = np.array([math.erfc(v / math.sqrt(2)) / 2 for v in t])
    out[far] = normal - np.exp(-t * t / 2) / math.sqrt(2 * math.pi) * fourth[far] / sq[far] ** 2 / 12 * (t ** 3 - 3 * t)
    return out


def false_alarm(x: Sequence[float], share: float, rules: Rules = RULES, new: bool = False, sets: int = 200_000, seed: int = 42,
                chunk: int = 4_000) -> float:
    """Ý KHÔNG có lợi thế nhưng lãi lỗ có kiểu như `x` lọt luật ĐẠT gấp mấy lần mức định α. Không đo được ⇒ inf.

    `x`: điểm từng ngày có lệnh ở sân tập; `share`: tỉ lệ phiên có lệnh. Mỗi bộ giả bốc lại các ngày của `x` đã trừ trung bình,
    đủ số ngày của hai cửa sổ thi. Cùng ý với `backtest.power.simulated_power` lợi thế 0 mà luật nêu; hàm đó chỉ lặp 400 lần nên
    không đo được mức 0,26 %. `new`: đo cho ý bỏ qua phòng thi, tức xác suất được xác nhận oan ở một trong ba lần nhìn của bước chạy thử.
    """
    v = np.asarray(x, dtype=float)
    if len(v) < 3 or not np.isfinite(v).all() or v.std() == 0:
        return math.inf
    v = ((v - v.mean()) / v.std()).astype(np.float32)
    spans = sorted(rules.looks if new else rules.sessions)       # cửa sổ thi: đoạn gần nhất trước, rồi nối thêm các ngày cũ hơn
    ends = [0] + [round(n * share) for n in spans]
    rng, hits = np.random.default_rng(seed), 0
    for done in range(0, sets, chunk):
        sums, passed, may = np.zeros((3, min(chunk, sets - done))), False, True
        for k, n in enumerate(ends[1:]):
            y = v[rng.integers(0, len(v), size=(sums.shape[1], n - ends[k]))]
            sq = y * y
            sums += [part.sum(axis=1, dtype=float) for part in (y, sq, sq * sq)]
            if k == 0 and not new:
                may = sums[0] > 0                         # điều kiện (2): tổng từ 2022 dương
            passed = passed | (_fast_pvalue(*sums) < rules.idea_alpha / len(spans))
        hits += int(np.count_nonzero(passed & may))
    return hits / sets / rules.idea_alpha
