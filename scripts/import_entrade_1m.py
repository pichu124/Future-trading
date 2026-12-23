"""Nến 1 phút VN30F1M từ Entrade theo tháng (lần thử #15 — research/log.md 09/12/2026).

Nguồn: `services.entrade.com.vn/chart-api/v2/ohlcs/derivative`, `resolution=1` (API công khai, không có tài liệu, có thể đổi).
Nến có nhãn giờ VN 09:00 → 14:45 (nến 14:45 = ATC). Có tháng thủng (vd 06/2023 rỗng) ⇒ ghi file rỗng làm dấu, báo cáo.
Tháng đã có file thì bỏ qua, trừ: tháng hiện tại, tháng mà file được ghi khi tháng đó chưa hết, file rỗng, file hỏng.

    python scripts/import_entrade_1m.py                     # 08/2018 → nay ⇒ data/ext/entrade_1m/VN30F1M/YYYY-MM.parquet
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Optional, Sequence

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backtest import fence      # noqa: E402
from scripts.import_basis_daily import ENTRADE, VN, http_json      # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "data" / "ext" / "entrade_1m"
COLUMNS = ["ts", "open", "high", "low", "close", "volume"]


def months(start: date, end: date) -> list[tuple[int, int]]:
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def parse(j: dict) -> pd.DataFrame:
    t = j.get("t") or []
    if not t:
        return pd.DataFrame({c: pd.Series(dtype="float64") for c in COLUMNS[1:]}).assign(
            ts=pd.Series(dtype="datetime64[ns, UTC+07:00]"))[COLUMNS]
    df = pd.DataFrame({"ts": pd.to_datetime(t, unit="s", utc=True).tz_convert(VN),
                       "open": j["o"], "high": j["h"], "low": j["l"], "close": j["c"], "volume": j["v"]})
    return df.drop_duplicates("ts", keep="last").sort_values("ts").reset_index(drop=True)


def fetch_month(symbol: str, y: int, m: int, get: Callable = http_json) -> pd.DataFrame:
    a = int(datetime(y, m, 1, tzinfo=VN).timestamp())
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    b = int(datetime(ny, nm, 1, tzinfo=VN).timestamp()) - 1
    return parse(get(f"{ENTRADE}/derivative", {"symbol": symbol, "resolution": "1", "from": a, "to": b}))


def _rows(f: Path) -> Optional[int]:
    """Số nến trong file; chưa có file hoặc file hỏng ⇒ None."""
    try:
        return len(pd.read_parquet(f)) if f.exists() else None
    except Exception:                                      # pyarrow ném đủ loại
        return None


def run(symbol: str, start: date, end: date, out: Path, get: Callable = http_json, pause: float = 1.0,
        today: Optional[date] = None) -> dict[tuple[int, int], int]:
    from utils.atomic_io import write_dataframe_atomic
    today = today or datetime.now(VN).date()
    d = Path(out) / symbol
    rep: dict[tuple[int, int], int] = {}
    for y, m in months(start, end):
        path = d / f"{y:04d}-{m:02d}.parquet"
        if have := _rows(path):
            saved = datetime.fromtimestamp(path.stat().st_mtime, VN)
            if (y, m) < min((today.year, today.month), (saved.year, saved.month)):      # ghi sau khi tháng đã hết
                continue
        df = fetch_month(symbol, y, m, get)
        if len(df) or have is None:                        # nguồn trả rỗng thì giữ nguyên file cũ, cả giờ ghi (phòng thi so giờ ghi)
            write_dataframe_atomic(df, path)
        rep[(y, m)] = int(df["ts"].dt.date.nunique()) if len(df) else 0
        if pause:
            time.sleep(pause)
    return rep


def count_days(symbol: str = "VN30F1M", out: Path = OUT) -> int:
    """Số ngày có nến — chỉ đọc cột `ts`, không đọc giá."""
    days: set[date] = set()
    for f in sorted((Path(out) / symbol).glob("*.parquet")):
        days |= set(pd.read_parquet(f, columns=["ts"])["ts"].dt.date)
    return len(days)


def load(symbol: str = "VN30F1M", out: Path = OUT) -> pd.DataFrame:
    """Nến 1 phút của sân tập (backtest/fence.py); in ra stderr đã bỏ những ngày nào. Phòng thi đọc bằng `backtest.exam.bars`."""
    parts, days = [], set()
    for f in sorted((Path(out) / symbol).glob("*.parquet")):
        day = pd.read_parquet(f, columns=["ts"])["ts"].dt.date
        days |= set(day)
        ok = np.array([fence.allowed(d) for d in day], dtype=bool)
        if ok.any():
            parts.append(pd.read_parquet(f)[ok])
    if note := fence.sealed_note(days):
        print(f"(hàng rào ngày: không đọc {note})", file=sys.stderr)
    if not parts:
        return parse({"t": []})
    return pd.concat(parts, ignore_index=True).drop_duplicates("ts").sort_values("ts").reset_index(drop=True)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--symbol", default="VN30F1M")
    ap.add_argument("--start", default="2018-08-01")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--pause", type=float, default=1.0)
    a = ap.parse_args(argv)
    rep = run(a.symbol, date.fromisoformat(a.start), datetime.now(VN).date(), Path(a.out), pause=a.pause)
    for (y, m), n in rep.items():
        kept = n == 0 and _rows(Path(a.out) / a.symbol / f"{y}-{m:02d}.parquet")
        print(f"{y}-{m:02d}: {n} ngày" + ("" if n else "  ⚠️ nguồn trả rỗng" + (", giữ file cũ" if kept else "")))
    n_days = count_days(a.symbol, Path(a.out))
    print(f"{a.symbol}: {n_days} ngày có nến 1 phút" if n_days else "❌ không có dữ liệu")
    return 0 if n_days else 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():                            # ống hay file trên Windows dùng bảng mã cũ, không có chữ "ế"
            stream.reconfigure(encoding="utf-8", line_buffering=True)
    raise SystemExit(main())
