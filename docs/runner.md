# Chạy bot — `live/runner.py` (paper và live)

> Lệnh Telegram: `/kill`, `/status`, `/pnl`, `/help`, và `/otp [dnse|ssi] <mã>` — chuyển OTP cho
> adapter để lấy token. Không ghi tên broker thì gửi cho broker DUY NHẤT đang chờ OTP; hai broker cùng
> chờ ⇒ bot hỏi lại (mỗi bên một mã). Bot không bao giờ nhắc lại mã; nên xoá tin nhắn chứa mã sau khi dùng.

## Live (đã nối, nhưng còn KHOÁ cho tới khi bạn mở từng chốt)

Live = broker chính + broker dự phòng (`brokers.primary` / `brokers.backup` ∈ dnse | ssi | tcbs, khác nhau; mặc định
DNSE chính + SSI dự phòng — dự phòng chỉ đặt lệnh đối ứng khẩn cấp khi broker chính mất kết nối) + feed tổng hợp
LUÔN là DNSE + SSI (lệch giá / một feed im lặng ⇒ ngừng mở vị thế) + stream lệnh của broker SSI/TCBS. Lắp ở
`live/wiring.py`. Chọn TCBS ⇒ thêm `brokers.tcbs_enabled: true`, `brokers.tcbs.api_verified: true`,
`TCBS_API_KEY/CUSTODY_CODE/DERIVATIVE_ACCOUNT`; SSI không làm broker vẫn cần `SSI_API_KEY/SECRET` cho feed
(và `/otp ssi` lúc khởi động); DNSE không làm broker vẫn cần `DNSE_API_KEY/SECRET` cho feed + danh sách hợp đồng.

Runner chỉ chạy live khi qua ĐỦ các chốt, thiếu một ⇒ thoát mã 2 trước khi kết nối gì:
1. `TRADING_MODE=live` trong môi trường **và** cờ `--live`;
2. hostname = `live.allowed_machine`, không có phiên khác giữ file khoá;
3. `brokers.dnse.api_verified: true` và `brokers.ssi.api_verified: true` — chỉ đặt sau khi chạy
   `scripts/dnse_trading_probe.py` / `scripts/ssi_trading_probe.py` và chốt các mục ❓ (broker_notes §1.5, §2.6);
4. không còn null: `fees.*`, `risk.*`, `brokers.dnse.loan_package_id`, `brokers.dnse.trading_token_ttl_seconds`,
   `brokers.ssi.order_symbol_format`, `brokers.ssi.market_order_type`;
5. `.env`: `DNSE_API_KEY/SECRET/ACCOUNT_NO`, `SSI_CLIENT_ID/API_KEY/API_SECRET/ACCOUNT/PRIVATE_KEY_PATH`,
   `TELEGRAM_TRADING_BOT_TOKEN/CHAT_ID` (live bắt buộc Telegram — nhập OTP, `/kill`, cảnh báo).

```bat
set TRADING_MODE=live
.venv\Scripts\python.exe -m live.runner --live --assume-computed-contract
```
Khởi động live: kết nối hai broker → DNSE gửi OTP email, SSI gửi OTP → bot nhắn "⏳ Chờ OTP" → bạn trả
lời `/otp dnse <mã>`, `/otp ssi <mã>` (và `/otp tcbs <mã>` — iOTP trong app TCInvest — nếu dùng TCBS) (tối đa `live.otp_wait_seconds`, mặc định 600s; quá ⇒ thoát,
không giao dịch; `/kill` lúc này ⇒ thoát) → đối soát vị thế/lệnh chờ trên CẢ HAI broker → chạy.
Khởi động lại giữa phiên ⇒ nhập OTP lại (token SSI không ghi đĩa).

## Paper với feed tổng hợp DNSE + SSI (tuỳ chọn)
`paper.composite_feed: true` ⇒ paper vẫn khớp lệnh mô phỏng nhưng dữ liệu = DNSE + SSI qua `CompositeFeed`
(như live: giá lệch > `feeds.feed_divergence_ticks` hoặc một feed im > `feeds.feed_stale_seconds` ⇒ ngừng mở
vị thế, cảnh báo Telegram). Cần thêm `SSI_API_KEY`/`SSI_API_SECRET` và Telegram: lúc khởi động SSI gửi OTP,
bot nhắn "⏳ Chờ OTP cho ssi", trả lời `/otp ssi <mã>` (hoặc `/otp <mã>` nếu chỉ SSI đang chờ). Quá
`live.otp_wait_seconds` ⇒ thoát, không chạy. Mặc định `false` = chỉ feed DNSE như trước.

## Chiến lược cần lịch sử nhiều ngày (`history_days > 0`)

Runner nạp bar 1 phút các phiên trước từ `live.history_bar_dirs` (mặc định `data/history/ohlc1m` rồi `data/bars`)
lúc khởi động, **trước khi kết nối broker**, dựng chuỗi back-adjust bằng đúng code của backtest
(`core.continuous.HistoryBuilder`, chênh lệch roll = trung vị `contract.roll_gap_median_minutes` phút) ⇒
`ctx.history` live = backtest với cùng dữ liệu.

Nghiêm ngặt: phải đủ đúng N phiên giao dịch gần nhất của hợp đồng giao dịch từng ngày; ngày trước roll phải có
cả hợp đồng kế tiếp (đo chênh lệch). Thiếu ⇒ báo Telegram ngày/hợp đồng cần tải + lệnh `download_history.py`,
thoát mã 2, KHÔNG giao dịch. Hợp đồng kế tiếp ngày trước roll lấy từ một trong hai nguồn:
- recorder, khi bật `recorder.record_next_contract_on_roll_eve` (TẮT mặc định — bật sau khi
  `dnse_feed_probe.py --krx <chính> <kế tiếp> --extra-contract <tên>` báo ✅ nhận tick của cả hai mã);
- hoặc downloader (mặc định tải thêm hợp đồng kế tiếp hôm đó), vd sáng ngày roll:

    python scripts/download_history.py --start <ngày trước roll> --end <ngày trước roll>

## Điều kiện trước khi chạy paper
- `config/settings.yaml`: đã điền `risk.*`, `fees.*`, `live.allowed_machine` (= hostname máy này,
  xem bằng `hostname`), `paths.*` ngoài Dropbox. `python -m core.settings` phải không còn khoá rỗng
  liên quan.
- `.env`: `DNSE_API_KEY`, `DNSE_API_SECRET` (feed dữ liệu), `TELEGRAM_TRADING_BOT_TOKEN`,
  `TELEGRAM_TRADING_CHAT_ID` (cảnh báo + lệnh điều khiển; thiếu thì chạy không có Telegram).

## Chạy
Chiến lược nào chạy lần đầu cũng phải được bật trước, một lần (mục "Luật tự tắt" ở dưới). Chưa bật thì bot nhắn 🚨 kèm đúng lệnh phải gõ, rồi thoát.
```bat
.venv\Scripts\python.exe -m live.runner --assume-computed-contract
```
Chọn chiến lược bằng `--strategy module:Class` (mặc định ORB #1). Tin Telegram lúc khởi động ghi tên chiến lược.
Ví dụ paper chiến lược #3 (đà sáng → chiều — CHƯA có bằng chứng edge, paper để kiểm vận hành):
```bat
.venv\Scripts\python.exe -m live.runner --assume-computed-contract --strategy strategy.morning_momentum:MorningMomentum
```
#3/#4/#5 cần lịch sử 10 phiên (ADR) ⇒ trước mỗi ngày paper, `data/history/ohlc1m` + `data/bars` phải có đủ tới
phiên HÔM QUA (recorder hằng ngày ghi `data/bars/<ngày>`; thiếu ngày nào thì `download_history.py` ngày đó) và
ngày trước roll phải có cả HĐ kế tiếp (mục trên). Thiếu ⇒ runner báo và thoát 2, không giao dịch.
Runner chạy MỘT chiến lược mỗi lần (một broker chính, CLAUDE.md §3) — không chạy hai runner song song.

Runner: khoá phiên (máy được phép + file khoá) → đối soát vị thế → mỗi giây: tick → bar → strategy →
risk → paper broker; heartbeat khoá mỗi `monitoring.heartbeat_seconds`; tự thoát sau 14:45 kèm báo cáo.

## Tự khởi động hằng ngày (Task Scheduler, thêm 12/11/2026)

Runner tự lo phần lịch: ngày nghỉ ⇒ thoát 0 ngay; trước 09:00 chờ (feed không bị coi là im lặng ngoài phiên liên
tục); sau 14:45 gửi báo cáo rồi thoát; khởi động sau 14:45 thì chỉ nhắn một câu rồi tắt. Nên chỉ cần Task Scheduler gọi nó **08:40 thứ Hai–Sáu**. Chiến lược #3
cần nến 09:00 ⇒ khởi động sau 09:00 thì hôm đó không vào lệnh (đúng thiết kế).

PowerShell **Run as administrator** (sửa `$repo` nếu cần; `pythonw.exe` ⇒ không có cửa sổ để lỡ tay đóng —
mọi thứ vẫn vào `logs/bot_YYYY-MM-DD.jsonl` và Telegram):

```powershell
$repo = "D:\Future-trading"
$args_ = "-m live.runner --assume-computed-contract --strategy strategy.morning_momentum:MorningMomentum"
$act = New-ScheduledTaskAction -Execute "$repo\.venv\Scripts\pythonw.exe" -Argument $args_ -WorkingDirectory $repo
$trg = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At 08:40
$set = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 7) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "VN30F Paper Runner" -Action $act -Trigger $trg -Settings $set -Force
```

- Kiểm tra mỗi sáng: Telegram nhận "🤖 Runner paper khởi động … · chiến lược Đà sáng → chiều (#3)" lúc ~08:40;
  thiếu lịch sử ⇒ nhận 🚨 nêu ngày cần `download_history.py` (runner thoát 2, không giao dịch);
  chiến lược chưa bật, hoặc đang bị khoá ⇒ nhận 🚨 hoặc 🛑 rồi bot cũng thoát 2 (mục "Luật tự tắt").
- Không thấy tin: `Get-ScheduledTaskInfo -TaskName "VN30F Paper Runner" | Select LastRunTime, LastTaskResult`
  (mã thoát như mục dưới; `267009` = đang chạy) và xem `logs/bot_<ngày>.jsonl`.
- Dừng hôm nay: `Stop-ScheduledTask -TaskName "VN30F Paper Runner"` (paper ⇒ không có vị thế thật). Tắt hẳn:
  `Disable-ScheduledTask -TaskName "VN30F Paper Runner"`. Chạy tay song song ⇒ bản sau thoát 3 (khoá phiên).
- Đổi chiến lược: bật chiến lược mới (mục "Luật tự tắt"), sửa `$args_`, rồi chạy lại `Register-ScheduledTask … -Force`.
- CHỈ dùng cho paper. Live không chạy bằng task tự động (cần `/otp` và người theo dõi).

## Luật tự tắt (thêm 24/12/2026)

Hai luật bạn duyệt ngày 24/12/2026 (CLAUDE.md mục 5). Cả hai chỉ làm bot bớt rủi ro, và áp dụng cả khi chạy giấy.

1. **Trần sụt giảm của từng chiến lược: 200 điểm, tức 20 triệu đồng với 1 hợp đồng.** Mỗi chiến lược có một tổng lãi sau phí riêng, cộng dồn qua mọi ngày từ lúc bạn bật nó.
   Tổng đó tụt 200 điểm so với mức cao nhất từng có thì bot đóng hết, khoá chiến lược và báo Telegram. Đang lãi 300 điểm mà rơi còn 100 là khoá; chưa từng lãi mà lỗ tới
   200 cũng khoá. Lệnh đang giữ mà lỗ thì tính luôn phần lỗ, nhiều nhất bằng mức lỗ tối đa một ngày, để một giá sai từ nguồn dữ liệu không khoá oan chiến lược. Lệnh đang
   giữ mà lãi thì chưa tính.
2. **Code của chiến lược báo lỗi 3 nến liền (3 phút) khi đang giữ lệnh** thì bot đóng hết và nghỉ tới hết ngày. Hôm sau bot chạy lại bình thường.

### Bật một chiến lược

Mỗi chiến lược bật một lần. Chưa bật thì bot không giao dịch: nó nhắn 🚨 kèm đúng lệnh phải gõ, rồi thoát. Bot đang chạy thì tắt nó trước
(`Stop-ScheduledTask -TaskName "VN30F Paper Runner"`), rồi mở PowerShell trong `D:\Future-trading`, gõ:

```bash
.venv\Scripts\python.exe scripts\strategy_switch.py on strategy.morning_momentum:MorningMomentum
```

Đang trong giờ giao dịch thì cho bot chạy lại ngay. Ngoài giờ thì không cần, 08:40 phiên sau nó tự chạy:

```bash
Start-ScheduledTask -TaskName "VN30F Paper Runner"
```

Windows báo `Access is denied` ở lệnh tắt hay chạy lại bot thì mở PowerShell bằng Run as administrator rồi gõ lại.

Gõ lại lệnh `on` không làm mất số cũ. Chạy giấy và chạy thật có hai tổng lãi riêng; muốn chạy thật thì bật thêm một lần, có `--live` ở cuối. Bật ở đây chỉ là mở sổ
đếm: muốn giao dịch thật vẫn phải qua đủ các chốt ở mục "Live".

### Xem tổng lãi

```bash
.venv\Scripts\python.exe scripts\strategy_switch.py status
```

Bot đang chạy cũng gõ được. Dòng tổng lãi còn nằm trong tin khởi động, `/status`, `/pnl` và báo cáo cuối ngày.
Có file sai tên trong thư mục (vd thêm ` (2)` vì lúc chép từ máy cũ sang bạn chọn giữ cả hai) thì lệnh đọc luôn số và khoá trong đó ra: đọc rồi hãy dời, vì bản mang
tên lạ có khi mới là bản thật.

### Khi chiến lược bị khoá

Ngày bị khoá bot vẫn chạy tới hết phiên nhưng không vào lệnh nào nữa. Từ hôm sau, sáng nào nó cũng nhắn 🛑 rồi thoát. Khoá dùng chung cho chạy giấy và chạy thật.

Mỗi chiến lược chỉ được mở lại **một lần**, và chỉ sau khi nó qua một lượt chạy thử mới trên những phiên mới (`docs/chay_thu.md`, mục "Lượt thứ hai"):

```bash
.venv\Scripts\python.exe scripts\strategy_switch.py reopen strategy.ten_file:TenLop
```

- Lần gõ đầu tiên bắt đầu lượt chạy thử đó, đếm từ phiên kế tiếp. Muộn ngày nào là mất ngày đó, nên gõ ngay khi bạn quyết định muốn mở lại.
- Mỗi thứ Bảy phiên AI ghi thêm vào sổ. Sớm nhất sau 120 phiên (khoảng nửa năm) mới có kết quả, có khi hai năm. Muốn xem nó tới đâu thì gõ lại đúng lệnh đó.
- Sổ ra **XÁC NHẬN** thì tắt bot rồi gõ lại lệnh đó một lần nữa: khoá được bỏ, tổng lãi đếm lại từ 0.
- Sổ ra **KHÔNG XÁC NHẬN** hay **CODE HỎNG**, hoặc chiến lược chạm trần lần thứ hai, thì không mở lại được nữa.
- Chiến lược chưa từng qua chạy thử, như paper #3 và ORB, thì cũng không mở lại được. Muốn dùng tiếp phải đăng ký nó như một ý mới, trong file mang tên khác
  (`docs/phong_thi.md`).
- Lệnh này cần mạng, cần đăng nhập GitHub với quyền ghi (thử trước bằng lệnh ở `docs/phong_thi.md`, mục "Chuẩn bị", bước 2), và cần thư mục code không có file nào
  sửa dở. Máy từ chối thì chiến lược vẫn khoá như cũ, không mất gì: làm theo lời máy nói (bảng cuối `docs/chay_thu.md`) rồi gõ lại.

### Khi bot nhắn về tổng lãi

| Bot nhắn | Nghĩa là | Làm gì |
|---|---|---|
| `🚨 Chưa biết tổng lãi nhiều ngày … (không thấy file …)` | chiến lược chưa bật, hoặc file bị mất | gõ lệnh ghi trong tin. File bị mất thì lệnh tự tìm số cũ và khoá cũ trong thư mục `logs` |
| `🚨 Chưa biết … (file … hỏng …)` | file hỏng, vd mất điện lúc đang ghi | như trên. File hỏng được cất sang tên khác, không bị xoá |
| `🚨 Không ghi được file tổng lãi …` | ổ đĩa đầy, hoặc chương trình khác đang giữ file | xem lại ổ đĩa. Bot không vào lệnh mới tới khi ghi được, rồi nhắn ✅. Lệnh đang giữ vẫn có stop và vẫn đóng như thường |
| `⚠️ Lần trước bot dừng lúc đang giữ …, giờ broker không còn …` | bot chết khi còn lệnh, chạy lại thì lệnh không còn | bot tính như đã thoát ở stop, chưa trừ phí của lần thoát đó. Hai lệnh ngược chiều nhau thì tính theo hai giá vào. Chạy thật thì tự đối chiếu với sổ lệnh của công ty chứng khoán |
| `⚠️ Broker còn vị thế hoặc lệnh chờ …` | chiến lược đang khoá hoặc chưa bật, mà tài khoản còn lệnh | bot chạy tiếp chỉ để giữ và đóng lệnh đó |

### Điều cần nhớ

- **Đổi máy chạy bot thì chép cả thư mục `state\strategies` sang máy mới trước khi bật.** Không chép thì máy mới đếm lại từ 0 và không biết chiến lược từng bị khoá.
  Windows hỏi trùng tên thì chọn thay thế, đừng giữ cả hai.
- Đừng đặt lệnh tay trong tài khoản bot đang chạy: bot nhận vị thế đó làm của chiến lược, và lãi lỗ của nó vào tổng lãi.
- Sửa tham số của chiến lược mà giữ tên file và tên lớp thì tổng lãi vẫn đếm tiếp.

## Khởi động giữa phiên — nạp lại nến hôm nay (thêm 02/12/2026)

Runner khởi động sau 09:00 (máy reset, chạy lại tay…) ⇒ trước khi giao dịch, chạy lại mọi nến 1 phút ĐÃ ĐÓNG của hôm
nay (phiên liên tục) qua chiến lược để dựng lại trạng thái (`live/warmup.py`). Tín hiệu sinh ra lúc chạy lại thuộc quá
khứ ⇒ chỉ ghi log (`replay_signal`), KHÔNG đặt lệnh; tín hiệu vào lệnh bị lỡ khi đang phẳng ⇒ ⚠️ Telegram "không vào
bù". Nguồn: tick recorder trên cùng máy (`data/raw/<ngày>/`) trước; thiếu ≥ 3 phút liền ⇒ thử khớp lệnh lịch sử DNSE
(❓ chưa thử trên dây với ngày đang giao dịch; tốn vài trăm request). Vẫn thiếu ⇒ ⚠️ nêu các đoạn thiếu.
Giới hạn: phút đang chạy lúc khởi động chỉ có tick từ lúc khởi động (nến đầu tiên có thể thiếu đầu phút); khởi động
sau khung quyết định của chiến lược (#3: 13:00–13:05) thì vẫn lỡ — chỉ báo, không vào bù.

## Tải lịch sử tự động mỗi chiều (thêm 12/11/2026)

Runner nghiêm ngặt về lịch sử (thiếu một phiên ⇒ thoát 2). `scripts/download_today.py` thay việc chạy tay
`download_history.py` mỗi tối: tải 5 phiên gần nhất tới hôm nay (file đã có bỏ qua ⇒ tự bù ngày máy tắt; ngày trước
roll tự tải thêm HĐ kế tiếp — vd 18/11/2026 tải cả VN30F2612), rồi kiểm lịch sử đủ cho phiên kế tiếp bằng đúng hàm
runner dùng. Có lỗi / hết hạn mức / thiếu ⇒ ⚠️ Telegram; ổn ⇒ im lặng. Chạy bù buổi sáng (máy tắt lúc 15:30) hoặc
ngày nghỉ ⇒ tải tới phiên trước và kiểm cho phiên sắp tới.

Từ 11/12/2026 task này còn chụp OI các HĐTL VN30 (DNSE secdef, chỉ đọc) vào `data/open_interest/YYYY-MM-DD.parquet`
(`recorder/open_interest.py`). Chụp lỗi ⇒ ⚠️ Telegram "OI lỗi: …", việc tải lịch sử vẫn chạy bình thường.

Thử: `.venv\Scripts\python.exe scripts\download_today.py --notify-ok` (nhận "✅ tải lịch sử …").

PowerShell **Run as administrator**:

```powershell
$repo = "D:\Future-trading"
$act = New-ScheduledTaskAction -Execute "$repo\.venv\Scripts\pythonw.exe" -Argument "`"$repo\scripts\download_today.py`"" -WorkingDirectory $repo
$trg = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At 15:30
$set = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "VN30F Download History" -Action $act -Trigger $trg -Settings $set -Force
```

`LastTaskResult`: `0` ổn · `1` có vấn đề (đã báo Telegram) · `2` thiếu khoá · `3` hết hạn mức DNSE (chạy lại sau mốc reset).

### Chụp OI buổi sáng (dự phòng, thêm 11/12/2026)

DNSE cập nhật OI một lần sau phiên (~15:25), task 15:30 chỉ cách ~5 phút. `scripts/record_oi.py` chụp lại lúc 08:15
(secdef `time` 08:00 = OI cuối phiên trước) ⇒ bù khi lần 15:30 lỡ, và đối chiếu hai bản của cùng phiên: thiếu HĐ / hai
bản lệch ⇒ ⚠️ Telegram "OI sáng: …"; ổn ⇒ im lặng. Ngày nghỉ ⇒ thoát ngay, không gọi API. Gán OI theo `source_time`
(`recorder.open_interest.daily_oi`), không theo ngày file.

Thử: `.venv\Scripts\python.exe scripts\record_oi.py --notify-ok` (nhận "✅ OI sáng …").

```powershell
$repo = "D:\Future-trading"
$act = New-ScheduledTaskAction -Execute "$repo\.venv\Scripts\pythonw.exe" -Argument "`"$repo\scripts\record_oi.py`"" -WorkingDirectory $repo
$trg = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At 08:15
$set = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "VN30F Morning OI" -Action $act -Trigger $trg -Settings $set -Force
```

`LastTaskResult`: `0` ổn / ngày nghỉ · `1` có vấn đề (đã báo Telegram) · `2` thiếu khoá.

## Điều khiển
- Telegram (chỉ từ đúng `TELEGRAM_TRADING_CHAT_ID`): `/kill`, `/status`, `/pnl`, `/help`.
- File `KILL` ở thư mục gốc repo ⇒ như `/kill`. Kill-switch và khoá khẩn cấp **không tự mở** — xoá
  file và gọi `RiskManager.clear_kill` / `clear_emergency` (sẽ có lệnh tay ở bước sau).

## Mã thoát
`0` hết phiên/kill và đã phẳng · `1` còn vị thế/lệnh chờ khi dừng · `2` cấu hình/an toàn từ chối chạy (kể cả chiến lược chưa bật hay đang bị khoá) ·
`3` mất khoá phiên (có phiên khác) — kiểm tra ngay máy còn lại.

## Tệp
- `state/daily_state.json`: bộ đếm rủi ro trong ngày (khởi động lại không xoá giới hạn lỗ ngày).
- `state/strategies/<chiến lược>.json`: tổng lãi nhiều ngày và khoá của từng chiến lược (mục "Luật tự tắt"). Đừng sửa tay, đừng xoá.
- `data/reports/daily_YYYY-MM-DD.txt`: báo cáo cuối ngày (lệnh, P&L sau phí, lệnh bị từ chối + lý do).

## Log
- `logs/bot_YYYY-MM-DD.jsonl` (runner), `logs/record_YYYY-MM-DD.jsonl` (recorder), `logs/strategy_YYYY-MM-DD.jsonl` (lệnh `strategy_switch.py`): mỗi dòng một JSON
  `{ts (+07:00), level, logger, msg, event?, …field}`; thư mục đặt ở `paths.log_dir`, không được nằm trong Dropbox.
- Sự kiện có cấu trúc (`event`): `signal`, `order` (mỗi lần đổi trạng thái), `fill` (kèm `net_after`),
  `exec_rejected` (kèm `code` của risk), `exec_broker_*`, `risk_action`, `notify` (mọi tin gửi Telegram),
  `strategy_total` (nguyên nội dung file tổng lãi, mỗi lần ghi; mất file thì lệnh `on` lấy lại số từ đây).
- Token / OTP / khoá: khoá nhạy cảm ⇒ `***`, giá trị trong `.env` (*_KEY, *_SECRET, *_TOKEN) ⇒ `<secret>`.
- Dựng timeline sau phiên:
  ```python
  from monitoring.logger import read_events
  for e in read_events("logs/bot_2026-11-09.jsonl", event="fill"): print(e["ts"], e["side"], e["qty"], e["price"])
  ```

## So paper với bản phát lại (thêm 24/12/2026)
Kiểm xem bot có làm đúng như chiến lược nói không. Lệnh đọc log của từng phiên, cho chính chiến lược đó chạy lại trên nến đã lưu, rồi so **tín hiệu vào, hợp đồng, số lượng, giờ và giá khớp**.
Chạy trên máy chạy bot, sau khi task "VN30F Download History" (15:30) tải xong nến hôm đó:
```bat
.venv\Scripts\python.exe scripts\paper_check.py
```
Mặc định là mọi phiên từ ngày có log đầu tiên; thêm `--from 2026-12-21 --to 2026-12-21` để xem riêng một phiên. Lệnh chỉ đọc file: không kết nối đâu, không đặt lệnh, không đổi gì.
Mỗi phiên một dòng:

| Chữ | Nghĩa |
|---|---|
| `KHỚP` | hai bên như nhau, kể cả khi cả hai đều không vào lệnh, hoặc đều bị luật rủi ro chặn |
| `LỆCH` | có chỗ khác, hoặc bot tắt khi còn giữ vị thế; các dòng dưới nói khác ở đâu, dòng thụt vào là lời bot báo quanh lúc đó |
| `KHÔNG SO ĐƯỢC` | thiếu nến, file nến hỏng, log không ghi bot chạy chiến lược nào, hoặc chiến lược đó nay không còn trong code hay cấu hình |

- Lệch dưới 90 giây hoặc dưới 1 điểm thì coi như khớp: nến 1 phút không biết giá từng giây.
- Đây là phép soát lỗi kỹ thuật, không phải phép đo chiến lược: lệnh không tính lãi lỗ và không in giá nào của bản phát lại.
- Bản phát lại dùng code và `config/settings.yaml` của **hôm nay**. Đổi tham số chiến lược hay giới hạn rủi ro rồi thì các phiên trước lúc đổi có thể ra `LỆCH` mà bot không sai gì.
- Nến trống quá 5 phút trong phiên thì không so: bản phát lại có thể lỡ đúng quyết định của chiến lược.
- Ngày bot tự thoát vì chiến lược chưa bật hay đang bị khoá mà bản phát lại có tín hiệu thì ra `LỆCH`, và dòng thụt vào nói đúng lý do đó.
- Mã thoát: `0` không phiên nào lệch · `1` có phiên lệch · `2` không có gì để so (chưa có log, hoặc trong khoảng ngày đó không có phiên nào đã xong).
