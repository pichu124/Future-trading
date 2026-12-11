# Dữ liệu ngày từng HĐTL VN30 — SSI `marketdata_list_daily_stock_infor` (lưu thô, cho research/backtest)

Vì sao: SSI chỉ cho lùi tối đa 730 ngày ⇒ số khối ngoại từng hợp đồng sẽ mất nếu không lưu. Mỗi dòng có OHLC, khối
lượng, khớp lệnh / thoả thuận, **khối ngoại mua/bán** (KL + giá trị), số lệnh đặt mua/bán.

Mỗi thư mục `YYYY-MM-DD/` (ngày lấy, giờ VN) giữ response NGUYÊN VĂN, tên `<KRX>_<range>_p<trang>.json`
(symbol = mã KRX, `pageSize=200`):
- `2026-12-11/`: bản đầu, range 1y toDate 10/12/2026 cho 4 HĐ niêm yết (lấy sáng 11/12 cho regime shadow), cộng tải
  bù MỌI HĐ đáo hạn 12/2024 → 11/2026 (range 1y, toDate = ngày đáo hạn; SSI chỉ cho lùi 730 ngày):
  - HĐ giao dịch trước KRX (≈ trước 05/2025) nằm dưới **tên cũ** `VN30FYYMM` (VN30F2412…2506, 2509, 2512); file mã
    KRX tương ứng (`41I1EC000`, `41I1F1000`…) RỖNG — giữ lại để ghi nhận đã hỏi.
  - HĐ sau KRX dưới mã KRX (`41I1F7000`…); hỏi bằng tên cũ ⇒ rỗng (VN30F2507/2508/2603/2606 đã thử).
- Từ đó hằng ngày (tác vụ 15:47): range 3m cho 4 HĐ niêm yết (F1M/F2M/F1Q/F2Q) ⇒ lỡ vài ngày vẫn tự lấp.

Lưu ý khi dùng:
- Mã KRX: **mỗi ngày HAI dòng** — dòng đủ (`close_raw` ≠ "0") và dòng có `close_raw`/`close_price_adjusted`/`*_raw` = 0;
  OHLC, KL, khối ngoại giống nhau ⇒ giữ dòng `close_raw` ≠ "0".
- Mã tên cũ: mỗi ngày MỘT dòng và `close_raw` LUÔN "0" ⇒ không được lọc theo `close_raw`
  (`scripts/foreign_futures_position.py` hiện lọc như vậy ⇒ ra 0 với file tên cũ; dùng script đó chỉ cho mã KRX).
- Cửa sổ các ngày chồng nhau ⇒ ghép theo ngày, ưu tiên bản lấy muộn nhất.
- Phiên HĐ còn xa tháng (KL rất nhỏ) thường không có trường `foreign_*` (HĐ quý tên cũ thiếu tới ~80/170 phiên) ⇒
  là THIẾU, không phải 0.
- Ngày 24/11/2026 là ngày nghỉ (không phải thiếu). `scripts/foreign_futures_position.py` (nhánh code) đọc đúng khuôn này.
