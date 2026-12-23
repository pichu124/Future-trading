"""Kiểm định dữ liệu tick một ngày + dựng bar 1 phút cho backtest.

    python scripts/validate_day.py 2026-11-09
    python scripts/validate_day.py 2026-11-09 --ref-price 1352.4 --reference data/imported/2026-11-09.parquet

Đọc `data/raw/<ngày>/` (recorder), in báo cáo, ghi:
- `data/bars/<ngày>.parquet`: bar 1 phút của HĐ giao dịch ngày đó (chỉ MỘT HĐ), nguồn chính (`feeds.primary`, không
  có thì nguồn kia) — dùng thẳng cho `python -m backtest.engine --bars data/bars`. Recorder hụt dữ liệu (khoảng trống /
  hụt KL vượt ngưỡng) mà đã có nến sở `data/history/ohlc1m/<HĐ>/<ngày>.parquet` ⇒ ghi nến sở thay (cột `source` =
  `history`), không ghép nửa nọ nửa kia;
- `data/bars/extra/<ngày>.parquet`: bar các HĐ ghi thêm (`recorder.also_record`, ngày trước roll) — tách khỏi file trên
  (11/12/2026: trước đây gộp chung ⇒ số bar/ngày nhảy 241 → 346–396 từ 02/12);
- `data/validation/<ngày>.json`: báo cáo dạng máy đọc.
Tham chiếu tự tìm (`recorder/reference.py`): bar = `data/imported/<ngày>.parquet` nếu có, không thì nến sở; giá tham chiếu
= secdef DNSE `basicPrice` của ngày, không thì giá đóng cửa phiên trước (nến sở). `--ref-price` / `--reference` ghi đè.
Mã thoát: 0 = không vấn đề, 1 = có vấn đề (xem dòng "!"), 2 = không có dữ liệu.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backtest.engine import load_bars_parquet  # noqa: E402
from core import contracts  # noqa: E402
from core.calendar import TradingCalendar  # noqa: E402
from core.clock import SessionSchedule  # noqa: E402
from core.settings import Settings, load_settings  # noqa: E402
from recorder.reference import history_bars_path, reference_bars_path, reference_price  # noqa: E402
from recorder.validate import DayReport, validate_day, write_bars  # noqa: E402
from utils.atomic_io import write_json_atomic  # noqa: E402


def gap_seconds_for(day: date, settings: Settings, calendar: TradingCalendar) -> float:
    """Ngưỡng khoảng trống của ngày: `recorder.expiry_gap_seconds` vào ngày đáo hạn (HĐ bot theo dõi hôm đó là HĐ tháng xa,
    thưa lệnh), còn lại `recorder.gap_seconds`. Thiếu cấu hình ⇒ 5 s như trước."""
    normal = float(settings.get("recorder.gap_seconds", 5.0) or 5.0)
    expiry = settings.get("recorder.expiry_gap_seconds", None)
    if expiry is not None and contracts.is_expiry_day(day, calendar):
        return float(expiry)
    return normal


def run(day: date, settings: Settings, ref_price: Optional[float] = None,
        reference: Optional[Path] = None, gap_seconds: Optional[float] = None,
        calendar: Optional[TradingCalendar] = None) -> tuple[int, DayReport]:
    data = settings.path("paths.data_dir")
    cal = calendar or TradingCalendar.default()
    # HĐ bot giao dịch ngày đó = HĐ được kiểm chất lượng; HĐ khác (ghi thêm ngày trước roll) chỉ dựng bar
    primary_symbol = contracts.trading_contract(day, cal, int(settings.require("contract.roll_days_before_expiry")))
    sched = SessionSchedule.from_mapping(settings.get("session", {}))
    segments = [(datetime.combine(day, sched.continuous_am_start), datetime.combine(day, sched.lunch_start)),
                (datetime.combine(day, sched.continuous_pm_start), datetime.combine(day, sched.atc_start))]
    if ref_price is not None:
        ref_src: Optional[str] = "--ref-price (nhập tay)"
    else:
        ref_price, ref_src = reference_price(data, primary_symbol, day, cal, session_close=sched.close)
    ref_path = reference or reference_bars_path(data, primary_symbol, day)
    ref_bars = load_bars_parquet(ref_path, purpose="ops")[0] if ref_path is not None and Path(ref_path).exists() else None
    primary = settings.get("feeds.primary", "dnse")
    rep = validate_day(data / "raw" / day.isoformat(), segments=segments,
                       tick_size=float(settings.require("contract.tick_size_points")),
                       gap_seconds=gap_seconds if gap_seconds is not None else gap_seconds_for(day, settings, cal),
                       divergence_ticks=float(settings.require("feeds.feed_divergence_ticks")),
                       stale_seconds=float(settings.require("feeds.feed_stale_seconds")),
                       ref_price=ref_price,
                       daily_limit_pct=float(settings.get("contract.daily_limit_pct", 7.0)),
                       reference_bars=ref_bars, bars_source=primary, primary_symbol=primary_symbol,
                       volume_gap_alert_contracts=float(settings.get("recorder.volume_gap_alert_contracts", 0) or 0),
                       volume_gap_alert_frac=float(settings.get("recorder.volume_gap_alert_frac", 0.0) or 0.0))
    rep.ref_price_source = ref_src
    if ref_price is None:
        rep.notes.append(f"Không tìm được giá tham chiếu: {ref_src}")
    if ref_bars is None:
        rep.notes.append(f"Không có bar tham chiếu (data/imported lẫn nến sở {primary_symbol} ngày {day}) ⇒ bỏ qua so OHLC")
    else:
        rep.reference_path = str(ref_path)
    if not rep.sources:
        return 2, rep
    src = primary if primary in rep.bars else sorted(rep.bars)[0]
    rep.bars_written = _write_day_bars(rep, data, day, src, primary_symbol)
    write_json_atomic(rep.to_dict(), data / "validation" / f"{day.isoformat()}.json")
    return (1 if rep.issues else 0), rep


def _write_day_bars(rep: DayReport, data: Path, day: date, src: str, primary_symbol: str) -> dict:
    """Ghi bar HĐ chính vào `bars/<ngày>`, HĐ ghi thêm vào `bars/extra/<ngày>`; recorder hụt dữ liệu ⇒ nến sở."""
    bars = rep.bars.get(src, [])
    main = [b for b in bars if b.symbol == primary_symbol]
    extra = [b for b in bars if b.symbol != primary_symbol]
    label = src
    hist_path = history_bars_path(data, primary_symbol, day)
    if (src in rep.incomplete or not main) and hist_path.exists():
        hist = [b for b in load_bars_parquet(hist_path, purpose="ops")[0] if b.symbol == primary_symbol]
        if len(hist) < len(main):            # nến sở tải giữa phiên (chưa đủ ngày) ⇒ không thay
            rep.notes.append(f"nến sở {hist_path.name} chỉ {len(hist)} nến < {len(main)} nến recorder ⇒ giữ recorder")
        elif hist:
            rep.notes.append(f"{src} hụt dữ liệu ⇒ bars/{day}.parquet lấy {len(hist)} nến sở ({hist_path.name}) "
                             f"thay {len(main)} nến recorder")
            main, label = hist, "history"
    elif src in rep.incomplete:
        rep.notes.append(f"{src} hụt dữ liệu, chưa có nến sở {primary_symbol} ngày {day} ⇒ tạm ghi nến recorder; "
                         "scripts/download_today.py kiểm định lại khi tải xong")
    out: dict = {"source": label, "bars": len(main), "extra_bars": len(extra)}
    if main:
        out["path"] = str(write_bars(main, data / "bars", day, source=label))
    else:
        rep.issues.append(f"không có bar nào của {primary_symbol} ⇒ không ghi bars/{day}.parquet")
    extra_path = data / "bars" / "extra" / f"{day.isoformat()}.parquet"
    if extra:
        out["extra_path"] = str(write_bars(extra, extra_path.parent, day, source=src))
    elif extra_path.exists():
        extra_path.unlink()                      # bản cũ do chính script này ghi, nay không còn HĐ phụ
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Kiểm định dữ liệu tick một ngày")
    ap.add_argument("day", help="YYYY-MM-DD")
    ap.add_argument("--ref-price", type=float, help="giá tham chiếu của sở (kiểm biên độ)")
    ap.add_argument("--reference", type=Path, help="Parquet bar tham chiếu (mặc định data/imported/<ngày>)")
    ap.add_argument("--gap-seconds", type=float, default=None,
                    help="mặc định recorder.gap_seconds (ngày đáo hạn: recorder.expiry_gap_seconds)")
    args = ap.parse_args(argv)
    code, rep = run(date.fromisoformat(args.day), load_settings(), args.ref_price, args.reference,
                    args.gap_seconds)
    print(rep.summary())
    return code


if __name__ == "__main__":
    raise SystemExit(main())
