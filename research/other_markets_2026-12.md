# Mở rộng nghiên cứu: phái sinh ngoài intraday, vàng, dầu, tiền tệ (03/12/2026)

Chỉ đọc. Không phải lần thử; `n_trials` giữ 12. Không có dòng code nào thay đổi.

⚠️ **CLAUDE.md §1 hiện ghi "intraday, không giữ vị thế qua đêm".** Mọi hướng giữ qua đêm dưới đây chỉ là nghiên cứu. Muốn đăng ký
lần thử hay viết code cho nó thì người dùng phải quyết định sửa CLAUDE.md trước.

## 1. Kênh hợp pháp cho cá nhân ở VN (chi tiết và nguồn: `research/legal_channels_2026-12.md`)

Các trang chính thức (vsd, hnx, mxv, sbv, thuvienphapluat) đều chặn máy cloud. Số liệu bên dưới lấy từ đoạn trích tìm kiếm, nên phải
**kiểm lại trước khi dựa vào** (❓).

| Thị trường | Hợp pháp | API cho cá nhân | Ghi chú |
|---|---|---|---|
| VN30F giữ qua đêm | ✅ | ✅ DNSE / SSI / TCBS (đang làm adapter) | IM VSDC 17 % (CTCK 18–24 %). Phí vị thế qua đêm ~2.550 đ/HĐ/ngày ❓. Một phiên chạm biên ±7 % ≈ mất 41 % IM. Gap qua đêm không stop nào chặn được |
| VN100F | ✅ từ 10/2025 ❓ | như trên ❓ | ~350 HĐ/phiên ⇒ quá mỏng |
| HĐTL trái phiếu Chính phủ (HNX) | ✅ còn niêm yết | — | Không có giao dịch (OI = 0) ⇒ không dùng được |
| Dầu / kim loại / nông sản qua MXV | ✅ (khung nghị định mới 2026 ❓) | ❓ chưa thấy thành viên nào mở API cho khách lẻ | Có dầu WTI micro/mini, Brent mini, bạc/đồng micro. **Không có vàng.** Cá nhân ký quỹ 120 % ❓. Đặt/huỷ lệnh dày có rủi ro bị coi là thao túng |
| Vàng phái sinh / tài khoản vàng | ❌ cấm từ 2010 | ❌ | Sàn vàng quốc gia chưa lập (đang cân nhắc, có phương án đưa lên Sở GDHH) |
| Forex / CFD qua sàn nước ngoài | ❌ NHNN: không được phép | ❌ | Có chế tài hành chính; hình sự chủ yếu nhắm người tổ chức / môi giới |
| Phòng ngừa tỷ giá qua ngân hàng | ✅ chỉ khi có nhu cầu ngoại tệ thật | ❌ | Không dùng để đầu cơ |
| Quyền chọn VN30 | ⏳ thử nghiệm cuối 2026, dự kiến 2027 ❓ | — | Theo dõi |

**Hệ quả:**
- Vàng và tiền tệ **không có kênh hợp pháp để bot giao dịch** ⇒ chỉ đọc tài liệu, không xây.
- Dầu qua MXV hợp pháp nhưng chưa có API. Người dùng phải hỏi trực tiếp thành viên MXV trước khi nghĩ tiếp.
- Kênh khả thi ngay là **VN30F giữ nhiều ngày**: cùng broker, cùng adapter.

## 2. Tài liệu — rà có hệ thống

**Quy trình:**
- 35 truy vấn OpenAlex ⇒ 5.254 bài.
- Lọc ⇒ 977 tóm tắt (≥ 50 trích dẫn, hoặc từ 2019 và ≥ 5 trích dẫn), 4 agent đọc hết.
- ⇒ **127 bài có nhãn:**
  - MA (đa tài sản / trend / carry): 44+ / 6−;
  - FX: 29+ / 8−;
  - IX (chỉ số qua đêm–nhiều ngày): 12+ / 5−;
  - AU (vàng): 2+ / 5−;
  - OIL (dầu): 5+;
  - C (phương pháp): 6.
- Danh mục: `research/papers_other_markets_2026-12.csv`.
- Chưa đọc toàn văn vòng này; mọi con số là của tóm tắt.

### IX — chỉ số / hợp đồng chỉ số giữ nhiều ngày
- **Quy tắc kỹ thuật theo ngày trên chỉ số đã chết.**
  - 6.406 quy tắc × 41 chỉ số, có SPA chống dò dữ liệu: có lời trong mẫu nhưng nhạy với phí, ngoài mẫu thua mua-giữ, khả năng
    dự báo suy giảm theo thời gian.
  - S&P 500: lợi thế theo ngày mất từ đầu thập niên 1990.
  - Thuật toán di truyền trên S&P 1928–1995: không thắng mua-giữ sau phí ngoài mẫu.
- **Momentum chuỗi thời gian trên một chỉ số**: ~0,7 %/tháng (châu Âu 2000–2020), trong mẫu, không phí.
- **Basis dự báo lợi suất chỉ số**: phần bù ~5–6 %/năm, không phí. Ở thang NGÀY, đây là biến khác với #8/#12 (intraday).
- **Một chỉ báo cảm xúc ngắn hạn** báo Sharpe 2,4 ngoài mẫu: tóm tắt không nêu thị trường, năm hay phí ⇒ không tin.

### MA — trend following / carry đa tài sản
- **Trend following bền:** t ≈ 5 từ 1960, ≈ 10 từ 1800, dương mọi thập niên từ 1880. Nhưng **trend ngắn đã yếu đi**.
- Lợi nhuận ròng của CTA 1994–2007 chỉ ~85 bp/năm, không khác 0. Managed futures yếu đi sau khi hàng hoá bị tài chính hoá.
- Reality Check / SPA: chỉ 2/17 thị trường futures Mỹ có lợi nhuận sau hiệu chỉnh dò dữ liệu.
- Momentum quản lý biến động: Sharpe gấp ~2 lần trong mẫu. Nhưng một bài trên futures hàng hoá thấy **thất bại ngoài mẫu**.
- **Điểm chung:** lợi thế đến từ **đa dạng hoá hàng chục thị trường**, mỗi thị trường riêng lẻ Sharpe thấp.

### FX — tiền tệ (chỉ để hiểu, không có kênh hợp pháp)
- Carry: chênh ~4,8 %/năm sau phí. Nhưng bid-ask và áp lực giá có thể đẩy Sharpe cận biên về 0. Carry có rủi ro sụp mạnh.
- **Carry, momentum, value FX suy giảm sau khi công bố:** Sharpe ngoài mẫu từ +0,39 xuống −0,32.
- 2.127 quy tắc kỹ thuật FX (Reality Check): yếu hẳn ở nửa mẫu sau. FX intraday chết sau phí.

### AU — vàng; OIL — dầu
- **Vàng:**
  - 17 kỹ thuật dự báo, không cái nào thắng bước ngẫu nhiên ngoài mẫu;
  - mùa vụ mùa thu biến mất / đảo chiều trong COVID;
  - giá vàng vật chất VN không theo bước ngẫu nhiên, nhưng không giao dịch tự động được;
  - pairs trading futures vàng Trung Quốc 7,4 %/năm (có phí, ngoài mẫu) — không có kênh ở VN.
- **Dầu:** chưa bài nào vừa có phí vừa có ngoài mẫu. Có nhân tố đường kỳ hạn WTI (ngoài mẫu, không số) và momentum sau ngày
  lợi suất bất thường (không số, không phí).

## 3. Vấn đề lực thống kê cho chiến lược nhiều ngày trên MỘT thị trường

Chiến lược theo ngày có t ≈ Sharpe năm × √(số năm). Nếu là lần thử #13, ngưỡng Bonferroni là p < 0,1/13 ⇒ z ≈ 2,42.

| Dữ liệu | Sharpe tối thiểu để có thể đạt | Sharpe cần cho lực 80 % |
|---|---|---|
| VN30F 2017–2026 (~9 năm) | 0,81 | 1,09 |
| Chỉ số VN30 2009–2026 (~17 năm; trước 2017 chưa có HĐ, phải giả lập basis/phí) | 0,59 | 0,79 |

Tài liệu cho thấy trend / momentum trên **một** chỉ số thường chỉ đạt Sharpe ~0,2–0,5. Sharpe ~1 chỉ có ở danh mục đa dạng hàng chục
thị trường, mà cá nhân ở VN không có kênh hợp pháp. ⇒ **Phần lớn chiến lược nhiều ngày trên VN30F không kiểm được với
dữ liệu hiện có.** Kết quả âm sẽ không phân biệt được "không có lợi thế" với "thiếu dữ liệu".

## 4. Đề xuất

1. **Dừng vàng và tiền tệ ở mức đọc tài liệu.** Không có kênh hợp pháp. Giữ quyết định đóng nghiên cứu thị trường khác của
   03/12/2026, trừ dầu.
2. **Dầu qua MXV — chỉ hỏi kênh, chưa nghiên cứu sâu.** Việc của người dùng: hỏi 1–2 thành viên MXV xem có API / giao dịch tự
   động cho khách lẻ không, phí và ký quỹ thực tế bao nhiêu. Không có API thì dừng.
3. **VN30F nhiều ngày** chỉ đáng làm với ý có cơ chế rõ và Sharpe kỳ vọng cao. Ứng viên duy nhất từ tài liệu là
   **carry / basis theo ngày**: giữ F1M khi basis lệch xa giá trị hợp lý, để hưởng hội tụ tới đáo hạn.
   - Cơ chế: VN không bán khống cổ phiếu, nên kinh doanh chênh lệch một chiều.
   - Trước khi đăng ký phải:
     - (a) người dùng đồng ý sửa CLAUDE.md cho phép giữ qua đêm (một module riêng, luật rủi ro riêng: IM thật từ broker,
       giới hạn gap, phí qua đêm, roll);
     - (b) đo basis F1M theo ngày 2017–2026 bằng dữ liệu sẵn có, để biết độ lớn và độ bền trước khi tính lực;
     - (c) qua cổng lực ở §3.
4. **Theo dõi quyền chọn VN30** (dự kiến 2027) — đây là thị trường mới có thể mở ra cơ chế mới (phòng hộ gamma, theo
   Baltussen 2021).
