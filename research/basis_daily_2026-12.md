# Basis VN30F1M theo ngày — đo mô tả trước khi đăng ký chiến lược nhiều ngày (03/12/2026)

Không phải lần thử; `n_trials` giữ 13. Cố ý KHÔNG tính lợi suất có điều kiện theo tín hiệu, vì đó chính là kiểm định và
phải đăng ký trước.

- **Lệnh:** `python scripts/import_basis_daily.py` rồi `python -m backtest.basis_study`.
- **Dữ liệu:**
  - VN30F1M/F2M ngày: Entrade/DNSE, từ 13/08/2018. Đối chiếu với nến phút SSI: 264/265 ngày khớp, ngày còn lại lệch
    0,2 điểm.
  - VN30: CafeF. Đối chiếu Entrade: 79 ngày lệch, cả hai nguồn đều có ngày sai (CafeF 18/12/2025 = 118,75; Entrade
    2020 lệch tới 16 điểm, Finhay khớp CafeF).
  - Ngày lệch > 0,5 điểm hoặc |basis| > 3 % ⇒ loại (74 ngày).
  - Trước 05/2020 chỉ có một nguồn chỉ số ⇒ lỗi nhỏ vài điểm có thể còn sót.

## Kết quả

| Năm | Phiên | b TB (bp) | b trung vị (bp) | độ lệch b (bp) | % ngày âm | P10 (điểm) | P90 (điểm) |
|---|---|---|---|---|---|---|---|
| 2018 | 98 | -32 | -34 | 53 | 70% | -9.7 | +3.0 |
| 2019 | 243 | -23 | -12 | 81 | 60% | -13.3 | +6.0 |
| 2020 | 188 | -32 | -10 | 89 | 59% | -14.0 | +5.7 |
| 2021 | 246 | +3 | +1 | 60 | 49% | -7.3 | +6.7 |
| 2022 | 233 | -40 | -38 | 56 | 78% | -13.4 | +3.5 |
| 2023 | 247 | -25 | -24 | 31 | 77% | -7.5 | +1.7 |
| 2024 | 249 | +4 | +4 | 33 | 45% | -5.1 | +5.6 |
| 2025 | 241 | -19 | -14 | 38 | 70% | -10.3 | +3.1 |
| 2026 | 223 | +5 | +7 | 30 | 40% | -5.9 | +6.5 |

| Phiên tới đáo hạn | Phiên | basis TB (điểm) | \|basis\| TB (điểm) | b TB (bp) |
|---|---|---|---|---|
| 0–0 | 95 | -0.54 | 2.52 | -5 |
| 1–5 | 484 | -0.84 | 3.72 | -11 |
| 6–10 | 475 | -1.97 | 5.30 | -17 |
| 11–15 | 466 | -2.33 | 5.25 | -22 |
| 16–25 | 448 | -1.99 | 5.46 | -17 |

Ngày đáo hạn: 95 ngày, basis TB -0.54 điểm, lớn nhất |9.57| điểm.
AR(1) của b trong cùng hợp đồng: φ = 0.684, nửa đời ≈ 1.8 phiên.
Tỷ lệ ngày: b>0 40%, b>+0.5% 7%, b<-0.5% 21%, b<-1% 7%

Giữ tới đáo hạn, KHÔNG phòng hộ: phần basis thu được so với nhiễu chỉ số
| Phiên tới đáo hạn | Phiên | capture TB (điểm) | \|capture\| TB | độ lệch S_T − S_t (điểm) | tỷ lệ |
|---|---|---|---|---|---|
| 1–5 | 462 | +0.71 | 3.67 | 26.8 | 0.137 |
| 6–10 | 449 | +1.78 | 5.21 | 50.2 | 0.104 |
| 11–15 | 444 | +2.22 | 5.21 | 64.3 | 0.081 |
| 16–25 | 434 | +1.90 | 5.45 | 72.5 | 0.075 |

Chênh F2M − F1M (chi phí roll), phiên trước đáo hạn: TB -1.13 điểm, trung vị -1.00, n = 95.

## Đọc kết quả

1. **Basis nhỏ và nhiễu.**
   - Trung bình −1 đến −2 điểm; |basis| điển hình ~5 điểm (~0,3 %).
   - AR(1) trong cùng hợp đồng φ ≈ 0,68 ⇒ nửa đời ~2 phiên: phần lớn dao động ngày là nhiễu đóng cửa, không phải lệch
     kéo dài.
   - Có năm basis âm rõ (2022: −40 bp TB; 2023: −25 bp), có năm quanh 0 hoặc dương (2021, 2024, 2026).
2. **Giữ F1M tới đáo hạn, không phòng hộ: basis bị rủi ro chỉ số nuốt.**
   - Từ 16–25 phiên trước đáo hạn: phần basis thu được TB +1,9 điểm, trong khi độ lệch chuẩn của S_T − S_t là 72,5 điểm.
   - Mỗi tháng ≈ 0,026 độ lệch ⇒ **Sharpe năm ≈ 0,09** (chưa phí).
   - Kể cả biết trước dấu basis mỗi tháng (giới hạn trên không thể đạt): 5,45 / 72,5 × √12 ≈ **0,26**.
3. **Lực thống kê — giới hạn cấu trúc, không phải kết quả dò.**
   - 8,3 năm dữ liệu, z ≈ 2,66 (α = 0,1/14 nếu là lần thử #14) ⇒ cần Sharpe ≥ 2,66/√8,3 ≈ **0,92**.
   - Giới hạn trên 0,26 thấp hơn ~3,5 lần ⇒ **chiến lược "mua F1M khi basis sâu, giữ tới đáo hạn" không thể kiểm được
     và không đáng làm.**
   - Lợi nhuận của một chiến lược như vậy gần như hoàn toàn là beta chỉ số (giữ VN30 qua đêm), không phải basis.
4. **Cơ chế còn lại cần chân cổ phiếu/ETF** (chỉ ghi nhận, chưa đề xuất):
   - Giá trị hợp lý F − S ≈ S·(r − q)·τ. Với r ~4–5 %/năm, q ~2–3 %/năm, τ ≈ 1 tháng ⇒ khoảng +2–3 điểm. Basis
     quan sát TB khoảng −2 điểm ⇒ F1M rẻ hơn hợp lý ~0,3 %/tháng (❓ cần lãi suất và lịch cổ tức thật để tính đúng).
   - Không bán khống cổ phiếu được ⇒ không chốt được chênh lệch thuần.
   - Người **đã nắm giữ** VN30 (ETF/cổ phiếu) có thể "thay" bằng F1M + tiền gửi khi F rẻ (tăng cường chỉ số). Đây là
     danh mục dài hạn có chân ETF, ngoài phạm vi bot VN30F hiện tại ⇒ cần người dùng quyết định phạm vi trước.
   - Basis > +0,5 % (F đắt) chỉ 7 % số ngày; chiều mua ETF + bán F khi đó cũng cần chân ETF.
