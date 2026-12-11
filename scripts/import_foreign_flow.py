"""Mua/bán ròng khối ngoại trên rổ VN30 theo ngày, từ CafeF (lần thử #14 — research/log.md 09/12/2026).

Nguồn: `cafef.vn/du-lieu/Ajax/PageNew/DataHistory/GDKhoiNgoai.ashx`, mã `VN30INDEX` (API không chính thức, có thể đổi).
Ngày truyền dạng MM/DD/YYYY (dạng khác bị bỏ qua và trả về ~1 năm gần nhất). Trang tối đa 30 dòng.
Dữ liệu thủng 02/2019 → 07/2021 (kiểm 09/12/2026) — chỉ báo cáo, không lấp.

    python scripts/import_foreign_flow.py            # 2012 → nay ⇒ data/ext/foreign/VN30INDEX.parquet
                                                     #   + giá chỉ số data/ext/foreign/VN30INDEX_price.parquet (CafeF)
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional, Sequence

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.import_basis_daily import VN, fetch_cafef_year, http_json      # noqa: E402

CAFEF_FOREIGN = "https://cafef.vn/du-lieu/Ajax/PageNew/DataHistory/GDKhoiNgoai.ashx"
OUT = Path(__file__).resolve().parent.parent / "data" / "ext" / "foreign"
PAGE_SIZE = 30
COLUMNS = ["date", "net_value", "net_volume", "buy_value", "sell_value"]


def parse_rows(rows: Sequence[Mapping]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=COLUMNS)
    df = pd.DataFrame({
        "date": [datetime.strptime(r["Ngay"], "%d/%m/%Y").date() for r in rows],
        "net_value": [float(r["GTDGRong"]) for r in rows],
        "net_volume": [float(r.get("KLGDRong") or 0) for r in rows],
        "buy_value": [float(r.get("GtMua") or 0) for r in rows],
        "sell_value": [float(r.get("GtBan") or 0) for r in rows],
    })
    return df.drop_duplicates("date").sort_values("date").reset_index(drop=True)


def fetch_year(symbol: str, year: int, get: Callable = http_json, pause: float = 0.0,
               max_pages: int = 30) -> pd.DataFrame:
    rows: list[dict] = []
    for p in range(1, max_pages + 1):
        j = get(CAFEF_FOREIGN, {"Symbol": symbol, "StartDate": f"01/01/{year}", "EndDate": f"12/31/{year}",
                                "PageIndex": p, "PageSize": PAGE_SIZE})
        data = j.get("Data") or {}
        page = data.get("Data") or []
        if not page:
            break
        rows += page
        if len(rows) >= int(data.get("TotalCount") or 0):
            break
        if pause:
            time.sleep(pause)
    df = parse_rows(rows)
    return df[[d.year == year for d in df["date"]]].reset_index(drop=True)


def coverage(flow: pd.DataFrame, calendar: Iterable[date]) -> dict[int, dict]:
    cal = set(calendar)
    have = set(flow["date"])
    years = sorted({d.year for d in cal | have})
    return {y: {"sessions": sum(1 for d in cal if d.year == y),
                "missing": sum(1 for d in cal - have if d.year == y),
                "extra": sum(1 for d in have - cal if d.year == y)} for y in years}


def main(argv: Optional[Sequence[str]] = None, get: Callable = http_json) -> int:
    from utils.atomic_io import write_dataframe_atomic
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start-year", type=int, default=2012)
    ap.add_argument("--symbol", default="VN30INDEX")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--pause", type=float, default=0.4)
    a = ap.parse_args(argv)
    end_year = datetime.now(VN).year
    parts = []
    for y in range(a.start_year, end_year + 1):
        df = fetch_year(a.symbol, y, get, a.pause)
        print(f"{y}: {len(df)} phiên")
        parts.append(df)
    flow = pd.concat(parts, ignore_index=True).drop_duplicates("date").sort_values("date").reset_index(drop=True)
    if flow.empty:
        print("❌ không có dữ liệu")
        return 1
    write_dataframe_atomic(flow, Path(a.out) / f"{a.symbol}.parquet")
    print(f"{a.symbol}: {len(flow)} phiên {flow['date'].min()} → {flow['date'].max()}")
    price = pd.concat([fetch_cafef_year(a.symbol, y, get) for y in range(a.start_year, end_year + 1)],
                      ignore_index=True).drop_duplicates("date").sort_values("date").reset_index(drop=True)
    if price.empty or (price["close"] <= 0).any():
        print("❌ giá chỉ số rỗng hoặc ≤ 0")
        return 1
    write_dataframe_atomic(price, Path(a.out) / f"{a.symbol}_price.parquet")
    print(f"giá {a.symbol}: {len(price)} phiên {price['date'].min()} → {price['date'].max()}")
    for y, c in coverage(flow, list(price["date"])).items():
        if c["missing"] or c["extra"]:
            print(f"  {y}: {c['sessions']} phiên có giá, thiếu khối ngoại {c['missing']}, thừa {c['extra']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
