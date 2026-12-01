"""Tải + nhập nến 1 phút BID/ASK theo NGÀY của Dukascopy (XAUUSD…) — CHỈ NGHIÊN CỨU. Nhanh hơn bộ tải tick 12 lần.

    python scripts/import_dukascopy_candles.py --symbol XAUUSD --from 2016-01-01 --to 2020-12-31 --workers 4

- Mỗi ngày (UTC) hai file `…/datafeed/<SYM>/<YYYY>/<tháng 0–11>/<DD>/{BID,ASK}_candles_min_1.bi5` (LZMA; bản ghi
  24 byte big-endian: giây từ đầu ngày, open, close, low, high (số nguyên ÷ hệ số), volume float). Thứ tự trường ❓
  (chưa có tài liệu chính thức) — kiểm low ≤ open/close ≤ high trên MỌI phút, sai ⇒ dừng. Hệ số chia như bộ tải tick.
- Máy chủ chậm (~14 s/yêu cầu đo 01/12/2026 trên laptop) ⇒ tải song song `--workers` luồng, mỗi yêu cầu thử lại như
  bộ tải tick; file lỗi bỏ qua (không ghi) và liệt kê — chạy lại cùng lệnh để tải bù. Thứ Bảy bỏ qua.
- Nhập: `<out>/ohlc1m/<SYM>/<YYYY-MM-DD>.parquet` (ngày UTC, cùng chỗ bộ tải tick; `source=dukascopy_m1`). OHLC theo
  giá giữa (BID+ASK)/2 từng trường; `spread_mean` = `spread_max` = ask_close − bid_close (spread lúc đóng phút, không phải
  trung bình tick); `lp_volume` = volume nhà cung cấp hai phía (không phải khối lượng khớp; `volume=0`,
  `volume_reliable=False`). Phút cả hai phía volume 0 (không có báo giá mới) bị bỏ; phút thiếu một phía hoặc
  ask < bid bị bỏ và đếm.
"""
from __future__ import annotations

import argparse
import lzma
import struct
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.import_dukascopy_ticks import BASE, DIVISORS, SANE, ImportError_, http_fetch as _tick_fetch  # noqa: E402

RECORD = struct.Struct(">IIIIIf")
SIDES = ("BID", "ASK")
COLUMNS = ["symbol", "start", "open", "high", "low", "close", "volume", "interval_s", "volume_reliable", "source",
           "bid_close", "ask_close", "spread_mean", "spread_max", "lp_volume"]


def http_fetch(url: str) -> bytes:
    return _tick_fetch(url)


def day_url(symbol: str, d: date, side: str) -> str:
    return f"{BASE}/{symbol}/{d.year:04d}/{d.month - 1:02d}/{d.day:02d}/{side}_candles_min_1.bi5"


def _day_path(raw: Path, symbol: str, d: date, side: str) -> Path:
    return raw / symbol / f"{d.year:04d}" / f"{d.month:02d}" / f"{d.day:02d}" / f"{side}_candles_min_1.bi5"


# ---------------------------------------------------------------------- decode ----

def decode_candles(blob: bytes, d: date, symbol: str, divisor: Optional[float] = None) -> list[tuple]:
    """⇒ [(ts UTC, open, high, low, close, volume)]."""
    if not blob:
        return []
    if divisor is None:
        if symbol not in DIVISORS:
            raise ImportError_(f"{symbol}: chưa biết hệ số chia giá — truyền --divisor")
        divisor = DIVISORS[symbol]
    try:
        raw = lzma.decompress(blob)
    except lzma.LZMAError as e:
        raise ImportError_(f"{symbol} {d}: giải nén lỗi ({e})") from e
    if len(raw) % RECORD.size:
        raise ImportError_(f"{symbol} {d}: {len(raw)} byte không chia hết {RECORD.size}")
    lo_ok, hi_ok = SANE.get(symbol, (0.0, float("inf")))
    t0 = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
    out = []
    for sec, o_i, c_i, l_i, h_i, v in RECORD.iter_unpack(raw):
        o, c, low, high = o_i / divisor, c_i / divisor, l_i / divisor, h_i / divisor
        if not (lo_ok <= low and high <= hi_ok):
            raise ImportError_(f"{symbol} {d}: giá {low}–{high} ngoài [{lo_ok}, {hi_ok}] — sai hệ số chia?")
        if not (low <= min(o, c) and max(o, c) <= high):
            raise ImportError_(f"{symbol} {d} +{sec}s: low {low} / open {o} / close {c} / high {high} không hợp lệ — "
                               "thứ tự trường trong file nến khác giả định (open, close, low, high)?")
        out.append((t0 + timedelta(seconds=sec), o, high, low, c, float(v)))
    return out


def merge_sides(bid: Sequence[tuple], ask: Sequence[tuple], symbol: str, stats: Optional[dict] = None) -> list[dict]:
    a_by = {r[0]: r for r in ask}
    b_by = {r[0]: r for r in bid}
    one_side = len(set(a_by) ^ set(b_by))
    crossed = 0
    bars = []
    for ts in sorted(set(a_by) & set(b_by)):
        b, a = b_by[ts], a_by[ts]
        if b[5] == 0 and a[5] == 0:
            continue                                            # không có báo giá mới trong phút
        if a[4] < b[4]:
            crossed += 1
            continue
        spread = a[4] - b[4]
        bars.append({"symbol": symbol, "start": ts, "open": (b[1] + a[1]) / 2, "high": (b[2] + a[2]) / 2,
                     "low": (b[3] + a[3]) / 2, "close": (b[4] + a[4]) / 2, "bid_close": b[4], "ask_close": a[4],
                     "spread_mean": spread, "spread_max": spread, "lp_volume": b[5] + a[5]})
    if stats is not None:
        stats["one_side"] = stats.get("one_side", 0) + one_side
        stats["crossed"] = stats.get("crossed", 0) + crossed
    return bars


# -------------------------------------------------------------------- download ----

def download_range(symbol: str, start: date, end: date, raw_dir: Path | str,
                   fetch: Callable[[str], bytes] = http_fetch, workers: int = 4) -> dict:
    from utils.atomic_io import write_bytes_atomic
    raw = Path(raw_dir)
    todo, cached = [], 0
    d = start
    while d <= end:
        if d.weekday() != 5:
            for side in SIDES:
                if _day_path(raw, symbol, d, side).exists():
                    cached += 1
                else:
                    todo.append((d, side))
        d += timedelta(days=1)

    def one(job):
        day, side = job
        url = day_url(symbol, day, side)
        try:
            blob = fetch(url)
        except OSError:
            return url, False
        write_bytes_atomic(blob, _day_path(raw, symbol, day, side))
        return url, True

    rep = {"downloaded": 0, "cached": cached, "failed": []}
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for url, ok in pool.map(one, todo):
            if ok:
                rep["downloaded"] += 1
            else:
                rep["failed"].append(url)
    return rep


# ---------------------------------------------------------------------- import ----

def import_day(raw_dir: Path | str, out: Path | str, symbol: str, d: date, divisor: Optional[float] = None) -> dict:
    import pandas as pd

    from utils.atomic_io import write_dataframe_atomic
    raw = Path(raw_dir)
    paths = {s: _day_path(raw, symbol, d, s) for s in SIDES}
    missing = sum(not p.exists() for p in paths.values())
    if missing:
        return {"bars": 0, "missing_sides": missing, "one_side": 0, "crossed": 0}
    stats: dict = {}
    bars = merge_sides(decode_candles(paths["BID"].read_bytes(), d, symbol, divisor),
                       decode_candles(paths["ASK"].read_bytes(), d, symbol, divisor), symbol, stats)
    if bars:
        df = pd.DataFrame([{**b, "volume": 0, "interval_s": 60, "volume_reliable": False, "source": "dukascopy_m1"}
                           for b in bars], columns=COLUMNS)
        write_dataframe_atomic(df, Path(out) / "ohlc1m" / symbol / f"{d.isoformat()}.parquet")
    return {"bars": len(bars), "missing_sides": 0, "one_side": stats["one_side"], "crossed": stats["crossed"]}


# ------------------------------------------------------------------------- CLI ----

def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--symbol", default="XAUUSD")
    ap.add_argument("--from", dest="start", required=True, type=date.fromisoformat)
    ap.add_argument("--to", dest="end", required=True, type=date.fromisoformat)
    ap.add_argument("--raw", default=None, help="mặc định data/ext/dukascopy/raw_m1")
    ap.add_argument("--out", default=None, help="mặc định data/ext/dukascopy")
    ap.add_argument("--workers", type=int, default=4, help="số luồng tải song song (mặc định 4)")
    ap.add_argument("--divisor", type=float, default=None)
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    root = Path(__file__).resolve().parent.parent
    out = Path(a.out) if a.out else root / "data" / "ext" / "dukascopy"
    raw = Path(a.raw) if a.raw else out / "raw_m1"
    failed: list[str] = []
    totals = {"days": 0, "bars": 0, "missing_sides": 0, "one_side": 0, "crossed": 0, "downloaded": 0}
    try:
        month = date(a.start.year, a.start.month, 1)
        while month <= a.end:
            nxt = date(month.year + (month.month == 12), month.month % 12 + 1, 1)
            lo, hi = max(month, a.start), min(nxt - timedelta(days=1), a.end)
            if not a.no_download:
                rep = download_range(a.symbol, lo, hi, raw, fetch=http_fetch, workers=a.workers)
                totals["downloaded"] += rep["downloaded"]
                failed += rep["failed"]
                if rep["downloaded"] == 0 and len(rep["failed"]) >= 8:
                    print(f"❌ máy chủ Dukascopy không trả lời cả tháng {month:%Y-%m} — dừng; thử lại sau, cùng lệnh")
                    return 1
            d = lo
            while d <= hi:
                if d.weekday() != 5:
                    r = import_day(raw, out, a.symbol, d, a.divisor)
                    for k in ("bars", "missing_sides", "one_side", "crossed"):
                        totals[k] += r[k]
                    totals["days"] += r["bars"] > 0
                d += timedelta(days=1)
            print(f"… {month:%Y-%m}: {totals['bars']} nến / {totals['days']} ngày tới nay", flush=True)
            month = nxt
    except ImportError_ as e:
        print(f"❌ {e}")
        return 1
    except KeyboardInterrupt:
        print("⏸ dừng — chạy lại cùng lệnh để tiếp (file đã tải được dùng lại)")
        return 130
    print(f"xong: {totals['bars']} nến / {totals['days']} ngày có dữ liệu; tải mới {totals['downloaded']} file; "
          f"thiếu phía (chưa tải được) {totals['missing_sides']}; phút một phía {totals['one_side']}, "
          f"ask < bid {totals['crossed']} → {out / 'ohlc1m' / a.symbol}")
    if failed:
        print(f"⚠️ {len(failed)} file tải lỗi (máy chủ không trả lời) — chạy lại cùng lệnh để tải bù. Ví dụ: "
              + ", ".join(failed[:3]))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
