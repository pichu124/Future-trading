# Kiểm toán khả thi: vàng, dầu, coin (01/12/2026)

Câu hỏi: ngoài VN30F, có thị trường nào giao dịch intraday **hợp pháp từ Việt Nam**, **tự động được** (có API), chi phí
**không tệ hơn** VN30F, để nghiên cứu song song không?

Chỉ là tài liệu — chưa viết code, chưa đổi mục tiêu trong `CLAUDE.md`. Không tính vào `n_trials` (chưa thử tín hiệu nào).

**Giới hạn nguồn.** Tra cứu bằng tìm kiếm web ngày 01/12/2026. Mạng của phiên cloud chặn mxv.com.vn, cmegroup.com,
thuvienphapluat.vn, portal.mof.gov.vn ⇒ phần lớn dữ kiện lấy từ đoạn trích kết quả tìm kiếm và báo chí, **chưa đọc
nguyên văn văn bản pháp luật**. Mọi mục ❓ phải được xác minh (văn bản gốc hoặc xác nhận bằng văn bản của sở/công ty
môi giới) trước khi dựa vào. Đây không phải tư vấn pháp lý.

## 1. Kết luận

**Tại 01/12/2026, không thị trường nào trong ba thị trường có đường giao dịch vừa hợp pháp vừa tự động được.**
Giữ VN30F là thị trường duy nhất; xem lại khi một trong các "điều kiện mở lại" ở mục 5 xảy ra.

| | VN30F (mốc) | Vàng | Dầu | BTC/ETH |
|---|---|---|---|---|
| Kênh hợp pháp trong nước | ✅ HNX qua DNSE/SSI | ❌ MXV không niêm yết vàng; sàn vàng quốc gia chưa mở | ❌ MXV ngừng WTI/Brent từ 27/05/2024, chưa thấy niêm yết lại | ❌ chưa sàn nào được cấp phép (tới 18/10/2026) |
| Kênh nước ngoài | — | CFD (Exness…): không được cấp phép, chuyển ngoại tệ trái phép có thể bị phạt | như vàng | Binance…: Nghị định 284/2026 (hiệu lực 01/09/2026) phạt giao dịch không qua tổ chức được cấp phép ❓ |
| API cho cá nhân | ✅ DNSE, SSI | — (MXV qua CQG, chưa thấy API cho cá nhân ❓) | như vàng | sàn trong nước chưa có |
| Bán khống | ✅ | — | — | thí điểm nhiều khả năng **không** cho phái sinh/ký quỹ ❓ |
| Chi phí khứ hồi / biên độ ngày | **2,3–3,0 %** | ~2,8 % (tham chiếu CME, không giao dịch được) | ~4–6 % ❓ (tham chiếu, đã bị gỡ) | Binance perp taker ~2,5–3,7 %, maker ~1,0–1,5 %; sàn VN: thuế 0,1 %/lần bán + phí chưa công bố |
| Dữ liệu nghiên cứu miễn phí | ✅ đang tự ghi | CME trả phí | CME trả phí | ✅ data.binance.vision (1m, trades, aggTrades) |

Nhận xét chính:
- **Chi phí tương đối không rẻ hơn VN30F.** Đo bằng "chi phí khứ hồi / biên độ ngày" — thước đo đã dùng ở kiểm toán
  chi phí VN30F — vàng và BTC (lệnh taker) cùng tầm 2,5–3,7 %, tức không có lợi thế chi phí nào. Chỉ lệnh maker trên
  Binance perp rẻ hơn rõ, nhưng đó là kênh có rủi ro pháp lý.
- **Coin hợp pháp trong tương lai có thể còn đắt hơn**: sàn được cấp phép theo NQ 05/2025 nhiều khả năng chỉ spot, chỉ
  mua (không short), thuế 0,1 % mỗi lần bán + phí sàn chưa biết ⇒ chi phí khứ hồi ≥ 0,2 % so với biên độ ngày ~2,7–4 %
  ⇒ ≥ 5–8 % biên độ, kém VN30F.
- **Thị trường cạnh tranh hơn**: vàng, dầu, BTC là các thị trường thanh khoản nhất thế giới, đầy quỹ lớn/HFT ⇒ khó có
  lợi thế intraday từ nến 1 phút hơn VN30F.

## 2. Vàng

- **MXV không có hợp đồng vàng.** Kim loại trên MXV: bạc, bạc micro, đồng, đồng mini, bạch kim (liên thông COMEX/NYMEX)
  — nguồn: bảng mã Finhay 2026 ❓.
- **Sàn vàng quốc gia**: Công điện 06/CĐ-TTg (24/01/2026) yêu cầu thành lập; kế hoạch NHNN 3 giai đoạn (vàng nguyên liệu
  → vàng miếng → phái sinh sau cùng). Chưa thấy xác nhận đã vận hành ❓. Phái sinh vàng cho cá nhân, nếu có, là giai
  đoạn cuối.
- Quy định vàng vật chất: NĐ 24/2012 sửa bởi NĐ 232/2025 (bỏ độc quyền vàng miếng) và NĐ 390/2026 (hiệu lực 16/10/2026:
  mua bán từ 5 triệu đồng/ngày phải không dùng tiền mặt) — không phải kênh intraday.
- CFD vàng qua sàn nước ngoài: NHNN chưa cấp phép nền tảng forex nào; nhà đầu tư không được bảo vệ; chuyển ngoại tệ ra
  nước ngoài trái phép có thể bị phạt 30–50 triệu đồng (NĐ 88/2019 sửa bởi NĐ 23/2023 — theo tóm tắt của công ty luật ❓).
- Tham chiếu (không giao dịch được từ VN): CME Micro Gold MGC 10 oz, bước $0,10 = $1/HĐ; biên độ ngày XAUUSD 2026 trung
  bình ~$120 (2,6 %), trung vị ~$100 ⇒ ~$1.000/MGC/ngày. Nếu phí ~350.000đ/lượt (≈ $13,5, nguồn không rõ ngày ❓) + 1 tick
  trượt ⇒ khứ hồi ≈ $29 ≈ 2,8 % biên độ trung vị.

## 3. Dầu

- **MXV ngừng giao dịch Brent, WTI, khí tự nhiên, RBOB từ 27/05/2024** (QĐ 393/QĐ/TGĐ-MXV, TB 394/TB/TGĐ-MXV ngày
  24/05/2024 — nguồn thứ cấp ❓). Chưa thấy thông báo niêm yết lại tới 12/2026 ❓; MXV vẫn đăng giá WTI/Brent trong bản
  tin MXV-Index nhưng đó không phải hợp đồng giao dịch được.
- **Khung pháp lý mới**: NĐ 302/2026/NĐ-CP (ban hành 01/08/2026, hiệu lực 15/09/2026) thay NĐ 158/2006 và 51/2018;
  giao dịch trên sở nước ngoài phải qua sở trong nước đăng ký liên thông. Danh mục hàng hoá theo NĐ mới ❓.
- Tham chiếu: Micro WTI MCL 100 thùng, bước $0,01 = $1/HĐ, spread thường 1 tick (1–2 tick ban đêm/quanh báo cáo EIA ❓).
  Phí cũ ~150.000đ/lượt ❓. Biên độ ngày MCL 2026 ❓ (ước $2–3/thùng ⇒ $200–300/HĐ ⇒ chi phí ~4–6 %, CHƯA kiểm).
- Giờ giao dịch (CME, tự quy đổi): mùa đông giờ VN từ 06:00 thứ Hai tới 05:00 thứ Bảy, nghỉ 05:00–06:00 mỗi ngày; mùa hè
  sớm hơn 1 giờ — tức phần lớn thanh khoản rơi vào ban đêm giờ VN, không chồng giờ với VN30F.

## 4. Coin (BTC/ETH)

- **Luật Công nghiệp công nghệ số 71/2025/QH15** (hiệu lực 01/01/2026), Chương V Điều 46–48: thừa nhận "tài sản mã hoá"
  (BTC, ETH thuộc nhóm này). Nguyên văn ❓.
- **NQ 05/2025/NQ-CP** (hiệu lực 09/09/2025, thí điểm 5 năm): chỉ giao dịch qua tổ chức được Bộ Tài chính cấp phép,
  thanh toán VND; vốn tối thiểu sàn 10.000 tỷ đồng, tối đa 5 sàn. 5 hồ sơ hợp lệ (VIXEX, LPEX, CAEX, TCEX, Tài sản số
  Việt Nam); TCEX qua vòng 1 (~05/2026). **Tới 18/10/2026 chưa tổ chức nào được cấp phép** (hỏi đáp Bộ Tài chính);
  một nguồn thứ cấp nói hạn hoàn tất 05/2027 ❓.
- **Sàn nước ngoài**: NQ 05 cho 6 tháng chuyển tiếp tính từ khi tổ chức ĐẦU TIÊN được cấp phép (chưa bắt đầu chạy).
  Nhưng NĐ 284/2026/NĐ-CP (hiệu lực 01/09/2026) được báo chí đưa tin phạt 30–50 triệu đồng nhà đầu tư trong nước giao
  dịch không qua tổ chức được cấp phép ❓ — quan hệ giữa hai mốc này chưa rõ.
- **Thuế**: TNCN 0,1 % trên giá chuyển nhượng mỗi lần (TT 32/2026/TT-BTC hiệu lực 27/03/2026; TT 41/2026 về khấu trừ).
- **Phái sinh/ký quỹ/bán khống trên sàn được cấp phép**: nhiều khả năng chưa cho phép trong thí điểm ❓ ⇒ chỉ mua.
- **API sàn trong nước**: chưa có tài liệu nào (chưa có sàn).
- Tham chiếu Binance (không khuyến nghị dùng — rủi ro pháp lý): spot 0,10 % maker/taker; USDⓈ-M perp maker 0,02 %, taker
  0,05 %; funding mỗi 8 giờ (lãi cơ sở 0,01 %/kỳ); spread BTCUSDT thường 1 tick. Biên độ ngày BTC trung bình 30 ngày
  ~2,7 % (08/11/2026), 3 tháng ~3,3–4,0 %; biến động thực hiện 30 ngày 2026 dao động 22–84 %/năm.
- Dữ liệu miễn phí: data.binance.vision (spot: trades, aggTrades, klines 1m; USDⓈ-M thêm bookTicker, fundingRate…;
  zip CSV + checksum). Năm bắt đầu và klines 1s ❓. Mạng cloud hiện chưa thử truy cập host này.

## 5. Điều kiện mở lại (theo dõi; khi xảy ra thì cập nhật file này trước khi viết code)

1. **Coin**: tổ chức đầu tiên được cấp phép **và** công bố biểu phí + API cho cá nhân + cho phép giao dịch tự động.
   Khi đó tính lại chi phí khứ hồi / biên độ ngày (gồm thuế 0,1 %); chỉ mua ⇒ chiến lược phải long-only.
2. **Dầu**: MXV niêm yết lại WTI/Brent (micro) theo NĐ 302/2026 **và** có công ty thành viên cấp API (CQG API/FIX) cho
   cá nhân.
3. **Vàng**: sàn vàng quốc gia (hoặc MXV) mở hợp đồng phái sinh vàng cho cá nhân, có API.
4. Văn bản hướng dẫn làm rõ NĐ 284/2026 với cá nhân dùng sàn nước ngoài — chỉ để biết rủi ro, không làm thay đổi kết
   luận "không dùng kênh chưa được cấp phép".

## 6. Câu hỏi gửi MXV / công ty thành viên (nếu muốn xác minh nhanh)

1. Theo NĐ 302/2026, MXV có (hoặc sắp) niêm yết lại Micro WTI / Brent không? Có hợp đồng vàng nào cho cá nhân không?
2. Biểu phí hiện hành (phí sở + phí môi giới, VND/HĐ/lượt) và ký quỹ ban đầu (VND) cho các hợp đồng micro.
3. Cá nhân có được cấp API (CQG API, FIX) để đặt lệnh tự động không? Quy định MXV có cấm giao dịch tự động không?
4. Thuế TNCN với lãi giao dịch hàng hoá qua MXV; điều kiện rút lãi (VND).
5. Dữ liệu 1 phút / tick lịch sử và realtime: lấy ở đâu, giá bao nhiêu.

## 7. Nếu sau này mở lại: phần tái dùng được từ repo này

Dùng lại: `backtest/` (engine, `validation`, `power`, `signal_study`, `signal_calibration`, `cost_audit` — đổi tham số bước
giá/phí), `risk/risk_manager.py` (luật chung), `utils/atomic_io.py`, `monitoring/`. Phải viết mới: adapter broker, lịch
phiên (24/5 hoặc 24/7, giờ mùa hè/đông Mỹ), quy cách hợp đồng, recorder cho feed mới. Mọi thị trường mới phải đăng ký
trước trong `research/log.md` và **cộng vào `n_trials` chung**, không bắt đầu lại từ 0.
