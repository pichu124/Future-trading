"""Máy chấm của phòng thi: cấu hình riêng, một lượt chơi trên nến, soi nhìn trước. Chỉ nến giả."""
import copy
from dataclasses import replace
from datetime import date, datetime, time, timedelta

import pytest

from backtest import fence
from backtest.exam import bars as B
from backtest.exam import fake, purity, room
from backtest.exam.rules import DAT, KHONG, RULES, net_points, verdict
from core.calendar import TradingCalendar
from core.models import Bar, Signal, SignalAction
from core.settings import MissingSetting, Settings, load_settings
from tests.exam_idea import FirstHour

CAL = TradingCalendar.default()
FIRST, LAST = date(2021, 12, 6), date(2022, 2, 25)


def sessions(first: date, last: date) -> list[date]:
    return [d for d in (first + timedelta(days=i) for i in range((last - first).days + 1)) if CAL.is_trading_day(d)]


def repo_settings(**exam) -> Settings:
    d = copy.deepcopy(load_settings().raw)
    d["exam"] = {"fill_cost": "measured", "stop_fill": 0.5, **exam}
    return Settings(d)


@pytest.fixture(scope="module")
def trending(tmp_path_factory):
    root = tmp_path_factory.mktemp("kho")
    fake.write_store(root, sessions(FIRST, LAST), CAL, seed=3, trend=1.0)
    return B.load(root, FIRST, LAST, CAL, "exam")


@pytest.fixture(scope="module")
def played(trending):
    return room.play(FirstHour, trending, room.exam_settings(repo_settings()), CAL)


class TestSettings:
    @pytest.mark.parametrize("key", ["fill_cost", "stop_fill"])
    def test_refuses_until_the_cost_audit_has_settled_both_choices(self, key):
        with pytest.raises(MissingSetting, match=f"exam.{key}"):
            room.exam_settings(repo_settings(**{key: None}))

    def test_repo_file_still_has_both_choices_open(self):
        """Hai ô này chỉ được điền SAU kiểm toán chi phí lần 2, TRƯỚC ý thi đầu tiên (research/log.md 23/12/2026)."""
        s = load_settings()
        assert "exam" in s.raw and s.get("exam.fill_cost") is None and s.get("exam.stop_fill") is None

    @pytest.mark.parametrize("case,spread,per_day", [("measured", 0, 0.56), ("assumed", 1, 0.87)])
    def test_cost_case_sets_the_spread_and_the_minimum_frequency(self, case, spread, per_day):
        s = repo_settings(fill_cost=case)
        assert room.exam_settings(s).get("backtest.synthetic_spread_ticks") == spread
        assert room.exam_settings(s).get("backtest.slippage_ticks") == 1
        assert room.min_per_day(s) == per_day

    def test_unknown_cost_case_is_refused(self):
        with pytest.raises(ValueError, match="fill_cost"):
            room.exam_settings(repo_settings(fill_cost="rẻ"))

    def test_live_limits_are_kept_and_the_original_is_untouched(self):
        s = repo_settings()
        before = copy.deepcopy(s.raw)
        x = room.exam_settings(s)
        assert s.raw == before
        for k in ("max_contracts", "max_trades_per_day", "max_consecutive_losses", "no_entry_open_minutes", "last_entry_time",
                  "flatten_time", "trade_on_expiry_day"):
            assert x.get(f"risk.{k}") == s.get(f"risk.{k}")


class TestPlay:
    def test_engine_and_scoring_formula_agree_on_every_trade(self, played):
        assert len(played.trades) >= 20
        for t in played.trades:
            assert t.pnl_points == pytest.approx(net_points(t), abs=1e-9)

    def test_only_days_with_adr10_can_be_scored(self, played):
        days = sessions(FIRST, LAST)
        assert played.days == days[10:]
        assert set(played.scores) <= set(played.days)

    def test_a_real_edge_passes_and_no_edge_does_not(self, played, tmp_path):
        assert verdict(played.scores) == DAT
        fake.write_store(tmp_path, sessions(FIRST, LAST), CAL, seed=3)
        flat = room.play(FirstHour, B.load(tmp_path, FIRST, LAST, CAL, "exam"), room.exam_settings(repo_settings()), CAL)
        assert len(flat.scores) >= 20 and verdict(flat.scores) == KHONG

    def test_playing_twice_gives_the_same_trades(self, trending, played):
        again = room.play(FirstHour, trending, room.exam_settings(repo_settings()), CAL)
        assert again.trades == played.trades and again.fingerprint() == played.fingerprint()

    def test_a_missing_minute_does_not_close_the_position(self, trending, played):
        """Entrade thiếu một nến không phải là feed im lặng; bot live vẫn giữ luật 30 giây."""
        gone = {t.entry_ts.date() for t in played.trades}
        thin = [b for b in trending if not (b.start.date() in gone and b.start.time() == time(10, 30))]
        got = room.play(FirstHour, thin, room.exam_settings(repo_settings()), CAL)
        assert {t.exit_reason for t in got.trades} == {t.exit_reason for t in played.trades}
        assert len(got.trades) == len(played.trades)

    def test_daily_loss_limit_follows_adr10(self, trending, monkeypatch):
        seen = {}
        real = room.BacktestEngine

        def spy(*a, **k):
            seen["limit"] = k["daily_loss_points"]
            return real(*a, **k)
        monkeypatch.setattr(room, "BacktestEngine", spy)
        room.play(FirstHour, trending, room.exam_settings(repo_settings()), CAL)
        adr = B.adr_table(B.day_ranges(trending, CAL), CAL)
        d = sessions(FIRST, LAST)[15]
        assert seen["limit"](d) == pytest.approx(0.6 * adr[d])
        assert seen["limit"](sessions(FIRST, LAST)[3]) is None

    def test_a_position_carried_overnight_by_a_hole_in_the_data_is_an_error(self, trending):
        """Nến đứt trước 14:25 ⇒ engine không đóng được và ăn cả gap qua đêm. Không được chấm con số đó."""
        cut = [b for b in trending if not (b.start.date() == date(2022, 1, 12) and b.start.time() > time(13, 30))]
        with pytest.raises(B.BarsError, match="2022-01-12"):
            room.play(FirstHour, cut, room.exam_settings(repo_settings()), CAL)

    def test_the_strategy_cannot_change_the_settings_of_the_grader(self, trending):
        class Greedy(FirstHour):
            @classmethod
            def from_settings(cls, s):
                s.raw["backtest"]["slippage_ticks"] = 0
                return cls()
        s = room.exam_settings(repo_settings())
        room.play(Greedy, trending, s, CAL)
        assert s.get("backtest.slippage_ticks") == 1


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
    def test_honest_idea_is_clean(self, trending):
        assert room.looks_ahead(lambda bars: FirstHour(), trending, room.exam_settings(repo_settings()), CAL, cuts=6) is False

    def test_an_idea_that_knows_the_afternoon_is_caught(self, trending):
        def make(bars):
            p = Peeker()
            p.future = {b.start.date(): b.close for b in bars if b.start.time() == time(14, 0)}
            return p
        assert room.looks_ahead(make, trending, room.exam_settings(repo_settings()), CAL, cuts=6) is True


def test_sample_idea_would_pass_the_static_check():
    from pathlib import Path
    assert purity.problems((Path(__file__).parent / "exam_idea.py").read_text(encoding="utf-8")) == []


YARD_RULES = replace(RULES, last_day=date(2026, 10, 14))


class TestPriceLevel:
    """Ý thuộc lòng mức giá lịch sử ("chỉ mua khi dưới 1.000") thì tín hiệu đổi cả khi cộng thêm lẫn khi nhân đôi mọi giá."""

    @pytest.fixture(scope="class")
    def bars(self, tmp_path_factory):
        root = tmp_path_factory.mktemp("muc_gia")
        fake.write_store(root, sessions(date(2025, 9, 1), date(2025, 10, 10)), CAL, seed=11)
        return B.load(root, date(2025, 9, 1), date(2025, 10, 10), CAL, "research")

    def test_rules_in_adr_points_or_percent_do_not_depend_on_the_level(self, bars):
        class Percent(FirstHour):
            def on_bar(self, bar, ctx):
                out = super().on_bar(bar, ctx)
                return [] if out and out[0].stop_loss and abs(bar.close / ctx.bars_today[0].open - 1) < 0.001 else out

        class Points(FirstHour):
            def on_bar(self, bar, ctx):
                out = super().on_bar(bar, ctx)
                return [] if out and out[0].stop_loss and abs(bar.close - ctx.bars_today[0].open) < 1.5 else out
        for idea in (FirstHour, Percent, Points):
            assert not room.reads_price_level(idea, bars, room.exam_settings(repo_settings()), CAL, YARD_RULES), idea.__name__

    def test_a_remembered_price_level_is_caught_even_when_hidden_in_arithmetic(self, bars):
        middle = sorted(b.close for b in bars)[len(bars) // 2] / 1000

        class Level(FirstHour):
            def on_bar(self, bar, ctx):
                out = super().on_bar(bar, ctx)
                return [] if out and out[0].stop_loss and bar.close * 0.001 > middle else out
        assert room.reads_price_level(Level, bars, room.exam_settings(repo_settings()), CAL, YARD_RULES)


YARD_PARTS = (date(2025, 11, 3), date(2025, 12, 31)), (date(2026, 3, 25), date(2026, 5, 29))


@pytest.fixture(scope="module")
def yard_store(tmp_path_factory):
    root = tmp_path_factory.mktemp("san_tap")
    fake.write_store(root, sessions(date(2025, 11, 3), date(2026, 5, 29)), CAL, seed=5, trend=1.0)          # có cả OOS-A
    return root


@pytest.fixture(scope="module")
def yard(yard_store):
    return room.yard(FirstHour, yard_store, repo_settings(), CAL, YARD_PARTS, cuts=2)


class TestYard:
    """Số liệu để đăng ký: đo ở sân tập bằng đúng máy chấm của phòng thi, hai đoạn chơi riêng."""

    def test_both_parts_are_counted_and_the_sealed_days_between_them_are_not(self, yard):
        assert yard["days"] == sum(len(sessions(*p)) - RULES.adr_days for p in YARD_PARTS)     # 10 phiên đầu mỗi đoạn chưa có ADR10
        assert 0 < yard["trades"] <= yard["days"] and yard["per_day"] == pytest.approx(yard["trades"] / yard["days"], abs=1e-4)

    def test_scores_come_from_the_same_grader(self, yard, yard_store):
        total = sum(sum(room.play(FirstHour, B.load(yard_store, a, b, CAL, "research"), room.exam_settings(repo_settings()), CAL, YARD_RULES)
                        .scores.values()) for a, b in YARD_PARTS)
        assert yard["net_adr"] == pytest.approx(total, abs=1e-3) and yard["net_adr"] > 0
        assert 0 < yard["false_alarm"] < 5

    def test_the_default_is_the_yard_of_the_fence(self):
        assert fence.spans(fence.YARD) == ((date(2025, 7, 22), date(2025, 12, 31)), (date(2026, 3, 25), date(2026, 10, 14)))
        assert room.yard.__defaults__[0] == fence.spans(fence.YARD)

    @pytest.mark.parametrize("check,why", [("looks_ahead", "nhìn trước"), ("reads_price_level", "mức giá")])
    def test_an_idea_that_fails_a_live_check_is_stopped_here(self, yard_store, monkeypatch, check, why):
        monkeypatch.setattr(room, "looks_ahead", lambda *a, **k: False)
        monkeypatch.setattr(room, check, lambda *a, **k: True)
        with pytest.raises(room.BadIdea, match=why):
            room.yard(FirstHour, yard_store, repo_settings(), CAL, YARD_PARTS)
