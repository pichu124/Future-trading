"""Mô phỏng cho bản đề xuất "vòng tự học có kiểm soát" — CHỈ dữ liệu giả, không đọc dữ liệu thị trường.

    python research/self_learning_sim.py              # chạy hết, khoảng một phút
    python research/self_learning_sim.py chon mua     # chỉ vài phần

Không phải lần thử chiến lược ⇒ không tính `n_trials`. Thông số lấy từ số đã ghi trong research/log.md:
độ lệch chuẩn P&L ~10 điểm/lệnh (đo được 9,49 và 12,28), chi phí khứ hồi 0,66 điểm (đo thật), 240 phiên/năm,
1 hợp đồng (1 điểm = 100.000 đ). Tần suất lệnh: 1 lệnh/phiên, hoặc 0,56 = mức tối thiểu được đi thi (phần 6).
Lợi thế "ròng" = sau phí.
"""
from __future__ import annotations

import math
import sys
from statistics import NormalDist

import numpy as np

SD, YEAR, COST = 10.0, 240, 0.66
FMIN = 0.56              # lệnh/phiên tối thiểu để phòng thi có lực 80 % với lợi thế ròng +1,5 (tính ở phần 6)
LOG_RANGE_SD = 0.43      # độ lệch chuẩn log(biên độ ngày / ADR10), suy từ QLIKE 0,0917 của P3: √(2 × 0,0917)


def vn(x: float, d: int = 2, sign: bool = False) -> str:
    return f"{x:{'+' if sign else ''}.{d}f}".replace(".", ",")


# ---------------------------------------------------------------- 1. chọn kẻ thắng backtest ----
def chon():
    """Không ai có lợi thế (lợi thế ròng = −chi phí). Lấy cấu hình có backtest tốt nhất trong K, W = 240 lệnh."""
    rng = np.random.default_rng(1)
    print("1. Chọn cấu hình backtest tốt nhất trong K, khi KHÔNG cấu hình nào có lợi thế (240 lệnh backtest)")
    for k, reps in ((1, 20000), (10, 20000), (100, 20000), (1000, 4000)):
        best = rng.normal(-COST, SD / math.sqrt(240), size=(reps, k)).max(axis=1)
        print(f"   K = {k:>4}: backtest {vn(best.mean(), 2, True)} điểm/lệnh, Sharpe năm "
              f"{vn(best.mean() / SD * math.sqrt(YEAR), 1, True)} → chạy thật {vn(-COST, 2, True)} điểm/lệnh "
              f"({vn(-COST * YEAR, 0, True)} điểm/năm)")


# ------------------------------------------ 2. "học mỗi đêm": phạt chọn lọc chỉ trong đêm đó ----
def moi_dem():
    """Mỗi đêm 4 phương án, backtest trên 240 phiên trượt; nhận nếu p × 4 < 0,10, ≥ 2/4 đoạn dương và hơn cái đang chạy.
    Không phương án nào có lợi thế. rho = tương quan P&L của phương án mới với cái đang chạy (0 = ý tưởng mới hẳn)."""
    print("2. Tự chỉnh mỗi đêm (4 phương án/đêm, chỉ phạt chọn lọc trong đêm), KHÔNG phương án nào có lợi thế")
    k, w, reps, z_min = 4, 240, 800, 1.96
    i = np.arange(reps)

    def gate(x):
        m = x.mean(-1)
        folds = x.reshape(*x.shape[:-1], 4, w // 4).sum(-1)
        return m, (m / x.std(-1) * math.sqrt(w) > z_min) & ((folds > 0).sum(-1) >= 2)

    for rho in (0.0, 0.7, 0.9):
        rng = np.random.default_rng(10)
        c = rng.normal(-COST, SD, (reps, k, w))
        m, ok = gate(c)
        j = m.argmax(1)
        act, first = c[i, j], np.where(ok[i, j], 0, 10 ** 6)
        claim = np.where(ok[i, j], m[i, j], np.nan)
        for t in range(1, YEAR + 1):
            act = np.concatenate([act[:, 1:], rng.normal(-COST, SD, (reps, 1))], 1)
            c = -COST + rho * (act + COST)[:, None, :] + math.sqrt(1 - rho * rho) * rng.normal(0, SD, (reps, k, w))
            m, ok = gate(c)
            j = m.argmax(1)
            take = ok[i, j] & (m[i, j] > act.mean(1))
            act = np.where(take[:, None], c[i, j], act)
            claim = np.where(take & (first == 10 ** 6), m[i, j], claim)
            first = np.where(take & (first == 10 ** 6), t, first)
        print(f"   giống cái đang chạy {rho:.0%}: có cái 'đạt kiểm định' sau 20 / 60 / 120 / 240 đêm: "
              + " / ".join(f"{100 * np.mean(first <= n):.0f}%" for n in (20, 60, 120, 240))
              + f"; lúc đạt khoe {vn(float(np.nanmean(claim)), 1, True)} điểm/lệnh, thật {vn(-COST, 2, True)}")


# ----------------------------------------------- 3. hai kiểu thị trường, AI hoàn hảo làm được gì ----
def mua():
    """Chiến lược theo đà lãi +e ở kiểu 1, −e ở kiểu 2 (trước phí), kiểu đổi sau TB D phiên. Bộ lọc Bayes biết đúng
    e, D, sd = trần trên của mọi cách học chỉ từ P&L; đứng ngoài khi kỳ vọng không bù phí."""
    rng = np.random.default_rng(2)
    print("3. Thị trường đổi qua lại hai kiểu; bộ lọc tối ưu (biết trước mọi thông số) so với không đổi (−158 điểm/năm)")
    t_max, reps, burn = 2400, 600, 240
    for e in (1.0, 2.0, 3.0):
        for d in (20, 60, 120):
            s = np.where(rng.random(reps) < 0.5, 1.0, -1.0)
            p, h = np.full(reps, 0.5), 1.0 / d
            net = np.zeros((reps, t_max))
            for t in range(t_max):
                s = np.where(rng.random(reps) < h, -s, s)
                y = e * s + rng.normal(0, SD, reps)
                p = p * (1 - h) + (1 - p) * h
                edge = e * (2 * p - 1)
                net[:, t] = np.where(np.abs(edge) > COST, np.sign(edge) * y - COST, 0.0)
                a, b = np.exp(-(y - e) ** 2 / (2 * SD ** 2)), np.exp(-(y + e) ** 2 / (2 * SD ** 2))
                p = p * a / (p * a + (1 - p) * b)
            x = net[:, burn:]
            print(f"   lợi thế ±{vn(e, 0)} điểm trước phí, mỗi kiểu dài ~{d:>3} phiên: {vn(x.mean() * YEAR, 0, True):>5} điểm/năm, "
                  f"Sharpe {vn(x.mean() / x.std() * math.sqrt(YEAR), 1)}")


# ------------------------------------------------ 4. nhận ra thay đổi: biến động so với lợi thế ----
def _delay(rng, mu, sd, k, h, reps, t_max, phi=0.0):
    """phi = tương quan giữa hai ngày liền nhau (0 = các ngày độc lập)."""
    c, out = np.zeros(reps), np.full(reps, t_max)
    e = rng.normal(0.0, sd, reps) if phi else 0.0
    for t in range(t_max):
        e = phi * e + math.sqrt(1 - phi * phi) * rng.normal(0.0, sd, reps)
        c = np.maximum(0.0, c + k - mu - e)
        out[(c > h) & (out == t_max)] = t + 1
        if (out < t_max).all():
            break
    return out


def _limit(rng, mu, sd, k, target=720, reps=800, t_max=5000, phi=0.0):
    lo, hi = 0.5 * sd, 40 * sd
    for _ in range(14):
        h = (lo + hi) / 2
        lo, hi = (h, hi) if _delay(rng, mu, sd, k, h, reps, t_max, phi).mean() < target else (lo, h)
    return (lo + hi) / 2


def nhan_ra():
    """CUSUM, cùng mức báo động giả: trung bình 1 lần / 720 phiên (biên độ) hay 720 lệnh (lợi thế)."""
    rng = np.random.default_rng(3)
    print("4. Mất bao lâu để nhận ra thay đổi (CUSUM, báo động giả trung bình 1 lần / 720 phiên hay 720 lệnh)")
    for phi in (0.0, 0.3, 0.6):
        for r in (1.5, 2.0):
            mu1 = -math.log(r)
            d = _delay(rng, mu1, LOG_RANGE_SD, mu1 / 2, _limit(rng, 0.0, LOG_RANGE_SD, mu1 / 2, phi=phi), 4000, 400, phi)
            print(f"   biên độ ngày tăng {vn(r, 1)} lần, tương quan hai ngày liền nhau {vn(phi, 1)}: trung bình {vn(d.mean(), 0)} phiên")
    for mu0 in (3.0, 1.5, 1.0):
        k = (mu0 - COST) / 2
        h = _limit(rng, mu0, SD, k)
        d, fine = _delay(rng, -COST, SD, k, h, 4000, 3000), _delay(rng, mu0, SD, k, h, 4000, 481)
        print(f"   lợi thế ròng {vn(mu0, 1, True)} điểm/lệnh biến mất (còn {vn(-COST, 2, True)}): trung bình {vn(d.mean(), 0)} "
              f"lệnh, lỗ trong lúc chưa biết ~{vn(d.mean() * COST, 0)} điểm; còn tốt mà bị tắt oan trong 240 / 480 lệnh: "
              f"{100 * np.mean(fine <= 240):.0f}% / {100 * np.mean(fine <= 480):.0f}%")


# ---------------------------------------------------- 5. người học: luật chọn cố định trên kho ----
FREQ = np.array([1.75, 0.58, 0.49, 0.39, 0.39, 0.18, 0.08])    # lệnh/phiên đo được của 7 họ chiến lược trong repo


def _learner(rng, k, pi, e, look=120, real=False, reps=120, t_max=1800, burn=480, d_on=120):
    """Mỗi phiên lấy chiến lược có TB `look` lệnh gần nhất tốt nhất (tính theo sai số chuẩn); chỉ giao dịch khi vượt 2 sai số
    chuẩn. Trả (điểm/năm có cổng, điểm/năm luôn giao dịch). real=True: tần suất thật, chiến lược cùng họ bật/tắt cùng lúc."""
    fam = np.arange(k) % 7 if real else np.arange(k)
    f = FREQ[fam] if real else np.ones(k)
    n_f = fam.max() + 1
    up = pi / (1 - pi) / d_on
    on = np.zeros((t_max, reps, n_f), bool)
    s = rng.random((reps, n_f)) < pi
    for t in range(t_max):
        u = rng.random((reps, n_f))
        s = np.where(s, u >= 1 / d_on, u < up)
        on[t] = s
    n = np.floor(f) + (rng.random((t_max, reps, k)) < f - np.floor(f))
    x = n * np.where(on[:, :, fam], e, -COST) + np.sqrt(n) * rng.normal(0, SD, (t_max, reps, k))
    cn, cx = np.concatenate([np.zeros((1, reps, k)), n.cumsum(0)]), np.concatenate([np.zeros((1, reps, k)), x.cumsum(0)])
    w = np.minimum(np.ceil(look / f).astype(int), burn)
    gate, naive, i, kk = np.zeros((t_max, reps)), np.zeros((t_max, reps)), np.arange(reps), np.arange(k)
    for t in range(burn, t_max):
        nn, xx = cn[t] - cn[t - w, :, kk].T, cx[t] - cx[t - w, :, kk].T
        z = np.where(nn >= look / 2, xx / np.maximum(nn, 1) / (SD / np.sqrt(np.maximum(nn, 1))), -9.0)
        j = z.argmax(1)
        naive[t] = np.where(z[i, j] > -9, x[t, i, j], 0.0)
        gate[t] = np.where(z[i, j] > 2, x[t, i, j], 0.0)
    return gate[burn:].mean() * YEAR, naive[burn:].mean() * YEAR


def nguoi_hoc():
    print("5. Máy chọn chiến lược theo kết quả gần đây, 1 HĐ (điểm/năm): chỉ giao dịch khi đủ chắc | luôn dùng cái đang tốt nhất")
    cases = [("lý tưởng: 50 cái độc lập, 1 lệnh/phiên", 50, False), ("thực tế: 50 cái thuộc 7 họ, tần suất thật", 50, True)]
    for i, (name, k, real) in enumerate(cases):
        for pi, e in ((0.0, 1.5), (0.05, 1.5), (0.05, 3.0)):
            a, b = _learner(np.random.default_rng(40 + i), k, pi, e, real=real)
            print(f"   {name}; {pi:.0%} thời gian có lợi thế {vn(e, 1, True)}: {vn(a, 0, True):>5} | {vn(b, 0, True):>5}")


# ------------------------------------------------ 6. phòng thi: 1.603 phiên chưa ai chạy ----
#         số phiên, biên độ ngày TB, mức giá TB (điểm) từng năm của kho nến 1 phút 08/2018 → 21/07/2025 (chỉ đếm cấu trúc, 23/12/2026)
EXAM = np.array([(98, 11.6, 925), (250, 7.9, 890), (249, 15.5, 832), (250, 24.9, 1385), (249, 24.0, 1271), (126, 19.0, 1092),
                 (247, 14.5, 1284), (134, 18.3, 1381)], float)
DAYS, ADR, PRICE = EXAM.T
ADR_NOW, OLD_TRIALS, QUOTA = 25.0, 15, 24
WARM, N1, N2 = (int(DAYS[a:b].sum()) for a, b in ((0, 2), (2, 4), (4, 8)))     # 2018–2019 không chấm; 2020–2021; từ 2022
Z2 = NormalDist().inv_cdf(1 - 0.1 / (OLD_TRIALS + QUOTA) / 2)
COST_THEN = 0.19 + 0.125 + 2 * 9.24e-5 * PRICE      # chi phí khứ hồi theo giá lúc đó: khớp 0,19 + phí cố định 0,125 + thuế theo giá
DRAG = COST_THEN * ADR_NOW / ADR - COST             # phí (tính theo biên độ) nặng hơn hôm nay bao nhiêu, quy về điểm ở biên độ 25
D1, D2 = (np.average(DRAG[a:b], weights=DAYS[a:b]) for a, b in ((2, 4), (4, 8)))


def dat(b, c, n1, n2):
    """Luật ĐẠT: cửa sổ từ 2020 hoặc cửa sổ từ 2022 (đều tới 07/2025) vượt α/2, VÀ tổng từ 2022 dương. b, c = tổng lãi ròng 2020–2021
    và từ 2022, theo đơn vị biên độ ngày."""
    return (((b + c) / SD / np.sqrt(n1 + n2) > Z2) | (c / SD / np.sqrt(n2) > Z2)) & (c > 0)


def phong_thi():
    """Lợi thế gộp và nhiễu tỉ lệ với biên độ ngày. Máy chấm lấy lãi ròng thật (phí theo giá lúc đó) chia cho biên độ ngày. α = 0,1 chia cho
    15 lần thử cũ + quỹ 24 lần thử mới, rồi chia đôi cho hai cửa sổ khai trước. "Lợi thế" = điểm/lệnh, ròng, ở biên độ và phí hôm nay."""
    rng, r, nd = np.random.default_rng(6), 40000, NormalDist()
    z1, z_old = nd.inv_cdf(1 - 0.1 / (OLD_TRIALS + QUOTA)), nd.inv_cdf(1 - 0.1 / 16)
    wide = [np.average(ADR_NOW / ADR[a:b], weights=DAYS[a:b]) for a, b in ((2, 4), (4, 8))]
    one = lambda b, c, n1, n2: (b + c) / SD / np.sqrt(n1 + n2) > z1

    def power(f, before, after, rule=dat, extra=0.0, reps=r):    # lợi thế trước / từ 2022; extra = điểm phí máy chấm tính dư
        n1, n2 = rng.binomial(N1, f, reps), rng.binomial(N2, f, reps)
        m1, m2 = before - D1 - extra * wide[0], after - D2 - extra * wide[1]
        return 100 * np.mean(rule(rng.normal(m1 * n1, SD * np.sqrt(n1)), rng.normal(m2 * n2, SD * np.sqrt(n2)), n1, n2))

    def first(ok, lo, hi):                                        # giá trị nhỏ nhất (bước 0,01) đạt điều kiện
        while hi - lo > 1:
            mid = (lo + hi) // 2
            lo, hi = (lo, mid) if ok(mid / 100) else (mid, hi)
        return hi / 100

    print(f"6. Phòng thi: chấm {N1 + N2} phiên từ 2020 và {N2} phiên từ 2022 (thêm {WARM} phiên 2018–2019 không chấm)")
    print("   Chi phí khứ hồi theo giá lúc đó: " + " · ".join(f"{y} {vn(c)}" for y, c in zip(range(2018, 2026), COST_THEN)))
    for f in (1.0, FMIN):
        for net in (-COST, 0.0, 1.0, 1.5, 2.0):
            old = 100 * (1 - nd.cdf(z_old - net / SD * math.sqrt(105 * f)))
            print(f"   {vn(f)} lệnh/phiên, lợi thế {vn(net, 2, True)}: sống từ 2020 {vn(power(f, net, net), 1)}% (chỉ một cửa sổ từ 2020: "
                  f"{vn(power(f, net, net, one), 1)}%) · chỉ sống từ 2022 {vn(power(f, -COST, net), 1)}% (một cửa sổ "
                  f"{vn(power(f, -COST, net, one), 1)}%) · cửa sổ 105 phiên như trước {vn(old, 0)}%")
    for f in (1.0, FMIN):
        e = [first(lambda x: power(f, x, x) >= goal, 0, 500) for goal in (80, 50)]
        print(f"   {vn(f)} lệnh/phiên: lợi thế nhỏ nhất bắt được 80% là +{vn(e[0])}, bắt được 50% là +{vn(e[1])} "
              f"(cửa sổ 105 phiên, 80%: +{vn((z_old + 0.8416) * SD / math.sqrt(105 * f))})")
    for f in (1.0, FMIN):
        out = []
        for year in (2023, 2024):                                 # lợi thế mới có từ một năm nào đó; trước đó gộp 0
            y = np.arange(2022, 2026)
            after = np.average(np.where(y >= year, 2.0, -COST), weights=DAYS[4:])
            out.append(f"từ {year} {vn(power(f, -COST, after), 0)}%")
        print(f"   {vn(f)} lệnh/phiên, lợi thế +2,0 nhưng mới có: " + " · ".join(out))
    e = [first(lambda x: power(x, 1.5, 1.5, extra=d) >= 80, 10, 100) for d in (0.0, 0.21)]
    print(f"   Lợi thế +1,5 cần ít nhất {vn(e[0])} lệnh/phiên để có lực 80%; {vn(e[1])} nếu máy chấm tính dư 0,21 điểm phí")

    # ý vô ích hoặc đã chết: luật đang đề xuất so với luật đơn giản (cả kho 1.603 phiên, phí theo tỉ lệ hôm nay, không đòi từ 2022 phải dương)
    y = np.arange(2018, 2026)
    part = [y < 2020, (y >= 2020) & (y < 2022), y >= 2022]
    for f in (1.0, FMIN):
        for name, g in (("vừa đủ phí của chính năm đó, 0 đồng mỗi năm", COST_THEN * ADR_NOW / ADR),
                        ("ăn 0,66 điểm cố định mọi năm, vừa đủ phí hôm nay", COST * ADR_NOW / ADR),
                        ("có +1,5 tới hết 2021 rồi hết", np.where(y < 2022, 1.5 + COST, 0.0)),
                        ("có +2,0 tới hết 2021 rồi hết", np.where(y < 2022, 2.0 + COST, 0.0))):
            m = [f * DAYS[k].sum() for k in part]
            noise = [rng.normal(0, SD * math.sqrt(q), 200000) for q in m]
            a, b = ([(f * DAYS * (g - cost))[k].sum() + e for k, e in zip(part, noise)] for cost in (COST, COST_THEN * ADR_NOW / ADR))
            simple = (sum(a) / SD / math.sqrt(sum(m)) > Z2) | (a[2] / SD / math.sqrt(m[2]) > Z2)
            print(f"   Ý {name}, {vn(f)} lệnh/phiên: luật đơn giản {vn(100 * simple.mean(), 1)}% → luật đề xuất "
                  f"{vn(100 * dat(b[1], b[2], m[1], m[2]).mean(), 2)}%")

    a, c = (np.repeat(v[2:], DAYS[2:].astype(int)) for v in (ADR, COST_THEN))
    for net in (1.0, 1.5):
        e = rng.normal((net + COST) / ADR_NOW, SD / ADR_NOW, (4000, len(a))) - c / a
        raw, nor = (100 * np.mean(x.mean(1) / x.std(1) * math.sqrt(len(a)) > z1) for x in (e * a, e))
        print(f"   Chấm bằng điểm thô thay vì chia cho biên độ ngày (1 lệnh/phiên, {vn(net, 1, True)}, một cửa sổ): {vn(raw, 0)}% thay vì {vn(nor, 0)}%")
    for f in (1.0, FMIN):
        for net in (1.0, 1.5):
            out = [power(f, net, net, extra=d) for d in (0.0, 0.21, 0.42)]     # 0,87 − 0,66; thêm khớp theo nến kém tick ~0,21
            print(f"   Máy chấm tính phí cao hơn thật ({vn(f)} lệnh/phiên, lợi thế thật {vn(net, 1, True)}): đúng phí {vn(out[0], 0)}% · "
                  f"dư 0,21 điểm {vn(out[1], 0)}% · dư 0,42 điểm {vn(out[2], 0)}%")


# ------------------------------------------- 7. xác nhận tiến về phía trước: nhìn mỗi ngày hay 3 lần ----
def xac_nhan():
    """Ý tưởng chạy thử trên phiên mới. Nhìn 3 lần khai trước (120/240/480 phiên), mỗi lần α = 0,1/3. Ý không qua phòng thi
    phải đạt mức chặt α = 0,1/39/3 mỗi lần nhìn."""
    rng, looks, z3 = np.random.default_rng(7), (120, 240, 480), NormalDist().inv_cdf(1 - 0.1 / 3)
    strict = NormalDist().inv_cdf(1 - 0.1 / (OLD_TRIALS + QUOTA) / 3)
    print("7. Xác nhận trên phiên mới: đã ĐẠT sau 120 / 240 / 480 phiên (3 lần nhìn, mỗi lần 0,1/3)")
    for f in (1.0, FMIN):
        for net in (-COST, 0.0, 1.0, 1.5, 2.0):
            x = np.where(rng.random((20000, 480)) < f, rng.normal(net, SD, (20000, 480)), 0.0).cumsum(1)
            z = np.stack([x[:, n - 1] / (SD * math.sqrt(n * f)) for n in looks], 1)
            hard = np.mean((z > strict).any(1))
            print(f"   {vn(f, 2)} lệnh/phiên, lợi thế {vn(net, 2, True)}: "
                  + " / ".join(f"{100 * (z[:, :i + 1] > z3).any(1).mean():.0f}%" for i in range(3))
                  + f"; ý bỏ qua phòng thi, mức chặt, sau 480 phiên: {vn(100 * hard, 1 if hard < .02 else 0)}%")
    y = rng.normal(0, SD, (8000, 240))
    n, s = np.arange(1, 241), y.cumsum(1)
    z = s / np.sqrt(n) / np.sqrt(np.maximum((y * y).cumsum(1) / n - (s / n) ** 2, 1e-9))
    print(f"   Nếu xem p-value thường MỖI NGÀY và dừng khi p < 0,10 (lệnh 30 → 240): báo động giả "
          f"{vn(100 * np.mean((z[:, 29:] > 1.2816).any(1)), 0)}% thay vì 10%")


# ------------------------------------ 8. cả bộ học là MỘT thí sinh của phòng thi ----
def ca_bo_hoc():
    """Kho 24 luật đóng băng + một luật chọn đóng băng, phát lại một lần: học từ 08/2018, chấm từ 2020 bằng cùng luật ĐẠT.
    Mỗi phiên lấy luật có tín hiệu và kết quả tốt nhất (≥ 60 lệnh, > 2 sai số chuẩn), không thì đứng ngoài. Tính là một lần thử."""
    total, k, reps, drag = WARM + N1 + N2, 24, 300, np.repeat(DRAG, DAYS.astype(int))
    print("8. Cả bộ học là một thí sinh (24 luật): xác suất ĐẠT nếu nhớ toàn bộ | chỉ nhớ 120 lệnh gần nhất")
    for i, (name, d, e, f) in enumerate([("không luật nào có lợi thế", None, 0.0, 1.0),
                                         ("một luật có lợi thế bền", 0, 1.5, FMIN), ("một luật có lợi thế bền", 0, 1.5, 1.0),
                                         ("lợi thế đổi chỗ sau ~120 phiên", 120, 1.5, 1.0),
                                         ("lợi thế đổi chỗ sau ~120 phiên", 120, 3.0, 1.0)]):
        rng = np.random.default_rng(80 + i)
        who, r = rng.integers(0, k, reps), np.arange(reps)
        mu = np.full((total, reps, k), -COST)
        for t in range(total):
            if d:
                who = np.where(rng.random(reps) < 1 / d, rng.integers(0, k, reps), who)
            if d is not None:
                mu[t, r, who] = e
        n = (rng.random((total, reps, k)) < f).astype(float)
        x = n * (mu - drag[:, None, None] + rng.normal(0, SD, (total, reps, k)))
        cn, cx = (np.concatenate([np.zeros((1, reps, k)), a.cumsum(0)]) for a in (n, x))
        out = []
        for mem in (total, math.ceil(120 / f)):
            pnl = np.zeros((total, reps))
            for t in range(total):
                b = max(0, t - mem)
                nn, xx = cn[t] - cn[b], cx[t] - cx[b]
                z = np.where((n[t] > 0) & (nn >= 60), xx / np.sqrt(np.maximum(nn, 1)) / SD, -9.0)
                j = z.argmax(1)
                pnl[t] = np.where(z[r, j] > 2, x[t, r, j], 0.0)
            c, b = pnl[WARM + N1:], pnl[WARM:]
            z = [y.sum(0) / np.sqrt(np.maximum((y * y).sum(0), 1e-9)) for y in (b, c)]
            out.append(f"{100 * np.mean(((z[0] > Z2) | (z[1] > Z2)) & (c.sum(0) > 0)):.0f}%")
        print(f"   {name}{'' if d is None else ' ' + vn(e, 1, True)}, {vn(f, 2)} tín hiệu/phiên mỗi luật: {out[0]:>4} | {out[1]:>4}")


# --------------------------- 9. cho AI thử thoải mái ở sân tập rồi mới thi: được thêm gì ----
def san_tap():
    """M ý tưởng thuộc K họ; họ có lợi thế thật với tỉ lệ p, ý cùng họ chung lợi thế và có nhiễu dính nhau 0,5. Mọi ý đúng mức
    tối thiểu 0,56 lệnh/phiên.
    Sân tập 250 phiên: 24 ý có kết quả tốt nhất và > 0 được đi thi. So với gửi thẳng 24 ý đi thi.
    Lợi thế thật có mặt ở sân tập và ở phòng thi từ 2020, hoặc chỉ từ 2022."""
    rng, reps, f, rho = np.random.default_rng(9), 4000, FMIN, 0.5
    n0, n1, n2 = f * 250, f * N1, f * N2

    def mean(mu, n, fam, k):                 # trung bình mỗi lệnh: nhiễu riêng + nhiễu chung của họ (họ một ý ⇒ chỉ nhiễu riêng)
        w = rho if k < mu.shape[1] else 0.0
        z = math.sqrt(1 - w) * rng.normal(size=mu.shape) + math.sqrt(w) * np.take_along_axis(rng.normal(size=(reps, k)), fam, 1)
        return mu + z * SD / math.sqrt(n)

    print("9. Sân tập rồi mới thi (0,56 lệnh/phiên): xác suất tìm được ≥ 1 ý thật, lợi thế sống từ 2020 | chỉ từ 2022 · có ý giả lọt")
    for m, k, p, edge, bad in ((24, 24, .01, 1.5, -COST), (240, 240, .01, 1.5, -COST), (24, 24, .002, 1.5, -COST),
                               (240, 240, .002, 1.5, -COST), (240, 240, 0., 1.5, 0.), (24, 24, .01, 1.0, -COST),
                               (240, 240, .01, 1.0, -COST), (240, 60, .01, 1.5, -COST), (240, 24, .01, 1.5, -COST),
                               (240, 7, .01, 1.5, -COST)):
        fam = np.broadcast_to(np.arange(m) % k, (reps, m))
        good = np.take_along_axis(rng.random((reps, k)) < p, fam, 1)
        mu = np.where(good, edge, bad)
        seen = mean(mu, n0, fam, k)
        top = np.argsort(-seen, 1)[:, :QUOTA]
        pick = lambda x: np.take_along_axis(x, top, 1)
        sent, g, mu_t, fam_t, out = (pick(seen) > 0) | (m == QUOTA), pick(good), pick(mu), pick(fam), []
        if m > QUOTA and p == 0:
            print(f"   Sân tập khoe khoang: {QUOTA} ý đẹp nhất trong {m} ý vô ích, thật {vn(-COST, 2, True)}, hiện lãi trung bình "
                  f"{vn(pick(seen).mean() - COST, 1, True)} điểm/lệnh")
        for early in (mu_t, np.where(g, -COST, mu_t)):
            s1, s2 = (mean(early, n1, fam_t, k) - D1) * n1, (mean(mu_t, n2, fam_t, k) - D2) * n2
            ok = sent & dat(s1, s2, n1, n2)
            out.append((np.mean((ok & g).any(1)), np.mean((ok & ~g).any(1))))
        kind = "gửi thẳng" if m == QUOTA else "qua sân tập"
        print(f"   {m:>3} ý / {k:>3} họ {kind}, {vn(100 * p, 1)}% có thật {vn(edge, 1, True)}, ý giả {vn(bad, 2, True)}: "
              f"{100 * out[0][0]:.0f}% | {100 * out[1][0]:.0f}% · {vn(100 * out[0][1], 1)}%  (trần: có ý thật để tìm {100 * good.any(1).mean():.0f}%)")
    out = []
    for m in (240, 1000, 10000):                                 # luôn đúng 2 ý thật (cột 0, 1); còn lại vô ích
        hit, runs = 0, 2000
        for _ in range(runs):
            seen = rng.normal(-COST, SD / math.sqrt(n0), m)
            seen[:2] += 1.5 + COST
            real = [j for j in np.argpartition(-seen, QUOTA)[:QUOTA] if j < 2 and seen[j] > 0]
            s1, s2 = rng.normal((1.5 - D1) * n1, SD * math.sqrt(n1), len(real)), rng.normal((1.5 - D2) * n2, SD * math.sqrt(n2), len(real))
            hit += bool(dat(s1, s2, n1, n2).any())
        out.append(f"{m} ý {100 * hit / runs:.0f}%")
    print("   Luôn chỉ có đúng 2 ý thật (+1,5), thêm ý vô ích vào sân tập rồi thi 24 ý đẹp nhất: tìm được ý thật " + " · ".join(out))


# --------------------------- 10. chiến lược tốt vẫn sụt giảm bao nhiêu ----
def sut_giam():
    """1 lệnh/phiên, lợi thế thật và không đổi: trong 240 lệnh, xác suất từng sụt quá mức trần tính từ đỉnh vốn."""
    rng = np.random.default_rng(10)
    print("10. Chiến lược TỐT (lợi thế thật, không đổi) chạm trần sụt giảm trong 240 lệnh, 1 hợp đồng")
    for net in (1.0, 1.5, 2.0):
        x = np.concatenate([np.zeros((20000, 1)), rng.normal(net, SD, (20000, 240)).cumsum(1)], 1)
        dd = (np.maximum.accumulate(x, 1) - x).max(1)
        print(f"   lợi thế {vn(net, 1, True)} điểm/lệnh: " + " · ".join(f"trần {t} điểm {100 * np.mean(dd >= t):.0f}%" for t in (50, 100, 150, 200)))
    for net, f in ((0.45, FMIN), (1.0, FMIN), (1.0, 1.0), (1.5, 1.0)):
        year, sd = net * f * YEAR, SD * math.sqrt(f * YEAR)
        print(f"   chiến lược thật {vn(net, 2, True)} điểm/lệnh, {vn(f)} lệnh/phiên: lãi {year:.0f} ± {sd:.0f} điểm/năm; "
              f"năm lỗ {100 * NormalDist(year, sd).cdf(0):.0f}%, năm kém gửi tiết kiệm (60 điểm) {100 * NormalDist(year, sd).cdf(60):.0f}%")


# --------------------------- 11. cả quy trình theo tháng: bao lâu thì có một ý thật đã xác nhận xong ----
def quy_trinh():
    """Mỗi tháng AI thử 10 ý mới ở sân tập, gửi thi ý đẹp nhất chưa gửi (nếu lãi > 0), trong 24 tháng. ĐẠT thì chạy thử từ tháng sau, nhìn sau
    120 / 240 / 480 phiên (6 / 12 / 24 tháng). Lợi thế thật có mặt từ 2020 tới nay; ý không thật lỗ đúng bằng phí."""
    reps, months, per = 20000, 24, 10
    z3, looks, r = NormalDist().inv_cdf(1 - 0.1 / 3), np.array([120, 240, 480]), np.arange(reps)
    print("11. Cả quy trình, 10 ý/tháng trong 24 tháng, mỗi tháng thi 1 ý: xác suất có ý THẬT đã ĐẠT phòng thi · đã xác nhận xong trên phiên mới")
    for i, (p, edge, k, f) in enumerate([(p, e, k, f) for f in (1.0, FMIN) for p, e, k in
                                         ((.01, 1.5, 240), (.002, 1.5, 240), (.002, 1.0, 240), (.002, 1.5, 60))]):
        rng, m = np.random.default_rng(110 + i), per * months
        good = (rng.random((reps, k)) < p)[:, np.arange(m) % k]
        mu = np.where(good, edge, -COST)
        noise = lambda n: rng.normal(0, SD * math.sqrt(f * n), (reps, m))
        yard = mu * f * 250 + noise(250)
        passed = dat((mu - D1) * f * N1 + noise(N1), (mu - D2) * f * N2 + noise(N2), f * N1, f * N2)
        live = np.cumsum([mu * f * n + noise(n) for n in np.diff(looks, prepend=0)], 0)
        ok = live / (SD * np.sqrt(f * looks))[:, None, None] > z3
        wait = np.select([ok[0], ok[1], ok[2]], [6, 12, 24], 10 ** 6)          # tháng cần để xác nhận xong
        sent, exam, done = np.zeros((reps, m), bool), np.full(reps, 10 ** 6), np.full(reps, 10 ** 6)
        for t in range(1, months + 1):
            seen = np.where(sent[:, :per * t], -np.inf, yard[:, :per * t])
            j = seen.argmax(1)
            go = seen[r, j] > 0
            sent[r, j] |= go
            hit = go & passed[r, j] & good[r, j]
            exam, done = np.where(hit, np.minimum(exam, t), exam), np.where(hit, np.minimum(done, t + wait[r, j]), done)
        print(f"   {vn(f)} lệnh/phiên, {vn(100 * p, 1)}% kiểu ý có thật {vn(edge, 1, True)}, {k} kiểu: ĐẠT {100 * np.mean(exam <= 24):.0f}% · xác nhận xong sau "
              + " / ".join(f"{q // 12} năm {100 * np.mean(done <= q):.0f}%" for q in (12, 24, 48)))


# --------------------------- 12. ba đường làm hỏng phòng thi ----
def ro_ri():
    """Mọi ý đều vô ích, đúng 0 sau phí (1 lệnh/phiên). Lọt = có ít nhất một ý ĐẠT."""
    rng = np.random.default_rng(12)
    draw = lambda reps, m: (rng.normal(0, SD * math.sqrt(N1), (reps, m)), rng.normal(0, SD * math.sqrt(N2), (reps, m)))
    print("12. Ba đường làm hỏng phòng thi, khi mọi ý đều vô ích (đúng 0 sau phí)")
    b, c = draw(100000, QUOTA)
    print(f"   làm đúng luật, thi {QUOTA} ý: lọt {100 * np.mean(dat(b, c, N1, N2).any(1)):.0f}%")
    b, c = draw(100000, QUOTA - 1)                               # đã thấy lãi lỗ của 23 ý trượt rồi ghép thành ý thứ 24
    for name, w in (("ghép các ý có lãi", (b + c > 0).astype(float)), ("ghép tất cả, đảo chiều ý lỗ", np.sign(b + c))):
        k = np.sqrt((w * w).sum(1))
        print(f"   lộ lãi lỗ của {QUOTA - 1} ý trượt rồi {name}: ý ghép lọt {100 * np.mean(dat((b * w).sum(1) / k, (c * w).sum(1) / k, N1, N2)):.0f}%")
    b, c = draw(20000, 240)
    z = (b + c) / SD / math.sqrt(N1 + N2)
    for q in (0.1, 0.3):                                         # AI nhớ lờ mờ lịch sử: điểm nhớ tương quan q với kết quả thật
        top = np.argpartition(-(q * z + math.sqrt(1 - q * q) * rng.normal(size=z.shape)), QUOTA, 1)[:, :QUOTA]
        print(f"   chọn 24/240 ý theo trí nhớ về lịch sử, tương quan {vn(q, 1)} với kết quả thật: lọt "
              f"{100 * np.mean(np.take_along_axis(dat(b, c, N1, N2), top, 1).any(1)):.0f}%")
    p = 0.1 / (OLD_TRIALS + QUOTA)
    for name, win, loss in (("thắng 10 / thua 10", 10.0, 10.0), ("thắng 3 / thua 15", 3.0, 15.0), ("thắng 1,5 / thua 15", 1.5, 15.0)):
        n1, n2, h = round(FMIN * N1), round(FMIN * N2), loss / (win + loss)
        k1, k2 = rng.binomial(n1, h, 10 ** 6), rng.binomial(n2, h, 10 ** 6)
        s1, s2 = k1 * win - (n1 - k1) * loss, k2 * win - (n2 - k2) * loss
        v1, v2 = k1 * win ** 2 + (n1 - k1) * loss ** 2, k2 * win ** 2 + (n2 - k2) * loss ** 2
        ok = (((s1 + s2) / np.sqrt(v1 + v2) > Z2) | (s2 / np.sqrt(v2) > Z2)) & (s2 > 0)
        print(f"   kiểu lãi lỗ lệch, {name} điểm (0,56 lệnh/phiên): mỗi ý lọt {vn(100 * ok.mean())}%, mức định là {vn(100 * p)}%")


# --------------------------- 13. tự tắt: trần sụt giảm hay CUSUM ----
def tu_tat():
    """1 hợp đồng, 1 điểm = 0,1 triệu. CUSUM với k = 0 chính là trần sụt giảm tính từ đỉnh, nên so hai luật là so hai giá trị của k ở cùng mức
    tắt oan. Lợi thế mất hẳn sau 240 lệnh: còn đúng −chi phí."""
    n, k = 20000, (1.0 - COST) / 2
    late = lambda seed: np.random.default_rng(seed).normal(0, SD, (n, 960)).astype(np.float32)

    def top(x, k):                                                # mức cao nhất của thống kê, tới từng lệnh
        c, hi, out = np.zeros(n, np.float32), np.zeros(n, np.float32), np.empty_like(x)
        for t in range(x.shape[1]):
            c = np.maximum(0, c + k - x[:, t])
            out[:, t] = hi = np.maximum(hi, c)
        return out

    def gone(edge, k, h):                                         # (TB số lệnh, TB triệu đồng lỗ thêm) từ lúc lợi thế mất tới lúc bị tắt
        x = late(2) + np.r_[np.full(240, edge), np.full(720, -COST)].astype(np.float32)
        p = top(x, k)
        ok = p[:, 239] < h                                        # chưa bị tắt oan trước đó
        off = np.where((p[ok] >= h).any(1), (p[ok] >= h).argmax(1), 959)
        eq = x[ok].cumsum(1)
        return (off - 239).mean(), (eq[np.arange(len(off)), off] - eq[:, 239]).mean() / 10

    good = {e: top(late(1)[:, :480] + np.float32(e), 0.0) for e in (1.0, 1.5)}
    print("13. Tự tắt theo trần sụt giảm tính từ đỉnh lãi (1 hợp đồng)")
    for h in (100, 150, 200, 250):
        a, b = gone(1.0, 0.0, h), gone(1.5, 0.0, h)
        print(f"   trần {h // 10} triệu: chiến lược tốt bị tắt oan trong 240 / 480 lệnh "
              + " · ".join(f"lợi thế {vn(e, 1, True)}: {100 * np.mean(p[:, 239] >= h):.0f}% / {100 * np.mean(p[:, 479] >= h):.0f}%" for e, p in good.items())
              + f"; lợi thế +1,0 / +1,5 mất hẳn: tắt sau {a[0]:.0f} / {b[0]:.0f} lệnh, lỗ thêm {vn(-a[1], 1)} / {vn(-b[1], 1)} triệu")
    c = top(late(1)[:, :480] + np.float32(1.0), k)
    for h in (150, 200):
        share = np.mean(good[1.0][:, 239] >= h)
        same = np.quantile(c[:, 239], 1 - share)
        print(f"   cùng mức tắt oan {100 * share:.0f}%: trần {h // 10} triệu lỗ thêm {vn(-gone(1.0, 0.0, h)[1], 1)} triệu, CUSUM {vn(-gone(1.0, k, same)[1], 1)} triệu")


PARTS = {"chon": chon, "moi_dem": moi_dem, "mua": mua, "nhan_ra": nhan_ra, "nguoi_hoc": nguoi_hoc,
         "phong_thi": phong_thi, "xac_nhan": xac_nhan, "ca_bo_hoc": ca_bo_hoc,
         "san_tap": san_tap, "sut_giam": sut_giam, "quy_trinh": quy_trinh, "ro_ri": ro_ri, "tu_tat": tu_tat}

if __name__ == "__main__":
    for name in sys.argv[1:] or PARTS:
        PARTS[name]()
