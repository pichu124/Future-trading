"""Tải + nhập nến 1 phút Binance public data (data.binance.vision) thành kho Parquet — CHỈ NGHIÊN CỨU.

    python scripts/import_binance_klines.py --symbol BTCUSDT --from 2018-01 --to 2026-11
    python scripts/import_binance_klines.py --symbol BTCUSDT --from 2018-01 --to 2026-11 --no-download

- Tải file tháng `<SYMBOL>-1m-YYYY-MM.zip` + `.CHECKSUM` (sha256) vào `<raw>`; checksum sai ⇒ dừng, không lưu file.
  File đã có ⇒ dùng lại (chạy lại an toàn). Tháng chưa có trên server (404) ⇒ liệt kê, không dừng.
- Nhập: `<out>/ohlc1m/<SYMBOL>/<YYYY-MM-DD>.parquet` theo NGÀY UTC, schema `backtest.engine.load_bars_parquet` + cột
  thêm `base_volume`, `quote_volume`, `trades`, `taker_buy_base`. `volume` = giá trị USDT làm tròn (Bar cần số nguyên).
- Mốc thời gian: mili giây tới 2024, micro giây từ 01/01/2025 (spot) — nhận cả hai, đơn vị khác ⇒ dừng.
- Mạng cloud của Claude chặn data.binance.vision ⇒ chạy trên máy người dùng. Không phải dữ liệu giao dịch: xem
  `research/feasibility_other_markets.md`.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import sys
import time
import zipfile
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.models import Bar                       # noqa: E402

BASE = "https://data.binance.vision/data"
MARKETS = {"spot": "spot", "um": "futures/um"}
COLUMNS = ["symbol", "start", "open", "high", "low", "close", "volume", "interval_s", "volume_reliable", "source",
           "base_volume", "quote_volume", "trades", "taker_buy_base"]
MINUTES_PER_DAY = 1440


class ImportError_(ValueError):
    """Dữ liệu thô không dùng được — dừng, không ghi gì sai."""


# ----------------------------------------------------------------------- parse ----

def _ts(raw: str) -> datetime:
    v = int(raw)
    if 10 ** 12 <= v < 10 ** 13:
        return datetime.fromtimestamp(v / 1000, tz=timezone.utc)
    if 10 ** 15 <= v < 10 ** 16:
        return datetime.fromtimestamp(v // 1000 / 1000, tz=timezone.utc)
    raise ImportError_(f"mốc thời gian {raw!r} không phải mili/micro giây — không đoán đơn vị")


def parse_klines_csv(text: str, symbol: str) -> list[dict]:
    """CSV klines Binance (12 cột, có thể có dòng tiêu đề) ⇒ danh sách dict, mốc UTC."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        f = line.split(",")
        if not f[0].strip().isdigit():
            if n == 1:
                continue                                        # tiêu đề (file futures có từ 2022)
            raise ImportError_(f"dòng {n}: {line[:60]!r} không phải số")
        if len(f) != 12:
            raise ImportError_(f"dòng {n}: {len(f)} cột, cần 12")
        try:
            out.append({"symbol": symbol, "start": _ts(f[0]), "open": float(f[1]), "high": float(f[2]),
                        "low": float(f[3]), "close": float(f[4]), "base_volume": float(f[5]),
                        "quote_volume": float(f[7]), "trades": int(f[8]), "taker_buy_base": float(f[9])})
        except ValueError as e:
            if isinstance(e, ImportError_):
                raise
            raise ImportError_(f"dòng {n}: {e}") from e
    return out


def verify_checksum(blob: bytes, checksum_text: str) -> None:
    parts = checksum_text.split()
    if not parts or len(parts[0]) != 64:
        raise ImportError_(f"file CHECKSUM không đúng dạng: {checksum_text[:80]!r}")
    got = hashlib.sha256(blob).hexdigest()
    if got != parts[0].lower():
        raise ImportError_(f"sha256 lệch: {got} ≠ {parts[0]}")


# -------------------------------------------------------------------- download ----

def month_urls(symbol: str, market: str, start: date, end: date) -> list[tuple[str, str]]:
    if market not in MARKETS:
        raise ValueError(f"market phải là một trong {sorted(MARKETS)}")
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        name = f"{symbol}-1m-{y:04d}-{m:02d}.zip"
        out.append((f"{BASE}/{MARKETS[market]}/monthly/klines/{symbol}/1m/{name}", name))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def http_fetch(url: str, timeout: float = 60.0) -> Optional[bytes]:
    """GET; 404 ⇒ None (tháng chưa có); lỗi khác ⇒ ném."""
    import requests
    r = requests.get(url, timeout=timeout)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.content


def download(urls: Sequence[tuple[str, str]], raw_dir: Path | str, fetch: Callable[[str], Optional[bytes]] = http_fetch,
             sleep_s: float = 0.2) -> dict:
    from utils.atomic_io import write_bytes_atomic
    raw = Path(raw_dir)
    raw.mkdir(parents=True, exist_ok=True)
    rep = {"downloaded": 0, "cached": 0, "missing": []}
    for url, name in urls:
        dest = raw / name
        if dest.exists() and dest.stat().st_size > 0:
            rep["cached"] += 1
            continue
        blob = fetch(url)
        if blob is None:
            rep["missing"].append(name)
            continue
        check = fetch(url + ".CHECKSUM")
        if check is None:
            raise ImportError_(f"{name}: có file nhưng thiếu CHECKSUM — không lưu")
        verify_checksum(blob, check.decode("utf-8", "replace"))
        write_bytes_atomic(blob, dest)
        rep["downloaded"] += 1
        if sleep_s:
            time.sleep(sleep_s)
    return rep


# ---------------------------------------------------------------------- import ----

def _zip_text(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.endswith(".csv")]
            if len(names) != 1:
                raise ImportError_(f"{path}: cần đúng 1 file CSV, có {len(names)}")
            return z.read(names[0]).decode("utf-8")
    except zipfile.BadZipFile as e:
        raise ImportError_(f"{path}: zip hỏng ({e})") from e


def import_dir(raw_dir: Path | str, out: Path | str, symbol: str, market: str = "spot") -> dict:
    """Đọc mọi `<symbol>-1m-*.zip` trong raw_dir ⇒ ghi lại toàn bộ file ngày (idempotent)."""
    import pandas as pd

    from utils.atomic_io import write_dataframe_atomic
    source = f"binance_{market}"
    by_key: dict[datetime, dict] = {}
    bad = dups = 0
    for f in sorted(Path(raw_dir).glob(f"{symbol}-1m-*.zip")):
        for r in parse_klines_csv(_zip_text(f), symbol):
            try:
                Bar(symbol, r["start"], r["open"], r["high"], r["low"], r["close"])
            except ValueError:
                bad += 1
                continue
            if r["start"] in by_key:
                dups += 1
                continue
            by_key[r["start"]] = r
    days: dict[date, list[dict]] = defaultdict(list)
    for r in by_key.values():
        days[r["start"].date()].append(r)
    dest = Path(out) / "ohlc1m" / symbol
    short = []
    for d, rows in sorted(days.items()):
        rows.sort(key=lambda r: r["start"])
        df = pd.DataFrame([{**r, "volume": int(round(r["quote_volume"])), "interval_s": 60,
                            "volume_reliable": True, "source": source} for r in rows], columns=COLUMNS)
        write_dataframe_atomic(df, dest / f"{d.isoformat()}.parquet")
        if len(rows) < MINUTES_PER_DAY:
            short.append((d.isoformat(), len(rows)))
    return {"days": len(days), "bars": len(by_key), "bad_rows": bad, "duplicates": dups, "short_days": short}


# ------------------------------------------------------------------------- CLI ----

def _month(text: str) -> date:
    return datetime.strptime(text, "%Y-%m").date()


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--market", default="spot", choices=sorted(MARKETS))
    ap.add_argument("--from", dest="start", required=True, type=_month, help="YYYY-MM")
    ap.add_argument("--to", dest="end", required=True, type=_month, help="YYYY-MM")
    ap.add_argument("--raw", default=None, help="mặc định data/ext/binance/<market>/raw/<SYMBOL>")
    ap.add_argument("--out", default=None, help="mặc định data/ext/binance/<market>")
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--sleep", type=float, default=0.2)
    a = ap.parse_args(argv)
    root = Path(__file__).resolve().parent.parent
    out = Path(a.out) if a.out else root / "data" / "ext" / "binance" / a.market
    raw = Path(a.raw) if a.raw else out / "raw" / a.symbol
    try:
        if not a.no_download:
            rep = download(month_urls(a.symbol, a.market, a.start, a.end), raw, sleep_s=a.sleep)
            print(f"tải: mới {rep['downloaded']}, đã có {rep['cached']}, chưa có trên server {len(rep['missing'])}"
                  + (f" ({', '.join(rep['missing'])})" if rep["missing"] else ""))
        rep = import_dir(raw, out, a.symbol, a.market)
    except ImportError_ as e:
        print(f"❌ {e}")
        return 1
    print(f"nhập: {rep['bars']} nến / {rep['days']} ngày UTC → {out / 'ohlc1m' / a.symbol}; "
          f"dòng hỏng {rep['bad_rows']}, trùng {rep['duplicates']}, ngày < 1440 phút {len(rep['short_days'])}")
    for d, n in rep["short_days"][:20]:
        print(f"  - {d}: {n} phút")
    if len(rep["short_days"]) > 20:
        print(f"  … và {len(rep['short_days']) - 20} ngày khác")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
