# Dữ liệu ngày từng HĐTL VN30 — SSI `marketdata_list_daily_stock_infor` (lưu thô, cho research/backtest)

Vì sao: SSI chỉ cho lùi tối đa 730 ngày ⇒ số khối ngoại từng hợp đồng sẽ mất nếu không lưu. Mỗi dòng có OHLC, khối
lượng, khớp lệnh / thoả thuận, **khối ngoại mua/bán** (KL + giá trị), số lệnh đặt mua/bán.

Mỗi thư mục `YYYY-MM-DD/` (ngày lấy, giờ VN) giữ response NGUYÊN VĂN, tên `<KRX>_<range>_p<trang>.json`
(symbol = mã KRX, `pageSize=200`):
- `2026-12-11/`: bản đầu, range 1y toDate 10/12/2026 cho 4 HĐ niêm yết (lấy sáng 11/12 cho regime shadow).
- Từ đó hằng ngày (tác vụ 15:47): range 3m cho 4 HĐ niêm yết (F1M/F2M/F1Q/F2Q) ⇒ lỡ vài ngày vẫn tự lấp.

Lưu ý khi dùng:
- **Mỗi ngày xuất hiện HAI dòng giống nhau** trong response ⇒ khử trùng theo (symbol, trading_date).
- Cửa sổ các ngày chồng nhau ⇒ ghép theo ngày, ưu tiên bản lấy muộn nhất.
- Vài phiên HĐ còn xa tháng (KL rất nhỏ) không có trường `foreign_*` ⇒ là THIẾU, không phải 0.
- Ngày 24/11/2026 là ngày nghỉ (không phải thiếu). `scripts/foreign_futures_position.py` (nhánh code) đọc đúng khuôn này.
