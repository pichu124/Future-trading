# Tổng quan tài liệu sâu — 03/12/2026 (chỉ đọc, không phải lần thử; `n_trials` giữ 12)

Năm hướng đọc song song. Đọc toàn văn trên arXiv; tạp chí/SSRN chỉ đọc được tóm tắt hoặc nguồn thứ cấp (mạng chặn
SSRN/NBER/RePEc). Mọi con số dưới đây quy đổi về điểm VN30F với 1 bp ≈ 0,18 điểm, chi phí khứ hồi 0,87 điểm ≈ 4,9 bp.
✔ = đã kiểm trong toàn văn; (tt) = chỉ tóm tắt / thứ cấp.

## Kết luận chung

Không tìm thấy giả thuyết nào cho VN30F đồng thời (a) chưa nằm trong 12 lần thử đã trượt, (b) có độ lớn ≥ ~2 điểm/lượt
có cơ sở, (c) kiểm được với ~100 ngày dữ liệu. Các hiệu ứng trong ngày còn sống ở hợp đồng chỉ số thanh khoản chỉ
~1–3 bp/lượt (0,2–0,5 điểm) trước phí, và hầu hết suy giảm sau khi công bố. Phần có lãi sau phí chỉ thấy ở thang
giây (HFT, đặt máy cạnh sàn).

## Hướng A — Việt Nam và hợp đồng chỉ số nhiều nhà đầu tư cá nhân

- arXiv gần như không có bài vi cấu trúc VN30F/HOSE.
- 1710.07470 ✔ — CSI300 15–60 giây, 279 luật kỹ thuật + Step-SPA. Tốt nhất ~0,2 điểm VN30F gộp; trừ phí thì không còn.
- 2501.03171 ✔ — lead-lag giữa các kỳ hạn của hợp đồng chỉ số Trung Quốc. Có OOS, ~0,2 điểm VN30F/lượt sau phí, nhưng ở
  thang vài giây.
- 2505.17388 ✔ — OFI CSI300: R² ngoài mẫu 2 % ở 1 giây, 0,03 % ở 2 phút ⇒ khớp với #10 trượt.
- 1003.0168 ✔ (gốc của P2) — 163 sự kiện, cổ phiếu Thâm Quyến 2003, không kiểm định, không phí.

## Hướng B — Hợp đồng ↔ chỉ số cơ sở, quy luật theo giờ

- 1111.7103 ✔ — hợp đồng CAC40 dẫn cổ phiếu ~0,6 giây. Dự báo đúng 60 % nhưng −2,7 bp/lượt sau spread.
- 2501.03171 ✔ — bên dẫn tự gánh 12–35 % phần đóng độ lệch; phần còn lại do bên trễ đuổi theo.
- 2605.04004 ✔ — MNQ 5 phút: 14/14 họ tín hiệu trượt sau chi phí. Ngày có tin vĩ mô: không có drift sau 6 nến đầu.
- 2611.09286 ✔ — đảo chiều cuối ngày (đăng ký trước): ~0 trong 2020–22. Trên toàn chỉ số 0,74 bp (t 0,55).
- 1005.3535 ✔ — chu kỳ nửa giờ (Heston–Korajczyk–Sadka): ~3 bp, nhỏ hơn spread.
- 2508.06788 ✔ — E-mini quanh giờ có tin: cú sốc tiêu tan trong ~1 giây.
- 2611.12141 ✔ — 0/160 cấu hình thắng dự báo "không đổi" ở 5–120 phút. RankIC trong ngày của luật quay về trung bình
  ~95 % là sản phẩm cơ học dưới bước ngẫu nhiên (cùng lỗi ta đã gặp và sửa ngày 27/11).

**Hệ quả cho #12 (đăng ký giữ nguyên):**
- Kịch bản cơ sở theo tài liệu là độ lệch D đóng lại chủ yếu vì chỉ số đuổi theo hợp đồng; hợp đồng không quay đầu.
- VN30 càng nghiêng về kịch bản này: chỉ số cập nhật rời rạc, kinh doanh chênh lệch với rổ cổ phiếu yếu (khó bán khống,
  T+2).
- Ước lượng lạc quan: 0,10 ADR × 12–35 % ≈ 0,4–1,2 điểm gộp, dưới ngưỡng phát hiện ~2 điểm.
- ⇒ Dự đoán hợp lý nhất cho #12 là "KHÔNG CÓ TÍN HIỆU".

## Hướng C — Khớp lệnh, sổ lệnh

- 1512.03492 ✔ — mất cân bằng hàng chờ: ở |I| = 1/3, xác suất đoán đúng hướng mid kế tiếp ~0,66–0,73 với mã có bước giá
  lớn. Chia 80/20 ngẫu nhiên, không phí. Tín hiệu mạnh nhất khi spread = 1 bước.
- 1011.6402 ✔ — OFI giải thích biến động giá CÙNG lúc (R² 65 %), không phải dự báo.
- 2502.18625 ✔ — lệnh thật trên Binance:
  - xác suất khớp 30 % → > 90 % tuỳ hàng chờ;
  - lệnh ở cuối hàng bị chạy ngược −0,8 đến −1,2 bp sau 1 giây;
  - chiến lược taker theo mất cân bằng: +1 bp trước phí, −2 bp sau phí.
- 1610.00261 ✔ — HFT chỉ chịu khớp lệnh giới hạn khi I bất lợi khoảng −0,3; môi giới chịu tới −0,55 ⇒ bị chạy ngược nhiều hơn.
- 2307.04863 ✔ — chọn "lệnh giới hạn hay khớp ngay" ngoài mẫu: F1 0,30.

**Hệ quả cho P1 (đăng ký giữ nguyên):**
- Logic ngưỡng đúng hướng, nhưng chưa bài nào kiểm đúng quy tắc của ta.
- Độ lớn hợp lý: |Δ| ≲ 0,01–0,015 điểm/chiều tính trung bình mọi lệnh ⇒ với 20 phiên, khả năng cao là "GIỮ LỆNH GIỚI HẠN".
- Bẫy khi đọc kết quả:
  - spread trung bình VN30F ~1,9 bước, tức không hẳn là "bước giá lớn" ⇒ nên xem riêng lúc spread 1 bước;
  - độ sâu trung vị chỉ 3 HĐ nên I rời rạc;
  - chỉ dùng mức giá 1;
  - độ trễ và báo giá nhấp nháy;
  - mô hình hàng chờ bi quan về tỉ lệ khớp nhưng lạc quan về chất lượng khớp.
- Trần cải thiện khớp lệnh tổng cộng ~0,03–0,04 điểm/chiều, so với phí cố định 0,233 điểm/chiều.

## Hướng D — Bốn mươi năm nghiên cứu quant (≈1985 → nay)

| Hiệu ứng | Độ lớn (VN30F) | Tình trạng |
|---|---|---|
| Đà nửa giờ cuối (Gao–Han–Li–Zhou 2018) (tt) | ~2,6 bp/ngày ≈ 0,47 điểm | Rosa 2022: tắt ngoài mẫu, yếu sau 2013; châu Á yếu, Úc không có |
| Đà do phòng hộ gamma (Baltussen+ 2021) (tt) | — | Cần dealer quyền chọn / ETF đòn bẩy bị short gamma — VN chưa có quyền chọn VN30 ❓ |
| Chu kỳ nửa giờ (HKS 2010) ✔ | ~3 bp | Nhỏ hơn spread |
| Luật kỹ thuật (BLL 1992) (tt) | — | Chết sau 1986–90 khi kiểm soát dò dữ liệu (STW 1999, Bajgrowicz–Scaillet 2012) |
| Đảo chiều ngắn hạn (Lehmann, Lo–MacKinlay 1990) (tt) | theo tuần | Lợi nhuận giảm từ 1995 (Khandani–Lo) |
| Suy giảm sau công bố (McLean–Pontiff 2016) (tt) | — | Mất khoảng một nửa |
| Day trader cá nhân Đài Loan / TAIFEX / Brazil (tt) | — | < 1 % thắng ổn định; 97 % lỗ; lỗ cả trước phí |

- **Đà cuối phiên (#9) trượt là điều tài liệu đã báo trước.** Lãi gộp ≈ ρ·σ₃₀·√(2/π) ≈ 0,8–1,2 điểm với R² 1,6–3,8 %.
  Muốn đạt 2 điểm cần R² ≈ 11 %, chưa có tài liệu nào báo cáo mức đó.
- **Bài học:**
  - hiệu ứng đã công bố chỉ còn ≤ 50 %;
  - hiệu ứng bền đều có dòng tiền cơ học đứng sau;
  - thị trường nhiều nhà đầu tư cá nhân không có nghĩa là bot cá nhân thắng;
  - khả năng dự báo dồn vào điều kiện cực trị ⇒ N nhỏ ⇒ không kiểm được.
- **Hai ý tưởng có lý do cơ học, CHƯA đủ điều kiện:**
  - Hội tụ basis trong ngày đáo hạn. Cần xác minh quy tắc giá thanh toán cuối cùng của HNX ❓. Chỉ ~12 sự kiện/năm, và
    trái luật không giao dịch ngày đáo hạn.
  - Đà cuối phiên chỉ ở ngày biến động lớn. Là lần thử mới của họ ý tưởng đã trượt; chỉ ~30 sự kiện/100 ngày.

## Hướng E — Phương pháp

- **Lỗ hổng:** mỗi phép thử dùng 0,1 / `n_trials` tại thời điểm thử. Cộng dồn các phép đã chạy:
  - #1–#5: 5 × 0,1/5;
  - #6: 0,1/6;
  - #7, #9: 2 × 0,1/9;
  - #10, #11: 2 × 0,1/12;
  - tổng ≈ 0,155, cộng #12 ≈ 0,163.
  - ⇒ xác suất có ít nhất một báo động giả trong cả chương trình là ~16 %, không phải 10 %.
  - Chưa ảnh hưởng gì vì chưa phép nào qua.
- **Nhìn kết quả nhiều lần:** α 0,0083 nhìn 5 lần ⇒ 2,4 %; 10 lần ⇒ 3,1 % (mô phỏng của hướng E).
- **Sai số Monte Carlo của p:** với `mc_sims` = 1.000, sai số chuẩn tại 0,0083 là ~0,003 (~35 % tương đối).
- **Giữ:** Bonferroni (FWER) thay vì FDR; sign-flip trên điểm ngày; cổng lực; IS → OOS đúng một lần; giai đoạn đo tín hiệu.
  Không thêm Deflated Sharpe / PBO (không có quét tham số).
- **Năm luật đề xuất:** xem `research/log.md`, mục 03/12/2026 "Tổng quan tài liệu sâu". Đã duyệt, CÓ HIỆU LỰC từ 03/12/2026 (mục "Luật phương pháp 03/12/2026").

## Vòng 2 (03/12/2026) — rà có hệ thống qua OpenAlex (chỉ đọc; `n_trials` giữ 12)

**Vì sao vòng 1 chỉ có ~45 bài:** khi đó mạng chỉ cho vào arXiv. Vòng 2 mở thêm OpenAlex (có tóm tắt cả bài tạp chí / SSRN)
và một số kho bài mở.

**Quy trình:**
- 40 truy vấn ⇒ **5.517 bài**, trong đó 4.684 có tóm tắt.
- Lọc từ khoá intraday / vi cấu trúc ⇒ **1.067 bài**, phân bố: 1980s 6, 1990s 44, 2000s 140, 2010s 437, 2020s 440.
- 4 agent đọc hết 1.067 tóm tắt ⇒ 168 bài có nhãn: A 95 (hiệu ứng có thể giao dịch), B 62 (phản bác / chết sau phí),
  C 11 (phương pháp). Không bài A nào nêu độ lớn ≥ 2 điểm/lượt ngay trong tóm tắt.
- 14 bài mạnh nhất được đọc toàn văn (✔) hoặc chỉ tóm tắt (tt), vì ScienceDirect, doi.org, SSRN vẫn chặn.
- Danh mục: `research/papers_intraday_2026-12.csv`.

| Bài | Kết luận | Lý do chính |
|---|---|---|
| Hiệu ứng đáo hạn VN30F (IJFS 2022) ✔ | LOẠI | 35 kỳ, dữ liệu ngày. −0,13 % chỉ có ý nghĩa trong EGARCH; OLS −0,045 % (t −0,43); so với thứ Năm thường vốn đã −8 bp. Giá thanh toán khi đó = một giá ATC, nay là trung bình 30 phút cắt cực trị ⇒ cơ chế cũ không còn |
| EURO STOXX 50 ngày đáo hạn (tt) | LOẠI | Không có độ lớn; ~12 sự kiện/năm; trái luật không giao dịch ngày đáo hạn |
| Cushing–Madhavan, chi phí lệnh đóng cửa (tt) | LOẠI | VN không công bố mất cân bằng ATC |
| Ấn Độ, đấu giá đóng cửa (tt) | LOẠI | 25 ngày; theo từng mã; ở mức chỉ số trùng #7 |
| Drift burst (Christensen–Oomen–Renò) ✔ | LOẠI | ES: hồi +8 bp (≈ 1,4 điểm) sau burst âm, −5,4 bp sau burst dương, mid-quote, không phí. Cùng bản chất P2 (đã trượt lực). Nhóm con 13–17 bp được chọn sau khi xem |
| Osler, stop-loss ở số tròn ✔ | LOẠI làm tín hiệu | Chênh 0,3–1,3 bp ≈ 0,06–0,2 điểm; nhóm "xuyên" xác định bằng giá tương lai. Chỉ dùng cho đặt stop: không đặt ngay sau mức x0/x5 |
| Nam châm biên giá (Thái), BM&F (Brazil), Das 2026 ✔/tt | LOẠI | 12 tháng gần nhất VN30 chỉ 1 ngày dao động ≥ 5 % (09/03/2026, đáy −6,87 %) ⇒ không đủ sự kiện |
| Độ rộng tăng/giảm đầu phiên (Zhang–Lin–Zhang) (tt) | THEO DÕI, ưu tiên thấp | TQ: mua–bán 14,45 bp/ngày ≈ 2,6 điểm trước phí, không phí, không trên HĐ. Cần tự ghi độ rộng VN30 theo phút ~6 tháng; 30 mã ⇒ thô |
| S&P 500 đêm trước → futures Nikkei (tt) | THEO DÕI, ưu tiên thấp | Phần 30 phút đầu ở VN ≈ #6 (lấp gap). Phần "theo S&P ở 30 phút cuối" là biến mới, kiểm được trên nến 1 phút sẵn có. Chưa có độ lớn |
| T+1 Trung Quốc (Qiao–Dam) (tt) | LOẠI | Hiệu ứng ở giá mở cổ phiếu; phần còn lại thuộc basis (#8/#12) |
| Feedback trading, nhà đầu tư cá nhân trên phái sinh (tt) | LOẠI | Không có tín hiệu; chỉ xác nhận nhà đầu tư cá nhân lỗ vì spread / thời điểm |

**Kết luận vòng 2:** vẫn không có giả thuyết đủ điều kiện. Ứng viên duy nhất kiểm được ngay là "S&P 500 đêm trước → VN30F
14:00–14:25", nhưng chưa có độ lớn. Nếu muốn thử thì là lần thử #13: phải đăng ký trước, qua cổng lực, và theo
luật 03/12/2026. Chưa đề xuất đăng ký.
