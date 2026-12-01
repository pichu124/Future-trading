# Thị trường ngoài VN30F — nguồn dữ liệu (CHỈ NGHIÊN CỨU)

Bối cảnh và giới hạn pháp lý: `research/feasibility_other_markets.md`. Cửa sổ IS/OOS và chi phí chốt trước:
`research/log.md` (mục "Nghiên cứu BTC + vàng", 01/12/2026). Không có adapter broker nào cho các thị trường này.

## Binance public data — BTCUSDT (`scripts/import_binance_klines.py`)

- URL: `https://data.binance.vision/data/spot/monthly/klines/<SYM>/1m/<SYM>-1m-YYYY-MM.zip` (+ `.CHECKSUM` sha256);
  USDⓈ-M: `data/futures/um/monthly/klines/...`. Tháng chưa có ⇒ 404.
- CSV 12 cột: open_time, open, high, low, close, volume (base), close_time, quote_volume, trades, taker_buy_base,
  taker_buy_quote, ignore. File futures có dòng tiêu đề (từ ~2022) ❓; spot không.
- Mốc thời gian spot: mili giây tới 2024, **micro giây từ 01/01/2025** (nguồn: repo binance-public-data) ❓ — script nhận
  cả hai, đơn vị khác ⇒ dừng.
- Kho: `data/ext/binance/spot/ohlc1m/BTCUSDT/<YYYY-MM-DD>.parquet` (ngày UTC). `volume` = USDT làm tròn; giữ
  `base_volume`, `quote_volume`, `trades`, `taker_buy_base`.
- Binance có lúc nghỉ bảo trì ⇒ ngày < 1440 phút được liệt kê khi nhập.
- **Đã nhập 01/12/2026 (laptop `D:\Future-trading`)**: 106 tháng 2018-01 → 2026-10, 4.637.375 nến / 3.226 ngày UTC
  (đủ ngày; thiếu 8.065 phút = 0,17 %), 0 dòng hỏng, 0 trùng; 31 ngày < 1440 phút — trùng các lần Binance dừng hệ thống
  (08–09/02/2018, 15/05/2019…). Tháng 2026-11 chưa có trên server (file tháng đăng sau khi hết tháng) — thuộc OOS-B.
- Chỗ thiếu phút: `collect_ext` bỏ quan sát mà kỳ nắm giữ bắc qua chỗ thiếu (`info["gap_dropped"]`).

## Dukascopy — XAUUSD (`scripts/import_dukascopy_ticks.py`)

- URL theo giờ: `https://datafeed.dukascopy.com/datafeed/<SYM>/<YYYY>/<tháng 00–11>/<DD>/<HH>h_ticks.bi5` (tháng
  đếm từ 0). Giờ trống ⇒ file rỗng.
- `.bi5` = LZMA; bản ghi 20 byte big-endian `>IIIff`: ms từ đầu giờ, ask, bid (số nguyên), ask_vol, bid_vol. Mốc UTC ❓.
- Hệ số chia giá XAUUSD = 1000 ❓ (chưa có tài liệu chính thức; script kiểm giá trong [200, 20000], sai ⇒ dừng).
  Kiểm lần đầu: so vài nến với giá vàng công bố cùng ngày.
- Kho: `data/ext/dukascopy/ohlc1m/XAUUSD/<YYYY-MM-DD>.parquet` (ngày UTC); OHLC giá giữa + `bid_close`, `ask_close`,
  `spread_mean`, `spread_max`, `n_ticks`; `volume=0`, `volume_reliable=False` (volume nhà cung cấp, không phải khớp).
- Khối lượng tải: ~24 request/ngày × ~6 ngày/tuần ⇒ 2016–2026 khoảng 80–95 nghìn request; nghỉ 0,2 s ⇒ vài giờ.
  Ctrl+C rồi chạy lại cùng lệnh để tiếp (file đã tải được dùng lại).
- Đây là giá CFD/ECN của Dukascopy, không phải sổ lệnh CME/MXV ⇒ spread chỉ là tham chiếu.
- Máy chủ Dukascopy chậm/bóp tốc độ (01/12/2026 laptop: hết 30 s chờ ở giờ thứ 3). Từ bản này: chờ 60 s, thử 5 lần
  (nghỉ 2/4/8/16 s), User-Agent chung chung; giờ lỗi bỏ qua (không ghi file) và liệt kê cuối lượt — chạy lại cùng lệnh
  để tải bù; 2 ngày liền lỗi hết ⇒ dừng.

## Dukascopy — nến 1 phút BID/ASK theo ngày (`scripts/import_dukascopy_candles.py`) — cách mặc định cho vàng

- Đo 01/12/2026 trên laptop: ~14 s/yêu cầu (độ trễ, file chỉ ~14 KB) ⇒ tải tick theo giờ cho IS (~37 nghìn yêu cầu)
  mất ~6 ngày. Nến theo ngày: 2 file/ngày (BID, ASK) ⇒ ~2.600 yêu cầu cho IS, tải song song `--workers 4`.
- URL: `…/datafeed/<SYM>/<YYYY>/<tháng 00–11>/<DD>/{BID,ASK}_candles_min_1.bi5`; bản ghi 24 byte `>IIIIIf`: giây từ đầu
  ngày, open, close, low, high, volume — thứ tự ❓, script kiểm low ≤ open/close ≤ high mọi phút (sai ⇒ dừng).
- Kho: cùng `data/ext/dukascopy/ohlc1m/XAUUSD/`, `source=dukascopy_m1`; `spread_mean` = spread lúc ĐÓNG phút (không phải
  trung bình tick); `lp_volume` = volume nhà cung cấp (hồ sơ thanh khoản theo giờ, không phải khối lượng khớp). Phút
  hai phía volume 0 bị bỏ (không có báo giá mới).
- File thô: `data/ext/dukascopy/raw_m1/`. Bộ tải tick (`import_dukascopy_ticks.py`) giữ lại cho phân tích chi tiết.

## Mạng

Mạng phiên cloud của Claude chặn cả `data.binance.vision`, `api.binance.com` lẫn `datafeed.dukascopy.com` (thử
01/12/2026) ⇒ tải và nhập chạy trên máy người dùng (desktop, `E:\Future-trading`).
