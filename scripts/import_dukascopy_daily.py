"""Tải + nhập nến NGÀY BID/ASK của Dukascopy cho #13 (theo xu hướng đa thị trường) — CHỈ NGHIÊN CỨU / PAPER.

    python scripts/import_dukascopy_daily.py                       # cả rổ 10 thị trường, 2003 → năm nay
    python scripts/import_dukascopy_daily.py --symbols XAUUSD --from-year 2010

- Mỗi năm một file mỗi phía: `…/datafeed/<SYM>/<YYYY>/{BID,ASK}_candles_day_1.bi5` (LZMA; bản ghi 24 byte big-endian:
  giây từ 00:00 UTC ngày 01/01, open, close, low, high (số nguyên ÷ hệ số), volume float). Kiểm 03/12/2026: file có MỌI
  ngày lịch (cuối tuần là nến phẳng volume 0) ⇒ bỏ thứ Bảy, Chủ nhật và ngày cả hai phía volume 0 (đăng ký #13).
- Máy chủ hay trả trang HTML "503" ⇒ coi là lỗi, thử lại có nghỉ; hết lượt thì KHÔNG ghi gì cho năm đó và báo.
- Tải TỪ TỐN (04/12/2026: tải dồn dập ⇒ máy chủ timeout lúc kết nối / reset): nghỉ `--pause` giây (mặc định 1,5) trước
  mỗi request mạng (file đã cache không tính), giữ một kết nối (keep-alive), thử lại nghỉ 5/15/30/60 giây.
  Năm tải xong đã nằm trong cache ⇒ chạy lại cùng lệnh chỉ tải phần còn thiếu.
- Năm hiện tại chưa có file năm (404) ⇒ ghép từ nến GIỜ theo tháng (`<YYYY>/<MM từ 0>/…_candles_hour_1.bi5`) và nến PHÚT
  từng ngày cho tháng chưa có file giờ (`<YYYY>/<MM từ 0>/<DD>/…_candles_min_1.bi5`); chỉ lấy ngày UTC đã đóng.
- Raw lưu `<out>/raw_day/<SYM>/…` (file năm của năm nay và năm trước luôn tải lại; file rỗng gần đây không lưu).
- Kết quả: `<out>/daily/<SYM>.parquet` — date, open/high/low/close (giá giữa), bid_open, ask_open, bid_close, ask_close,
  spread_open, spread_close, lp_volume. Kèm báo cáo ngày nhảy giá > 8 σ (CFD dầu có thể nhảy ở ngày roll) — chỉ báo,
  không tự sửa (đăng ký #13).
"""
from __future__ import annotations

import argparse
import lzma
import struct
import sys
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional, Sequence

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BASE = "https://datafeed.dukascopy.com/datafeed"
USER_AGENT = "Mozilla/5.0 (compatible; research-downloader)"   # chung chung, không thông tin cá nhân
RECORD = struct.Struct(">IIIIIf")
SIDES = ("BID", "ASK")
PAUSE_S = 1.5                     # nghỉ trước mỗi request mạng
BACKOFF_S = (5, 15, 30, 60)       # nghỉ giữa các lượt thử lại (5 lượt)
CONNECT_TIMEOUT_S = 10.0          # bị chặn thì SYN không ai trả lời — bỏ sớm rồi nghỉ, đừng treo 60 giây
READ_TIMEOUT_S = 60.0
_SESSION = None


class DataError(ValueError):
    """Dữ liệu thô không dùng được — dừng, không ghi gì sai."""


@dataclass(frozen=True)
class Instrument:
    code: str
    divisor: float
    sane: tuple[float, float]          # khoảng giá hợp lý (bắt sai hệ số chia)
    first_year: int                    # năm sớm nhất thử tải


UNIVERSE = {
    "XAUUSD": Instrument("XAUUSD", 1000, (200.0, 20000.0), 2003),
    "BRENTCMDUSD": Instrument("BRENTCMDUSD", 1000, (5.0, 400.0), 2003),
    "LIGHTCMDUSD": Instrument("LIGHTCMDUSD", 1000, (1.0, 400.0), 2003),   # CFD Dukascopy 2020 thấp nhất ~6,5 (kiểm 03/12)
    "EURUSD": Instrument("EURUSD", 100000, (0.5, 2.5), 2003),
    "GBPUSD": Instrument("GBPUSD", 100000, (0.8, 3.0), 2003),
    "USDJPY": Instrument("USDJPY", 1000, (50.0, 250.0), 2003),
    "AUDUSD": Instrument("AUDUSD", 100000, (0.3, 1.5), 2003),
    "USDCAD": Instrument("USDCAD", 100000, (0.8, 2.0), 2003),
    "USDCHF": Instrument("USDCHF", 100000, (0.5, 2.0), 2003),
    "NZDUSD": Instrument("NZDUSD", 100000, (0.3, 1.2), 2003),
}


def year_url(code: str, year: int, side: str) -> str:
    return f"{BASE}/{code}/{year:04d}/{side}_candles_day_1.bi5"


def month_url(code: str, year: int, month0: int, side: str) -> str:
    """Nến GIỜ một tháng; tháng đánh số từ 0 (00 = tháng 1)."""
    return f"{BASE}/{code}/{year:04d}/{month0:02d}/{side}_candles_hour_1.bi5"


def day_url(code: str, year: int, month0: int, day: int, side: str) -> str:
    """Nến PHÚT một ngày; tháng từ 0, ngày từ 1."""
    return f"{BASE}/{code}/{year:04d}/{month0:02d}/{day:02d}/{side}_candles_min_1.bi5"


def http_fetch(url: str) -> bytes:
    """GET một lần qua một Session dùng chung (keep-alive). 404 ⇒ b"" (năm chưa có dữ liệu). Lỗi mạng ⇒ OSError."""
    global _SESSION
    import requests
    if _SESSION is None:
        _SESSION = requests.Session()
        _SESSION.headers["User-Agent"] = USER_AGENT
    try:
        r = _SESSION.get(url, timeout=(CONNECT_TIMEOUT_S, READ_TIMEOUT_S))
    except requests.RequestException as e:
        raise OSError(f"{url}: {e}") from e
    if r.status_code == 404:
        return b""
    if r.status_code != 200:
        raise OSError(f"{url}: HTTP {r.status_code}")
    return r.content


# ---------------------------------------------------------------------- decode ----

OHLC_TOL = 0.005      # open/close lệch ra ngoài [low, high] ≤ 0,5 % giá ⇒ nới high/low và đếm; lớn hơn ⇒ bỏ ngày, đếm


def _decode(blob: bytes, base: date, symbol: str, stats: Optional[dict], label: str) -> list[tuple]:
    """Giải nén + kiểm từng bản ghi ⇒ [(giây từ `base`, open, high, low, close, volume)]."""
    if not blob:
        return []
    inst = UNIVERSE[symbol]
    try:
        raw = lzma.decompress(blob)
    except lzma.LZMAError as e:
        raise DataError(f"{symbol} {label}: không giải nén được ({e}) — máy chủ trả trang lỗi?") from e
    if len(raw) % RECORD.size:
        raise DataError(f"{symbol} {label}: {len(raw)} byte không chia hết {RECORD.size}")
    lo_ok, hi_ok = inst.sane
    out = []
    for sec, o_i, c_i, l_i, h_i, v in RECORD.iter_unpack(raw):
        o, c, low, high = o_i / inst.divisor, c_i / inst.divisor, l_i / inst.divisor, h_i / inst.divisor
        if v > 0 and not (lo_ok <= low and high <= hi_ok):
            raise DataError(f"{symbol} {label}: giá {low}–{high} ngoài [{lo_ok}, {hi_ok}] — sai hệ số chia?")
        if not (low <= min(o, c) and max(o, c) <= high):
            gap = max(low - min(o, c), max(o, c) - high)
            if low > high or gap > OHLC_TOL * max(abs(c), 1e-12):
                if stats is not None:                                   # nến hỏng nặng ⇒ BỎ, đếm, báo
                    stats["ohlc_dropped"] = stats.get("ohlc_dropped", 0) + 1
                    stats.setdefault("dropped_days", []).append(base + timedelta(days=sec // 86400))
                continue
            low, high = min(low, o, c), max(high, o, c)
            if stats is not None:
                stats["ohlc_widened"] = stats.get("ohlc_widened", 0) + 1
        out.append((sec, o, high, low, c, float(v)))
    return out


def decode_year(blob: bytes, year: int, symbol: str, stats: Optional[dict] = None) -> list[tuple]:
    """⇒ [(date, open, high, low, close, volume)]. File rỗng ⇒ []. Trang lỗi / sai hệ số ⇒ DataError.

    Dữ liệu thật có nến lệch nhỏ (kiểm 03/12/2026: AUDUSD 2003 có close thấp hơn low 1 pip) ⇒ nới high/low cho bao
    open/close, đếm vào `stats["ohlc_widened"]`. Lệch lớn (AUDUSD 2003: open cao hơn high 1,4 %) ⇒ không biết giá nào
    đúng ⇒ BỎ ngày đó (P&L dồn sang phiên sau theo đóng→đóng), đếm vào `stats["ohlc_dropped"]` và in ra."""
    d0 = date(year, 1, 1)
    out = []
    for sec, o, high, low, c, v in _decode(blob, d0, symbol, stats, str(year)):
        if sec % 86400:
            raise DataError(f"{symbol} {year}: mốc {sec}s không tròn ngày — định dạng khác giả định")
        out.append((d0 + timedelta(days=sec // 86400), o, high, low, c, v))
    return out


def decode_intraday(blob: bytes, start: date, symbol: str, stats: Optional[dict] = None) -> list[tuple]:
    """Nến giờ (giây từ đầu tháng) hoặc phút (giây từ đầu ngày) ⇒ gộp theo NGÀY UTC như file năm:
    open đầu, high max, low min, close cuối, volume cộng. Kiểm 03/12/2026: khớp file năm 2025 (EURUSD 06/2025)."""
    days: dict[date, list] = {}
    for sec, o, high, low, c, v in sorted(_decode(blob, start, symbol, stats, str(start))):
        d = start + timedelta(days=sec // 86400)
        a = days.get(d)
        if a is None:
            days[d] = [o, high, low, c, v]
        else:
            a[1], a[2], a[3], a[4] = max(a[1], high), min(a[2], low), c, a[4] + v
    return [(d, *days[d]) for d in sorted(days)]


def merge_sides(bid: Sequence[tuple], ask: Sequence[tuple], symbol: str,
                stats: Optional[dict] = None) -> pd.DataFrame:
    a_by = {r[0]: r for r in ask}
    b_by = {r[0]: r for r in bid}
    crossed, rows = 0, []
    for d in sorted(set(a_by) & set(b_by)):
        if d.weekday() >= 5:
            continue
        b, a = b_by[d], a_by[d]
        if b[5] == 0 and a[5] == 0:
            continue
        if a[4] < b[4] or a[1] < b[1]:
            crossed += 1
            continue
        rows.append({"symbol": symbol, "date": d, "open": (b[1] + a[1]) / 2, "high": (b[2] + a[2]) / 2,
                     "low": (b[3] + a[3]) / 2, "close": (b[4] + a[4]) / 2, "bid_open": b[1], "ask_open": a[1],
                     "bid_close": b[4], "ask_close": a[4], "spread_open": a[1] - b[1], "spread_close": a[4] - b[4],
                     "lp_volume": b[5] + a[5]})
    if stats is not None:
        stats["crossed"] = stats.get("crossed", 0) + crossed
        stats["one_side"] = stats.get("one_side", 0) + len(set(a_by) ^ set(b_by))
    cols = ["symbol", "date", "open", "high", "low", "close", "bid_open", "ask_open", "bid_close", "ask_close",
            "spread_open", "spread_close", "lp_volume"]
    return pd.DataFrame(rows, columns=cols)


def jump_report(df: pd.DataFrame, k_sigma: float = 8.0) -> list[dict]:
    """Ngày có |lợi suất log| > k × độ lệch chuẩn (ước lượng vững 1,4826 × MAD; MAD = 0 ⇒ độ lệch chuẩn) — chỉ báo."""
    if len(df) < 30:
        return []
    r = np.diff(np.log(df["close"].to_numpy(dtype=float)))
    mad = 1.4826 * np.median(np.abs(r - np.median(r)))
    if mad <= 0:
        mad = float(np.std(r))
    if mad <= 0:
        return []
    idx = np.where(np.abs(r) > k_sigma * mad)[0]
    return [{"date": df["date"].iloc[i + 1], "ret": float(r[i]), "sigmas": float(abs(r[i]) / mad)} for i in idx]


# -------------------------------------------------------------------- download ----

def fetch_cached(url: str, path: Path, decode: Callable[[bytes], list], fetch: Callable[[str], bytes],
                 sleep: Callable[[float], None], tries: int = len(BACKOFF_S) + 1, refresh: bool = False,
                 cache_empty: bool = True) -> list[tuple]:
    """Đọc cache nếu có; không thì tải (thử lại khi lỗi mạng / trang lỗi), giải mã, rồi mới ghi cache.
    `cache_empty=False`: kết quả rỗng (404) không ghi — dữ liệu gần đây có thể chưa được công bố."""
    from utils.atomic_io import write_bytes_atomic
    if path.exists() and not refresh:
        return decode(path.read_bytes())
    last: Exception | None = None
    for k in range(tries):
        try:
            b = fetch(url)
            rows = decode(b)
            if b or cache_empty:
                write_bytes_atomic(b, path)
            return rows
        except (OSError, DataError) as e:
            last = e
            if isinstance(e, DataError) and "giải nén" not in str(e):
                raise                                          # dữ liệu sai thật (không phải máy chủ bận) ⇒ dừng
            if k + 1 < tries:
                sleep(BACKOFF_S[min(k, len(BACKOFF_S) - 1)])
    raise OSError(f"{url}: hết {tries} lượt — {last}")


def fetch_year(symbol: str, year: int, side: str, raw: Path, fetch: Callable[[str], bytes],
               sleep: Callable[[float], None], tries: int = 5, refresh: bool = False,
               stats: Optional[dict] = None) -> list[tuple]:
    return fetch_cached(year_url(UNIVERSE[symbol].code, year, side), raw / symbol / f"{year:04d}_{side}.bi5",
                        lambda b: decode_year(b, year, symbol, stats), fetch, sleep, tries, refresh)


def fetch_recent_year(symbol: str, year: int, side: str, raw: Path, fetch: Callable[[str], bytes],
                      sleep: Callable[[float], None], today: date, stats: Optional[dict] = None) -> list[tuple]:
    """Năm chưa có file năm: tháng đã đóng ⇒ nến giờ; tháng chưa có file giờ ⇒ nến phút từng ngày đã đóng (< today)."""
    code, rows = UNIVERSE[symbol].code, []
    for m0 in range(12):
        first = date(year, m0 + 1, 1)
        if first >= today:
            break
        nxt = date(year + (m0 == 11), 1 if m0 == 11 else m0 + 2, 1)
        got = fetch_cached(month_url(code, year, m0, side), raw / symbol / f"{year:04d}_{m0 + 1:02d}_{side}_hour.bi5",
                           lambda b: decode_intraday(b, first, symbol, stats), fetch, sleep,
                           refresh=False, cache_empty=False) if nxt <= today else []
        if not got:
            d = first
            while d < min(nxt, today):
                got += fetch_cached(day_url(code, year, m0, d.day, side),
                                    raw / symbol / f"{d.isoformat()}_{side}_min.bi5",
                                    lambda b, d=d: decode_intraday(b, d, symbol, stats), fetch, sleep,
                                    cache_empty=False)
                d += timedelta(days=1)
        rows += got
    return rows


def main(argv: Optional[Sequence[str]] = None, fetch: Callable[[str], bytes] = http_fetch,
         sleep: Callable[[float], None] = time.sleep, today: Optional[date] = None) -> int:
    from utils.atomic_io import write_dataframe_atomic
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--symbols", nargs="*", default=list(UNIVERSE))
    ap.add_argument("--from-year", type=int, default=None)
    ap.add_argument("--to-year", type=int, default=None)
    ap.add_argument("--out", default=None, help="mặc định data/ext/dukascopy")
    ap.add_argument("--pause", type=float, default=PAUSE_S, help=f"giây nghỉ trước mỗi request mạng (mặc định {PAUSE_S})")
    a = ap.parse_args(argv)
    def paced(url: str) -> bytes:                                      # chỉ request mạng thật bị nghỉ; cache thì không
        if a.pause > 0:
            sleep(a.pause)
        return fetch(url)
    today = today or datetime.now(timezone.utc).date()                 # ngày UTC: hôm nay chưa đóng ⇒ không lấy
    out = Path(a.out) if a.out else Path(__file__).resolve().parent.parent / "data" / "ext" / "dukascopy"
    raw = out / "raw_day"
    status = 0
    for sym in a.symbols:
        if sym not in UNIVERSE:
            print(f"❌ {sym}: ngoài rổ đăng ký #13")
            return 2
        frames, stats, failed = [], {}, []
        for y in range(a.from_year or UNIVERSE[sym].first_year, (a.to_year or today.year) + 1):
            try:
                sides = []
                for side in SIDES:
                    cached = raw / sym / f"{y:04d}_{side}.bi5"
                    fresh = y >= today.year - 1 and (not cached.exists() or cached.stat().st_size == 0)
                    rows = fetch_year(sym, y, side, raw, paced, sleep, refresh=fresh, stats=stats)
                    if not rows and y >= today.year - 1:               # năm hiện tại (hoặc vừa qua, chưa công bố)
                        rows = fetch_recent_year(sym, y, side, raw, paced, sleep, today, stats)
                    sides.append(rows)
            except OSError as e:
                failed.append(str(e))
                continue
            except DataError as e:
                print(f"❌ {e}")
                return 1
            frames.append(merge_sides(sides[0], sides[1], sym, stats))
        if failed:
            print(f"⚠️ {sym}: {len(failed)} năm tải lỗi — KHÔNG ghi file; chạy lại cùng lệnh. Ví dụ: {failed[0]}")
            status = 1
            continue
        df = pd.concat([f for f in frames if not f.empty], ignore_index=True) if frames else pd.DataFrame()
        if df.empty:
            print(f"⚠️ {sym}: không có dữ liệu")
            status = 1
            continue
        write_dataframe_atomic(df, out / "daily" / f"{sym}.parquet")
        jumps = jump_report(df)
        print(f"{sym}: {len(df)} phiên {df['date'].min()} → {df['date'].max()}; spread đóng trung vị "
              f"{df['spread_close'].median():.5g}; ask<bid {stats.get('crossed', 0)}; nến nới OHLC {stats.get('ohlc_widened', 0)}, bỏ {stats.get('ohlc_dropped', 0)}"
              f"{'' if not stats.get('dropped_days') else ' (' + ', '.join(map(str, stats['dropped_days'][:6])) + ')'}; ngày > 8σ: {len(jumps)}"
              + ("" if not jumps else " — " + ", ".join(f"{j['date']} ({j['ret']:+.1%})" for j in jumps[:6])))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
