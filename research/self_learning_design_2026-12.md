# Bộ công cụ "AI tự học" cho bot VN30F — làm được gì, xây thế nào (23/12/2026)

**ĐÃ DUYỆT 23/12/2026** (bốn chỗ sửa luật ở §8 đã ghi vào `CLAUDE.md` §6b và `research/log.md`, mục 23/12/2026; khi hai nơi khác nhau thì `research/log.md` đúng). Đang xây bước 1 ở §7. Không phải lần thử: `n_trials` giữ 15. Dữ liệu thật chỉ được đếm cấu trúc (số
phiên, số nến, biên độ ngày), không tính lợi suất nào. Mô phỏng dùng số giả: `python research/self_learning_sim.py` (~1 phút). Hai lượt phản biện độc lập đã soát
bản trước: một lượt chạy lại mô phỏng và đối chiếu nguồn, một lượt tìm lỗ hổng quy trình. Các chỗ họ chỉ ra đã sửa; số thêm sau đó (phần 11, 12 của
mô phỏng) do tôi tự tính.

## 1. Trả lời ngắn

- **Xây được.** AI nghĩ và thử ý tưởng liên tục trên dữ liệu đã xem. Máy chấm mỗi ý đúng một lần, bằng luật cố định, trên dữ
  liệu chưa chiến lược trong ngày nào chạy. Ý đạt thì chạy thử trên phiên mới. Bạn quyết việc dùng tiền thật. Máy tự dừng khi kết quả xấu hơn hẳn mức đã khai.
- **Không ai bảo đảm được lãi.** Bộ công cụ tìm ra lợi thế nếu có thật, không tạo ra lợi thế. Khả năng cao nhất là không ý nào đạt. Tôi đoán sau hai năm
  chỉ có 1–2 phần 10 khả năng đã có một chiến lược thật xác nhận xong (§9).
- **Không nên xây** bot tự chỉnh tham số mỗi đêm, hay tự đổi chiến lược theo lãi vài tháng gần nhất (§2, §3).
- **Tự điều chỉnh theo giai đoạn thị trường:** làm được với biến động, chi phí và chất lượng dữ liệu. Với việc đổi chiến lược thì chưa có bằng chứng đủ
  mạnh cho một hợp đồng (§6).
- **Việc đáng làm đầu tiên:** dùng kho nến 1 phút 08/2018 → 21/07/2025 làm "phòng thi", chấm trên 1.255 phiên từ 2020 (§4). Chưa ý tưởng trong
  ngày nào chạy trên đó. Nó thấy được lợi thế nhỏ hơn gần 3 lần so với trước.

## 2. Vòng AI tự chỉnh cũ đã cho thấy gì

Vòng cũ nằm ở `vnstock-dashboard` (`vnstock_strategy.py`), cho cổ phiếu. Mỗi đêm vài AI đề nghị tham số mới, máy backtest rồi lấy bản
tốt nhất. Số ghi trong `docs/CLAUDE-NOTES.md` của repo đó (đọc 23/12/2026):

| Dấu hiệu | Số | Dòng |
|---|---|---|
| Khuyến nghị thật đã đóng, 13/08 | 49 cái: 0 chạm chốt lời, 14 dính cắt lỗ, 35 hết hạn | 5863–5868 |
| Chiến lược sinh ra chúng | p = 0,974; kỳ vọng −0,58 mỗi lệnh, vẫn mang cờ "Active" | 5865 |
| Lãi trên giấy khi chưa tính phí | +0,365 trước phí thành −0,777 sau phí | 1009 |
| Chiến lược #32 qua các đêm chỉnh | 67 → 19 → 94 → 39 lệnh; kỳ vọng 0,20 → 2,37 → 2,47 → 3,02; "ĐẠT" | 6061, 6627, 12197 |
| Dữ liệu nền | 70/159 mã có bậc giá giả khi chấm trước 19/08. Riêng mốc 39 lệnh ở dòng trên chấm trên kho đã chữa | 12575, 12197 |

**Lỗi gốc nằm ở luật, không ở AI:** phép phạt chọn lọc chỉ đếm ứng viên của đêm đó (`len(candidates)`, dòng 2055, 2154, 2222),
không cộng các đêm trước. Chỉnh đủ nhiều đêm thì sớm muộn cũng có bản "đạt". Vì vậy CLAUDE.md §9 cấm mang vòng này sang.

## 3. Vì sao phải có phòng thi — mô phỏng

Số giả, 1 hợp đồng (1 điểm = 100.000 đ). Độ lệch chuẩn 10 điểm/lệnh và phí 0,66 điểm lấy từ số đã đo trong `research/log.md`.

| Câu hỏi | Kết quả |
|---|---|
| Lấy cấu hình backtest đẹp nhất, khi không cái nào có lợi thế | 1.000 cấu hình: backtest +1,43 điểm/lệnh (Sharpe 2,2). Chạy thật −0,66 điểm/lệnh, tức −158 điểm/năm |
| Tự chỉnh mỗi đêm như vòng cũ, 4 phương án/đêm, không cái nào có lợi thế | Sau 240 đêm, 78 % trường hợp đã có bản "đạt kiểm định" (ý tưởng mới hẳn), 22–48 % nếu chỉ chỉnh nhẹ bản đang chạy. Bản "đạt" khoe +1,4, thật −0,66 |
| Máy chọn chiến lược theo ~120 lệnh gần nhất, 50 chiến lược như trong repo | Không cái nào có lợi thế: −14 điểm/năm nếu được đứng ngoài, −101 nếu luôn giao dịch. 5 % thời gian có lợi thế +1,5: +23 và −34 |
| Mất bao lâu để biết biến động đã đổi (tăng 1,5–2 lần) | 5–11 phiên nếu các ngày độc lập; 7–17 nếu tương quan giữa hai ngày liền nhau là 0,3; 11–29 nếu là 0,6 (con số thật chưa đo) |
| Mất bao lâu để biết lợi thế đã mất | 45–120 lệnh, lỗ thêm khoảng 30–80 điểm trong lúc chưa biết |
| Thị trường có hai kiểu xen nhau, máy biết trước mọi thông số | Lợi thế ±1 điểm: gần 0 điểm/năm. ±2: +35 đến +149. ±3: +164 đến +377, tuỳ mỗi kiểu dài 20–120 phiên |
| **AI thử 240 ý ở sân tập, gửi 24 ý tốt nhất vào phòng thi** (giả định 1 % kiểu ý có lợi thế thật +1,5; 0,56 lệnh/phiên) | Tìm được ít nhất một ý thật: **82 % nếu 240 ý khác hẳn nhau**, 44 % nếu chỉ là 60 kiểu, 22 % nếu là 24 kiểu, 8 % nếu là 7 kiểu. Gửi thẳng 24 ý chưa tập: 17 %. Nếu lợi thế chỉ có từ 2022: 62 / 40 / 22 / 7 %, và 11 % |
| Như trên, 240 ý khác hẳn nhau, giả định xấu hơn | Chỉ 0,2 % ý có thật: 30 % so với 4 % (lợi thế chỉ có từ 2022: 18 % so với 2 %). Lợi thế +1,0 thay vì +1,5: 43 % so với 7 % |
| Ý vô ích trông đẹp tới đâu ở sân tập | 24 ý đẹp nhất trong 240 ý vô ích hiện lãi trung bình +0,8 điểm/lệnh sau phí, thật ra −0,66. Vì vậy kết quả sân tập không bao giờ là bằng chứng |
| **Cả quy trình trong 24 tháng:** 10 ý khác nhau mỗi tháng, thi 1 ý mỗi tháng, 0,2 % ý có lợi thế thật +1,5 | Có ý thật ĐẠT phòng thi: 29–37 %. Đã xác nhận xong trên phiên mới: 2–5 % sau 1 năm, **11–19 % sau 2 năm**, 23–35 % sau 4 năm (0,56 → 1 lệnh/phiên). Nếu 1 % ý có thật: 42–66 % sau 2 năm |

- **Chỉ học từ phiên mới thì quá chậm.** Số năm cần để kết luận ≈ (3,34 / Sharpe)², với luật hiện nay và lực 80 %: Sharpe 1 cần 11
  năm, Sharpe 2 cần 2,8 năm. Phòng thi cho sẵn khoảng 5 năm dữ liệu trong một lần chấm.
- **Vậy AI có ích ở chỗ mang tới kiểu ý mới, không phải ở chỗ chỉnh nhiều biến thể.** 240 biến thể của 24 kiểu chỉ được 22 %, so với 17 % khi gửi thẳng
  24 ý. Thêm ý vô ích còn hại: nếu chỉ có đúng 2 ý thật, thử 240 ý thì 92 % tìm ra, 1.000 ý còn 82 %, 10.000 ý còn 53 %. Tỉ lệ ý có lợi thế thật là giả định,
  không ai biết.
- Tài liệu trong ngày cho hợp đồng chỉ số thường chỉ thấy 0,2–0,5 điểm trước phí (`research/literature_review_2026-12.md`), thấp hơn phí.

## 4. Phòng thi: 1.603 phiên chưa ý tưởng trong ngày nào nhìn tới, chấm trên 1.255 phiên

Entrade có nến 1 phút VN30F1M từ 08/2018 (`scripts/import_entrade_1m.py`). Tới nay chỉ #15 dùng nến 14:25–14:29 và giá đóng/mở ngày;
#14 và nghiên cứu basis dùng giá ngày. Mọi chiến lược trong ngày đều chạy từ 22/07/2025 trở đi.

| Năm | Phiên | Biên độ ngày TB | Biên độ / giá | Phí khứ hồi theo giá lúc đó | Phí / biên độ |
|---|---|---|---|---|---|
| 2018 (từ 08) | 98 | 11,6 | 1,27 % | 0,49 | 4,2 % |
| 2019 | 250 | 7,9 | 0,89 % | 0,48 | 6,1 % |
| 2020 | 249 | 15,5 | 1,94 % | 0,47 | 3,0 % |
| 2021 | 250 | 24,9 | 1,85 % | 0,57 | 2,3 % |
| 2022 | 249 | 24,0 | 2,01 % | 0,55 | 2,3 % |
| 2023 (thủng 03–09) | 126 | 19,0 | 1,75 % | 0,52 | 2,7 % |
| 2024 | 247 | 14,5 | 1,14 % | 0,55 | 3,8 % |
| 2025 (tới 21/07) | 134 | 18,3 | 1,34 % | 0,57 | 3,1 % |
| Hiện nay | – | ~25 | ~1,4 % | 0,66 | 2,6 % |

- **Phí** = khớp lệnh 0,19 điểm (đo thật 11/2026) + phí cố định 0,125 + thuế theo giá, dùng biểu phí hôm nay cho mọi năm. Spread các năm cũ không đo được.
- **Chất lượng (chỉ kiểm cấu trúc):** 1.599/1.603 phiên có ≥ 220 trên 240 nến. So từng phút với kho SSI 45 phiên 10–12/2026: cao/thấp giống hết; giá đóng
  khác nhau ở 44 % số nến, nhưng lệch quá 0,5 điểm chỉ ở 0,53 %, lớn nhất 1,9 điểm.
- **Có đủ giai đoạn:** lặng (2019, 2024), biến động mạnh (2020–2022). Đây là nơi duy nhất trong kho kiểm được một luật "đổi theo giai
  đoạn".

**Luật ĐẠT**, chốt trước ý đầu tiên. Lấy lãi ròng từng lệnh (phí theo giá lúc đó) chia cho biên độ ngày (ADR10), rồi

1. vượt ngưỡng trên **một trong hai cửa sổ** khai trước, 2020 → 21/07/2025 (1.255 phiên) hoặc 2022 → 21/07/2025 (756 phiên), mỗi cửa sổ nửa mức α; **và**
2. tổng lãi ròng từ 2022 phải dương; **và**
3. (thêm 24/12/2026, người dùng duyệt) có lệnh ở ít nhất 28 % số phiên của cả hai cửa sổ. Không có điều này thì ý thắng nhỏ thua to mà vào lệnh thưa lọt nhờ chưa kịp
   gặp lần thua: có lệnh ở 4 % số phiên thì 24 % số ý như vậy ĐẠT oan.

2018–2019 không dùng để chấm: biên độ chỉ 8–12 điểm, phí ăn 4–6 %, quá khác hiện nay. Đoạn này chỉ để soi thêm một ý đã đạt.

**Xác suất bắt được một lợi thế thật** (α = 0,1 chia cho 15 lần cũ + quỹ 24 ý mới; lợi thế tính ở biên độ và phí hôm nay):

| Lợi thế ròng thật | Số lệnh | Cửa sổ 105 phiên như trước | Phòng thi, lợi thế sống từ 2020 | Phòng thi, chỉ sống từ 2022 |
|---|---|---|---|---|
| +1,0 điểm | 1 lệnh/phiên | 7 % | 64 % | 30 % |
| +1,5 | 1 lệnh/phiên | 17 % | 98 % | 80 % |
| +2,0 | 1 lệnh/phiên | 33 % | 100 % | 99 % |
| +1,0 | 0,56 lệnh/phiên (mức tối thiểu được thi, §5) | 4 % | 32 % | 13 % |
| +1,5 | 0,56 | 9 % | 80 % | 46 % |
| +2,0 | 0,56 | 17 % | 98 % | 82 % |
| 0 (vừa đủ phí) | cả hai | 1 % | 0,1 % | 0,1 % |

- **Mức nhỏ nhất bắt được** với xác suất 80 % là +1,1 điểm (1 lệnh/phiên) và +1,5 (0,56 lệnh/phiên); với xác suất 50 % là +0,9 và +1,2. Cửa sổ cũ cần
  +3,3 và +4,4. Lợi thế nhỏ hơn thì có thật cũng thường trượt.
- **Lợi thế mới có gần đây thì phòng thi gần như luôn đánh trượt.** Ý lãi +2,0 điểm nhưng chỉ từ 2023: đạt 19–43 %; chỉ từ 2024: 4–8 %. Loại ý này đi đường
  khác (§5).
- **Vì sao luật có ba chốt** (phí theo giá lúc đó, bỏ 2018–2019, từ 2022 phải dương). Bản đầu của luật không có ba chốt này và bị thủng, một lượt
  phản biện tìm ra. Tỉ lệ lọt ở 1 lệnh/phiên, bản đầu → bản này:

  | Ý không dùng được hôm nay | Bản đầu | Bản này |
  |---|---|---|
  | Vừa đủ phí của chính năm đó, 0 đồng mỗi năm | 1,5 % | 0,2 % |
  | Ăn 0,66 điểm cố định mọi năm, vừa đủ phí hôm nay | 11 % | 1,1 % |
  | Có +1,5 tới hết 2021 rồi hết | 14 % | 0,3 % |
  | Có +2,0 tới hết 2021 rồi hết | 49 % | 1,1 % |

- **Vì sao chia cho biên độ ngày:** để một năm sôi động không lấn các năm khác. Cách này không làm giảm khả năng phát hiện.
- **Vì sao hai cửa sổ.** Chỉ chấm từ 2020 thì lợi thế mới xuất hiện từ 2022 thường trượt (+1,5, 1 lệnh/phiên: 24 %). Thêm cửa sổ từ 2022 thì lên
  80 %, đổi lại mất 4–7 điểm phần trăm ở trường hợp sống từ 2020.
- **Phí trong máy chấm phải đúng.** Bảng trên trừ đúng phí đo thật. Engine đang giả định cao hơn 0,21 điểm mỗi lượt (0,87 thay vì 0,66), và khớp theo nến còn
  kém khớp theo tick khoảng 0,2 điểm (`research/log.md`, 09/11). Với +1,5 điểm ở 0,56 lệnh/phiên, dư 0,21 điểm làm 80 % rơi còn 55 %, dư 0,42 còn 27 %.
  Vì vậy bước 0 ở §7 là kiểm toán chi phí.
- **Giới hạn:** API không chính thức; thiếu lịch nghỉ 2018–2024 và chênh roll (F2M có nến, thưa hơn); chưa kiểm khối lượng, nên ý cần khối
  lượng bị từ chối; người và AI đều biết sơ diễn biến 2018–2025 ⇒ đạt phòng thi vẫn phải xác nhận trên phiên mới.

## 5. Thiết kế: AI đề xuất, máy chấm, phiên mới xác nhận, bạn quyết

**Ba ngăn dữ liệu, không trộn:**

| Ngăn | Dữ liệu | Ai được xem | Kết quả là bằng chứng? |
|---|---|---|---|
| Sân tập | 22/07/2025 → 31/12/2025 và 25/03 → 14/10/2026 (255 phiên, đã bị nhìn) | AI thử thoải mái, máy ghi mọi lần thử | Không bao giờ |
| Phòng thi | Entrade 08/2018 → 21/07/2025 (1.603 phiên, chấm từ 2020), niêm phong | Chỉ chương trình chấm | Có, mỗi ý đúng **một** lần |
| Phiên mới | Từ ngày đăng ký trở đi | Chương trình chạy thử | Có, đúng 3 lần nhìn khai trước |

OOS-A (01/01 → 24/03/2026) vẫn niêm phong. Cửa sổ 15/10/2026 → 31/03/2027 để dành cho #12 và P1.

**Sáu bước, chạy vòng mỗi tháng:**

| Bước | Ai làm | Luật cứng | Trong repo |
|---|---|---|---|
| 1. Nghĩ và thử ý tưởng | AI, từ tài liệu và sân tập, khoảng 10 ý/tháng | Mỗi ý có lý do kinh tế và nguồn, ghi rõ thuộc kiểu nào; mọi lần thử được ghi sổ; không sửa lại ý đã trượt phòng thi | **Đã xây 24/12/2026** (`docs/san_tap.md`, `docs/vong_thang.md`) |
| 2. Đăng ký | AI viết, **bạn duyệt**, tối đa ~1 ý/tháng | Lãi ròng ở sân tập > 0; ≥ 0,56 lệnh/phiên; kiểu lãi lỗ không làm báo động giả quá 1,5 lần mức định (`backtest.power.simulated_power`, lợi thế 0); đóng băng code + tham số; trừ vào quỹ 24 | **Đã xây 23/12/2026** (`docs/phong_thi.md`) |
| 3. Thi | Máy | Luật ĐẠT ở §4, α = 0,1/39 mỗi ý; khoá bằng một tag trên GitHub, đẩy lên trước khi đọc dữ liệu, nên lần hai hay máy thứ hai đều bị từ chối; AI chỉ biết ĐẠT hay KHÔNG | **Đã xây 23/12/2026** (`docs/phong_thi.md`) |
| 4. Chạy thử trên phiên mới | Máy | Phát lại phiên thật sau giờ, không có đường đặt lệnh; nhìn lãi lỗ đúng sau 120 / 240 / 480 phiên, mỗi lần α = 0,1/3 | **Đã xây 24/12/2026** (hướng dẫn: `docs/chay_thu.md`) |
| 5. Paper rồi 1 hợp đồng | **Bạn quyết** | CLAUDE.md §7, luật 5 trong `research/log.md` | Có |
| 6. Theo dõi, tắt | Máy tự tắt, **bạn mở lại** | Trần sụt giảm 200 điểm và luật code báo lỗi (cuối §7). Mở lại cần bạn đồng ý và một lượt chạy thử mới trên phiên mới, mỗi ý tối đa một lần; không thi lại | **Đã xây 24/12/2026** (`docs/runner.md`, mục "Luật tự tắt"; `docs/chay_thu.md`, mục "Lượt thứ hai") |

- **LLM không vào đường ra lệnh.** AI chỉ viết ra luật; bot chạy bằng code đã đóng băng, như CLAUDE.md §8 yêu cầu.
- **Mỗi ý chỉ là một hàm tín hiệu + 4 số** (chiều, ngưỡng, số nến giữ, stop theo ADR), chạy qua một khuôn vào/ra chung, không có chốt
  lời ngắn hơn stop. Bạn duyệt khuôn một lần, sau đó mỗi ý chỉ khoảng 30 dòng thay vì hơn 100 dòng code + 200 dòng test như #3–#9. Bản mẫu trên nến giả ra 1,6–1,9 lệnh/phiên với tín
  hiệu thường gặp, nhưng 0,14 với tín hiệu hiếm (loại ngay vì dưới 0,56).
- **Vì sao chỉ báo ĐẠT/KHÔNG cho AI:** nếu AI thấy lãi lỗ chi tiết của phòng thi, nó sẽ dần chỉnh ý sau cho khớp phòng thi, và phòng
  thi hết sạch. Với một câu có/không cho mỗi ý, phép chia α cho số ý vẫn đúng dù ý sau dựa vào kết quả ý trước.
- **Vì sao ≥ 0,56 lệnh/phiên:** đó là mức tối thiểu để phòng thi có lực 80 % với lợi thế +1,5 điểm ròng, khi máy chấm trừ đúng phí. Trong 8 chiến lược
  cũ chỉ #1, #2 và #5 giao dịch đủ dày.
- **Ý trượt chỉ để lại một chữ KHÔNG.** Không lưu, không in con số nào cho ai, kể cả bạn, tới khi đóng quỹ. Nếu lộ lãi lỗ của 23 ý vô ích đã trượt rồi ghép chúng
  lại, ý ghép lọt phòng thi 34–92 % dù không có lợi thế nào.
- **Khi một ý ĐẠT, chỉ bạn mở phần chi tiết:** lãi từng năm, Long/Short riêng, so với vào lệnh ngẫu nhiên (`backtest/random_entry.py`). Báo cáo để ngoài repo;
  đừng dán vào phiên AI trước khi chạy thử xong.
- **Code do AI viết phải qua `detect_lookahead` trước khi khoá.** Ý nhìn trước tương lai bị loại mà không tốn lượt thi. Lỗi này rất thường gặp (§11, Fin-RSI).
- **Chiến lược cũ (#1–#7, #9) không được ưu tiên.** Muốn thi thì phải thắng ở sân tập như ý mới, và tính là lần thử mới (luật
  `research/log.md` 28/11/2026).
- **Hai loại ý bỏ qua phòng thi, đi thẳng bước 4:** ý lấy từ nơi đã dùng dữ liệu Việt Nam 2018–2025 (ví dụ luật lịch trong tuần của bot công khai ở §11), vì phòng
  thi không còn sạch với nó; và ý có lý do rõ là lợi thế chỉ mới có từ 2023. Chúng vẫn trừ vào quỹ 24 và phải đạt mức chặt hơn 39 lần (0,1/39 chia cho 3 lần
  nhìn). Giữ mức 0,1/3 thì chỉ 10 ý vô ích như vậy đã có hơn một nửa khả năng lọt ít nhất một ý. Giá phải trả: lợi thế thật +1,5 điểm chỉ được xác nhận
  27–58 % sau 480 phiên.
- **Cả bộ học cũng có thể là một thí sinh:** kho luật đóng băng + một luật chọn đóng băng, phát lại một lần, tính một ý. Phép này trả lời
  thẳng câu "bot tự chọn chiến lược có lãi không". Mô phỏng 24 luật, 1 tín hiệu/phiên, lợi thế +1,5: nhớ toàn
  bộ lịch sử thì đạt 93 % khi lợi thế bền nhưng 0 % khi lợi thế đổi chỗ sau ~120 phiên; chỉ nhớ 120 lệnh thì 34 % và 7 %. Vì vậy chưa nên là ý đầu tiên.
- **Sổ chạy thử chỉ ghi thêm, không ghi đè.** Mỗi dòng kèm hash code, cấu hình, dữ liệu; mốc đăng ký là giờ push trên GitHub, không phải giờ
  commit. Mỗi tuần máy tính lại từ ngày đăng ký, đọc bản đầu tiên của mỗi file nến (SSI có sửa ngược), nạp trước 15 phiên; lệch với sổ thì dừng
  và báo. Phiên thiếu nến ghi "thiếu dữ liệu", tách hẳn với "0 lệnh".
- **Ý dùng basis hay chỉ số VN30 phải chờ** #12 đo xong (31/03/2027). Việc của bộ học chạy ở phiên AI riêng, tách khỏi phiên gom gói regime.

**Xác nhận trên phiên mới mất bao lâu** (đã đạt sau 120 / 240 / 480 phiên, tức khoảng 6 tháng / 1 năm / 2 năm):

| Lợi thế ròng thật | 1 lệnh/phiên | 0,56 lệnh/phiên |
|---|---|---|
| +1,0 điểm | 23 % / 44 % / 70 % | 16 % / 30 % / 50 % |
| +1,5 | 42 % / 72 % / 94 % | 27 % / 51 % / 78 % |
| +2,0 | 64 % / 91 % / 99 % | 42 % / 72 % / 94 % |
| 0 | 3 % / 5 % / 7 % | 3 % / 5 % / 8 % |

Nhìn p-value mỗi ngày rồi dừng lúc đẹp cho 39 % báo động giả thay vì 10 %. Vì vậy báo cáo hằng ngày của phần chạy thử chỉ nêu số lệnh
và lỗi dữ liệu, không nêu lãi lỗ.

**Tự tắt vừa trễ vừa có lần oan.** Với mức báo động giả một lần trong 720 lệnh, chiến lược đã hết lợi thế bị tắt sau khoảng 45–120 lệnh, tức 2–6 tháng ở
1 lệnh/phiên và 4–11 tháng ở 0,56. Một chiến lược vẫn còn tốt có 25–27 % khả năng bị tắt oan trong 240 lệnh, 46–47 % trong 480 lệnh. Vì vậy lỗ tối đa phải do giới
hạn lỗ ngày và trần sụt giảm quyết định, không trông vào CUSUM. CUSUM đã bỏ khỏi kế hoạch (cuối §7, bạn duyệt 24/12/2026).

## 6. Tự điều chỉnh theo giai đoạn thị trường

| Điều chỉnh gì | Máy tự làm? | Vì sao |
|---|---|---|
| Ngưỡng vào, stop theo biên độ ngày (ADR10) | Có, đang chạy | Đổi biến động nhận ra sau khoảng 1–6 tuần (§3). P3 đã so: bản học lại mỗi ngày (HAR) thua trung bình 10 phiên |
| Kiểu lệnh, chi phí khớp | Có, sau khi P1 kết luận | Đo nhanh: 12 phiên đã cho sai số ±0,008 điểm/chiều (kiểm toán 30/11) |
| Đứng ngoài khi dữ liệu lỗi, feed lệch | Có, đang chạy | Không cần dự báo |
| Đứng ngoài khi phí quá lớn so với biên độ (như 2019) | Có, sau khi đăng ký ngưỡng | Phí / biên độ đo được ngay |
| "Chiến lược X chỉ chạy khi thị trường kiểu Y" | Chỉ khi luật đó qua phòng thi như một ý | Phòng thi có cả lúc lặng lẫn lúc biến động mạnh |
| Đổi chiến lược theo lãi lỗ gần đây | Không | Mô phỏng §3: −14 đến +23 điểm/năm nếu được đứng ngoài, −101 đến −34 nếu luôn giao dịch |
| AI đọc tin rồi chọn chiến lược hôm nay | Không | CLAUDE.md §8. Nhật ký regime có kết luận khoảng cuối 02/2027; kể cả có giá trị cũng chưa nối vào bot, vì phải sửa §8 trước |

Nguyên tắc chung: **máy được tự giảm rủi ro và tự tắt; muốn tăng rủi ro thì phải có bằng chứng và bạn đồng ý.**

Trong tài liệu, phần có ích của việc nhận giai đoạn chủ yếu là giảm phơi nhiễm lúc xấu, chứ không phải đổi chiến lược (§11). Dạng có bằng chứng tốt nhất là đứng
trong hay ngoài thị trường theo chế độ biến động, khung ngày. Nó thuộc module nhiều ngày (CLAUDE.md §5b), nên muốn thử thì đăng ký riêng, không đi qua bộ này.

## 7. Thứ tự xây

| Bước | Làm gì | Khi nào |
|---|---|---|
| 0 | Kiểm toán chi phí lần 2 trên laptop. Luật đã chốt 28/11, cần ≥ 10 phiên sau 27/11 (tới 22/12 đã qua 16 phiên, không kể đáo hạn); sửa nhỏ để bỏ ngày đáo hạn như đã đề xuất 30/11. Chỉ dùng phí 0,66 và mức 0,56 lệnh/phiên nếu cận trên ≤ 0,1 điểm/chiều; không thì giữ phí 0,87 điểm và đòi ≥ 0,87 lệnh/phiên (hai số trùng nhau là ngẫu nhiên) | **Công cụ đã xây 24/12/2026** (`docs/phong_thi.md`, bước 6); chờ bạn chạy một lần trên laptop |
| 1 | **Phòng thi.** Ghi luật đã duyệt vào CLAUDE.md và `research/log.md` trước. Rồi sổ đăng ký máy đọc được, hàng rào ngày, khoá mở một lần, chấm theo luật ĐẠT ở §4, thuế theo giá, lịch nghỉ 2018–2024, chênh roll. Test trên dữ liệu giả, chưa chạy ý nào | **Đã xây 23/12/2026** (hướng dẫn: `docs/phong_thi.md`) |
| 2 | **Sân tập:** khuôn vào/ra chung, chạy hàng loạt, tự loại các cửa sổ để dành, ghi mọi lần thử vào file riêng (không ghi vào `research/log.md`, vì bộ đếm `n_trials` đếm dòng ở đó). Chạy thử máy bằng tín hiệu ngẫu nhiên | **Đã xây 24/12/2026** (hướng dẫn: `docs/san_tap.md`); bạn duyệt khuôn 24/12/2026 |
| 3 | Vòng tháng: AI đề xuất, bạn duyệt, máy chấm, một tin Telegram | **Đã xây 24/12/2026** (hướng dẫn: `docs/vong_thang.md`); vòng đầu tiên chờ bước 0, và máy thi cùng bản kê nến (`docs/phong_thi.md`, bước 1–5) |
| 4 | Chạy thử trên phiên mới, mỗi tuần một lần sau khi lưu nến SSI thứ Bảy | **Đã xây 24/12/2026** (`docs/chay_thu.md`); bắt đầu chạy khi có ý đầu tiên ĐẠT, hoặc ý đầu tiên được duyệt mà không phải thi |
| 5 | Tự tắt qua nhiều ngày. Đây là luật rủi ro mới, cần thêm vào CLAUDE.md §5 | **Đã xây 24/12/2026** (cuối mục này; hướng dẫn: `docs/runner.md`, mục "Luật tự tắt"). Bot trên laptop chỉ theo luật này sau khi bạn `git pull` và bật từng chiến lược một lần |

- **Test bắt buộc của bước 1:** hai máy cùng mở một ý thì đúng một máy được chấm; đẩy tag lỗi thì không đọc nến; đổi tên, đổi tham số, ý thứ 25 hay cây git bẩn
  đều bị từ chối; hash của nến, cấu hình, lịch nghỉ, code khác bản đăng ký thì từ chối; chết giữa chừng chạy lại ra đúng kết quả cũ; màn hình, log, traceback, mã
  thoát chỉ lộ ĐẠT/KHÔNG; mọi hàm đọc nến khác từ chối các ngày để dành; xoá hay ghi đè tag thì bị phát hiện.
- **p-value của phòng thi** lật dấu ≥ 200.000 lần với seed cố định, vì ngưỡng rất nhỏ (0,00128): với 20.000 lần thì ở sát ngưỡng, 16–29 % số seed cho kết luận khác.
  Hiệu chuẩn cả đường ống trên ≥ 20.000 bộ dữ liệu giả.
- **Tin tháng gồm:** số ý và số kiểu ý đã thử ở sân tập, ý xin thi, quỹ còn lại, số lệnh chạy thử, lỗi dữ liệu, chi phí khớp đang đo, số phiên còn
  lại tới mỗi lần nhìn. Không có lãi lỗ của phần chạy thử.
- **Có thể làm sớm phần phát lại của bước 4:** `docs/golive_checklist.md` (mục 6, việc 4) đòi so paper với backtest cùng kỳ mà repo chưa có công cụ.
  Dùng nó cho paper #3 để bắt lỗi kiểu 02/12 và 21/12; chỉ so tín hiệu, giờ vào, giá khớp.
- Bộ này chỉ nhận chiến lược trong ngày; chiến lược nhiều ngày theo CLAUDE.md §5b. Mỗi bước là một module, viết test trước, như CLAUDE.md §8.

### Bước 5: hai luật tự tắt (bạn duyệt 24/12/2026: “Đồng ý cả ba, trần 20 triệu, làm đi”)

Trước khi có hai luật này, các giới hạn chỉ tính trong một ngày (lỗ 15 điểm, 2 lệnh, thua 2 lượt liền). Không có gì chặn một chiến lược lỗ đều trong nhiều tháng.

1. **Trần sụt giảm.** Mỗi chiến lược có tổng lãi ròng riêng, cộng dồn từ lúc bật. Tổng đó tụt **200 điểm (20 triệu đồng, 1 hợp đồng)** dưới mức cao nhất từng có thì bot
   đóng hết, khoá chiến lược và báo Telegram. Chỉ bạn mở lại được, và chỉ sau khi nó qua xong một lượt chạy thử mới trên phiên mới: sớm nhất là 120 phiên (nửa
   năm), có khi tới hai năm. Mỗi ý được mở lại tối đa một lần (§5). Áp dụng cả khi chạy giấy. File ghi tổng lãi mất hoặc hỏng thì chiến lược không được mở lệnh mới.
2. **Code của chiến lược báo lỗi khi đang giữ lệnh.** Lỗi 3 nến liền (3 phút) thì bot đóng hết và khoá tới hết ngày. Trước đó bot chỉ báo Telegram rồi bỏ qua nến đó, nên
   lệnh thoát do chiến lược tính bị lỡ và vị thế chờ tới stop hoặc 14:25.

Kèm một sửa nhỏ, không phải luật: chiến lược lỗi lúc nạp lại nến sau khi khởi động lại thì cũng báo Telegram, trước đó chỉ ghi vào log.

**Bỏ CUSUM khỏi kế hoạch.** Ở cùng mức tắt oan, nó chỉ đỡ mất thêm 0,3–0,7 triệu so với trần sụt giảm, mà phải giải thích và kiểm thêm hai con số.

**Chọn trần bao nhiêu** (mô phỏng, 1 lệnh/phiên thì 240 lệnh là một năm; `python research/self_learning_sim.py tu_tat`):

| Trần | Chiến lược tốt thật (+1,0 điểm/lệnh) bị tắt oan trong 240 / 480 lệnh | Lợi thế mất hẳn: tắt sau bao nhiêu lệnh, lỗ thêm trung bình |
|---|---|---|
| 10 triệu | 53 % / 80 % | 69 lệnh, 4,5 triệu |
| 15 triệu | 16 % / 34 % | 127 lệnh, 8,3 triệu |
| **20 triệu (bạn chọn)** | 5 % / 12 % | 191 lệnh, 12,5 triệu |
| 25 triệu | 1 % / 4 % | 256 lệnh, 16,8 triệu |

Trần là mức lỗ bạn chấp nhận trước khi máy tự dừng, không phải cách phát hiện sớm: đợi tới lúc tắt vẫn mất 4–13 tháng. 20 triệu là 20 % của vốn 100 triệu. Nếu số
đó quá lớn với bạn thì chọn 15 triệu, đổi lại khoảng một phần sáu chiến lược tốt bị tắt oan ngay trong năm đầu. Tắt oan một chiến lược tốt là mất nó ít nhất nửa năm.

Phần mở lại đã viết cùng lúc với hai luật này: trước đó máy không cho một ý chạy thử lần thứ hai.

## 8. Cần bạn duyệt: bốn chỗ sửa luật

1. **Sân tập không tính là lần thử.** Hiện CLAUDE.md §6 đòi tăng `n_trials` cho mỗi cấu hình thử thêm. `research/log.md` còn đòi đăng ký và đo tín hiệu trước khi
   dựng chiến lược, rồi qua cổng lực với lợi thế đã cắt giảm. Xin sửa: thử ở sân tập chỉ ghi sổ riêng và không bao giờ là bằng chứng; mỗi lần thi tính +1; phòng thi
   thay cho bước đo tín hiệu; cổng lực dùng chung một mức cho mọi ý, là ≥ 0,56 lệnh/phiên. **Giá phải trả:** ý có lợi thế thật dưới +1,0 điểm thường bị loại oan.
2. **Cho AI đề xuất chiến lược theo quy trình này.** CLAUDE.md §9 đang cấm vòng AI tự sinh chiến lược của dashboard. Vẫn cấm: tự chỉnh tham số
   mỗi đêm, LLM ra quyết định live, tự bật chiến lược.
3. **Luật chấm.** Quỹ 24 ý, α = 0,1/39 mỗi ý, luật ĐẠT ở §4; giới hạn lỗ ngày 15 điểm cũng co theo ADR10 (biên độ ngày năm 2024 chỉ 14,5 điểm).
   - Thay điều kiện cũ "lãi ở mọi cửa sổ, vẫn lãi khi trượt 2 bước giá" bằng "tổng lãi ròng từ 2022 dương".
   - Mọi lần thử mới ngoài bộ này cũng trừ vào quỹ 24, để con số 39 luôn đúng.
   - Bước 4: ba lần nhìn, mỗi lần 0,1/3, không nhân thêm `n_trials` như luật 1 hiện nay, vì ý đã chịu phép chia 39 ở phòng thi. Ý bỏ qua phòng thi thì 0,1/39/3.
4. **Ý trượt chỉ ghi KHÔNG.** CLAUDE.md §6 đòi báo cáo số lệnh, win rate, sụt giảm… cho mọi backtest. Xin miễn cho ý trượt phòng thi tới khi đóng quỹ (§5).

**Ngoài bốn luật: repo đang công khai trên GitHub** (kiểm 23/12/2026). Ý tưởng, tham số, kết quả và kho nến SSI/DNSE ai cũng đọc được. Quét toàn bộ lịch
sử git của repo này chưa thấy khoá hay token nào. Nên chuyển sang riêng tư trước khi bộ này chạy.

## 9. Kỳ vọng thật và luật dừng

- **Khả năng cao nhất: không ý nào đạt.** 12 lần thử đã có kết quả đều không đạt, và tài liệu cho thấy lợi thế trong ngày thường nhỏ hơn phí. Tôi đoán khoảng
  0,2 % ý khác nhau có lợi thế thật (phán đoán của tôi, không phải số đo). Khi đó, nếu lợi thế là +1,5 điểm, sau hai năm có 29–37 % khả năng một ý thật ĐẠT phòng
  thi, nhưng chỉ 11–19 % khả năng nó đã xác nhận xong trên phiên mới; sau bốn năm là 23–35 %. Nếu lợi thế chỉ +1,0 thì sau hai năm còn 2–7 %.
- **Tiền thật cuối 2027 là trường hợp may nhất,** khoảng 2–5 %. Nhiều khả năng hơn là 2028 trở đi, hoặc không bao giờ.
- **Báo động giả:** nếu cả 24 ý đều đúng 0 đồng sau phí của từng năm, khoảng 5 % có ít nhất một ý lọt phòng thi. Nếu cả 24 ý đều chỉ hoà vốn theo phí hôm nay thì
  17–23 %. Đó là xác suất lọt nhầm khi không ý nào có lợi thế, không phải độ tin của một ý ĐẠT. Vì vậy ý ĐẠT vẫn phải chạy thử trên phiên mới.
- **"Không ý nào đạt" không có nghĩa là không có lợi thế nào đang sống.** Phòng thi chỉ thấy lợi thế đã bền khoảng 3 năm trở lên tính tới giữa 2025.
- **Phải chịu được sụt giảm 15–20 triệu.** Một chiến lược tốt thật (+1,0 điểm ròng, 1 lệnh/phiên) trong 240 lệnh vẫn có 53 % khả năng từng sụt quá 10 triệu,
  17 % quá 15 triệu, 5 % quá 20 triệu. Đặt trần tự tắt thấp hơn 15 triệu thì máy hay tắt nhầm chiến lược tốt.
- **Mốc so sánh:** gửi tiết kiệm 12 tháng 100 triệu đang được 5,4–6,6 triệu/năm (BIDV, Vietcombank 5,4 %; cao nhất BacABank 6,6 %; Finhay,
  22/12/2026), bằng 54–66 điểm/năm của 1 hợp đồng. Một chiến lược 0,56 lệnh/phiên phải ròng trên khoảng +0,4–0,5 điểm/lệnh mới hơn,
  và ở mức vừa bằng đó thì vẫn có khoảng 30 % số năm bị lỗ.
- **Luật dừng:** hết 24 ý hoặc hết hai năm mà không ý nào đạt thì dừng tìm lợi thế trong ngày trên giá VN30F1M và ghi kết luận. Chỉ mở lại
  khi có thứ mới thật: dữ liệu loại khác (≥ 500 phiên tick + sổ lệnh), sản phẩm mới (quyền chọn VN30), hoặc phí + thuế giảm mạnh.

## 10. Rủi ro, điều chưa biết

- **Phòng thi có thể bị nhìn trộm.** AI chạy được lệnh trong máy nên khoá chỉ là kỷ luật + dấu vết (push trước khi đọc), không phải khoá vật lý.
  Muốn chặt hơn: cho GitHub Actions chấm khi bạn duyệt, AI chỉ nhận ĐẠT/KHÔNG.
- **Mỗi lần ĐẠT cũng là một thông tin.** Phép chia α đúng chặt khi chưa ý nào đạt. Sau mỗi ý đạt, AI có thêm một lối rẽ, nên mức báo động giả tối đa
  có thể tăng gấp đôi. Chấp nhận được, vì còn phép thử trên phiên mới.
- **AI nhớ lịch sử thị trường**, nên có thể nghĩ ra ý "vừa khít" 2020 hay 2022. Nếu trí nhớ đó tương quan 0,3 với kết quả thật, khả năng có ý vô ích lọt tăng từ
  5 % lên 17 %. Bước 4 mới là phép thử sạch.
- Chưa có lịch nghỉ và chênh roll 2018–2024; năm 2023 thủng 03–09. Bước 1 phải xử lý trước khi chấm ý nào.
- Mô phỏng ở mức lãi lỗ từng lệnh, nhiễu phân phối chuẩn. Lệnh thật lệch hơn và dính nhau hơn. Kiểu thắng nhỏ, thua lớn (thắng 3, thua 15 điểm) làm mỗi ý lọt
  0,55 % thay vì 0,26 %; vì vậy khuôn chung không cho chốt lời ngắn.

## 11. Bằng chứng từ tài liệu

Đọc nguồn ngày 23/12/2026. "Tóm tắt" = chỉ đối chiếu tóm tắt; "bảng" = đã đối chiếu bảng số trong bài; "kiểm chéo" = do lượt kiểm thứ hai mở nguồn.
Hầu hết là bản thảo arXiv trên cổ phiếu hoặc tiền mã hoá. Tôi không thấy bài nào thử AI tự học trên một hợp đồng tương lai với vài lệnh mỗi ngày.

**Đọc gộp lại:** AI tự học có cấu trúc (sửa từng luật nhỏ, có cổng kiểm) nhiều lần hơn bản không học. Chưa lần nào có kiểm định cho thấy nó hơn một mốc đơn giản sau
phí. Nhiều thử nghiệm quá ngắn để kết luận, nên "chưa chứng minh được" không có nghĩa là "không thể".

| Ý | Số | Nguồn |
|---|---|---|
| Backtest đẹp gần như không báo trước kết quả thật | R² < 0,025 trên 888 thuật toán của người dùng Quantopian; chạy backtest càng nhiều thì chênh càng lớn. Sharpe trung vị giảm 73 % ở 215 chiến lược thương mại | Wiecki và cộng sự 2016; Suhonen và cộng sự 2017 (tóm tắt, kiểm chéo) |
| **Đúng sản phẩm:** sáu chiến lược VN30F1M công khai có cả số trong mẫu và ngoài mẫu | Sharpe trung vị khoảng 1,2 trong mẫu, khoảng 0 ngoài mẫu. Bản tự điều chỉnh stop/chốt lời kém bản cố định | README các repo `algotrade-plutus`, `algotrade-education` (tự báo, kiểm chéo) |
| **Phản chứng mạnh nhất:** một bot VN30F1M công khai tự báo lãi ổn định | Sharpe 2,0–3,2 mỗi giai đoạn 2020–2026 sau phí 0,4 điểm/chiều; phần bền nhất là một luật lịch cố định trong tuần. Nhưng chọn sau ≥ 417 lần thử, khớp ngay giá đóng cửa của nến sinh tín hiệu, dữ liệu mù mới có từ 22/10/2026 | README + PROTOCOL `algotrade-plutus/vn30f-luna` (tự báo, kiểm chéo) |
| AI đề xuất, code tin cậy quyết định, tập giữ kín mở đúng một lần (cùng kiểu với §5): đa số ý trượt | Một ý của AI qua hai lớp kiểm với Sharpe khoảng 3, còn 0,26 ở lần mở duy nhất. Nó vẫn dương sau phí, nhưng bị loại vì lợi thế giảm ~90 % | Zhang, arXiv 2611.06607 (bảng, kiểm chéo) |
| Vòng AI tìm chiến lược có cổng chặt hầu như báo "không tìm thấy"; không cổng thì luôn có | 36/37 lượt so với 16/16 lượt; khoảng tin cậy ngoài mẫu của mọi nhóm đều chứa 0. Tác giả ghi rõ: thiếu lực thống kê, chưa phải bằng chứng là không có lợi thế | Gençay, arXiv 2611.14539 (tóm tắt, kiểm chéo) |
| Giữ trọng tài cố định, không cho nhìn lặp lại hay nới ngưỡng | Ít nhân tố giả hơn trọng tài bị rò rỉ 5–11 lần khi script đề xuất, 2,6–4,9 lần khi AI đề xuất; giá phải trả là mỗi nhân tố thật phải chờ ~500 phiên | Qu, Chen, Wang, arXiv 2609.27051 (tóm tắt và mục 8.4, kiểm chéo) |
| Luật "giữ lại nếu điểm tăng" làm AI tự sửa nhận nhầm | 30–42 % thay đổi được nhận là nhầm khi có một cải tiến thật, 72–100 % khi không có; cổng thống kê đưa về gần 0 (không phải dữ liệu tài chính) | PACE, arXiv 2606.08106 (kiểm chéo) |
| Thử nghiệm tiến về phía trước gần nhất của AI tự sửa cách đầu tư | 102 phiên, tài khoản giấy, cổ phiếu Mỹ: +5,0 % so với +12,4 % của chỉ số; Sharpe 1,39 so với 2,28 | Steward, arXiv 2610.30557 (kiểm chéo) |
| Nhìn kết quả mỗi ngày mà không hiệu chỉnh | Sau 2.868 phiên, 94,5 % chuỗi vô ích có "phát hiện". Cổng đúng: 0,0 %, nhưng chỉ nhận ra 70 % lợi thế thật, trung vị sau 2.327 phiên | Benhamou và cộng sự, arXiv 2611.03384 (tóm tắt, kiểm chéo) |
| AI tự sửa cách giao dịch sau mỗi 5 phiên | Thắng bản luật cố định 4/6 tháng, thắng mua-giữ 3/6 tháng. Tôi ghép sáu tháng rời nhau: +10,7 % so với +8,1 % (luật cố định) và +17,7 % (mua-giữ). Sửa mỗi ngày cho kết quả thấp nhất trong bốn nhịp thử | Kim và cộng sự, arXiv 2609.17632 (bảng 1, 3) |
| Tối ưu lại tham số mỗi vài ngày thì kém; nhịp đẹp nhất lúc dò lại không đẹp nhất về sau | Lúc dò: Sharpe trung bình 0,6–0,7 với nhịp 1–5 ngày, 0,8–1,0 với nhịp 7–28 ngày. Trên dữ liệu chưa thấy: nhịp 10 ngày thắng nhịp 28 ngày ở cả ba đồng, và cả hai thua mua-giữ về Sharpe (tiền mã hoá, trong ngày) | Mroziewicz & Ślepaczuk, arXiv 2602.10785 (toàn văn, kiểm chéo) |
| AI viết luật cố định một lần tốt hơn AI quyết từng ngày | 27/36 cặp (9 tài sản × 4 cách trình bày, nên không độc lập) | Shen và cộng sự, arXiv 2612.17914 (kiểm chéo) |
| **Thích nghi có bằng chứng tốt nhất:** đứng trong hay ngoài thị trường theo chế độ biến động, khung ngày | Biến động và sụt giảm thấp hơn mua-giữ ở Mỹ, Đức, Nhật 1990–2023; lợi suất cũng cao hơn sau phí 0,1 %. Đây là việc giữ nhiều ngày, không phải trong ngày | Shu, Yu, Mulvey, arXiv 2402.05272 (tóm tắt, kiểm chéo) |
| **Phản chứng cho việc tự học:** AI sửa từng luật nhỏ, có cổng kiểm, hơn bản không sửa | +20,9 % so với +0,6 %, và +13,4 % so với −4,4 % (hai mô hình AI, trung bình ba ngành, sau phí 0,05 %). Cho viết lại tự do thì −12,1 %, kém cả bản không sửa. Khoảng 122 phiên, tác giả chỉ coi là gợi ý hướng | SHARP, arXiv 2605.06822 (toàn văn, kiểm chéo) |
| **Phản chứng cho việc đổi theo giai đoạn:** luật hai chế độ theo biến động, do AI tiến hoá, trên hợp đồng tương lai ES và NQ | 08/2022–01/2024: Sharpe 1,03 so với 0,66 và 0,97 của mua-giữ. Nhưng bản này được chọn sau khi xem chính đoạn kiểm; tiến hoá thêm thì kém đi | QuantEvolve, arXiv 2510.18569 (mục 8, kiểm chéo) |
| Bóc tách phần "theo giai đoạn" của một hệ nhiều AI | Bỏ hệ số theo giai đoạn chỉ mất 0,022 Sharpe; bỏ mức tiền mặt mất 0,157 (13 tiền mã hoá, trước phí) | MRC, arXiv 2605.24490 (toàn văn, kiểm chéo) |
| Code do AI viết hay nhìn trước tương lai | 258/451 chương trình giao dịch ngay ở giá đóng cửa vừa đọc. Có thư viện chuẩn thì còn 33/263, và bộ kiểm tự động loại được hết | Fin-RSI, arXiv 2611.29716 (toàn văn, kiểm chéo) |
| Tổng quan tới 31/08/2026 | Chưa kiến trúc AI nào được chứng minh có lãi bền qua nhiều giai đoạn sau phí; "chưa đủ" không phải là "không có" | Zhu và Cai, arXiv 2609.04917 (tóm tắt, kiểm chéo) |
| **Phản chứng:** học liên tục có lãi trên rổ nhiều mã với lịch sử dài | Sharpe 1,14 so với 0,92 của mua-giữ (rổ NAS100, 2020–2025, sau phí). Với cửa sổ học ngắn 360 ngày thì chỉ 0,92, không hơn mua-giữ | ReCAP, arXiv 2606.00143 (kiểm chéo) |
