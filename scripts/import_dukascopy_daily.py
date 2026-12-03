"""Tải + nhập nến NGÀY BID/ASK của Dukascopy cho #13 (theo xu hướng đa thị trường) — CHỈ NGHIÊN CỨU / PAPER.

    python scripts/import_dukascopy_daily.py                       # cả rổ 10 thị trường, 2003 → năm nay
    python scripts/import_dukascopy_daily.py --symbols XAUUSD --from-year 2010

- Mỗi năm một file mỗi phía: `…/datafeed/<SYM>/<YYYY>/{BID,ASK}_candles_day_1.bi5` (LZMA; bản ghi 24 byte big-endian:
  giây từ 00:00 UTC ngày 01/01, open, close, low, high (số nguyên ÷ hệ số), volume float). Kiểm 03/12/2026: file có MỌI
  ngày lịch (cuối tuần là nến phẳng volume 0) ⇒ bỏ thứ Bảy, Chủ nhật và ngày cả hai phía volume 0 (đăng ký #13).
- Máy chủ hay trả trang HTML "503" ⇒ coi là lỗi, thử lại có nghỉ; hết lượt thì KHÔNG ghi gì cho năm đó và báo.
- Raw lưu `<out>/raw_day/<SYM>/<YYYY>_<SIDE>.bi5` (năm hiện tại luôn tải lại vì còn đang chạy).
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
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Optional, Sequence

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BASE = "https://datafeed.dukascopy.com/datafeed"
USER_AGENT = "Mozilla/5.0 (compatible; research-downloader)"   # chung chung, không thông tin cá nhân
RECORD = struct.Struct(">IIIIIf")
SIDES = ("BID", "ASK")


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


def http_fetch(url: str, timeout: float = 60.0) -> bytes:
    """GET một lần. 404 ⇒ b"" (năm chưa có dữ liệu). Lỗi mạng ⇒ OSError."""
    import requests
    try:
        r = requests.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
    except requests.RequestException as e:
        raise OSError(f"{url}: {e}") from e
    if r.status_code == 404:
        return b""
    if r.status_code != 200:
        raise OSError(f"{url}: HTTP {r.status_code}")
    return r.content


# ---------------------------------------------------------------------- decode ----

OHLC_TOL = 0.005      # open/close lệch ra ngoài [low, high] ≤ 0,5 % giá ⇒ nới high/low và đếm; lớn hơn ⇒ bỏ ngày, đếm


def decode_year(blob: bytes, year: int, symbol: str, stats: Optional[dict] = None) -> list[tuple]:
    """⇒ [(date, open, high, low, close, volume)]. File rỗng ⇒ []. Trang lỗi / sai hệ số ⇒ DataError.

    Dữ liệu thật có nến lệch nhỏ (kiểm 03/12/2026: AUDUSD 2003 có close thấp hơn low 1 pip) ⇒ nới high/low cho bao
    open/close, đếm vào `stats["ohlc_widened"]`. Lệch lớn (AUDUSD 2003: open cao hơn high 1,4 %) ⇒ không biết giá nào
    đúng ⇒ BỎ ngày đó (P&L dồn sang phiên sau theo đóng→đóng), đếm vào `stats["ohlc_dropped"]` và in ra."""
    if not blob:
        return []
    inst = UNIVERSE[symbol]
    try:
        raw = lzma.decompress(blob)
    except lzma.LZMAError as e:
        raise DataError(f"{symbol} {year}: không giải nén được ({e}) — máy chủ trả trang lỗi?") from e
    if len(raw) % RECORD.size:
        raise DataError(f"{symbol} {year}: {len(raw)} byte không chia hết {RECORD.size}")
    lo_ok, hi_ok = inst.sane
    d0 = date(year, 1, 1)
    out = []
    for sec, o_i, c_i, l_i, h_i, v in RECORD.iter_unpack(raw):
        if sec % 86400:
            raise DataError(f"{symbol} {year}: mốc {sec}s không tròn ngày — định dạng khác giả định")
        o, c, low, high = o_i / inst.divisor, c_i / inst.divisor, l_i / inst.divisor, h_i / inst.divisor
        if v > 0 and not (lo_ok <= low and high <= hi_ok):
            raise DataError(f"{symbol} {year}: giá {low}–{high} ngoài [{lo_ok}, {hi_ok}] — sai hệ số chia?")
        if not (low <= min(o, c) and max(o, c) <= high):
            gap = max(low - min(o, c), max(o, c) - high)
            if low > high or gap > OHLC_TOL * max(abs(c), 1e-12):
                if stats is not None:                                   # nến hỏng nặng ⇒ BỎ ngày đó, đếm, báo
                    stats["ohlc_dropped"] = stats.get("ohlc_dropped", 0) + 1
                    stats.setdefault("dropped_days", []).append(d0 + timedelta(days=sec // 86400))
                continue
            low, high = min(low, o, c), max(high, o, c)
            if stats is not None:
                stats["ohlc_widened"] = stats.get("ohlc_widened", 0) + 1
        out.append((d0 + timedelta(days=sec // 86400), o, high, low, c, float(v)))
    return out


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

def fetch_year(symbol: str, year: int, side: str, raw: Path, fetch: Callable[[str], bytes],
               sleep: Callable[[float], None], tries: int = 5, refresh: bool = False,
               stats: Optional[dict] = None) -> list[tuple]:
    from utils.atomic_io import write_bytes_atomic
    path = raw / symbol / f"{year:04d}_{side}.bi5"
    if path.exists() and not refresh:
        return decode_year(path.read_bytes(), year, symbol, stats)
    last: Exception | None = None
    for k in range(tries):
        try:
            b = fetch(year_url(UNIVERSE[symbol].code, year, side))
            rows = decode_year(b, year, symbol, stats)
            write_bytes_atomic(b, path)
            return rows
        except (OSError, DataError) as e:
            last = e
            if isinstance(e, DataError) and "giải nén" not in str(e):
                raise                                          # dữ liệu sai thật (không phải máy chủ bận) ⇒ dừng
            sleep(3 * (k + 1))
    raise OSError(f"{symbol} {year} {side}: hết {tries} lượt — {last}")


def main(argv: Optional[Sequence[str]] = None, fetch: Callable[[str], bytes] = http_fetch,
         sleep: Callable[[float], None] = time.sleep) -> int:
    from utils.atomic_io import write_dataframe_atomic
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--symbols", nargs="*", default=list(UNIVERSE))
    ap.add_argument("--from-year", type=int, default=None)
    ap.add_argument("--to-year", type=int, default=date.today().year)
    ap.add_argument("--out", default=None, help="mặc định data/ext/dukascopy")
    a = ap.parse_args(argv)
    out = Path(a.out) if a.out else Path(__file__).resolve().parent.parent / "data" / "ext" / "dukascopy"
    raw = out / "raw_day"
    status = 0
    for sym in a.symbols:
        if sym not in UNIVERSE:
            print(f"❌ {sym}: ngoài rổ đăng ký #13")
            return 2
        frames, stats, failed = [], {}, []
        for y in range(a.from_year or UNIVERSE[sym].first_year, a.to_year + 1):
            try:
                sides = [fetch_year(sym, y, s, raw, fetch, sleep, refresh=(y == date.today().year), stats=stats)
                         for s in SIDES]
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
