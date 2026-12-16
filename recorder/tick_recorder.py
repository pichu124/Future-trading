"""Ghi tick (kèm giá tốt nhất bid/ask — "snapshot sổ lệnh" mức 1) ra Parquet theo ngày.

Bố cục: `<data_dir>/raw/YYYY-MM-DD/`
- `part-<session>-<n>.parquet`: mỗi lần flush (mỗi `flush_seconds` hoặc khi đệm đầy) ghi MỘT
  file MỚI bằng tmp-rồi-tráo (`utils.atomic_io`). Không bao giờ ghi đè/ghi nối file đã có ⇒
  crash chỉ mất phần còn trong RAM, không có file hỏng. Ghi lỗi ⇒ giữ nguyên đệm, thử lại sau.
- `ticks.parquet`: bản gộp cuối ngày (`compact_day`). Gộp = đọc bản gộp cũ + mọi part, khử
  trùng theo id ghi (`session`, `rx_seq`), ghi nguyên tử, RỒI mới xoá part ⇒ crash giữa chừng
  chỉ để lại part thừa, lần gộp/đọc sau tự loại trùng.

Khử trùng theo id ghi chứ không theo nội dung: hai lần khớp giống hệt nhau là hai sự kiện thật.
Mỗi dòng có `recv_ts` (giờ bot nhận) bên cạnh `ts` (giờ sàn) để đo độ trễ feed.

Thư mục dữ liệu KHÔNG được nằm trong thư mục đồng bộ (Dropbox/OneDrive/…) — CLAUDE.md mục 3b.
"""
from __future__ import annotations

import asyncio
import dataclasses
import logging
import os
import socket
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from core.clock import Clock
from core.models import Tick
from utils.atomic_io import write_table_atomic

log = logging.getLogger(__name__)
log.addHandler(logging.NullHandler())

COMPACT_NAME = "ticks.parquet"
SYNC_FOLDER_MARKERS = ("dropbox", "onedrive", "google drive", "googledrive", "icloud")

SCHEMA = pa.schema([
    ("symbol", pa.string()),
    ("ts", pa.timestamp("us")),
    ("last", pa.float64()),
    ("last_qty", pa.int64()),
    ("bid", pa.float64()),
    ("ask", pa.float64()),
    ("bid_qty", pa.int64()),
    ("ask_qty", pa.int64()),
    ("total_volume", pa.int64()),
    ("source", pa.string()),
    ("seq", pa.int64()),
    ("recv_ts", pa.timestamp("us")),
    ("session", pa.string()),
    ("rx_seq", pa.int64()),
])
_TICK_FIELDS = ("symbol", "ts", "last", "last_qty", "bid", "ask", "bid_qty", "ask_qty",
                "total_volume", "source", "seq")
# `_to_ticks` dựng Tick theo vị trí ⇒ thứ tự trường phải khớp dataclass
assert tuple(f.name for f in dataclasses.fields(Tick)) == _TICK_FIELDS, "Tick đổi trường — sửa _TICK_FIELDS"


def assert_not_in_sync_folder(path: Path) -> None:
    low = str(path).replace("\\", "/").lower()
    for marker in SYNC_FOLDER_MARKERS:
        if marker in low:
            raise ValueError(f"Thư mục dữ liệu {path} nằm trong thư mục đồng bộ ({marker}) — "
                             "đặt paths.data_dir ra ngoài (CLAUDE.md mục 3b)")


def part_files(day_dir: Path) -> list[Path]:
    return sorted(Path(day_dir).glob("part-*.parquet"))


_SORT_KEYS = [("ts", "ascending"), ("recv_ts", "ascending"), ("session", "ascending"), ("rx_seq", "ascending")]
_LOAD_BATCH_ROWS = 65_536


def _read_table(day_dir: Path) -> tuple[pa.Table, list[Path]]:
    """Mọi dòng đã lưu của một ngày dưới dạng bảng Arrow: khử trùng theo (session, rx_seq) — bản xuất hiện
    TRƯỚC thắng (ticks.parquet trước, rồi part theo tên) — và sắp theo (ts, recv_ts, session, rx_seq).

    Toàn bộ là thao tác cột (≈ 100 B/dòng). Bản cũ dựng một dict Python cho mỗi dòng (≈ 1 KB/dòng) và
    MemoryError ngày 16/12/2026 với 1,5 triệu tick.
    """
    d = Path(day_dir)
    parts = part_files(d)
    files = ([d / COMPACT_NAME] if (d / COMPACT_NAME).exists() else []) + parts
    if not files:
        return SCHEMA.empty_table(), parts
    table = pa.concat_tables([pq.read_table(f, schema=SCHEMA) for f in files])
    if table.num_rows == 0:
        return table, parts
    keys = [table[k] for k in ("ts", "recv_ts", "session", "rx_seq")]
    order = _dedup_sort_numpy(*keys) if not any(k.null_count for k in keys) else _dedup_sort_arrow(table)
    return table.take(pa.array(order)).combine_chunks(), parts


def _dedup_sort_numpy(ts: pa.ChunkedArray, recv_ts: pa.ChunkedArray, session: pa.ChunkedArray,
                      rx_seq: pa.ChunkedArray):
    """Chỉ số dòng cần giữ, đã theo thứ tự (ts, recv_ts, session, rx_seq). Khoá không null.
    `session` (chuỗi) ⇒ mã nguyên cùng thứ tự với chuỗi (vài giá trị/ngày) để khỏi băm/sắp chuỗi theo dòng."""
    enc = pc.dictionary_encode(session).combine_chunks()
    names = enc.dictionary.to_pylist()
    rank = np.empty(len(names), dtype=np.int64)
    rank[sorted(range(len(names)), key=names.__getitem__)] = np.arange(len(names))
    code = rank[enc.indices.to_numpy()]
    rx = rx_seq.to_numpy()
    n = len(rx)
    # khử trùng: sắp theo (session, rx_seq, vị trí) ⇒ dòng đầu mỗi khoá là bản xuất hiện TRƯỚC
    by_key = np.lexsort((np.arange(n), rx, code))
    k_code, k_rx = code[by_key], rx[by_key]
    first = np.ones(n, dtype=bool)
    first[1:] = (k_code[1:] != k_code[:-1]) | (k_rx[1:] != k_rx[:-1])
    keep = by_key[first]
    del by_key, k_code, k_rx, first
    t = ts.to_numpy()[keep].view(np.int64)
    r = recv_ts.to_numpy()[keep].view(np.int64)
    return keep[np.lexsort((rx[keep], code[keep], r, t))]


def _dedup_sort_arrow(table: pa.Table) -> pa.Array:
    """Đường lui khi khoá có null (recorder không ghi ra, nhưng file lạ không được làm sập): thuần Arrow."""
    idx = pa.array(range(table.num_rows), type=pa.int64())
    first = (pa.table({"session": table["session"], "rx_seq": table["rx_seq"], "_i": idx})
             .group_by(["session", "rx_seq"], use_threads=False).aggregate([("_i", "min")]))["_i_min"]
    kept = table.take(first)
    return pc.take(first, pc.sort_indices(kept, sort_keys=_SORT_KEYS))


# cột nhiều giá trị khác nhau: dùng chung đối tượng không lợi gì
_NO_INTERN = frozenset({"ts", "total_volume", "seq"})


def _column_values(name: str, col: pa.ChunkedArray) -> list:
    """Cột ít giá trị (symbol, source, giá, KL) ⇒ mọi dòng cùng giá trị dùng chung MỘT đối tượng Python
    (≈ −25 % RAM mỗi Tick so với `to_pylist()` thẳng)."""
    if name in _NO_INTERN:
        return col.to_pylist()
    enc = pc.dictionary_encode(col).combine_chunks()
    vals = enc.dictionary.to_pylist()
    return [None if i is None else vals[i] for i in enc.indices.to_pylist()]


def _to_ticks(table: pa.Table) -> list[Tick]:
    out: list[Tick] = []
    for start in range(0, table.num_rows, _LOAD_BATCH_ROWS):
        chunk = table.slice(start, _LOAD_BATCH_ROWS)
        cols = [_column_values(k, chunk[k]) for k in _TICK_FIELDS]
        out.extend(Tick(*vals) for vals in zip(*cols))
    return out


def load_ticks(day_dir: Path, symbol: Optional[str] = None) -> list[Tick]:
    """Mọi tick đã lưu của một ngày (bản gộp + part chưa gộp), theo thời gian, không trùng.
    `symbol` ⇒ chỉ dựng Tick cho hợp đồng đó (lọc trên bảng, trước khi tạo đối tượng Python)."""
    table, _ = _read_table(day_dir)
    if symbol is not None:
        table = table.filter(pc.equal(table["symbol"], symbol))
    return _to_ticks(table)


def day_symbols(day_dir: Path) -> list[str]:
    """Các hợp đồng có trong dữ liệu đã lưu của ngày (đọc riêng cột symbol)."""
    d = Path(day_dir)
    files = ([d / COMPACT_NAME] if (d / COMPACT_NAME).exists() else []) + part_files(d)
    syms: set[str] = set()
    for f in files:
        syms.update(s for s in pc.unique(pq.read_table(f, columns=["symbol"])["symbol"]).to_pylist() if s is not None)
    return sorted(syms)


def _remove_parts(parts: list[Path]) -> None:
    for p in parts:
        try:
            p.unlink()
        except FileNotFoundError:
            pass


def compact_day(day_dir: Path) -> int:
    """Gộp part vào ticks.parquet (idempotent). Trả số dòng sau gộp."""
    table, parts = _read_table(day_dir)
    if table.num_rows == 0:
        return 0
    write_table_atomic(table, Path(day_dir) / COMPACT_NAME)
    _remove_parts(parts)
    return table.num_rows


class TickRecorder:
    def __init__(self, data_dir: Path, clock: Clock, *, session_id: Optional[str] = None,
                 flush_seconds: float = 5.0, max_buffer_rows: int = 5000):
        self.data_dir = Path(data_dir)
        assert_not_in_sync_folder(self.data_dir)
        if flush_seconds <= 0 or max_buffer_rows <= 0:
            raise ValueError("flush_seconds và max_buffer_rows phải > 0")
        self.clock = clock
        self.session_id = session_id or (
            f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}").replace("-", "_")
        self.flush_seconds = flush_seconds
        self.max_buffer_rows = max_buffer_rows
        self._buffer: list[dict] = []
        self._rx_seq = 0
        self._part_seq = 0
        self._closed = False
        self._wake: Optional[asyncio.Event] = None
        self._stats: Counter = Counter()
        self._by_source: Counter = Counter()
        self._last_flush_at: Optional[datetime] = None
        self._days: set = set()

    @classmethod
    def from_settings(cls, settings, clock: Clock, **kw) -> "TickRecorder":
        return cls(settings.path("paths.data_dir"), clock,
                   flush_seconds=float(settings.require("recorder.flush_seconds")),
                   max_buffer_rows=int(settings.require("recorder.max_buffer_rows")), **kw)

    @property
    def buffered(self) -> int:
        return len(self._buffer)

    def day_dir(self, d=None) -> Path:
        d = d or self.clock.now().date()
        return self.data_dir / "raw" / d.isoformat()

    # ------------------------------------------------------------------ ghi ----

    def add(self, tick: Tick) -> None:
        """Nhận một tick (gọi được từ callback đồng bộ của feed)."""
        self._rx_seq += 1
        row = {k: getattr(tick, k) for k in _TICK_FIELDS}
        row.update(recv_ts=self.clock.now(), session=self.session_id, rx_seq=self._rx_seq)
        self._buffer.append(row)
        self._by_source[tick.source or "?"] += 1
        if len(self._buffer) >= self.max_buffer_rows:
            self.flush()

    def flush(self) -> int:
        """Ghi đệm ra một part mới. Lỗi ⇒ ném lại, đệm GIỮ NGUYÊN."""
        if not self._buffer:
            return 0
        rows = self._buffer
        day = self.day_dir()
        path = day / f"part-{self.session_id}-{self._part_seq + 1:06d}.parquet"
        try:
            write_table_atomic(pa.Table.from_pylist(rows, schema=SCHEMA), path)
        except Exception:
            self._stats["write_errors"] += 1
            log.exception("recorder: ghi %s thất bại — giữ %d dòng trong RAM", path.name, len(rows))
            raise
        self._part_seq += 1
        self._buffer = []
        self._stats["rows_written"] += len(rows)
        self._stats["parts_written"] += 1
        self._last_flush_at = self.clock.now()
        self._days.add(day)
        return len(rows)

    async def run_flusher(self) -> None:
        """Flush mỗi `flush_seconds` tới khi `close()`. Lỗi ghi chỉ log, lần sau thử lại."""
        self._wake = asyncio.Event()
        while not self._closed:
            try:
                await asyncio.wait_for(self._wake.wait(), self.flush_seconds)
            except asyncio.TimeoutError:
                pass
            if self._closed:
                break
            try:
                self.flush()
            except Exception:
                pass

    async def close(self, compact: bool = True) -> None:
        """Flush lần cuối và (mặc định) gộp các ngày đã ghi."""
        self._closed = True
        if self._wake is not None:
            self._wake.set()
        self.flush()
        if compact:
            for d in sorted(self._days | {self.day_dir()}):
                if d.exists():
                    n = compact_day(d)
                    log.info("recorder: gộp %s → %d dòng", d.name, n)

    def stats(self) -> dict:
        return {"session": self.session_id, "buffered": len(self._buffer),
                "rows_written": self._stats["rows_written"],
                "parts_written": self._stats["parts_written"],
                "write_errors": self._stats["write_errors"],
                "by_source": dict(self._by_source), "last_flush_at": self._last_flush_at}
