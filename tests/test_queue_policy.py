"""P1 — chọn lệnh thị trường / giới hạn theo mất cân bằng hàng chờ (`backtest/queue_policy.py`), luật chốt 03/12/2026."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd
import pytest

from backtest import queue_policy as P
from backtest.cost_audit import AuditConfig, DayBook

DAY = date(2026, 12, 1)
TICK = 0.1
CFG = AuditConfig(tick_size=TICK, latency_s=1.0, timeouts=(30,), entry_from=time(9, 15), entry_until=time(9, 16))


def T(hhmmss, day=DAY):
    return datetime.combine(day, time.fromisoformat(hhmmss))


def q(t, bid, ask, bq=5, aq=5, day=DAY):
    return dict(ts=T(t, day), last=None, last_qty=None, bid=bid, ask=ask, bid_qty=bq, ask_qty=aq)


def tr(t, price, qty, day=DAY):
    return dict(ts=T(t, day), last=price, last_qty=qty, bid=None, ask=None, bid_qty=None, ask_qty=None)


def frame(rows, symbol="VN30F2612", source="dnse"):
    df = pd.DataFrame(rows, columns=["ts", "last", "last_qty", "bid", "ask", "bid_qty", "ask_qty"])
    df["symbol"], df["source"], df["session"] = symbol, source, "s1"
    df["rx_seq"] = np.arange(len(df))
    df["recv_ts"] = df["ts"]
    df["total_volume"], df["seq"] = None, None
    return df


def book(rows):
    return DayBook.from_frame(frame(rows), TICK)


SEG = [(T("09:00:00"), T("11:30:00")), (T("13:00:00"), T("14:30:00"))]


# --------------------------------------------------------------- luật chọn ----

def test_imbalance():
    assert P.imbalance((1300.0, 1300.1, 9, 1)) == pytest.approx(0.8)
    assert P.imbalance((1300.0, 1300.1, None, 1)) is None
    assert P.imbalance((1300.0, 1300.1, 0, 0)) is None


def test_choose_order_type_by_side_adjusted_imbalance():
    assert P.choose(+1, 0.5) == "market" and P.choose(+1, 0.2) == "limit"
    assert P.choose(-1, -0.5) == "market" and P.choose(-1, 0.5) == "limit"
    assert P.choose(+1, 1 / 3) == "market"                                              # đúng ngưỡng ⇒ thị trường


# --------------------------------------------------------------- một ngày ----

def test_evaluate_day_policy_picks_market_when_own_queue_heavy():
    rows = [q("09:14:50", 1300.0, 1300.1, bq=9, aq=1),
            q("09:15:03", 1300.1, 1300.2, bq=5, aq=5),                                 # mid lên 1 bước
            tr("09:15:04", 1300.2, 2)]                                                  # xuyên giá bán ban đầu
    r = P.evaluate_day(book(rows), DAY, SEG, CFG)
    by = {d["side"]: d for d in r["decisions"]}
    buy, sell = by[1], by[-1]
    assert buy["si"] == pytest.approx(0.8) and buy["policy"] == pytest.approx(buy["market"])
    assert buy["market"] == pytest.approx(0.05)                                         # ask lúc tới sàn − mid lúc t
    assert buy["filled"] is False and buy["limit"] == pytest.approx(1300.2 - 1300.05)  # lỡ rồi đuổi đắt
    assert sell["si"] == pytest.approx(-0.8) and sell["policy"] == pytest.approx(sell["limit"])
    assert sell["filled"] is True and sell["limit"] == pytest.approx(-0.05)            # bán ở ask: được nửa spread
    assert buy["mid10"] == pytest.approx(1.0) and sell["mid10"] == pytest.approx(-1.0)  # bước giá, theo chiều lệnh


def test_evaluate_day_skips_unknown_queue():
    rows = [q("09:14:50", 1300.0, 1300.1, bq=None, aq=3)]
    r = P.evaluate_day(book(rows), DAY, SEG, CFG)
    assert r["decisions"] == [] and r["skipped"] == 2


# --------------------------------------------------------------- kiểm định / kết luận ----

def test_sign_flip_p():
    assert P.sign_flip_p([1.0, 1.0, 1.0]) == pytest.approx(1 / 8)                       # chính xác khi ít ngày
    assert P.sign_flip_p([0.1 + 0.01 * i for i in range(25)]) < 0.001
    assert P.sign_flip_p([1.0, -1.0] * 12) > 0.3


def test_decide_rule():
    assert P.decide(19, 0.05, 0.001, seen=False) == P.NOT_ENOUGH
    assert P.decide(30, 0.05, 0.001, seen=True) == P.SEEN_DATA
    assert P.decide(20, 0.05, 0.001, seen=False) == P.POLICY_CHEAPER
    assert P.decide(20, 0.05, 0.05, seen=False) == P.KEEP_LIMIT
    assert P.decide(20, -0.01, 0.001, seen=False) == P.KEEP_LIMIT


def _day(d, diffs, si=0.5):
    return {"day": d, "skipped": 0,
            "decisions": [{"side": 1, "si": si, "market": 0.1, "limit": 0.06 + x, "policy": 0.06, "filled": True,
                           "mid10": 0.0, "mid30": 0.0} for x in diffs]}


def test_summarize_pools_by_day_and_buckets():
    days = [_day(date(2026, 12, 1) + timedelta(days=i), [0.01, 0.03]) for i in range(20)]
    s = P.summarize(days)
    assert s["n_days"] == 20 and s["n_decisions"] == 40
    assert s["diff_mean"] == pytest.approx(0.02) and s["p"] < 0.001
    assert s["verdict"] == P.POLICY_CHEAPER
    assert len(s["buckets"]) == 5 and sum(b["n"] for b in s["buckets"]) == 40
    assert s["means"]["market"] == pytest.approx(0.1)


def test_summarize_flags_seen_days():
    days = [_day(date(2026, 11, 20), [0.02])] + [_day(date(2026, 12, 1) + timedelta(days=i), [0.02]) for i in range(25)]
    assert P.summarize(days)["verdict"] == P.SEEN_DATA


# --------------------------------------------------------------- CLI ----

def _write_day(root, d, symbol):
    import pyarrow as pa
    import pyarrow.parquet as pq
    from recorder.tick_recorder import SCHEMA
    rng = np.random.default_rng(d.toordinal())
    rows, mid, t = [], 13000, T("09:00:00", d)
    while t < T("10:30:00", d):
        if rng.random() < 0.5:
            mid += int(rng.choice([-1, 1]))
        bid = mid / 10.0
        rows.append(dict(ts=t, last=None, last_qty=None, bid=bid, ask=round(bid + 0.1, 1),
                         bid_qty=int(rng.integers(1, 9)), ask_qty=int(rng.integers(1, 9))))
        px = bid if rng.random() < 0.5 else round(bid + 0.1, 1)
        rows.append(dict(ts=t + timedelta(seconds=1), last=px, last_qty=int(rng.integers(1, 4)), bid=None, ask=None,
                         bid_qty=None, ask_qty=None))
        t += timedelta(seconds=2)
    df = frame(rows, symbol=symbol)
    out = root / d.isoformat()
    out.mkdir(parents=True, exist_ok=True)
    cols = [f.name for f in SCHEMA]
    pq.write_table(pa.Table.from_pandas(df[cols], schema=SCHEMA, preserve_index=False), out / "ticks.parquet")


def _symbol(d):
    from core.clock import FakeClock, MarketClock
    from core.settings import load_settings
    return MarketClock.from_settings(load_settings(), clock=FakeClock(datetime(2000, 1, 3))).trading_contract(d)


def test_cli_runs_skips_expiry_day_and_reports(tmp_path, capsys):
    for d in (date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 17)):                 # 17/12 = ngày đáo hạn F2612
        _write_day(tmp_path, d, _symbol(d))
    assert P.main(["--raw", str(tmp_path), "--from", "2026-12-01", "--to", "2026-12-18"]) == 0
    out = capsys.readouterr().out
    assert "2026-12-17" in out and "đáo hạn" in out
    assert "2 phiên" in out and "KẾT LUẬN" in out and P.NOT_ENOUGH in out


def test_cli_marks_seen_data(tmp_path, capsys):
    _write_day(tmp_path, date(2026, 11, 20), _symbol(date(2026, 11, 20)))
    assert P.main(["--raw", str(tmp_path), "--from", "2026-11-20", "--to", "2026-11-20"]) == 0
    assert P.SEEN_DATA in capsys.readouterr().out


def test_cli_no_data(tmp_path, capsys):
    assert P.main(["--raw", str(tmp_path), "--from", "2026-12-01", "--to", "2026-12-05"]) == 2


def test_cli_without_dates_stops_at_the_last_day_p1_may_read(tmp_path, capsys, monkeypatch):
    class Later(date):
        @classmethod
        def today(cls):
            return cls(2027, 4, 2)
    for d in (date(2027, 3, 31), date(2027, 4, 1)):                                        # 01/04/2027: phiên mới, P1 không được đọc
        _write_day(tmp_path, d, _symbol(d))
    monkeypatch.setattr(P, "date", Later)
    assert P.main(["--raw", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "1 phiên" in out and "2027-03-31" in out and "2027-04-01" not in out


def test_cli_after_the_window_of_p1_says_so(tmp_path, capsys, monkeypatch):
    """Từ 01/04/2027, `--from` mà thiếu `--to`: khoảng ngày bị cắt thành ngược, máy từng báo như thể recorder mất dữ liệu."""
    class Later(date):
        @classmethod
        def today(cls):
            return cls(2027, 4, 5)
    monkeypatch.setattr(P, "date", Later)
    assert P.main(["--raw", str(tmp_path), "--from", "2027-04-01"]) == 2
    out = capsys.readouterr().out
    assert "niêm phong" in out and "2027-03-31" in out and "không có dữ liệu" not in out


def test_cli_refuses_a_sealed_day_in_one_line_and_opens_nothing(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(P, "load_day", lambda *a, **k: pytest.fail("đã mở tick"))
    for d in ("2027-03-31", "2027-04-01"):
        (tmp_path / d).mkdir()
    assert P.main(["--raw", str(tmp_path), "--from", "2027-03-31", "--to", "2027-04-01"]) == 2
    out = capsys.readouterr().out.strip()
    assert out.startswith("❌") and "\n" not in out and "2027-04-01" in out and "2026-03-25 → 2027-03-31" in out
