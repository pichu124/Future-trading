# Ý tưởng VN30F giữ nhiều ngày — sàng lọc khả thi (09/12/2026)

Chỉ đọc tài liệu và tính lực thống kê. **Không phải lần thử; `n_trials` giữ 13.** Không tính lợi suất theo tín hiệu nào,
không xem dữ liệu đã lọc theo tín hiệu. Mục đích: chọn ứng viên đáng đăng ký cho module nhiều ngày (CLAUDE.md §5b),
sau khi ý basis bị loại (`research/basis_daily_2026-12.md`) và #13 dừng.

## 1. Cổng lực — điều kiện cần trước khi xét cơ chế

Nếu đăng ký, ý tưởng sẽ là lần thử #14 ⇒ luật 1: p × 14 < 0,1 ⇒ z ≈ 2,45 (một phía). Chiến lược theo ngày: t ≈ Sharpe năm × √năm.

| Dữ liệu | Số năm | Sharpe tối thiểu có thể đạt | Sharpe cho lực 80 % |
|---|---|---|---|
| VN30F1M (Entrade, từ 08/2018) | 8,3 | 0,85 | 1,14 |
| Chỉ số VN30 (từ 02/2012), giả lập HĐTL | 14,8 | 0,64 | 0,86 |
| VN-Index (từ 2000), giả lập HĐTL | 26 | 0,48 | 0,65 |

- **Giả lập HĐTL bằng chỉ số** cho chiến lược nhiều ngày: P&L ≈ lợi suất chỉ số − phí. Basis thêm nhiễu (|basis| điển hình
  ~5 điểm, nửa đời ~2 phiên) nhỏ so với biến động ngày của chỉ số (~15–20 điểm), nhưng phải báo kèm. VN-Index trước 2013
  khác hẳn (thị trường nhỏ, biên độ ±5 %, chưa có HĐTL) ⇒ chỉ dùng nếu bản đăng ký nêu trước cách xử lý.
- **Chi phí** khứ hồi 0,87 điểm ≈ 4,9 bp (phí DNSE + sở + VSDC + thuế ≈ 0,23 điểm/chiều trong `settings.yaml`, cộng trượt):
  - chiến lược lật chiều mỗi ngày (xác suất lật ~50 %) mất ~**0,32 Sharpe** chỉ vì phí;
  - giữ qua đêm thuần (mua ATC – bán ATO mỗi ngày) tốn ~**12 %/năm** ⇒ cần lợi suất qua đêm TB > 4,9 bp/ngày chỉ để hoà vốn.
- Tài liệu cho chiến lược một chỉ số thường chỉ Sharpe 0,2–0,5 (`research/other_markets_2026-12.md` §3) ⇒ chỉ ý tưởng
  có **cơ chế riêng của VN** và **nhiều lượt độc lập mỗi năm** mới có cơ hội qua cổng.
- Dù qua cổng lịch sử, luật 5 vẫn bắt buộc kiểm định xác nhận trên paper trước live.

## 2. Ứng viên

| # | Ý tưởng | Cơ chế | Bằng chứng | Lượt/năm | Đánh giá |
|---|---|---|---|---|---|
| A | **Dòng tiền khối ngoại** (HĐTL và/hoặc cổ phiếu VN30) → lợi suất 1–5 phiên sau | Khối ngoại có thông tin hơn / giao dịch ngược xu hướng; áp lực giá từ dòng tiền lớn | KOSPI200: khối ngoại có thông tin, giao dịch ngược đà (Kim–Ohk 2015, Ko 2012) — nhưng có bài thấy tổ chức trong nước mới là bên có thông tin (Ryu 2013); dòng tiền quỹ hưu trí NPS dự báo được lợi suất HĐ và chỉ số. VN: chưa thấy bài kiểm | ~250 | **Ứng viên 1** — tín hiệu hằng ngày, có cơ chế, có dữ liệu (HĐTL từ 2017 qua SSI theo từng mã; cổ phiếu có thể dài hơn ❓) |
| B | **Đảo chiều qua đêm sau phiên bán tháo** (mua ATC ngày giảm mạnh, thoát ATO/phiên sau) | Bên tạo lập/người mua cuối ngày đòi bù rủi ro tồn kho; bán giải chấp cuối phiên | Boyarchenko–Larsen–Whelan (RFS 2023): bán tháo ⇒ đảo chiều qua đêm dương, bền; sau phiên tăng yếu hơn nhiều. NY Fed 07/2026: hiệu ứng **biến mất** 2021–25 ở Mỹ | ~15–30 sự kiện | **Ứng viên 2** — chỉ một chiều, ít lượt ⇒ lực thấp. Liên quan #7 (đảo chiều qua ngày, vào 09:16, đã trượt): #7 bỏ qua đúng đoạn ATC → 09:16. Đã xem kết quả #7 ⇒ nhiễm một phần, phải ghi rõ |
| C | **Chu kỳ thanh toán T+2 / gọi ký quỹ** ("hàng về", "call margin") | Bán giải chấp sau phiên giảm sâu; bán khi cổ phiếu về tài khoản chiều T+2 | Báo chí 2022 mô tả vòng xoáy giải chấp (ngày 25/04/2022 −68 điểm); bài 2026 về cắt margin: cổ phiếu bị cắt kém ~5 % trong 30 phiên, không đảo chiều (cấp cổ phiếu, không phải chỉ số). Không có bài cấp chỉ số | ~15–30 sự kiện | **Theo dõi** — cơ chế VN rõ nhưng ít sự kiện, chế độ thanh toán đổi theo thời gian (năm chuyển sang T+2 ❓: có nguồn ghi 2016, có nguồn ghi 2018) |
| D | Tự tương quan ngày VN30F (theo hoặc ngược đà ngày) | Nhà đầu tư cá nhân, biên độ giá | Biên độ giá tạo tự tương quan giả ở cấp cổ phiếu (không giao dịch được); kiểm định VN lẫn lộn | ~250 | **Loại** — phí lật chiều ăn ~0,32 Sharpe; với 8,3 năm HĐTL cần \|ρ₁\| ≳ 0,07; #7/#9 (dạng trong ngày) đã trượt |
| E | Giữ qua đêm thuần mỗi ngày | Phần bù qua đêm | Mỹ ~3 bp/ngày và đang mất; Trung Quốc qua đêm âm | ~250 | **Loại** — phí ~12 %/năm |
| F | Lịch: thứ trong tuần, đầu tháng, trước Tết | Dòng tiền định kỳ | Hiệu ứng thứ trong tuần của VN30 **chỉ có trước khi có HĐTL** (Truong & Friday 2021) | 1–52 | **Loại** — lực quá thấp hoặc đã mất (trước Tết đang kiểm ở session cổ phiếu) |
| G | Tái cơ cấu ETF / kỳ review chỉ số (FTSE, MarketVector, Diamond, VN30) | Dòng tiền thụ động | Chỉ có báo cáo CTCK; tác động lên từng mã, không lên chỉ số | 4–8 | **Loại** cho HĐTL |
| H | Trend / momentum một chỉ số, quản lý biến động | Phần bù xu hướng | Sharpe 0,2–0,5 | 12 | **Loại** — dưới 0,65 kể cả với 26 năm |
| I | Tuần đáo hạn | Áp lực giá quanh giá thanh toán | Chủ yếu trong ngày đáo hạn | 12 | **Loại** |
| J | Quyền chọn VN30 (dự kiến 2027) | Phòng hộ gamma (Baltussen 2021) | — | — | **Theo dõi** khi niêm yết |

**Đọc thật lòng:** ngay cả ứng viên 1 cũng nhiều khả năng ra "chưa kết luận". Tài liệu Hàn Quốc không thống nhất về việc
khối ngoại có thông tin hay không, và phần dự báo được thường ngắn (trong ngày) hơn là nhiều ngày.

## 3. Đề xuất bước tiếp (chỉ kiểm cấu trúc, chưa phải lần thử)

1. **Kiểm dữ liệu cho ứng viên 1** (không tính lợi suất theo tín hiệu):
   - khối ngoại HĐTL theo ngày 2017–2026 từ SSI theo từng mã (`scripts/foreign_futures_position.py` đã có cách tải);
     đếm phiên thiếu;
   - mua/bán ròng khối ngoại cổ phiếu VN30/HOSE: nguồn nào, từ năm nào, giờ công bố (phải có trước ATO phiên sau).
2. **Đếm sự kiện cho ứng viên 2** (chỉ đếm số phiên VN30 giảm ≥ k·ADR10 theo năm, không xem phiên sau) ⇒ biết lực thật.
3. **Chọn tối đa MỘT ứng viên để đăng ký** (#14): bản đăng ký ghi trước dữ liệu, quy tắc, phí, điểm nhìn duy nhất, cổng lực.
   Chỉ khi đó mới dựng khung `multiday.*` + luật §5b (giá trị `null`, test trước).

## 4. Kết quả kiểm cấu trúc (09/12/2026, cùng ngày) — chỉ đếm dữ liệu, không xem lợi suất theo tín hiệu

Không phải lần thử; `n_trials` giữ 13. Dữ liệu tải về chỉ nằm trong scratchpad (chưa vào `data/`).

### Ứng viên 1 — dữ liệu khối ngoại

| Nguồn | Phạm vi | Độ đủ |
|---|---|---|
| SSI `marketdata_list_daily_stock_infor` theo từng mã HĐTL (cả mã cũ `VN30F2501`) | **chỉ 730 ngày gần nhất** (~12/2024 →) | đủ trong khoảng đó |
| CafeF `GDKhoiNgoai.ashx`, mã `VN30INDEX` (ngày dạng MM/DD/YYYY) | 06/02/2012 → nay | **đủ 02/2012 → 01/2019** (thiếu 2 phiên) và **08/2021 → nay** (2024 thiếu 10, 2025 thiếu 4); **thủng 02/2019 → 07/2021** (6 đoạn, 547 phiên thiếu) |
| CafeF mã `VNINDEX` (toàn HOSE) | 2007 → nay | cùng lỗ thủng 2019–2021 |
| CafeF theo từng mã cổ phiếu, 2019–2020 | — | số dòng/năm vô lý (HPG 562, VNM 1.702) ⇒ không dùng được nếu chưa làm sạch ❓ |
| Finhay `get_index_foreign_trading_history` VN30 | 28/05/2021 → nay (trước đó rỗng) | lấp được 06–07/2021 |
| CafeF HĐTL (`VN30F1M`, `VN30F1812`…) | — | không có dữ liệu |

- **Khối ngoại HĐTL chỉ có ~2 năm** ⇒ cần Sharpe ≥ 2,45/√2 ≈ 1,7: **không kiểm được bằng lịch sử**, chỉ có thể kiểm tiến về phía trước.
- **Khối ngoại cổ phiếu rổ VN30**: dùng được 02/2012 → 01/2019 (~7,0 năm) + 06/2021 → nay (~5,5 năm) ≈ **12,5 năm**
  ⇒ Sharpe tối thiểu **0,69**, lực 80 % cần **0,93** (cùng z ≈ 2,45).
- **Hai nguồn lệch nhau một chút:** 5 phiên đầu 01/2022, CafeF so với Finhay lệch 2–12 %, riêng 10/01/2022 khác dấu
  (+38 tỷ vs −12,6 tỷ; phiên ròng nhỏ). Nếu đăng ký phải chốt trước: mỗi đoạn dùng một nguồn, cách xử lý phiên thiếu.
- Giờ công bố: số khối ngoại cuối ngày có sau đóng cửa ⇒ tín hiệu ngày t, vào lệnh ATO phiên t+1 (đúng luật §6).

### Ứng viên 2 — số phiên bán tháo

Bán tháo = đóng t − đóng t−1 ≤ −k × ADR10 (ADR10 = TB (cao − thấp) 10 phiên trước, không gồm t). Chỉ đếm, không xem phiên sau.
Chỉ số VN30 02/2012 → 03/12/2026 (CafeF; bỏ 2 dòng hỏng 01/02/2021 và 18/12/2025):

| k | 2012 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | 25 | 2026 | Tổng | TB/năm |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0,5 | 49 | 54 | 52 | 64 | 54 | 40 | 61 | 48 | 40 | 42 | 63 | 55 | 43 | 37 | 72 | 774 | 50 |
| 0,75 | 26 | 31 | 38 | 35 | 43 | 22 | 36 | 33 | 28 | 29 | 50 | 39 | 31 | 24 | 52 | 517 | 34 |
| 1,0 | 17 | 24 | 23 | 19 | 19 | 13 | 24 | 17 | 22 | 18 | 31 | 24 | 23 | 14 | 40 | 328 | 21 |

- VN30F1M (08/2018 →): k = 1,0 ⇒ **204 sự kiện**. 2020 thiếu ~17 phiên trong dữ liệu Entrade.
- Đoạn qua đêm (ATC → ATO) chỉ đo được trên HĐTL từ 2018: giá mở của chỉ số VN30 (σ qua đêm 50 bp) gồm giá mở cũ của
  cổ phiếu, không phải giá giao dịch được (σ qua đêm của F1M là 66 bp).
- **Ngưỡng cho mỗi sự kiện**: Sharpe mỗi sự kiện ≥ 2,45/√n.
  - n = 204 (F1M, k = 1): ≥ 0,17 (lực 80 %: 0,23) ⇒ đảo chiều qua đêm TB phải ≥ **~16 bp** (lực 80 %: ~20 bp) sau
    khi cộng phí 4,9 bp. Giữ tới đóng cửa phiên sau (σ ~146 bp) ⇒ cần ~30 bp.
  - Sự kiện dồn cụm (2022, 2026) ⇒ cỡ mẫu hiệu dụng nhỏ hơn; luật 4 (khối 5 ngày) sẽ áp.

### Đọc kết quả

- **Ứng viên 1 khả thi về dữ liệu** với khối ngoại cổ phiếu VN30 (~12,5 năm, ~3.000 phiên), nhưng cần Sharpe ≥ 0,69, cao
  hơn mức tài liệu thường thấy cho tín hiệu dòng tiền ở thang nhiều ngày. Khối ngoại HĐTL thì không có lịch sử.
- **Ứng viên 2 khả thi về số sự kiện** (204 trên HĐTL) nếu đảo chiều qua đêm ≥ ~16–20 bp mỗi lần. Chưa có số liệu tham
  chiếu cho VN; bằng chứng ở Mỹ đã mất sau 2021.
- Cả hai vẫn có thể ra "chưa kết luận". Đăng ký tối đa một ứng viên (#14). Người dùng chọn.

## 5. Kết quả hai lần thử (09/12/2026) — đăng ký trước trong `research/log.md`, `n_trials` = 15

| Lần thử | Dữ liệu | Kết quả sau phí | p × 15 | Kết luận |
|---|---|---|---|---|
| #14 khối ngoại VN30 → phiên sau | 3.044 khoảng, 02/2012 → 11/2026 | +3,74 bp/khoảng, Sharpe năm 0,50 (nửa đầu 1,06, nửa sau 0,07) | 0,59 | KHÔNG CÓ TÍN HIỆU |
| #15 đảo chiều qua đêm sau bán tháo | 159 sự kiện, 08/2018 → 11/2026 | −1,11 điểm/lần (trước phí −0,24) | 1,0 | KHÔNG CÓ TÍN HIỆU |

- #14: lợi thế (nếu có) nằm ở giai đoạn trước khi có HĐTL và gần như đã mất; trên VN30F1M 2018–2026 Sharpe 0,34 (mô tả).
- #15: không có đảo chiều qua đêm kể cả trước phí.
- Chưa có chiến lược nhiều ngày nào ⇒ chưa dựng khung `multiday.*` (§3 bước 3 không kích hoạt). Còn lại để theo dõi:
  chu kỳ T+2 / giải chấp, quyền chọn VN30 (2027).

## Nguồn

- Boyarchenko, Larsen, Whelan — The Overnight Drift, RFS 36(9), 2023: https://www.newyorkfed.org/research/staff_reports/sr917
- NY Fed Liberty Street, 07/2026 — The Disappearing Overnight Drift: https://libertystreeteconomics.newyorkfed.org/2026/07/the-disappearing-overnight-drift/
- Private Information and Trading Behavior — KOSPI200 (JDQS 23(2)): https://www.emerald.com/jdqs/article/23/2/207/199998/Private-Information-and-Trading-Behavior-KOSPI200
- NPS futures trading, KOSPI200 (JDQS 2021): https://www.emerald.com/insight/content/doi/10.1108/JDQS-02-2021-0004/full/html
- Truong & Friday 2021 — day-of-week VN30 (IJFS 9(3):43): https://mdpi.com/2227-7072/9/3/43
- Margin cuts, HOSE (2026): https://link.springer.com/article/10.1007/s12197-026-09773-x
- Overreaction HOSE (IJFS 11(2):58): https://www.mdpi.com/2227-7072/11/2/58
- Vòng xoáy giải chấp 2022: https://theinvestor.vn/market-dives-in-historic-crash-d235.html ; https://en.vietstock.vn/2023/01/outstanding-loan-falls-sharply-in-q4-36-500054.htm
- Rebalancing ETF (báo cáo CTCK): https://vir.com.vn/etf-rebalancing-set-to-drive-stock-flows-ahead-of-ftse-geis-changes-161027.html
- Biên độ giá và tự tương quan (VN): https://mikenguyen13.github.io/tidy_finance_vn/55_price_limits_and_volatility.html
