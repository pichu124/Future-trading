"""Máy chấm của phòng thi: cấu hình riêng, một lượt chơi trên nến, soi nhìn trước. Chỉ nến giả."""
import copy
import shutil
from contextlib import nullcontext
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from time import perf_counter
from types import SimpleNamespace

import pandas as pd
import pytest

from backtest import fence
from backtest.exam import bars as B
from backtest.exam import fake, purity, room
from backtest.exam.rules import DAT, KHONG, RULES, net_points, verdict
from backtest.robustness import with_overrides
from core.calendar import TradingCalendar
from core.models import Bar, Signal, SignalAction
from core.settings import MissingSetting, Settings, load_settings
from tests.exam_idea import FirstHour
from tests.exam_tools import local

CAL = TradingCalendar.default()
FIRST, LAST = date(2021, 12, 13), date(2022, 1, 28)


def sessions(first: date, last: date) -> list[date]:
    return [d for d in (first + timedelta(days=i) for i in range((last - first).days + 1)) if CAL.is_trading_day(d)]


def repo_settings(**exam) -> Settings:
    d = copy.deepcopy(load_settings().raw)
    d["exam"] = {"fill_cost": "measured", "stop_fill": 0.5, **exam}
    return Settings(d)


@pytest.fixture(scope="module")
def trending(tmp_path_factory):
    root = tmp_path_factory.mktemp("kho")
    fake.write_store(root, sessions(FIRST, LAST), seed=3, trend=2.0)
    return B.load(root, FIRST, LAST, CAL, "exam")


@pytest.fixture(scope="module")
def played(trending):
    return room.play(local(FirstHour), trending, room.exam_settings(repo_settings()), CAL)


class TestSettings:
    @pytest.mark.parametrize("key", ["fill_cost", "stop_fill"])
    def test_refuses_until_the_cost_audit_has_settled_both_choices(self, key):
        with pytest.raises(MissingSetting, match=f"exam.{key}"):
            room.exam_settings(repo_settings(**{key: None}))

    def test_repo_file_has_both_choices_open_or_both_made(self):
        """Hai ô này chỉ được điền SAU kiểm toán chi phí lần 2, TRƯỚC ý thi đầu tiên (research/log.md 23/12/2026), và điền cùng lúc."""
        s = load_settings()
        assert "exam" in s.raw and (s.get("exam.fill_cost") is None) == (s.get("exam.stop_fill") is None)
        if s.get("exam.fill_cost") is not None:
            assert room.exam_settings(s) and room.min_per_day(s) in (0.56, 0.87)

    @pytest.mark.parametrize("case,spread,per_day", [("measured", 0, 0.56), ("assumed", 1, 0.87)])
    def test_cost_case_sets_the_spread_and_the_minimum_frequency(self, case, spread, per_day):
        s = repo_settings(fill_cost=case)
        assert room.exam_settings(s).get("backtest.synthetic_spread_ticks") == spread
        assert room.exam_settings(s).get("backtest.slippage_ticks") == 1
        assert room.min_per_day(s) == per_day

    def test_unknown_cost_case_is_refused(self):
        with pytest.raises(ValueError, match="fill_cost"):
            room.exam_settings(repo_settings(fill_cost="rẻ"))

    @pytest.mark.parametrize("wrong", ["0,25", 25, -0.1, True, float("nan")])
    def test_the_depth_of_a_stop_is_a_number_from_0_to_1(self, wrong):
        with pytest.raises(ValueError, match="exam.stop_fill"):
            room.exam_settings(repo_settings(stop_fill=wrong))

    def test_live_limits_are_kept_and_the_original_is_untouched(self):
        s = repo_settings()
        before = copy.deepcopy(s.raw)
        x = room.exam_settings(s)
        assert s.raw == before
        for k in ("max_trades_per_day", "max_consecutive_losses", "no_entry_open_minutes", "last_entry_time",
                  "flatten_time", "trade_on_expiry_day"):
            assert x.get(f"risk.{k}") == s.get(f"risk.{k}")

    def test_the_ruler_does_not_follow_the_bot(self):
        """Đo lại độ trễ hay nâng số hợp đồng thì bot đổi theo, máy chấm thì không."""
        x = room.exam_settings(with_overrides(repo_settings(), {"paper.latency_ms": 1500, "paper.latency_jitter_ms": 0, "paper.seed": 9,
                                                                "risk.max_contracts": 3}))
        assert [x.get(f"paper.{k}") for k in ("latency_ms", "latency_jitter_ms", "seed")] == [300, 200, 0]
        assert x.get("risk.max_contracts") == 1


class TestPlay:
    def test_engine_and_scoring_formula_agree_on_every_trade(self, played):
        assert len(played.trades) >= 15
        for t in played.trades:
            assert t.pnl_points == pytest.approx(net_points(t), abs=1e-9)

    def test_only_days_with_adr10_can_be_scored(self, played):
        days = sessions(FIRST, LAST)
        assert played.days == days[10:]
        assert set(played.scores) <= set(played.days)

    def test_a_real_edge_passes_and_no_edge_does_not(self, played, tmp_path):
        rules = replace(RULES, sessions=(len(played.days),) * 2)
        assert verdict(played.scores, rules) == DAT
        fake.write_store(tmp_path, sessions(FIRST, LAST), seed=3)
        flat = room.play(local(FirstHour), B.load(tmp_path, FIRST, LAST, CAL, "exam"), room.exam_settings(repo_settings()), CAL)
        assert len(flat.scores) >= 15 and verdict(flat.scores, rules) == KHONG

    def test_playing_twice_gives_the_same_trades(self, trending, played):
        again = room.play(local(FirstHour), trending, room.exam_settings(repo_settings()), CAL)
        assert again.trades == played.trades and again.fingerprint() == played.fingerprint()

    def test_a_missing_minute_does_not_close_the_position(self, trending, played):
        """Entrade thiếu một nến không phải là feed im lặng; bot live vẫn giữ luật 30 giây."""
        gone = {t.entry_ts.date() for t in played.trades}
        thin = [b for b in trending if not (b.start.date() in gone and b.start.time() == time(10, 30))]
        got = room.play(local(FirstHour), thin, room.exam_settings(repo_settings()), CAL)
        assert {t.exit_reason for t in got.trades} == {t.exit_reason for t in played.trades}
        assert len(got.trades) == len(played.trades)

    def test_daily_loss_limit_follows_adr10(self, trending, monkeypatch):
        seen = {}
        real = room.BacktestEngine

        def spy(*a, **k):
            seen["limit"] = k["daily_loss_points"]
            return real(*a, **k)
        monkeypatch.setattr(room, "BacktestEngine", spy)
        room.play(local(FirstHour), trending, room.exam_settings(repo_settings()), CAL)
        adr = B.adr_table(B.day_ranges(trending, CAL), CAL)
        d = sessions(FIRST, LAST)[15]
        assert seen["limit"](d) == pytest.approx(0.6 * adr[d])
        assert seen["limit"](sessions(FIRST, LAST)[3]) is None

    def test_a_stop_fills_as_deep_as_the_cost_audit_says(self, trending):
        """`exam.stop_fill`: 0 = đúng giá stop, 1 = tận cực trị của nến."""
        class Tight(FirstHour):
            def on_bar(self, bar, ctx):
                return [replace(s, stop_loss=round(bar.close + (-1.0 if s.action is SignalAction.ENTER_LONG else 1.0), 1))
                        if s.action is not SignalAction.EXIT else s for s in super().on_bar(bar, ctx)]
        some = [b for b in trending if b.start.date() < date(2022, 1, 7)]
        a, b, c = ([t.exit_price for t in room.play(local(Tight), some, room.exam_settings(repo_settings(stop_fill=d)), CAL).trades]
                   for d in (0, 0.5, 1))
        gaps = [(abs(y - x), abs(z - x)) for x, y, z in zip(a, b, c)]
        assert len(a) == len(b) == len(c) >= 4 and all(y <= z for y, z in gaps) and any(0 < y < z for y, z in gaps)

    def test_a_position_carried_overnight_by_a_hole_in_the_data_is_an_error(self, trending):
        """Nến đứt trước 14:25 ⇒ engine không đóng được và ăn cả gap qua đêm. Không được chấm con số đó."""
        cut = [b for b in trending if not (b.start.date() == date(2022, 1, 12) and b.start.time() > time(13, 30))]
        with pytest.raises(B.BarsError, match="2022-01-12"):
            room.play(local(FirstHour), cut, room.exam_settings(repo_settings()), CAL)


class Peeker(FirstHour):
    """Biết trước giá đóng 14:00 của hôm nay (qua dữ liệu đưa vào lúc dựng)."""
    future: dict = {}

    def on_bar(self, bar, ctx):
        out = super().on_bar(bar, ctx)
        if not out or out[0].action is SignalAction.EXIT:
            return out
        up = self.future.get(bar.start.date(), bar.close) > bar.close
        return [replace(out[0], action=SignalAction.ENTER_LONG if up else SignalAction.ENTER_SHORT,
                        stop_loss=round(bar.close + (-5 if up else 5), 1))]


class TestLookAhead:
    def test_honest_idea_is_clean(self, trending, played):
        cfg = room.exam_settings(repo_settings())
        assert room.looks_ahead(lambda bars: nullcontext(FirstHour()), trending, played, cfg, CAL, cuts=3) is False

    def test_an_idea_that_knows_the_afternoon_is_caught(self, trending, played):
        def make(bars):
            p = Peeker()
            p.future = {b.start.date(): b.close for b in bars if b.start.time() == time(14, 0)}
            return nullcontext(p)
        assert room.looks_ahead(make, trending, played, room.exam_settings(repo_settings()), CAL, cuts=3) is True


def test_sample_idea_would_pass_the_static_check():
    from pathlib import Path
    assert purity.problems((Path(__file__).parent / "exam_idea.py").read_text(encoding="utf-8")) == []


YARD_RULES = replace(RULES, last_day=date(2026, 10, 14))


@pytest.fixture(scope="module")
def autumn(tmp_path_factory):
    root = tmp_path_factory.mktemp("mua_thu")
    fake.write_store(root, sessions(date(2025, 9, 15), date(2025, 10, 14)), seed=11)
    return B.load(root, date(2025, 9, 15), date(2025, 10, 14), CAL, "research")


class Filtered(FirstHour):
    """Ý mẫu, chỉ vào lệnh khi `ok(nến, nến mở cửa hôm nay)`."""
    ok = staticmethod(lambda bar, first: True)

    def on_bar(self, bar, ctx):
        out = super().on_bar(bar, ctx)
        return out if not out or out[0].action is SignalAction.EXIT or self.ok(bar, ctx.bars_today[0]) else []


def only_if(ok):
    return type("Only", (Filtered,), {"ok": staticmethod(ok)})


class TestSameIdeaAtTheExamPrices:
    """Cùng đường giá nằm ở mức giá của kỳ thi thì ý phải vào đúng các lệnh cũ, không thì nó nhớ một mức giá."""

    def strange(self, idea, autumn, levels=3):
        cfg = room.exam_settings(repo_settings())
        return room.remembers_prices(local(idea), autumn, room.play(local(idea), autumn, cfg, CAL, YARD_RULES), cfg, CAL, YARD_RULES, levels)

    @pytest.mark.parametrize("ok", [lambda bar, first: True, lambda bar, first: abs(bar.close / first.open - 1) > 0.002,
                                    lambda bar, first: abs(bar.close - first.open) > 1.5, lambda bar, first: bar.start.weekday() != 2],
                             ids=["theo ADR", "theo phần trăm", "theo điểm", "bỏ một thứ trong tuần"])
    def test_honest_rules_do_not_change(self, autumn, ok):
        assert not self.strange(only_if(ok), autumn)

    def test_a_remembered_price_level_is_caught_above_and_below_the_yard(self, autumn):
        low, high = min(b.low for b in autumn) / 1000, max(b.high for b in autumn) / 1000
        middle = sorted(b.close for b in autumn)[len(autumn) // 2] / 1000
        assert self.strange(only_if(lambda bar, first: bar.close * 0.001 < middle), autumn)
        assert self.strange(only_if(lambda bar, first: bar.close * 0.001 > low - 0.1), autumn)          # ở sân tập thì như không có
        assert not self.strange(only_if(lambda bar, first: bar.close * 0.001 < high + 5), autumn)       # không đổi gì trong kỳ thi

    def test_a_rule_that_enters_when_a_threshold_is_crossed_may_move_by_minutes(self, autumn):
        """Giá làm tròn 0,1 ở mức 650 thô gấp ba ở mức 1.950: phút vượt ngưỡng phần trăm nhích đi mà luật vẫn là luật cũ."""
        class Crossing(FirstHour):
            def on_bar(self, bar, ctx):
                if not time(9, 15) <= bar.start.time() < time(14, 0):
                    return super().on_bar(bar, ctx) if ctx.position_qty else []
                move, day = bar.close / ctx.bars_today[0].open - 1, bar.start.date()
                if day in self._done or abs(move) < 0.002:
                    return []
                self._done.add(day)
                side = 1 if move > 0 else -1
                return [Signal(SignalAction.ENTER_LONG if side > 0 else SignalAction.ENTER_SHORT, bar.start + timedelta(minutes=1), bar.symbol,
                               stop_loss=round(bar.close * (1 - side * 0.01), 1))]
        assert not self.strange(Crossing, autumn, levels=10)

    @pytest.mark.parametrize("minutes,side,moved,strange", [(15, "LONG", 100, False), (16, "LONG", 100, True), (16, "LONG", 5, False),
                                                            (16, "LONG", 8, True), (0, "SHORT", 5, False), (0, "SHORT", 8, True)])
    def test_a_trade_is_the_same_when_day_side_and_quarter_hour_agree(self, monkeypatch, minutes, side, moved, strange):
        """100 lệnh, `moved` lệnh vào lệch `minutes` phút hoặc đổi chiều; cho lệch 2 cộng 10 % số lệnh, lệnh lệch tính ở cả hai lượt."""
        days = [datetime(2025, 9, 15, 10, 0) + timedelta(days=i) for i in range(100)]
        lot = lambda n: SimpleNamespace(trades=[SimpleNamespace(entry_ts=d + timedelta(minutes=minutes * (i < n)), side=side if i < n else "LONG")   # noqa: E731
                                                for i, d in enumerate(days)])
        monkeypatch.setattr(room, "play", lambda *a: lot(moved))
        bars = [Bar("VN30F2510", days[0], 1800.0, 1801.0, 1799.0, 1800.0, 0, 60, False)]
        assert room.remembers_prices(None, bars, lot(0), None, CAL, YARD_RULES) is strange

    def test_entering_at_another_hour_below_a_price_is_caught_even_if_day_and_side_agree(self, autumn):
        middle = sorted(b.close for b in autumn)[len(autumn) // 2] / 1000

        class Later(FirstHour):
            def on_bar(self, bar, ctx):
                late = ctx.bars_today[0].open * 0.001 < middle and not ctx.position_qty and bar.start.time() < time(11, 0)
                return [] if late else super().on_bar(bar, ctx)
        assert self.strange(Later, autumn)

    def test_every_price_level_of_the_exam_years_is_tried(self, autumn, monkeypatch):
        """Giá VN30F1M 2020–07/2025 nằm trong khoảng 650 tới 1.550; con số nói trong docs/phong_thi.md."""
        tried, real = [], room.play
        monkeypatch.setattr(room, "play", lambda start, bars, *a: tried.append(bars[0].open) or real(start, bars, *a))
        few = [b for b in autumn if b.start.date() < date(2025, 9, 19)]
        assert not room.remembers_prices(local(FirstHour), few, real(local(FirstHour), few, room.exam_settings(repo_settings()), CAL, YARD_RULES),
                                         room.exam_settings(repo_settings()), CAL, YARD_RULES)
        assert len(tried) == 10 and min(tried) == pytest.approx(650, abs=1) and max(tried) == pytest.approx(1550, abs=1)


YARD_PARTS = (date(2025, 12, 1), date(2025, 12, 31)), (date(2026, 3, 25), date(2026, 4, 15))


@pytest.fixture(scope="module")
def yard_store(tmp_path_factory):
    root = tmp_path_factory.mktemp("san_tap")
    fake.write_store(root, sessions(date(2025, 12, 1), date(2026, 4, 15)), seed=5, trend=2.0)          # có cả OOS-A
    return root


@pytest.fixture(scope="module")
def yard(yard_store):
    return room.yard(local(FirstHour), yard_store, repo_settings(), CAL, YARD_PARTS, cuts=2, levels=2)


class TestYard:
    """Số liệu để đăng ký: đo ở sân tập bằng đúng máy chấm của phòng thi, hai đoạn chơi riêng."""

    @pytest.fixture
    def quick(self, monkeypatch):
        monkeypatch.setattr(room, "looks_ahead", lambda *a, **k: False)
        monkeypatch.setattr(room, "remembers_prices", lambda *a, **k: False)
        return lambda store, idea=FirstHour, **kw: room.yard(local(idea), store, repo_settings(), CAL, YARD_PARTS, **kw)

    def test_both_parts_are_counted_and_the_sealed_days_between_them_are_not(self, yard):
        assert yard["days"] == sum(len(sessions(*p)) - RULES.adr_days for p in YARD_PARTS)     # 10 phiên đầu mỗi đoạn chưa có ADR10
        assert 0 < yard["trades"] <= yard["days"] and yard["per_day"] == pytest.approx(yard["trades"] / yard["days"], abs=1e-4)

    def test_a_day_with_two_trades_is_one_busy_day(self, quick, yard_store, monkeypatch):
        play = room.play

        def twice(*a, **k):
            got = play(*a, **k)
            return replace(got, trades=got.trades * 2)
        monkeypatch.setattr(room, "play", twice)
        got = quick(yard_store)
        assert got["busy"] == pytest.approx(len({e.split()[0] for e in got["entries"]}) / got["days"], abs=1e-4)
        assert got["per_day"] == pytest.approx(2 * got["busy"], abs=2e-4) and got["busy"] > 0

    def test_every_counted_trade_is_listed_by_day_and_side(self, yard):
        """Nhờ danh sách này mà hai ý ra cùng một loạt lệnh được nhận ra lúc đăng ký."""
        counted = {f"{d}" for p in YARD_PARTS for d in sessions(*p)[RULES.adr_days:]}
        assert len(yard["entries"]) == yard["trades"] and {e.split()[0] for e in yard["entries"]} <= counted
        assert {e.split()[1] for e in yard["entries"]} == {"L", "S"}

    def test_scores_come_from_the_same_grader(self, yard, yard_store):
        total = sum(sum(room.play(local(FirstHour), B.load(yard_store, a, b, CAL, "research"), room.exam_settings(repo_settings()), CAL,
                                  YARD_RULES).scores.values()) for a, b in YARD_PARTS)
        assert yard["net_adr"] == pytest.approx(total, abs=1e-3) and yard["net_adr"] > 0
        assert 0 < yard["false_alarm"] < 5 and 0 <= yard["false_alarm_new"] < 5 and yard["false_alarm"] != yard["false_alarm_new"]

    def test_the_default_is_the_yard_of_the_fence(self):
        assert fence.spans(fence.YARD) == ((date(2025, 7, 22), date(2025, 12, 31)), (date(2026, 3, 25), date(2026, 10, 14)))
        assert room.yard.__defaults__[0] == fence.spans(fence.YARD)

    @pytest.mark.parametrize("check,why", [("looks_ahead", "nhìn trước"), ("remembers_prices", "mức giá.*ngày tháng")])
    def test_an_idea_that_fails_a_live_check_is_stopped_here(self, quick, yard_store, monkeypatch, check, why):
        monkeypatch.setattr(room, check, lambda *a, **k: True)
        with pytest.raises(room.BadIdea, match=why):
            quick(yard_store)

    def test_an_idea_without_signals_is_stopped_here(self, quick, yard_store):
        with pytest.raises(room.BadIdea, match="không ra tín hiệu"):
            quick(yard_store, only_if(lambda bar, first: False))

    def test_the_whole_store_is_checked_before_the_idea_is_asked_anything(self, quick, yard_store, tmp_path):
        """Kho hỏng ở đoạn sau mà ý dở ngay ở đoạn đầu: phải nói về kho, không thì ý bị ghi sổ là "không ra tín hiệu" trên một kho hỏng."""
        shutil.copytree(yard_store, tmp_path / "kho")
        (tmp_path / f"kho/VN30F1M/{YARD_PARTS[1][1]:%Y-%m}.parquet").unlink()
        with pytest.raises(B.BarsError, match="thiếu"):
            quick(tmp_path / "kho", only_if(lambda bar, first: False))

    def test_an_idea_whose_orders_are_all_refused_is_told_why(self, quick, yard_store):
        """Đặt 2 hợp đồng thì lệnh vào nào cũng bị từ chối; nói "0 lệnh/phiên" thì người viết không biết phải sửa gì."""
        class Two(FirstHour):
            first = True

            def on_bar(self, bar, ctx):
                if self.first and len(ctx.bars_today) == 20:           # lệnh đầu tiên bị từ chối vì chuyện khác: không có stop
                    self.first = False
                    return [Signal(SignalAction.ENTER_LONG, bar.start + timedelta(minutes=1), bar.symbol)]
                return [replace(s, qty=2) for s in super().on_bar(bar, ctx)]
        with pytest.raises(room.BadIdea, match="không lệnh nào được vào: .*max_contracts 1"):
            quick(yard_store, Two)

    def test_the_reason_is_found_at_once_even_among_many_refusals(self, quick, yard_store, monkeypatch):
        """Ý lỡ đặt lệnh ở mọi nến thì bị từ chối hàng vạn lần. Đếm lại cả danh sách cho từng dòng thì quá hạn giờ, mất luôn câu trả lời."""
        play, played_at = room.play, []
        many = ([SimpleNamespace(code="không stop", reason="thiếu stop")] * 200
                + [SimpleNamespace(code="quá số", reason=f"vượt max_contracts, lần {i}") for i in range(3000)])

        def all_refused(*a, **k):
            got = replace(play(*a, **k), trades=[], scores={}, refused=many)
            played_at.append(perf_counter())
            return got
        monkeypatch.setattr(room, "play", all_refused)
        with pytest.raises(room.BadIdea, match="không lệnh nào được vào: vượt max_contracts, lần 0"):
            quick(yard_store)
        assert perf_counter() - played_at[0] < 5

    def test_a_store_with_missing_months_is_not_measured(self, quick, yard_store, tmp_path):
        """Script tải ghi file rỗng cho tháng API trả rỗng; đo trên vài chục phiên thì tốn một lượt thi vì con số không đáng tin."""
        shutil.copytree(yard_store, tmp_path / "kho")
        f = tmp_path / "kho/VN30F1M/2026-04.parquet"
        pd.read_parquet(f).iloc[:0].to_parquet(f)
        with pytest.raises(B.BarsError, match="2026-04.*xoá.*import_entrade_1m"):               # script bỏ qua file đọc được
            quick(tmp_path / "kho")

    @pytest.mark.parametrize("series,gone,why", [
        ("VN30F2M", lambda t: t.dt.day == 17, "VN30F2M/2025-12 .ngày 17: không đo được chênh giá"),
        ("VN30F1M", lambda t: (t.dt.day == 9) & (t.dt.hour == 14), "VN30F1M/2025-12 .ngày 9: đứt nến")], ids=["F2M tải dở", "đứt giữa chiều"])
    def test_a_half_downloaded_store_is_not_measured_and_the_file_is_named(self, quick, yard_store, tmp_path, series, gone, why):
        """Mất lịch sử ở chỗ đổi hợp đồng thì ý im nhiều phiên, số đo sân tập sai mà không ai biết."""
        shutil.copytree(yard_store, tmp_path / "kho")
        f = tmp_path / "kho" / series / "2025-12.parquet"
        df = pd.read_parquet(f)
        df[~gone(df["ts"])].to_parquet(f)
        with pytest.raises(B.BarsError, match=why + ".*xoá.*import_entrade_1m"):
            quick(tmp_path / "kho")

    def test_the_result_says_which_bars_it_was_measured_on(self, quick, yard, yard_store, tmp_path):
        shutil.copytree(yard_store, tmp_path / "kho")
        f = tmp_path / "kho/VN30F1M/2025-12.parquet"
        df = pd.read_parquet(f)
        df.loc[7, "high"] += 0.1
        df.to_parquet(f)
        assert quick(tmp_path / "kho")["bars"] != yard["bars"]

    def test_sessions_spent_on_reading_a_long_history_are_not_counted_as_idle(self, quick, yard, yard_store):
        assert quick(yard_store, lambda: FirstHour(history_days=13))["days"] == yard["days"] - 2 * 3

    def test_a_trade_before_the_history_is_full_counts_nowhere(self, quick, yard_store):
        """Khai cần 13 phiên lịch sử mà mới có 10 phiên đã vào lệnh: ngày không tính vào số lệnh/phiên thì lãi lỗ cũng không tính."""
        class Hasty(FirstHour):
            def on_bar(self, bar, ctx):
                self.history_days = 10
                signals = super().on_bar(bar, ctx)
                self.history_days = 13
                return signals
        got, want = quick(yard_store, lambda: Hasty(history_days=13)), []
        for a, b in YARD_PARTS:
            played = room.play(local(FirstHour), B.load(yard_store, a, b, CAL, "research"), room.exam_settings(repo_settings()), CAL, YARD_RULES)
            assert set(played.days[:3]) & set(played.scores)
            want += [x for d, x in played.scores.items() if d in played.days[3:]]
        assert got["net_adr"] == pytest.approx(sum(want), abs=1e-3) and got["trades"] == len(want)

    def test_the_roll_setting_reaches_the_bar_loader(self, quick, yard_store, monkeypatch):
        seen, real = [], room.load
        monkeypatch.setattr(room, "load", lambda *a: seen.append(a[5]) or real(*a))
        quick(yard_store)
        assert seen == [repo_settings().require("contract.roll_days_before_expiry")] * 2
