"""Luật chấm của phòng thi (research/log.md 23/12/2026, luật 3). Chỉ số giả."""
from dataclasses import replace
from datetime import date, datetime, timedelta
from itertools import product

import numpy as np
import pytest

from backtest.exam import rules as R
from backtest.report import TradeRecord
from backtest.validation import block_sign_flip_pvalue

FAST = replace(R.RULES, flips=50_000)          # 2 triệu lần lật chỉ cần ở máy chấm thật; ví dụ dưới đây cách xa ngưỡng


def _trade(day: date, gross: float, entry: float = 1300.0, exit_: float = 1300.0, qty: int = 1) -> TradeRecord:
    ts = datetime(day.year, day.month, day.day, 9, 30)
    return TradeRecord(symbol="VN30F2001", side="LONG", qty=qty, entry_ts=ts, entry_price=entry,
                       exit_ts=ts + timedelta(hours=1), exit_price=exit_, exit_reason="exit", gross_points=gross,
                       fees_vnd=0.0, pnl_vnd=0.0, pnl_points=0.0)


def _weekdays(first: date, last: date) -> list[date]:
    out, d = [], first
    while d <= last:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


class TestApprovedNumbers:
    def test_numbers_are_the_ones_the_user_approved(self):
        r = R.RULES
        assert (r.old_trials, r.quota) == (15, 24)
        assert r.idea_alpha == pytest.approx(0.1 / 39)
        assert r.window_alpha == pytest.approx(0.00128, abs=5e-6)
        assert r.windows == (date(2020, 1, 1), date(2022, 1, 1))
        assert (r.first_day, r.last_day) == (date(2019, 10, 1), date(2025, 7, 21))
        assert r.flips >= 200_000
        assert r.block == 5
        assert r.adr_days == 10
        assert r.day_loss_adr == pytest.approx(0.6)
        assert r.busy_percent == 28 and r.busy_days == (352, 212)

    @pytest.mark.parametrize("sessions, days", [(25, 7), (26, 8), (100, 28), (1, 1)])
    def test_the_minimum_number_of_days_is_rounded_up_without_float_noise(self, sessions, days):
        assert replace(R.RULES, sessions=(sessions,)).busy_days == (days,)

    def test_rules_cannot_be_edited_in_place(self):
        with pytest.raises(AttributeError):
            R.RULES.quota = 99


class TestNetPoints:
    def test_cost_uses_the_price_of_that_time(self):
        t = _trade(date(2020, 3, 2), gross=4.8, entry=1300.2, exit_=1305.0)
        assert R.net_points(t) == pytest.approx(4.8 - 0.125 - 9.24e-5 * (1300.2 + 1305.0))

    def test_two_contracts_pay_twice(self):
        t = _trade(date(2020, 3, 2), gross=9.6, entry=1300.2, exit_=1305.0, qty=2)
        assert R.net_points(t) == pytest.approx(9.6 - 2 * (0.125 + 9.24e-5 * (1300.2 + 1305.0)))

    def test_same_gross_costs_more_when_price_is_higher(self):
        cheap, dear = (_trade(date(2020, 3, 2), 1.0, p, p) for p in (800.0, 2000.0))
        assert R.net_points(dear) < R.net_points(cheap)


class TestDayScores:
    D1, D2 = date(2020, 3, 2), date(2020, 3, 3)

    def test_trades_of_one_day_are_summed_and_divided_by_adr_of_that_day(self):
        trades = [_trade(self.D1, 5.0), _trade(self.D1, -2.0), _trade(self.D2, 1.0)]
        got = R.day_scores(trades, {self.D1: 20.0, self.D2: 10.0})
        cost = 0.125 + 9.24e-5 * 2600
        assert got == pytest.approx({self.D1: (3.0 - 2 * cost) / 20.0, self.D2: (1.0 - cost) / 10.0})

    def test_days_before_2020_are_not_scored(self):
        assert R.day_scores([_trade(date(2019, 12, 31), 5.0)], {date(2019, 12, 31): 10.0}) == {}

    def test_day_without_adr_is_not_scored(self):
        assert R.day_scores([_trade(self.D1, 5.0)], {self.D1: None}) == {}
        assert R.day_scores([_trade(self.D1, 5.0)], {}) == {}

    def test_trade_after_the_exam_window_is_an_error_not_a_silent_drop(self):
        d = date(2025, 7, 22)
        with pytest.raises(ValueError):
            R.day_scores([_trade(d, 5.0)], {d: 10.0})

    def test_non_finite_number_is_an_error(self):
        with pytest.raises(ValueError):
            R.day_scores([_trade(self.D1, float("nan"))], {self.D1: 10.0})

    def test_result_is_in_time_order_whatever_the_input_order(self):
        adr = {self.D1: 10.0, self.D2: 10.0}
        got = R.day_scores([_trade(self.D2, 1.0), _trade(self.D1, 2.0)], adr)
        assert list(got) == [self.D1, self.D2]


class TestFlipPvalue:
    def test_matches_exact_enumeration(self):
        x = np.array([3.0, 1.0, -0.5, 2.0, 0.7, -1.1, 0.4, 2.2, -0.3, 1.6])
        sums = np.array([np.dot(s, np.abs(x)) for s in product((-1, 1), repeat=len(x))])
        exact = np.mean(sums >= x.sum() - 1e-12)
        got = R.flip_pvalue(x, flips=200_000, seed=1)
        assert got == pytest.approx(exact, abs=4 * np.sqrt(exact * (1 - exact) / 200_000) + 1e-5)

    def test_block_version_agrees_with_the_existing_helper(self):
        rng = np.random.default_rng(3)
        x = rng.normal(0.12, 1.0, 303)                       # số ngày KHÔNG chia hết cho 5
        a = R.flip_pvalue(x, block=5, flips=100_000, seed=1)
        b = block_sign_flip_pvalue(x, 5, 40_000, 2)
        assert a == pytest.approx(b, abs=0.01)

    def test_same_seed_same_number_different_seed_different_number(self):
        x = np.random.default_rng(0).normal(0.1, 1.0, 400)
        assert R.flip_pvalue(x, flips=20_000, seed=5) == R.flip_pvalue(x, flips=20_000, seed=5)
        assert R.flip_pvalue(x, flips=20_000, seed=5) != R.flip_pvalue(x, flips=20_000, seed=6)

    def test_p_is_never_zero(self):
        assert R.flip_pvalue(np.ones(200), flips=1_000, seed=1) == pytest.approx(1 / 1_001)

    def test_too_few_days_gives_no_p(self):
        assert R.flip_pvalue(np.array([]), flips=100, seed=1) is None
        assert R.flip_pvalue(np.array([1.0, 2.0]), flips=100, seed=1) is None
        assert R.flip_pvalue(np.zeros(50), flips=100, seed=1) is None


class TestVerdict:
    DAYS = _weekdays(date(2020, 1, 1), date(2025, 7, 21))

    def _scores(self, mean_by_year, sd=1.0, seed=0, ar=0.0):
        rng = np.random.default_rng(seed)
        e = rng.normal(0.0, sd, len(self.DAYS))
        for i in range(1, len(e)):
            e[i] += ar * e[i - 1]
        return {d: float(mean_by_year(d.year) + v) for d, v in zip(self.DAYS, e)}

    def test_no_edge_fails(self):
        assert R.verdict(self._scores(lambda y: 0.0), FAST) == R.KHONG

    def test_steady_edge_passes(self):
        assert R.verdict(self._scores(lambda y: 0.2), FAST) == R.DAT

    def test_edge_only_since_2022_passes_through_the_second_window(self):
        s = self._scores(lambda y: 0.2 if y >= 2022 else -0.2)
        assert R.window_pvalue(list(s.values()), FAST) > FAST.window_alpha      # cửa sổ 2020 một mình thì trượt
        assert R.verdict(s, FAST) == R.DAT

    def test_edge_that_died_in_2022_fails_even_when_the_long_window_is_significant(self):
        s = self._scores(lambda y: 0.6 if y < 2022 else -0.02)
        assert R.window_pvalue(list(s.values()), FAST) < FAST.window_alpha
        assert sum(v for d, v in s.items() if d.year >= 2022) < 0
        assert R.verdict(s, FAST) == R.KHONG

    def test_nothing_traded_fails(self):
        assert R.verdict({}, FAST) == R.KHONG

    @pytest.mark.parametrize("before, since, word", [
        (140, 212, R.DAT), (139, 212, R.KHONG), (300, 211, R.KHONG), (0, 351, R.KHONG), (0, 352, R.DAT)])
    def test_an_idea_must_trade_on_enough_days_of_both_windows(self, before, since, word):
        """Người dùng duyệt 24/12/2026: thưa hơn 28 % số phiên ⇒ KHÔNG, lãi đẹp tới đâu cũng vậy."""
        old, new = ([d for d in self.DAYS if (d.year >= 2022) is late] for late in (False, True))
        rng = np.random.default_rng(3)
        s = {d: float(1.0 + rng.normal(0.0, 0.5)) for d in old[:before] + new[:since]}
        assert min(R.window_pvalue(list(s.values()), FAST), 1.0) < FAST.window_alpha            # chỉ còn số ngày quyết định
        assert R.verdict(s, FAST) == word

    def test_rare_big_losses_that_have_not_happened_yet_do_not_pass(self):
        """Chốt lời 0,7, stop 14: 95 % lệnh thắng, không có lợi thế. Vào lệnh ở 4 % số phiên thì thường chưa gặp lần thua nào."""
        s = {d: 0.5 for d in self.DAYS[::25]}
        assert R.window_pvalue(list(s.values()), FAST) < FAST.window_alpha
        assert R.verdict(s, FAST) == R.KHONG

    def test_order_of_the_mapping_does_not_matter(self):
        s = self._scores(lambda y: 0.09)
        back = dict(reversed(list(s.items())))
        assert R.verdict(s, FAST) == R.verdict(back, FAST)

    def test_dependent_days_use_the_larger_of_the_two_p_values(self):
        """Luật 4 (03/12/2026): |ρ₁| > 2/√n ⇒ thêm lật dấu khối 5 ngày, lấy p lớn hơn."""
        x = list(self._scores(lambda y: 0.13, seed=4, ar=0.45).values())
        plain = R.flip_pvalue(x, flips=FAST.flips, seed=FAST.seed)
        block = R.flip_pvalue(x, block=5, flips=FAST.flips, seed=FAST.seed)
        assert block > plain                                                        # dữ liệu dựng đúng ý định
        assert R.window_pvalue(x, FAST) == block

    def test_independent_days_use_the_plain_p_value(self):
        x = list(self._scores(lambda y: 0.05, seed=9).values())
        plain = R.flip_pvalue(x, flips=FAST.flips, seed=FAST.seed)
        block = R.flip_pvalue(x, block=5, flips=FAST.flips, seed=FAST.seed)
        assert plain != block
        assert R.window_pvalue(x, FAST) == plain


@pytest.mark.parametrize("ps, word", [
    ((0.00128, 1.0), R.DAT), ((1.0, 0.00128), R.DAT), ((0.00129, 0.00129), R.KHONG), ((None, 0.00128), R.DAT), ((None, None), R.KHONG)])
def test_the_pass_mark_is_ten_percent_over_39_ideas_and_two_windows(monkeypatch, ps, word):
    left = iter(ps)
    monkeypatch.setattr(R, "window_pvalue", lambda x, rules: next(left))
    assert R.verdict(dict.fromkeys(TestVerdict.DAYS, 1.0)) == word


def _shape(win, lose, n=4_000, seed=1):
    """Lãi/lỗ hai mức, trung bình 0, mức rung nhẹ 20 %."""
    rng = np.random.default_rng(seed)
    size = np.exp(0.2 * rng.standard_normal(n))
    return np.where(rng.random(n) < lose / (win + lose), win, -lose) * size


def test_both_windows_are_always_computed(monkeypatch):
    """Dừng sớm thì thời gian chạy nói ra ý trượt vì điều kiện nào."""
    seen = []
    monkeypatch.setattr(R, "window_pvalue", lambda x, rules: seen.append(len(x)) or 0.5)
    assert R.verdict({date(2021, 1, 4): 1.0, date(2022, 1, 4): -1.0, date(2022, 1, 5): -1.0}) == R.KHONG
    assert seen == [3, 2]


class TestFalseAlarm:
    """Kiểu lãi lỗ của ý làm luật ĐẠT báo động giả gấp mấy lần mức định 0,1/39."""

    def test_ordinary_shapes_stay_near_the_nominal_rate(self):
        assert 0.7 < R.false_alarm(np.random.default_rng(2).standard_normal(4_000), 1.0, sets=60_000) < 1.2

    def test_many_small_wins_with_rare_big_losses_are_refused(self):
        assert R.false_alarm(_shape(3, 15), 0.56, sets=60_000) > 1.5

    def test_cut_losses_and_long_wins_are_fine(self):
        assert R.false_alarm(_shape(15, 3), 0.56, sets=60_000) < 0.7

    def test_the_forward_run_is_much_easier_to_fool_with_rare_big_losses(self):
        """Ý bỏ qua phòng thi: ba lần nhìn sau 120 / 240 / 480 phiên, lần đầu thường chưa gặp lần thua to nào. Chốt lời bằng nửa stop thì phòng thi
        còn chịu được, bước chạy thử thì không."""
        x = _shape(1, 2, n=4_000)
        assert R.false_alarm(x, 0.5, sets=60_000) < 1.5 < R.false_alarm(x, 0.5, new=True, sets=60_000)
        assert R.false_alarm(_shape(0.7, 14, n=4_000), 0.28, new=True, sets=20_000) > 50

    def test_the_shape_of_the_common_template_is_fine_in_both(self):
        """Khuôn chung: stop 0,4 ADR, ra theo giờ, không chốt lời."""
        path = np.cumsum(np.random.default_rng(4).standard_normal((4_000, 90)) / 1.6 / np.sqrt(240), axis=1)
        hit = path <= -0.4
        x = np.where(hit.any(axis=1), -0.4, path[:, -1])
        assert R.false_alarm(x, 0.5, sets=60_000) < 1 and R.false_alarm(x, 0.5, new=True, sets=60_000) < 1

    def test_the_forward_rate_is_the_rate_of_three_real_looks(self):
        """So với việc chấm thật từng bộ giả: lật dấu ở ba mốc, vượt α/39/3 ở mốc nào cũng tính."""
        x, share, sets = _shape(1, 5, n=4_000), 0.5, 3_000
        rng, hits = np.random.default_rng(6), 0
        v = x - x.mean()
        for _ in range(sets):
            y = v[rng.integers(0, len(v), size=round(480 * share))]
            hits += any(R.flip_pvalue(y[:round(n * share)], 1, 20_000) < R.RULES.idea_alpha / 3 for n in R.RULES.looks)
        real = hits / sets / R.RULES.idea_alpha
        assert R.false_alarm(x, share, new=True, sets=100_000) == pytest.approx(real, rel=0.4) and real > 4

    def test_each_forward_look_gets_a_third_of_the_level_and_nothing_else_is_asked(self):
        """Mỗi lần nhìn 0,1/39/3; điều kiện «tổng lãi từ 2022 dương» là của phòng thi. Lần nhìn đầu sau có mười phiên thì tổng lúc đó âm hay dương gần
        như ngẫu nhiên: đòi nó dương là mất một phần ba số lần lọt."""
        x = np.random.default_rng(2).standard_normal(4_000)
        assert 0.7 < R.false_alarm(x, 1.0, new=True) < 1.05
        assert 0.4 < R.false_alarm(x, 1.0, replace(R.RULES, looks=(10, 440, 480)), new=True) < 0.6

    def test_only_the_shape_counts_not_the_yard_profit_or_the_unit(self):
        x = _shape(5, 10, n=300)
        assert R.false_alarm(x, 0.8, sets=20_000) == pytest.approx(R.false_alarm(7 * x + 3, 0.8, sets=20_000))

    @pytest.mark.parametrize("x", [[], [1.0], [2.0] * 50, [0.0] * 50, [1.0, float("nan"), 2.0]])
    def test_a_shape_that_cannot_be_measured_never_passes(self, x):
        assert R.false_alarm(x, 0.8, sets=1_000) == float("inf")

    def test_the_fast_p_value_matches_the_real_one_near_the_threshold(self):
        """Phép đo dùng công thức gần đúng cho p lật dấu (không lật 2 triệu lần cho từng bộ giả)."""
        rng = np.random.default_rng(5)
        for x in (rng.standard_normal(700), rng.standard_normal(420), _shape(3, 15, 420, 7), _shape(15, 3, 420, 8)):
            x = x - x.mean()
            for z in (2.8, 3.0, 3.2):
                y = x + z * x.std() / len(x) ** 0.5
                real = R.flip_pvalue(y, flips=1_000_000, seed=3)
                fast = float(R._fast_pvalue(np.array([y.sum()]), np.array([(y ** 2).sum()]), np.array([(y ** 4).sum()]))[0])
                assert fast == pytest.approx(real, rel=0.12)
