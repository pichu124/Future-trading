# Phòng thi: chấm mỗi ý trong ngày đúng một lần

Luật đã duyệt: CLAUDE.md mục 6b; con số đầy đủ ở `research/log.md`, mục 23/12/2026. Code: `backtest/exam/` và `backtest/fence.py`.

Ý nào thi xong cũng chỉ nhận một chữ, **ĐẠT** hoặc **KHÔNG**. Nến phòng thi (Entrade 1 phút, tới hết 21/07/2025) chỉ được mở sau khi khoá của ý
đã nằm trên GitHub, nên không máy nào thi lại được ý đó.

## Ai làm gì

| Việc | Ai | Ở đâu |
|---|---|---|
| Nghĩ ý, thử ở sân tập, viết `strategy/<tên>.py` | AI | phiên AI |
| Đăng ký (`register`) | bạn gõ lệnh AI đưa | nên là **máy sẽ thi**: lúc thi máy đo lại sân tập, nến khác lúc đăng ký thì phải đăng ký lại |
| Đọc hồ sơ, đọc code của ý, duyệt | **bạn** | trong chat |
| Ghi lời duyệt (`approve`), commit, push | AI | phiên AI |
| Thi (`run`) | **bạn** | **chỉ trên máy của bạn**: phiên AI trên cloud không đẩy được tag |

## Chuẩn bị một lần trên máy sẽ thi

Chạy trong thư mục Future-trading, đã bật `.venv`.

1. Tải nến (F1M đã có thì chỉ tải thêm tháng mới; F2M cần để đo chênh giá lúc đổi hợp đồng):

```bash
python scripts/import_entrade_1m.py
```

```bash
python scripts/import_entrade_1m.py --symbol VN30F2M
```

2. Thử đăng nhập GitHub (lệnh này không đẩy gì lên):

```bash
git push --dry-run https://github.com/pichu124/Future-trading.git HEAD:refs/heads/thu-dang-nhap
```

3. Nên làm trên GitHub: Settings → Rules → Rulesets → New tag ruleset, tên tag `exam/**` và `exam-result/**`, bật **Restrict deletions**,
   **Restrict updates**, **Block force pushes**; đừng bật Restrict creations, để trống danh sách được bỏ qua. Nhờ vậy không ai xoá hay ghi đè được khoá,
   kể cả lỡ tay. Kho riêng tư (private) cần gói trả tiền mới có mục này.

4. Bản kê nến (chỉ hash và số đếm), làm một lần trước ý đầu tiên, rồi commit và push file `research/exam/bars_manifest.json`:

```bash
python -m backtest.exam bars manifest
```

```bash
python -m backtest.exam bars check
```

5. Hai ô `exam.fill_cost` và `exam.stop_fill` trong `config/settings.yaml` phải được điền **sau kiểm toán chi phí lần 2**, trước ý đầu tiên. Còn trống thì
   `register` từ chối chạy. Điền rồi thì giữ nguyên cho mọi ý: máy từ chối ý mới nếu thước chấm khác lúc ý cũ được khoá.

## Một ý, từ đầu tới cuối

**Đăng ký.** Máy soát code, thử xem ý có nhìn trước hay nhớ ngày, nhớ mức giá cũ không, đo lãi ròng và số lệnh ở sân tập, so với các ý đã khoá. Mất vài phút:

```bash
python -m backtest.exam register 001 --strategy strategy.ten_file:TenLop --title "…" --kind "…" --reason "…" --source "…"
```

Đưa hai file máy vừa ghi lên GitHub: `research/exam/ideas/001.json` và `research/exam/yard_log.jsonl` (mỗi lần đo ở sân tập là một dòng, kể cả lần bị từ chối).

```bash
git add research/exam
```

```bash
git commit -m "Đăng ký ý 001"
```

```bash
git push
```

**Duyệt.** Bạn đọc hồ sơ `001.json` và file code của ý, rồi trả lời duyệt hoặc không. AI chép nguyên lời bạn, commit và push:

```bash
python -m backtest.exam approve 001 --words "…"
```

**Thi.** Trên máy sẽ thi (nếu là máy đang chạy bot thì chờ ngoài giờ giao dịch, vì máy sẽ bận), và đừng để máy ngủ:

```bash
git pull
```

```bash
python -m backtest.exam run 001
```

Máy diễn tập trên nến giả và đo lại sân tập, khoá trên GitHub, chấm, rồi in một chữ. Chấm xong sớm máy vẫn đợi đủ khung giờ nó báo (từ 10 phút trở lên): xong
nhanh hay chậm cũng làm lộ ý trượt vì sao. Cả lượt thường 15–20 phút, máy chậm thì lâu hơn.

Xem trạng thái mọi ý và kiểm khoá còn nguyên:

```bash
python -m backtest.exam list
```

## Khi có trục trặc

Chưa thấy dòng "Đã khoá ý …" thì gần như chắc chắn chưa mất lượt. Trường hợp duy nhất khó nói là mạng đứt đúng lúc đẩy khoá; gõ lại trên chính máy đó là biết.
Tắt máy, mất điện hay Ctrl+C lúc nào cũng được: gõ lại đúng lệnh cũ, kết quả không đổi.

| Máy nói | Nghĩa là | Làm gì |
|---|---|---|
| lời từ chối khác các dòng dưới | thiếu một điều kiện | sửa đúng điều nó nêu, gõ lại |
| `(git pull)` | GitHub có bản hồ sơ mới hơn | `git pull` rồi gõ lại |
| `nến sân tập trên máy này khác lúc đăng ký`, `đo lại ở sân tập ra khác hồ sơ` | hồ sơ được đo trên nến khác | đăng ký và duyệt lại trên máy này, không tốn lượt |
| `sẽ chạy thay module cùng tên` | có file lạ ở gốc repo hoặc trong thư mục code | dời file đó đi chỗ khác |
| `chưa đẩy được tag`, `không đọc được tag trên GitHub` | mạng hoặc đăng nhập | kiểm mạng, đăng nhập, gõ lại **trên chính máy đó** |
| `chưa chấm xong` | đã khoá, chưa có kết quả; không phải KHÔNG | làm theo lời báo rồi gõ lại đúng lệnh cũ |
| `đã khoá trên Python …` | máy đã đổi bản Python sau khi khoá | cài đúng bản đó rồi gõ lại |
| `đã được mở ở nơi khác` | máy kia đã khoá | thi tiếp ở máy kia; máy kia hỏng hẳn thì thêm `--take-over` |
| `đã khoá cho một hồ sơ KHÁC` | số ý này đã dùng cho một bản khác | `git pull`; vẫn vậy thì đăng ký bằng số chưa dùng |
| `máy chấm hỏng` | lỗi của chương trình, không phải của ý | gõ lại một lần; vẫn vậy thì dán dòng đó vào phiên AI (không có giá nào trong đó) |
| `đã bị xoá` / `đã bị ghi đè` | có người đụng vào khoá | dừng, đừng thi thêm ý nào, báo trong phiên AI |

Máy chấm hỏng mà phải sửa code thì AI hỏi bạn trước. Sửa xong, ý đó đăng ký lại bằng **số mới** và mất thêm một lượt; số cũ nằm lại là "đã khoá, chưa có kết quả".

## Đừng làm

- Đừng xoá thư mục `state/exam/` và đừng đặt nó trong Dropbox.
- Đừng tự tạo tag hay nhánh tên `exam`, `exam/…`, `exam-result/…`.
- Đừng mở kho nến Entrade tới 21/07/2025 để xem hay thử, dù bằng công cụ nào. Hàng rào ngày chỉ chặn nhầm lẫn, không chặn được người cố ý.
- Đừng dán báo cáo của ý ĐẠT (`phong-thi/<mã>.html` trong thư mục người dùng) vào phiên AI trước khi chạy thử xong.

## Thêm hay sửa code khi có ý đang chờ thi

Hồ sơ đóng băng mọi thư mục code, kể cả `strategy/` và lịch nghỉ. Thêm một file chiến lược khác, sửa máy chấm hay cập nhật `config/holidays.yaml` thì ý đã đăng ký mà
chưa thi phải đăng ký và duyệt lại (không tốn lượt). Vì vậy: đăng ký xong thì thi sớm, đừng gom nhiều ý.

## Máy không bắt được gì

- Ý thuộc lòng lịch sử bằng cách tính vòng, ví dụ nhận ra một ngày cũ nhờ hình dạng giá của nó. Máy đã cấm gọi tên ngày, quá 60 con số, ngưỡng theo mức giá và nhớ
  quá 60 phiên; phần còn lại do **người duyệt đọc code**. Chạy thử trên phiên mới là chốt cuối.
- Code cố tình phá Python. Ý chạy trong một tiến trình riêng, không đọc được file, không lên mạng, máy chấm chỉ nhận tín hiệu của nó; nhưng đó là hàng rào chặn
  đường tắt, không phải nhà tù.
- Khoá mới nhất bị xoá, nếu nhìn từ máy khác với máy đã thi. Bộ luật tag ở bước 3 chặn việc này.
- "Khoảng một ý mỗi tháng" không do máy ép.
- Ngày giá chạm trần hoặc sàn: máy chấm vẫn cho khớp như ngày thường.
