"""Kiểm toán chi phí + biên độ cho BTC / vàng (module 3) — CHỈ MÔ TẢ, CHỈ NGHIÊN CỨU.

    python -m backtest.ext_audit --symbol BTCUSDT --bars data/ext/binance/spot/ohlc1m/BTCUSDT
    python -m backtest.ext_audit --symbol XAUUSD --bars data/ext/dukascopy/ohlc1m/XAUUSD

Luật chốt trước (research/log.md, 01/12/2026): chỉ chạy cửa sổ IS (OOS cần `--allow-oos`); không chọn tín hiệu hay tham
số nào từ đây. Báo cáo:
- theo năm: biên độ ngày (bps), chi phí khứ hồi (bps — `ext_markets.round_trip_cost_bps`; vàng dùng spread trung vị
  đo được), chi phí / biên độ (VN30F: 2,3–3,0 %);
- theo kỳ 15/30/60/240 phút: RMS lợi suất log (bps), chi phí / RMS — một tín hiệu phải dự báo được phần lớn hơn tỷ lệ
  này của biến động thì mới bù được phí;
- theo giờ phiên: biến động 1 phút, tỷ trọng khối lượng (BTC) hoặc số tick (vàng), spread.
Lợi suất chỉ tính giữa các phút liền nhau trong cùng ngày phiên (không bắc qua chỗ thiếu / qua đêm).
"""
from __future__ import annotations

import argparse
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Optional, Sequence

import numpy as np
import pandas as pd

from backtest.ext_markets import SPECS, WINDOWS, InstrumentSpec, round_trip_cost_bps

VN30F_COST_OVER_RANGE = "2,3–3,0 %"
HORIZONS = (15, 30, 60, 240)


# ------------------------------------------------------------------ nạp ----

def add_session(df: pd.DataFrame, spec: InstrumentSpec) -> pd.DataFrame:
    """Thêm `sclock` (đồng hồ phiên, naive), `sday` (ngày phiên), `shour` (giờ phiên)."""
    ts = pd.to_datetime(df["start"])
    if ts.dt.tz is None:
        raise ValueError(f"{spec.symbol}: cột start không có múi giờ — dữ liệu ngoài phải lưu UTC có múi giờ")
    local = ts.dt.tz_convert(spec.session_tz).dt.tz_localize(None) + pd.Timedelta(hours=spec.session_shift_h)
    out = df.copy()
    out["start"] = ts.dt.tz_convert("UTC")
    out["sclock"], out["sday"], out["shour"] = local, local.dt.date, local.dt.hour
    return out


def load_store(store: Path | str, start: date, end: date, spec: InstrumentSpec, pad_days: int = 2) -> pd.DataFrame:
    """Đọc file ngày (UTC) quanh [start, end], giữ dòng có NGÀY PHIÊN trong [start, end], sắp theo thời gian."""
    files = []
    for p in sorted(Path(store).glob("*.parquet")):
        try:
            d = date.fromisoformat(p.stem)
        except ValueError:
            continue
        if start - timedelta(days=pad_days) <= d <= end + timedelta(days=pad_days):
            files.append(p)
    if not files:
        raise ValueError(f"không có file ngày nào trong {store} cho {start} → {end}")
    df = add_session(pd.concat([pd.read_parquet(f) for f in files], ignore_index=True), spec)
    df = df[(df["sday"] >= start) & (df["sday"] <= end)]
    return df.sort_values("start").drop_duplicates("start").reset_index(drop=True)


# ------------------------------------------------------------------ ngày ----

def daily_table(df: pd.DataFrame, spec: InstrumentSpec) -> pd.DataFrame:
    g = df.groupby("sday")
    d = pd.DataFrame({"high": g["high"].max(), "low": g["low"].min(), "price": g["close"].median(),
                      "bars": g.size()})
    has_spread = "spread_mean" in df.columns
    if has_spread:
        d["spread_median"] = g["spread_mean"].median()
    d["range_bps"] = 1e4 * np.log(d["high"] / d["low"])
    d["cost_bps"] = [round_trip_cost_bps(spec, p, s if has_spread and not math.isnan(s) else 0.0)
                     for p, s in zip(d["price"], d["spread_median"] if has_spread else [0.0] * len(d))]
    d["cost_over_range_pct"] = (d["cost_bps"] / d["range_bps"].where(d["range_bps"] > 0)) * 100
    d["short"] = d["bars"] < 0.5 * d["bars"].median()
    return d


def yearly_summary(daily: pd.DataFrame) -> pd.DataFrame:
    years = pd.Index([d.year for d in daily.index], name="year")
    full = daily[~daily["short"].to_numpy()]
    fy = pd.Index([d.year for d in full.index], name="year")
    g = full.groupby(fy)
    out = pd.DataFrame({"days": g.size(), "adr_bps": g["range_bps"].mean(), "range_median_bps": g["range_bps"].median(),
                        "cost_bps": g["cost_bps"].median(),
                        "cost_over_range_median_pct": g["cost_over_range_pct"].median()})
    out["cost_over_adr_pct"] = out["cost_bps"] / out["adr_bps"] * 100
    out["short_days"] = daily["short"].groupby(years).sum().reindex(out.index, fill_value=0).astype(int)
    return out


# ------------------------------------------------------------------ kỳ ----

def _contiguous(df: pd.DataFrame, h: int) -> tuple[np.ndarray, np.ndarray]:
    lc = 1e4 * np.log(df["close"].to_numpy(dtype=float))
    t = df["start"].to_numpy(dtype="datetime64[ns]").astype("int64")
    sd = df["sday"].to_numpy()
    if len(lc) <= h:
        return np.array([]), np.array([], dtype=bool)
    ok = (t[h:] - t[:-h] == h * 60 * 10 ** 9) & (sd[h:] == sd[:-h])
    return lc[h:] - lc[:-h], ok


def horizon_moves(df: pd.DataFrame, horizons: Sequence[int], cost_bps: float) -> pd.DataFrame:
    rows = {}
    for h in horizons:
        diff, ok = _contiguous(df, h)
        r = diff[ok]
        rms = float(np.sqrt(np.mean(r ** 2))) if len(r) else float("nan")
        rows[h] = {"n": int(len(r)), "rms_bps": rms, "mean_abs_bps": float(np.mean(np.abs(r))) if len(r) else float("nan"),
                   "cost_over_rms": cost_bps / rms if len(r) and rms > 0 else float("nan")}
    return pd.DataFrame.from_dict(rows, orient="index").rename_axis("horizon_min")


# ------------------------------------------------------------------ giờ ----

def hourly_profile(df: pd.DataFrame, volume_col: Optional[str] = None) -> pd.DataFrame:
    diff, ok = _contiguous(df, 1)
    hours = df["shour"].to_numpy()[1:]
    ret = pd.Series(np.abs(diff[ok]), index=hours[ok]) if len(diff) else pd.Series(dtype=float)
    days = max(1, df["sday"].nunique())
    out = pd.DataFrame({"minutes_per_day": df.groupby("shour").size() / days})
    out["mean_abs_1m_bps"] = ret.groupby(level=0).mean()
    if volume_col and volume_col in df.columns and df[volume_col].sum() > 0:
        v = df.groupby("shour")[volume_col].sum()
        out["volume_pct"] = v / v.sum() * 100
    if "n_ticks" in df.columns and df["n_ticks"].sum() > 0:
        n = df.groupby("shour")["n_ticks"].sum()
        out["ticks_pct"] = n / n.sum() * 100
    if "spread_mean" in df.columns:
        out["spread_median"] = df.groupby("shour")["spread_mean"].median()
    return out.rename_axis("shour")


# ------------------------------------------------------------------ hiển thị ----

def _vn(x, digits: int = 1) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    return f"{x:,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def render(spec: InstrumentSpec, window: str, start: date, end: date, daily: pd.DataFrame, yearly: pd.DataFrame,
           moves: pd.DataFrame, hourly: pd.DataFrame, cost_bps: float) -> str:
    clock = "UTC" if spec.session_tz == "UTC" else f"giờ phiên = giờ New York + {spec.session_shift_h} h (phiên 01–24)"
    lines = [f"Kiểm toán chi phí + biên độ — {spec.symbol}, cửa sổ {window} {start} → {end} ({clock})",
             f"Ngày phiên: {len(daily)} (ngắn < 50 % số nến trung vị: {int(daily['short'].sum())}, không tính vào thống kê)",
             f"Chi phí khứ hồi trung vị: {_vn(cost_bps)} bps"
             + (" — chỉ mua, phí 0,10 %/lượt ❓ + thuế 0,1 % lần bán + trượt 0,01 %/lượt" if spec.long_only else
                " — phí $1,35/oz/lượt ❓ + trượt $0,10/oz/lượt + spread trung vị đo được"),
             "",
             "Theo năm (chi phí / biên độ ngày — VN30F: " + VN30F_COST_OVER_RANGE + ")",
             "  năm   ngày   ADR bps   trung vị bps   chi phí bps   chi phí / biên độ (ADR | trung vị ngày)"]
    for y, r in yearly.iterrows():
        lines.append(f"  {y}  {int(r['days']):5d}  {_vn(r['adr_bps']):>8}  {_vn(r['range_median_bps']):>13}  "
                     f"{_vn(r['cost_bps']):>12}   {_vn(r['cost_over_adr_pct'], 2)} % | "
                     f"{_vn(r['cost_over_range_median_pct'], 2)} %")
    lines += ["", "Theo kỳ nắm giữ (lợi suất log giữa các phút liền nhau, cùng ngày phiên)",
              "  kỳ (phút)   số mẫu   RMS bps   |TB| bps   chi phí / RMS"]
    for h, r in moves.iterrows():
        lines.append(f"  {h:9d}  {int(r['n']):8d}  {_vn(r['rms_bps']):>8}  {_vn(r['mean_abs_bps']):>8}  "
                     f"{_vn(r['cost_over_rms'], 2):>12}")
    lines += ["", "Theo giờ phiên",
              "  giờ  phút/ngày  |1 phút| bps" + ("  khối lượng %" if "volume_pct" in hourly else "")
              + ("  tick %" if "ticks_pct" in hourly else "") + ("  spread" if "spread_median" in hourly else "")]
    for hr, r in hourly.iterrows():
        s = f"  {hr:3d}  {_vn(r['minutes_per_day'], 0):>9}  {_vn(r['mean_abs_1m_bps'], 2):>12}"
        if "volume_pct" in hourly:
            s += f"  {_vn(r['volume_pct']):>12}"
        if "ticks_pct" in hourly:
            s += f"  {_vn(r['ticks_pct']):>6}"
        if "spread_median" in hourly:
            s += f"  {_vn(r['spread_median'], 3):>6}"
        lines.append(s)
    lines += ["", "Chỉ mô tả — không chọn tín hiệu/tham số từ bảng này (research/log.md)."]
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--symbol", required=True, choices=sorted(SPECS))
    ap.add_argument("--bars", required=True, help="thư mục file ngày, vd data/ext/binance/spot/ohlc1m/BTCUSDT")
    ap.add_argument("--window", default="IS", choices=["IS", "OOS-A", "OOS-B"])
    ap.add_argument("--allow-oos", action="store_true", help="chỉ khi đã qua IS (research/log.md)")
    ap.add_argument("--horizons", type=int, nargs="+", default=list(HORIZONS))
    a = ap.parse_args(argv)
    if a.window != "IS" and not a.allow_oos:
        print("❌ module 3 chỉ chạy IS (research/log.md); OOS cần --allow-oos sau khi IS đã qua")
        return 2
    spec = SPECS[a.symbol]
    start, end = WINDOWS[a.symbol][a.window]
    try:
        df = load_store(a.bars, start, end, spec)
    except ValueError as e:
        tool = "import_binance_klines.py" if a.symbol == "BTCUSDT" else "import_dukascopy_ticks.py"
        print(f"❌ {e} — chưa nhập dữ liệu? chạy scripts/{tool} cho {start} → {end} trước (docs/ext_markets.md)")
        return 1
    daily = daily_table(df, spec)
    yearly = yearly_summary(daily)
    cost = float(daily.loc[~daily["short"], "cost_bps"].median())
    moves = horizon_moves(df, a.horizons, cost)
    hourly = hourly_profile(df, "volume" if a.symbol == "BTCUSDT" else "lp_volume")   # vàng: volume nhà cung cấp
    print(render(spec, a.window, start, end, daily, yearly, moves, hourly, cost))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
