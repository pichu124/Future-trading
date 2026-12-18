"""`recorder/open_interest.py` — chụp OI (open interest) HĐTL VN30 từ DNSE secdef mỗi ngày. Viết TRƯỚC khi implement.

Bối cảnh (11/12/2026): không connector nào có OI; DNSE `GET /price/{KRX}/secdef` (boardId G1) trả `openInterestQuantity`
(fixture thật 09/11/2026). Gói regime shadow đã CHỐT ⇒ OI chỉ GHI LẠI để dùng cho thí nghiệm sau.

- Chỉ đọc, ký HMAC qua client GET có sẵn (`HistoryClient.get`). Không đoán field: khuôn lạ ⇒ lỗi rõ ràng, không ghi.
- Chụp mọi HĐ niêm yết (F1M/F2M/F1Q/F2Q) của ngày chụp; một HĐ lỗi không chặn HĐ khác, nhưng báo lỗi.
- File `<data_dir>/open_interest/YYYY-MM-DD.parquet` (ngày chụp, giờ VN), ghi tmp-rồi-tráo; chạy nhiều lần trong ngày
  ⇒ nối thêm, khử trùng theo (symbol, fetched_at). Lưu kèm `basic_price`, `time` của secdef và JSON thô vì chưa chắc
  OI lúc 15:30 là của phiên nào (❓ docs/broker_notes.md).
"""
import json
from datetime import date, datetime
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from core import contracts
from core.calendar import TradingCalendar
from recorder import open_interest as OI

CAL = TradingCalendar.from_dates([])
REAL = json.loads((Path(__file__).parent / "fixtures" / "dnse_real_20261109.json").read_text(encoding="utf-8"))
D = date(2026, 12, 11)
AT = datetime(2026, 12, 11, 15, 31, 2)


def secdef(krx, oi=12345, basic=1770.0):
    row = dict(REAL["secdef"][0])
    row.update(symbol=krx, openInterestQuantity=oi, basicPrice=basic, time="2026-12-11 15:30:59.100")
    return [row]


class FakeGet:
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, path, params):
        self.calls.append((path, params))
        krx = path.split("/")[2]
        a = self.answers.get(krx)
        if isinstance(a, Exception):
            raise a
        return a if a is not None else secdef(krx)


# ------------------------------------------------------------------ parse ----

def test_parse_real_fixture():
    r = OI.parse_secdef(REAL["secdef"], "41I1GB000")
    assert r["symbol"] == "41I1GB000" and r["contract"] == "VN30F2611"
    assert r["open_interest"] == 34889 and r["basic_price"] == 1828.0
    assert r["source_time"] == "2026-11-09 19:58:48.828"
    assert json.loads(r["raw"])["openInterestQuantity"] == 34889


@pytest.mark.parametrize("body, why", [
    ([], "rỗng"),
    ({"symbol": "41I1GB000"}, "không phải danh sách"),
    (secdef("41I1GC000"), "mã khác"),
    ([{**REAL["secdef"][0], "openInterestQuantity": None}], "thiếu OI"),
    ([{**REAL["secdef"][0], "openInterestQuantity": -1}], "OI âm"),
    ([{**REAL["secdef"][0], "openInterestQuantity": "abc"}], "OI không phải số"),
    ([{**REAL["secdef"][0], "openInterestQuantity": 1.5}], "OI không nguyên"),
])
def test_parse_rejects_unexpected_shape(body, why):
    with pytest.raises(OI.SecdefShapeError):
        OI.parse_secdef(body, "41I1GB000")


def test_parse_accepts_numeric_string():
    body = [{**REAL["secdef"][0], "openInterestQuantity": "34889"}]
    assert OI.parse_secdef(body, "41I1GB000")["open_interest"] == 34889


# --------------------------------------------------------------- snapshot ----

def test_snapshot_asks_every_listed_contract_with_board_g1():
    get = FakeGet({})
    rows, errors = OI.snapshot(get, D, CAL, AT)
    want = [contracts.krx_symbol(*contracts.contract_ym(n)) for n in contracts.listed_contracts(D, CAL).values()]
    assert [p for p, _ in get.calls] == [f"/price/{k}/secdef" for k in want]
    assert all(params == {"boardId": "G1"} for _, params in get.calls)
    assert errors == []
    assert [r["symbol"] for r in rows] == want
    assert [r["label"] for r in rows] == list(contracts.listed_contracts(D, CAL))
    assert all(r["fetched_at"] == AT and r["date"] == D for r in rows)


def test_snapshot_one_contract_failing_keeps_others_and_reports():
    labels = contracts.listed_contracts(D, CAL)
    f2m = contracts.krx_symbol(*contracts.contract_ym(labels["VN30F2M"]))
    f1q = contracts.krx_symbol(*contracts.contract_ym(labels["VN30F1Q"]))
    rows, errors = OI.snapshot(FakeGet({f2m: RuntimeError("HTTP 404"), f1q: []}), D, CAL, AT)
    assert len(rows) == 2 and f2m not in {r["symbol"] for r in rows}
    assert len(errors) == 2
    assert any(f2m in e and "404" in e for e in errors) and any(f1q in e for e in errors)


# 18/12/2026 (sau đáo hạn F2612): VN30F2702 niêm yết phiên đầu, secdef 08:00 trả openInterestQuantity = None
# (chưa có phiên nào ⇒ chưa có OI). Không phải khuôn lạ ⇒ bỏ qua có log, không báo lỗi; HĐ cũ thiếu OI vẫn là lỗi.
D_NEW = date(2026, 12, 18)
AT_NEW = datetime(2026, 12, 18, 8, 15, 3)


def test_snapshot_new_listing_without_oi_is_skipped_not_error():
    new = contracts.krx_symbol(*contracts.contract_ym("VN30F2702"))
    assert "VN30F2702" not in contracts.listed_contracts(date(2026, 12, 17), CAL).values()
    rows, errors = OI.snapshot(FakeGet({new: secdef(new, oi=None)}), D_NEW, CAL, AT_NEW)
    assert errors == []
    assert new not in {r["symbol"] for r in rows} and len(rows) == 3


def test_snapshot_existing_contract_without_oi_is_still_error():
    old = contracts.krx_symbol(*contracts.contract_ym("VN30F2701"))
    rows, errors = OI.snapshot(FakeGet({old: secdef(old, oi=None)}), D_NEW, CAL, AT_NEW)
    assert len(errors) == 1 and old in errors[0] and len(rows) == 3


def test_snapshot_new_listing_with_wrong_shape_is_still_error():
    new = contracts.krx_symbol(*contracts.contract_ym("VN30F2702"))
    rows, errors = OI.snapshot(FakeGet({new: []}), D_NEW, CAL, AT_NEW)
    assert len(errors) == 1 and new in errors[0]


# ------------------------------------------------------------------ write ----

def test_write_creates_day_file_and_appends_dedup(tmp_path):
    rows, _ = OI.snapshot(FakeGet({}), D, CAL, AT)
    p = OI.write_snapshot(tmp_path, rows)
    assert p == tmp_path / "open_interest" / "2026-12-11.parquet"
    assert pq.read_table(p).num_rows == 4
    OI.write_snapshot(tmp_path, rows)                              # chạy lại cùng lần chụp ⇒ không nhân đôi
    assert pq.read_table(p).num_rows == 4
    later, _ = OI.snapshot(FakeGet({}), D, CAL, datetime(2026, 12, 11, 19, 0))
    OI.write_snapshot(tmp_path, later)                             # lần chụp khác ⇒ nối thêm
    t = pq.read_table(p).to_pylist()
    assert len(t) == 8 and t == sorted(t, key=lambda r: (r["fetched_at"], r["symbol"]))
    assert not list((tmp_path / "open_interest").glob("*.tmp*"))   # không sót file tạm


def test_write_nothing_returns_none(tmp_path):
    assert OI.write_snapshot(tmp_path, []) is None
    assert not (tmp_path / "open_interest").exists()


def test_write_refuses_sync_folder(tmp_path):
    rows, _ = OI.snapshot(FakeGet({}), D, CAL, AT)
    with pytest.raises(ValueError):
        OI.write_snapshot(tmp_path / "Dropbox" / "data", rows)


# -------------------------------------------------------------- record (1 lần) ----

def test_record_ok_returns_none(tmp_path):
    assert OI.record(FakeGet({}), tmp_path, D, CAL, AT) is None
    assert (tmp_path / "open_interest" / "2026-12-11.parquet").exists()


def test_record_reports_partial_failure_but_writes_rest(tmp_path):
    f1m = contracts.krx_symbol(*contracts.contract_ym(contracts.listed_contracts(D, CAL)["VN30F1M"]))
    why = OI.record(FakeGet({f1m: RuntimeError("timeout")}), tmp_path, D, CAL, AT)
    assert why and "OI" in why and f1m in why
    assert pq.read_table(tmp_path / "open_interest" / "2026-12-11.parquet").num_rows == 3


def test_record_write_error_is_reported_not_raised(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(OI, "write_table_atomic", boom)
    why = OI.record(FakeGet({}), tmp_path, D, CAL, AT)
    assert why and "disk full" in why


# --- gán OI theo phiên (11/12/2026): secdef cập nhật ~15:25 sau phiên ⇒ `time` 08:00 = OI cuối phiên trước ---------
from datetime import time as _t  # noqa: E402

CLOSE = _t(14, 45)
CAL_H = TradingCalendar.from_dates([date(2026, 12, 14)])   # giả lập: thứ Hai 14/12 nghỉ


@pytest.mark.parametrize("src, want", [
    ("2026-12-11 15:25:47.120", date(2026, 12, 11)),       # sau phiên ⇒ chính ngày đó
    ("2026-12-11 08:00:06", date(2026, 12, 10)),           # sáng ⇒ phiên trước
    ("2026-12-11 14:45:00", date(2026, 12, 11)),           # đúng giờ đóng cửa
    ("2026-12-11T10:00:00", date(2026, 12, 10)),           # trong phiên ⇒ chưa phải OI cuối phiên này
    ("2026-12-12 09:00:00", date(2026, 12, 11)),           # thứ Bảy ⇒ thứ Sáu
    ("2026-12-15 08:00:00", date(2026, 12, 11)),           # sáng sau ngày nghỉ thứ Hai ⇒ thứ Sáu
    ("2026-12-14 16:00:00", date(2026, 12, 11)),           # ngày nghỉ, kể cả sau 14:45
])
def test_session_of(src, want):
    assert OI.session_of(src, CAL_H, CLOSE) == want


@pytest.mark.parametrize("src", [None, "", "không phải giờ", "15:25:47"])
def test_session_of_unparseable_is_none(src):
    assert OI.session_of(src, CAL_H, CLOSE) is None


def _rows(d, at, src, ois):
    return [{"date": d, "fetched_at": at, "label": f"L{i}", "symbol": s, "contract": contracts.symbol_contract(s),
             "open_interest": v, "basic_price": 1.0, "source_time": src, "raw": "{}"} for i, (s, v) in enumerate(ois.items())]


def test_daily_oi_merges_files_by_source_time(tmp_path):
    a, b = "41I1GC000", "41I1H1000"
    OI.write_snapshot(tmp_path, _rows(date(2026, 12, 11), datetime(2026, 12, 11, 8, 15), "2026-12-11 08:00:06",
                                      {a: 31451, b: 2597}))
    OI.write_snapshot(tmp_path, _rows(date(2026, 12, 11), datetime(2026, 12, 11, 15, 31), "2026-12-11 15:25:47",
                                      {a: 30556, b: 3168}))
    OI.write_snapshot(tmp_path, _rows(date(2026, 12, 12), datetime(2026, 12, 12, 8, 15), "2026-12-12 08:00:05",
                                      {a: 30556, b: 3168}))
    got = {(r["session"], r["symbol"]): r for r in OI.daily_oi(tmp_path, CAL, CLOSE)}
    assert got[(date(2026, 12, 10), a)]["open_interest"] == 31451
    r = got[(date(2026, 12, 11), a)]
    assert (r["open_interest"], r["n_snapshots"], r["conflict"]) == (30556, 2, False)
    assert r["contract"] == contracts.symbol_contract(a)
    assert len(got) == 4


def test_daily_oi_flags_conflict_and_keeps_latest(tmp_path):
    a = "41I1GC000"
    OI.write_snapshot(tmp_path, _rows(date(2026, 12, 11), datetime(2026, 12, 11, 15, 31), "2026-12-11 15:25:47", {a: 30556}))
    OI.write_snapshot(tmp_path, _rows(date(2026, 12, 12), datetime(2026, 12, 12, 8, 15), "2026-12-12 08:00:05", {a: 30600}))
    (r,) = OI.daily_oi(tmp_path, CAL, CLOSE)
    assert (r["session"], r["open_interest"], r["conflict"], r["values"]) == (date(2026, 12, 11), 30600, True, [30556, 30600])


def test_daily_oi_skips_unparseable_source_time_and_empty_dir(tmp_path):
    assert OI.daily_oi(tmp_path, CAL, CLOSE) == []
    OI.write_snapshot(tmp_path, _rows(date(2026, 12, 11), datetime(2026, 12, 11, 8, 15), None, {"41I1GC000": 1}))
    assert OI.daily_oi(tmp_path, CAL, CLOSE) == []


def test_check_session_missing_and_conflict():
    p = date(2026, 12, 10)
    rows = [{"session": p, "symbol": "41I1GC000", "contract": "VN30F2612", "open_interest": 1, "values": [1, 2],
             "conflict": True, "n_snapshots": 2}]
    probs = OI.check_session(rows, p, ["41I1GC000", "41I1H1000"])
    assert any("41I1H1000" in x and "thiếu" in x for x in probs)
    assert any("VN30F2612" in x and "lệch" in x for x in probs)
    rows[0]["conflict"] = False
    assert OI.check_session(rows, p, ["41I1GC000"]) == []


# ------------------------------------------------------ expected_symbols ----
# Kiểm thật 18/12/2026: secdef VN30F2612 (đáo hạn 17/12) cập nhật lúc 16:14 ngày đáo hạn với openInterestQuantity = None
# (đã thanh toán), lúc 15:30 vẫn là bản 08:00 ⇒ OI cuối phiên đáo hạn của HĐ đáo hạn không bao giờ chụp được.

def test_expected_symbols_skip_contract_expiring_that_session():
    got = OI.expected_symbols(date(2026, 12, 17), CAL)
    krx = lambda n: contracts.krx_symbol(*contracts.contract_ym(n))
    assert got == [krx("VN30F2701"), krx("VN30F2703"), krx("VN30F2706")]


def test_expected_symbols_normal_day_is_every_listed_contract():
    want = [contracts.krx_symbol(*contracts.contract_ym(n)) for n in contracts.listed_contracts(D, CAL).values()]
    assert OI.expected_symbols(D, CAL) == want
