"""Kiểm toán chi phí khớp lệnh từ dữ liệu recorder (`backtest/cost_audit.py`) — viết TRƯỚC khi implement.

Đo, trên tick + giá tốt nhất mà recorder ghi (`data/raw/YYYY-MM-DD/`), chi phí THỰC của một chiều giao dịch 1 HĐ so với
giả định của backtest (trượt 1 bước + nửa spread làm tròn 1 bước = 0,2 điểm mỗi chiều):
- spread theo thời gian (tỉ lệ thời gian spread = 1, 2, ≥ 3 bước), độ sâu ở giá tốt nhất, theo khung giờ;
- lệnh thị trường ra quyết định lúc t, tới sàn lúc t + độ trễ: thiếu hụt = giá khớp − mid lúc t (lấy dấu theo chiều);
- lệnh giới hạn đặt ở giá tốt nhất CÙNG phía lúc tới sàn, xếp sau toàn bộ khối lượng đang chờ ở mức đó (không tính huỷ
  phía trước ⇒ bi quan); khớp khi có giao dịch XUYÊN giá, hoặc tổng khối lượng giao dịch ĐÚNG giá vượt quá hàng chờ
  phía trước; hết T giây chưa khớp ⇒ đuổi bằng lệnh thị trường. Thiếu hụt tính so với mid lúc ra quyết định.
- giao dịch thật: nửa spread hiệu dụng |giá khớp − mid|, tỉ lệ khớp ở giá bán / giá mua / giữa.
"""
import os
import re
import subprocess
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from backtest.cost_audit import (NOTE, AuditConfig, DayBook, audit_day, decision_times, limit_then_market, load_day,
                                 main, market_now, quote_shift, render, spread_profile, summarize, trade_stats)

DAY = date(2026, 11, 17)
SYM = "VN30F2611"
TICK = 0.1


def T(hhmmss, day=DAY):
    return datetime.combine(day, time.fromisoformat(hhmmss))


def ts_ns(dt):
    return pd.Timestamp(dt).value


def q(t, bid, ask, bq=5, aq=5):
    return dict(ts=T(t), last=None, last_qty=None, bid=bid, ask=ask, bid_qty=bq, ask_qty=aq)


def tr(t, price, qty, bid=None, ask=None):
    return dict(ts=T(t), last=price, last_qty=qty, bid=bid, ask=ask, bid_qty=None, ask_qty=None)


def frame(rows, symbol=SYM, source="dnse", session="s1"):
    cols = ["ts", "last", "last_qty", "bid", "ask", "bid_qty", "ask_qty"]
    df = pd.DataFrame(rows, columns=cols)
    df["symbol"], df["source"], df["session"] = symbol, source, session
    df["rx_seq"] = np.arange(len(df))
    df["recv_ts"] = df["ts"]
    df["total_volume"], df["seq"] = None, None
    return df


def book(rows):
    return DayBook.from_frame(frame(rows), TICK)


SEG = [(T("09:00:00"), T("11:30:00")), (T("13:00:00"), T("14:30:00"))]


# ---------------------------------------------------------------- sổ lệnh ----
def test_quote_at_is_last_valid_quote_at_or_before():
    b = book([q("09:00:00", 1300.0, 1300.1), q("09:00:10", 1300.1, 1300.2), q("09:00:20", 1300.2, 1300.2),
              q("09:00:30", 1300.3, 1300.2)])
    assert b.quote_at(ts_ns(T("08:59:59"))) is None
    assert b.quote_at(ts_ns(T("09:00:05")))[:2] == (1300.0, 1300.1)
    assert b.quote_at(ts_ns(T("09:00:10")))[:2] == (1300.1, 1300.2)          # đúng thời điểm ⇒ báo giá đó
    assert b.quote_at(ts_ns(T("09:00:40")))[:2] == (1300.1, 1300.2)          # khoá (bid = ask) và chéo bị bỏ


def test_trades_and_quotes_are_split():
    b = book([q("09:00:00", 1300.0, 1300.1), tr("09:00:01", 1300.1, 2, 1300.0, 1300.1)])
    assert len(b.trade_ns) == 1 and b.trade_px[0] == 13001 and b.trade_qty[0] == 2   # giá theo số bước
    assert len(b.quote_ns) == 1 and (b.trade_bid[0], b.trade_ask[0]) == (1300.0, 1300.1)      # báo giá tick khớp mang theo không phải tin mới


# ---------------------------------------------------------------- spread ----
def test_spread_profile_is_time_weighted_and_clipped_to_segments():
    rows = [q("08:59:00", 1300.0, 1300.2),                                     # trước phiên: mang vào đầu đoạn
            q("09:01:00", 1300.0, 1300.1),
            q("09:02:00", 1300.0, 1300.3)]
    seg = [(T("09:00:00"), T("09:03:00"))]
    p = spread_profile(book(rows), seg, TICK)
    assert p["seconds"] == pytest.approx(180)
    assert p["frac"] == {1: pytest.approx(1 / 3), 2: pytest.approx(1 / 3), 3: pytest.approx(1 / 3)}
    assert p["mean_half_spread"] == pytest.approx((0.1 + 0.05 + 0.15) / 3)
    assert p["min_depth_median"] == 5


def test_spread_profile_buckets_by_time_of_day():
    rows = [q("09:00:00", 1300.0, 1300.1), q("09:15:00", 1300.0, 1300.2), q("09:30:00", 1300.0, 1300.1)]
    p = spread_profile(book(rows), [(T("09:00:00"), T("09:45:00"))], TICK,
                       buckets=[(time(9, 0), time(9, 15)), (time(9, 15), time(9, 30)), (time(9, 30), time(9, 45))])
    assert [b["mean_half_spread"] for b in p["buckets"]] == pytest.approx([0.05, 0.1, 0.05])


def test_spread_profile_empty_without_quotes():
    p = spread_profile(book([tr("09:00:01", 1300.0, 1)]), SEG, TICK)
    assert p["seconds"] == 0 and p["mean_half_spread"] is None


# ------------------------------------------------------- thời điểm quyết định ----
def test_decision_times_are_minute_starts_inside_window_with_room():
    cfg = AuditConfig(tick_size=TICK, latency_s=0.3, timeouts=(10, 30, 60), entry_from=time(9, 15),
                      entry_until=time(14, 15))
    ts = decision_times(DAY, SEG, cfg)
    assert ts[0] == T("09:15:00") and T("09:14:00") not in ts
    assert T("11:28:00") in ts and T("11:29:00") not in ts                   # 11:29 + 0,3 s + 60 s ≥ 11:30
    assert T("13:00:00") in ts and T("12:00:00") not in ts                    # nghỉ trưa
    assert ts[-1] == T("14:14:00")                                            # vào trước 14:15
    assert len(ts) == len(set(ts)) and ts == sorted(ts)


# ------------------------------------------------------------ lệnh thị trường ----
CFG = AuditConfig(tick_size=TICK, latency_s=1.0, timeouts=(10,), entry_from=time(9, 0), entry_until=time(14, 15))


def test_market_now_uses_quote_on_arrival_and_mid_at_decision():
    b = book([q("09:00:00", 1300.0, 1300.1), q("09:00:00.500000", 1300.1, 1300.2)])
    t = ts_ns(T("09:00:00"))
    assert market_now(b, t, +1, CFG) == pytest.approx(1300.2 - 1300.05)       # mua ở ask lúc tới sàn
    assert market_now(b, t, -1, CFG) == pytest.approx(-(1300.1 - 1300.05))    # bán ở bid (giá đi có lợi ⇒ âm)
    assert market_now(book([]), t, +1, CFG) is None


# ------------------------------------------------------------ lệnh giới hạn ----
def lim(rows, side, cfg=CFG):
    return limit_then_market(book(rows), ts_ns(T("09:00:00")), side, cfg)


def test_limit_fills_on_trade_through():
    rows = [q("09:00:00", 1300.0, 1300.1, bq=50), tr("09:00:05", 1299.9, 1)]
    r = lim(rows, +1)[10]
    assert r["filled"] and r["shortfall"] == pytest.approx(1300.0 - 1300.05)  # khớp ở bid: được nửa spread
    assert r["fill_s"] == pytest.approx(5.0)


def test_limit_queue_must_be_exceeded_by_trades_at_price():
    base = [q("09:00:00", 1300.0, 1300.1, bq=5)]
    assert lim(base + [tr("09:00:03", 1300.0, 3), tr("09:00:04", 1300.0, 2)], +1)[10]["filled"] is False  # đúng 5
    r = lim(base + [tr("09:00:03", 1300.0, 3), tr("09:00:04", 1300.0, 3)], +1)[10]
    assert r["filled"] and r["fill_s"] == pytest.approx(4.0)


def test_limit_ignores_trades_before_arrival_and_after_timeout():
    rows = [q("09:00:00", 1300.0, 1300.1, bq=1), tr("09:00:00.500000", 1299.9, 5),   # trước khi tới sàn (độ trễ 1 s)
            tr("09:00:11.500000", 1299.9, 5)]                                         # sau 1 + 10 s
    assert lim(rows, +1)[10]["filled"] is False


def test_limit_unfilled_chases_at_market_after_timeout():
    rows = [q("09:00:00", 1300.0, 1300.1), tr("09:00:03", 1300.1, 9),
            q("09:00:08", 1300.2, 1300.3)]                                    # giá chạy lên, không quay lại
    r = lim(rows, +1)[10]
    assert r["filled"] is False and r["fill_s"] is None
    assert r["shortfall"] == pytest.approx(1300.3 - 1300.05)                   # đuổi ở ask lúc t + 1 + 10 + 1 s


def test_limit_sell_side_is_symmetric():
    rows = [q("09:00:00", 1300.0, 1300.1, aq=2), tr("09:00:04", 1300.1, 3)]
    r = lim(rows, -1)[10]
    assert r["filled"] and r["shortfall"] == pytest.approx(-(1300.1 - 1300.05))
    rows = [q("09:00:00", 1300.0, 1300.1, aq=2), tr("09:00:04", 1300.2, 1)]   # xuyên giá phía trên
    assert lim(rows, -1)[10]["filled"]
    rows = [q("09:00:00", 1300.0, 1300.1, aq=2), tr("09:00:04", 1300.0, 9)]   # khớp ở bid không chạm lệnh bán ở ask
    assert lim(rows, -1)[10]["filled"] is False


def test_limit_unknown_queue_fills_only_on_trade_through():
    rows = [q("09:00:00", 1300.0, 1300.1, bq=None), tr("09:00:03", 1300.0, 999)]
    assert lim(rows, +1)[10]["filled"] is False
    rows = [q("09:00:00", 1300.0, 1300.1, bq=None), tr("09:00:03", 1299.9, 1)]
    assert lim(rows, +1)[10]["filled"] is True


def test_limit_several_timeouts_share_one_order():
    cfg = AuditConfig(tick_size=TICK, latency_s=1.0, timeouts=(10, 30), entry_from=time(9, 0),
                      entry_until=time(14, 15))
    rows = [q("09:00:00", 1300.0, 1300.1), tr("09:00:20", 1299.9, 1)]
    r = limit_then_market(book(rows), ts_ns(T("09:00:00")), +1, cfg)
    assert r[10]["filled"] is False and r[30]["filled"] is True and r[30]["fill_s"] == pytest.approx(20.0)


def test_limit_none_without_quote():
    assert limit_then_market(book([]), ts_ns(T("09:00:00")), +1, CFG) is None


# ------------------------------------------------------------- giao dịch ----
def test_trade_stats_effective_half_spread_and_side():
    rows = [tr("09:00:01", 1300.1, 1, 1300.0, 1300.1), tr("09:00:02", 1300.0, 3, 1300.0, 1300.1),
            tr("09:00:03", 1300.05, 1, 1300.0, 1300.1), tr("09:00:04", 1300.0, 1)]     # dòng cuối không có báo giá
    s = trade_stats(book(rows), SEG, TICK)
    assert s["n"] == 3 and s["frac_at_ask"] == pytest.approx(1 / 3) and s["frac_at_bid"] == pytest.approx(1 / 3)
    assert s["mean_eff_half_spread"] == pytest.approx((0.05 + 0.05 + 0.0) / 3)
    assert s["qty_weighted_eff_half_spread"] == pytest.approx((0.05 + 0.15 + 0.0) / 5)


# ------------------------------------------------------------- một ngày ----
def day_rows():
    rng = np.random.default_rng(1)
    rows, mid = [], 13000                        # đơn vị bước
    t = T("09:00:00")
    while t < T("10:30:00"):
        if rng.random() < 0.5:
            mid += int(rng.choice([-1, 1]))
        bid = mid / 10.0
        rows.append(dict(ts=t, last=None, last_qty=None, bid=bid, ask=round(bid + 0.1, 1), bid_qty=3, ask_qty=3))
        px = bid if rng.random() < 0.5 else round(bid + 0.1, 1)
        rows.append(dict(ts=t + timedelta(seconds=1), last=px, last_qty=int(rng.integers(1, 4)), bid=bid,
                         ask=round(bid + 0.1, 1), bid_qty=None, ask_qty=None))
        t += timedelta(seconds=2)
    return rows


def test_audit_day_collects_both_sides_at_each_decision():
    cfg = AuditConfig(tick_size=TICK, latency_s=0.3, timeouts=(10, 30), entry_from=time(9, 15),
                      entry_until=time(10, 0))
    r = audit_day(book(day_rows()), DAY, [(T("09:00:00"), T("10:30:00"))], cfg)
    assert r["n_decisions"] == 45 * 2
    assert r["market"]["mean"] == pytest.approx(0.05, abs=1e-9)               # spread luôn 1 bước ⇒ nửa spread
    for T_ in (10, 30):
        assert 0 <= r["limit"][T_]["fill_rate"] <= 1
    assert r["spread"]["frac"][1] == pytest.approx(1.0)


def test_summarize_pools_days_and_uses_day_level_standard_error():
    d1 = {"day": DAY, "n_decisions": 2, "market": {"values": [0.05, 0.05], "mean": 0.05},
          "limit": {10: {"values": [-0.05, 0.15], "fills": [True, False], "mean": 0.05, "fill_rate": 0.5}},
          "spread": {"seconds": 100.0, "frac": {1: 1.0}, "mean_half_spread": 0.05, "min_depth_median": 3},
          "trades": {"n": 10, "mean_eff_half_spread": 0.05, "qty_weighted_eff_half_spread": 0.05,
                     "frac_at_ask": 0.5, "frac_at_bid": 0.5}}
    d2 = {"day": DAY + timedelta(days=1), "n_decisions": 2, "market": {"values": [0.15, 0.15], "mean": 0.15},
          "limit": {10: {"values": [0.25, 0.25], "fills": [False, False], "mean": 0.25, "fill_rate": 0.0}},
          "spread": {"seconds": 300.0, "frac": {1: 0.5, 2: 0.5}, "mean_half_spread": 0.075, "min_depth_median": 1},
          "trades": {"n": 30, "mean_eff_half_spread": 0.1, "qty_weighted_eff_half_spread": 0.1,
                     "frac_at_ask": 0.4, "frac_at_bid": 0.6}}
    s = summarize([d1, d2], fees_round_trip=0.467, assumed_side=0.2)
    assert s["n_days"] == 2
    assert s["market"]["mean"] == pytest.approx(0.10)
    assert s["market"]["se"] == pytest.approx(0.05)                           # sd(0,05; 0,15)/√2 (ddof=1)
    assert s["limit"][10]["mean"] == pytest.approx(0.15) and s["limit"][10]["fill_rate"] == pytest.approx(0.25)
    assert s["spread"]["frac"][1] == pytest.approx((100 + 150) / 400)         # gộp theo thời gian
    assert s["round_trip"]["market"] == pytest.approx(0.467 + 2 * 0.10)
    assert s["round_trip"]["assumed"] == pytest.approx(0.467 + 2 * 0.2)
    assert s["best_policy"] == "market"


def test_render_has_the_comparison_a_person_needs():
    cfg = AuditConfig(tick_size=TICK, latency_s=0.3, timeouts=(10, 30), entry_from=time(9, 15),
                      entry_until=time(10, 0))
    s = summarize([audit_day(book(day_rows()), DAY, [(T("09:00:00"), T("10:30:00"))], cfg)],
                  fees_round_trip=0.467, assumed_side=0.2)
    out = render(s)
    for needle in ("0,20", "0,87", "lệnh thị trường", "giới hạn", "10 s", "30 s", "1 ngày"):
        assert needle in out, needle
    assert "Rẻ nhất: lệnh thị trường" in out or "Rẻ nhất: giới hạn chờ" in out


# ------------------------------------------------------------- đọc file ----
def write_day(root, day, df, name="ticks.parquet"):
    import pyarrow as pa
    import pyarrow.parquet as pq
    from recorder.tick_recorder import SCHEMA
    d = root / day.isoformat()
    d.mkdir(parents=True, exist_ok=True)
    cols = [f.name for f in SCHEMA]
    pq.write_table(pa.Table.from_pandas(df[cols], schema=SCHEMA, preserve_index=False), d / name)
    return d


def test_load_day_dedupes_parts_and_filters_symbol_and_source(tmp_path):
    rows = [q("09:00:00", 1300.0, 1300.1), q("09:00:10", 1300.1, 1300.2)]
    df = frame(rows)
    write_day(tmp_path, DAY, df)
    write_day(tmp_path, DAY, df, name="part-s1-1.parquet")                    # trùng (session, rx_seq)
    other = frame([q("09:00:05", 1400.0, 1400.1)], symbol="VN30F2612")
    other["rx_seq"] += 100
    write_day(tmp_path, DAY, other, name="part-s1-2.parquet")
    ssi = frame([q("09:00:06", 1300.0, 1300.1)], source="ssi", session="s2")
    write_day(tmp_path, DAY, ssi, name="part-s2-1.parquet")
    got = load_day(tmp_path / DAY.isoformat(), SYM, "dnse")
    assert len(got) == 2 and set(got["symbol"]) == {SYM} and set(got["source"]) == {"dnse"}
    assert list(got["ts"]) == sorted(got["ts"])
    assert load_day(tmp_path / "2026-01-01", SYM, "dnse").empty


def full_day(day, seed=0, until="14:30:00"):
    """Một phiên giả đủ giờ: bước ngẫu nhiên, spread luôn 1 bước, mỗi 2 giây một báo giá rồi một lần khớp."""
    rng = np.random.default_rng(seed)
    t0 = pd.Timestamp(day)
    sec = np.concatenate([np.arange(9 * 3600, 11.5 * 3600, 2), np.arange(13 * 3600, 14.5 * 3600, 2)])
    sec = sec[sec < pd.Timedelta(until).total_seconds()]
    bid = (18000 + np.cumsum(rng.integers(-2, 3, len(sec)))) / 10
    quote = pd.DataFrame({"ts": t0 + pd.to_timedelta(sec, unit="s"), "bid": bid, "ask": (bid + 0.1).round(1), "bid_qty": 3.0, "ask_qty": 3.0})
    trade = quote.assign(ts=quote["ts"] + pd.Timedelta(seconds=1), last=np.where(rng.random(len(sec)) < 0.5, quote["bid"], quote["ask"]),
                         last_qty=1.0)
    df = pd.concat([quote.assign(last=np.nan, last_qty=np.nan), trade]).sort_values("ts", kind="stable").reset_index(drop=True)
    df["source"], df["session"], df["rx_seq"], df["recv_ts"], df["total_volume"], df["seq"] = "dnse", "s1", np.arange(len(df)), df["ts"], None, None
    return df


def record(root, days, **kw):
    from core.clock import FakeClock, MarketClock
    from core.settings import load_settings
    mc = MarketClock.from_settings(load_settings(), clock=FakeClock(datetime(2000, 1, 3)))
    for i, d in enumerate(days):
        write_day(root, d, full_day(d, i, **kw).assign(symbol=mc.trading_contract(d)))


def other_channel(root, day, seconds):
    """Kênh báo giá đóng dấu giờ sàn muộn hơn kênh khớp lệnh `seconds` giây."""
    df = pd.read_parquet(root / day.isoformat() / "ticks.parquet")
    df.loc[df["last"].isna(), "ts"] += pd.Timedelta(seconds=seconds)
    write_day(root, day, df)


SESSIONS = [date(2026, 11, 30), *(date(2026, 12, d) for d in (1, 2, 3, 4, 7, 8, 9, 10, 11))]


@pytest.fixture(autouse=True)
def at(monkeypatch):
    """Đặt giờ Việt Nam lúc gõ lệnh; mặc định chiều 11/12/2026, sau phiên."""
    def go(text):
        monkeypatch.setattr("backtest.cost_audit._now", lambda: datetime.fromisoformat(text))
    go("2026-12-11 16:00")
    return go


@pytest.fixture
def raw(tmp_path):
    """Thư mục tick riêng của từng test: kết luận được ghi cạnh nó."""
    (tmp_path / "raw").mkdir()
    return tmp_path / "raw"


@pytest.fixture(autouse=True)
def boxes(monkeypatch):
    """Cấu hình thật, với hai ô của phòng thi như ý test muốn (mặc định còn trống, kể cả khi repo đã điền)."""
    import core.settings as S
    real = S.load_settings()

    def go(risk=None, **exam):
        s = S.Settings({**real.raw, "exam": {"fill_cost": None, "stop_fill": None, **exam}, "risk": {**real.raw["risk"], **(risk or {})}})
        monkeypatch.setattr(S, "load_settings", lambda *a, **k: s)
    go()
    return go


def test_cli_runs_over_recorded_days(raw, capsys):
    record(raw, [date(2026, 6, 1), date(2026, 6, 2)])
    code = main(["--raw", str(raw), "--from", "2026-06-01", "--to", "2026-06-05", "--timeouts", "10", "30"])
    out = capsys.readouterr().out
    assert code == 0 and "2 ngày" in out and "lệnh thị trường" in out


class TestEverySessionIsAccountedFor:
    """Phiên nào bị bỏ cũng phải nói ra: thiếu lặng lẽ thì không ai biết con số đứng trên phiên nào."""

    def lines(self, capsys):
        out = capsys.readouterr().out
        return out, {ln[:10]: ln for ln in out.splitlines() if re.match(r"2026-\d\d-\d\d", ln)}

    def test_one_line_for_every_trading_day(self, raw, capsys):
        record(raw, [date(2026, 11, 30), date(2026, 12, 8)])
        (raw / "2026-12-01").mkdir()                                                    # thư mục rỗng
        day = frame([q("09:00:00", 1300.0, 1300.1)], symbol="VN30F2701")
        write_day(raw, date(2026, 12, 2), day)                                          # chỉ có hợp đồng khác
        write_day(raw, date(2026, 12, 3), day.assign(symbol="VN30F2612", source="ssi"))    # chỉ có nguồn khác
        record(raw, [date(2026, 12, 4)], until="10:58:00")                              # recorder chạy thiếu: 208 trên 418 quyết định
        record(raw, [date(2026, 12, 7)], until="10:59:00")                              # 210: đủ một nửa
        assert main(["--raw", str(raw), "--to", "2026-12-09"]) == 0
        out, days = self.lines(capsys)
        assert list(days) == ["2026-11-30", *(f"2026-12-0{d}" for d in (1, 2, 3, 4, 7, 8, 9))]      # 28–29/11 và 05–06/12 là cuối tuần
        assert all("không có tick của VN30F2612 từ dnse" in days[f"2026-12-0{d}"] for d in (1, 2, 3))
        assert "recorder thiếu, chỉ có 208/418 quyết định" in days["2026-12-04"] and "không có thư mục tick" in days["2026-12-09"]
        assert "210 quyết định" in days["2026-12-07"]
        assert "Dùng 3/8 phiên theo lịch; bỏ: 2026-12-01, 2026-12-02, 2026-12-03, 2026-12-04, 2026-12-09" in out
        assert "3 ngày (2026-11-30 → 2026-12-08)" in out

    def test_a_session_shows_the_sums_behind_the_stop_number(self, raw, capsys, monkeypatch):
        """Có hai tổng của từng phiên thì ai cũng tính lại được d và sai số."""
        monkeypatch.setattr("backtest.stop_audit.stop_events", lambda *a: {2.5: [(0.1, 1.0), (0.25, 2.0)], 7.5: [(-0.3, 0.5)]})
        record(raw, SESSIONS[:1])
        main(["--raw", str(raw), "--to", "2026-11-30"])
        assert "stop 2,5 điểm chạm 2 lần (chênh 0,35, quãng 3,00), 7,5 điểm chạm 1 lần (chênh -0,30, quãng 0,50)" in self.lines(capsys)[1]["2026-11-30"]

    def test_expiry_day_is_left_out(self, raw, capsys, at):
        at("2026-12-17 16:00")
        record(raw, [*SESSIONS[1:], date(2026, 12, 17)])                                # 17/12/2026: thứ Năm tuần thứ ba
        assert main(["--raw", str(raw)]) == 0
        out, days = self.lines(capsys)
        assert "ngày đáo hạn" in days["2026-12-17"] and "9 ngày (2026-12-01 → 2026-12-11)" in out
        assert "mới có 9 phiên" in out and "fill_cost:" not in out and "stop_fill:" not in out

    @pytest.mark.parametrize("now, used", [("2026-12-11 11:00", 9), ("2026-12-11 14:59", 9), ("2026-12-11 15:00", 10)])
    def test_the_session_of_today_counts_only_when_it_is_over(self, raw, capsys, at, now, used):
        """Từ 11 giờ thì đã đủ nửa số quyết định, nhưng nửa phiên không phải một phiên."""
        at(now)
        record(raw, SESSIONS)
        assert main(["--raw", str(raw)]) == 0
        out, days = self.lines(capsys)
        assert f"{used} ngày" in out and ("chưa xong, chạy lại sau 15:00" in days["2026-12-11"]) == (used == 9)
        assert ("fill_cost:" in out) == (used == 10)

    def test_nothing_usable_points_to_the_folder(self, raw, capsys):
        record(raw, [date(2026, 6, 18)])                                                # chỉ một ngày đáo hạn
        for args in (["--from", "2026-06-18", "--to", "2026-06-19"], ["--from", "2026-06-01", "--to", "2026-06-05"], ["--from", "2026-12-14"]):
            assert main(["--raw", str(raw), *args]) == 2
            out = capsys.readouterr().out
            assert "❌ không có phiên nào dùng được" in out and "--raw" in out and str(raw) in out

    def test_the_measurement_can_be_repeated_from_what_is_printed(self, raw, capsys, monkeypatch):
        monkeypatch.setattr("backtest.cost_audit._commit", lambda: "abc1234+")
        record(raw, SESSIONS[:1])
        main(["--raw", str(raw)])
        head = capsys.readouterr().out.split("2026-11-30 VN30F2612")[0]
        for part in ("2026-11-28 → 2026-12-11", "nguồn dnse", "0,3 giây", "0,8 giây", "10/30/60 giây", str(raw), "16:00 11/12/2026", "code abc1234+"):
            assert part in head


class TestTheOneRunThatCounts:
    """Luật: lần chạy đầu tiên có kết luận là lần dùng. Lệnh tự nhớ điều đó, người chạy không phải nhớ."""

    @pytest.fixture
    def raw(self, raw):
        record(raw, SESSIONS)
        return raw

    def run(self, raw, capsys, *args):
        assert main(["--raw", str(raw), *args]) == 0
        return capsys.readouterr().out

    def test_the_first_verdict_is_kept_next_to_the_ticks(self, raw, capsys):
        out = self.run(raw, capsys)
        assert "  fill_cost: measured\n" in out and "  stop_fill: 0.0\n" in out and "10 ngày (2026-11-30 → 2026-12-11)" in out
        kept = raw.parent / NOTE
        assert str(kept) in out and "gửi" in out
        text = kept.read_text(encoding="utf-8")
        assert text.strip() in out and "  fill_cost: measured\n" in text and "2026-11-30 VN30F2612" in text and "trễ" in text

    def test_running_again_shows_the_first_verdict_and_measures_nothing(self, raw, capsys, at, monkeypatch):
        self.run(raw, capsys)
        first = (raw.parent / NOTE).read_text(encoding="utf-8")
        at("2026-12-31 16:00")
        monkeypatch.setattr("backtest.cost_audit.load_day", lambda *a, **k: pytest.fail("đã đo lại"))
        again = self.run(raw, capsys)
        assert first.strip() in again and "Đã có kết luận" in again and (raw.parent / NOTE).read_text(encoding="utf-8") == first

    def test_a_trial_run_after_the_verdict_still_measures_and_leaves_it_alone(self, raw, capsys):
        self.run(raw, capsys)
        first = (raw.parent / NOTE).read_text(encoding="utf-8")
        out = self.run(raw, capsys, "--latency-ms", "900")
        assert "trễ 0,9 giây" in out and "chạy thử" in out and "Đã có kết luận" not in out and (raw.parent / NOTE).read_text(encoding="utf-8") == first

    @pytest.mark.parametrize("args, flag", [(["--from", "2026-11-29"], "--from"), (["--from", "2026-11-27"], "--from"), (["--to", "2026-12-11"], "--to"),
                                            (["--latency-ms", "300"], "--latency-ms"), (["--timeouts", "10", "30"], "--timeouts")])
    def test_a_run_with_other_choices_gives_no_verdict(self, raw, capsys, args, flag):
        """Đổi độ trễ thôi là ô `stop_fill` đã khác. Chọn khoảng ngày cũng là chọn con số."""
        out = self.run(raw, capsys, *args)
        assert "chạy thử" in out and flag in out and "fill_cost:" not in out and "stop_fill:" not in out and not (raw.parent / NOTE).exists()

    def test_an_old_session_is_named(self, raw, capsys):
        record(raw, [date(2026, 11, 27)])
        assert "có phiên trước 2026-11-28 (2026-11-27)" in self.run(raw, capsys, "--from", "2026-11-27")

    def test_the_other_feed_gives_no_verdict(self, raw, capsys):
        for d in SESSIONS:
            write_day(raw, d, pd.read_parquet(raw / d.isoformat() / "ticks.parquet").assign(source="ssi"))
        out = self.run(raw, capsys, "--source", "ssi")
        assert "chạy thử" in out and "--source" in out and "fill_cost:" not in out

    def test_the_rule_written_out_as_flags_is_still_the_rule(self, raw, capsys):
        assert "  fill_cost: measured\n" in self.run(raw, capsys, "--from", "2026-11-28", "--source", "dnse", "--timeouts", "60", "30", "10")

    def test_without_a_verdict_nothing_is_kept(self, tmp_path, capsys):
        record(tmp_path / "raw", SESSIONS[1:])
        assert "mới có 9 phiên" in self.run(tmp_path / "raw", capsys) and not (tmp_path / NOTE).exists()

    @pytest.mark.parametrize("filled", [{"fill_cost": "measured"}, {"stop_fill": 0.0}])
    def test_boxes_already_filled_are_not_measured_again(self, raw, capsys, boxes, filled):
        """Hai ô mà đổi giữa chừng thì các ý chấm trước và sau không còn cùng một luật."""
        boxes(**filled)
        out = self.run(raw, capsys)
        assert "đã điền" in out and "  fill_cost:" not in out and not (raw.parent / NOTE).exists()

    def test_a_folder_that_cannot_be_written_does_not_lose_the_verdict(self, raw, capsys):
        (raw.parent / NOTE).mkdir()                                                          # chỗ của file bị chiếm
        out = self.run(raw, capsys)
        assert "  fill_cost: measured\n" in out and "không ghi được" in out

    def test_a_session_whose_channels_have_different_clocks_is_left_out(self, raw, capsys):
        """Trong ngày giả, báo giá ra trước lần khớp 1 giây: dời 1,05 giây thì vượt qua nó chưa tới 0,1 giây (còn chịu được), dời 1,1 giây thì không."""
        other_channel(raw, SESSIONS[2], 1.05)
        other_channel(raw, SESSIONS[3], 1.1)
        out = self.run(raw, capsys)
        assert f"{SESSIONS[3]}: bỏ — báo giá và lần khớp đóng dấu giờ lệch nhau 0,15 giây" in out and f"{SESSIONS[2]}: bỏ" not in out
        assert "mới có 9 phiên" in out and "fill_cost:" not in out

    def test_the_settings_and_both_halves_of_the_day_reach_the_measurement(self, raw, monkeypatch):
        import backtest.cost_audit as CA
        import backtest.stop_audit as SA
        seen, audit, stops = [], CA.audit_day, SA.stop_events
        monkeypatch.setattr(CA, "audit_day", lambda b, day, segs, cfg: seen.append((segs, cfg)) or audit(b, day, segs, cfg))
        monkeypatch.setattr(SA, "stop_events", lambda b, segs, cfg, flatten: seen.append((segs, cfg, flatten)) or stops(b, segs, cfg, flatten))
        assert main(["--raw", str(raw)]) == 0
        (segs, cfg), again = seen[0], seen[1]
        d = datetime(2026, 11, 30)
        assert segs == [(d.replace(hour=9), d.replace(hour=11, minute=30)), (d.replace(hour=13), d.replace(hour=14, minute=30))]
        assert (cfg.tick_size, cfg.latency_s, cfg.timeouts, cfg.entry_from, cfg.entry_until) == (0.1, 0.3, (10, 30, 60), time(9, 15), time(14, 15))
        assert again == (segs, cfg, time(14, 25)) and len(seen) == 20

    def test_stops_are_watched_up_to_the_flatten_time_of_the_settings(self, raw, monkeypatch, boxes):
        import backtest.stop_audit as SA
        seen, stops = [], SA.stop_events
        boxes(risk={"flatten_time": "14:20"})
        monkeypatch.setattr(SA, "stop_events", lambda b, segs, cfg, flatten: seen.append(flatten) or stops(b, segs, cfg, flatten))
        assert main(["--raw", str(raw), "--to", "2026-11-30"]) == 0 and seen == [time(14, 20)]


def test_the_commit_in_the_header_says_whether_files_were_changed(tmp_path, monkeypatch):
    import backtest.cost_audit as CA

    def git(*args):
        return subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True, text=True).stdout.strip()
    monkeypatch.setattr(CA, "__file__", str(tmp_path / "cost_audit.py"))
    assert CA._commit() == "?"                                                               # không phải kho git
    git("init", "-q")
    (tmp_path / "cost_audit.py").write_text("1")
    git("add", ".")
    git("commit", "-qm", "một")
    assert CA._commit() == git("rev-parse", "--short", "HEAD")
    (tmp_path / "ngoai.txt").write_text("file lạ không phải code", encoding="utf-8")
    assert CA._commit() == git("rev-parse", "--short", "HEAD")
    (tmp_path / "cost_audit.py").write_text("2")
    assert CA._commit() == git("rev-parse", "--short", "HEAD") + "+"
    monkeypatch.setenv("PATH", str(tmp_path / "trống"))
    assert CA._commit() == "?"                                                               # máy không có lệnh git


def busy_book(quotes_late=0.0, seconds=1500, at_ask=0.5):
    """Giá đổi 2 lần mỗi giây; 5 lần khớp mỗi giây, đúng ở giá mua hoặc giá bán đang có. Lần khớp đẩy giá đi thì báo giá mới cùng giờ với nó."""
    rng = np.random.default_rng(1)
    at = np.sort(rng.random(5 * seconds)) * seconds
    moves = rng.random(len(at)) < 0.4
    before = 18000 + np.r_[0, np.cumsum(np.where(moves, rng.choice([-1, 1], len(at)), 0))[:-1]]
    after = np.r_[before[1:], before[-1]]
    trades = pd.DataFrame({"ts": at, "last": (before + (rng.random(len(at)) < at_ask)) / 10, "last_qty": 1.0})
    quotes = pd.DataFrame({"ts": np.r_[0.0, at[moves]] + quotes_late, "bid": np.r_[before[0], after[moves]] / 10})
    quotes["ask"] = (quotes["bid"] + 0.1).round(1)
    df = pd.concat([trades, quotes]).sort_values("ts", kind="stable").reset_index(drop=True)
    df["ts"] = pd.Timestamp(T("09:15:00")) + pd.to_timedelta(df["ts"], unit="s")
    return DayBook.from_frame(df.assign(bid_qty=3.0, ask_qty=3.0), TICK)


class TestQuoteShift:
    """Hai kênh phải đóng dấu cùng một đồng hồ, nếu không thì "giá mua lúc lệnh tới sàn" là giá của lúc khác."""

    @pytest.mark.parametrize("late", [0.0, 0.05, 0.1, 0.25, 0.8, 1.95, 7.0, 40.0, -0.05, -0.1, -0.25, -0.8, -7.0])
    def test_it_is_read_from_where_the_trades_print(self, late):
        assert quote_shift(busy_book(late), SEG) == pytest.approx(late, abs=0.051 if abs(late) < 2 else 0.26)

    @pytest.mark.parametrize("at_ask", [0.0, 1.0])
    def test_both_sides_of_the_book_count(self, at_ask):
        assert quote_shift(busy_book(0.8, at_ask=at_ask), SEG) == pytest.approx(0.8, abs=0.051)

    def test_a_still_market_says_zero(self):
        assert quote_shift(book([q("09:00:00", 1300.0, 1300.1), tr("10:00:00", 1300.0, 1), tr("10:00:05", 1300.1, 1)]), SEG) == 0.0

    def test_only_the_continuous_session_counts(self):
        """Lần khớp định kỳ (ATO, ATC) và nghỉ trưa không so với giá mua/bán."""
        ato = [q("08:59:00", 1300.0, 1300.1), *(tr(f"08:59:3{i}", 1310.0, 1) for i in range(3)), q("08:59:35", 1310.0, 1310.1), q("08:59:55", 1300.0, 1300.1)]
        assert quote_shift(book([*ato, tr("09:00:01", 1300.1, 1), q("09:00:02", 1305.0, 1305.1)]), SEG) == 0.0

    @pytest.mark.parametrize("rows", [[], [q("09:00:00", 1300.0, 1300.1)], [tr("09:00:00", 1300.0, 1)]])
    def test_nothing_to_compare_says_zero(self, rows):
        assert quote_shift(book(rows), SEG) == 0.0


def test_output_survives_a_windows_pipe(tmp_path):
    """Đổi hướng ra file trên Windows dùng bảng mã cũ, không có chữ "Đ", "ế": lệnh chết giữa chừng và mất cả kết quả."""
    root = Path(__file__).resolve().parents[1]
    p = subprocess.run([sys.executable, "-m", "backtest.cost_audit", "--raw", str(tmp_path), "--from", "2026-06-01", "--to", "2026-06-05"], cwd=root,
                       env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}, capture_output=True, timeout=60)
    assert p.returncode == 2 and "không có phiên nào dùng được" in p.stdout.decode("utf-8"), p.stderr.decode("utf-8", "replace")


def test_cli_refuses_a_sealed_day_in_one_line_and_opens_nothing(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("backtest.cost_audit.load_day", lambda *a, **k: pytest.fail("đã mở tick"))
    for d in ("2026-03-24", "2026-03-25"):                                                 # 24/03/2026: OOS-A, không ai được đọc
        (tmp_path / d).mkdir()
    assert main(["--raw", str(tmp_path), "--from", "2026-03-24", "--to", "2026-03-25"]) == 2
    out = capsys.readouterr().out.strip()
    assert out.startswith("❌") and "\n" not in out and "2026-03-24" in out and "từ 2026-03-25" in out


# ------------------------------------------------------- ca biên bổ sung ----
def test_chase_uses_quote_after_one_more_latency():
    rows = [q("09:00:00", 1300.0, 1300.1), q("09:00:11.500000", 1300.4, 1300.5)]   # đổi giữa t+11 s và t+12 s
    r = lim(rows, +1)[10]
    assert r["filled"] is False and r["shortfall"] == pytest.approx(1300.5 - 1300.05)


def test_spread_three_or_more_ticks_share_one_bucket():
    rows = [q("09:00:00", 1300.0, 1300.3), q("09:01:00", 1300.0, 1300.5)]
    p = spread_profile(book(rows), [(T("09:00:00"), T("09:02:00"))], TICK)
    assert p["frac"] == {3: pytest.approx(1.0)}


def test_quote_exactly_at_segment_start_replaces_the_old_one():
    rows = [q("08:59:00", 1300.0, 1300.2), q("09:00:00", 1300.0, 1300.1)]
    p = spread_profile(book(rows), [(T("09:00:00"), T("09:01:00"))], TICK)
    assert p["frac"] == {1: pytest.approx(1.0)}


def test_decision_room_includes_both_latencies():
    cfg = AuditConfig(tick_size=TICK, latency_s=1.0, timeouts=(59,), entry_from=time(9, 15),
                      entry_until=time(14, 15))
    ts = decision_times(DAY, SEG, cfg)
    assert T("11:28:00") in ts and T("11:29:00") not in ts                   # 11:29 + 2 × 1 s + 59 s > 11:30


def test_audit_day_skips_decisions_on_stale_quotes():
    rows = [r for r in day_rows() if r["ts"] < T("09:20:00")]
    cfg = AuditConfig(tick_size=TICK, latency_s=0.3, timeouts=(10,), entry_from=time(9, 15),
                      entry_until=time(10, 0), max_quote_age_s=30)
    r = audit_day(book(rows), DAY, [(T("09:00:00"), T("10:30:00"))], cfg)
    assert r["n_decisions"] == 6 * 2              # 09:15 … 09:20 (báo giá cuối 09:19:59, mới 1 s); từ 09:21 báo giá cũ > 30 s
