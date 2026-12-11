# Tự doanh phái sinh VN30F — DNSE MCP (lưu thô, chỉ cho research)

Nguồn: connector DNSE MCP, `transaction_statistic_type=proprietary_trading` (kiểm 11/12/2026, docs/broker_notes.md
nhánh code). Mỗi lần gọi chỉ trả **20 phiên gần nhất** ⇒ lưu mỗi ngày giao dịch (tác vụ hẹn giờ 15:47).

Mỗi thư mục `YYYY-MM-DD/` (ngày lấy, giờ VN) giữ response NGUYÊN VĂN:
- `net_VN30F1M_volume.json`, `net_VN30F1M_value.json` — `price_get_derivative_net_transaction`, contract_type VN30F1M:
  mua / bán / ròng theo ngày (khối lượng HĐ; giá trị VND), nối HĐ khi roll.
- `cum_<KRX>_volume.json` — `price_get_derivative_cumulative` cho F1M và F2M (mã KRX; mã `VN30FYYMM` trả toàn 0):
  luỹ kế từ niêm yết.

Lưu ý:
- Khoá trùng giữa các ngày (cửa sổ 20 phiên chồng nhau) ⇒ khi dùng, ghép theo ngày, ưu tiên bản lấy muộn nhất.
- `foreign_block` của DNSE MCP trả toàn 0 (11/12/2026) ⇒ KHÔNG lưu; số khối ngoại lấy từ SSI.
- Số tự doanh chưa đối chiếu với nguồn độc lập ❓. Không dùng cho bot / gói regime shadow đang chốt.
- `investor_id` của tài khoản không ghi ở đây.
