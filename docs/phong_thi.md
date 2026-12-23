# Phòng thi: chấm mỗi ý trong ngày đúng một lần

Luật đã duyệt: CLAUDE.md mục 6b; con số đầy đủ ở `research/log.md`, mục 23/12/2026. Code: `backtest/exam/` và `backtest/fence.py`.

Ý nào thi xong cũng chỉ nhận một chữ, **ĐẠT** hoặc **KHÔNG**. Nến phòng thi (Entrade 1 phút, tới hết 21/07/2025) chỉ được mở sau khi khoá của ý
đã nằm trên GitHub, nên không máy nào thi lại được ý đó.

## Ai làm gì

| Việc | Ai | Ở đâu |
|---|---|---|
| Nghĩ ý, thử ở sân tập, viết `strategy/<tên>.py` | AI | phiên AI |
| Đăng ký (`register`) | AI | phiên AI hoặc máy của bạn, cần kho nến sân tập |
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
   `register` và `run` từ chối chạy.

## Một ý, từ đầu tới cuối

Đăng ký. Máy tự soát code, thử nhìn trước, thử mức giá, đo lãi ròng và số lệnh ở sân tập:

```bash
python -m backtest.exam register 001 --strategy strategy.ten_file:TenLop --title "…" --kind "…" --reason "…" --source "…"
```

Bạn đọc `research/exam/ideas/001.json` và file code của ý, rồi trả lời duyệt hoặc không. AI chép nguyên lời bạn:

```bash
python -m backtest.exam approve 001 --words "…"
```

Sau khi đã commit và push, trên máy sẽ thi (nếu là máy đang chạy bot thì chờ ngoài giờ giao dịch, vì máy sẽ bận):

```bash
git pull
```

```bash
python -m backtest.exam run 001
```

Máy diễn tập trên nến giả, khoá trên GitHub, chấm, rồi in một chữ; cả lượt khoảng 5–10 phút. Xem trạng thái mọi ý và kiểm khoá còn nguyên:

```bash
python -m backtest.exam list
```

## Khi có trục trặc

| Máy nói | Nghĩa là | Làm gì |
|---|---|---|
| lời từ chối trước dòng "Đã khoá" | chưa mất lượt | sửa đúng điều nó nêu, gõ lại |
| `chưa đẩy được tag` | chưa đọc nến; mạng hoặc đăng nhập | kiểm mạng, đăng nhập, gõ lại **trên chính máy đó** |
| `chưa chấm xong` | đã khoá, chưa có kết quả; không phải KHÔNG | làm theo lời báo rồi gõ lại đúng lệnh cũ; kết quả không đổi |
| `đã được mở ở nơi khác` | máy kia đã khoá | thi tiếp ở máy kia; máy kia hỏng hẳn thì thêm `--take-over` |
| `máy chấm hỏng` | lỗi của chương trình, không phải của ý | dán dòng đó vào phiên AI (không có giá nào trong đó) |
| `đã bị xoá` / `đã bị ghi đè` | có người đụng vào khoá | dừng, đừng thi thêm ý nào, báo trong phiên AI |

Tắt máy, mất điện hay Ctrl+C lúc đang chấm đều được: gõ lại đúng lệnh cũ.

## Đừng làm

- Đừng xoá thư mục `state/exam/` và đừng đặt nó trong Dropbox.
- Đừng tự tạo tag hay nhánh tên `exam`, `exam/…`, `exam-result/…`.
- Đừng mở kho nến Entrade tới 21/07/2025 để xem hay thử, dù bằng công cụ nào. Hàng rào ngày chỉ chặn nhầm lẫn, không chặn được người cố ý.
- Đừng dán báo cáo của ý ĐẠT (`phong-thi/<mã>.html` trong thư mục người dùng) vào phiên AI trước khi chạy thử xong.

## Máy không bắt được gì

- Ý thuộc lòng lịch sử bằng cách tính vòng (đếm phiên, suy ra ngày từ kiểu giá). Máy đã cấm hằng số ngày tháng, quá nhiều con số và ngưỡng theo mức giá; phần
  còn lại do **người duyệt đọc code**. Chạy thử trên phiên mới là chốt cuối.
- Khoá mới nhất bị xoá, nếu nhìn từ máy khác với máy đã thi. Bộ luật tag ở bước 3 chặn việc này.
- "Khoảng một ý mỗi tháng" không do máy ép.
- Ngày giá chạm trần hoặc sàn: máy chấm vẫn cho khớp như ngày thường.
