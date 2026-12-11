"""Tải dữ liệu NGÀY để đo basis VN30F1M (nghiên cứu nhiều ngày, CLAUDE.md mục 5b) — CHỈ NGHIÊN CỨU.

    python scripts/import_basis_daily.py            # → data/ext/basis/{VN30F1M,VN30F2M,VN30}.parquet

Nguồn (kiểm 03/12/2026):
- VN30F1M, VN30F2M: API biểu đồ công khai DNSE/Entrade `services.entrade.com.vn/chart-api/v2/ohlcs/derivative`
  (dạng cột {t, o, h, l, c, v}, epoch giây; có từ 13/08/2018). Chuỗi F1M/F2M liên tục do nguồn ghép theo ngày đáo hạn.
- VN30 (chỉ số): CafeF `PriceHistory.ashx` (ngày MM/DD/YYYY, mỗi trang 30 dòng, mỗi truy vấn tối đa ~1 năm ⇒ tải theo
  từng năm). Entrade `…/ohlcs/index` (từ 11/05/2020) chỉ để ĐỐI CHIẾU: kiểm 03/12/2026, năm 2020 Entrade lệch CafeF tới
  16 điểm, Finhay khớp CafeF (18/05/2020: 787,27) ⇒ không dùng Entrade cho chỉ số.
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional, Sequence

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ENTRADE = "https://services.entrade.com.vn/chart-api/v2/ohlcs"
CAFEF = "https://cafef.vn/du-lieu/Ajax/PageNew/DataHistory/PriceHistory.ashx"
USER_AGENT = "Mozilla/5.0 (compatible; research-downloader)"
VN = timezone(timedelta(hours=7))
OUT = Path(__file__).resolve().parent.parent / "data" / "ext" / "basis"


def http_json(url: str, params: dict, timeout: float = 40.0):
    import requests
    for k in range(4):
        try:
            r = requests.get(url, params=params, timeout=timeout, headers={"User-Agent": USER_AGENT})
            if r.status_code == 200:
                return r.json()
            err = f"HTTP {r.status_code}"
        except (requests.RequestException, ValueError) as e:
            err = str(e)
        time.sleep(2 * (k + 1))
    raise OSError(f"{url} {params}: {err}")


def parse_entrade(j: dict) -> pd.DataFrame:
    """{t,o,h,l,c,v} ⇒ date (giờ VN), open, high, low, close, volume. Ngày trùng ⇒ giữ dòng cuối."""
    df = pd.DataFrame({"date": [datetime.fromtimestamp(t, VN).date() for t in j.get("t", [])],
                       "open": j.get("o", []), "high": j.get("h", []), "low": j.get("l", []),
                       "close": j.get("c", []), "volume": j.get("v", [])})
    return df.drop_duplicates("date", keep="last").sort_values("date").reset_index(drop=True)


def parse_cafef(rows: Sequence[dict]) -> pd.DataFrame:
    df = pd.DataFrame({"date": [datetime.strptime(r["Ngay"], "%d/%m/%Y").date() for r in rows],
                       "open": [r.get("GiaMoCua") for r in rows], "high": [r.get("GiaCaoNhat") for r in rows],
                       "low": [r.get("GiaThapNhat") for r in rows], "close": [r["GiaDongCua"] for r in rows],
                       "volume": [r.get("KhoiLuongKhopLenh") for r in rows]})
    return df.drop_duplicates("date").sort_values("date").reset_index(drop=True)


def fetch_entrade(kind: str, symbol: str, start: date, end: date, get=http_json) -> pd.DataFrame:
    f = int(datetime(start.year, start.month, start.day, tzinfo=VN).timestamp())
    t = int(datetime(end.year, end.month, end.day, 23, 59, tzinfo=VN).timestamp())
    return parse_entrade(get(f"{ENTRADE}/{kind}", {"symbol": symbol, "resolution": "1D", "from": f, "to": t}))


def fetch_cafef_year(symbol: str, year: int, get=http_json, max_pages: int = 20) -> pd.DataFrame:
    rows: list[dict] = []
    for p in range(1, max_pages + 1):
        j = get(CAFEF, {"Symbol": symbol, "StartDate": f"01/01/{year}", "EndDate": f"12/31/{year}",
                        "PageIndex": p, "PageSize": 30})
        page = (j.get("Data") or {}).get("Data") or []
        if not page:
            break
        rows += page
    df = parse_cafef(rows)
    return df[[d.year == year for d in df["date"]]].reset_index(drop=True)


def stitch_index(old: pd.DataFrame, new: pd.DataFrame, tol: float = 0.05) -> tuple[pd.DataFrame, dict]:
    """Ghép chỉ số: dùng `new` (Entrade) từ ngày đầu của nó, `old` (CafeF) trước đó; đối chiếu phần trùng."""
    first = new["date"].min()
    m = old.merge(new, on="date", suffixes=("_old", "_new"))
    diff = (m["close_old"] - m["close_new"]).abs()
    report = {"overlap_days": int(len(m)), "max_abs_diff": float(diff.max()) if len(m) else None,
              "n_diff_over_tol": int((diff > tol).sum())}
    out = pd.concat([old[old["date"] < first], new], ignore_index=True).sort_values("date").reset_index(drop=True)
    return out, report


def main(argv: Optional[Sequence[str]] = None, get: Callable = http_json) -> int:
    from utils.atomic_io import write_dataframe_atomic
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", default="2018-01-01")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    start, end, out = date.fromisoformat(a.start), datetime.now(VN).date(), Path(a.out)
    for sym in ("VN30F1M", "VN30F2M"):
        df = fetch_entrade("derivative", sym, start, end, get)
        if df.empty or (df["close"] <= 0).any():
            print(f"❌ {sym}: dữ liệu rỗng hoặc giá ≤ 0")
            return 1
        write_dataframe_atomic(df, out / f"{sym}.parquet")
        print(f"{sym}: {len(df)} phiên {df['date'].min()} → {df['date'].max()}")
    idx = pd.concat([fetch_cafef_year("VN30INDEX", y, get) for y in range(start.year, end.year + 1)],
                    ignore_index=True).drop_duplicates("date").sort_values("date").reset_index(drop=True)
    if idx.empty or (idx["close"] <= 0).any():
        print("❌ VN30: dữ liệu rỗng hoặc giá ≤ 0")
        return 1
    write_dataframe_atomic(idx, out / "VN30.parquet")
    alt = fetch_entrade("index", "VN30", start, end, get)                            # chỉ để đối chiếu
    write_dataframe_atomic(alt, out / "VN30_entrade.parquet")
    _, rep = stitch_index(idx, alt)
    print(f"VN30 (CafeF): {len(idx)} phiên {idx['date'].min()} → {idx['date'].max()}; đối chiếu Entrade "
          f"{rep['overlap_days']} ngày, lệch lớn nhất {rep['max_abs_diff']}, số ngày lệch > 0,05: {rep['n_diff_over_tol']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
