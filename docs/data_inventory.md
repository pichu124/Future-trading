# Kiểm kê dữ liệu — lưu ở đâu, tải lại thế nào (11/12/2026)

Mục tiêu (người dùng yêu cầu 11/12/2026): mọi dữ liệu dùng để phân tích thị trường đều có **bản lưu dùng lại được**
(trên GitHub hoặc trên máy + bản sao). Nguồn chỉ cho xem một cửa sổ ngắn (20 phiên, 730 ngày, tin tức) ⇒ phải lưu định kỳ.

## A. Trên GitHub (bền, dùng ở mọi máy)

Nhánh `claude/ssi-bar-archive` (chỉ dữ liệu, không code):

| Thư mục | Nội dung | Nguồn | Lịch | Ghi chú |
|---|---|---|---|---|
| `ssi/ohlc1m/`, `ssi/index1m/` | Nến 1 phút VN30F + chỉ số | SSI MCP intraday | Sáng thứ Bảy | `docs/ssi_archive.md` |
| `ssi_daily/` | Dữ liệu ngày TỪNG HĐ: OHLC, KL, khớp/thoả thuận, **khối ngoại** mua/bán | SSI `daily_stock_infor` | 15:47 T2–T6 (3m, 4 HĐ niêm yết) | Bản đầu: 1y 4 HĐ hiện tại + mọi HĐ đáo hạn từ 12/2024 (mã KRX sau 05/2025, mã `VN30FYYMM` trước đó). Xem `ssi_daily/README.md` |
| `dnse_prop/` | **Tự doanh** phái sinh VN30F1M theo ngày (KL + giá trị) và luỹ kế F1M/F2M | DNSE MCP (cần `investorId` production) | 15:47 T2–T6 | Nguồn chỉ trả 20 phiên. `foreign_block` của DNSE = 0 ⇒ không lưu |
| `market_daily/` | Chỉ số ngày VN30/VNINDEX, tỷ giá VCB, khối ngoại rổ VN30 (Finhay), danh sách HĐ (DNSE), **tin Finhay trong ngày** | SSI / Finhay / DNSE MCP | 15:47 T2–T6 | Tin là dữ liệu dễ mất nhất |

Nhánh `claude/regime-shadow-calls`: `research/regime_calls/YYYY-MM-DD.json` — mỗi sáng lưu NGUYÊN VĂN gói dữ liệu
trước giờ mở (`inputs.data_pack`: OHLC 10 phiên, basis, khối ngoại, tin 15:00 D-1→sáng, thế giới qua đêm, tin
cafef/vnexpress/MarketWatch) cùng nhận định. Đây là bản lưu tin buổi tối/sáng. Từ 18/12/2026 (gói v2) có thêm tự doanh
VN30F1M 10 phiên (DNSE); bản thô nguyên văn của số đó nằm ở `dnse_prop/` nhánh lưu trữ.

## B. Trên máy chạy bot (laptop) — `paths.data_dir`

| Thư mục | Nội dung | Ghi bởi |
|---|---|---|
| `data/raw/YYYY-MM-DD/` | Tick + bid/ask (feed DNSE) | `recorder/tick_recorder.py` (task Recorder 08:20) |
| `data/history/` | Nến 1 phút DNSE | `scripts/download_today.py` (15:30) |
| `data/open_interest/` | OI từng HĐ (DNSE secdef) | `recorder/open_interest.py` qua `download_today.py` (15:30) + `record_oi.py` (08:15, dự phòng); đọc bằng `daily_oi` |
| `data/ext/` | Basis ngày (Entrade, từ 2018), khối ngoại rổ VN30 (CafeF, từ 2012), dữ liệu ngoài khác | script `import_*.py`, chạy tay — tải lại được |

**Bản sao:** `download_today.py` sao lưu một chiều `data/` → `paths.backup_dir` mỗi chiều (`utils/backup.py`: chép file
mới/đổi, không bao giờ xoá). Đích (người dùng chọn 11/12/2026): Google Drive, thư mục `future-trading-backup` trong My
Drive, qua Google Drive for desktop — `G:/My Drive/future-trading-backup/{host}/data`. Bot không đọc thư mục này nên
không vi phạm mục 3b. Ổ chưa gắn / sai đường dẫn ⇒ Telegram "sao lưu lỗi".

## C. Tải lại được bất cứ lúc nào (không cần lưu định kỳ)

| Dữ liệu | Cách tải | Giới hạn |
|---|---|---|
| Giá thế giới (S&P, Nasdaq, VIX, dầu, vàng, DXY, Nikkei…) | `scripts/overnight_pack.py` / Yahoo | Lịch sử dài |
| Basis ngày, F1M/F2M liên tục | `scripts/import_basis_daily.py` | Từ 08/2018 |
| Khối ngoại rổ VN30 | `scripts/import_foreign_flow.py` (CafeF) | Từ 2012, thủng 02/2019–07/2021 |
| Nến 1 phút DNSE | `scripts/download_history.py` | Theo hạn mức DNSE |
| Dữ liệu ngày từng HĐ (SSI) | SSI MCP `daily_stock_infor` | **Chỉ 730 ngày** ⇒ đã lưu ở mục A |

## Chưa có nguồn

- Tự doanh phái sinh trước 12/11/2026 (DNSE chỉ trả 20 phiên).
- OI trước 11/12/2026 (bắt đầu chụp từ hôm đó). OI DNSE cập nhật ~15:25 sau phiên: gán theo `source_time`
  (08:00 ⇒ OI D-1; ≥ 14:45 ⇒ OI D) — docs/broker_notes.md.
