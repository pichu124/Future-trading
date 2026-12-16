"""Gộp/đọc tick cả ngày không được nổ RAM (sự cố 16/12/2026) — viết TRƯỚC khi sửa.

16/12/2026: 1,5 triệu tick trong 3.218 part ⇒ `compact_day` và `validate_day` đều MemoryError trên laptop
vì bản cũ dựng một dict Python cho MỖI dòng (≈ 1,1–1,3 KB/tick, đo được ≈ 1,7–1,9 GB cho 1,5 triệu tick).
Bản mới phải:
1. cho kết quả Y HỆT bản cũ (cùng tập dòng sau khử trùng theo (session, rx_seq), bản xuất hiện TRƯỚC thắng —
   ticks.parquet trước rồi part theo tên — cùng thứ tự (ts, recv_ts, session, rx_seq));
2. gộp hoàn toàn bằng thao tác cột, không dựng đối tượng Python theo dòng;
3. `load_ticks(..., symbol=)` chỉ dựng Tick cho HĐ được hỏi.
"""
import random
import tracemalloc
from datetime import datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from core.models import Tick
from recorder.tick_recorder import SCHEMA, compact_day, load_ticks, part_files
from utils.atomic_io import write_table_atomic

T0 = datetime(2026, 12, 16, 9, 0, 0)
FIELDS = ("symbol", "ts", "last", "last_qty", "bid", "ask", "bid_qty", "ask_qty", "total_volume", "source", "seq")


# ------------------------------------------------------------- bản tham chiếu (thuật toán cũ) ----

def reference_rows(day_dir: Path) -> list[dict]:
    """Thuật toán trước 16/12/2026, giữ nguyên để so: dict theo dòng, bản thấy trước thắng, sort Python."""
    files = ([day_dir / "ticks.parquet"] if (day_dir / "ticks.parquet").exists() else []) + part_files(day_dir)
    seen, rows = set(), []
    for f in files:
        for r in pq.read_table(f, schema=SCHEMA).to_pylist():
            key = (r["session"], r["rx_seq"])
            if key not in seen:
                seen.add(key)
                rows.append(r)
    rows.sort(key=lambda r: (r["ts"], r["recv_ts"], r["session"], r["rx_seq"]))
    return rows


def _row(rnd, session, rx, ts=None, **kw):
    ts = ts or T0 + timedelta(milliseconds=rnd.randint(0, 3_600_000))
    trade = rnd.random() < 0.4
    r = dict(symbol=rnd.choice(["VN30F2612", "VN30F2612", "VN30F2701"]), ts=ts,
             last=round(1900 + rnd.random() * 20, 1) if trade else None,
             last_qty=rnd.randint(1, 30) if trade else None,
             bid=None if rnd.random() < 0.05 else 1900.0, ask=None if rnd.random() < 0.05 else 1900.1,
             bid_qty=rnd.randint(1, 99), ask_qty=rnd.randint(1, 99), total_volume=rx * 3,
             source=rnd.choice(["dnse", "dnse", "ssi"]), seq=rnd.choice([None, rx]),
             recv_ts=ts + timedelta(milliseconds=rnd.choice([0, 0, 15])), session=session, rx_seq=rx)
    r.update(kw)
    return r


def _write(path: Path, rows: list[dict]) -> None:
    write_table_atomic(pa.Table.from_pylist(rows, schema=SCHEMA), path)


@pytest.fixture
def messy_day(tmp_path) -> Path:
    """Hai phiên ghi, bản gộp cũ + part chồng lấn (gộp bị ngắt), ts trùng nhau, None rải rác,
    và một khoá (session, rx_seq) bị ghi hai lần với NỘI DUNG KHÁC ⇒ bản trong ticks.parquet phải thắng."""
    rnd = random.Random(16122026)
    d = tmp_path / "raw" / "2026-12-16"
    same_ts = T0 + timedelta(seconds=77)
    s1 = [_row(rnd, "S1", i, ts=same_ts if i % 50 == 0 else None) for i in range(1, 2001)]
    s2 = [_row(rnd, "S2", i, ts=same_ts if i % 70 == 0 else None) for i in range(1, 1201)]
    compacted = s1[:1500] + s2[:300]
    _write(d / "ticks.parquet", compacted)
    conflicting = dict(s1[10], last=1.0, symbol="VN30F2612")            # cùng khoá S1/11, khác nội dung
    for i, chunk in enumerate([s1[1400:1700] + [conflicting], s1[1700:], s2[250:800], s2[800:]]):
        _write(d / f"part-X-{i + 1:06d}.parquet", chunk)
    _write(d / "part-X-000099.parquet", s1[1650:1750])                   # part trùng part
    return d


# ------------------------------------------------------------- 1. y hệt bản cũ ----

class TestSameResultAsBefore:
    def test_load_ticks_matches_reference(self, messy_day):
        want = [Tick(**{k: r[k] for k in FIELDS}) for r in reference_rows(messy_day)]
        assert len(want) == 3200
        assert load_ticks(messy_day) == want

    def test_compacted_file_matches_reference(self, messy_day):
        want = reference_rows(messy_day)
        assert compact_day(messy_day) == len(want)
        assert part_files(messy_day) == []
        got = pq.read_table(messy_day / "ticks.parquet")
        assert got.schema.equals(SCHEMA)
        assert got.to_pylist() == want

    def test_first_seen_copy_wins_on_conflicting_duplicate(self, messy_day):
        mine = [r for r in pq.read_table(messy_day / "ticks.parquet").to_pylist()
                if (r["session"], r["rx_seq"]) == ("S1", 11)]
        compact_day(messy_day)
        after = [r for r in pq.read_table(messy_day / "ticks.parquet").to_pylist()
                 if (r["session"], r["rx_seq"]) == ("S1", 11)]
        assert after == mine and after[0]["last"] != 1.0

    def test_compact_twice_is_stable(self, messy_day):
        compact_day(messy_day)
        first = pq.read_table(messy_day / "ticks.parquet").to_pylist()
        assert compact_day(messy_day) == len(first)
        assert pq.read_table(messy_day / "ticks.parquet").to_pylist() == first

    def test_empty_or_missing_day(self, tmp_path):
        d = tmp_path / "raw" / "2026-12-16"
        assert load_ticks(d) == [] and compact_day(d) == 0
        d.mkdir(parents=True)
        assert load_ticks(d) == [] and compact_day(d) == 0
        assert not (d / "ticks.parquet").exists()


# ------------------------------------------------------------- 2. lọc theo HĐ ----

class TestSymbolFilter:
    def test_symbol_filter_equals_filtering_after(self, messy_day):
        everything = load_ticks(messy_day)
        for sym in ("VN30F2612", "VN30F2701"):
            assert load_ticks(messy_day, symbol=sym) == [t for t in everything if t.symbol == sym]
        assert load_ticks(messy_day, symbol="VN30F2703") == []


# ------------------------------------------------------------- 3. RAM ----

def _big_day(tmp_path, n=120_000, parts=60) -> Path:
    """Dựng thẳng bằng cột (nhanh) — mỗi part n/parts dòng, một phiên, hai HĐ."""
    d = tmp_path / "raw" / "2026-12-16"
    per = n // parts
    for p in range(parts):
        rx = list(range(p * per + 1, (p + 1) * per + 1))
        ts = [T0 + timedelta(microseconds=13_000 * i) for i in rx]
        cols = {
            "symbol": ["VN30F2612" if i % 10 else "VN30F2701" for i in rx], "ts": ts,
            "last": [1900.0 + (i % 7) / 10 if i % 3 == 0 else None for i in rx],
            "last_qty": [i % 20 + 1 if i % 3 == 0 else None for i in rx],
            "bid": [1900.0] * per, "ask": [1900.1] * per, "bid_qty": [10] * per, "ask_qty": [12] * per,
            "total_volume": rx, "source": ["dnse"] * per, "seq": rx,
            "recv_ts": [t + timedelta(milliseconds=30) for t in ts], "session": ["S1"] * per, "rx_seq": rx}
        write_table_atomic(pa.table(cols, schema=SCHEMA), d / f"part-S1-{p + 1:06d}.parquet")
    return d


def _python_peak(fn) -> tuple[object, int]:
    tracemalloc.start()
    try:
        out = fn()
        return out, tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


class TestMemory:
    """tracemalloc đo bộ nhớ đối tượng Python (Arrow cấp phát riêng, nhỏ hơn nhiều: ~100 B/dòng).
    Bản cũ: ≈ 1.000 B/dòng khi gộp (dict theo dòng) — bản mới chỉ còn mảng numpy theo cột."""

    def test_compact_builds_no_per_row_python_objects(self, tmp_path):
        d = _big_day(tmp_path)
        n, peak = _python_peak(lambda: compact_day(d))
        assert n == 120_000
        # còn lại chỉ là vài mảng numpy int64 theo cột (khử trùng/sắp xếp) ≈ 60 B/dòng
        assert peak / n < 150, f"{peak / n:.0f} B/dòng"          # bản cũ ≈ 1.000+

    def test_load_ticks_per_tick_cost_is_bounded(self, tmp_path):
        d = _big_day(tmp_path)
        ticks, peak = _python_peak(lambda: load_ticks(d))
        assert len(ticks) == 120_000
        assert peak / len(ticks) < 500, f"{peak / len(ticks):.0f} B/tick"   # bản cũ ≈ 1.100+

    def test_symbol_filter_only_pays_for_that_symbol(self, tmp_path):
        d = _big_day(tmp_path)
        ticks, peak = _python_peak(lambda: load_ticks(d, symbol="VN30F2701"))
        assert len(ticks) == 12_000
        assert peak / 120_000 < 80, f"{peak / 120_000:.0f} B/dòng của cả ngày"


# ------------------------------------------------------------- 4. đường lui khi khoá null ----

class TestFallback:
    def test_numpy_and_arrow_paths_agree(self, messy_day):
        import recorder.tick_recorder as mod
        files = [messy_day / "ticks.parquet"] + part_files(messy_day)
        t = pa.concat_tables([pq.read_table(f, schema=SCHEMA) for f in files])
        fast = mod._dedup_sort_numpy(t["ts"], t["recv_ts"], t["session"], t["rx_seq"])
        slow = mod._dedup_sort_arrow(t).to_pylist()
        assert list(fast) == slow

    def test_null_keys_do_not_crash(self, tmp_path):
        """Recorder không ghi khoá null, nhưng file lạ trong thư mục ngày không được làm sập gộp cuối ngày."""
        rnd = random.Random(1)
        d = tmp_path / "raw" / "2026-12-16"
        rows = [_row(rnd, "S1", i) for i in range(1, 6)]
        rows[2] = dict(rows[2], ts=None)
        _write(d / "part-S1-000001.parquet", rows)
        _write(d / "part-S1-000002.parquet", rows[:2])                   # trùng
        assert compact_day(d) == 5
        got = pq.read_table(d / "ticks.parquet").to_pylist()
        assert got[-1]["ts"] is None and sorted(r["rx_seq"] for r in got) == [1, 2, 3, 4, 5]
