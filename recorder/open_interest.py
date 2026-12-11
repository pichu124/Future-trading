"""Chụp OI (open interest — số HĐ mở) HĐTL VN30 từ DNSE `GET /price/{KRX}/secdef?boardId=G1` (11/12/2026).

Vì sao: không connector nào (SSI/Finhay/DNSE MCP) có OI; secdef DNSE trả `openInterestQuantity` (fixture thật
09/11/2026, docs/broker_notes.md). Gói dữ liệu regime shadow đã CHỐT (research/log.md 19/11/2026) ⇒ OI chỉ được GHI
LẠI ở đây cho thí nghiệm sau, không đưa vào gói đang chạy.

- Chỉ đọc. `get(path, params)` là client GET ký HMAC có sẵn (`scripts.download_history.HistoryClient.get`).
- Chụp mọi HĐ niêm yết (F1M/F2M/F1Q/F2Q) của ngày chụp. Khuôn lạ ⇒ `SecdefShapeError`, không đoán field.
  Một HĐ lỗi không chặn HĐ khác nhưng được báo.
- Ghi `<data_dir>/open_interest/YYYY-MM-DD.parquet` (ngày chụp, giờ VN) bằng tmp-rồi-tráo; chụp nhiều lần trong
  ngày ⇒ nối thêm, khử trùng theo (symbol, fetched_at).
- ❓ OI lúc chụp thuộc phiên nào (cập nhật trong phiên, cuối phiên hay tối/sáng hôm sau) chưa kiểm ⇒ lưu kèm
  `basic_price` (đổi khi sang phiên mới), `source_time` (trường `time` của secdef) và JSON thô để đối chiếu sau.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Optional

import pyarrow as pa
import pyarrow.parquet as pq

from core import contracts
from core.calendar import TradingCalendar
from recorder.tick_recorder import assert_not_in_sync_folder
from utils.atomic_io import write_table_atomic

log = logging.getLogger(__name__)
log.addHandler(logging.NullHandler())

SUBDIR = "open_interest"
SCHEMA = pa.schema([
    ("date", pa.date32()),
    ("fetched_at", pa.timestamp("us")),
    ("label", pa.string()),
    ("symbol", pa.string()),
    ("contract", pa.string()),
    ("open_interest", pa.int64()),
    ("basic_price", pa.float64()),
    ("source_time", pa.string()),
    ("raw", pa.string()),
])

Getter = Callable[[str, dict], Any]


class SecdefShapeError(ValueError):
    """Response secdef khác khuôn đã kiểm (docs/broker_notes.md) ⇒ không ghi."""


def _oi(v: Any) -> int:
    if isinstance(v, bool) or v is None:
        raise SecdefShapeError(f"openInterestQuantity không hợp lệ: {v!r}")
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise SecdefShapeError(f"openInterestQuantity không phải số: {v!r}") from None
    if f != int(f) or f < 0:
        raise SecdefShapeError(f"openInterestQuantity phải là số nguyên ≥ 0: {v!r}")
    return int(f)


def parse_secdef(body: Any, krx: str) -> dict:
    """secdef ⇒ một dòng OI. Khuôn đã kiểm: DANH SÁCH một phần tử có `symbol`, `openInterestQuantity`, `basicPrice`."""
    if not isinstance(body, list) or len(body) != 1 or not isinstance(body[0], dict):
        raise SecdefShapeError(f"secdef {krx}: mong DANH SÁCH một phần tử, nhận {type(body).__name__} "
                               f"(dài {len(body) if isinstance(body, list) else '-'})")
    row = body[0]
    sym = str(row.get("symbol") or "").strip().upper()
    if sym != krx:
        raise SecdefShapeError(f"secdef hỏi {krx} nhưng trả {sym or '(trống)'}")
    basic = row.get("basicPrice")
    try:
        basic_f = float(basic) if basic is not None else None
    except (TypeError, ValueError):
        basic_f = None
    return {"symbol": sym, "contract": contracts.symbol_contract(sym), "open_interest": _oi(row.get("openInterestQuantity")),
            "basic_price": basic_f, "source_time": None if row.get("time") is None else str(row.get("time")),
            "raw": json.dumps(row, ensure_ascii=False, sort_keys=True)}


def snapshot(get: Getter, d: date, calendar: TradingCalendar, fetched_at: datetime) -> tuple[list[dict], list[str]]:
    """Hỏi secdef mọi HĐ niêm yết ngày `d`. Trả (dòng, lỗi) — lỗi là chuỗi đọc được, mỗi HĐ hỏng một chuỗi."""
    rows: list[dict] = []
    errors: list[str] = []
    for label, name in contracts.listed_contracts(d, calendar).items():
        krx = contracts.krx_symbol(*contracts.contract_ym(name))
        try:
            r = parse_secdef(get(f"/price/{krx}/secdef", {"boardId": "G1"}), krx)
        except Exception as exc:                                    # một HĐ hỏng không chặn HĐ khác
            errors.append(f"{krx} ({name}): {type(exc).__name__}: {str(exc)[:160]}")
            continue
        rows.append({"date": d, "fetched_at": fetched_at, "label": label, **r})
    return rows, errors


def write_snapshot(data_dir: Path | str, rows: list[dict]) -> Optional[Path]:
    """Nối `rows` vào file ngày (ngày chụp) — khử trùng (symbol, fetched_at), sắp theo thời điểm chụp."""
    if not rows:
        return None
    root = Path(data_dir)
    assert_not_in_sync_folder(root)
    days = {r["date"] for r in rows}
    if len(days) != 1:
        raise ValueError(f"một lần ghi chỉ một ngày, nhận {sorted(days)}")
    out = root / SUBDIR / f"{days.pop():%Y-%m-%d}.parquet"
    old = pq.read_table(out, schema=SCHEMA).to_pylist() if out.exists() else []
    merged: dict[tuple, dict] = {}
    for r in old + [{k: r.get(k) for k in SCHEMA.names} for r in rows]:
        merged[(r["symbol"], r["fetched_at"])] = r
    table = pa.Table.from_pylist(sorted(merged.values(), key=lambda r: (r["fetched_at"], r["symbol"])), schema=SCHEMA)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_table_atomic(table, out)
    return out


def record(get: Getter, data_dir: Path | str, d: date, calendar: TradingCalendar,
           fetched_at: datetime) -> Optional[str]:
    """Chụp + ghi một lần. Ổn ⇒ None; có vấn đề ⇒ chuỗi mô tả (để báo Telegram), không văng."""
    rows, errors = snapshot(get, d, calendar, fetched_at)
    problems = list(errors)
    try:
        path = write_snapshot(data_dir, rows)
        if path:
            log.info("OI: ghi %d HĐ vào %s", len(rows), path)
    except Exception as exc:
        problems.append(f"ghi file lỗi: {type(exc).__name__}: {str(exc)[:160]}")
    return ("OI lỗi: " + "; ".join(problems)) if problems else None
