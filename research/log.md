# Nhật ký nghiên cứu

Mỗi lần thử một cấu hình/chiến lược mới, ghi một dòng — kể cả cấu hình thất bại. Tổng số dòng
là `n_trials` khi gọi `backtest.validation.apply_selection_penalty` (CLAUDE.md mục 6).

## Mốc chia & dữ liệu (CHỐT 09/11/2026, TRƯỚC khi chạy bất kỳ backtest nào trên dữ liệu thật)

- Dữ liệu: khớp lệnh DNSE → nến 1 phút (`data/history/ohlc1m`), **2026-05-11 → 2026-11-06**, 127 ngày giao dịch,
  `scripts/check_history.py` ✅ (53 ngày có vài phút thiếu lệnh, ~0,4% nến; 09/06 thiếu 452 HĐ lúc 09:39–09:43).
- **In-sample: 2026-05-11 → 2026-08-31 · Out-of-sample: 2026-09-01 → 2026-11-06** (người dùng chọn). OOS chỉ xem
  MỘT lần với cấu hình đã chốt; mọi cấu hình (#1, #2, …) dùng chung mốc này.
- Luật "dữ liệu tin được" của `backtest.robustness`: ≤ 1% nến volume không tin được (người dùng chọn cùng lúc,
  trước khi xem kết quả; luật cũ "0 nến" luôn ra CHƯA ĐỦ với dữ liệu thật).
- Phí theo biểu phí DNSE 01/05/2026 (~23.350đ/HĐ/chiều), trượt giá 1 bước, spread giả 1 bước.

## Mô hình khớp lệnh: nến → tick (09/11/2026)

- ORB #1, IS (11/05→31/08), cùng tham số, chỉ đổi mô hình khớp: **nến 1 phút** 141 lệnh, −3.784.700đ;
  **tick thật** (`--ticks data/history/trades`, báo giá giả last ∓ 1 bước) 142 lệnh, **+3.208.600đ**. Chênh
  ≈ 0,5 điểm/lệnh.
- Kiểm tra mô phỏng trên **random walk** (không edge, 4 seed × 125 ngày, ~230 lệnh/seed, settings thật): tick
  trước phí −0,51 / −0,80 / −1,04 / −0,69 điểm/lệnh (chi phí khớp kỳ vọng ≈ −0,4) ⇒ **mô hình tick không tạo lãi
  giả**; mô hình nến luôn kém hơn tick 0,20–0,23 điểm/lệnh trên cùng dữ liệu (stop khớp ở cực trị nến — giả định
  xấu nhất, cố ý). Trên dữ liệu thật nến rộng hơn ⇒ chênh lớn hơn là hợp lý.
- **Quyết định (ghi TRƯỚC khi xem OOS theo tick):** từ nay mô hình tick là mô hình chính khi có khớp lệnh thật;
  đánh giá lại #1 và #2 bằng `backtest.robustness --ticks` với ĐÚNG tham số, mốc chia và luật kết luận cũ.
  Không phải cấu hình mới ⇒ `n_trials` giữ 2. Lưu ý trung thực: việc đổi mô hình được kích hoạt SAU khi thấy #1/#2
  thất bại theo nến và IS theo tick dương; OOS đã bị nhìn 2 lần (theo nến) — kết quả tick trên OOS chỉ là bằng
  chứng yếu hơn một OOS sạch, cần dữ liệu recorder mới để xác nhận.
- **Kết quả (10/11/2026, laptop, `backtest.robustness --ticks data/history/trades --split 2026-09-01`, 10.989.044 tick
  khớp, báo giá giả ∓ 1 bước):**
  - #1: **KHÔNG CÓ EDGE** — OOS −1.302.700đ; p = 0,553; trượt 2 tick OOS −2.772.700đ. Độ nhạy ±20% và walk-forward
    KHÔNG nằm trong lý do trượt (đạt ngưỡng) — nhưng độ nhạy chạy trên IS, mà IS theo tick đã dương (+3,21tr), nên
    điều này chỉ nói "IS dương khá ổn định", không phải bằng chứng ngoài mẫu.
  - #2: **KHÔNG CÓ EDGE** — OOS −669.300đ; p = 0,551; trượt 2 tick OOS −1.829.300đ.
  - Kết luận: đổi sang mô hình tick làm IS từ lỗ thành lãi, nhưng **OOS vẫn lỗ ở cả hai** ⇒ lãi IS không mang sang
    giai đoạn mới. Cùng với nến (OOS #1 −2,29tr, #2 −1,46tr): 4/4 lần xem OOS đều lỗ. **ORB dừng ở đây — không tune
    thêm trên dữ liệu này, không paper/live.** OOS 01/09→06/11 đã bị nhìn 4 lần ⇒ không còn dùng để kết luận được;
    kiểm định sau phải dùng dữ liệu MỚI (recorder từ khi bật).
- Mô hình tick vẫn còn giả định: báo giá giả (dữ liệu tải về không có bid/ask), thanh khoản vô hạn, độ trễ
  300–500 ms. Tick thật có bid/ask từ recorder sẽ chính xác hơn.

## Đăng ký trước #3, #4, #5 (10/11/2026 — TRƯỚC khi viết code / chạy trên dữ liệu)

Người dùng chọn thử cả ba ý tưởng ⇒ `n_trials` = 5 (2 ORB + 3 mới), `apply_selection_penalty` tính theo 5. Tham số
dưới đây CHỐT từ suy luận (chi phí ~0,9 điểm/lượt ⇒ ít lệnh, biên độ lớn), KHÔNG chỉnh sau khi xem kết quả. Đổi
bất kỳ con số nào = cấu hình MỚI (thêm dòng, tăng `n_trials`).

Chung cho cả ba:
- Nến 1 phút đã đóng; lệnh khớp ở tick kế tiếp; mô hình khớp **tick** (`--ticks`); phí/thuế/trượt như ORB.
- ADR10 = trung bình (đỉnh − đáy) 10 phiên TRƯỚC (lịch sử nối chuỗi back-adjust); thiếu lịch sử ⇒ không giao dịch.
- Giờ mở 09:00 = giá mở nến 09:00. Thoát theo giờ: EXIT ở nến 14:19 đóng (14:20); risk vẫn `flatten_time` 14:25.
- Luật rủi ro cứng giữ nguyên (lỗ ngày 15 điểm, 2 lượt/ngày, thua liên tiếp 2, 1 HĐ).
- Kiểm định: `backtest.robustness --ticks`, mốc chia 01/09/2026 như #1/#2, luật kết luận cố định. Mốc này đã bị
  nhìn qua kết quả ORB (không qua tham số của #3–#5 — các tham số này chốt không nhìn dữ liệu) ⇒ dùng làm kết
  luận chính; **CÓ EDGE vẫn phải xác nhận lại trên dữ liệu recorder MỚI** trước khi paper.

**#3 — Đà sáng → chiều** (`strategy/morning_momentum.py`). Giả thuyết: biến động phiên sáng dự báo hướng phiên chiều
(intraday momentum, Gao et al. 2018 — "first half-hour predicts last half-hour", ở đây áp cho phiên sáng/chiều).
- m = đóng nến 11:29 − mở 09:00. Quyết định khi nến 13:00 đóng (13:01; 11:30 đã nghỉ trưa, risk chặn mở).
- |m| ≥ 0,25 × ADR10 ⇒ vào theo dấu m. Stop = đóng nến 13:00 ∓ 0,30 × ADR10. Không chốt lời. Tối đa 1 lệnh/ngày.
- Tham số kiểm độ nhạy: `adr_days` 10, `min_move_adr` 0,25, `stop_adr` 0,30.

**#4 — Ngày xu hướng** (`strategy/trend_day.py`). Giả thuyết: giờ đầu đi mạnh (so với ADR) ⇒ ngày xu hướng, theo đến cuối phiên.
- m = đóng nến 09:59 − mở 09:00. Quyết định khi nến 09:59 đóng (10:00).
- |m| ≥ 0,35 × ADR10 ⇒ vào theo dấu m. Stop = đóng nến 09:59 ∓ 0,30 × ADR10. Không chốt lời. Tối đa 1 lệnh/ngày.
- Tham số kiểm độ nhạy: `adr_days` 10, `min_move_adr` 0,35, `stop_adr` 0,30.

**#5 — Đảo chiều về VWAP** (`strategy/vwap_reversion.py`). Giả thuyết: lệch xa VWAP trong ngày (so với ADR) ⇒ quay về VWAP.
- VWAP từ nến 09:00: Σ((H+L+C)/3 × KL) / ΣKL (bỏ nến KL = 0). Quyết định ở nến đóng từ 09:30 tới 14:00 (nến 09:29…13:59).
- d = đóng − VWAP; |d| ≥ 0,40 × ADR10 và đang phẳng ⇒ vào NGƯỢC dấu d. Chốt lời = VWAP lúc ra tín hiệu.
  Stop = đóng ± 0,25 × ADR10 (xa thêm về phía lệch). Tối đa 2 lệnh/ngày.
- Tham số kiểm độ nhạy: `adr_days` 10, `entry_dev_adr` 0,40, `stop_adr` 0,25.

Thứ tự làm: #3 → #4 → #5, mỗi chiến lược một module (test trước), chạy robustness xong mới làm cái tiếp theo.

| Ngày | Chiến lược | Tham số | Dữ liệu (IS/OOS) | Kết quả sau phí | p / p_adj | Ghi chú |
|---|---|---|---|---|---|---|
| 2026-11-08 | ORB baseline (`strategy/baseline_orb.py`) — cấu hình #1 | biên 15′, TP 1.5R, stop cạnh đối diện, ≤2 lệnh/ngày | IS 11/05→31/08 · OOS 01/09→06/11/2026 — **chạy 09/11/2026** | IS: 141 lệnh, −3.784.700đ; OOS: −2.292.700đ; trượt 2 tick OOS −3.652.700đ | OOS p = 0,609 | **KHÔNG CÓ EDGE** (robustness): OOS lỗ, p không đạt, 0% biến thể ±20% lãi, 25% đoạn walk-forward lãi. Theo tick (10/11): OOS −1.302.700đ, p 0,553 ⇒ vẫn KHÔNG CÓ EDGE. Phí ~46.700đ/lượt ⇒ 141 lượt IS ≈ 6,58tr phí ⇒ trước phí IS ≈ +2,8tr (≈ +0,2 điểm/lượt) — lợi thế thô (nếu có) nhỏ hơn chi phí. KHÔNG paper/live. |
| 2026-11-08 | ORB + lọc độ rộng biên (`strategy.orb.range_filter`) — cấu hình #2 | như #1 + chỉ giao dịch khi (đỉnh − đáy biên 15′) / ADR10 ∈ [0,10; 0,60] | như #1 — **chạy 09/11/2026** (`--set strategy.orb.range_filter.enabled=true`) | OOS: −1.459.300đ; trượt 2 tick OOS −2.779.300đ | OOS p = 0,588 | **KHÔNG CÓ EDGE** (robustness): OOS lỗ (ít hơn #1 nhưng vẫn lỗ), p không đạt, 0% biến thể ±20% lãi (gồm cả 3 tham số lọc), 25% đoạn walk-forward lãi. Theo tick (10/11): OOS −669.300đ, p 0,551 ⇒ vẫn KHÔNG CÓ EDGE. KHÔNG paper/live. |
| 2026-11-10 | Đà sáng → chiều (`strategy/morning_momentum.py`) — cấu hình #3 | m = C(11:29) − O(09:00); \|m\| ≥ 0,25·ADR10 ⇒ theo m lúc 13:01; stop 0,30·ADR10; EXIT 14:20; 1 lệnh/ngày | IS 11/05→31/08 · OOS 01/09→06/11/2026 (tick) — **chạy 10/11/2026** (Desktop) | IS: 33 lệnh, +8.798.900đ (PF 1,91); OOS: 25 lệnh, +1.492.500đ (PF 1,17); trượt 2 tick OOS +992.500đ | IS p 0,093 (×5 = 0,465); OOS p 0,389 | **CHƯA ĐỦ** (25 < 30) ⇒ **11/11 OOS gộp (thêm 25/03→08/05): KHÔNG CÓ EDGE** — giai đoạn trước −4,26tr, gộp −2,19tr, p 0,656. Độ nhạy 6/6 biến thể IS lãi; walk-forward 2/4 đoạn lãi. Lãi IS dồn vào 24/06→06/08 (+9,94tr). OOS dương nhưng yếu (Sharpe/lệnh 0,06). → theo dõi tiếp trên dữ liệu MỚI, KHÔNG đổi tham số. |
| 2026-11-10 | Ngày xu hướng (`strategy/trend_day.py`) — cấu hình #4 | m = C(09:59) − O(09:00); \|m\| ≥ 0,35·ADR10 ⇒ theo m lúc 10:00; stop 0,30·ADR10; EXIT 14:20; 1 lệnh/ngày | như #3 — **chạy 10/11/2026** | IS: 11 lệnh, +2.566.300đ; OOS: 13 lệnh, +1.992.900đ (PF 1,45); trượt 2 tick OOS +1.732.900đ | OOS p 0,373 | **CHƯA ĐỦ BẰNG CHỨNG** (13 < 30). Độ nhạy chỉ 4/6 biến thể lãi (< 75%: min_move_adr 0,28 ⇒ −1,95tr, 0,42 ⇒ −0,81tr ⇒ đỉnh nhọn); walk-forward 3/4 đoạn lãi. Quá ít lệnh (24 trong 6 tháng). → theo dõi tiếp, KHÔNG đổi tham số. |
| 2026-11-10 | Đảo chiều VWAP (`strategy/vwap_reversion.py`) — cấu hình #5 | \|C − VWAP\| ≥ 0,40·ADR10 (09:30–14:00) ⇒ ngược chiều, TP = VWAP, stop 0,25·ADR10 xa thêm; EXIT 14:20; ≤ 2 lệnh/ngày | như #3 — **chạy 10/11/2026** | IS: 46 lệnh, −10.788.200đ; OOS: 28 lệnh, −5.157.600đ (PF 0,55, win 32%) | OOS p 0,903 | **CHƯA ĐỦ (28 < 30) nhưng rõ ràng KHÔNG CÓ EDGE**: IS và OOS đều lỗ, 6/6 biến thể IS lỗ, 1/4 đoạn lãi, lỗ cả trước phí (−38,5 điểm OOS). DỪNG #5. KHÔNG thử phiên bản đảo ngược (= đào dữ liệu). | Đăng ký trước 10/11/2026. Làm rõ thực thi (10/11, trước khi chạy): bỏ nến đóng đúng 11:30 (risk chặn mở trong giờ trưa — tín hiệu chỉ phí lượt). |
| 2026-11-12 | Lấp gap mở cửa (`strategy/gap_fade.py`) — cấu hình #6 | g = đóng nến 09:15 − đóng phiên trước (back-adjust); \|g\| ≥ 0,30·ADR10 ⇒ vào NGƯỢC g lúc 09:16; TP = đóng phiên trước; stop 0,30·ADR10; EXIT 11:25; 1 lệnh/ngày | IS nến SSI 23/07→31/12/2025 · OOS-A nến SSI 01/01→24/03/2026 · OOS-B tick DNSE 25/03/2026→ — **IS chạy 12/11/2026** (cloud, nến SSI cắt tới 31/12/2025) | IS: 8 lệnh, −2.763.600đ (PF 0,53); trượt 2 tick −2.893.600đ | IS p 0,776 | **KHÔNG CÓ EDGE — trượt cổng IS, KHÔNG mở OOS.** 0/6 biến thể độ nhạy lãi (min_gap 0,24 ⇒ 17 lệnh −6,06tr), 0/4 đoạn walk-forward lãi. Gap ≥ 0,30·ADR hiếm (10/107 ngày; ADR 2025 ~39 điểm). Luật: mục "Đăng ký trước #6". |
| 2026-11-16 | Đảo chiều qua ngày (`strategy/prev_day_reversal.py`) — cấu hình #7 | m = đóng − mở phiên trước; \|m\| ≥ 0,50·ADR10 ⇒ vào NGƯỢC m lúc 09:16; stop 0,40·ADR10; EXIT 14:20; 1 lệnh/ngày | IS nến SSI 22/07→31/12/2025 (kho tải 11/11, laptop) — **IS chạy 16/11/2026**; OOS KHÔNG mở | IS: 41 lệnh, −15.364.700đ (thắng 29%, PF 0,58); trượt 2 tick −17.074.700đ | — | **KHÔNG CÓ EDGE — trượt cổng IS** (cả 3 điều kiện): 0/6 biến thể lãi, 1/4 đoạn walk-forward lãi. Lỗ cả trước phí. Đăng ký trước 16/11/2026 (mục "Đăng ký trước #7, #8, #9"). |
| 2026-11-16 | Basis quá đà (`strategy/basis_reversion.py`) — cấu hình #8 | d = basis − trung bình basis 30′ trước; \|d\| ≥ 0,10·ADR10 (09:30–14:00) ⇒ vào NGƯỢC d; stop 0,15·ADR10; thoát khi d về 0 hoặc giữ 30′; EXIT 14:20; ≤ 2 lệnh/ngày | như #7 + nến 1 phút chỉ số VN30 (SSI) — **KHÔNG KIỂM ĐƯỢC** | — | — | Nến chỉ số SSI chỉ có từ 15/10/2026, DNSE không có OHLC lịch sử ⇒ lỗi dữ liệu, không phải kết luận; chưa viết code. Đăng ký trước 16/11/2026. |
| 2026-11-16 | Đà cuối phiên (`strategy/late_momentum.py`) — cấu hình #9 | r = đóng nến 13:49 − đóng phiên trước; \|r\| ≥ 0,30·ADR10 ⇒ vào THEO r lúc 13:50; stop 0,20·ADR10; EXIT 14:20; 1 lệnh/ngày | như #7 — **IS chạy 16/11/2026**; OOS KHÔNG mở | IS: 40 lệnh, −2.168.000đ (thắng 40%, PF 0,88); trượt 2 tick −2.968.000đ | — | **KHÔNG CÓ EDGE — trượt cổng IS** (cả 3 điều kiện): 3/6 biến thể lãi (< 75%), 1/4 đoạn walk-forward lãi. Trước phí ≈ hoà. Đăng ký trước 16/11/2026. |
| 2026-11-27 | Đo tín hiệu: dòng tiền theo khối lượng (`strategy/signals.py:volume_flow`) — cấu hình #10 | F = Σ dấu(đóng − mở) × KL / Σ KL trên 30 nến gần nhất của hôm nay; kỳ 60 nến; chiều THUẬN (+1); ngưỡng độ lớn = phân vị 85% của \|F\| trên quan sát IS | nến DNSE (`data/history/ohlc1m`): IS 11/05→31/08/2026 · OOS 01/09→30/10/2026 — **IS chạy 28/11/2026** (desktop) | IS: 75 ngày, 10.738 quan sát; tương quan +0,0047 (t 0,09); lợi thế thô 0,10 điểm − chi phí 0,87 = −0,77 | p 0,470 / p_adj 1,000 | **KHÔNG CÓ TÍN HIỆU** — dừng, KHÔNG mở OOS. Đăng ký trước 27/11/2026 |
| 2026-11-27 | Đo tín hiệu: xu hướng trong ngày (`strategy/signals.py:intraday_trend`) — cấu hình #11 | T = (đóng nến hiện tại − mở nến đầu tiên hôm nay) / ADR10; kỳ 60 nến; chiều THUẬN (+1); ngưỡng độ lớn = phân vị 85% của \|T\| trên quan sát IS | nến SSI (`data/ssi/ohlc1m`): IS 22/07→31/12/2025 · OOS-A 01/01→24/03/2026 — **IS chạy 28/11/2026** (desktop) | IS: 89 ngày, 14.329 quan sát; tương quan −0,0206 (t −0,32, ngược chiều); lợi thế thô 0,27 điểm − chi phí 0,87 = −0,59 | p 0,632 / p_adj 1,000 | **KHÔNG CÓ TÍN HIỆU** — dừng, KHÔNG mở OOS (OOS-A vẫn sạch). Đăng ký trước 27/11/2026 |
| 2026-11-27 | Đo tín hiệu: basis lệch khỏi mức quen (`strategy/signals.py:basis_deviation`) — cấu hình #12 | D = (basis − trung bình basis 30 phút khớp được gần nhất trước đó, hôm nay) / ADR10, basis = đóng HĐ − đóng VN30 cùng phút; kỳ 30 nến; chiều NGHỊCH (−1); ngưỡng độ lớn \|D\| ≥ 0,10 | nến SSI HĐ + chỉ số VN30: IS 15/10→31/12/2026 · OOS 04/01→31/03/2027 — **IS chạy 02/01/2027** (cloud) | IS: 52 ngày, 8.320 quan sát; tương quan +0,0049 (t −0,18, ngược chiều); lợi thế thô −0,13 điểm − chi phí 0,87 = −1,00 | p 0,574 / p_adj 1,000 | **KHÔNG CÓ TÍN HIỆU** — dừng, KHÔNG mở OOS. Đăng ký trước 27/11/2026 |
| 2026-12-03 | Theo xu hướng đa thị trường (`backtest/tsmom.py`) — cấu hình #13, KIỂM ĐỊNH XÁC NHẬN TRÊN PAPER | dấu lợi suất 12 tháng; mỗi thị trường nhắm 40 %/năm ÷ N (biến động EWMA, khối tâm 60 ngày); tái cân bằng cuối tháng, khớp giá mở phiên kế ± nửa spread; 10 thị trường (XAU, Brent, WTI, 7 cặp FX chính) | lịch sử 2004→11/2026 CHỈ MÔ TẢ · kiểm định = dữ liệu paper từ 01/2027, nhìn 2 lần (31/12/2028, 31/12/2031), α/2 mỗi lần | CHƯA CHẠY | — | đăng ký trước 03/12/2026; xem mục "#13 — theo xu hướng đa thị trường" |
| 2026-12-09 | Dòng tiền khối ngoại cổ phiếu VN30 → phiên sau (`backtest/foreign_flow.py`) — cấu hình #14, NHIỀU NGÀY | vị thế = dấu(Σ mua/bán ròng khối ngoại rổ VN30 5 phiên t−4..t), THUẬN; giữ ATC t+1 → ATC t+2, tính lại mỗi ngày | CafeF 02/2012 → 30/11/2026 (thủng 02/2019–07/2021), một lần nhìn — **chạy 09/12/2026** | 3.044 khoảng, TB +3,74 bp/khoảng sau phí, Sharpe năm 0,50 (nửa đầu 1,06, nửa sau 0,07) | p 0,039 / ×15 = 0,59 | **KHÔNG CÓ TÍN HIỆU**; `research/foreign_flow_2026-12.txt` |
| 2026-12-09 | Đảo chiều qua đêm sau phiên bán tháo (`backtest/selloff_overnight.py`) — cấu hình #15, NHIỀU NGÀY | giá 14:29 − đóng t−1 ≤ −1,0·ADR10 ⇒ MUA ATC t, bán ATO t+1; bỏ ngày đáo hạn | Entrade 1 phút VN30F1M 08/2018 → 30/11/2026, một lần nhìn — **chạy 09/12/2026** | 159 sự kiện, TB −1,11 điểm/lần sau phí (gộp −0,24), PF 0,73 | p 0,86 / ×15 = 1,0 | **KHÔNG CÓ TÍN HIỆU**; `research/selloff_overnight_2026-12.txt` |

### Kết quả #3–#5 và kế hoạch (10/11/2026)

- #5 bỏ. #3, #4: OOS dương nhưng mẫu nhỏ, p xa ngưỡng (cần p × 5 < 0,1 ⇔ p < 0,02). Thành thật: nhiều khả năng là
  nhiễu; nhưng là ứng viên duy nhất còn lại.
- **Không đổi tham số.** OOS của #3/#4 tiếp tục kéo dài từ 01/09 bằng dữ liệu MỚI (downloader bù 07/11→ nay +
  recorder từ khi bật; recorder có bid/ask thật). Chạy lại `backtest.robustness` định kỳ với cùng luật; kết luận
  chính thức khi OOS ≥ 30 lệnh (#3 cần thêm ~5 lệnh ≈ 2–3 tuần; #4 cần thêm ~17 ≈ 2–3 tháng).
- Song song có thể chạy PAPER #3 trên laptop để kiểm vận hành (feed, lệnh, stop, Telegram) — paper KHÔNG phải bằng
  chứng edge thay cho robustness.

### Đăng ký trước: giai đoạn kiểm tra THỨ HAI = dữ liệu TRƯỚC 11/05/2026 (ghi 11/11/2026, TRƯỚC khi tải/xem)

- DNSE lưu ~7 tháng cuộn ⇒ tải được ~16/03→08/05/2026 (chưa ai xem; tham số #3/#4 chốt 10/11 không nhìn giai đoạn này)
  ⇒ là OOS sạch thứ hai cho #3 và #4 (KHÔNG cho ORB #1/#2, #5 — đã dừng).
- Chạy: `backtest.engine --ticks … --from <ngày đầu có dữ liệu> --to 2026-05-08 --strategy <#3|#4>`, cùng phí/trượt/mô
  hình tick, KHÔNG đổi tham số. 10 phiên đầu dùng làm lịch sử ADR (không giao dịch được) — chấp nhận.
- Luật kết luận (cố định, cho từng chiến lược): gộp lệnh OOS = (giai đoạn trước) ∪ (01/09/2026 → mới nhất);
  CÓ EDGE ⇔ (a) ≥ 30 lệnh gộp; (b) P&L sau phí > 0 ở CẢ HAI giai đoạn; (c) p sign-flip của chuỗi gộp × 5 < 0,1;
  (d) P&L gộp vẫn > 0 khi trượt 2 tick. Thiếu (a) ⇒ CHƯA ĐỦ; trượt bất kỳ (b)(c)(d) ⇒ KHÔNG CÓ EDGE.
- CÓ EDGE vẫn phải chạy paper ổn định trước khi tính đến live; cấu hình #3b (1–3 HĐ, chốt từng phần) là thử nghiệm MỚI
  (n_trials 6), chỉ đăng ký sau khi có kết luận này.

### Kết quả giai đoạn kiểm tra thứ hai (11/11/2026, laptop, `backtest.pooled`, kho 25/03→11/11/2026)

- **#3 Đà sáng → chiều: KHÔNG CÓ EDGE** (theo luật đăng ký trước). Cửa sổ 25/03→08/05: 12 lệnh, **−4.260.400đ**;
  cửa sổ 01/09→11/11: 28 lệnh, +2.072.400đ; gộp 40 lệnh, −2.188.000đ, p 0,656 (×5 = 1,0); trượt 2 tick gộp
  −2.988.000đ. Trượt (b), (c), (d). Lãi IS 05–08 không lặp lại ở giai đoạn trước đó (03–05) ⇒ phù hợp với nhiễu.
  DỪNG #3 như một ứng viên có edge; KHÔNG tune lại. (Paper #3 vẫn chạy được để kiểm VẬN HÀNH, P&L paper không mang
  ý nghĩa bằng chứng.)


### Đăng ký trước: giai đoạn kiểm tra THỨ BA = nến SSI 23/07/2025 → 24/03/2026, chỉ cho #4 (ghi 12/11/2026)

Ghi TRƯỚC khi chạy `backtest.pooled` cho #4 trên DNSE và TRƯỚC khi chạy bất kỳ chiến lược nào trên nến SSI.
Đến lúc ghi, kho SSI mới chỉ được dùng để đối chiếu chất lượng với DNSE (132 ngày trùng 25/03→11/11/2026,
`scripts/compare_bars.py`). Giai đoạn 2025 → 24/03/2026 chưa ai chạy chiến lược nào lên ⇒ là OOS sạch cho #4.

- **Chỉ áp dụng cho #4 Ngày xu hướng**, đúng tham số chốt 10/11/2026 (`decision_bar 09:59`, `min_move_adr 0,35`,
  `stop_adr 0,30`, EXIT 14:20, 1 HĐ, 1 lệnh/ngày). Không phải cấu hình mới ⇒ `n_trials` giữ **5** (không thêm dòng
  bảng). #1, #2, #3, #5 đã KHÔNG CÓ EDGE ⇒ KHÔNG chạy lại trên SSI để "cứu".
- **Thứ tự cố định:**
  1. Chạy #4 trên DNSE theo luật giai đoạn thứ hai (cửa sổ 25/03→08/05 và 01/09→mới nhất, tick) và ghi kết quả.
  2. DNSE ra **KHÔNG CÓ EDGE** ⇒ DỪNG #4, KHÔNG chạy SSI (đã trượt mà tìm thêm dữ liệu = tự lừa mình).
  3. DNSE ra **CHƯA ĐỦ** hoặc **CÓ EDGE** ⇒ chạy bước kiểm tra dữ liệu rồi kết luận 3 cửa sổ dưới đây. Kết luận
     3 cửa sổ là kết luận CUỐI, thay kết luận DNSE (CÓ EDGE trên DNSE mà trượt 3 cửa sổ ⇒ KHÔNG CÓ EDGE).
- **Cửa sổ W0 (SSI):** 23/07/2025 → 24/03/2026 (kết thúc trước ngày đầu có tick DNSE, không trùng W1). Chạy chế độ
  NẾN (`--bars data/ssi/ohlc1m`): bid/ask giả ∓ `synthetic_spread_ticks`, trượt `slippage_ticks`, stop khớp ở cực
  trị nến, nến chứa cả TP lẫn SL ⇒ SL thắng; cùng phí trong `settings.yaml` (biểu phí 01/05/2026 áp cho cả 2025).
  F1M + roll theo `contract.roll_days_before_expiry` như engine; ~10 phiên đầu làm lịch sử ADR, không giao dịch
  được — chấp nhận. Chế độ nến bi quan hơn tick ~0,2 điểm/lệnh (≈ 20.000đ) ⇒ thiên về KẾT LUẬN KHÔNG CÓ EDGE;
  chấp nhận (thà bỏ sót edge còn hơn tin nhầm).
- **Kiểm tra dữ liệu TRƯỚC khi kết luận (không phải bằng chứng edge):** chạy #4 chế độ nến trên SSI ở CHÍNH hai
  cửa sổ DNSE (W1, W2) và so với lệnh tick DNSE: ≥ 80% lệnh DNSE phải có lệnh SSI cùng ngày, cùng chiều. Không đạt ⇒
  đường ống SSI (mã HĐ, roll, lịch 2025, giờ) đáng ngờ ⇒ KHÔNG kết luận từ W0, tìm lỗi trước. Đồng thời báo số ngày
  SSI thiếu so với lịch (`missing_trading_days`, đã biết ~8 ngày quanh roll) và ngày có dữ liệu mà lịch ghi nghỉ
  (lịch nghỉ 2025 chưa kiểm chéo); > 10 ngày thiếu trong W0 ⇒ cũng dừng để kiểm tra.
- **Luật kết luận 3 cửa sổ** (W0 nến SSI ∪ W1 25/03→08/05/2026 tick ∪ W2 01/09/2026→mới nhất tick), gộp lệnh theo
  ngày VÀO: CÓ EDGE ⇔ (a) ≥ 30 lệnh gộp; (b) P&L sau phí > 0 ở **CẢ BA** cửa sổ (0 lệnh = trượt); (c) p sign-flip
  chuỗi gộp × 5 < 0,1; (d) P&L gộp > 0 khi trượt 2 tick (W0 cũng chạy lại với trượt 2 tick). Thiếu (a) ⇒ CHƯA ĐỦ (W2
  tiếp tục kéo dài bằng dữ liệu mới, KHÔNG đổi tham số); trượt bất kỳ (b)(c)(d) ⇒ KHÔNG CÓ EDGE, dừng #4.
- Báo thêm (không đổi kết luận): kết quả riêng W0; P&L theo tháng trong W0; chênh nến−tick trung bình/lệnh ở bước
  kiểm tra dữ liệu.
- **Công cụ:** `backtest.pooled` hiện chỉ nhận `--ticks` ⇒ mở rộng nhận thêm một nguồn nến cho cửa sổ riêng
  (viết test trước), rồi mới chạy. Không đổi gì trong engine/chiến lược.
- CÓ EDGE vẫn phải qua paper ổn định trước khi tính đến live (như giai đoạn thứ hai).

### Kết quả #4 giai đoạn kiểm tra thứ hai (12/11/2026, laptop, `backtest.pooled`, kho 25/03→11/11/2026)

- **#4 Ngày xu hướng: CHƯA ĐỦ BẰNG CHỨNG** theo chữ của luật (20 lệnh gộp < 30). Cửa sổ 25/03→08/05: 4 lệnh,
  **−2.436.800đ**; cửa sổ 01/09→nay: 16 lệnh, +3.062.800đ; gộp 20 lệnh, +626.000đ, p 0,464 (×5 = 1,0); trượt 2 tick
  gộp +226.000đ.
- **Hệ quả logic ⇒ DỪNG #4, không chạy SSI.** Điều kiện (b) "P&L > 0 ở MỌI cửa sổ" đã trượt VĨNH VIỄN: cửa sổ
  25/03→08/05 là dữ liệu cố định, đã lỗ, và có mặt trong cả luật 2 cửa sổ lẫn luật 3 cửa sổ (SSI). Vì vậy không
  còn đường nào ra CÓ EDGE: thêm SSI hay chờ dữ liệu mới chỉ có thể dẫn tới CHƯA ĐỦ (< 30 lệnh) hoặc KHÔNG CÓ EDGE
  (≥ 30 lệnh). Chạy tiếp chỉ tốn công mà không đổi được quyết định ⇒ coi #4 như KHÔNG CÓ EDGE. Đây là kết luận
  thận trọng hơn chữ của luật, không phải nới luật. Ngoài ra p gộp 0,464 cũng ở rất xa ngưỡng 0,02.
- Luật giai đoạn thứ ba (SSI) đăng ký 12/11 vì thế **không dùng cho #4**. Nến SSI 23/07/2025→24/03/2026 vẫn
  CHƯA ai chạy chiến lược nào ⇒ còn sạch cho chiến lược MỚI (phải đăng ký trước, n_trials tăng).
- **Tổng kết 5 cấu hình (n_trials = 5):** ORB #1, #2 KHÔNG CÓ EDGE (nến và tick); #3 KHÔNG CÓ EDGE (gộp); #4 dừng
  (như trên); #5 KHÔNG CÓ EDGE thực tế. Chưa có ứng viên nào ⇒ `max_contracts` giữ 1, scale-out (#3b) chưa đăng ký,
  không paper/live vì lý do edge (paper #3 chỉ để kiểm vận hành).

## Đăng ký trước #6 — Lấp gap mở cửa (12/11/2026, TRƯỚC khi viết code / chạy trên dữ liệu)

Người dùng chọn ý tưởng 1 (12/11/2026) ⇒ **`n_trials` = 6**. Tham số CHỐT từ suy luận, không nhìn dữ liệu; đổi bất
kỳ con số nào = cấu hình MỚI (thêm dòng, tăng `n_trials`).

**Giả thuyết.** VN30F nhiều nhà đầu tư cá nhân ⇒ đầu phiên phản ứng quá đà với tin qua đêm; khoảng chênh giữa giá
đầu phiên và giá đóng phiên trước (gap) hay bị lấp lại một phần trong buổi sáng. Khác #1–#5: không theo đà, không
dùng VWAP — dùng giá đóng HÔM TRƯỚC làm mốc.

**Đặc tả** (`strategy/gap_fade.py`, `settings.strategy.gap_fade`):
- Đóng trước (C₋₁) = giá đóng nến CUỐI của đúng phiên giao dịch liền trước (theo `config/holidays.yaml`) trong lịch
  sử back-adjust (gồm nến ATC nếu dữ liệu có). Thiếu phiên liền trước trong lịch sử (mất dữ liệu) ⇒ không giao dịch
  hôm đó (không lấy phiên cũ hơn).
- ADR10 như #3–#5 (`adr_before`, 10 phiên trước); thiếu ⇒ không giao dịch.
- Quyết định MỘT lần khi nến 09:15 đóng (09:16 — sau `no_entry_open_minutes` 15′). g = đóng nến 09:15 − C₋₁.
  |g| ≥ **0,30 × ADR10** và đang phẳng ⇒ vào NGƯỢC dấu g (gap lên ⇒ Short, gap xuống ⇒ Long), 1 HĐ.
  Thiếu nến 09:15 ⇒ không giao dịch hôm đó.
- Chốt lời = C₋₁ (lấp đủ gap). Stop = đóng nến 09:15 ± **0,30 × ADR10** (xa thêm về phía gap), làm tròn bước giá.
- Còn vị thế khi nến 11:24 đóng (11:25) ⇒ EXIT (trước nghỉ trưa 11:30). Tối đa 1 lệnh/ngày.
- Luật rủi ro cứng giữ nguyên (ngày đáo hạn không vào lệnh, lỗ ngày 15 điểm…).
- Tham số kiểm độ nhạy ±20%: `adr_days` 10, `min_gap_adr` 0,30, `stop_adr` 0,30.

**Dữ liệu & thứ tự (cố định):**
1. **IS** = nến SSI 23/07/2025 → 31/12/2025, chế độ NẾN (bid/ask giả ∓ 1 bước, trượt 1 bước, stop khớp ở cực trị
   nến, nến chạm cả TP lẫn SL ⇒ SL thắng). Chạy với dữ liệu CẮT tới 31/12/2025 (không nạp phần sau). Báo: số lệnh,
   P&L sau phí, độ nhạy ±20% (6 biến thể), walk-forward 4 đoạn.
   **Cổng IS:** P&L IS sau phí ≤ 0 **hoặc** < 75% biến thể độ nhạy lãi **hoặc** < 50% đoạn walk-forward lãi
   ⇒ KHÔNG CÓ EDGE, DỪNG — KHÔNG mở OOS.
2. Qua cổng IS ⇒ **kiểm tra dữ liệu** (như luật SSI ghi 12/11): chạy #6 nến SSI trên các ngày của OOS-B và so với
   lệnh tick DNSE cùng ngày: ≥ 80% lệnh DNSE có lệnh SSI cùng ngày, cùng chiều; SSI thiếu > 10 ngày so với lịch trong
   IS/OOS-A ⇒ dừng tìm lỗi đường ống trước. (Bước này nhìn OOS-B nhưng không dùng để kết luận; thực hiện cùng lúc
   với bước 3, không có cổng chọn lọc nào ở giữa.)
3. **OOS gộp** = OOS-A (nến SSI 01/01 → 24/03/2026, kết thúc trước ngày đầu có tick DNSE) ∪ OOS-B (tick DNSE
   25/03/2026 → mới nhất, ~10 phiên đầu làm lịch sử ADR). Lệnh tính theo ngày VÀO.
   **CÓ EDGE** ⇔ (a) ≥ 30 lệnh gộp; (b) P&L sau phí > 0 ở CẢ HAI cửa sổ (0 lệnh = trượt); (c) p sign-flip chuỗi
   gộp × 6 < 0,1 (⇔ p < 0,0167); (d) P&L gộp > 0 khi trượt 2 tick. Thiếu (a) ⇒ CHƯA ĐỦ (OOS-B kéo dài bằng dữ liệu
   mới, không đổi tham số); trượt bất kỳ (b)(c)(d) ⇒ KHÔNG CÓ EDGE, dừng #6.
- Báo thêm (không đổi kết luận): P&L theo tháng, theo chiều (Long/Short), tỉ lệ chạm TP / stop / thoát 11:25.
- Ghi chú trung thực: OOS-B (25/03→nay) đã được xem qua kết quả #1–#5 — với chiến lược KHÁC, không với giả thuyết
  gap; vẫn coi là OOS nhưng yếu hơn OOS-A (chưa ai xem). Nến SSI không có bid/ask ⇒ IS và OOS-A bi quan hơn tick
  (~0,2 điểm/lệnh).
- CÓ EDGE vẫn phải paper ổn định trước khi tính đến live; khi đó mới đăng ký biến thể 1–3 HĐ chốt từng phần.

### Kết quả #6 bước 1 — IS (12/11/2026, `backtest.robustness --bars` nến SSI 22/07→31/12/2025, `--split 2025-12-31`)

- Dữ liệu nạp CẮT tới 31/12/2025 (126 file) ⇒ OOS-A/OOS-B KHÔNG được nạp, chưa ai nhìn. `--split 2025-12-31` chỉ để
  công cụ chạy được (cần ≥ 1 ngày "OOS"); 31/12 thuộc IS, không có lệnh.
- **IS: 8 lệnh, −2.763.600đ** (thắng 3/8, PF 0,53; 5 stop, 3 chốt lời); Long 4 lệnh −2,42tr, Short 4 lệnh −0,35tr;
  trượt 2 tick −2,89tr. Walk-forward 0/4 đoạn lãi. Độ nhạy 0/6 biến thể lãi (adr_days 8/12: −1,88/−1,57tr;
  min_gap_adr 0,24/0,36: 17 lệnh −6,06tr / 5 lệnh −3,51tr; stop_adr 0,24/0,36: −2,15/−3,81tr).
- Kiểm tra không phải lỗi: đếm độc lập trên IS (giá đóng 09:15 so với nến cuối 14:45 phiên trước, bỏ ngày roll) ⇒
  10/107 ngày có |g| ≥ 0,30·ADR (trung vị |g| 0,12·ADR; ADR TB 39 điểm); 8 lệnh khớp với số đó sau khi trừ ngày bị
  luật chặn. Dữ liệu: 1 ngày giao dịch thiếu hẳn (17/10/2025), 16/10 thiếu HĐ giao dịch, 1 roll không đo được chênh.
- **Kết luận theo cổng IS đăng ký trước: KHÔNG CÓ EDGE ⇒ DỪNG #6, KHÔNG mở OOS.** 8 lệnh là mẫu rất nhỏ (IS gần
  như chỉ là nhiễu), nhưng luật đã chốt; nới ngưỡng gap để có thêm lệnh = cấu hình MỚI, và biến thể 0,24 (17 lệnh)
  còn lỗ nặng hơn ⇒ không có lý do gì để thử tiếp hướng này.
- Hệ quả: OOS-A (nến SSI 01/01→24/03/2026) VẪN CHƯA ai nhìn ⇒ còn sạch cho chiến lược sau. `n_trials` = 6.

## Nhật ký regime shadow của nhóm AI — đăng ký trước (16/11/2026, TRƯỚC khi có nhận định nào được ghi)

Không phải cấu hình chiến lược ⇒ KHÔNG thêm dòng bảng, `n_trials` giữ **6**. Đây là thí nghiệm đo riêng: nhóm AI
tranh luận mỗi sáng có dự báo được kiểu phiên hôm nay tốt hơn một baseline thống kê không. Quy trình:
`research/regime_shadow.md`; công cụ: `scripts/regime_call.py`, `scripts/score_regime_calls.py`; số ở settings
`research.regime_shadow`. Người dùng chọn chạy bằng tác vụ Claude hẹn giờ trên cloud (16/11/2026).

- **Vì sao làm kiểu "shadow":** nhận định ghi TRƯỚC giờ ATO (script đóng dấu giờ, từ chối từ 08:45, không ghi đè;
  thời điểm push lên GitHub là bằng chứng thứ hai) ⇒ là dự báo thật về tương lai, tránh được lỗi LLM "nhớ" lịch sử
  khi backtest. Bot không đọc các file này (CLAUDE.md mục 8 giữ nguyên; `tests/test_regime_shadow_isolation.py`).
- **Ba câu hỏi, nhãn thực tế** (nến 1 phút của HĐ bot giao dịch hôm đó, 09:00 → 14:45; ADR10 = trung bình đỉnh − đáy
  10 phiên liền trước): `vol` = (đỉnh − đáy)/ADR10 < 0,8 low · > 1,2 high · còn lại normal; `day_type` =
  |đóng − mở|/(đỉnh − đáy) ≥ 0,5 trend · còn lại range; `direction` = (đóng − mở) ≥ +0,2·ADR10 up · ≤ −0,2·ADR10 down
  · còn lại flat. Ngưỡng chốt từ suy luận, CHƯA tính tần suất nhãn trên bất kỳ dữ liệu nào.
- **Người dự báo:** `debate` (3 vai + trọng tài) và `single` (một agent, làm trước tranh luận). **Baseline** (chỉ dùng
  nhãn các ngày trước ngày chấm): `climatology` = tần suất làm trơn Laplace; `markov` = tần suất có điều kiện theo nhãn
  phiên liền trước, làm trơn Laplace.
- **Điểm:** Brier đa lớp Σ(p − o)² theo ngày.
- **Luật kết luận (cố định):** chỉ câu hỏi chính `day_type` (thứ quyết định nên dùng bot theo xu hướng hay bot đảo
  chiều), trên ĐÚNG **60 phiên chấm được đầu tiên** (chạy lại lúc nào cũng ra một kết quả). **CÓ GIÁ TRỊ** ⇔ Brier
  trung bình của `debate` thấp hơn CẢ `climatology` lẫn `markov` VÀ p sign-flip một phía của chuỗi (Brier baseline tốt
  hơn − Brier `debate`) theo ngày < 0,05. Chưa đủ 60 phiên ⇒ **CHƯA ĐỦ**. Còn lại ⇒ **KHÔNG CÓ GIÁ TRỊ**, dừng.
- **Chỉ báo cáo thêm, không đổi kết luận:** `vol`, `direction`; `debate` so với `single` (tranh luận có thêm gì so với
  một agent không); số ngày giao dịch bị lỡ nhận định.
- **CÓ GIÁ TRỊ thì sao:** vẫn KHÔNG nối vào bot. Bước kế tiếp là người dùng quyết có sửa CLAUDE.md mục 8 để cho nhận
  định quyền GIẢM rủi ro (chặn mở vị thế / giảm khối lượng) hay không; dùng nó làm cổng cho một chiến lược = cấu hình
  MỚI, đăng ký trước, tăng `n_trials`.
- **Đổi bất kỳ thứ gì dưới đây = thí nghiệm MỚI, chấm lại từ phiên đầu sau khi đổi:** định nghĩa nhãn/ngưỡng, câu hỏi
  chính, số phiên, cách tranh luận (số vai, số vòng), mô hình chạy tác vụ, danh sách nguồn dữ liệu bắt buộc.
- **Giới hạn đã biết (ghi trung thực):** (1) không connector nào có chứng khoán thế giới qua đêm, dầu, vàng ⇒ nhóm AI
  thiếu đúng loại thông tin dễ có ích nhất buổi sáng; kết quả đo "nhóm AI với dữ liệu hiện có", không phải giới hạn
  trên. (2) 60 phiên chỉ đủ phát hiện lợi thế LỚN; lợi thế nhỏ sẽ ra KHÔNG CÓ GIÁ TRỊ — chấp nhận (thà bỏ sót còn hơn
  tin nhầm). (3) Ngày tác vụ lỡ giờ hoặc lỗi thì không có nhận định, không bù sau. (4) Công thức gom dữ liệu mới kiểm
  trong phiên ngày 16/11, hành vi các tool lúc sáng sớm chưa kiểm.

## Đăng ký trước #7, #8, #9 (16/11/2026 — TRƯỚC khi viết code, tải hay chạy trên dữ liệu)

Người dùng chọn thử cả ba ý tưởng cùng lúc (16/11/2026) ⇒ **`n_trials` = 9** (thêm 3 dòng bảng),
`apply_selection_penalty` và ngưỡng p tính theo 9. Tham số CHỐT từ suy luận, KHÔNG nhìn kết quả; số nằm ở settings
`strategy.prev_day_reversal`, `strategy.basis_reversion`, `strategy.late_momentum`. Đổi bất kỳ số nào = cấu hình MỚI
(thêm dòng, tăng `n_trials`). Ba ý tưởng chọn để KHÁC sáu cấu hình đã trượt (4 theo đà / phá biên trong ngày, 2 đảo
chiều trong ngày): #7 đảo chiều QUA NGÀY, #8 đảo chiều so với chỉ số cơ sở, #9 đà cuối phiên.

Chung cho cả ba:
- Nến 1 phút đã đóng; lệnh khớp ở nến kế tiếp; phí/thuế theo `fees.*`, trượt 1 bước, spread giả 1 bước.
- ADR10 = trung bình (đỉnh − đáy) 10 phiên TRƯỚC (lịch sử nối chuỗi back-adjust); thiếu lịch sử ⇒ không giao dịch.
- "Phiên trước" = đúng phiên giao dịch liền trước theo lịch nghỉ; thiếu phiên đó trong lịch sử ⇒ không giao dịch
  (như #6, không lấy phiên cũ hơn).
- Luật rủi ro cứng giữ nguyên (lỗ ngày 15 điểm, 2 lượt/ngày, thua liên tiếp 2, 1 HĐ, không vào trước 09:15 và sau
  14:15, đóng hết 14:25, không giao dịch ngày đáo hạn).

**#7 — Đảo chiều qua ngày** (`strategy/prev_day_reversal.py`). Giả thuyết: VN30F chủ yếu là nhà đầu tư cá nhân (DNSE
27/10/2026: cá nhân ≈ 95% khối lượng) ⇒ phiên đi mạnh một chiều là phản ứng quá đà, phiên sau quay lại một phần
(đảo chiều chuỗi thời gian qua ngày, ghi nhận trên hợp đồng tương lai CSI 300).
- m = đóng nến CUỐI − mở nến ĐẦU của phiên trước. Quyết định MỘT lần khi nến 09:15 đóng (09:16).
- |m| ≥ 0,50 × ADR10 và đang phẳng ⇒ vào NGƯỢC dấu m. Stop = đóng nến 09:15 ± 0,40 × ADR10. Không chốt lời.
  EXIT khi nến 14:19 đóng. Tối đa 1 lệnh/ngày.
- Kiểm độ nhạy: `adr_days` 10, `min_move_adr` 0,50, `stop_adr` 0,40.

**#8 — Basis quá đà** (`strategy/basis_reversion.py`). Giả thuyết: HĐ tương lai và chỉ số đồng liên kết, độ lệch được
điều chỉnh dần; khi HĐ chạy quá xa chỉ số trong vài phút (đám đông cá nhân đẩy giá HĐ), HĐ bị kéo về. Rủi ro đã biết
TRƯỚC khi chạy: nếu HĐ DẪN chỉ số (chỉ số tính từ giá khớp cuối của cổ phiếu, hay chậm), độ lệch tự đóng nhờ chỉ số
đuổi theo và chiến lược này lỗ — các nghiên cứu về VN30F mâu thuẫn nhau về chiều dẫn dắt.
- basis(t) = đóng HĐ(t) − đóng chỉ số VN30(t), chỉ ở phút có CẢ HAI nến. Tham chiếu B(t) = trung bình basis của 30
  phút khớp được GẦN NHẤT TRƯỚC t trong hôm nay (chưa đủ 30 ⇒ không xét). d(t) = basis(t) − B(t).
- Xét nến có giờ mở 09:30 … 13:59 (bỏ nến 11:29). |d| ≥ 0,10 × ADR10 và đang phẳng ⇒ vào NGƯỢC dấu d (d > 0 ⇒ bán).
  Stop = đóng HĐ ± 0,15 × ADR10 (xa thêm về phía lệch). Không có giá chốt lời: thoát khi basis(t) − B(lúc vào) về 0
  hoặc đổi dấu, hoặc đã giữ ≥ 30 phút, hoặc nến 14:19 đóng. Tối đa 2 lệnh/ngày. Phút thiếu nến chỉ số ⇒ không vào,
  không xét thoát theo basis (thoát theo giờ vẫn chạy).
- Kiểm độ nhạy: `lookback_minutes` 30, `entry_dev_adr` 0,10, `stop_adr` 0,15.

**#9 — Đà cuối phiên** (`strategy/late_momentum.py`). Giả thuyết: lợi suất từ đóng cửa hôm trước tới gần cuối phiên dự
báo cùng chiều lợi suất nửa giờ cuối (Baltussen, Da, Lammers, Martens 2021, trên hơn 60 HĐ tương lai; có bài báo hiệu
ứng phiên bản qua đêm biến mất ngoài mẫu). Ghi nhận trung thực: họ hàng gần của #3 (đà sáng → chiều, đã KHÔNG CÓ
EDGE); Việt Nam không có quyền chọn chỉ số nên cơ chế phòng hộ gamma của bài gốc không áp dụng.
- r = đóng nến 13:49 − đóng nến cuối phiên trước. Quyết định MỘT lần khi nến 13:49 đóng (13:50).
- |r| ≥ 0,30 × ADR10 và đang phẳng ⇒ vào THEO dấu r. Stop = đóng nến 13:49 ∓ 0,20 × ADR10. Không chốt lời. EXIT khi
  nến 14:19 đóng (giữ 30 phút; nửa giờ cuối thật 14:15–14:45 gồm ATC, bot không được giữ qua 14:25).
- Kiểm độ nhạy: `adr_days` 10, `min_move_adr` 0,30, `stop_adr` 0,20.

**Dữ liệu (cố định):** nến 1 phút SSI, tải lại qua kết nối SSI của Claude như ngày 11/11/2026 (`marketdata_list_intraday_stock_infor`,
theo từng HĐ; HĐ kế tiếp thêm ở ngày trước roll), chế độ NẾN (bid/ask giả ∓ 1 bước, stop khớp ở cực trị nến, nến chạm
cả TP lẫn SL ⇒ SL thắng). #8 thêm nến 1 phút chỉ số VN30 cùng nguồn. Toàn bộ kết luận chạy trên MỘT nguồn (SSI) để
chạy được trên cloud; chế độ nến bi quan hơn tick ~0,2 điểm/lệnh ⇒ thiên về KHÔNG CÓ EDGE — chấp nhận.
- **IS** = 22/07/2025 → 31/12/2025 (~10 phiên đầu làm lịch sử ADR). Đã được #6 dùng làm IS (giả thuyết khác).
- **OOS-A** = 01/01/2026 → 24/03/2026: CHƯA ai chạy chiến lược nào ⇒ sạch.
- **OOS-B** = 25/03/2026 → 30/10/2026: đã bị #1–#5 nhìn qua (trên tick DNSE, giả thuyết khác) ⇒ yếu hơn OOS-A.
- **Loại khỏi kiểm định:** từ 02/11/2026 trở đi. OHLC ngày VN30F 02/11–13/11/2026 (và vài con số chỉ số, basis) đã
  được nhìn trong lần chạy thử nhật ký regime shadow ngày 16/11, TRƯỚC khi đề xuất ba ý tưởng này — kể cả tần suất
  "khoảng 1 lệnh / 3 phiên" của #7 nêu với người dùng là ước từ 10 phiên đó. Dữ liệu MỚI sau 16/11 dùng được để kéo
  dài OOS khi cần.

**Thứ tự và luật kết luận (cố định, cho TỪNG chiến lược):**
1. **Kiểm tra dữ liệu trước:** số ngày giao dịch thiếu so với lịch trong mỗi cửa sổ (thiếu > 10 ngày trong một cửa sổ ⇒
   dừng tìm lỗi đường ống, không kết luận). #8: ngày thiếu nến chỉ số > 10% ngày của một cửa sổ ⇒ #8 **KHÔNG KIỂM
   ĐƯỢC** ở cửa sổ đó (lỗi dữ liệu, không phải kết luận; `n_trials` vẫn tính 9).
2. **Cổng IS** (`backtest.robustness --bars`, dữ liệu nạp CẮT tới 31/12/2025, `--split 2025-12-31` như #6): P&L IS sau
   phí ≤ 0 **hoặc** < 75% biến thể độ nhạy ±20% lãi (6 biến thể) **hoặc** < 50% đoạn walk-forward lãi (4 đoạn) ⇒
   **KHÔNG CÓ EDGE, DỪNG — KHÔNG mở OOS** cho chiến lược đó.
3. **OOS gộp** (`backtest.pooled`, nến): OOS-A ∪ OOS-B, lệnh tính theo ngày VÀO. **CÓ EDGE** ⇔ (a) ≥ 30 lệnh gộp;
   (b) P&L sau phí > 0 ở CẢ HAI cửa sổ (0 lệnh = trượt); (c) p sign-flip chuỗi gộp × 9 < 0,1 (⇔ p < 0,0111);
   (d) P&L gộp > 0 khi trượt 2 tick. Thiếu (a) ⇒ **CHƯA ĐỦ** (kéo dài OOS bằng dữ liệu sau 16/11, KHÔNG đổi tham số);
   trượt bất kỳ (b)(c)(d) ⇒ **KHÔNG CÓ EDGE**, dừng chiến lược đó.
- Báo thêm (không đổi kết luận): P&L theo tháng, theo chiều Long/Short, tỉ lệ thoát theo stop / theo giờ / (#8) theo basis.
- Ba chiến lược độc lập: kết quả của chiến lược này KHÔNG được dùng để sửa chiến lược kia.
- CÓ EDGE vẫn phải paper ổn định (feed thật, tick, bid/ask) trước khi tính đến live.
- **Công cụ cần làm trước khi chạy** (test trước, không đổi engine cho #7/#9): `backtest.pooled` nhận `--bars`;
  #8 cần engine cấp nến chỉ số đã đóng của hôm nay cho chiến lược (`StrategyContext`) và `--ref-bars` ở robustness /
  pooled; runner live/paper từ chối chiến lược cần nến tham chiếu.

### Kết quả bước 1 — kiểm tra dữ liệu #7, #8, #9 (16/11/2026, cloud, TRƯỚC khi chạy bất kỳ chiến lược nào)

- Tải lại nến 1 phút SSI qua kết nối Claude (20 lệnh gọi theo HĐ, `scripts/import_ssi_intraday.py` ⇒ `data/ssi`, 74.431
  nến): SSI hiện trả RỖNG cho VN30F2509 (21/08→17/09/2025), VN30F2512 (20/11→17/12/2025) và VN30F2608 khung tháng 7
  (thử lại 1d/1w/1m và mã liên tục VN30F1M — vẫn rỗng), dù lần tải 11/11/2026 lấy được. `scripts/check_bar_store.py`:
  **IS thiếu 40/115 phiên** ❌ (> 10 ⇒ theo luật: dừng tìm lỗi đường ống, không kết luận); OOS-A thiếu 1/52 ✅; OOS-B
  thiếu 5/152 ✅. Thêm: thiếu HĐ kế tiếp ở 8 ngày trước roll ⇒ không đo được chênh roll ⇒ ~10 phiên sau mỗi roll đó
  không có ADR.
- **Cách sửa (không đổi tham số, cửa sổ hay luật):** dùng kho SSI tải ngày 11/11/2026 (cùng nguồn, cùng tool; theo
  `docs/progress.md` chỉ thiếu 8 ngày, có HĐ kế tiếp 5 ngày trước mỗi roll) đang nằm trên máy người dùng
  (`data/ssi/ohlc1m`). Chạy lại bước 1 trên kho đó TRƯỚC cổng IS. Bản tải lại 16/11 không dùng để kết luận.
- **#8: KHÔNG KIỂM ĐƯỢC** trên IS, OOS-A, OOS-B — nến 1 phút chỉ số VN30 của SSI chỉ có từ 15/10/2026 (có vẻ SSI giữ
  ~1 tháng cuộn; "VN30INDEX" rỗng, "VN30-INDEX" lỗi), DNSE `/price/ohlc` không dùng được (docs/broker_notes.md). Đúng
  luật đăng ký trước: lỗi dữ liệu, không phải kết luận; `n_trials` vẫn tính 9. Chưa viết code #8 (chưa có dữ liệu thì
  không có gì để kiểm). Hướng khả thi duy nhất: lưu nến chỉ số mỗi ngày từ nay, kiểm #8 trên dữ liệu MỚI (đăng ký cửa
  sổ trước khi có đủ dữ liệu).
- Công cụ thêm hôm nay (test trước): `backtest.pooled --bars`, `backtest.robustness --until` (cổng IS không nạp nến sau
  mốc), `scripts/check_bar_store.py`, `scripts/import_ssi_intraday.py`. Chạy thử trên dữ liệu GIẢ ngẫu nhiên: #7 vào
  lệnh 09:16, #9 vào 13:50, không cảnh báo — chưa chạy chiến lược nào trên dữ liệu thật.

### Kết quả #7 — cổng IS (16/11/2026, laptop, `scripts/is_gate.py`, kho SSI tải 11/11/2026)

- Bước 1 trên kho laptop: IS thiếu 2/115 phiên (16–17/10/2025), thiếu HĐ kế tiếp ngày trước roll 15/10 ✅; OOS-A thiếu
  1/52 ✅; OOS-B thiếu 5/152 ✅ ⇒ được chạy cổng IS.
- **#7: KHÔNG CÓ EDGE — DỪNG, KHÔNG mở OOS.** IS 41 lệnh, −15.364.700đ (thắng 29%, PF 0,58); trượt 2 tick −17,07tr.
  Độ nhạy 0/6 lãi (adr_days 8/12: −19,46/−13,77tr; min_move_adr 0,4/0,6: −20,91/−17,93tr; stop_adr 0,32/0,48:
  −11,49/−15,38tr). Walk-forward 1/4 (−0,85 / −2,58 / +1,83 / −13,76tr). Theo tháng: 08 −0,85 · 09 −1,61 · 10 −2,69 ·
  11 +2,22 · 12 −12,43tr. Long 15 lệnh −1,88tr; Short 26 lệnh −13,48tr. Thoát: theo giờ 19, risk đóng ép 15, stop 7.
- Ghi nhận (không đổi kết luận): (1) stop 0,40·ADR (ADR IS ~39 điểm ⇒ ~15,6 điểm) xa hơn lỗ ngày 15 điểm ⇒ 15 lệnh bị
  risk đóng ép trước stop; biến thể stop 0,32 vẫn lỗ 11,5tr. (2) Thua chủ yếu ở phía Short: sau phiên tăng mạnh giá
  thường tăng tiếp ⇒ giai đoạn này theo đà qua ngày, NGƯỢC giả thuyết. KHÔNG thử bản đảo ngược trên dữ liệu này (ý
  tưởng sinh ra SAU khi nhìn kết quả = đào dữ liệu); muốn thử phải là cấu hình mới đăng ký trước, kiểm trên dữ liệu
  chưa nhìn. OOS-A vẫn sạch với #7.

### Kết quả #9 — cổng IS (16/11/2026, laptop, `scripts/is_gate.py`, kho SSI tải 11/11/2026)

- **#9: KHÔNG CÓ EDGE — DỪNG, KHÔNG mở OOS.** IS 40 lệnh, −2.168.000đ (thắng 40%, PF 0,88); trượt 2 tick −2,97tr. Phí
  ~1,87tr ⇒ trước phí ≈ −0,3tr (hoà). Độ nhạy 3/6 lãi (adr_days 8/12: +0,64/−2,25tr; min_move_adr 0,24/0,36:
  −1,85/+4,03tr; stop_adr 0,16/0,24: −1,99/+0,14tr) — dấu đổi qua lại quanh 0 = nhiễu. Walk-forward 1/4 (−0,25 /
  −3,48 / +3,55 / −2,13tr). Theo tháng: 08 −0,25 · 09 −4,38 · 10 +0,90 · 11 +2,86 · 12 −1,30tr. Long 29 lệnh +3,84tr;
  Short 11 lệnh −6,00tr. Thoát: theo giờ 21, stop 19. Lệnh vào đúng 31/12/2025 (công cụ tính là OOS): 1 lệnh −0,14tr.
- Ghi nhận (không đổi kết luận): lãi dồn vào phía Long trong giai đoạn thị trường tăng (cuối 2025) — giống phơi nhiễm
  thị trường hơn là đà cuối phiên. KHÔNG thử bản "chỉ Long" hay ngưỡng 0,36 (biến thể tốt nhất) — chọn sau khi nhìn =
  đào dữ liệu.

### Tổng kết gói 2 (16/11/2026): 9 cấu hình, CHƯA có cấu hình nào có edge

- #7 trượt cổng IS (lỗ cả trước phí); #8 KHÔNG KIỂM ĐƯỢC (thiếu dữ liệu chỉ số); #9 trượt cổng IS (trước phí ≈ hoà).
- OOS-A (nến SSI 01/01→24/03/2026) vẫn CHƯA ai chạy chiến lược nào ⇒ còn sạch cho ý tưởng sau (đăng ký trước,
  `n_trials` = 10 trở lên).
- Mẫu hình chung của 9 lần thử: các ý tưởng giữ lệnh trong ngày, 1 HĐ, chi phí ~0,9 điểm/lượt, chưa lần nào có lãi
  trước phí đủ lớn để bù phí một cách ổn định. `max_contracts` giữ 1; không paper/live vì lý do edge.

### Sửa nhật ký regime shadow — thêm thế giới qua đêm + tin tới sáng (18/11/2026, người dùng đồng ý)

- **Vì sao thiếu dữ liệu:** không phải lỗi `vnstock-dashboard`. Dashboard lấy số thế giới từ Yahoo/FRED/gold-api và
  tin từ RSS (cafef, vnexpress, CNBC, MarketWatch); môi trường cloud chỉ mở `developers.tcbs.com.vn` và
  `developers.dnse.com.vn` ⇒ proxy chặn hết. Connector Finhay đóng băng số quốc tế từ 24/10/2026 (lỗi phía Finhay);
  tin Finhay gần như trống từ ~21:30 tới sáng.
- **Sửa:** mở `query1.finance.yahoo.com`, `cafef.vn`, `vnexpress.net`, `feeds.content.dowjones.io` cho môi trường cloud
  (CNBC bị Akamai chặn máy chủ cloud ⇒ bỏ); `scripts/overnight_pack.py` (test viết trước, không test nào ra mạng)
  in giá kèm thời điểm và tiêu đề tin trong cửa sổ [15:00 phiên trước, lúc chạy]; `research/regime_shadow.md` Bước 1
  mục 9 bắt buộc chạy script.
- **Hệ quả theo luật đăng ký ("đổi danh sách nguồn dữ liệu = thí nghiệm MỚI"):** cửa sổ kết luận 60 phiên tính từ
  phiên đầu tiên có gói mới = **19/11/2026** (`research.regime_shadow.verdict_from`). Nhận định 17/11 và 18/11 (gói cũ,
  thiếu số qua đêm) vẫn được chấm để theo dõi, KHÔNG vào kết luận. Mọi luật khác (nhãn, ngưỡng, câu hỏi chính, 60
  phiên, p < 0,05, hai baseline) giữ nguyên.
- Ghi nhận trung thực: nhận định 18/11 ghi lúc 07:56 khi chưa có số qua đêm; script chạy thử lúc 08:05 cùng ngày cho
  thấy S&P 500 −1,03%, Dow −1,64%, VIX +11% phiên 17/11 — đúng loại thông tin nhóm AI đã thiếu. Không ghi lại nhận
  định 18/11 (luật không ghi đè).
- Bổ sung cùng ngày (18/11, trước phiên 19/11 nên thuộc gói mới, KHÔNG dời `verdict_from`): khối ngoại trên phái sinh
  lấy được qua SSI `marketdata_list_daily_stock_infor` khi gọi bằng mã KRX (đo: 17/11 VN30F2611 mua 6.407 / bán 7.945,
  ròng −1.538 HĐ, −283 tỷ) — quy trình Bước 1 mục 5b. Tự doanh và OI phái sinh: vnstock-dashboard cũng không có
  (`vnstock_futures_foreign_view.py`: nguồn không có OI) ⇒ vẫn thiếu.

### Thêm vị thế ròng khối ngoại phái sinh vào gói sáng (19/11/2026, người dùng yêu cầu) ⇒ `verdict_from` = 20/11/2026

- `scripts/foreign_futures_position.py` (test viết trước): vị thế ròng ước tính mỗi HĐ đang lưu hành = Σ (KL mua − KL
  bán) khối ngoại từ phiên niêm yết, nguồn SSI `marketdata_list_daily_stock_infor` theo mã KRX (range 1y, phân trang).
  Đối chiếu: VN30F2612 từ SSI riêng (147 phiên 17/04→18/11/2026) = +1.642 HĐ, khớp seed vnstock-dashboard + SSI;
  VN30F2611 = −11.479 HĐ. Quy trình sáng Bước 1 mục 5b.
- Đổi nguồn dữ liệu sau khi cửa sổ đã mở 19/11 ⇒ theo luật đăng ký: thí nghiệm mới, **cửa sổ kết luận 60 phiên tính
  từ 20/11/2026**. Nhận định 19/11 (gói chưa có vị thế ròng) chỉ theo dõi, như 17–18/11. Đề xuất từ đây CHỐT gói dữ
  liệu: mỗi lần thêm nguồn lại mất cửa sổ đã chạy.

### CHỐT gói dữ liệu nhật ký regime shadow (19/11/2026, người dùng quyết)

- Gói dữ liệu buổi sáng được CHỐT như `research/regime_shadow.md` Bước 1 ở commit này (mục 1–9, gồm 5b vị thế ròng
  khối ngoại và 9 thế giới qua đêm). Cửa sổ kết luận: 60 phiên chấm được đầu tiên từ **20/11/2026**.
- Từ nay KHÔNG thêm, bớt hay đổi nguồn trong gói cho tới khi có kết luận 60 phiên. Nguồn nào hỏng giữa chừng ⇒ ghi vào
  `inputs.missing` của ngày đó và chạy tiếp, KHÔNG thay nguồn khác và KHÔNG dời mốc. Ý tưởng nguồn mới (OI, tự doanh…)
  ghi lại để dùng cho thí nghiệm SAU, không chen vào thí nghiệm đang chạy.


## Cổng lực thống kê — áp dụng từ ý tưởng #10 (27/11/2026, người dùng đồng ý làm cổng)

KHÔNG phải một lần thử: không thêm dòng bảng, `n_trials` giữ 9. Đây là luật về việc ĐƯỢC đăng ký hay không.

- **Vì sao:** kiểm định quyết định là p sign-flip × `n_trials` < 0,1 trên lệnh OOS gộp (`backtest.pooled`). Với ý tưởng
  thứ 10 mỗi phép thử cần p < 0,01. Công thức chuẩn, một phía, lực 80%: lợi thế nhỏ nhất bắt được =
  (z₀.₉₉ + z₀.₈) × sd/√n = 3,17 × sd/√n. Với sd = 10 điểm/lệnh: 60 lệnh ⇒ 4,09 điểm/lệnh; 100 ⇒ 3,17; 300 ⇒ 1,83;
  1.000 ⇒ 1,00. Chi phí mỗi lượt ~0,9 điểm. Tức là các lần thử kiểu "≤ 2 lệnh/ngày, vài chục lệnh OOS" chỉ có thể
  phát hiện lợi thế rất lớn; chúng KHÔNG bác được lợi thế cỡ 1–2 điểm/lệnh, và mỗi lần thử lại làm ngưỡng p chặt thêm.
- **Công cụ:** `backtest/power.py` (`python -m backtest.power`), test viết trước (`tests/test_power.py`).
  `power_normal`, `min_detectable_edge`, `trades_needed` (công thức); `simulated_power` (lấy mẫu lại P&L của một chiến
  lược tham chiếu ĐÃ TRỪ TRUNG BÌNH + lợi thế giả định, chạy đúng `monte_carlo_pvalue`); `power_gate` (kết luận).
- **Luật (CHỐT trước khi xét #10):**
  1. Bản đăng ký trước phải ghi: (a) lợi thế giả định SAU phí, điểm/lệnh, kèm lý do; (b) số lệnh OOS gộp dự kiến và
     cách ước lượng; (c) độ phân tán lấy từ đâu — `--sd`, hoặc một chiến lược tham chiếu đã thử, chạy trên dữ liệu ĐÃ
     dùng (`--until`, không chạm cửa sổ còn sạch như OOS-A).
  2. Chạy `python -m backtest.power` với `n_trials` = số dòng bảng + 1 (mặc định của công cụ); dán kết quả vào bản
     đăng ký.
  3. ĐỦ LỰC ⇔ số lệnh dự kiến ≥ 30 VÀ kiểm định còn đạt được (p nhỏ nhất 1/(mc_sims+1) × n_trials < 0,1) VÀ lực ≥ 80%.
     KHÔNG ĐỦ LỰC ⇒ không đăng ký, không viết code chiến lược, không thêm dòng bảng, không tăng `n_trials`.
  4. Không nâng lợi thế giả định hay số lệnh cho vừa cổng: lợi thế thật nhỏ hơn giả định thì lần thử vẫn trượt và vẫn
     tốn một `n_trials`. Đổi giả định phải có lý do mới, ghi tại đây.
  5. Ngưỡng 80% và α = 0,1/`n_trials` là mức quy ước Claude đề xuất; đổi ngưỡng phải ghi tại đây TRƯỚC khi xét ý tưởng
     kế tiếp.
- **Giới hạn đã biết:** lực là CẬN TRÊN (luật gộp còn đòi mọi cửa sổ lãi và chịu trượt giá căng); công thức là xấp xỉ
  chuẩn, mô phỏng mới dùng hình dạng P&L thật; độ phân tán của chiến lược tham chiếu có thể khác ý tưởng mới;
  `mc_sims` = 1.000 ⇒ từ `n_trials` = 101 kiểm định không thể đạt (công cụ báo).
- **Chạy thử đường mô phỏng (cloud, kho SSI thiếu ngày, nến tới hết 31/12/2025 — dữ liệu IS đã dùng của #6/#7/#9):** ORB
  làm tham chiếu, 136 lệnh, độ lệch chuẩn 12,28 điểm/lệnh (P&L của ORB KHÔNG được in hay xem — công cụ chỉ lấy độ phân
  tán). Lợi thế giả định 2 điểm, 100 lệnh, `n_trials` 10 ⇒ lực mô phỏng 22% (công thức 24%), báo động giả 1,8% (mức
  danh nghĩa 1%, 400 lần lặp). Số chính thức phải chạy lại trên laptop với kho đầy đủ.

## Giai đoạn đo tín hiệu — tách "tín hiệu có dự báo được không" khỏi "chiến lược có lãi không" (27/11/2026, người dùng đồng ý)

KHÔNG phải một lần thử: không thêm dòng bảng, `n_trials` giữ 9. Đây là luật về TRÌNH TỰ nghiên cứu từ ý tưởng #10.

- **Vì sao:** chín lần thử trước gộp tín hiệu + stop + chốt lời + giới hạn lệnh và kiểm trên vài chục lệnh ⇒ lực thấp
  (mục "Cổng lực thống kê") và trượt mà không biết trượt ở đâu. Đo riêng tín hiệu dùng MỌI nến: mỗi ngày ~200 quan sát.
- **Công cụ:** `backtest/signal_study.py` (`python -m backtest.signal_study`), test viết trước (`tests/test_signal_study.py`).
  Tín hiệu là hàm thuần `(bars_today, history) -> số | None`, chạy trong `BacktestEngine` qua một "chiến lược" không ra
  lệnh ⇒ nhận đúng dữ liệu chiến lược thật nhận (hợp đồng giao dịch, back-adjust qua roll, chỉ nến đã đóng). Quan sát:
  tín hiệu ở nến i ⇒ vào giá MỞ nến i+1, ra giá ĐÓNG nến i+h, trong cửa sổ được phép của luật rủi ro (vào 09:15 →
  trước 14:15, ra trước 14:25, bỏ ngày đáo hạn). Thống kê theo NGÀY: IC Spearman từng ngày, p sign-flip một phía theo
  chiều đã đăng ký × `n_trials` < 0,1, ≥ 50% trong 4 đoạn walk-forward đúng chiều, ≥ 30 ngày. Độ lớn: lợi suất kỳ sau lấy
  dấu theo tín hiệu tại các nến |tín hiệu| ≥ ngưỡng, đã trừ trôi giá trung bình trong ngày, trừ chi phí một lượt của
  engine (phí + thuế hai chiều + mỗi chiều trượt 1 bước và nửa spread = 0,87 điểm với settings hiện tại).
- **Luật (CHỐT trước khi xét #10):**
  1. Trước mỗi phép đo, ghi và commit bản đăng ký: công thức tín hiệu (hàm trong `strategy/`), kỳ `h` (số nến), chiều
     (+1 thuận / −1 nghịch), ngưỡng |tín hiệu| dùng để đo độ lớn, cửa sổ IS và cửa sổ OOS, lý do.
  2. Mỗi (tín hiệu, tham số, kỳ, ngưỡng) đo trên dữ liệu thật = MỘT dòng bảng, `n_trials` + 1 — chung một sổ với chiến
     lược. Không quét nhiều kỳ hay ngưỡng rồi chọn cái đẹp nhất.
  3. Đo trên IS. KHÔNG CÓ TÍN HIỆU hoặc KHÔNG ĐỦ TRẢ PHÍ ⇒ dừng, không dựng chiến lược. ĐỦ LỚN ⇒ đo lại ĐÚNG MỘT lần
     trên cửa sổ OOS đã đăng ký, cùng tham số và cùng `n_trials`; phải ĐỦ LỚN lần nữa.
  4. Qua cả hai ⇒ chạy cổng lực thống kê với lợi thế giả định KHÔNG cao hơn lợi thế ròng đo ở OOS, rồi mới đăng ký
     chiến lược (một lần thử riêng, kiểm định như cũ).
  5. Giả dược (`placebo_signal`) không mang giả thuyết ⇒ chạy để thử đường ống không tính là lần thử.
- **Giới hạn đã biết:** độ lớn là ước lượng SÀNG LỌC (bỏ qua luật một vị thế, stop, số lệnh/ngày; các nến vượt ngưỡng
  liền nhau không phải các lệnh riêng); `h` tính theo số nến nên phút thiếu và giờ nghỉ trưa không được bù; kiểm định
  coi các NGÀY là độc lập; "chung một sổ `n_trials`" là đề xuất của Claude — đổi phải ghi tại đây trước phép đo đầu tiên.
- **Thử đường ống bằng giả dược (cloud, kho SSI thiếu ngày, nến tới hết 31/12/2025, kỳ 5 nến):** 74 ngày, 15.540 quan
  sát (~210/ngày), IC trung bình −0,0019, độ lệch chuẩn IC ngày 0,0495, p 0,616 ⇒ KHÔNG CÓ TÍN HIỆU, đúng như phải thế.
  Từ độ lệch chuẩn này: với 74 ngày và `n_trials` 10 (p < 0,01, lực 80%), IC trung bình nhỏ nhất bắt được ≈
  3,17 × 0,0495/√74 ≈ 0,018. Trôi giá trung bình 0,13 điểm mỗi 5 nến trong giai đoạn đó (đã trừ khỏi phép đo độ lớn).
- **⚠ ĐÍNH CHÍNH (27/11/2026, cùng ngày):** cách tính "IC Spearman từng ngày" và "trừ trôi giá trong ngày" mô tả ở mục
  này bị LỆCH với tín hiệu chậm và đã được thay; con số 0,018 chỉ đúng cho tín hiệu đổi độc lập từng nến. Xem mục
  "Sửa phương pháp đo tín hiệu" bên dưới.

## Đăng ký trước #10, #11, #12 — ba phép ĐO TÍN HIỆU (27/11/2026 — TRƯỚC khi viết code tín hiệu hay chạy trên dữ liệu)

Người dùng chọn đo cả ba ứng viên (27/11/2026) ⇒ **`n_trials` = 12** (thêm 3 dòng bảng); cả ba phép đo dùng
`--n-trials 12` ⇒ mỗi phép cần p < 0,1/12 = 0,0083. Theo luật "Giai đoạn đo tín hiệu": đây là phép đo tín hiệu
(`backtest.signal_study`), CHƯA phải chiến lược. Mọi con số dưới đây CHỐT từ suy luận; đổi bất kỳ số nào = cấu hình MỚI.

Chung cho cả ba:
- Tín hiệu là hàm thuần `(bars_today, history)` trong `strategy/signals.py`, chỉ dùng nến đã đóng. Quan sát: tín hiệu ở
  nến i ⇒ vào giá MỞ nến i+1, ra giá ĐÓNG nến i+h; nến vào mở trong [09:15, 14:15), nến ra đóng không muộn hơn 14:25;
  bỏ ngày đáo hạn. Chi phí một lượt theo settings (0,87 điểm).
- Kết luận theo `backtest.signal_study.study` với luật mặc định (≥ 30 ngày có IC; IC trung bình đúng chiều; p sign-flip
  × 12 < 0,1; ≥ 50% trong 4 đoạn đúng chiều; ≥ 30 ngày có tín hiệu vượt ngưỡng; lợi thế thô − chi phí > 0).
- **Trình tự cho TỪNG phép đo:** (1) kiểm tra dữ liệu — số ngày giao dịch thiếu trong mỗi cửa sổ (`scripts/check_bar_store.py`;
  thiếu > 10 ngày ⇒ dừng, không kết luận); (2) đo IS; kết luận khác "ĐỦ LỚN" ⇒ DỪNG, không mở OOS, không sửa tham số
  để cứu; (3) "ĐỦ LỚN" ⇒ ghi con số ngưỡng của IS vào đây, rồi đo OOS ĐÚNG MỘT lần với ngưỡng đó và mọi tham số giữ
  nguyên; phải "ĐỦ LỚN" lần nữa; (4) qua cả hai ⇒ cổng lực thống kê (lợi thế giả định ≤ lợi thế ròng đo ở OOS) rồi
  mới đăng ký chiến lược (lần thử riêng).
- Ngưỡng "phân vị 85% của |tín hiệu| trên quan sát IS": tính CHỈ từ giá trị tín hiệu (không dùng lợi suất kỳ sau), bằng
  tuỳ chọn `--threshold-quantile 0.85` (thêm vào công cụ trước khi chạy). Chọn 85% vì ngưỡng hoà vốn ước lượng trước
  đó tính cho khoảng 13% số nến mạnh nhất. `--n-trials` của công cụ đổi mặc định thành số dòng bảng (phép đo đã có dòng).
- Ba phép đo độc lập: kết quả phép này KHÔNG được dùng để sửa phép kia.

**#10 — Dòng tiền theo khối lượng** (`volume_flow`). Giả thuyết: thị trường ~95% khối lượng là cá nhân ⇒ dòng lệnh một
chiều có quán tính; khối lượng dồn vào các nến tăng (giảm) trong nửa giờ qua báo trước giá đi tiếp cùng chiều trong
giờ tới. Nguồn thông tin MỚI: chín lần thử trước chỉ dùng giá. Điểm yếu biết trước: dấu của nến 1 phút là xấp xỉ thô
của dòng lệnh chủ động.
- W = 30 nến đã đóng gần nhất của HÔM NAY, gồm nến hiện tại. Hôm nay chưa đủ 30 nến ⇒ không có tín hiệu. Bất kỳ nến
  nào trong W có `volume_reliable = False` ⇒ không có tín hiệu. Tổng khối lượng W = 0 ⇒ không có tín hiệu.
- F = Σ_W dấu(đóng − mở) × khối lượng / Σ_W khối lượng ∈ [−1, 1] (nến đóng = mở góp 0 vào tử số).
- Kỳ h = 60 nến. Chiều +1. Ngưỡng độ lớn = phân vị 85% của |F| trên quan sát IS.
- Dữ liệu: nến 1 phút DNSE dựng từ khớp lệnh (`data/history/ohlc1m`, khối lượng tin được). KHÔNG dùng nến SSI: khối
  lượng SSI chưa đối chiếu từng phút (`volume_reliable = False`). **IS** = 11/05/2026 → 31/08/2026. **OOS** =
  01/09/2026 → 30/10/2026 (đã bị #1–#5 nhìn qua với giả thuyết khác, chỉ dùng giá ⇒ OOS yếu hơn OOS-A; chấp nhận vì
  không có cửa sổ nào khác có khối lượng tin được). Từ 02/11/2026 trở đi loại khỏi phép đo (đã ghi 16/11).

**#11 — Xu hướng trong ngày** (`intraday_trend`). Giả thuyết: đà trong ngày (lợi suất từ đầu phiên dự báo phần còn lại
của phiên — ghi nhận trên chỉ số Mỹ và hợp đồng tương lai chỉ số Trung Quốc). Bốn chiến lược theo đà (#1–#4) và #9 đã
trượt, nhưng mỗi lần chỉ vài chục lệnh ở một khung giờ cố định; phép đo này hỏi câu tổng quát trên mọi nến để đóng
hoặc mở lại cả họ ý tưởng. Xác suất thành công thấp nhất trong ba — biết trước.
- T = (đóng nến hiện tại − mở nến ĐẦU TIÊN của hôm nay) / ADR10. ADR10 = trung bình (đỉnh − đáy) 10 phiên TRƯỚC
  (`strategy.indicators.adr_before`, lịch sử back-adjust); thiếu ⇒ không có tín hiệu. `history_days` = 10.
- Kỳ h = 60 nến. Chiều +1. Ngưỡng độ lớn = phân vị 85% của |T| trên quan sát IS.
- Dữ liệu: nến 1 phút SSI (`data/ssi/ohlc1m`, kho đầy đủ trên laptop). **IS** = 22/07/2025 → 31/12/2025 (dữ liệu nạp
  CẮT tới 31/12/2025; ~10 phiên đầu làm lịch sử ADR). **OOS** = OOS-A 01/01/2026 → 24/03/2026 (chưa chiến lược nào
  chạy ⇒ sạch).

**#12 — Basis lệch khỏi mức quen** (`basis_deviation`). Giả thuyết như #8 (16/11): hợp đồng và chỉ số bị buộc vào nhau;
khi đám đông đẩy hợp đồng lệch xa chỉ số trong vài phút, hợp đồng bị kéo về. Rủi ro biết trước: nếu hợp đồng DẪN chỉ
số thì độ lệch tự đóng nhờ chỉ số đuổi theo và chiều đăng ký sai. #8 (chiến lược) chưa từng chạy vì thiếu dữ liệu;
phép đo này là bước trước của nó, tính là lần thử riêng.
- basis(t) = đóng HĐ(t) − đóng VN30(t), chỉ ở phút có CẢ HAI nến. B(t) = trung bình basis của 30 phút khớp được GẦN
  NHẤT TRƯỚC t trong hôm nay (chưa đủ 30 ⇒ không có tín hiệu). D(t) = (basis(t) − B(t)) / ADR10. Phút thiếu nến chỉ số
  ⇒ không có tín hiệu. (Đúng định nghĩa d và B của #8.)
- Kỳ h = 30 nến. Chiều −1 (D > 0 ⇒ kỳ vọng HĐ giảm). Ngưỡng độ lớn |D| ≥ 0,10 (mức vào lệnh đã đăng ký của #8).
- Dữ liệu: nến 1 phút SSI của HĐ và của chỉ số VN30 (cùng nguồn, cùng mốc phút; chỉ số chỉ có từ 15/10/2026).
  **IS** = 15/10/2026 → 31/12/2026. **OOS** = 04/01/2027 → 31/03/2027. Đo IS khi cửa sổ IS đã kết thúc và công cụ đã
  nhận được chuỗi thứ hai (việc riêng, test trước); đo OOS sau 31/03/2027. Ngày thiếu nến chỉ số > 10% số ngày của một
  cửa sổ ⇒ KHÔNG ĐO ĐƯỢC ở cửa sổ đó (lỗi dữ liệu, `n_trials` vẫn tính).

**Ghi nhận trung thực — những gì đã được nhìn TRƯỚC khi đăng ký:**
- Số mô tả từ giả dược trên nến SSI tới 31/12/2025 (kho cloud thiếu ngày): độ lệch chuẩn lợi suất theo kỳ (5/15/30/60/120
  nến: 3,20/5,55/7,62/10,36/13,32 điểm), độ lệch chuẩn IC ngày (0,049/0,055/0,060/0,084/0,124), trôi giá 0,13 điểm mỗi 5
  nến. Không phụ thuộc tín hiệu nào; dùng để chọn kỳ 60 nến (kỳ ngắn không thể hoà vốn với chi phí 0,87 điểm).
- Kết quả chín lần thử trước trên chính các cửa sổ IS này (vd ORB trước phí ≈ +0,2 điểm/lượt trên IS DNSE; #9 trước phí
  ≈ hoà và #7 lỗ trước phí trên IS SSI) ⇒ chiều THUẬN của #11 không hoàn toàn "mù" với IS. Vì vậy IS chỉ là sàng lọc;
  bằng chứng là cửa sổ OOS.
- #12: từ 16/11 tới 27/11, nhật ký regime shadow mỗi sáng đã nhìn OHLC ngày, basis lúc đóng cửa và mô tả dáng phiên
  trước của hợp đồng. CHƯA ai tính độ lệch basis trong ngày so với trung bình 30 phút. Nhật ký đó sẽ tiếp tục nhìn số
  NGÀY trong suốt cửa sổ IS/OOS của #12; cấu hình #12 đã chốt nên việc nhìn không đổi được gì.

## Sửa phương pháp đo tín hiệu — TRƯỚC khi bất kỳ tín hiệu thật nào chạy trên dữ liệu thật (27/11/2026)

KHÔNG phải một lần thử. Công thức tín hiệu, kỳ, chiều, ngưỡng, cửa sổ và `n_trials` = 12 của #10–#12 GIỮ NGUYÊN.

- **Phát hiện:** thử đường ống #10 và #11 trên nến GIẢ là bước ngẫu nhiên (không có gì để dự báo), công cụ báo IC
  Spearman theo ngày −0,16 (t = −3,6) và −0,50 (t = −5,3), lợi thế thô −1,70 và −5,97 điểm. Ba nguyên nhân, đều là dùng
  thông tin TƯƠNG LAI của chính ngày đó: (1) xếp hạng / định tâm tín hiệu và lợi suất TRONG ngày; (2) trừ lợi suất kỳ
  sau trung bình CỦA NGÀY để khử trôi giá; (3) lấy trung bình của trung bình ngày cho lợi thế thô, trong khi số nến
  vượt ngưỡng của một ngày phụ thuộc diễn biến sau đó. Với tín hiệu chậm (mức giá, dòng tiền 30 nến, độ lệch) điều này
  tạo "đảo chiều" giả (lệch kiểu Dickey–Fuller). Giả dược không lộ lỗi vì nó đổi độc lập từng nến.
- **Chưa có gì bị nhiễm:** trước khi sửa chỉ có giả dược chạy trên dữ liệu thật; #10/#11 mới chạy trên nến giả.
- **Sửa (test viết kèm, có test "bước ngẫu nhiên + tín hiệu chậm ⇒ không ra đảo chiều"):** thống kê kiểm định là "điểm
  ngày" = trung bình trong ngày của (tín hiệu × lợi suất kỳ sau) chia hằng số chuẩn hoá của cả mẫu — không xếp hạng,
  không định tâm trong ngày; trôi giá trừ đi là trung bình của CÁC NGÀY KHÁC; lợi thế thô là trung bình trên mọi nến
  vượt ngưỡng. Trong luật chung của #10–#12, cụm "≥ 30 ngày có IC; IC trung bình đúng chiều" đọc là "≥ 30 ngày đủ
  quan sát; điểm ngày trung bình đúng chiều"; mọi điều kiện khác giữ nguyên.
- **Hiệu chuẩn trên bước ngẫu nhiên** (300 bộ × 110 ngày × 240 nến, 1,34 điểm/nến ≈ độ lệch chuẩn lợi suất 60 nến 10,4
  điểm đo trên nến SSI; ngưỡng phân vị 85%):
  - kiểu #11 (mức giá so với giá mở, kỳ 60): t trung bình −0,14; báo động giả ở p < 0,10: thuận 5,3% / nghịch 10,7%; ở
    p < 0,0083: 1,0% / 1,7%; độ lệch chuẩn điểm ngày 0,529; lợi thế thô trung bình −0,13, độ lệch chuẩn giữa các bộ 1,13 điểm.
  - kiểu #10 (khối lượng theo chiều nến 30 nến, kỳ 60): t −0,04; 10,3% / 12,7%; 1,0% / 1,0%; 0,389; −0,03 và 0,85 điểm.
  - kiểu #12 (lệch khỏi trung bình 30 nến, kỳ 30): t −0,06; 10,0% / 11,3%; 0,0% / 2,0%; 0,296; −0,02 và 0,46 điểm.
  ⇒ gần mức danh nghĩa; hơi rộng tay ở chiều NGHỊCH (chiều của #12) ⇒ trước khi đo #12 phải hiệu chuẩn lại với nhiều
  bộ hơn. Kịch bản hiệu chuẩn chưa nằm trong repo (việc riêng, cần test).
- **Lực THẬT của ba phép đo** (p < 0,0083, lực 80% ⇒ 3,24 × sai số chuẩn; thay cho con số 0,018–0,046 suy từ giả dược):
  lợi thế thô nhỏ nhất bắt được ≈ 3,7 điểm/lượt cho #11 (~105 ngày IS), 3,3 điểm cho #10 (78 ngày), 2,1 điểm cho #12
  (~54 ngày); theo tương quan: 0,17 / 0,14 / 0,13. Hoà vốn là 0,87 điểm (tương quan ước 0,04–0,06). Tức là ba phép đo
  chỉ bắt được lợi thế gấp ~2,5–4 lần chi phí; "KHÔNG CÓ TÍN HIỆU" phải đọc là "không có lợi thế RẤT LỚN", không phải
  "không có lợi thế". Nguyên nhân gốc: số lượt đặt cược độc lập ≈ số ngày × 240 / kỳ; kỳ dài thì ít lượt, kỳ ngắn thì
  không trả nổi phí.
- **Lỗi quy trình (Claude):** #10–#12 được đăng ký TRƯỚC khi có con số lực này; bảng "tương quan nhỏ nhất đo được" đưa
  cho người dùng ngày 27/11 là quá lạc quan với tín hiệu chậm. Người dùng quyết định chạy hay rút; `n_trials` giữ 12
  trong cả hai trường hợp (như tiền lệ #8).
- **Luật bổ sung cho các phép đo SAU #12:** trước khi đăng ký, chạy công thức tín hiệu trên bước ngẫu nhiên để (a) xác
  nhận không lệch và (b) biết lợi thế nhỏ nhất bắt được với số ngày hiện có; không đủ lực ⇒ không đăng ký.

### Kết quả #10 và #11 — đo IS (28/11/2026, desktop `E:\ft-research` ở commit de43eb7)

- **Kiểm tra dữ liệu (bước 1) ✅:** SSI IS 115 phiên thiếu 2 (16–17/10/2025), thiếu HĐ kế tiếp ngày trước roll 15/10;
  OOS-A 52 phiên thiếu 1 (13/02), thiếu HĐ kế tiếp 14/01 và 12/02. DNSE IS 80 phiên và OOS 42 phiên, thiếu 0.
- **#11 IS** (nến SSI tới 31/12/2025, kỳ 60, chiều +1): 113 ngày nạp, bỏ 4 ngày đáo hạn; 89 ngày có quan sát (thiếu lịch sử
  10 phiên quanh roll và đầu kho), 14.329 quan sát. Tương quan trung bình −0,0206, độ lệch chuẩn theo ngày 0,6086,
  t = −0,32; p 0,632 × 12 = 1,000; walk-forward 50%. Ngưỡng phân vị 85% |T| = 0,459210; 42 ngày, 24,2 nến/ngày vượt ngưỡng;
  lợi thế thô 0,27 − chi phí 0,87 = −0,59 điểm. Trôi giá cả mẫu 1,52 điểm mỗi 60 nến. ⇒ **KHÔNG CÓ TÍN HIỆU, dừng.**
- **#10 IS** (nến DNSE tới 31/08/2026, kỳ 60, chiều +1): 80 ngày nạp, bỏ 4 ngày đáo hạn; 75 ngày, 10.738 quan sát. Tương
  quan +0,0047, độ lệch chuẩn theo ngày 0,4369, t = 0,09; p 0,470 × 12 = 1,000; walk-forward 50%. Ngưỡng 0,365250; 73 ngày,
  21,5 nến/ngày; lợi thế thô 0,10 − 0,87 = −0,77 điểm. Trôi giá 0,24 điểm mỗi 60 nến. ⇒ **KHÔNG CÓ TÍN HIỆU, dừng.**
- Cả hai tương quan nằm sát 0 (|t| < 0,35), lợi thế thô ≤ 0,27 điểm — xa cả ngưỡng phát hiện (~3,3–3,7 điểm) lẫn chi phí.
  Theo luật: không mở OOS, không sửa tham số. OOS-A (SSI 01/01→24/03/2026) VẪN SẠCH; OOS DNSE 01/09→30/10/2026 không bị
  #10 nhìn. Bảng nhóm tín hiệu của #11 (mô tả) có hình chữ U — KHÔNG được dùng làm giả thuyết mới từ chính dữ liệu này.
- **Độ phân tán thật cho cổng lực** (`backtest.power`, ORB làm tham chiếu, nến DNSE tới 06/11/2026, 222 lệnh): độ lệch
  chuẩn 9,49 điểm/lệnh (P&L của ORB không xem). Với `n_trials` 13: 60 lệnh ⇒ lợi thế nhỏ nhất bắt được 4,00 điểm/lệnh;
  1.000 lệnh ⇒ 0,98. Lợi thế giả định 1,5 điểm cần ~427 lệnh OOS.
- Tổng: 12 cấu hình đã thử (9 chiến lược + 3 phép đo; #12 chờ dữ liệu), chưa có tín hiệu/edge nào.

### Kết quả #12 — đo IS (02/01/2027, cloud, commit 856aae6)

- **Kiểm tra dữ liệu (bước 1) ✅:** 55 phiên 15/10 → 31/12/2026; HĐ giao dịch thiếu 0, HĐ kế tiếp ngày trước roll thiếu 0, chỉ số VN30 thiếu 0.
- **Lịch sử trước 15/10 cho ADR10:** VN30F2610 tải từ SSI ngày 02/01/2027, đưa vào kho lưu trữ (16/09 → 15/10/2026, cách đã đăng ký). Nối sang VN30F2611 cần thêm
  nến VN30F2611 ngày 14/10; SSI không còn trả nến của mã này, nên lấy từ Entrade (VN30F2M, 241 nến). **Lệch so với đăng ký, chỉ ở một file này**, và
  file không ảnh hưởng tới tín hiệu: trước khi đo, cộng hẳn 50 điểm vào file thì cả 8.320 tín hiệu giữ nguyên (ADR lấy đỉnh − đáy trong phiên, basis
  chỉ dùng nến hôm nay). Phép thử này chỉ so tín hiệu, không tính lợi suất.
- **Đo một lần, đúng lệnh đã đăng ký** (kỳ 30, chiều −1, ngưỡng 0,10, `--n-trials 12 --legacy-rules`): bỏ ngày đáo hạn; 52 ngày, 8.320 quan sát. Tương quan
  trung bình +0,0049 (ngược chiều đăng ký), độ lệch chuẩn theo ngày 0,2025, t = −0,18; p 0,574 × 12 = 1,000; walk-forward 50 %; ρ₁ = −0,099. Vượt ngưỡng:
  49 ngày, 14,6 nến/ngày; lợi thế thô −0,13 − chi phí 0,87 = −1,00 điểm mỗi lượt. ⇒ **KHÔNG CÓ TÍN HIỆU, dừng.**
- **Đọc thế nào:** như đã ghi lúc đăng ký, phép đo chỉ bắt được lợi thế rất lớn (thô từ ~1,3 tới ~5,2 điểm mỗi lượt). Kết quả nói "không thấy lợi thế lớn", không chứng
  minh là không có gì. Nhưng số đo được nằm sát 0 và ngược chiều, nên không có lý do theo tiếp.
- Theo luật: không mở OOS 04/01 → 31/03/2027, không sửa tham số, không dựng chiến lược. `n_trials` giữ 15 (#12 đã có dòng từ 27/11/2026).
- Các phiên 15/10/2026 → 31/03/2027 vẫn để dành như luật 23/12/2026; muốn dùng vào việc khác thì người dùng quyết.

## Kiểm toán chi phí khớp lệnh từ dữ liệu recorder (28/11/2026 — luật dùng kết quả CHỐT TRƯỚC khi có số thật)

KHÔNG phải một lần thử (không thêm dòng bảng, `n_trials` giữ 12): đo chi phí, không đo lợi thế của chiến lược nào.

- **Vì sao:** chi phí mỗi lượt của backtest = phí + thuế 0,467 điểm (cố định) + khớp lệnh 0,4 điểm (mỗi chiều trượt 1 bước
  + nửa spread giả làm tròn 1 bước). Phần 0,4 điểm chưa từng được đo; 12 lần thử đều chết vì chi phí.
- **Công cụ:** `backtest/cost_audit.py` (`python -m backtest.cost_audit --from … --to …`), test viết trước
  (`tests/test_cost_audit.py`). Dữ liệu: tick + giá tốt nhất recorder ghi (`data/raw/`, feed DNSE), HĐ giao dịch, phiên
  liên tục. Mỗi đầu phút trong cửa sổ vào lệnh (09:15 → trước 14:15), CẢ HAI chiều, 1 HĐ, độ trễ `paper.latency_ms`:
  lệnh thị trường; lệnh giới hạn ở giá tốt nhất cùng phía xếp sau toàn bộ hàng chờ (không tính huỷ phía trước), chờ 10 /
  30 / 60 s rồi đuổi. Thiếu hụt so với mid lúc ra quyết định; sai số chuẩn theo ngày. Kèm spread theo thời gian, độ sâu,
  nửa spread hiệu dụng của giao dịch thật.
- **Luật dùng kết quả (chốt trước khi chạy trên dữ liệu thật):**
  1. Kết quả CHỈ dùng để đặt giả định chi phí cho các lần thử SAU; 12 lần thử đã kết luận giữ nguyên kết luận, kể cả khi
     chi phí đo được thấp hơn giả định (không chạy lại để "cứu"). Muốn kiểm lại một ý tưởng cũ với chi phí mới = đăng ký
     như cấu hình MỚI, cửa sổ OOS mới, tăng `n_trials`.
  2. Đổi `backtest.slippage_ticks` / `backtest.synthetic_spread_ticks` chỉ khi đo trên ≥ 10 phiên và cận trên (trung bình
     + 2 sai số chuẩn) của chi phí lệnh thị trường mỗi chiều vẫn thấp hơn giả định hiện tại — và chỉ hạ tới mức làm tròn
     LÊN theo bước giá của cận trên đó. Chi phí đo được CAO hơn giả định ⇒ nâng giả định ngay (bảo thủ).
  3. Lệnh giới hạn chỉ được đưa vào giả định của một chiến lược khi chiến lược đó dùng lệnh giới hạn thật trong paper, và
     dùng con số của chính kiểu tín hiệu đó (quyết định đầu phút không gắn tín hiệu là cận dưới cho tín hiệu theo đà).
  4. Mọi thay đổi settings từ kết quả này ghi tại đây kèm con số, trước khi dùng.
- **Thử đường ống (cloud, dữ liệu recorder GIẢ 2 phiên × 510 nghìn dòng, bước ngẫu nhiên, spread 1 bước 85% thời gian):**
  chạy ~1 giây; lệnh thị trường 0,058 điểm/chiều (= nửa spread trung bình, đúng như phải thế); lệnh giới hạn chờ 10/30/60 s
  khớp 83/91/94% nhưng thiếu hụt 0,10–0,13 — trên bước ngẫu nhiên, lệnh giới hạn khớp đúng lúc giá đi ngược và bị lỡ đúng
  lúc giá đi xuôi, nên rẻ hơn lệnh thị trường là KHÔNG tự nhiên; số thật sẽ cho biết thị trường có khác bước ngẫu nhiên không.

### Kết quả kiểm toán chi phí — 12 phiên 11/11 → 27/11/2026 (30/11/2026, laptop, commit d322ec8)

- **Dữ liệu:** recorder feed DNSE, 12 phiên (10/11 không có thư mục trong khoảng chạy; 11/11 bắt đầu muộn ⇒ 358 thay vì 416
  quyết định; 19/11 là ngày đáo hạn F2611, F2612 chỉ 218.738 tick). 4.934 quyết định (đầu phút × 2 chiều), 47,1 giờ phiên
  liên tục, 1.133.187 lần khớp.
- **Spread theo thời gian:** 1 bước 43,6% · 2 bước 31,3% · ≥ 3 bước 25,1%; nửa spread trung bình 0,096 điểm; gần như đều
  theo khung giờ (0,095–0,100). Độ sâu nhỏ hơn của hai phía ở giá tốt nhất: trung vị 3 HĐ. Spread RỘNG hơn giả định ngầm
  "thường 1 bước" của spread giả trong backtest, nhưng backtest bù bằng trượt 1 bước.
- **Giao dịch thật:** nửa spread hiệu dụng 0,139 (theo KL 0,147) > nửa spread niêm yết 0,096 — khớp dồn vào lúc spread
  rộng, và báo giá gắn trên tick khớp là báo giá TRƯỚC khớp (có thể đã cũ); 47,9% khớp ở giá bán, 48,6% ở giá mua.
- **Thiếu hụt mỗi chiều so với mid lúc quyết định (± 2 sai số chuẩn theo ngày):** lệnh thị trường 0,095 ± 0,008 (cận
  trên 0,103); giới hạn chờ 10 s rồi đuổi 0,069 ± 0,009 (khớp 68,9%); 30 s 0,061 ± 0,010 (81,0%); 60 s 0,059 ± 0,015
  (86,3%). Mỗi lượt (gồm phí + thuế 0,467): thị trường 0,66; giới hạn 0,58–0,60; giả định backtest 0,87.
- **Áp luật đã chốt (mục trên, luật 2):** ≥ 10 phiên ✅; cận trên lệnh thị trường 0,103 < giả định 0,20 ✅ ⇒ được hạ, nhưng
  chỉ tới mức làm tròn LÊN theo bước giá của cận trên: 0,103 → 0,2 điểm. ⇒ **GIỮ NGUYÊN** `backtest.slippage_ticks: 1`,
  `backtest.synthetic_spread_ticks: 1` (engine chỉ biểu diễn được bội số bước giá; 0,103 nhỉnh hơn 0,1). Luật 1: 12 lần
  thử cũ giữ kết luận.
- **Ghi nhận trung thực:** bỏ ngày đáo hạn 19/11 (bot không giao dịch ngày đáo hạn, `trade_on_expiry_day: false`) có thể
  kéo cận trên xuống dưới 0,1 — nhưng đó là quyết định SAU khi xem số ⇒ không áp dụng cho lần này. Đề xuất (chưa làm):
  công cụ bỏ ngày đáo hạn cho khớp với luật rủi ro, áp từ lần kiểm toán SAU trên dữ liệu MỚI (≥ 10 phiên sau 27/11).
- **Ý nghĩa:** chi phí khớp lệnh thật ~0,19 điểm/lượt (lệnh thị trường) — khoảng một nửa giả định 0,4; phí + thuế 0,467 là
  phần không giảm được và chiếm ~70% chi phí thật. Lệnh giới hạn chỉ tiết kiệm thêm ~0,07 điểm/lượt (cận dưới, chưa gắn tín
  hiệu). Một chiến lược 1 HĐ cần lợi thế thô (trước mọi chi phí) ≳ 0,6–0,7 điểm/lượt. Đối chiếu (không đổi kết luận cũ):
  lợi thế thô lớn nhất từng đo được là ~0,6 điểm/lượt của ORB (+0,2 sau giả định khớp 0,4) — vẫn dưới chi phí thật; #11 0,27; #10 0,10.

### Kiểm toán chi phí lần 2 — luật dùng kết quả (24/12/2026, viết TRƯỚC khi chạy trên bất kỳ phiên nào sau 27/11)

Không phải một lần thử (`n_trials` giữ 15): không có tín hiệu, không tính lãi lỗ. Mục đích duy nhất là điền hai ô `exam.fill_cost` và `exam.stop_fill` trước ý thi đầu
tiên. Bốn luật ngày 28/11 giữ nguyên. Lệnh: `python -m backtest.cost_audit`, không thêm cờ nào ngoài `--raw`. Bản dưới đây đã siết so với bản đầu cùng ngày (commit
`a0bc168`); các chỗ siết và lý do ghi ở cuối mục.

- **Dữ liệu:** recorder feed DNSE, hợp đồng bot giao dịch, mọi phiên từ 28/11/2026 tới phiên gần nhất đã xong (phiên hôm nay chỉ tính sau 15:00). Bỏ: ngày đáo hạn (đề xuất
  30/11; bot không giao dịch ngày đó), phiên không có tick, phiên có chưa tới một nửa số thời điểm quyết định theo lịch (recorder chạy thiếu), phiên mà báo giá và lần khớp
  đóng dấu giờ lệch nhau quá 0,1 giây. Phiên nào bị bỏ cũng in ra kèm lý do. Còn dưới 10 phiên ⇒ không kết luận, hai ô để trống.
- **`exam.fill_cost`:** cận trên của lệnh thị trường mỗi chiều = trung bình + 2 sai số chuẩn theo ngày, trễ `paper.latency_ms` (0,3 giây). Cận trên ≤ 0,1 điểm ⇒ `measured`;
  tới 0,2 ⇒ `assumed`; cao hơn 0,2 ⇒ không kết luận, phải nâng giả định chi phí của backtest trước (luật 2 ngày 28/11).
- **`exam.stop_fill`:** mô hình nến cho stop khớp ở giá stop, trừ 0,1 điểm trượt, trừ thêm d × quãng từ giá stop tới cực trị của nến 1 phút đó. Đo d như sau.
  - Cứ 5 phút một lần trong cửa sổ được vào lệnh, CẢ HAI chiều, stop cách giá khớp gần nhất 2,5 và 7,5 điểm (khoảng 0,1 và 0,3 biên độ ngày hiện nay), theo dõi 60 phút và
    không quá giờ đóng hết vị thế. Giờ và khoảng cách cố định nên không có tín hiệu nào.
  - Stop kích hoạt ở lần khớp đầu tiên chạm giá stop; khớp ở giá mua (bán) tốt nhất **0,8 giây** sau đó: 0,3 giây gửi lệnh cộng 0,5 giây chờ, vì stop DNSE do bot giữ và
    vòng lặp của bot xét nó mỗi giây một lần. Lần khớp đó mở đầu nến phút của nó thì bỏ (mô hình nến cho khớp quanh giá mở, không dùng d). Báo giá cũ quá 30 giây cũng bỏ.
    Thời gian tin đi từ sàn tới máy của bot chưa đo được nên không tính.
  - d = tổng (giá stop − 0,1 − giá khớp) chia tổng (giá stop − cực trị nến), lấy dấu theo chiều vị thế, **riêng cho từng khoảng cách**. Sai số chuẩn: bỏ lần lượt từng ngày
    (jackknife). Mỗi khoảng cách phải có ít nhất 10 phiên có stop bị chạm, không thì không kết luận.
  - Ô điền = số lớn hơn trong hai số (d + 2 sai số chuẩn), làm tròn LÊN bội của 0,05, kẹp trong khoảng 0 tới 1.
- **Chạy một lần:** lần chạy đầu tiên có kết luận là lần dùng. Không chờ thêm phiên rồi chạy lại để được con số đẹp hơn. Lệnh tự giữ luật này: nó ghi kết luận đầu tiên ra
  `kiem_toan_chi_phi_lan_2.txt` cạnh thư mục tick, chạy lại thì chỉ in file đó. Đổi khoảng ngày, nguồn, độ trễ hay số giây chờ thì lệnh coi là chạy thử, không cho hai ô.
- **Vì sao kích hoạt theo giá khớp, không theo giá mua/bán tốt nhất:** một bộ mô phỏng khác (sổ lệnh giả có spread 1/2/3 bước như kiểm toán lần 1, 4–5 lần khớp mỗi giây,
  2.400 phiên mỗi kiểu thị trường: đều, dồn cục, nhảy giá, giá chạy 6 giây; trễ 0,3 giây) cho sự thật (chênh giữa giá thoát của bot và của mô hình nến) là −0,21 / −0,20 /
  −0,01 / −0,14. Kích hoạt theo giá khớp ra −0,19 / −0,17 / +0,02 / −0,11, hơi cao hơn sự thật, phía an toàn. Kích hoạt theo giá mua/bán ra thấp hơn sự thật 0,04–0,07.
- **Độ chính xác của luật cuối:** chín kiểu thị trường giả, 86–130 phiên mỗi kiểu, sự thật tính theo đúng bot live (trễ 0,3 giây cộng 0–1 giây chờ vòng lặp), stop cách 2,5 /
  5 / 7,5 / 10 / 15 điểm. Lấy ngẫu nhiên từng nhóm 16 phiên, ô điền cao hơn hoặc bằng sự thật ở 96–100 % số nhóm; nhóm 10 phiên thì 92–100 %. Ba kiểu thị trường êm ra ô
  0; hai kiểu giá chạy nhanh nhất ra trung bình 0,25 và 0,47 trong khi sự thật cao nhất là 0,16 và 0,26. Vậy luật nghiêng về phía làm ý khó đạt hơn, không dễ hơn.
- **Siết so với bản đầu** (cùng ngày 24/12, vẫn trước khi chạy trên phiên nào; hai người soát độc lập tìm ra):
  1. Giá mua/bán chỉ lấy ở tin báo giá. Bản đầu dùng cả báo giá mà tick khớp mang theo, vốn là bản bot nhận gần nhất trước đó; khi kênh báo giá tới muộn, giá cũ đè lên giá
     mới, và d ra −0,04 trong khi sự thật là +0,12. Sửa ở `DayBook`, nên **P1 cũng theo**: P1 khai "mô phỏng khớp y hệt `cost_audit`" và chưa chạy trên phiên mới nào.
  2. Stop trễ 0,8 giây thay vì 0,3, vì bản đầu quên phần chờ vòng lặp của bot.
  3. Hai khoảng cách đo riêng rồi lấy số lớn hơn. Bản đầu gộp chung, stop gần che mất stop xa: ở hai kiểu giá chạy nhanh, stop cách 5–15 điểm chỉ đủ ở 2–25 % số nhóm.
  4. Bỏ phiên mà hai kênh lệch giờ. Đo bằng độ dời làm nhiều lần khớp nhất nằm đúng ở giá mua hay giá bán có ngay trước nó; trên sổ giả ra đúng tới 0,05 giây.
  5. Phiên chưa xong không tính; cận trên quá 0,2 không ra `assumed`; phiên nào bị bỏ cũng nói ra; lệnh tự giữ luật chạy một lần.

### Kết quả kiểm toán chi phí lần 2 — 19 phiên 30/11 → 25/12/2026 (chạy 25/12/2026 lúc 15:51, laptop, commit 0a5bb23)

Lần chạy đầu tiên ra kết luận, nên là lần dùng. Không phải một lần thử, `n_trials` giữ 15. Bản in nguyên văn: `research/kiem_toan_chi_phi_lan_2.txt`.

- **Dữ liệu:** 19/20 phiên theo lịch, bỏ 17/12 (ngày đáo hạn). 7.744 quyết định, 76,0 giờ phiên liên tục, 2.201.343 lần khớp.
- **Lệnh thị trường mỗi chiều:** 0,084 ± 0,002 (2 sai số chuẩn theo ngày), cận trên 0,0860, không quá 0,1 ⇒ **`exam.fill_cost: measured`**: spread giả 0 + trượt 1 bước, ý phải có ≥ 0,56
  lệnh/phiên. Tính cả phí và thuế là 0,63 điểm mỗi lượt; phòng thi tính 0,667.
- **Stop:** cách 2,5 điểm chạm 970 lần, d = −0,033 ± 0,023, cận trên −0,010; cách 7,5 điểm chạm 385 lần, d = −0,012 ± 0,052, cận trên 0,040. Lấy số lớn hơn, làm tròn lên bội của 0,05
  ⇒ **`exam.stop_fill: 0.05`**.
- **Tính lại độc lập** từ bảng từng ngày trong bản in: 0,0860 / −0,010 / 0,040, khớp. Chưa ai tính lại từ tick: tick chỉ có trên laptop.
- **Lệnh giới hạn** (chờ 10/30/60 giây rồi đuổi): 0,074 / 0,065 / 0,062, khớp 71/82/87 %. Luật 3 ngày 28/11 giữ nguyên: chưa được đưa vào giả định.
- **Đo được tới đâu:** 1 hợp đồng, quyết định ở đầu phút, không gắn tín hiệu. Lần khớp thật của cả thị trường có nửa spread hiệu dụng 0,126, cao hơn 0,1, vì khớp dồn vào lúc spread rộng. Ý
  nào hay vào đúng lúc đó thì chi phí thật có thể cao hơn mức của phòng thi; bước chạy giấy phải để ý chỗ này.
- **Không đổi** `backtest.slippage_ticks` và `backtest.synthetic_spread_ticks` (vẫn 0,2 điểm mỗi chiều). Luật 2 ngày 28/11 cho phép hạ xuống 0,1, nhưng lần 2 chỉ có mục đích điền hai ô
  `exam.*`, và #12 đăng ký khi chi phí là 0,2. Giữ mức cao là phía an toàn. Các lần thử cũ giữ kết luận (luật 1).
- Từ đây hai ô `exam.*` đứng yên cho mọi ý. Chưa ý nào được đo ở sân tập hay đăng ký trước lúc điền.

### Chuẩn bị công cụ cho #12 (30/11/2026 — TRƯỚC khi chạy #12 trên bất kỳ dữ liệu thật nào)

Không đổi gì trong bản đăng ký #12 (công thức, kỳ 30, chiều −1, ngưỡng 0,10, cửa sổ IS/OOS, `n_trials` 12).

- **Công cụ:** `strategy/signals.py:basis_deviation` (đúng định nghĩa d và B của #8/#12; test viết trước);
  `backtest.signal_study` nhận chuỗi tham chiếu: tín hiệu khai báo `ref_series` nhận thêm nến chỉ số CÙNG ngày, giờ mở ≤
  phút hiện tại (`--ref-bars`), và CLI in số ngày thiếu nến chỉ số (luật "thiếu > 10% số ngày của một cửa sổ ⇒ KHÔNG
  ĐO ĐƯỢC"). `backtest/signal_calibration.py` (`python -m backtest.signal_calibration`): chạy CHÍNH hàm tín hiệu qua CHÍNH
  thống kê của `signal_study` trên dữ liệu ngẫu nhiên (HĐ bước ngẫu nhiên; chỉ số = HĐ − basis AR(1) độc lập ⇒ không có
  gì để dự báo) — thực hiện luật bổ sung ghi ở mục "Sửa phương pháp đo tín hiệu".
- **Hiệu chuẩn #12** (kỳ 30, chiều −1, ngưỡng 0,10, `n_trials` 12, 54 ngày; HĐ 1,34 điểm/phút):
  - basis AR(1) độ lệch chuẩn 2 điểm, hệ số 0,97/phút — 1.000 bộ: t trung bình −0,03 (độ lệch chuẩn 1,03); báo động giả p <
    0,10: 8,3% ± 1,7 (danh nghĩa 10%); sau × 12: **0,80% ± 0,56 (danh nghĩa 0,83%)**; lợi thế thô trung bình −0,005, độ
    lệch chuẩn giữa các bộ 1,61 điểm ⇒ lợi thế thô nhỏ nhất bắt được ≈ 5,2 điểm/lượt; "ĐỦ LỚN" giả 2/1.000 (chi phí 0).
  - độ nhạy basis 3 điểm, hệ số 0,90 — 400 bộ: t 0,08 (1,02); 9,5% ± 2,9; sau × 12: 0,50% ± 0,71; độ lệch chuẩn lợi thế thô
    0,41 ⇒ ≈ 1,3 điểm/lượt.
  - ⇒ Lo ngại "kiểm định hơi rộng tay ở chiều nghịch" (mục sửa phương pháp: 2,0% trên 300 bộ) KHÔNG lặp lại khi hiệu chuẩn
    bằng chính hàm tín hiệu: tỉ lệ báo động giả đúng mức danh nghĩa. Lực của #12 phụ thuộc mạnh vào việc basis dao động
    nhanh hay chậm (số nến vượt ngưỡng): lợi thế thô nhỏ nhất bắt được từ ~1,3 tới ~5,2 điểm/lượt; số thật biết khi chạy IS.
- **Dữ liệu (chỉ xem cấu trúc, không xem giá):** nến 1 phút chỉ số VN30 của SSI có từ 09:15 (thị trường cơ sở khớp lệnh
  liên tục từ 09:15) tới 11:29 và 13:00 tới 14:45 — 228 nến/ngày, kho lưu trữ có 31 ngày 15/10 → 27/11/2026. ⇒ B(t) cần 30
  phút khớp ⇒ tín hiệu #12 sớm nhất ở nến 09:45; không đổi gì trong định nghĩa (hàm tự trả None trước đó).
- **Lệnh chạy IS (sau 31/12/2026):** nến HĐ phải gồm cả các phiên TRƯỚC 15/10/2026 để có ADR10 ngay từ 15/10 (chỉ làm lịch
  sử), chỉ lấy quan sát từ 15/10:
  `python -m backtest.signal_study --bars <nến SSI HĐ, gồm trước 15/10> --ref-bars <nến SSI VN30> --signal strategy.signals:basis_deviation --horizon 30 --expected-sign -1 --threshold 0.10 --from 2026-10-15 --until 2026-12-31 --n-trials 12 --title "#12 IS"`
  Kho lưu trữ (`claude/ssi-bar-archive`) chỉ có HĐ từ 15/10 ⇒ ghép với kho `data/ssi/ohlc1m` trên laptop/desktop, hoặc tải
  thêm 10 phiên HĐ trước 15/10 vào kho lưu trữ.

## 2026-12-01 — Kiểm toán khả thi thị trường khác (vàng, dầu, coin) — KHÔNG phải một lần thử

Xem `research/feasibility_other_markets.md`. Không có kênh hợp pháp + tự động được nào tại 01/12/2026 ⇒ giữ VN30F là
thị trường duy nhất. `n_trials` giữ nguyên (12). Nếu sau này mở thị trường mới: đăng ký trước tại đây và cộng vào
`n_trials` chung.

## Nghiên cứu BTC + vàng (chỉ nghiên cứu, không giao dịch) — chia dữ liệu và chi phí CHỐT TRƯỚC (01/12/2026, trước khi tải dữ liệu)

Người dùng quyết 01/12/2026: nghiên cứu BTC và vàng trên dữ liệu công khai; chưa có kênh giao dịch hợp pháp + tự động
(`research/feasibility_other_markets.md`) ⇒ mọi kết quả chỉ để biết, không dẫn tới giao dịch cho tới khi điều kiện mở
lại ở mục 5 tài liệu đó xảy ra. Lõi VN30F không đổi.

**Nguồn**: BTCUSDT nến 1 phút Binance spot (data.binance.vision, có checksum); XAUUSD tick bid/ask Dukascopy (nguồn CFD/ECN,
KHÔNG phải sổ lệnh CME — spread khác MGC). Mốc thời gian UTC.

**Chia cửa sổ (chốt trước khi tải):**

| | IS | OOS-A | OOS-B (đóng tới khi IS + OOS-A đạt) |
|---|---|---|---|
| BTCUSDT | 2018-01-01 → 2021-12-31 | 2022-01-01 → 2023-12-31 | 2024-01-01 → 2026-11-30 |
| XAUUSD | 2016-01-01 → 2020-12-31 | 2021-01-01 → 2023-12-31 | 2024-01-01 → 2026-11-30 |

Lưu ý trung thực: người làm nghiên cứu (kể cả Claude) đã biết diễn biến giá lớn của các năm này ⇒ OOS ở đây yếu hơn OOS
thật; chỉ dữ liệu sau 01/12/2026 mới là OOS sạch.

**Chi phí quyết định (bảo thủ = kênh hợp pháp giả định):**
- BTC: chỉ mua (tín hiệu bán ⇒ bỏ qua / đóng vị thế), phí 0,10 %/lượt ❓ (sàn VN chưa công bố; lấy mức Binance spot cơ
  bản), thuế 0,1 % mỗi lần bán, trượt 0,01 %/lượt ⇒ khứ hồi ≈ 0,32 %. Kịch bản tham khảo (không quyết định): perp taker
  0,05 %/lượt hai chiều.
- Vàng (mỗi 10 oz ~ một MGC): phí 350.000đ/lượt ❓ (≈ $13,5 ở 25.860 VND/USD ⇒ $1,35/oz/lượt), cộng nửa spread ĐO TỪ
  dữ liệu bid/ask mỗi lượt, trượt $0,10/oz/lượt; được bán khống.

**Thứ tự (mỗi bước một module, test trước):** (1) nhập dữ liệu → (2) đặc tả công cụ + lịch phiên (BTC 24/7; vàng theo giờ
CME, ranh giới ngày 22:00 UTC) → (3) kiểm toán chi phí/spread/biên độ trên dữ liệu thật → (4) đăng ký trước tín hiệu và
đo bằng `signal_study`. `n_trials` vẫn 12; mỗi tín hiệu × thị trường đăng ký sau này cộng 1.

### Kiểm toán chi phí + biên độ BTC/vàng (module 3) — luật CHỐT TRƯỚC khi chạy (01/12/2026)

- Chỉ chạy trên cửa sổ **IS** (BTC 2018–2021, vàng 2016–2020); OOS-A/OOS-B không được đọc ở bước này.
- Chỉ MÔ TẢ: biên độ ngày (bps) theo năm, chi phí khứ hồi (bps, theo chi phí đã chốt ở mục trên; vàng dùng spread đo
  được), tỷ lệ chi phí / biên độ ngày (so với VN30F 2,3–3,0 %), độ lớn biến động theo kỳ 15/30/60/240 phút (RMS bps) và
  tỷ lệ chi phí / RMS, hồ sơ theo giờ phiên (biến động, khối lượng hoặc số tick, spread).
- Không chọn tín hiệu hay tham số nào từ bảng này. Kỳ nắm giữ cho tín hiệu ở module 4 sẽ được đăng ký trước kèm lý do;
  được phép viện dẫn bảng "chi phí / RMS" (không dùng lợi suất có điều kiện theo tín hiệu nào). `n_trials` không đổi.

**Kết quả kiểm toán BTC IS (laptop, 01/12/2026)** — 1.461 ngày, 1 ngày ngắn bị loại (08/02/2018):
- Chi phí / biên độ ngày: 4,6–6,5 % (ADR) và 5,5–8,0 % (ngày trung vị) — gấp 2–3 lần VN30F (2,3–3,0 %).
- RMS lợi suất 15/30/60/240 phút: 44,9 / 62,6 / 87,1 / 165,7 bps ⇒ chi phí / RMS 0,71 / 0,51 / 0,37 / 0,19 (VN30F ước
  ~0,12 ở 30 phút, ~0,08 ở 60 phút với độ lệch 1,34 điểm/phút). RMS ≈ 1,75 × |TB| ⇒ đuôi dày.
- Tương quan hoà vốn của chiến lược theo dấu tín hiệu ≈ (chi phí / RMS) / 0,8 ⇒ ~0,64 ở 30 phút, ~0,46 ở 60 phút,
  ~0,24 ở 240 phút — phi thực tế cho tín hiệu intraday.
- Theo giờ: biến động + khối lượng cao nhất 12–16 UTC (phiên Mỹ), thấp nhất 3–7 UTC.
- Quyết định (01/12/2026): KHÔNG đăng ký tín hiệu intraday BTC nào; đợi kiểm toán vàng. Nếu thử BTC sau này: chỉ kỳ ≥ 4 giờ,
  đăng ký trước, cộng `n_trials`. Kịch bản perp nước ngoài (~10–12 bps) chỉ để tham khảo — kênh đã loại vì pháp lý.

## 2026-12-03 — Quét arXiv tuần 26/11–02/12 + chẩn đoán MÔ TẢ cho regime shadow (không đổi luật kết luận)

Quét q-fin.TR + q-fin.ST tuần 26/11–02/12/2026 (31 mục, đọc tóm tắt 12 bài). Không có tín hiệu nào đáng đăng ký trước
cho VN30F: các bài thực nghiệm đáng tin đều là kết quả RỖNG làm cẩn thận (2612.02302 phân tích kỹ thuật phổ biến dưới
đăng ký trước — không luật nào đứng vững; 2612.02319 dòng quyền chọn ETF crypto; 2611.40394 cảm xúc tin tức không cải
thiện dự báo ngày sau). `n_trials` giữ nguyên (12).

Áp dụng được: arXiv 2611.38503 — ba LLM "độc lập" (Claude, Gemini, DeepSeek) có sai số tương quan ρ = 0,96 ⇒ ~1,03
người bỏ phiếu hiệu dụng, và thiên lệch chung một phía. Regime shadow của ta so `debate` (nhiều agent CÙNG một mô hình)
với `single` ⇒ rủi ro y hệt. Thêm vào `scripts/score_regime_calls.py` phần CHẨN ĐOÁN CHỈ MÔ TẢ: ρ sai số single–debate,
người dự báo hiệu dụng 2/(1+ρ), khoảng cách debate–single, khoảng cách debate–climatology, thiên lệch TB từng lớp.
Thêm ngày 03/12/2026, TRƯỚC khi có cửa sổ kết luận 60 phiên; luật kết luận đăng ký 16/11/2026 KHÔNG đổi (vẫn: Brier
debate < cả climatology lẫn markov và p sign-flip < ngưỡng). Chẩn đoán không được dùng để cứu một kết luận âm.

## 2026-12-03 — P3: dự báo biên độ ngày (HAR / EWMA so với ADR10) — luật CHỐT TRƯỚC khi chạy trên dữ liệu thật

Bài toán DỰ BÁO thuần (không phải tín hiệu giao dịch ⇒ `n_trials` không đổi, 12). Câu hỏi: có dự báo nào đoán biên độ
(đỉnh − đáy, phiên 09:00–14:45, HĐ bot giao dịch ngày đó) của ngày mai tốt hơn ADR10 (TB 10 phiên trước — thước đo đang
dùng trong mọi chiến lược) không. Gợi ý từ arXiv 2611.38494 (tuyến tính thắng XGBoost) và quét tài liệu 03/12/2026.

- Ứng viên (cố định, không dò tham số): ADR10; EWMA span 10 (α = 2/11); HAR mức: R(t+1) = b0 + b1·R(t) + b5·TB5(t) +
  b22·TB22(t), OLS cửa sổ MỞ RỘNG ước lượng lại mỗi ngày chỉ trên các cặp đã biết, cần ≥ 60 cặp.
- Mất mát chính: QLIKE = y/f − ln(y/f) − 1 (phụ: sai số bình phương). Ngày đánh giá: mọi ngày cả ba dự báo cùng có.
- Kết luận: **HAR TỐT HƠN ADR10** ⇔ n ≥ 100 ngày VÀ QLIKE TB của HAR < ADR10 VÀ Diebold–Mariano một phía (HAC, độ trễ 5)
  p < 0,05. n < 100 ⇒ CHƯA ĐỦ; còn lại ⇒ GIỮ ADR10. EWMA và các bảng khác chỉ mô tả.
- Mô tả thêm (không kết luận): biên độ thực tế + chi phí/biên độ theo tercile dự báo HAR; xác suất lớp biên độ
  low/normal/high (ngưỡng 0,8 / 1,2 × ADR10) suy từ HAR + phân phối phần dư quá khứ, Brier so với tần suất nền.
- Dữ liệu: nến 1 phút SSI (`data/ssi/ohlc1m`, từ 07/2025) và/hoặc DNSE (`data/history/ohlc1m`). Dùng kết quả: nếu
  HAR TỐT HƠN thì CHỈ các chiến lược ĐĂNG KÝ SAU này được chọn HAR thay ADR10 (quyết trước khi chạy); không áp ngược
  vào #1–#11 đã thất bại.

## 2026-12-03 — P1: chọn lệnh thị trường / lệnh giới hạn theo mất cân bằng hàng chờ — luật CHỐT TRƯỚC khi chạy

Phép đo CHI PHÍ (mở rộng kiểm toán 28/11), không phải tín hiệu ⇒ `n_trials` giữ 12; áp các luật dùng kết quả của kiểm
toán chi phí (đặc biệt luật 3: chỉ vào giả định của chiến lược nào DÙNG lệnh giới hạn thật trong paper). Gợi ý: arXiv
1512.03492 (mất cân bằng hàng chờ dự báo hướng đổi mid kế tiếp), cảnh báo 2502.18625 (lệnh giới hạn khớp dễ = khớp tệ).

- Mất cân bằng lúc ra quyết định t: I = (KL chờ mua − KL chờ bán) / tổng, ở giá tốt nhất; theo chiều lệnh s·I (mua: I,
  bán: −I). s·I cao = hàng chờ phía mình dày ⇒ giá dễ chạy khỏi mình ⇒ lệnh giới hạn dễ lỡ và phải đuổi.
- **Chính sách (cố định, không dò):** s·I ≥ 1/3 (hàng chờ phía mình ≥ 2 lần phía kia) ⇒ lệnh thị trường; còn lại ⇒ lệnh
  giới hạn ở giá tốt nhất cùng phía, chờ 30 s rồi đuổi. Mô phỏng khớp y hệt `cost_audit` (xếp sau toàn bộ hàng chờ, độ trễ
  `paper.latency_ms`). Ngưỡng 1/3 chọn theo lý do (gấp đôi), không nhìn dữ liệu; 30 s là mức GIỮA của kiểm toán 28/11 (đã
  thấy số tổng của nó, không thấy số theo mất cân bằng) — ghi nhận trung thực.
- **So với:** luôn lệnh giới hạn 30 s (rẻ hơn lệnh thị trường trong kiểm toán 28/11). Luôn lệnh thị trường chỉ mô tả.
- **Dữ liệu:** recorder feed DNSE, CHỈ phiên từ 28/11/2026 (sau kiểm toán), bỏ ngày đáo hạn (bot không giao dịch ngày đó),
  cùng thời điểm quyết định như kiểm toán (đầu phút 09:15 → trước 14:15, cả hai chiều).
- **Kết luận:** CHÍNH SÁCH RẺ HƠN ⇔ ≥ 20 phiên VÀ TB theo ngày của (giới hạn 30 s − chính sách) > 0 VÀ p một phía
  (sign-flip trên chênh lệch theo NGÀY) < 0,05. < 20 phiên ⇒ CHƯA ĐỦ; còn lại ⇒ GIỮ LỆNH GIỚI HẠN 30 s. Có phiên trước
  28/11 trong khoảng chạy ⇒ không kết luận.
- Mô tả kèm (không kết luận): theo 5 nhóm s·I — số quyết định, thiếu hụt lệnh thị trường / lệnh giới hạn, tỉ lệ khớp,
  mid đi theo chiều lệnh sau 10 s và 30 s (bước giá). Con số vẫn là CẬN DƯỚI cho tín hiệu theo đà (quyết định đầu phút
  không gắn tín hiệu).

### Kết quả P1 — 20 phiên 30/11 → 28/12/2026: GIỮ LỆNH GIỚI HẠN 30 s

Người dùng chạy trên laptop chiều 28/12/2026, đúng lệnh mặc định `python -m backtest.queue_policy`. Lần chạy đầu tiên, 20 phiên (bỏ 17/12 đáo hạn), 8.198 quyết định (bỏ 202: thiếu
KL chờ hoặc báo giá cũ). Phép đo chi phí ⇒ `n_trials` giữ nguyên.

| Cách vào lệnh | Thiếu hụt mỗi chiều (điểm) | Mỗi lượt, gồm phí |
|---|---|---|
| Luôn thị trường (chỉ mô tả) | 0,084 | 0,63 |
| Luôn giới hạn 30 s rồi đuổi | 0,065 | 0,60 |
| Chính sách s·I ≥ 1/3 ⇒ thị trường (35,9 % số lần) | 0,068 | 0,60 |

- Giới hạn − chính sách: −0,002 ± 0,006 điểm mỗi chiều, p một phía 0,699. Tính lại từ bảng từng ngày (số làm tròn 0,001): −0,0016, sai số chuẩn 0,0031, p 0,70, chính sách rẻ hơn ở 8/20 phiên.
- **Kết luận theo luật 03/12: chính sách không rẻ hơn có ý nghĩa ⇒ giữ lệnh giới hạn 30 s** cho chiến lược nào thật sự dùng lệnh giới hạn (hiện chưa có). Không thử ngưỡng khác trên cùng dữ liệu này.

| s·I | n | Thị trường | Giới hạn | Khớp | Mid sau 10 s (bước giá) | Mid sau 30 s |
|---|---|---|---|---|---|---|
| [−1,0; −0,6) | 1.562 | 0,058 | 0,025 | 85 % | −0,39 | −0,24 |
| [−0,6; −0,2) | 1.712 | 0,074 | 0,049 | 84 % | −0,11 | −0,15 |
| [−0,2; 0,2) | 1.543 | 0,087 | 0,062 | 81 % | −0,01 | −0,03 |
| [0,2; 0,6) | 1.671 | 0,094 | 0,090 | 80 % | 0,14 | 0,15 |
| [0,6; 1,0) | 1.710 | 0,104 | 0,097 | 78 % | 0,34 | 0,24 |

- Chỉ mô tả: hàng chờ có báo trước hướng giá, nhưng lớn nhất khoảng 0,4 bước giá (0,04 điểm) sau 10 s, còn chi phí một lượt là khoảng 0,6 điểm. Ngay ở nhóm lệch nhất, lệnh giới hạn cũng không đắt hơn lệnh thị trường.

## 2026-12-03 — P2: đảo chiều sau phút biến động cực mạnh — phần A (định nghĩa + tiêu chí đủ lực), TRƯỚC hiệu chuẩn

Người dùng chọn làm P2 (03/12/2026, biết trước khả năng thành công thấp). Theo "luật bổ sung cho các phép đo SAU #12":
hiệu chuẩn trên bước ngẫu nhiên TRƯỚC; chỉ khi đủ lực mới đăng ký (thêm dòng bảng ⇒ `n_trials` = 13). Không đủ lực ⇒
không đăng ký, `n_trials` giữ 12, không đo trên dữ liệu thật. Gợi ý: arXiv 1003.0168 (đảo chiều sau biến động giá lớn
trong ngày, Thâm Quyến). Rủi ro biết trước: cùng họ với #5 đảo chiều về VWAP (đã trượt); "đảo chiều" dễ là nảy giá
giữa giá mua / giá bán — vào ở giá MỞ nến kế tiếp loại phần nảy ở ranh giới nến tín hiệu, nhưng giá mở đó vẫn có thể
lệch về phía chiều vừa chạy (≤ nửa spread ~0,1 điểm, thiên về có lợi cho tín hiệu) ⇒ ghi nhận, không sửa.

- **Tín hiệu `extreme_move`** (`strategy/signals.py`, hàm thuần): X(t) = (đóng nến t − đóng nến t−1) / ADR10, cả hai nến
  của HÔM NAY và liền phút (cách đúng 60 s ⇒ không vắt qua nghỉ trưa / phút thiếu); không có ⇒ None. ADR10 như #11
  (`adr_before`, 10 phiên trước, back-adjust; thiếu ⇒ None). S(t) = X(t) nếu |X(t)| ≥ 0,12, còn lại 0 — chỉ phút cực mạnh
  góp vào điểm ngày (giả thuyết nói về cực trị, không phải mọi phút).
- **Ngưỡng 0,12 ADR10** suy từ số đã ghi trước, không từ lợi suất có điều kiện: độ lệch nến 1 phút ~1,34 điểm, ADR ~33
  điểm (chi phí 0,87 / ADR ≈ 2,3–3,0 %) ⇒ 3 độ lệch chuẩn ≈ 4,0 điểm ≈ 0,12 ADR.
- **Kỳ h = 15 nến** (đảo chiều ngắn hạn; kỳ 5 nến không thể trả phí — độ lệch lợi suất 5 nến 3,2 điểm). **Chiều −1.**
  **Ngưỡng độ lớn |S| ≥ 0,12.** Luật chung, cửa sổ vào/ra, bỏ ngày đáo hạn, chi phí 0,87, kết luận: như #10–#12.
- **Dữ liệu:** nến 1 phút SSI (chỉ dùng giá). **IS** = 22/07/2025 → 31/12/2025 (như #11). **OOS** = OOS-A 01/01/2026 →
  24/03/2026 (#11 trượt IS nên chưa mở OOS-A). Trình tự 4 bước như #10–#12.
- **Tiêu chí ĐỦ LỰC (chốt TRƯỚC khi chạy hiệu chuẩn):** `backtest.signal_calibration` với chính hàm, kỳ 15, chiều −1,
  ngưỡng 0,12, `--n-trials 13`, `--days 103` (115 phiên IS − 2 thiếu − 10 phiên ADR), ≥ 500 bộ: (a) t trung bình trong
  ±0,15 và lợi thế thô trung bình trong ±0,2 điểm (không lệch); (b) báo động giả sau × 13 ≤ 1,5 %; (c) lợi thế thô nhỏ
  nhất bắt được ≤ 2,0 điểm/lượt. Trượt bất kỳ ⇒ không đăng ký. Lưu ý: bước ngẫu nhiên chuẩn có đuôi mỏng hơn thị trường
  thật ⇒ ít phút cực mạnh hơn ⇒ hiệu chuẩn bi quan về lực.

### P2 — phần B: kết quả hiệu chuẩn ⇒ KHÔNG ĐĂNG KÝ (03/12/2026, cloud, 1.000 bộ × 103 ngày, seed mặc định 2026)

- (a) t trung bình 0,02 (độ lệch chuẩn 0,99); lợi thế thô trung bình −0,007 điểm ✅ không lệch.
- (b) báo động giả p < 0,10: 9,8 % ± 1,9; sau × 13: 0,70 % ± 0,53 (danh nghĩa 0,77 %) ✅.
- (c) độ lệch chuẩn lợi thế thô giữa các bộ 0,616 điểm ⇒ lợi thế thô nhỏ nhất bắt được ≈ **2,01** điểm/lượt > 2,0 ❌.
- ⇒ Theo tiêu chí chốt ở phần A: **KHÔNG ĐĂNG KÝ P2**, `n_trials` giữ **12**, không chạy trên dữ liệu thật. Trượt sát nút;
  KHÔNG chạy lại với seed khác / mô phỏng đuôi dày / số ngày khác để "qua" — đó là đổi tiêu chí sau khi thấy số. Kể cả
  nếu qua, P2 chỉ bắt được lợi thế ≥ 2,3 lần chi phí 0,87. Muốn đo vẫn được, nhưng phải là quyết định riêng của người dùng
  (như tiền lệ #10–#12 đăng ký dù lực thấp), ghi tại đây TRƯỚC khi chạy, và tính `n_trials` = 13.
- `strategy/signals.py:extreme_move` giữ lại (có test) cho trường hợp đó; chưa đo trên dữ liệu thật nào.

### Kết quả P3 (03/12/2026, laptop `D:\Future-trading`, nến SSI `data\ssi\ohlc1m`) ⇒ GIỮ ADR10

- 319 phiên có biên độ; 237 ngày đánh giá (19/11/2025 → 11/11/2026; trước đó dùng làm lịch sử cho HAR ≥ 60 cặp).
- QLIKE TB: ADR10 0,0917 · EWMA10 0,0922 (p 0,61, mô tả) · HAR 0,0966 (p một phía 0,82). Sai số bình phương: 181,5 /
  180,6 / 191,6. ⇒ **GIỮ ADR10** theo luật chốt trước (HAR còn TỆ hơn, không chỉ "không tốt hơn có ý nghĩa").
- Hệ số HAR toàn mẫu (chỉ để hiểu): b0 11,79; R(t) 0,03; TB5 0,53; TB22 0,07 ⇒ biên độ có độ bền vừa phải (tổng ~0,63),
  nằm ở tuần gần nhất chứ không ở ngày hôm qua; trung bình 10 phiên đã nắm gần hết phần này.
- Mô tả (không kết luận): tercile dự báo HAR xếp đúng thứ tự biên độ thực (24,9 / 30,0 / 34,9 điểm) nhưng bị nén so với
  dự báo (nhóm cao dự báo 35,5–50,7, thực 34,9 ⇒ biên độ quay về trung bình mạnh hơn mô hình nghĩ); chi phí / biên độ
  3,48 % / 2,89 % / 2,48 %. Lớp biên độ low/normal/high: Brier HAR 0,6643 vs tần suất nền 0,6679 ⇒ gần như không có kỹ năng.
- Dùng kết quả: các chiến lược đăng ký sau tiếp tục dùng ADR10. Không có bộ lọc ngày nào được rút ra từ bảng tercile.

**Kết quả kiểm toán vàng IS (laptop, 03/12/2026)** — 1.290 ngày phiên (giờ NY + 7 h), 0 ngày ngắn; dữ liệu đủ (1.555 file ngày
UTC, thiếu phía 0, ask < bid 0):
- Chi phí khứ hồi trung vị 24,4 bps ⇒ chi phí / ADR 10,9–25,7 % theo năm (2020 thấp nhất vì biên độ lớn + giá cao).
- RMS lợi suất 15/30/60/240 phút: 9,0 / 12,7 / 18,1 / 38,0 bps ⇒ chi phí / RMS 2,70 / 1,92 / 1,35 / 0,64.
- Theo giờ: biến động + khối lượng cao nhất giờ phiên 15–18 (08:00–11:00 NY: mở COMEX, tin Mỹ 08:30), thấp nhất 6–7 và
  23; spread phẳng ~$0,27–0,28 trừ giờ 0 ($2,29, quanh lúc nghỉ 17:00–18:00 NY) và giờ 23.
- **Lỗi thiết kế (Claude) phát hiện khi đọc kết quả:** phí giả định là số TIỀN cố định ($1,35/oz/lượt, quy từ VND/HĐ) áp
  lên GIÁ của 2016–2020 ($1.050–2.070) ⇒ tính ra bps cao gấp ~2,5–4 lần so với cùng mức phí ở giá hiện nay. Kiểm số học:
  khứ hồi $2,70 + trượt $0,20 + spread ~$0,275 = $3,175/oz ⇒ 25,4 bps ở $1.250 (khớp 25,7 của 2016). Ở giá 2026 (~$4.600,
  suy từ biên độ ~$120 ≈ 2,6 % đã ghi trong research/feasibility_other_markets.md) ⇒ ~6,9 bps ⇒ chi phí / ADR ~2,7 % (như
  VN30F) và chi phí / RMS theo RMS của IS: 0,77 / 0,54 / 0,38 / 0,18. Biến động bps 2026 có thể cao hơn IS (ADR ~260 so với
  97–174 bps) ⇒ các tỉ lệ này còn có thể giảm tới ~một nửa. Không đổi công cụ; con số quy đổi chỉ là mô tả.
- Đối chiếu VN30F (chi phí / RMS ~0,12 ở 30 phút, ~0,08 ở 60 phút): kể cả quy về giá 2026 và giả định biến động gấp đôi,
  vàng vẫn đắt hơn VN30F ở cùng kỳ (~0,27 / ~0,19). Kênh hợp pháp từ VN vẫn ❌ (MXV không niêm yết vàng).
- **Quyết định (03/12/2026, người dùng đồng ý): DỪNG nhánh vàng.** Không đăng ký tín hiệu vàng nào, `n_trials` giữ 12;
  OOS-A/OOS-B của vàng không mở. Lý do: chi phí / RMS ở kỳ trong ngày đắt hơn VN30F kể cả khi quy về giá 2026; không có kênh
  hợp pháp từ VN; kỳ ≥ 4 giờ chỉ cho 1–2 lượt độc lập mỗi ngày ⇒ lực còn thấp hơn các phép đo VN30F đã trượt. Cùng với
  BTC (dừng 01/12) ⇒ nghiên cứu thị trường khác tạm đóng. Mở lại chỉ khi có kênh hợp pháp + API (điều kiện trong
  research/feasibility_other_markets.md), và phải đăng ký lại từ đầu với dữ liệu sau 01/12/2026.

## 2026-12-03 — Tổng quan tài liệu sâu (5 hướng, chỉ đọc — không phải lần thử, `n_trials` giữ 12)

Chi tiết: `research/literature_review_2026-12.md`. Không có giả thuyết nào đủ điều kiện đăng ký. Tài liệu dự đoán #12 khó
ra tín hiệu (chỉ số đuổi theo hợp đồng) và P1 khó thấy khác biệt; cả hai GIỮ NGUYÊN đăng ký.

**Đề xuất sửa phương pháp (đã duyệt — xem mục "Luật phương pháp 03/12/2026 — CÓ HIỆU LỰC"; chỉ áp từ lần đăng ký SAU, không áp ngược cho #12, P1):**
1. Kết luận dương ("CÓ TÍN HIỆU" / "CÓ EDGE") chỉ còn hiệu lực khi p thô × `n_trials` HIỆN TẠI < 0,1, kiểm lại ở mỗi bước
   chuyển (tín hiệu → chiến lược → paper → live) ⇒ quyết định cuối là Bonferroni trên mọi lần thử, FWER ≤ 0,1 (vá rò α
   ~16 % do mỗi phép chỉ chia cho `n_trials` lúc thử).
2. Một lần nhìn hiệu quả: bản đăng ký ghi trước điểm thông tin (số ngày/lệnh); kiểm định hiệu quả chạy đúng một lần khi
   đạt; kéo dài cửa sổ chỉ khi THIẾU CỠ MẪU, không vì p; muốn nhìn K lần thì khai trước và dùng α/K. Dừng vì vô ích luôn được.
3. Lần chạy ra quyết định dùng `mc_sims` ≥ 20.000; hiệu chuẩn trước đăng ký ≥ 2.000 bộ.
4. Báo tự tương quan bậc 1 của điểm ngày; |ρ₁| > 2/√n ⇒ thêm sign-flip theo khối tuần, lấy p lớn hơn.
5. Trước live: một phép kiểm định xác nhận riêng trên dữ liệu paper/forward, đăng ký trước, áp luật 2; lợi thế dùng cho
   cổng lực / định cỡ được "cắt" theo Harvey–Liu (edge × z(p hiệu chỉnh)/z(p thô)).

### 03/12/2026 — Luật phương pháp 03/12/2026 — CÓ HIỆU LỰC (người dùng duyệt cả 5 luật)

Không phải lần thử; `n_trials` giữ 12. Áp cho mọi lần đăng ký SAU 03/12/2026. **Không áp ngược:**
- #12 chạy IS/OOS với `python -m backtest.signal_study … --legacy-rules` (luật cũ: 1.000 lần lật, không kiểm tự tương quan).
  Luật 3/4 chỉ báo kèm để tham khảo, không đổi kết luận.
- P1 giữ đúng luật đã chốt ngày 03/12 trong `backtest/queue_policy.py`.

1. **Hiệu lực theo `n_trials` hiện tại.** Kết luận dương chỉ còn hiệu lực khi p thô × `n_trials` HIỆN TẠI < 0,1. Kiểm lại ở mỗi
   bước chuyển giai đoạn: tín hiệu → chiến lược → paper → live. Bịt lỗ rò α cộng dồn ~16 %.
   Code: `validation.still_valid`. `signal_study` và `pooled` in dòng "Luật 1 … CÒN/KHÔNG còn hiệu lực".
2. **Kiểm hiệu quả đúng một lần, tại điểm thông tin khai trước.** Chỉ được kéo dài cửa sổ vì THIẾU MẪU, không bao giờ vì p.
   Muốn nhìn K lần thì phải khai trước và dùng α/K cho mỗi lần. Dừng vì vô vọng (futility) luôn được phép.
   Luật quy trình, kiểm khi duyệt đăng ký.
3. **Độ chính xác Monte Carlo.**
   - Lần chạy ra quyết định: `mc_sims` ≥ 20.000 (`Thresholds.mc_sims` = 20.000).
   - Hiệu chuẩn trước đăng ký: ≥ 2.000 bộ (`CALIBRATION_RULES`).
4. **Phụ thuộc chuỗi.** Luôn báo ρ₁ của chuỗi theo ngày.
   - Nếu |ρ₁| > 2/√n: chạy thêm sign-flip theo khối 5 ngày và lấy p LỚN hơn (`validation.daily_pvalue`).
   - Giai đoạn chiến lược: p tính trên P&L gộp theo NGÀY vào lệnh (`validate_trades`, `pooled_verdict`), không tính theo từng lệnh.
5. **Trước live.**
   - Bắt buộc một kiểm định xác nhận riêng, đăng ký trước, trên dữ liệu paper/forward (áp luật 2).
   - Lợi thế lấy từ một phép thử trước, khi dùng cho cổng lực hay định cỡ vị thế, phải cắt theo Harvey–Liu:
     edge × z(1 − p hiệu chỉnh) / z(1 − p thô) (`validation.haircut_edge`).
   - Người đăng ký tự truyền edge đã cắt vào `power_gate`.


## 2026-12-03 — #13 — theo xu hướng đa thị trường (vàng, dầu, tiền tệ): đăng ký trước, paper trading

Người dùng quyết 03/12/2026: vàng / dầu / tiền tệ chỉ NGHIÊN CỨU + PAPER TRADING (TradingView). Không có tiền thật, không
có đường live, không đụng lõi VN30F. Lý do và lực thống kê: `research/other_markets_2026-12.md` §3–4.

Ghi TRƯỚC khi tải bất kỳ dữ liệu nào cho mục này. Áp luật phương pháp 03/12/2026.

**Hai phần, tách bạch:**

1. **Lịch sử 2004 → 30/11/2026 — CHỈ MÔ TẢ, không phải lần thử, không kết luận.**
   - Người làm (kể cả Claude) đã biết diễn biến giá ⇒ không có ngoài mẫu sạch.
   - Báo cáo: lợi suất/năm, biến động, Sharpe, drawdown sâu nhất, từng năm, đóng góp từng thị trường, vòng quay,
     tỷ trọng chi phí; tách 2004–2012 (trước công bố MOP 2012) và 2013–2026 (sau công bố).
   - p chỉ in để tham khảo.
   - **Không đổi bất kỳ tham số nào sau khi xem.** Thấy lỗi code thì sửa lỗi và ghi lại; không được "sửa" quy tắc.
2. **Kiểm định xác nhận = lần thử #13, trên dữ liệu PAPER tiến về phía trước** (luật 5).
   - Tháng đầu tiên: tín hiệu cuối 12/2026 ⇒ vị thế từ phiên đầu 01/2027.
   - Thước đo: P&L theo NGÀY của danh mục paper, tính lại bằng chính code này trên giá Dukascopy
     (lệnh đặt tay trên TradingView chỉ để theo dõi; chênh lệch khớp được ghi riêng).
   - Nhìn đúng **2 lần, khai trước** (luật 2): 31/12/2028 và 31/12/2031, mỗi lần α/2.
   - CÓ LỢI THẾ ⇔ P&L TB > 0 VÀ p (sign-flip theo ngày, 20.000 lần, kèm khối 5 ngày khi |ρ₁| > 2/√n) × `n_trials`
     hiện tại < 0,05 (tức 0,1/2).
   - Dừng vì vô vọng: luôn được phép.
   - **Lực (nói trước, trung thực):** với z ≈ 2,7 (α/2, n_trials 13), 2 năm chỉ phát hiện được Sharpe ≳ 1,9; 5 năm ≳ 1,2.
     Tài liệu cho rổ hẹp này kỳ vọng Sharpe 0,3–0,6 ⇒ gần như chắc chắn "chưa kết luận". Đây là thước đo trung thực,
     không phải lời hứa có lãi.

**Quy tắc (cố định, lấy nguyên từ Moskowitz–Ooi–Pedersen 2012; không dò tham số):**

- **Rổ (10):**
  - XAUUSD; BRENT.CMD/USD; LIGHT.CMD/USD (WTI);
  - EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF, NZDUSD.
  - Thị trường vào rổ khi có ≥ 12 tháng + 60 phiên dữ liệu.
- **Dữ liệu:**
  - nến NGÀY BID/ASK của Dukascopy (`…/datafeed/<SYM>/<YYYY>/{BID,ASK}_candles_day_1.bi5`); giá = giữa (BID+ASK)/2;
  - bỏ phiên thứ Bảy và Chủ nhật;
  - CFD dầu của Dukascopy có thể nhảy giá ở ngày roll ⇒ module dữ liệu phải phát hiện và báo cáo (|lợi suất ngày| > 8 σ);
    không tự sửa nếu chưa ghi cách sửa vào đây.
- **Tín hiệu** (đóng phiên cuối mỗi tháng, ngày t): r12 = ln(P_t / P_s), với s là phiên cuối cùng có ngày ≤ (t − 12 tháng lịch).
  Chiều = dấu(r12); r12 = 0 ⇒ đứng ngoài.
- **Biến động:** EWMA của bình phương lợi suất log ngày, khối tâm 60 ngày (δ = 60/61); năm hoá × √261. Cần ≥ 60 lợi suất.
- **Định cỡ:**
  - danh nghĩa_i = vốn × chiều × (0,40 / σ_i) / N_hoạt_động;
  - tổng danh nghĩa (gộp) bị chặn ≤ 5 × vốn: vượt thì co tỷ lệ tất cả;
  - vốn = vốn đầu tháng.
- **Khớp:**
  - giá MỞ phiên kế tiếp sau ngày tín hiệu; mua ở giá mở ASK, bán ở giá mở BID (tức giữa ± nửa spread lúc mở);
  - chỉ giao dịch phần chênh giữa danh nghĩa đích và danh nghĩa đang giữ (theo giá mới).
- **Chi phí:**
  - nửa spread như trên;
  - hoa hồng 0,005 %/lượt trên danh nghĩa giao dịch;
  - phí qua đêm giả định 2,5 %/năm trên danh nghĩa gộp đang giữ, cả mua lẫn bán (bảo thủ), tính theo ngày lịch
    (thứ Sáu → thứ Hai = 3 ngày).
- **P&L:**
  - danh nghĩa × lợi suất đơn giản của giá giữa (đóng → đóng); ngày khớp tính từ giá khớp;
  - quy về đồng tiền định giá bằng chính tỷ giá trong rổ (cặp USDxxx: P&L theo xxx ⇒ chia cho USDxxx).
- **Paper:**
  - sau mỗi cuối tháng, `python -m backtest.tsmom --orders` in bảng lệnh (thị trường, chiều, danh nghĩa USD, lot gợi ý);
  - người dùng đặt trên TradingView Paper Trading lúc mở phiên kế tiếp;
  - vốn paper khai trước: 100.000 USD.

**`n_trials`:** thêm dòng #13 vào bảng ⇒ 13. #12 vẫn chạy theo đăng ký cũ: `--legacy-rules --n-trials 12`
(đăng ký 27/11/2026 khi n = 12). Luật 1 vẫn in dòng hiệu lực theo `n_trials` hiện tại.

**Thứ tự (mỗi bước một module, test trước):**
1. `scripts/import_dukascopy_daily.py`: tải + nhập nến ngày;
2. `backtest/tsmom.py`: tín hiệu, định cỡ, P&L, báo cáo mô tả, bảng lệnh;
3. chạy phần lịch sử (mô tả);
4. bắt đầu paper từ cuối 12/2026.

**Ghi chú thực hiện 03/12/2026 (viết TRƯỚC khi chạy lịch sử; không đổi tham số nào):**
- Dữ liệu (kiểm 03/12): hệ số chia FX 100.000, USDJPY / XAUUSD / dầu 1.000. File năm có mọi ngày lịch; Chủ nhật FX có
  volume (nến mở tối Chủ nhật) ⇒ bỏ theo đăng ký; đóng→đóng thứ Sáu→thứ Hai vẫn chứa phần đó nên không mất biến động.
- Nến lỗi: open/close lệch khỏi [low, high] ≤ 0,5 % ⇒ nới high/low, đếm. Lệch lớn hơn (AUDUSD 2003: open cao hơn high
  1,4 %) ⇒ bỏ ngày đó, đếm, in ra. Sai hệ số chia hoặc máy chủ trả trang lỗi ⇒ dừng, không ghi.
- Diễn giải:
  - "12 tháng + 60 phiên" = có phiên s (≤ t − 12 tháng) và ≥ 60 lợi suất ngày tới t;
  - thị trường không có giá trong 7 ngày lịch trước t ⇒ không đủ điều kiện (đích 0);
  - N_hoạt_động = số thị trường đủ điều kiện;
  - P&L theo đơn vị nắm giữ cố định giữa hai lần cân lại (danh nghĩa trôi theo giá); cặp USDxxx: đơn vị là USD,
    P&L theo xxx chia cho giá đóng cửa cùng ngày;
  - ngày khớp = old·(mở − đóng trước) + new·(đóng − mở) − Δ·(giá khớp − mở);
  - phí qua đêm tính trên danh nghĩa gộp lúc đóng phiên trước × ngày lịch / 365;
  - vốn cho định cỡ = vốn lúc đóng phiên tín hiệu.
- Lịch sử: tín hiệu đầu tiên là cuối 12/2003, báo cáo các phiên 02/01/2004 → 30/11/2026, vốn khởi điểm 100.000 USD
  (lãi kép theo tháng như paper).

**Kết quả phần lịch sử 03/12/2026 — CHỈ MÔ TẢ** (`python -m backtest.tsmom`, bản đầy đủ: `research/tsmom_history_2026-12.txt`):

| Kỳ | CAGR ròng | Sharpe ròng | DD sâu nhất | Lợi nhuận gộp/năm | Phí qua đêm/năm | Spread + hoa hồng/năm | Đòn bẩy gộp TB |
|---|---|---|---|---|---|---|---|
| 2004–11/2026 | −9,2 % | −0,33 | −91,8 % | +2,6 % | 9,55 % | 0,28 % | 3,8× |
| 2004–2012 | −5,4 % | −0,12 | −54,9 % | +5,9 % | 8,46 % | 0,18 % | 3,4× |
| 2013–11/2026 | −11,6 % | −0,48 | −87,8 % | +0,5 % | 10,26 % | 0,33 % | 4,1× |

- **Kiểm chéo:** một phép tính độc lập theo tháng (vector hoá, không phí) cho Sharpe gộp 0,12 toàn kỳ, 0,21 trước 2013 và
  0,05 sau 2013, khớp engine từng năm trong khoảng 1–3 %.
- **Lỗi code đã sửa trước khi đọc kết quả:** Brent chưa có giá trước 12/2010 ⇒ 0 × NaN làm hỏng danh nghĩa gộp
  (có test). Không đổi tham số nào.
- **Dữ liệu:**
  - Brent CFD chỉ có giá thật từ 02/12/2010 (2006–2010 là nến phẳng volume 0);
  - USDJPY có 84 ngày ask < bid (64 ngày năm 2004), đã bỏ;
  - ngày > 8σ của dầu (chỉ báo, không sửa): WTI 2008-12-19 +17,1 % (nhiều khả năng là ngày roll), cụm 03–05/2020
    (giá WTI âm / OPEC), 2026-04-07 −16,6 %; Brent cụm 2020 và 2022-03-09. Tổng đóng góp của hai thị trường dầu
    chỉ +11 % / +9 % cộng dồn trong 23 năm ⇒ không thể đảo kết luận.
- **Đọc kết quả (mô tả, không phải kiểm định):**
  - Lợi thế gộp của rổ hẹp này đã gần như biến mất sau công bố (Sharpe gộp 0,05), đúng như tài liệu cảnh báo.
  - Giả định phí qua đêm 2,5 %/năm trên danh nghĩa gộp ~4× ăn ~10 %/năm ⇒ ròng âm sâu.
  - Không được sửa quy tắc hay giả định phí sau khi xem. Một bộ quy tắc khác sẽ là lần thử mới và đã bị nhiễm bởi việc
    xem kết quả này.
- **Quyết định 03/12/2026 (người dùng): DỪNG #13 vì vô vọng** trước khi chạy paper (luật dừng đã khai trước). Không
  chạy kiểm định xác nhận; #13 vẫn tính trong `n_trials` (đã đăng ký). Giữ code + dữ liệu để tham khảo; không lập lần thử
  "#13 sửa" từ kết quả này.

## 2026-12-03 — Basis VN30F1M theo ngày: đo mô tả (không phải lần thử, `n_trials` giữ 13)

- Người dùng sửa CLAUDE.md cho phép giữ qua đêm (mục 5b). Bước (b) của đề xuất: đo basis 2018–2026, cố ý không tính lợi
  suất theo tín hiệu.
- Chi tiết: `research/basis_daily_2026-12.md`.
- Kết luận cấu trúc: mua F1M không phòng hộ để hưởng basis có Sharpe giới hạn trên ≈ 0,26 kể cả biết trước dấu basis,
  trong khi cần ≥ 0,92 để kiểm được ⇒ **không đăng ký**.
- Cơ chế còn lại cần chân ETF (tăng cường chỉ số cho người đã nắm VN30) ⇒ chờ người dùng quyết phạm vi.

## 2026-12-05 — Regime shadow: thêm hai chỉ số MÔ TẢ cho cửa sổ kết luận (không đổi luật kết luận)

Theo arXiv 2612.04972 (quét 05/12): LLM dự báo chỉ số ghi trước thì ngoại suy lợi suất phiên vừa qua (thực tế hơi đảo
chiều) và khoảng tin cậy 80 % chỉ phủ 57–67 %. Nhận định 04/12 nghiêng giảm ngay sau phiên giảm 03/12 — đúng kiểu cần
đo. Chốt hôm nay, TRƯỚC khi có cửa sổ 60 phiên và chưa ai xem các số này: (1) "bám phiên trước" — TB xác suất gán cho lớp
của phiên D-1 so với tỷ lệ thực tế D0 = D-1; (2) bảng hiệu chỉnh 4 nhóm xác suất. Chỉ tính trên đúng cửa sổ kết luận,
chỉ in khi cửa sổ đủ phiên (`scripts/score_regime_calls.py`, định nghĩa ở `research/regime_shadow.md` §3). Luật kết luận
16/11/2026 KHÔNG đổi; không cộng `n_trials` (vẫn 13); không dùng để cứu một kết luận âm.

## 2026-12-09 — Sàng lọc ý tưởng VN30F nhiều ngày (chỉ đọc, không phải lần thử, `n_trials` giữ 13)

Chi tiết: `research/multiday_ideas_2026-12.md`. Không tính lợi suất theo tín hiệu nào. Cổng lực #14: Sharpe ≥ 0,85 (HĐTL 8,3 năm)
/ 0,64 (VN30 từ 2012) / 0,48 (VN-Index từ 2000). Ứng viên 1: dòng tiền khối ngoại → lợi suất 1–5 phiên sau. Ứng viên 2: đảo chiều
qua đêm sau phiên bán tháo (Boyarchenko–Larsen–Whelan 2023; đã mất ở Mỹ 2021–25; nhiễm một phần do đã xem #7). Chưa đăng ký gì;
bước kế là kiểm cấu trúc dữ liệu (không xem lợi suất), rồi người dùng chọn tối đa một ứng viên.

**Kiểm cấu trúc cùng ngày (chỉ đếm, `n_trials` giữ 13):** khối ngoại HĐTL chỉ ~2 năm (không kiểm lịch sử được); khối ngoại cổ phiếu
VN30 ~12,5 năm (CafeF 02/2012–01/2019 + 08/2021→, Finhay từ 28/05/2021; thủng 02/2019–07/2021) ⇒ cần Sharpe ≥ 0,69. Bán tháo
(≥ 1 × ADR10): 328 phiên trên VN30 từ 2012, 204 trên F1M từ 08/2018 ⇒ đảo chiều qua đêm cần ≥ ~16 bp/lần. Chi tiết §4 của
`research/multiday_ideas_2026-12.md`.

## 2026-12-09 — #14 và #15 — hai lần thử NHIỀU NGÀY (module §5b): đăng ký trước

Người dùng quyết 09/12/2026: thử cả hai ứng viên của `research/multiday_ideas_2026-12.md` (§2, §4). Ghi TRƯỚC khi tính bất kỳ
lợi suất nào theo hai tín hiệu này; trước đó chỉ đếm dữ liệu và đếm sự kiện (§4). Áp luật phương pháp 03/12/2026.

**`n_trials`:** thêm hai dòng ⇒ **15**. Ngưỡng luật 1: p × 15 < 0,1 ⇒ z ≈ 2,475. #12 vẫn chạy `--legacy-rules --n-trials 12`.
Chỉ backtest. Không paper/live cho tới khi có kết luận dương + kiểm định xác nhận riêng (luật 5) + người dùng đồng ý riêng (CLAUDE.md §1).

**Chung cho cả hai:**
- Một lần nhìn duy nhất, trên toàn bộ dữ liệu khai dưới đây (luật 2). Không đổi tham số, ngưỡng, nguồn, cách xử lý dữ liệu sau
  khi xem. Thấy lỗi code thì sửa lỗi, ghi lại, chạy lại; không "sửa" quy tắc.
- **CÓ TÍN HIỆU** ⇔ TB P&L sau phí > 0 **và** p (`validation.daily_pvalue`, 20.000 lần lật, khối 5 khi |ρ₁| > 2/√n) × 15 < 0,1.
  Ngược lại: KHÔNG CÓ TÍN HIỆU (không phân biệt "không có" với "thiếu lực").
- Báo cáo (CLAUDE.md §6): số lượt, win rate, TB thắng/thua, profit factor, max drawdown, P&L sau phí, theo năm, theo thứ trong
  tuần, walk-forward 4 đoạn theo thời gian, CI Sharpe bootstrap 90 %, nửa đầu / nửa sau (mô tả, không phải kiểm định riêng).
- Phí khứ hồi 0,87 điểm (phí DNSE + sở + VSDC + thuế ≈ 0,23 điểm/chiều theo `settings.yaml`, cộng trượt), quy ra 4,9 bp
  (1 chiều = 2,45 bp) khi P&L tính theo lợi suất. Phí giữ qua đêm: chỉ có phí quản lý ký quỹ VSDC 0,0024 %/tháng ⇒ bỏ qua (ghi rõ).

**#14 — Dòng tiền khối ngoại cổ phiếu VN30 → phiên sau, THUẬN.**
- Cơ sở: dòng vốn ngoại vào thị trường mới nổi bền và dự báo dương lợi suất sau đó (Froot–O'Connell–Seasholes 2001);
  KOSPI200: khối ngoại có thông tin (Ko 2012; Kim–Ohk 2015) — tài liệu không thống nhất (Ryu 2013).
- Dữ liệu:
  - khối ngoại: CafeF `GDKhoiNgoai.ashx`, mã `VN30INDEX`, trường `GTDGRong` (giá trị ròng VNĐ, gồm khớp lệnh + thoả thuận);
    CHỈ CafeF (không ghép Finhay — chỉ đọc được qua MCP);
  - giá: chỉ số VN30 đóng cửa, CafeF `PriceHistory.ashx` `VN30INDEX`; lịch phiên = ngày có giá chỉ số;
  - 06/02/2012 → 30/11/2026 (khoảng lợi suất cuối kết thúc ≤ 30/11/2026).
- Tín hiệu sau đóng cửa phiên t: S_t = Σ `GTDGRong` của 5 phiên t−4..t. Thiếu bất kỳ phiên nào trong 5 ⇒ đứng ngoài.
- Vị thế cho khoảng ATC t+1 → ATC t+2: dấu(S_t) (S_t = 0 ⇒ đứng ngoài). Tính lại mỗi ngày.
- P&L khoảng = vị thế × ln(C_{t+2} / C_{t+1}) × 10⁴ bp − 2,45 bp × |vị thế mới − vị thế cũ| (phí tính lúc đổi vị thế ở ATC t+1).
- Lỗi giá: khoảng có |ln lợi suất ngày| > 0,2 (lỗi thập phân, như 01/02/2021, 18/12/2025) ⇒ đứng ngoài, in ra.
- Kiểm định trên chuỗi các khoảng có vị thế ≠ 0, theo thứ tự thời gian.
- **Lực:** ~12,5 năm có dữ liệu ⇒ cần Sharpe năm ≥ 0,70 (lực 80 %: 0,94).
- Kiểm chéo MÔ TẢ (không vào kết luận): cùng tín hiệu trên VN30F1M (Entrade ngày, 08/2018 →) ATC → ATC, phí 0,87 điểm/khứ
  hồi; khoảng mà t+1 là ngày đáo hạn thì giá đầu = đóng F2M ngày t+1.

**#15 — Đảo chiều qua đêm sau phiên bán tháo (VN30F1M), CHỈ MUA.**
- Cơ sở: Boyarchenko–Larsen–Whelan (RFS 2023): bán tháo ⇒ đảo chiều qua đêm dương (bù rủi ro tồn kho); đã mất ở Mỹ 2021–25
  (NY Fed 07/2026). Liên quan #7 (vào 09:16, đã trượt) — #7 không có đoạn ATC → 09:16; đã xem kết quả #7 ⇒ nhiễm một phần.
- Dữ liệu: Entrade `chart-api/v2/ohlcs/derivative` VN30F1M — nến 1 phút (`resolution=1`) và nến ngày (`1D`), F2M ngày;
  08/2018 → 30/11/2026. Nến 1 phút có tháng thủng (vd 06/2023) ⇒ ngày thiếu thì không xét.
- Ngày t hợp lệ khi: có nến 1 phút có nhãn trong [14:25, 14:29] (P_1429 = đóng của nến muộn nhất trong đó); |đóng nến 1 phút
  cuối ngày − đóng ngày| ≤ 0,5 điểm; có ADR10.
- ADR10(t) = TB (cao − thấp) nến ngày F1M của 10 phiên t−10..t−1 (đủ 10).
- C(t−1) = đóng ngày F1M phiên t−1; nếu t−1 là ngày đáo hạn thì dùng đóng F2M phiên t−1.
- **Sự kiện:** P_1429(t) − C(t−1) ≤ −1,0 × ADR10(t), và t KHÔNG phải ngày đáo hạn.
- **Lệnh:** mua 1 HĐ ở ATC phiên t, bán ở ATO phiên t+1. P&L = mở ngày F1M(t+1) − đóng ngày F1M(t) − 0,87 điểm.
  Thiếu giá mở t+1 ⇒ bỏ sự kiện. Sự kiện liên tiếp ngày nào cũng mua/bán lại (không gộp).
- Ngày đáo hạn: thứ Năm tuần 3 theo lịch phiên của dữ liệu, lùi khi nghỉ (`basis_study.expiries`).
- Kiểm định trên chuỗi P&L từng sự kiện (mỗi sự kiện một ngày khác nhau), theo thứ tự thời gian.
- **Cỡ mẫu tối thiểu:** < 150 sự kiện hợp lệ ⇒ CHƯA ĐỦ MẪU, không kết luận (vẫn tính `n_trials`).
- **Lực:** ~200 sự kiện ⇒ cần Sharpe mỗi sự kiện ≥ 0,17 (lực 80 %: 0,23) ≈ đảo chiều TB ≥ ~16–20 bp sau phí (σ qua đêm F1M 66 bp).

**Thứ tự (mỗi bước một module, test trước):** `scripts/import_foreign_flow.py` → `backtest/foreign_flow.py` → chạy #14 →
`scripts/import_entrade_1m.py` → `backtest/selloff_overnight.py` → chạy #15.

**Kết quả #14 (09/12/2026, một lần nhìn — `python -m backtest.foreign_flow`, bản đầy đủ `research/foreign_flow_2026-12.txt`):**
- 3.044 khoảng có vị thế (mua 1.388, bán 1.656), đứng ngoài 632 (4 khoảng lỗi giá: quanh 01/02/2021 và 18/12/2025), đổi vị
  thế 394 lần.
- TB +3,74 bp/khoảng sau phí (gộp +4,35), Sharpe năm 0,50 (CI 90 % 0,07–0,97), DD sâu nhất −4.517 bp, profit factor 1,09.
- p 0,0391 (ρ₁ 0,036, không cần khối) × 15 = 0,59 ⇒ **KHÔNG CÓ TÍN HIỆU**.
- Mô tả (không phải kiểm định): nửa đầu 02/2012–04/2018 Sharpe 1,06, nửa sau 04/2018–11/2026 chỉ 0,07; walk-forward 4 đoạn
  +5.668 / +4.899 / −1.093 / +1.904 bp ⇒ phần lớn lợi thế nằm trước khi có HĐTL (08/2017) và đã gần như mất. Kiểm chéo
  VN30F1M ATC→ATC 08/2018 → 11/2026: TB +0,39 điểm/khoảng sau phí, Sharpe 0,34. Thứ Hai TB −7,6 bp, thứ Sáu +13,4 bp
  (mô tả).
- Không đổi quy tắc, không lập "#14 sửa" từ kết quả này (luật 2).

**Kết quả #15 (09/12/2026, một lần nhìn — `python -m backtest.selloff_overnight`, bản đầy đủ `research/selloff_overnight_2026-12.txt`):**
- Nến 1 phút Entrade: 1.949 ngày; rỗng 04, 06, 07/2023 và thưa cả 03–09/2023 (tháng 3: 16 ngày, 5: 1, 8: 2, 9: 6). 2.039 phiên xét: thiếu nến 1 phút 125, lệch đóng cửa > 0,5 điểm 10,
  sự kiện rơi vào ngày đáo hạn bỏ 6.
- 159 sự kiện hợp lệ (≥ 150 ⇒ được kết luận). TB −1,11 điểm/lần sau phí (gộp −0,24 điểm ≈ −2,7 bp; sau phí ≈ −12,7 bp),
  thắng 51,6 %, profit factor 0,73, Sharpe năm −0,38 (CI 90 % −0,88–0,21).
- p 0,86 × 15 ⇒ **KHÔNG CÓ TÍN HIỆU**. Trước phí cũng không có đảo chiều qua đêm (−0,24 điểm), cả hai nửa đều âm.
- Mô tả: 60/159 sự kiện vào thứ Hai — đã kiểm không phải lỗi dữ liệu: đóng thứ Hai − đóng thứ Sáu gồm biến động cuối tuần nên
  dễ vượt ngưỡng tính theo biên độ trong ngày. Thứ Hai TB +3,30 điểm, các thứ khác âm (mô tả, không kiểm định).
- Không đổi quy tắc, không lập "#15 sửa" (luật 2). Cùng với #7, đảo chiều sau phiên giảm mạnh trên VN30F không có bằng chứng.

## 2026-12-12 — Regime shadow: thêm hai chỉ số MÔ TẢ (phụ thuộc theo ngày, hiệu chỉnh lại) — không đổi luật kết luận

Từ hai bài đọc 12/12 (arXiv 2612.14486 §8: kiểm định coi ngày độc lập lạc quan khi sai số dính cụm; 2612.08019 §5.1: mô hình
quá tự tin có thể có thông tin mà vẫn thua baseline theo Brier). Chốt hôm nay, TRƯỚC khi có cửa sổ 60 phiên và chưa ai xem
các số này: (1) ρ₁ của chuỗi (Brier baseline tốt hơn − Brier tranh luận) theo ngày + p lật theo khối 5 ngày; (2) trộn
tranh luận về climatology, λ chọn nửa đầu cửa sổ, chấm nửa sau. Định nghĩa: `research/regime_shadow.md` §3. Chỉ cửa sổ kết
luận, chỉ in khi đủ phiên. Luật kết luận 16/11/2026 KHÔNG đổi (vẫn p lật từng ngày); không cộng `n_trials` (vẫn 15); không
dùng để cứu một kết luận âm. Lưu ý: 60 phiên ⇒ 12 khối ⇒ p theo khối nhỏ nhất ≈ 1/4096, đủ phân giải.

## 2026-12-12 — Công cụ mô tả cho kiểm định (không phải lần thử, `n_trials` giữ 15)

Từ hai bài đọc 12/12 (arXiv 2612.14486, 2612.08019): (1) `scripts/audit_revisions.py` — kiểm dữ liệu bị nguồn sửa ngược
trên kho lưu trữ; lần chạy đầu thấy SSI đã sửa nến 1 phút VN30F2612 ngày 04/12 (58/241 nến, ≤ 0,5 điểm) và VN30F2701 ngày
20/11 (2 nến) ⇒ backtest mô phỏng "cái thấy lúc đó" nên dùng bản lưu sớm nhất; (2) `backtest/random_entry.py` — đối chứng
vào lệnh ngẫu nhiên khớp cặp (`same_day`, `any_day`), in kèm `pooled --random-entry`. Cả hai CHỈ MÔ TẢ: không đổi luật
kết luận nào, không dùng để cứu một kết luận âm. Nếu sau này muốn đưa đối chứng ngẫu nhiên vào luật thì phải đăng ký
TRƯỚC khi chạy lần thử tương ứng.


## 2026-12-17 — Regime shadow: gói dữ liệu v2 (thêm tự doanh DNSE) — người dùng quyết; không đổi luật kết luận
- Người dùng yêu cầu 17/12/2026 bổ sung dữ liệu tự doanh vào gói buổi sáng, dù gói đã chốt 19/11 tới kết luận 60 phiên.
  Đây là thay đổi gói giữa cửa sổ, ghi lại để báo cáo trung thực:
  - v1 = 19 phiên 20/11 → 17/12/2026; v2 = từ phiên 18/12/2026 (mục 5c `research/regime_shadow.md`: DNSE
    `price_get_derivative_net_transaction` VN30F1M, tự doanh, KL + giá trị, 10 phiên gần nhất trước D0).
  - Luật kết luận, ngưỡng và cửa sổ 60 phiên tính từ 20/11 KHÔNG đổi. Thêm thông tin vào gói áp dụng cho cả `single` lẫn
    `debate`, nên không thiên vị so sánh giữa hai cách. Khi báo kết luận: in thêm (mô tả, không dùng để đổi/cứu kết luận)
    Brier của từng giai đoạn v1/v2 và ghi rõ gói đã đổi giữa chừng.
  - Không cộng `n_trials` (không phải lần thử chiến lược).
- Kiểm nguồn trước khi thêm: 17/12/2026 08:07 DNSE đã có phiên 16/12 (ròng +723 HĐ); lúc 15:55 ngày 16/12 chưa có phiên
  16/12 ⇒ số D-1 có trước giờ chạy 07:50. investor_id chỉ nằm trong prompt tác vụ hẹn giờ, không ghi vào file.
- Cùng ngày, sửa cách đọc khối ngoại thiếu ở `scripts/foreign_futures_position.py`: 325/325 dòng SSI CÓ trường khối ngoại
  đều có mua hoặc bán > 0 ⇒ SSI bỏ trường khi khối ngoại không giao dịch. 6 phiên "thiếu" (F2612: 21/04, 22/04, 09/06;
  F2706: 21/10, 23/10, 04/11) đều KL khớp cả phiên 3–18 HĐ ⇒ in "khối ngoại không giao dịch" kèm sai số tối đa (±40 và
  ±30 HĐ). Số vị thế KHÔNG đổi (vốn đã tính 0); chỉ không còn bị ghi là thiếu dữ liệu.

## 2026-12-23 — Luật "AI đề xuất, máy chấm": sân tập + phòng thi — CÓ HIỆU LỰC (người dùng duyệt cả bốn chỗ sửa)

Không phải lần thử; `n_trials` giữ **15**. Người dùng duyệt 23/12/2026 ("Duyệt và xây phòng thi") sau khi đọc tóm tắt bốn chỗ sửa ở
`research/self_learning_design_2026-12.md` §8 (bản commit `d4e7ea8`; số và mô phỏng đứng sau các luật này nằm ở §3, §4, §9). Ghi TRƯỚC khi viết code phòng thi
và TRƯỚC khi ý trong ngày nào đọc nến 1 phút Entrade. Chỉ áp cho chiến lược **trong ngày**; nhiều ngày vẫn theo CLAUDE.md §5b và luật cũ.

**Ba ngăn dữ liệu, không trộn:**
- **Sân tập** 22/07/2025 → 31/12/2025 và 25/03/2026 → 14/10/2026 (255 phiên, đã bị nhìn). AI thử thoải mái, máy ghi mọi lần thử. Không bao giờ là bằng chứng.
- **Phòng thi** nến 1 phút Entrade VN30F1M 08/2018 → 21/07/2025 (1.603 phiên). Niêm phong, chỉ chương trình chấm đọc.
- **Phiên mới** từ ngày đăng ký ý trở đi.
- Để dành: OOS-A 01/01/2026 → 24/03/2026 niêm phong với tất cả. 15/10/2026 → 31/03/2027 chỉ cho #12, P1 (đúng lệnh và luật đã đăng ký của chúng) và kiểm
  toán chi phí khớp lệnh (không đo lãi lỗ). Hàm đọc nến dùng cho nghiên cứu phải từ chối các ngày này.

**Luật 1 — sân tập không tính là lần thử.**
- Thử ở sân tập chỉ ghi vào sổ riêng, không ghi vào bảng của file này, không tăng `n_trials`.
- Mỗi lần thi tính +1 `n_trials`.
- Phòng thi thay cho bước đo tín hiệu (IS rồi OOS) của mục 27/11/2026. Ý trong ngày không phải đo tín hiệu riêng trước nữa.
- Cổng lực của mục 27/11/2026 thay bằng một mức chung cho mọi ý, không cắt Harvey–Liu ở cổng này: **≥ 0,56 lệnh/phiên** ở sân tập. Mức này chỉ dùng khi kiểm
  toán chi phí lần 2 cho cận trên ≤ 0,1 điểm/chiều; không đạt thì giữ giả định 0,87 điểm/lượt và đòi **≥ 0,87 lệnh/phiên**. Chốt trước ý thi đầu tiên.
- Giá phải trả, người dùng đã biết: ý có lợi thế thật dưới +1,0 điểm/lệnh thường bị loại oan.

**Luật 2 — AI được đề xuất chiến lược theo quy trình này** (CLAUDE.md §9 trước đây cấm). Quy trình: AI nghĩ và thử ở sân tập → đăng ký → **người dùng duyệt
từng ý**, tối đa khoảng một ý mỗi tháng → máy chấm một lần → chạy thử trên phiên mới → paper → người dùng quyết tiền thật.
- Vẫn cấm: tự chỉnh tham số theo kết quả gần đây, sửa rồi thi lại ý đã trượt, LLM ra quyết định live, tự bật chiến lược.
- Điều kiện đăng ký: có lý do kinh tế, nguồn và ghi rõ kiểu ý; lãi ròng ở sân tập > 0; đủ số lệnh/phiên ở luật 1; kiểu lãi lỗ không làm báo động giả quá 1,5
  lần mức định (`backtest.power.simulated_power`, lợi thế 0); code qua `detect_lookahead` trước khi khoá (trượt bước này không tốn lượt); đóng băng code + tham số.
- Hai loại ý bỏ qua phòng thi, đi thẳng bước chạy thử: ý lấy từ nơi đã dùng dữ liệu Việt Nam 2018–2025, và ý có lý do rõ là lợi thế chỉ mới có từ 2023.
  Chúng vẫn trừ vào quỹ.

**Luật 3 — luật chấm.**
- **Quỹ 24 ý.** Mọi lần thử mới, kể cả ngoài bộ này và kể cả nhiều ngày, đều trừ vào quỹ, để con số 15 + 24 = 39 luôn đúng. α mỗi ý = 0,1/39.
- Khoá: đẩy tag `exam/<mã ý>` lên GitHub trước khi đọc nến. Mỗi ý chấm đúng một lần.
- Lãi ròng từng lệnh tính bằng phí theo giá lúc đó: chi phí khớp + 0,125 điểm phí cố định + thuế 9,24 × 10⁻⁵ × giá mỗi chiều. Rồi chia cho ADR10 của ngày vào lệnh.
- **ĐẠT** ⇔ (1) vượt α/2 (p một phía < 0,00128, lật dấu ≥ 200.000 lần, seed cố định) ở ít nhất một trong hai cửa sổ khai trước: 2020 → 21/07/2025 (1.255 phiên)
  hoặc 2022 → 21/07/2025 (756 phiên); **và** (2) tổng lãi ròng từ 2022 dương. Ngược lại: **KHÔNG**.
- 2018–2019 không chấm (phí ăn 4–6 % biên độ, quá khác hiện nay); chỉ làm nóng và để soi thêm một ý đã đạt.
- Trong máy chấm, giới hạn lỗ ngày 15 điểm co theo ADR10. Giới hạn của bot live giữ nguyên 15 điểm.
- Thay cho các điều kiện cũ "lãi sau phí ở mọi cửa sổ" và "vẫn lãi khi trượt 2 bước giá" (mục 11/11 và 12/11/2026).
- Chạy thử trên phiên mới: nhìn lãi lỗ đúng sau 120 / 240 / 480 phiên, mỗi lần α = 0,1/3, không nhân `n_trials` như luật 1 (03/12/2026), vì ý đã chịu phép
  chia 39 ở phòng thi. Ý bỏ qua phòng thi: 0,1/39/3 mỗi lần nhìn.

**Luật 4 — ý trượt chỉ ghi KHÔNG.** Không lưu, không in con số nào cho ai, kể cả người dùng, tới khi đóng quỹ (miễn "báo cáo tối thiểu" của CLAUDE.md §6). Ý đạt: báo
cáo chi tiết để ngoài repo, chỉ người dùng mở, không dán vào phiên AI trước khi chạy thử xong.

**Bổ sung luật 3 — phải có lệnh ở đủ số ngày** (người dùng duyệt 24/12/2026: "Đồng ý, làm nốt tất cả các việc đi"; ghi trước ý đầu tiên, không phải lần thử;
`n_trials` giữ 15).
- ĐẠT còn đòi (3): có lệnh ở ít nhất **28 % số phiên của cả hai cửa sổ**, tức 352 trong 1.255 phiên từ 2020 và 212 trong 756 phiên từ 2022. Thưa hơn thì **KHÔNG**, lãi đẹp
  tới đâu cũng vậy.
- Đếm NGÀY có lệnh được chấm: ngày có hai lệnh vẫn là một ngày. Mẫu số cố định, kể cả phiên mà ý không được hỏi vì chưa đủ lịch sử.
- Vì sao: ý thắng nhỏ thua to mà vào lệnh thưa thì suốt kỳ thi thường chưa gặp lần thua nào, nên phép lật dấu không thấy gì xấu. Mô phỏng giá không xu hướng, trả đủ phí
  0,57 điểm, chốt lời 0,7 / stop 14: có lệnh ở 1 / 4 / 8 / 15 % số phiên thì 38 / 24 / 6 / 0,5 % số ý như vậy ĐẠT oan (mức định 0,26 %); có thêm điều kiện này thì 0 %.
- 28 % = 0,56 lệnh/phiên chia cho tối đa 2 lệnh/ngày, là mức mà ý đủ điều kiện đăng ký vốn đã có. Số lệnh tối đa mỗi ngày đi theo bot live nên có thể đổi, vì vậy máy cũng
  đo tỉ lệ này ở sân tập (`yard.busy`) và từ chối đăng ký ý dưới 28 %, không tốn lượt.
- Giá phải trả: ý tốt mà chỉ có lệnh ở đúng 28 / 30 % số phiên thì 61 / 14 % trượt vì thiếu ngày; từ 33 % trở lên thì gần như không. Lực ở 0,56–1 lệnh/phiên và báo động
  giả của ý không lợi thế (0,21–0,25 %) không đổi.

**Giữ nguyên:** ba luật phương pháp của mục 03/12/2026 (luật 3 về `mc_sims`; luật 4 về gộp lãi lỗ theo NGÀY, |ρ₁| > 2/√n thì thêm lật khối 5 ngày và
lấy p lớn hơn; luật 5 về kiểm định xác nhận trước live); đăng ký của #12 và P1; giới hạn rủi ro CLAUDE.md §5; mỗi lần thử mới vẫn thêm một dòng bảng ở
đầu file này, trừ lần thử ở sân tập.

**Luật dừng:** hết 24 ý, hoặc hết hai năm kể từ ý thi đầu tiên, mà không ý nào ĐẠT ⇒ dừng tìm lợi thế trong ngày trên giá VN30F1M và ghi kết luận. Chỉ mở lại khi có
thứ mới thật: dữ liệu loại khác (≥ 500 phiên tick + sổ lệnh), sản phẩm mới, hoặc phí + thuế giảm mạnh.

**Làm rõ khi viết code phòng thi** (23/12/2026, trước ý đầu tiên; không đổi con số nào đã duyệt, không phải lần thử). Code: `backtest/exam/`, `backtest/fence.py`;
hướng dẫn: `docs/phong_thi.md`. Chỗ luật viết chưa đủ chi tiết thì máy làm như sau.

Cách chấm:
- **Điều kiện (2)** "tổng lãi ròng từ 2022 dương" tính trên cùng chuỗi đã chia ADR10, không phải VNĐ. Ý ĐẠT vì vậy có thể lỗ tính bằng VNĐ từ 2022; báo cáo cho thấy cả hai.
- **ADR10 của ngày D** = trung bình (cao − thấp) của 10 phiên có nến liền trước D, hợp đồng tháng gần nhất. Phiên cũ nhất cách D quá 13 phiên theo lịch (kho thiếu
  nến) ⇒ D không có ADR10 ⇒ lệnh vào ngày D không được chấm. Nến nạp từ 01/10/2019 để đủ lịch sử; trước 2020 không chấm. Sân tập 255 phiên thì 235 phiên có ADR10.
- **Giới hạn lỗ ngày** trong máy chấm = 0,6 × ADR10, tức 15 điểm chia cho biên độ ngày hiện nay (~25 điểm).
- **Lật dấu** 2.000.000 lần, để seed không quyết định kết quả sát ngưỡng.
- **Số lệnh/phiên** chia cho số phiên có ADR10, kể cả ngày đáo hạn.
- **Kiểu lãi lỗ** đo bằng `backtest.exam.rules.false_alarm` (200.000 bộ) thay cho `backtest.power.simulated_power`: hàm cũ chỉ lặp 400 lần nên không đo được mức
  0,26 %. Ngưỡng 1,5 lần giữ nguyên.
- **Khác bot live ở bốn chỗ**, để thước không trôi theo cấu hình của bot: luôn 1 hợp đồng; độ trễ khớp cố định 0,3–0,5 giây; chỉ coi là mất dữ liệu khi im quá 3.600
  giây (Entrade bỏ phút không có khớp lệnh); giới hạn lỗ ngày như trên. Các giới hạn rủi ro khác như bot live.
- **Không mô phỏng** ngày giá chạm trần hoặc sàn: máy chấm vẫn cho khớp.

Đăng ký (trượt thì sửa rồi đăng ký lại, không tốn lượt; mỗi lần đo ghi một dòng vào `research/exam/yard_log.jsonl`):
- **Hai ô để trống** tới kiểm toán chi phí lần 2: `exam.fill_cost` (chi phí khớp đã đo hay còn giả định) và `exam.stop_fill` (stop khớp ở đâu trong nến 1 phút). Còn
  trống thì không đăng ký được. Đã khoá một ý thì hai ô này và mọi con số của luật chấm phải giữ nguyên cho các ý sau. Chỗ khác của máy chấm (code, giới hạn rủi ro
  theo bot live) đổi thì không bị từ chối, nhưng máy ghi rõ đã đổi gì vào hồ sơ để người duyệt biết.
- **Hai loại ý bỏ qua phòng thi** (luật 2): người đăng ký phải trả lời có/không cho từng loại; "có" ⇒ máy từ chối đăng ký.
- **Sổ sân tập** chỉ có các lần `register` đo. Thử bằng công cụ khác thì máy không tự ghi, nên khi xin duyệt AI phải nói đã thử bao nhiêu kiểu.
- **Số sân tập** đo trên bản chép sạch của đúng commit sẽ đóng băng, đo lại lần nữa ngay trước khi khoá; khác nhau thì từ chối.
- **Không nhìn trước:** tín hiệu không được đổi khi nến tương lai đổi.
- **Không nhớ quá khứ:** ý không bao giờ thấy ngày thật. Mọi ngày bị dời đi cùng một số tuần (giờ, thứ và khoảng cách giữa các ngày giữ nguyên), mã hợp đồng thay bằng
  `VN30F`. Cùng đường giá sân tập nằm ở mức giá từ 650 tới 1.550 thì lệnh vào không được khác quá 10 % (cùng chiều và lệch không quá 15 phút là cùng một lệnh; thử cả cách
  cộng và cách nhân, đạt một là được: ngưỡng theo điểm, theo phần trăm hay theo ADR đều qua). Hệ quả: ý theo ngày trong tháng, theo tháng hay theo tuần đáo hạn không thi
  được.
- **Code** không được gọi tên một ngày, đọc file, đọc đồng hồ, đọc cấu hình, nhớ dữ liệu qua biến chung, hay chứa quá 60 con số và chữ (cộng mọi file nó import; cứ 4 chữ
  số hoặc 4 ký tự tính là 1; bảng viết bằng tên hay `True`/`False` thì mỗi ô tính là 1, một lệnh gọi có hơn 9 đối số cũng tính như một dòng bảng), hay một câu lệnh có quá
  100 tên và số. Ý chạy trong tiến trình riêng, mọi file của nó được nạp lại mỗi sáng như bot khởi động lại, và gắn dữ liệu vào thư viện hay lớp dùng chung thì sáng
  sau máy báo lỗi: thứ cũ hơn hôm nay chỉ có trong lịch sử nó xin (tối đa 60 phiên).
- **Một luật thi một lần:** bỏ tên, con số và chú thích đi mà file chính của ý trùng một file của ý đã có chữ ĐẠT/KHÔNG, hoặc ngược lại ⇒ từ chối. Trùng từ 80 % lệnh sân
  tập (cùng ngày, cùng chiều) với một ý khác ⇒ máy nói rõ trong hồ sơ để người duyệt quyết.
- **Phiên chưa đủ lịch sử** mà ý xin thì máy không hỏi ý, ở sân tập lẫn phòng thi: trong kỳ thi chỉ quãng sau chỗ thiếu dữ liệu 04–09/2023 mới như thế, nên số phiên
  lịch sử có được sẽ nói ra ý đang ở đúng ngày nào. Ở sân tập các phiên đó không tính vào số phiên. Bước chạy thử và bot live phải làm giống vậy.
- **Kho nến tải dở** ⇒ từ chối cả ở sân tập lẫn phòng thi: phiên có nến mà đứt trước 14:25, hoặc lúc đổi hợp đồng chỉ một trong hai chuỗi có nến nên không đo được chênh
  giá. Đếm trên nhãn giờ của kho thật (không đọc giá, 23/12/2026): kho tải đủ không có chỗ nào như vậy; sáu lần đổi hợp đồng không đo được đều nằm trong quãng
  04–09/2023 mà nguồn không có nến của cả hai chuỗi.
- **Hai máy, nhiều nhánh:** mỗi bản đăng ký ghi lại các bản khác cùng số mà nó thấy trên GitHub, kể cả lời duyệt của chúng, tức là các bản nó thay. Trước khi duyệt và
  trước khi khoá, trên GitHub có bản cùng số hay lời duyệt của một bản khác mà bản ở đây chưa thấy ⇒ từ chối (trừ bản chưa ai duyệt ở một nhánh đã gộp vào đây). Bản nào
  thay bản nào thì xem chỗ ghi đó, không xem giờ, vì đồng hồ hai máy có thể lệch nhau.
- **Đổi code, cấu hình, lịch nghỉ hoặc bản kê nến sau khi đăng ký** ⇒ hồ sơ hết hiệu lực: `approve` và `run` đều từ chối cho tới khi đăng ký lại (miễn phí).

Lúc thi:
- **Trước khi khoá** máy diễn tập trọn đường chấm trên nến giả hai lượt; khác nhau, lỗi, hoặc dưới 20 lệnh trên hơn năm năm nến giả ⇒ từ chối. Kho nến phải vừa được đối
  chiếu với bản kê (`bars check`) và chưa đổi từ đó; máy so tên, cỡ và giờ ghi của file, không mở file.
- **Kết quả luôn ra ở một mốc giờ định trước** (bội của khung ≥ 10 phút, tính từ lượt diễn tập): chấm xong nhanh hay chậm cũng làm lộ ý trượt vì sao.
- **Lỗi lúc chấm:** code của ý hỏng trên nến thật ⇒ KHÔNG, không nói là do lỗi. Kho nến hỏng hoặc máy chấm hỏng ⇒ chưa chấm xong, không phải KHÔNG; lượt đã khoá vẫn
  tính. Phải sửa máy chấm sau khi khoá thì hỏi người dùng trước; ý đó đăng ký lại bằng số mới và mất thêm một lượt.
- **Chỉ máy của người dùng thi được:** phiên AI trên cloud không đẩy được tag.

Khác:
- #15 đã đóng, hàng rào ngày không có mục đích cho nó ⇒ không chạy lại được trên nhánh này.
- **Chưa quyết, hỏi người dùng khi tới lúc:** (a) chấm nhận định sáng (đăng ký 16/11/2026, phiên thứ 60 khoảng 22/02/2027) cần nhãn của các phiên trong khoảng
  15/10/2026 → 31/03/2027, mà luật trên chỉ cho #12, P1 và kiểm toán chi phí đọc; (b) ý ĐẠT trước 31/03/2027 có được chạy thử trên các phiên đó không.

**Làm rõ khi viết bước chạy thử trên phiên mới** (24/12/2026, trước ý đầu tiên; không đổi con số nào đã duyệt, không phải lần thử, `n_trials` giữ 15). Code:
`backtest/exam/forward.py`, `backtest/exam/ledger.py`; hướng dẫn: `docs/chay_thu.md`.

- **Hai loại ý bỏ qua phòng thi** nay đăng ký được: câu "“có” ⇒ máy từ chối đăng ký" ở phần trên hết hiệu lực. Ý loại này vẫn đo ở sân tập, vẫn cần người dùng duyệt, vẫn thêm
  một dòng lần thử và trừ một lượt trong quỹ; khác ở chỗ `run` từ chối nó và nó đi thẳng bước chạy thử.
- **Báo động giả của ý loại này** đo bằng chính phép thử mà nó sẽ gặp (ba lần nhìn, mỗi lần 0,1/39/3), không bằng phép thử của phòng thi; ngưỡng vẫn 1,5 lần mức định. Vì sao: ba
  lần nhìn có ít phiên hơn nên dễ bị kiểu "thắng nhỏ, hiếm khi thua to" đánh lừa hơn nhiều. Mô phỏng ý không lợi thế có lệnh ở 28–100 % số phiên: chốt lời bằng nửa stop được xác
  nhận oan 1,9–2,7 lần mức định (phòng thi 0,9–1,3), chốt lời 0,7 / stop 14 là 20–98 lần (phòng thi 4–11), khuôn chung (có stop, ra theo giờ, không chốt lời) 0,5–0,6 lần.
- **Đếm phiên nào:** chỉ phiên ý đã được hỏi, kể cả phiên 0 lệnh và ngày đáo hạn. Phiên thiếu nến, phiên chưa đủ lịch sử mà ý khai là cần, và phiên không tính được ADR10 (vừa
  thiếu nến từ 4 phiên liền trở lên) thì ghi riêng, không đếm vào 120 / 240 / 480.
- **Sổ ở đâu:** `forward/<mã>.jsonl` trên nhánh `claude/ssi-bar-archive`, cạnh kho nến; máy tự ghi thẳng lên GitHub, chỉ nối thêm. Bản nào lên đó trước là bản đúng: sửa, xoá hay
  chèn dòng về sau thì lần chạy kế tiếp thấy, dừng ý đó và nêu cách trả bản đúng về. Dòng đầu kéo theo commit chứa code đã khoá, nên nhánh code bị xoá thì code đó vẫn còn.
- **Bắt đầu từ đâu:** phiên giao dịch đầu tiên sau hôm ghi dòng đầu và sau phiên mới nhất đã lưu. Trước đó code đã khoá phải nằm trên GitHub (tag của phòng thi, hoặc lời duyệt với
  ý không vào phòng thi).
- **Có dòng đầu rồi** thì số, luật và lượt trong quỹ của ý coi như đã dùng, y như ý đã khoá để thi: không đăng ký, duyệt hay thi lại số đó hoặc luật đó được nữa. Riêng ý bỏ qua phòng
  thi mà CODE HỎNG thì luật đó được đăng ký lại bằng số mới, mất thêm một lượt, vì chưa ai biết nó lãi hay lỗ.
- **Các phiên 15/10/2026 → 31/03/2027:** câu (b) ngay trên đây chưa quyết, và dòng đầu đã ghi thì không dời được, nên máy không quyết thay: ý vào bước này trước ngày 31/03/2027 thì
  máy chưa ghi gì mà bảo hỏi người dùng. Không cho, hoặc chưa trả lời ⇒ đếm từ 01/04/2027, các phiên kia cũng không dùng để nạp lịch sử, nên mươi phiên đầu ghi "chưa đủ lịch sử".
- **Nến** là bản đầu tiên của mỗi file được lưu sau khi phiên đó xong (từ 15:00) ở nhánh `claude/ssi-bar-archive`. Phiên mà hợp đồng đang giao dịch hoặc hợp đồng tháng gần nhất thiếu
  file, đứt nến trước 14:25, hay có lỗ từ 60 phút giao dịch ⇒ "thiếu dữ liệu".
- **Mỗi lần nhìn** tính p trên mọi NGÀY có lệnh từ phiên đầu tới lần nhìn đó, cùng phép lật dấu như phòng thi (các ngày dính nhau thì thêm lật khối 5 ngày). Đạt một lần là
  XÁC NHẬN và đóng sổ; hết ba lần không đạt là KHÔNG XÁC NHẬN. Hai điều kiện thêm của phòng thi (tổng từ 2022 dương, 28 % số phiên có lệnh) không áp dụng ở đây.
- **Luật nào:** α, ba mốc nhìn, máy chấm, phí và cấu hình đều theo commit đã khoá, kể cả khi bản mới nhất đã đổi. Chỉ lịch nghỉ lấy bản mới nhất, và chỉ cho các phiên chưa ghi:
  phiên đã ghi thì chính sổ nói ngày nào là phiên. Năm nào chưa khai đủ ngày nghỉ (dưới 9 ngày thường) thì chưa ghi dòng nào của năm đó.
- **Code của ý báo lỗi khi gặp giá thật** ⇒ đóng sổ ("CODE HỎNG"), không sửa rồi chạy tiếp.
- **Được nói gì:** ở ba lần nhìn thì in và lưu p, tổng lãi ròng và số lệnh. Giữa các lần đó chỉ có số phiên, số lệnh và lỗi dữ liệu; tiến trình chấm cũng không đưa lãi lỗ ra ngoài.
- **Thêm sau vòng soát cùng ngày** (vẫn trước ý đầu tiên): (1) chỉ những gì máy tự ghi mới là sổ; dòng thêm bằng tay, kể cả một dòng "thiếu dữ liệu" trông hợp lệ, hay sổ chép sang
  số khác thì máy dừng và báo. (2) Bỏ một phiên không còn nến thì phải gõ kèm đúng ngày đó, nên không bỏ nhầm phiên khác. (3) Với ý không phải thi, dòng đầu kéo theo một bản
  chép của code đã khoá, không dính lịch sử nhánh code; ý đã thi thì tag của khoá giữ code. Nhờ vậy nhánh lưu nến không bao giờ gộp được vào nhánh code. (4) Từ tối 31/03/2027 ý
  mới bắt đầu đếm, và đếm từ phiên kế tiếp sau hôm gõ lệnh: gõ đúng tối đó thì từ 01/04/2027, gõ muộn thì muộn theo. (5) GitHub mất nhánh lưu nến thì mọi lệnh về sổ ý đều dừng.
