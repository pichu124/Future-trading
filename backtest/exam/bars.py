"""Kho nến 1 phút Entrade (`data/ext/entrade_1m/<chuỗi>/YYYY-MM.parquet`) cho sân tập và phòng thi — cùng một đường đọc.

- Chuỗi cuốn F1M/F2M đổi sang mã hợp đồng của từng ngày; F2M chỉ lấy ở ngày trước roll và ngày bot đã sang F2M.
- Khối lượng luôn bị bỏ (chưa kiểm) ⇒ ý cần khối lượng không ra lệnh nào, ở sân tập cũng như phòng thi.
- Thông báo lỗi chỉ nêu tên file, số dòng, tháng; không bao giờ nêu giá.
"""
from __future__ import annotations

import hashlib
import io
import json
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Collection, Iterable, Mapping, Optional

import numpy as np
import pandas as pd

from backtest import fence
from backtest.exam.rules import Rules
from core import contracts
from core.calendar import TradingCalendar
from core.models import Bar
from core.settings import Settings

SERIES = ("VN30F1M", "VN30F2M")
CHECKED = "bars.json"            # trong thư mục state của máy: dấu "đã đối chiếu kho nến với bản kê"
RELOAD = "Sửa: xoá các file đó rồi chạy lại scripts/import_entrade_1m.py cho chuỗi đó (tháng nào có file đọc được thì script bỏ qua)"
MAX_HOLE = 60                    # phút giao dịch không có nến nào: máy chấm coi là mất dữ liệu; kho thật dài nhất 35 (đo trên nhãn giờ)
_PRICES = ["open", "high", "low", "close"]


class BarsError(RuntimeError):
    """Kho nến thiếu, hỏng hoặc khác bản kê."""


def reload(store: Path) -> str:
    """Cách sửa một kho đo ở sân tập. Kho không có tháng nào của phòng thi (phiên AI) thì chỉ bảo tải nến sân tập: làm theo lời báo mà cầm luôn
    nến phòng thi thì mất lớp niêm phong."""
    sealed_until = f"{fence.spans(fence.YARD)[0][0]:%Y-%m}"
    if any(month < sealed_until for series in SERIES for month in _months(store, series)):
        return RELOAD
    return f'Sửa: xoá các file đó nếu có, rồi gõ python scripts/import_entrade_1m.py --yard --out "{store}"'


def _broken(f: Path, why: str) -> BarsError:
    return BarsError(f"{f.parent.name}/{f.stem}: {why}. {reload(f.parents[1])}")


def _prices_ok(df: pd.DataFrame) -> bool:
    px = df[_PRICES].to_numpy(dtype=float)
    return bool(np.isfinite(px).all() and (px > 0).all() and (px[:, 1] >= px.max(axis=1)).all() and (px[:, 2] <= px.min(axis=1)).all())


def _calendar_days(first: date, last: date) -> Iterable[date]:
    return (first + timedelta(days=i) for i in range((last - first).days + 1))


def _read_month(f: Path) -> pd.DataFrame:
    """Một file tháng → ts giờ VN không múi, xếp tăng dần, giá là số hữu hạn."""
    try:
        df = pd.read_parquet(f, columns=["ts", *_PRICES])
    except Exception:                                      # pyarrow ném đủ loại; nội dung lỗi có thể chứa dữ liệu
        raise _broken(f, "không đọc được file") from None
    if not len(df):
        return df
    if df["ts"].dt.tz is None:
        raise _broken(f, "cột ts không có múi giờ")
    df = df.assign(ts=df["ts"].dt.tz_convert("UTC+07:00").dt.tz_localize(None)).sort_values("ts", kind="stable")
    if not _prices_ok(df) or df["ts"].duplicated().any():
        raise _broken(f, "có giá không hợp lệ hoặc phút trùng")
    if {f"{t:%Y-%m}" for t in df["ts"].iloc[[0, -1]]} != {f.stem}:
        raise _broken(f, "có nến của tháng khác")
    return df.reset_index(drop=True)


def _months(store: Path, series: str) -> dict[str, Path]:
    return {f.stem: f for f in sorted((Path(store) / series).glob("????-??.parquet"))}


def load(store: Path, first: date, last: date, cal: TradingCalendar, purpose: str, roll_days: int = 1) -> list[Bar]:
    """Nến của các ngày [first, last], đủ để engine tự chọn hợp đồng và tự đo chênh roll. Hàng rào kiểm TRƯỚC khi mở file."""
    fence.check(_calendar_days(first, last), purpose, "kho nến Entrade")
    out: list[Bar] = []
    for series in SERIES:
        files = {m: f for m, f in _months(store, series).items() if f"{first:%Y-%m}" <= m <= f"{last:%Y-%m}"}
        if not files:
            full = f"Tải: python scripts/import_entrade_1m.py --symbol {series}"
            raise BarsError(f"Không có file {series} nào từ {first:%Y-%m} tới {last:%Y-%m} trong {store}. {full if purpose == 'exam' else reload(store)}")
        for f in files.values():
            df = _read_month(f)
            for day, rows in df.groupby(df["ts"].dt.date) if len(df) else ():
                if not first <= day <= last:
                    continue
                if not cal.is_trading_day(day):
                    raise BarsError(f"{series}: có nến ngày {day} mà lịch ghi là ngày nghỉ")
                symbol = contracts.listed_contracts(day, cal)[series]
                if series == "VN30F2M" and symbol not in (
                        contracts.trading_contract(day, cal, roll_days),
                        contracts.trading_contract(cal.next_trading_day(day), cal, roll_days)):
                    continue
                out += [Bar(symbol, ts.to_pydatetime(), o, h, lo, c, 0, 60, False)
                        for ts, o, h, lo, c in rows[["ts", *_PRICES]].itertuples(index=False)]
    return sorted(out, key=lambda b: (b.start, b.symbol))


def archived(data: bytes, symbol: str, day: date) -> Optional[list[Bar]]:
    """Nến một phiên của một hợp đồng, từ nội dung một file của kho SSI (`scripts/import_ssi_intraday.py`). File hỏng, rỗng, hay có nến của phiên
    khác, hợp đồng khác ⇒ None."""
    try:
        df = pd.read_parquet(io.BytesIO(data), columns=["symbol", "start", "interval_s", *_PRICES])
        good = len(df) and (df["symbol"] == symbol).all() and (df["interval_s"] == 60).all() and (df["start"].dt.date == day).all() \
            and not df["start"].duplicated().any() and _prices_ok(df)
    except Exception:                                      # pyarrow ném đủ loại
        return None
    return [Bar(symbol, ts.to_pydatetime(), *map(float, px), 0, 60, False)
            for ts, *px in df[["start", *_PRICES]].itertuples(index=False)] if good else None


def _longest_hole(starts: Iterable[datetime], settings: Settings) -> int:
    """Số phút giao dịch liền nhau không có nến nào, dài nhất từ đầu phiên liên tục tới nến cuối. Nghỉ trưa không tính."""
    am, lunch, pm, atc = (int(v[:2]) * 60 + int(v[3:]) for v in (settings.require(f"session.{k}") for k in (
        "continuous_am_start", "lunch_start", "continuous_pm_start", "atc_start")))
    marks = sorted({0, *(min(m, lunch) - am + max(0, m - pm) for t in starts if am <= (m := t.hour * 60 + t.minute) < atc)})
    return max(b - a for a, b in zip(marks, marks[1:]))


def cut_short(starts: Collection[datetime], settings: Settings) -> str:
    """Vì sao nến của một phiên không đủ để chơi hết phiên đó; "" = đủ."""
    close, atc = settings.require("risk.flatten_time"), settings.require("session.atc_start")
    if not any(close <= f"{t:%H:%M}" < atc for t in starts):
        return f"đứt nến trước giờ đóng vị thế {close}"
    return "có lỗ từ một tiếng trở lên" if _longest_hole(starts, settings) >= MAX_HOLE else ""


def survey(bars: Iterable[Bar], first: date, last: date, cal: TradingCalendar, settings: Settings) -> dict:
    """Đếm trên nhãn giờ: phiên có nến của hợp đồng bot giao dịch, phiên thiếu, quãng thiếu dài nhất, số lần đổi hợp đồng, số lần đo
    được chênh giá. `bad` = các chỗ tải dở: một chuỗi có nến mà không đo được chênh giá, phiên thủng giữa chừng hoặc đứt trước giờ
    đóng vị thế. Kho tải đủ thì `bad` rỗng (đo 23/12/2026 trên nhãn giờ của kho thật); quãng mà nguồn không có nến của cả hai chuỗi
    thì không phải tải dở."""
    roll_days = settings.require("contract.roll_days_before_expiry")
    have: dict[tuple[date, str], set] = {}
    for b in bars:
        have.setdefault((b.start.date(), b.symbol), set()).add(b.start)
    n: dict = {"sessions": 0, "missing": 0, "longest": 0, "rolls": 0, "measured": 0, "bad": []}
    run = 0

    def bad(d: date, symbol: str, why: str) -> None:
        n["bad"].append(f"{SERIES[symbol != contracts.front_month(d, cal)]}/{d:%Y-%m} (ngày {d.day}: {why})")
    for d in filter(cal.is_trading_day, _calendar_days(first, last)):
        now, after = (contracts.trading_contract(x, cal, roll_days) for x in (d, cal.next_trading_day(d)))
        here, there = have.get((d, now), set()), have.get((d, after), set())
        run = 0 if here else run + 1
        n["sessions" if here else "missing"] += 1
        n["longest"] = max(n["longest"], run)
        if here and (why := cut_short(here, settings)):
            bad(d, now, why)
        if after != now and d < last:                               # sau `last` không chơi nữa thì chênh giá cũng không ai cần
            n["rolls"] += 1
            n["measured"] += bool(here & there)                     # cần ít nhất một phút chung, như core.continuous
            if (here or there) and not here & there:
                bad(d, after if here else now, "không đo được chênh giá lúc đổi hợp đồng")
    return n


def must_be_whole(found: Mapping, store: Path) -> None:
    """`found` = kết quả `survey` của kho `store`. Tải dở ⇒ `BarsError` nêu tên file và cách sửa."""
    if bad := found["bad"]:
        raise BarsError(f"kho nến tải dở: {'; '.join(bad[:5])}{' …' if len(bad) > 5 else ''}. {reload(store)}")


# ------------------------------------------------------------------ ADR10 ----

def day_ranges(bars: Iterable[Bar], cal: TradingCalendar) -> dict[date, float]:
    """{ngày: đỉnh − đáy} của hợp đồng tháng gần nhất."""
    hi: dict[date, float] = {}
    lo: dict[date, float] = {}
    front: dict[date, str] = {}
    for b in bars:
        d = b.start.date()
        if b.symbol == (front.get(d) or front.setdefault(d, contracts.front_month(d, cal))):
            hi[d], lo[d] = max(hi.get(d, b.high), b.high), min(lo.get(d, b.low), b.low)
    return {d: hi[d] - lo[d] for d in sorted(hi)}


def adr_table(ranges: Mapping[date, float], cal: TradingCalendar, n: int = 10, slack: int = 3) -> dict[date, Optional[float]]:
    """{ngày: TB biên độ `n` phiên liền trước}. Phiên cũ nhất cách quá `n + slack` phiên theo lịch (lỗ dữ liệu) ⇒ None."""
    days, out = sorted(ranges), {}
    for i, d in enumerate(days):
        before = days[i - n:i] if i >= n else []
        fresh = bool(before) and cal.trading_days_between(before[0], d) <= n + slack
        mean = sum(ranges[x] for x in before) / n if fresh else 0.0
        out[d] = mean if mean > 0 else None
    return out


# ------------------------------------------------------------------ bản kê ----

def manifest(store: Path, last_day: date) -> dict:
    """Hash nội dung (phút + giá, không phải byte parquet) từng tháng tới hết `last_day`. Chỉ số đếm và hash, không có giá."""
    months: dict[str, dict] = {}
    for series in SERIES:
        for name, f in _months(store, series).items():
            if name > f"{last_day:%Y-%m}":
                continue
            df = _read_month(f)
            if len(df):
                df = df[df["ts"].dt.date <= last_day]
            if not len(df):
                continue
            minute = df["ts"].to_numpy(dtype="datetime64[m]").astype("<i8")
            price = np.rint(df[_PRICES].to_numpy(dtype=float) * 1000).astype("<i8")
            months[f"{series}/{name}"] = {"bars": len(df), "days": int(df["ts"].dt.date.nunique()),
                                          "sha256": hashlib.sha256(np.column_stack([minute, price]).tobytes()).hexdigest()}
    total = hashlib.sha256(json.dumps(months, sort_keys=True).encode()).hexdigest()
    return {"last_day": last_day.isoformat(), "months": months, "sha256": total}


def too_short(want: Mapping, rules: Rules, cal: TradingCalendar) -> list[str]:
    """Kho ít phiên hơn kho mà luật đã đếm: tải hụt, hoặc bỏ vài tháng xấu rồi lập lại bản kê (hai bên vẫn khớp nhau). Quãng trước cửa
    sổ đầu (cho lịch sử và ADR10) phải đủ mọi phiên theo lịch, như kho thật."""
    lead = sum(map(cal.is_trading_day, _calendar_days(rules.first_day, rules.windows[0] - timedelta(days=1))))
    out = []
    for first, n in {rules.first_day: lead + rules.sessions[0], **dict(zip(rules.windows, rules.sessions))}.items():
        have = sum(m["days"] for name, m in want["months"].items() if name >= f"{SERIES[0]}/{first:%Y-%m}" and name.startswith(SERIES[0]))
        if have < n:
            out.append(f"kho chỉ có {have} phiên từ {first:%m/%Y}, phải có {n} phiên")
    return out


def thin(want: Mapping, first: date, cal: TradingCalendar) -> str:
    """Các tháng mà bản kê có ít phiên VN30F1M hơn lịch: "2023-04 (20), 2023-05 (19)"; nhiều quá thì cắt bớt."""
    due = Counter(f"{d:%Y-%m}" for d in _calendar_days(first, date.fromisoformat(want["last_day"])) if cal.is_trading_day(d))
    due.subtract({name[-7:]: m["days"] for name, m in want["months"].items() if name.startswith(SERIES[0])})
    short = [f"{month} ({n})" for month, n in sorted(due.items()) if n > 0]
    return ", ".join(short[:15]) + (" …" if len(short) > 15 else "")


def absent(store: Path, want: Mapping) -> list[str]:
    """Các tháng có trong bản kê mà kho không có file. Chỉ nhìn tên, không mở file nào."""
    return [name for name in want["months"] if not (Path(store) / f"{name}.parquet").is_file()]


def different_months(a: Mapping, b: Mapping) -> str:
    diff = sorted(k for k in {*a["months"], *b["months"]} if a["months"].get(k) != b["months"].get(k))
    return f"{len(diff)} tháng: {', '.join(diff[:8])}{' …' if len(diff) > 8 else ''}"


def check_manifest(store: Path, want: Mapping) -> None:
    """Nến trên đĩa đúng bản kê đã đăng ký, không thì `BarsError` nêu tên các tháng lệch."""
    got = manifest(store, date.fromisoformat(want["last_day"]))
    if got["sha256"] == want["sha256"]:
        return
    extra = ", ".join(sorted(set(got["months"]) - set(want["months"])))     # lúc lập bản kê nguồn trả rỗng, sau này mới có nến
    raise BarsError(f"Nến khác bản kê ở {different_months(got, want)}. {RELOAD}; vẫn khác thì chép kho từ máy đã lập bản kê"
                    + (f". Riêng {extra} thì bản kê không có: chỉ xoá file, đừng tải lại" if extra else ""))


def stamp(store: Path, want: Mapping) -> str:
    """Dấu của một kho đã đối chiếu xong với bản kê `want`: tên, cỡ, giờ ghi từng file, không mở file nào. `bars check` ghi lại dấu,
    `run` so dấu TRƯỚC khi khoá: kho sai mà khoá rồi mới biết thì lượt thi bị treo."""
    files = [(series, name, f.stat().st_size, f.stat().st_mtime_ns) for series in SERIES for name, f in _months(store, series).items()
             if name <= want["last_day"][:7]]
    return hashlib.sha256(repr((want["sha256"], files)).encode()).hexdigest()
