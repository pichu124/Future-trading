"""Tải + nhập tick bid/ask Dukascopy (XAUUSD…) thành nến 1 phút có spread — CHỈ NGHIÊN CỨU.

    python scripts/import_dukascopy_ticks.py --symbol XAUUSD --from 2016-01-01 --to 2026-11-30
    python scripts/import_dukascopy_ticks.py --symbol XAUUSD --from 2016-01-01 --to 2026-11-30 --no-download

- Mỗi giờ một file `…/datafeed/<SYM>/<YYYY>/<tháng 0–11>/<DD>/<HH>h_ticks.bi5` (LZMA; bản ghi 20 byte big-endian:
  ms từ đầu giờ, ask, bid (số nguyên ÷ hệ số), ask_vol, bid_vol float). Lưu nguyên file vào `<raw>`; giờ trống cũng
  lưu (0 byte) để chạy lại không hỏi lại. Thứ Bảy (UTC) bỏ qua — vàng không giao dịch.
- Hệ số chia: XAUUSD 1000 ✅ (kiểm 01/12/2026), XAGUSD 1000 ❓ — vẫn kiểm khoảng giá hợp lý, sai ⇒ dừng.
  Mã khác phải truyền `--divisor`.
- Nhập: `<out>/ohlc1m/<SYM>/<YYYY-MM-DD>.parquet` theo NGÀY UTC; OHLC theo giá GIỮA (bid+ask)/2, thêm `bid_close`,
  `ask_close`, `spread_mean`, `spread_max`, `n_ticks`. Volume Dukascopy là thanh khoản nhà cung cấp, không phải khối lượng
  khớp ⇒ `volume=0`, `volume_reliable=False`. Báo giá ngược (ask < bid) ⇒ bỏ và đếm.
- Nguồn CFD/ECN, không phải sổ lệnh CME. Mạng cloud của Claude chặn host này ⇒ chạy trên máy người dùng.
"""
from __future__ import annotations

import argparse
import lzma
import struct
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BASE = "https://datafeed.dukascopy.com/datafeed"
RECORD = struct.Struct(">IIIff")
DIVISORS = {"XAUUSD": 1000, "XAGUSD": 1000}               # XAUUSD ✅ 01/12/2026; XAGUSD ❓; vẫn kiểm khoảng giá
SANE = {"XAUUSD": (200.0, 20000.0), "XAGUSD": (2.0, 500.0)}
COLUMNS = ["symbol", "start", "open", "high", "low", "close", "volume", "interval_s", "volume_reliable", "source",
           "bid_close", "ask_close", "spread_mean", "spread_max", "n_ticks"]


class ImportError_(ValueError):
    """Dữ liệu thô không dùng được — dừng, không ghi gì sai."""


# ---------------------------------------------------------------------- decode ----

def decode_bi5(blob: bytes, hour_start: datetime, symbol: str, divisor: Optional[float] = None) -> list[tuple]:
    """⇒ [(ts UTC, bid, ask, bid_vol, ask_vol)]. Giờ trống (0 byte) ⇒ []."""
    if not blob:
        return []
    if divisor is None:
        if symbol not in DIVISORS:
            raise ImportError_(f"{symbol}: chưa biết hệ số chia giá — truyền --divisor")
        divisor = DIVISORS[symbol]
    try:
        raw = lzma.decompress(blob)
    except lzma.LZMAError as e:
        raise ImportError_(f"{symbol} {hour_start:%Y-%m-%d %H}h: giải nén lỗi ({e})") from e
    if len(raw) % RECORD.size:
        raise ImportError_(f"{symbol} {hour_start:%Y-%m-%d %H}h: {len(raw)} byte không chia hết {RECORD.size}")
    lo, hi = SANE.get(symbol, (0.0, float("inf")))
    out = []
    for ms, ask_i, bid_i, ask_v, bid_v in RECORD.iter_unpack(raw):
        bid, ask = bid_i / divisor, ask_i / divisor
        if not (lo <= bid <= hi and lo <= ask <= hi):
            raise ImportError_(f"{symbol} {hour_start:%Y-%m-%d %H}h: giá {bid}/{ask} ngoài [{lo}, {hi}] — "
                               "sai hệ số chia?")
        out.append((hour_start + timedelta(milliseconds=ms), bid, ask, float(bid_v), float(ask_v)))
    return out


# ------------------------------------------------------------------------ bars ----

def ticks_to_bars(ticks: Sequence[tuple], symbol: str, stats: Optional[dict] = None) -> list[dict]:
    """Tick ⇒ nến 1 phút theo giá giữa; chỉ phút có tick. Báo giá ngược bị bỏ."""
    bars: list[dict] = []
    cur = None
    crossed = 0
    for ts, bid, ask, _bv, _av in ticks:
        if ask < bid:
            crossed += 1
            continue
        start = ts.replace(second=0, microsecond=0)
        mid, spread = (bid + ask) / 2, ask - bid
        if cur is None or cur["start"] != start:
            if cur is not None:
                bars.append(cur)
            cur = {"symbol": symbol, "start": start, "open": mid, "high": mid, "low": mid, "close": mid,
                   "_spread_sum": 0.0, "spread_max": spread, "n_ticks": 0}
        cur["high"], cur["low"], cur["close"] = max(cur["high"], mid), min(cur["low"], mid), mid
        cur["_spread_sum"] += spread
        cur["spread_max"] = max(cur["spread_max"], spread)
        cur["n_ticks"] += 1
        cur["bid_close"], cur["ask_close"] = bid, ask
    if cur is not None:
        bars.append(cur)
    for b in bars:
        b["spread_mean"] = b.pop("_spread_sum") / b["n_ticks"]
    if stats is not None:
        stats["crossed"] = stats.get("crossed", 0) + crossed
    return bars


# -------------------------------------------------------------------- download ----

def hour_url(symbol: str, hour: datetime) -> str:
    return f"{BASE}/{symbol}/{hour.year:04d}/{hour.month - 1:02d}/{hour.day:02d}/{hour.hour:02d}h_ticks.bi5"


def _hour_path(raw: Path, symbol: str, hour: datetime) -> Path:
    return raw / symbol / f"{hour.year:04d}" / f"{hour.month:02d}" / f"{hour.day:02d}" / f"{hour.hour:02d}h_ticks.bi5"


USER_AGENT = "Mozilla/5.0 (compatible; research-downloader)"   # chung chung, không thông tin cá nhân


def http_fetch(url: str, timeout: float = 60.0, retries: int = 5) -> bytes:
    """GET có thử lại (nghỉ 2, 4, 8, 16… s). 404 ⇒ b"" (giờ không có dữ liệu). Hết lượt ⇒ OSError."""
    import requests
    last = None
    for k in range(retries):
        try:
            r = requests.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
            if r.status_code == 404:
                return b""
            r.raise_for_status()
            return r.content
        except requests.RequestException as e:
            last = e
            if k < retries - 1:
                time.sleep(2 ** (k + 1))
    raise OSError(f"{url}: {last}")


def download_day(symbol: str, d: date, raw_dir: Path | str, fetch: Callable[[str], bytes] = http_fetch,
                 sleep_s: float = 0.2) -> dict:
    """Tải 24 giờ của ngày d. Giờ tải lỗi (máy chủ không trả lời) ⇒ bỏ qua, KHÔNG ghi file (chạy lại sẽ tải bù),
    liệt kê ở `failed`."""
    from utils.atomic_io import write_bytes_atomic
    if d.weekday() == 5:
        return {"downloaded": 0, "cached": 0, "skipped": "saturday"}
    raw = Path(raw_dir)
    rep: dict = {"downloaded": 0, "cached": 0, "failed": []}
    for h in range(24):
        hour = datetime(d.year, d.month, d.day, h, tzinfo=timezone.utc)
        dest = _hour_path(raw, symbol, hour)
        if dest.exists():
            rep["cached"] += 1
            continue
        url = hour_url(symbol, hour)
        try:
            blob = fetch(url)
        except OSError:
            rep["failed"].append(url)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        write_bytes_atomic(blob, dest)
        rep["downloaded"] += 1
        if sleep_s:
            time.sleep(sleep_s)
    return rep


# ---------------------------------------------------------------------- import ----

def import_day(raw_dir: Path | str, out: Path | str, symbol: str, d: date, divisor: Optional[float] = None) -> dict:
    import pandas as pd

    from utils.atomic_io import write_dataframe_atomic
    raw = Path(raw_dir)
    ticks, missing = [], 0
    for h in range(24):
        hour = datetime(d.year, d.month, d.day, h, tzinfo=timezone.utc)
        p = _hour_path(raw, symbol, hour)
        if not p.exists():
            missing += 1
            continue
        ticks += decode_bi5(p.read_bytes(), hour, symbol, divisor)
    stats: dict = {}
    bars = ticks_to_bars(ticks, symbol, stats)
    if bars:
        df = pd.DataFrame([{**b, "volume": 0, "interval_s": 60, "volume_reliable": False, "source": "dukascopy"}
                           for b in bars], columns=COLUMNS)
        write_dataframe_atomic(df, Path(out) / "ohlc1m" / symbol / f"{d.isoformat()}.parquet")
    return {"bars": len(bars), "ticks": len(ticks), "crossed": stats.get("crossed", 0), "missing_hours": missing}


# ------------------------------------------------------------------------- CLI ----

def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--symbol", default="XAUUSD")
    ap.add_argument("--from", dest="start", required=True, type=date.fromisoformat)
    ap.add_argument("--to", dest="end", required=True, type=date.fromisoformat)
    ap.add_argument("--raw", default=None, help="mặc định data/ext/dukascopy/raw")
    ap.add_argument("--out", default=None, help="mặc định data/ext/dukascopy")
    ap.add_argument("--divisor", type=float, default=None)
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--sleep", type=float, default=0.2, help="nghỉ giữa các request (giây)")
    a = ap.parse_args(argv)
    root = Path(__file__).resolve().parent.parent
    out = Path(a.out) if a.out else root / "data" / "ext" / "dukascopy"
    raw = Path(a.raw) if a.raw else out / "raw"
    totals = {"days": 0, "bars": 0, "ticks": 0, "crossed": 0, "missing_hours": 0, "downloaded": 0}
    failed: list[str] = []
    dead_days = 0
    d = a.start
    try:
        while d <= a.end:
            if not a.no_download:
                rep = download_day(a.symbol, d, raw, fetch=http_fetch, sleep_s=a.sleep)
                totals["downloaded"] += rep.get("downloaded", 0)
                failed += rep.get("failed", [])
                tried = rep.get("downloaded", 0) + len(rep.get("failed", []))
                dead_days = dead_days + 1 if tried and len(rep.get("failed", [])) == tried else 0
                if dead_days >= 2:
                    print(f"❌ máy chủ Dukascopy không trả lời 2 ngày liền (tới {d}) — dừng; thử lại sau, cùng lệnh "
                          "(file đã tải được dùng lại)")
                    return 1
            if d.weekday() != 5:
                rep = import_day(raw, out, a.symbol, d, a.divisor)
                for k in ("bars", "ticks", "crossed", "missing_hours"):
                    totals[k] += rep[k]
                totals["days"] += rep["bars"] > 0
            if d.day == 1:
                print(f"… {d:%Y-%m}: {totals['bars']} nến tới nay", flush=True)
            d += timedelta(days=1)
    except ImportError_ as e:
        print(f"❌ {e}")
        return 1
    except KeyboardInterrupt:
        print(f"⏸ dừng ở {d} — chạy lại cùng lệnh để tiếp (file đã tải được dùng lại)")
        return 130
    print(f"xong: {totals['bars']} nến / {totals['days']} ngày có dữ liệu, {totals['ticks']} tick, "
          f"báo giá ngược bỏ {totals['crossed']}, giờ thiếu file {totals['missing_hours']}, "
          f"tải mới {totals['downloaded']} giờ → {out / 'ohlc1m' / a.symbol}")
    if failed:
        print(f"⚠️ {len(failed)} giờ tải lỗi (máy chủ không trả lời) — chạy lại cùng lệnh để tải bù. Ví dụ: "
              + ", ".join(failed[:3]))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
