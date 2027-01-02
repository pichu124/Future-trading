# Tiến độ

## 2027-01-02 — #12 (basis) đo phần đầu: không có tín hiệu, dừng

- Đo đúng lệnh đã đăng ký trên 15/10 → 31/12/2026: 52 ngày, tương quan +0,0049 (ngược chiều), p 0,574, lợi thế −1,00 điểm mỗi lượt sau phí. Không mở phần sau, không sửa tham số.
  Chi tiết ở `research/log.md`, "Kết quả #12". Cả 12 ý đầu nay đã có kết luận (#8 không kiểm được vì thiếu dữ liệu), chưa ý nào đạt.
- Kho `claude/ssi-bar-archive` có thêm nến VN30F2610 (16/09 → 15/10/2026). Hôm nay SSI trả rỗng cho nến 1 phút VN30F2611 (đã đáo hạn), nên vẫn phải lưu hằng tuần.
- Không đổi code hay cấu hình nào.

## 2026-12-28 — P1 có kết quả: giữ lệnh giới hạn 30 s

- Người dùng chạy `backtest.queue_policy` trên laptop, đủ 20 phiên. Chọn loại lệnh theo hàng chờ không rẻ hơn (−0,002 ± 0,006 điểm mỗi chiều, p 0,699) ⇒ giữ lệnh giới hạn 30 s, P1 đóng.
  Chi tiết ở `research/log.md`, "Kết quả P1". Không đổi code hay cấu hình nào: bot đang dùng lệnh thị trường, và chưa chiến lược nào dùng lệnh giới hạn thật.
- `paper_check.py` phiên 28/12, phiên đầu tiên sau khi laptop `git pull`: KHỚP. LONG 13:01:00 @1677,5 → 13:21:14 @1669,5, chạm stop thật, không còn bị đóng vì "mất kết nối". Mới một lệnh nên chưa
  coi là xong; xem lại sau vài lệnh nữa. Lỗ 8 điểm (chưa phí) của lệnh này không nói gì về chiến lược #3.
- Còn chờ: #12 đo phần đầu sau 31/12.

## 2026-12-25 — Kiểm toán chi phí lần 2 xong, sân tập mở; so lệnh giấy với phát lại

- **Kiểm toán chi phí:** người dùng chạy trên laptop, 19 phiên. `exam.fill_cost: measured`, `exam.stop_fill: 0.05`. Ghi vào `research/log.md` trước, điền cấu hình sau. Từ nay `try` chạy được;
  `register` còn chờ máy thi và bản kê nến (`docs/phong_thi.md`, bước 1–5). Chưa thử ý nào.
- **`paper_check.py` trên laptop, 32 phiên từ 11/11:** 20 khớp, 12 lệch. 11 phiên lệch cùng một kiểu: bot đóng lệnh vì tưởng DNSE mất kết nối hơn 10 giây. Bot có 14 lệnh thì 11 lệnh bị đóng như vậy,
  chỉ 3 lệnh chạy trọn (23/11, 27/11, 03/12). Phiên còn lại là 11/11: phát lại có tín hiệu SHORT mà bot không có, chưa rõ vì sao.
- **Nguyên nhân:** báo động giả. Broker giấy luôn trả lời "còn sống", nên con số hơn 10 giây chỉ có thể do vòng lặp của bot bị chặn. Đúng là lỗi 21/12 (chờ Telegram ngay trong vòng giao dịch), đã sửa
  ở `8bf437e` chiều 22/12. Chạy test của bản sửa trên code cũ thì ra đúng hai dòng log mà laptop in; trên code mới thì không.
- **Suy ra, chưa xác nhận:** 24/12 và 25/12 vẫn bị vì laptop chưa lấy code mới. Bot ngày 25/12 chắc chắn chưa phải bản tối 24/12 (bản đó không giao dịch khi chưa bật chiến lược). Phép thử thật là lệnh
  giấy đầu tiên từ 28/12.
- Hệ quả: 11 lệnh đó không nói lên điều gì về chiến lược #3. Paper #3 vốn chỉ để kiểm vận hành, nên không kết luận nào phải đổi. `broker_timeout_seconds` giữ 10.

## 2026-12-24 — Luật tự tắt qua nhiều ngày (live/strategy_file.py, scripts/strategy_switch.py) — bước 5 của "AI đề xuất, máy chấm"

- **Chờ người dùng, một lần trên laptop:** sau `git pull`, bot chạy giấy #3 không giao dịch cho tới khi được bật (`docs/runner.md`, mục "Luật tự tắt"). Chưa bật thì sáng nào nó cũng nhắn 🚨
  kèm đúng lệnh phải gõ, rồi thoát.
- **Người dùng duyệt 24/12/2026: “Đồng ý cả ba, trần 20 triệu, làm đi”**, tức là khuôn vào/ra chung cho mọi ý ở sân tập, hai luật tự tắt dưới đây, và lời dặn mới của việc lưu nến SSI
  sáng thứ Bảy (đã sửa cùng ngày).
- Hai luật, chi tiết ở cuối mục 7 của `research/self_learning_design_2026-12.md`: (1) trần sụt giảm 200 điểm (20 triệu đồng) tính từ đỉnh lãi của từng chiến lược, chạm là đóng hết và khoá, chỉ người
  dùng mở lại; (2) code của chiến lược báo lỗi 3 nến liền khi đang giữ lệnh thì đóng hết, khoá tới hết ngày. CUSUM bỏ khỏi kế hoạch.
- Số chọn trần lấy từ mô phỏng `python research/self_learning_sim.py tu_tat` (13 giây): trần 20 triệu tắt oan 5 % chiến lược tốt trong 240 lệnh, trần 15 triệu tắt oan 16 %.
- Luật nằm ở `risk/risk_manager.py`; tổng lãi, mức cao nhất và khoá của từng chiến lược ở `state/strategies/<chiến lược>.json`, ghi ngay sau mỗi lần khớp. Chạy giấy và chạy thật có hai tổng riêng,
  dùng chung một khoá. Bot không bao giờ tự tạo file này: file bị mất trông giống hệt chưa bật, tự tạo là xoá ngầm trần sụt giảm.
- File mất hoặc hỏng thì bot không giao dịch; lệnh `on` tự lấy lại số cũ và khoá cũ từ log. Bot chết lúc đang giữ lệnh, chạy lại thấy lệnh không còn thì tính như đã thoát ở stop và báo Telegram.
- `scripts/strategy_switch.py on | status | reopen`. Chiến lược bị khoá chỉ mở lại được sau khi qua xong một lượt chạy thử mới (`docs/chay_thu.md`, mục "Lượt thứ hai"), sớm nhất là nửa năm, mỗi
  chiến lược một lần. Chỉ người dùng bắt đầu được lượt đó, trên máy chạy bot. Paper #3 và ORB chưa từng qua chạy thử nên bị khoá là khoá hẳn, muốn dùng tiếp thì đăng ký như ý mới.
- Hai luật chỉ có trong bot. Phòng thi, sân tập, chạy thử và backtest không theo dõi tổng nhiều ngày, nên kết quả của chúng không đổi.
- Sửa kèm: code của chiến lược báo lỗi lúc nạp lại nến sau khi khởi động lại thì cũng nhắn Telegram; `paper_check.py` nói rõ ngày nào bot tự thoát vì chưa bật hay đang bị khoá.
- Hai người soát chạy bot giả với hơn 1.100 lần chết giữa chừng và hơn 500 lần mất hay hỏng file: tổng lãi, mức cao nhất và khoá luôn đúng; backtest trước và sau khi thêm luật ra y hệt. Họ nêu
  mười lỗi, đã sửa hết, viết test trước. Đáng kể: (1) bot bị treo lâu rồi tỉnh dậy ghi đè số cũ lên số của bản đã lên thay; (2) cặp lệnh ngược chiều do đối ứng khẩn cấp, người dùng tự đóng cả
  hai, thì bị tính lỗ 30,5 điểm thay vì 4,6, có thể khoá oan chiến lược; (3) chiến lược trả về tín hiệu vô nghĩa (giá NaN) thì không được tính là code hỏng, và làm bot chết lúc khởi động lại;
  (4) đồng hồ của máy sai lúc gõ `reopen` là mất luôn lượt chạy thử thứ hai, lượt duy nhất.
- Hai người khác soát riêng các chỗ vừa sửa, nêu thêm bảy lỗi nhẹ hơn, đã sửa hết: (1) `status` bảo dời một file mang tên lạ đi, mà đó có khi mới là bản thật chép từ máy cũ sang; (2) lời dặn “cho bot
  chạy lại” đúng cả buổi tối, làm theo thì báo cáo của cả ngày bị ghi đè bằng “0 lệnh”; (3) lúc chờ OTP bot không báo nhịp vào khoá phiên nên sau 2 phút mở được bản thứ hai; (4) bot bị treo giữa chừng
  một vòng, tỉnh dậy còn gửi lệnh rồi mới biết đã có bản khác lên thay (giờ kiểm khoá hai lần mỗi vòng: trước khi xử lý giá, và trước khi risk quyết định đóng lệnh); (5) cặp lệnh đối ứng khẩn cấp bị đếm
  hai lần vào chuỗi thua sau khi khởi động lại; (6) GitHub từ chối đăng nhập mà máy chỉ nói chờ có mạng; (7) hai kiểu điền sai làm lệnh hiện một trang lỗi tiếng Anh. (3) và (4) có từ trước, chỉ gặp khi
  chạy thật.
- Khởi động bot sau 14:45 mà không còn vị thế thì nó nhắn một câu rồi tắt, không ghi báo cáo.
- Test: `tests/test_runner_switch_off.py`, `test_strategy_file.py`, `test_strategy_switch.py`, `test_exam_forward.py::TestASecondRun`, `test_risk_manager.py`. Hơn 280 lỗi cài cố ý; cái nào lọt nay
  đã có test giữ, hoặc là đoạn code thừa đã bỏ.
- **Chưa thử được từ đây:** laptop Windows thật; broker thật (DNSE, SSI) khi lệnh khớp lúc bot đang tắt; quyền đẩy lên nhánh lưu nến từ laptop.

## 2026-12-24 — Vòng tháng (scripts/exam_month.py, docs/vong_thang.md) — bước 3 của "AI đề xuất, máy chấm"

- `docs/vong_thang.md`: quy trình cho một phiên AI riêng mỗi tháng: xem còn được làm không, nghĩ và thử khoảng 10 ý, xin duyệt nhiều nhất một ý, người dùng cho thi, một tin tổng kết.
- `python scripts/exam_month.py [--month YYYY-MM] [--telegram]`: tin tháng, đủ các mục đã duyệt trong thiết kế: số ý và kiểu ý đã thử (trong tháng và từ đầu), ý chờ duyệt, quỹ còn lại, từng
  ý chạy thử tới đâu và còn bao nhiêu phiên tới mỗi lần nhìn, lỗi dữ liệu, chi phí khớp đang dùng. Không có lãi lỗ. Chỉ đọc.
- Lần đo nằm ở nhánh chưa gộp cũng được đếm. Bản ở máy cũ hơn GitHub thì lệnh từ chối và nhắc `git pull --rebase`.
- Tin và `list` nói thẳng khi việc chạy thử bị kẹt từ phiên nào, và khi ý đã ĐẠT mà chưa ai cho chạy thử (chậm một tuần là mất năm phiên). Người đọc không phải
  tự so ngày.
- `python -m backtest.exam list` ghi tên ý trước, trạng thái sau, và nói số phiên còn lại tới mọi lần nhìn, không chỉ lần gần nhất, cùng phiên cuối đã ghi vào sổ.
- **Vòng đầu tiên chờ người dùng:** máy thi cùng bản kê nến (kiểm toán chi phí lần 2 đã xong 25/12; việc này chỉ chặn đăng ký, không chặn sân tập). Chưa đặt lịch cho phiên AI
  hằng tháng.
- Hai người soát đi thử trọn hai tháng trên GitHub giả. Đã sửa: hướng dẫn thiếu bước gộp nhánh tháng trước (phiên AI mới nào cũng đứng ở nhánh mới, nên đếm thiếu); lời duyệt nằm ở nhánh khác
  thì tin vẫn nói `chờ duyệt`; điền sai ô chi phí thì tin nói là chưa có kết quả; không thấy được việc chạy thử đã kẹt mấy tuần; phiên cloud chỉ tải 50 commit gần nhất nên lệnh gộp
  trong hướng dẫn hỏng (đã thử lệnh mới trên ba kiểu tải).
- Vòng soát cuối: một người đi ngẫu nhiên 149 bước trên nhiều nhánh rồi so `list` với một mô hình riêng, một người đọc các hướng dẫn rồi làm theo từng chữ. Đã sửa: (1) một luật mang hai số ở hai
  nhánh thì cả hai cùng được chạy thử; (2) hai nhánh cùng xin lượt cuối thì quỹ thành 25; (3) quỹ không đếm lần thử ở nhánh chưa gộp; (4) gộp nhánh làm một ý bị trừ hai lượt mà không ai báo;
  (5) hồ sơ đã bị thay ở nhánh khác vẫn hiện như còn hiệu lực; (6) cấu hình viết sai thì tin tháng chết với traceback; và chín chỗ thiếu hoặc nói chưa đúng trong hướng dẫn.
- Test: `tests/test_exam_month.py`; 30 lỗi cài cố ý, 4 cái lọt lần đầu nay có test giữ, 1 cái không đổi gì.

## 2026-12-24 — So lệnh giấy với bản phát lại (scripts/paper_check.py) — bước 4b của "AI đề xuất, máy chấm"

- `python scripts/paper_check.py [--from … --to …]` trên laptop: mỗi phiên một dòng KHỚP, LỆCH hay KHÔNG SO ĐƯỢC, kèm chỗ lệch và lời bot đã báo quanh lúc đó. Chỉ so tín hiệu, giờ và giá khớp;
  không in lãi lỗ, không in giá của bản phát lại. Hướng dẫn: `docs/runner.md`; `docs/golive_checklist.md` mục 6 việc 4 nay có công cụ.
- Dựng lại được hai sự cố đã có: 02/12 (máy khởi động lại giữa trưa, lỡ quyết định duy nhất) và 21/12 (tưởng mất broker nên đóng sau 42 giây).
- Ngưỡng coi là khớp: giờ lệch tới 90 giây, giá lệch tới 1 điểm, thiếu nến không quá 5 phút liền. Bản phát lại dùng code và cấu hình hôm nay, nên đổi chiến lược rồi thì ngày cũ có thể ra LỆCH.
- Hai người soát chạy Runner thật với bốn chiến lược trong khoảng 18 tình huống, nêu 12 lỗi, đã sửa hết. Đáng kể: (1) bot khởi động lại giữa lúc đang giữ lệnh thì ngày đó thành LỆCH oan; (2) lệnh
  không có tín hiệu nào của chính nó mà vẫn ra KHỚP; (3) log có một dòng cụt vì mất điện là cả lệnh chết; (4) đổi tên một ô cấu hình thì các ngày khác cũng không so được.
- Sửa kèm: file nến lịch sử hỏng thì lời từ chối lúc bot khởi động nay nêu đúng tên file (`backtest/engine.py`); đọc log gặp byte hỏng thì bỏ byte đó, không chết (`monitoring/logger.py`).
- Test: `tests/test_paper_check.py` (71), log do chính Runner thật ghi với đồng hồ giả. 107 lỗi cài cố ý qua hai lượt: 12 cái lọt lần đầu, nay có test giữ hoặc là đoạn code thừa đã bỏ.
- CI Windows treo ở file test này: bot giả mở một vòng lặp sự kiện cho từng tick, cả file hơn 23.000 cái, vượt số cổng mạng tạm của Windows (16.384). Nay mỗi phiên một vòng lặp, như bot thật. Bot thật
  và phòng thi không dính lỗi này. Từ nay test nào quá 5 phút thì CI in ra nó đang đứng ở dòng nào (`pyproject.toml`).
- **Chờ người dùng:** chạy một lần trên laptop và gửi kết quả. Chưa chạy trên log thật.

## 2026-12-24 — Chạy thử trên phiên mới (backtest/exam/forward.py, ledger.py) — bước 4a của "AI đề xuất, máy chấm"

- `python -m backtest.exam forward`, mỗi thứ Bảy sau khi lưu nến SSI (`docs/ssi_archive.md`, bước 6): phát lại các phiên vừa qua bằng đúng code đã khoá, ghi thêm vào sổ, nhìn lãi lỗ đúng sau 120, 240,
  480 phiên. Không có đường đặt lệnh. Hướng dẫn: `docs/chay_thu.md`. Hôm nay chưa có ý nào ở bước này nên lệnh không ghi gì.
- Sổ `forward/<mã>.jsonl` nằm trên nhánh `claude/ssi-bar-archive`, máy tự ghi và tự đẩy. Chỉ bản máy đã ghi mới là sổ; tuần nào cũng tính lại từ đầu rồi so. **Nhánh đó không được xoá,
  force-push hay gộp vào nhánh code.** Kho nến của nhánh thì vẫn do phiên lưu nến ghi như cũ.
- Ý không phải thi (nguồn đã dùng dữ liệu Việt Nam 2018–2025, hoặc lý do chỉ đúng từ 2023) vào thẳng bước này với mức chặt hơn 39 lần, và nay được đo báo động giả theo đúng ba lần nhìn đó.
- Năm người soát độc lập; một người viết lại từ đầu toàn bộ phần tính rồi so: 512 dòng sổ trên 540 phiên giả không khác dòng nào, p-value trùng trong sai số mô phỏng. Đáng kể trong các lỗi đã sửa: (1) sổ
  ban đầu nằm ở nhánh code thì mất theo nhánh khi gộp kiểu squash ⇒ chuyển sang nhánh lưu nến, kèm luôn commit chứa code; (2) ngày nghỉ khai sau dời ngày đáo hạn thì sổ báo nhầm là bị
  sửa ⇒ nay nêu đúng lý do; (3) phiên cloud tải bản git rút gọn thì "bản nến đầu tiên" bị nhận nhầm ⇒ nay tự tải đủ lịch sử; (4) năm chưa khai đủ ngày nghỉ thì không ghi dòng nào.
- Vòng soát thứ hai (hai người) tìm thêm, đã sửa: (1) xoá nhánh lưu nến thì `list` coi như chưa có sổ nào, và số của ý đang chạy lại đăng ký được ⇒ nay mọi lệnh dừng, nêu cách đẩy lại; (2) dòng
  "thiếu dữ liệu" thêm bằng tay, hay sổ chép sang số khác, được nhận như thật ⇒ nay chỉ nhận bản do máy ghi; (3) nhánh lưu nến chung gốc với nhánh code nên bấm gộp trên GitHub là mất hết code ⇒ nay
  không gộp được; (4) `--gone` bỏ luôn cả phiên chưa hỏi người dùng ⇒ nay phải kèm ngày; (5) mất mạng ngay sau khi đẩy thì lần nhìn không hiện ra nữa ⇒ nay thử lại, và chỉ lệnh xem lại.
- Vòng soát cuối (một người, chen năm kiểu lỗi mạng vào từng lệnh git rồi so sổ với lần chạy trơn: gõ lại một lần là khớp) tìm thêm, đã sửa: (1) ai đẩy đè một bản cũ lên nhánh lưu nến, hay xoá nó
  rồi tạo lại, thì sổ biến mất mà không ai biết ⇒ nay máy nhớ bản gần nhất nó đã thấy (`refs/phong-thi/nhanh-nen`) và dừng; máy mới tinh thì không biết được, nên vẫn nên đặt luật bảo vệ
  nhánh trên GitHub (`docs/chay_thu.md`); (2) nến nửa ngày commit lúc trưa rồi rebase sau 15:00 được nhận là bản cuối ⇒ nay lấy giờ sớm hơn trong hai giờ của commit; (3) bỏ phiên cuối trước khi đổi
  hợp đồng làm mất thêm mười phiên mà lời hỏi không nói ⇒ nay nói trước; (4) lệnh sửa mà máy nêu hỏng khi thư mục còn commit chưa đẩy ⇒ nay ghi đủ, test gõ lại đúng từng chữ; (5)
  `audit_revisions.py` chết khi một file nến bị xoá rồi lưu lại.
- Lượt soát chốt (hai người, chỉ đọc phần vừa sửa, tái hiện từng lỗi trên GitHub giả) tìm thêm bảy chỗ, đã sửa: (1) sổ máy khác ghi về tới máy này chỉ qua một lần `git fetch`, rồi nhánh lưu nến bị
  đẩy đè, thì máy không báo ⇒ nay máy nhớ bản đang có trước khi tải bản mới; (2) lệnh gộp lại mà máy nêu bị kẹt khi nhánh đã bị xoá rồi tạo lại ⇒ nay gộp bản đủ vào trước; (3) `git pull --rebase`
  không kèm tên nhánh, gõ ở thư mục nến của phiên cloud, dời nến lên đầu nhánh code ⇒ hướng dẫn ghi đủ tên nhánh, và test gõ đúng các lệnh trong `docs/ssi_archive.md`; (4) gỡ một ý trên GitHub rồi mà
  bản cũ ở máy này vẫn giữ lượt trong quỹ ⇒ nay theo bản trên GitHub; (5) ba cấu hình thử cùng ngày, cùng tên ở nhánh khác bị đếm là một lượt; (6) duyệt một ý khi hồ sơ ý khác chưa commit thì hiện
  lỗi git khó hiểu; (7) lời khuyên gỡ một ý chưa nói phải gỡ ở mọi nhánh. Còn hở, biết trước: máy mới tinh, hoặc hai lần `git fetch` liền nhau mà giữa hai lần nhánh bị đẩy đè, thì không biết được;
  luật bảo vệ nhánh trên GitHub (`docs/chay_thu.md`) mới chặn hẳn.
- Máy từ chối đếm các phiên đang để dành (15/10/2026 → 31/03/2027) và bảo AI hỏi người dùng. Từ tối 31/03/2027 máy mới bắt đầu, đếm từ phiên kế tiếp sau hôm gõ lệnh.
- `config/holidays.yaml` năm 2027 còn thiếu Giỗ Tổ, Quốc khánh và các ngày nghỉ bù: phải điền trước khi có ý chạy thử trên phiên của năm đó.
- Mã hợp đồng năm 2028 chưa xác minh: `scripts/ssi_archive_plan.py` nay cảnh báo khi gặp.
- Test: `tests/test_exam_forward.py`; 69 lỗi cài cố ý vào phần sửa sau vòng soát thứ hai, 19 cái lọt lần đầu; 75 lỗi vào phần sửa sau vòng soát cuối (kể cả `list` và quỹ), 5 cái lọt lần đầu;
  48 lỗi vào phần sửa sau lượt soát chốt, 3 cái lọt lần đầu. Nay đều có test giữ (một lỗi cài không đổi hành vi nào của máy nên không tính).
- CI: ba test xoá thư mục git bằng cách Windows không cho, một test ghi file theo kiểu xuống dòng của Windows, đã sửa; test chạy thử nay chia ba nhóm (một nhóm từng mất 26 phút trên Windows), giới hạn mỗi việc 30 phút.

## 2026-12-24 — Sân tập (strategy/template.py, backtest/exam/practice.py) — bước 2 của "AI đề xuất, máy chấm"

- `strategy/template.py`: khuôn vào/ra chung. Ý chỉ viết một hàm tín hiệu và bốn số (chiều, ngưỡng, số nến giữ, stop theo ADR). Không có chốt lời. Người dùng duyệt
  khuôn 24/12/2026 (bốn điều viết bằng lời ở đầu `docs/san_tap.md`).
- `python -m backtest.exam try <file hoặc thư mục>`: đo cả loạt ý ở `research/exam/yard/<YYYY-MM>/` bằng đúng máy chấm, song song, khoảng 11 giây một ý. File nào thiếu tên,
  kiểu, lý do, nguồn, hoặc phạm bộ soát code thì nêu hết lỗi và chưa đo ý nào. Mỗi lần đo một dòng ở `research/exam/yard_log.jsonl`; `n_trials` không đổi (15).
- Người duyệt được báo luật này đã đo mấy lần, kể cả dưới tên hay tham số khác, trong tổng số bao nhiêu lần đo, bao nhiêu luật, bao nhiêu kiểu. Sổ tự gom dòng ở mọi nhánh.
- Ba người soát độc lập và ba lượt kiểm chéo nêu 34 phát hiện (một số trùng nhau), đã sửa trước khi đo ý nào. Đáng kể: (1) khuôn hỏi ý từ 09:15 đúng lúc bot vừa cho vào ⇒ đồng hồ
  máy chậm một giây là mất lệnh cả ngày ⇒ nay từ 09:16; (2) ý tự đổi được `self.hold` giữa chừng, tức là chốt lời lén, mà sổ vẫn ghi số cũ ⇒ nay từ chối; (3) kho nến
  thiếu thì lời báo xui phiên AI tải cả nến phòng thi ⇒ nay luôn là `--yard`; (4) sửa dần một file, hoặc đo ở nhánh chưa gộp, thì người duyệt nghe số lần đo thấp hơn thật;
  (5) bốn luật viết bằng lời thiếu một cách ra: chạm giới hạn lỗ ngày.
- Ý không theo khuôn vẫn đăng ký được, nhưng máy nói rõ với người duyệt và ghi vào hồ sơ (`off_template`). Khuôn đổi dù một chữ thì lệnh đo từ chối (`practice.TEMPLATE`).
- `scripts/import_entrade_1m.py --yard`: chỉ tải các ngày của sân tập vào kho riêng `data/ext/entrade_yard`, để phiên AI không cầm nến phòng thi.
- Thử máy bằng 108 ý ngẫu nhiên trên nến giả: −0,042 ADR mỗi lệnh, đúng bằng phí và trượt giá (phần còn lại −0,002 ± 0,005).
- Sửa kèm một lỗi có sẵn ở máy đo sân tập: kho nến hỏng ở đoạn sau mà ý dở ngay ở đoạn đầu thì ý bị ghi "không ra tín hiệu" trên một kho hỏng ⇒ nay soát đủ hai đoạn
  trước khi hỏi ý.
- Test: `tests/test_template.py`, `tests/test_exam_practice.py`; 118 lỗi cài cố ý, 17 cái lọt lần đầu nay đều có test giữ. Hướng dẫn: `docs/san_tap.md`.
- Chưa đo ý thật nào. Hai ô `exam.*` trong `settings.yaml` còn trống nên lệnh `try` từ chối tới khi có kết quả kiểm toán chi phí.

## 2026-12-24 — Công cụ kiểm toán chi phí lần 2 (backtest/stop_audit.py, backtest/cost_audit.py) — bước 0 của "AI đề xuất, máy chấm"

- Luật dùng kết quả viết trước khi chạy trên số thật: `research/log.md`, "Kiểm toán chi phí lần 2". Không phải lần thử, `n_trials` giữ 15.
- `python -m backtest.cost_audit` đọc từ 28/11/2026 tới phiên gần nhất đã xong, bỏ ngày đáo hạn và phiên recorder ghi chưa tới một nửa, rồi in hai dòng để điền
  `exam.fill_cost`, `exam.stop_fill` (hoặc vì sao chưa điền được). Mỗi phiên theo lịch có một dòng, kể cả phiên bị bỏ.
- `backtest/stop_audit.py`: stop giả cách giá 2,5 và 7,5 điểm, cứ 5 phút một lần, cả hai chiều; đo stop khớp ở đâu giữa giá stop và cực trị nến 1 phút.
- Hai người soát độc lập nêu 16 lỗi, đã sửa hết trước khi chạy trên phiên nào. Đáng kể: (1) báo giá cũ mà tick khớp mang theo đè lên báo giá mới, làm số đo thấp hơn sự thật
  khi giá chạy nhanh (sửa ở `DayBook`, P1 cũng theo); (2) quên 0–1 giây chờ vòng lặp của bot khi stop bị chạm; (3) gộp stop gần và stop xa làm một ⇒ nay đo riêng, lấy
  số xấu hơn; (4) phiên chưa xong cũng bị tính; (5) lần nào chạy cũng in "đây là lần dùng" ⇒ nay lệnh tự ghi kết luận đầu tiên ra file và chạy lại thì chỉ in file đó;
  (6) điền hai ô thì 137 test phòng thi đỏ ⇒ test nay chạy được cả trước và sau khi điền; (7) đổi hướng ra file trên Windows làm lệnh chết.
- Thêm một chốt: phiên mà báo giá và lần khớp đóng dấu giờ lệch nhau quá 0,1 giây thì bỏ (`quote_shift`).
- Test: `tests/test_stop_audit.py`, `tests/test_cost_audit.py`, có một test cho `PaperBroker` khớp trên tick và engine khớp trên nến phải ra cùng giá thoát. Lỗi cài cố ý: đều bị bắt.
  Thử luật cuối trên chín kiểu thị trường giả: số đo bằng hoặc xấu hơn sự thật ở 96–100 % số nhóm 16 phiên.
- **Chờ người dùng:** `git pull` trên laptop, chạy lệnh sau 15:00 (tick chỉ có ở đó), gửi file kết quả (`docs/phong_thi.md`, mục "Chuẩn bị một lần", việc 6). Chưa chạy
  trên dữ liệu thật.
- Giả định còn lại: chi phí đo cuối năm 2026 dùng cho kỳ thi 2020–07/2025; quyết định ở đầu phút, không gắn tín hiệu; độ trễ gửi lệnh 0,3 giây theo cấu hình, chưa đo thật; độ
  trễ từ sàn tới máy của bot không tính.

## 2026-12-23 — Phòng thi: chấm mỗi ý trong ngày đúng một lần (backtest/exam/, backtest/fence.py) — bước 1 của "AI đề xuất, máy chấm"

- Người dùng duyệt bốn chỗ sửa luật 23/12/2026 ⇒ CLAUDE.md mục 6b, `research/log.md` mục 23/12 (kèm phần "Làm rõ khi viết code phòng thi"). Hướng dẫn
  cho người dùng: `docs/phong_thi.md`.
- `backtest/fence.py`: mọi hàm đọc nến nghiên cứu chỉ đọc được sân tập; #12, P1, kiểm toán chi phí có mục đích riêng đặt ở chỗ gọi. Lệnh cũ của #1–#10 và
  #15 trên dữ liệu ngoài sân tập nay bị từ chối (cố ý).
- `backtest/exam/`: `rules` (luật ĐẠT/KHÔNG), `bars` (đọc nến, ADR10, bản kê), `fake` (kho nến giả đủ tật của kho thật), `purity` (soát code), `idea_process`
  (chạy code của ý trong tiến trình riêng; ý chỉ thấy ngày GIẢ), `room` (máy chấm dùng chung cho sân tập, diễn tập, thi), `registry` (sổ ý), `lock` (tag trên
  GitHub, một lần), `run` + `child` (chạy trọn đường). Lệnh: `python -m backtest.exam register|approve|run|list|bars`.
- Engine: giới hạn lỗ ngày riêng từng phiên, `stop_depth`; paper broker: thuế theo giá. Mặc định giữ hành vi cũ. Lịch nghỉ 08/2018–2024.
- Sáu vòng phản biện độc lập (năm, năm, bốn, ba, ba, ba người), chỉ trên nến giả. Vòng một nêu 36 lỗi: sửa 34. Hai cái còn
  lại đụng luật đã duyệt: nến chứa cả stop lẫn chốt lời thì đo lại thấy không cần đổi (mục dưới); ý vào lệnh quá thưa thì thêm mức tối thiểu 28 % (dưới đây).
- Vòng hai nêu 38 lỗi (34 sau khi gộp chỗ trùng): sửa 33, một lỗi nhỏ (soi tiến trình chấm tắt sớm hay muộn thì đoán được ý hỏng hay thua) chỉ dặn trong hướng dẫn. Bốn
  lỗi nặng: (1) bảng thuộc lòng 90 ngày biến một luật lỗ thành ĐẠT ⇒ nay ý không bao giờ thấy ngày
  thật; (2) phép thử ngày vu oan ý thật thà cần từ 13 phiên lịch sử ⇒ bỏ phép đó, chỉ còn dời mức giá; (3) kho VN30F2M thiếu tháng làm ý tốt ra KHÔNG mà không ai
  biết ⇒ `bars manifest`, `bars check` và sân tập đều từ chối kho tải dở; (4) lời báo `(git pull)` là ngõ cụt khi hồ sơ nằm ở nhánh khác ⇒ nêu đúng nhánh, đúng lệnh.
- Vòng ba nêu 35 lỗi, đã sửa hết. Ba lỗi nặng: (1) hai nhánh cùng có hồ sơ của một ý thì bản đã bỏ có thể bị khoá thay bản duyệt sau cùng (do chính một chỗ sửa ở vòng hai
  sinh ra) ⇒ so giờ duyệt ghi trong hồ sơ, không tin ngày của commit; (2) ý đếm được mình đang ở phiên thứ mấy nhờ trí nhớ sống qua đêm trong tiến trình, tra bảng 64
  chiều là luật lỗ thành ĐẠT (p 0,0008) ⇒ mỗi sáng nạp lại mọi file của ý, mốc thay tiến trình được giấu: cùng bảng đó nay KHÔNG (p 0,99); (3) sau quãng thiếu dữ liệu
  2023, số phiên lịch sử nói ra đúng ngày ⇒ phiên nào chưa đủ lịch sử thì không hỏi ý.
- Vòng bốn (bị cắt ngang, đọc lại từ ghi chép của ba người) nêu 16 lỗi, đã sửa hết. Đáng kể: (1) đồng hồ hai máy lệch nhau thì bản cũ có thể bị khoá thay bản duyệt sau
  cùng, và "duyệt lại" không còn là lối ra ⇒ bản ghi sau luôn mang giờ sau mọi bản đã có trên GitHub; (2) bảng viết bằng tên hay `True`/`False` không bị tính vào trần 60 ⇒
  nay mỗi ô tính 1; (3) hai nhánh cùng ghi sổ sân tập thì luôn xung đột ⇒ `.gitattributes` tự gộp; hồ sơ hay sổ còn dấu xung đột làm máy ném traceback ⇒ nêu đúng file,
  đúng nhánh; (4) bộ soát từ chối oan vài cách viết thường (lớp trạng thái của riêng ý, `math.inf`, `Counter.most_common`) ⇒ cho phép. So bộ soát cũ và mới trên 580 file
  ý mà các vòng trước để lại: không mẫu gian lận nào lọt thêm.
- Vòng năm nêu 25 lỗi, đã sửa hết. Hai lỗi nặng cùng một gốc: vòng ba và bốn nhận ra "bản duyệt sau cùng" nhờ giờ ghi trong hồ sơ, nên lời duyệt lại mà quên
  commit, hoặc bản chưa đẩy được cộng đồng hồ lệch, vẫn làm máy khoá bản cũ ⇒ bỏ hẳn việc so giờ: mỗi bản đăng ký ghi lại các bản nó đã thấy trên GitHub (`seen`),
  `approve` và `run` từ chối khi trên GitHub có bản mà bản ở đây chưa thấy. Các lỗi khác đáng kể: (1) git đang rebase hay gộp dở, bản kê, `settings.yaml`, hồ sơ hay
  code của ý khác bị hỏng làm máy ném traceback hoặc chỉ đường vòng ⇒ mỗi thứ một dòng báo nêu đúng file và cách gỡ; (2) ý vẫn nhớ được qua đêm nhờ gắn dữ liệu
  vào thư viện dùng chung ⇒ mỗi sáng máy so lại, thấy là báo lỗi; (3) bảng thuộc lòng viết bằng phép nối, đối số hàm hay tên trường né được trần 60 ⇒ một câu lệnh
  không quá 100 tên và số, một lớp không quá 60 dòng khai báo; (4) bộ soát từ chối oan 10 trong 24 ý thật thà ở ngay lần viết đầu (trường tên `open`, `today`…) ⇒ nay chỉ
  còn 1, có lời báo rõ. So trên 676 file mẫu cũ: không mẫu gian lận nào lọt thêm.
- Vòng sáu, chỉ soi các chỗ vòng năm vừa sửa, nêu 13 lỗi (12 sau khi gộp chỗ trùng), đã sửa hết. Lỗi nặng lại do chính một chỗ sửa ở vòng năm sinh ra: lời duyệt đến
  sau lúc bản ở đây được đăng ký thì bị bỏ qua im lặng, máy khoá bản duyệt trước ⇒ `seen` ghi cả lời duyệt, gặp lời duyệt chưa thấy thì từ chối. Các lỗi khác đáng kể:
  (1) gộp nhánh mà giữ nhầm hồ sơ cũ thì bản mới bị che ⇒ soi cả các nhánh đã gộp; (2) ý vẫn nhớ được qua đêm nhờ gắn dữ liệu vào `typing` ⇒ mỗi sáng so lại mọi thư
  viện mà ý được import; (3) bảng viết mỗi hàng một lệnh gọi hàm thì 305 ô chỉ bị đếm là 22 ⇒ lệnh gọi có hơn 9 đối số tính như một hàng của bảng; (4) làm đúng lời báo
  `git pull` mà vẫn quay vòng khi máy này và GitHub cùng có commit mới ⇒ `git pull --rebase`; (5) một ngày gõ sai trong `holidays.yaml` làm máy ném traceback ⇒ nêu đúng
  file, đúng chữ đã gõ; (6) code đổi sau khi đăng ký thì tới lúc thi mới bị từ chối, người dùng phải duyệt hai lần ⇒ `approve` từ chối luôn.
- Mô phỏng hai, ba máy trên nhiều nhánh với đồng hồ lệch nhau: hơn 2,1 triệu chuỗi thao tác (đăng ký, duyệt, đẩy, lấy về, gộp) đi qua chính hàm quyết định của máy, 0 lần
  khoá nhầm bản, 0 lần kẹt không lối ra. Thêm 171 chuỗi bằng git thật: bị từ chối thì làm theo lời báo nhiều nhất hai lần là thi được.
- 38 ý thật thà chạy trong tiến trình riêng ra đúng từng tín hiệu như chạy thẳng, trên Python 3.12 và 3.13.
- Một máy chấm viết lại từ đầu, không dùng code repo, chơi 5 lượt trên nến giả: 1.612 lệnh, 0 lệnh lệch, cùng chữ cuối. Phép ĐẠT/KHÔNG viết lại độc lập: 64 bộ lãi lỗ, 0 chữ lệch.
- Cài 630 lỗi cố ý vào code phòng thi qua các bản: 591 làm test đỏ ngay; 23 lúc đầu lọt, đã thêm test bắt được; 2 làm test treo nên bị giới hạn giờ bắt; 1 bị một lớp
  khác chặn; 7 chỉ ra đoạn thừa (đã bỏ); 6 không đổi hành vi nào.
- Kho Entrade thật chỉ đếm nhãn giờ, không xem giá: F1M 474.589 nến, F2M 296.420 nến, không nến nào hỏng, không phút nào trùng; phần thi có 1.321/1.450 phiên
  (thiếu 129, gần hết ở 03–09/2023), lỗ dài nhất trong một phiên 35 phút.
- Mức tối thiểu số ngày có lệnh (người dùng duyệt 24/12/2026, `research/log.md`, "Bổ sung luật 3"): mỗi cửa sổ phải có lệnh ở ít nhất 28 % số phiên (352 ngày từ 2020,
  212 ngày từ 2022), thưa hơn ⇒ KHÔNG; sân tập cũng đo (`yard.busy`) và từ chối ý dưới mức đó. Mô phỏng ý thắng nhỏ thua to không có lợi thế, vào lệnh thưa: trước đây
  ĐẠT oan tới 24 % (có lệnh ở 4 % số phiên), nay 0 %. Ý tốt có lệnh từ 33 % số phiên trở lên không bị ảnh hưởng.
- Hiệu chuẩn trên lãi lỗ giả (20.000 bộ mỗi kịch bản, mức định 0,256 %): không lợi thế 0,20–0,23 %; đuôi dày 0,27 %; hai lệnh tương quan một ngày 0,26 %;
  ngày dính nhau 0,35 %; thắng 3 thua 15 0,49 %. Lực: +1,5 điểm/lệnh đều đặn ở 0,56 lệnh/phiên 79 %; +1,0 điểm ở 1 lệnh/phiên 61 %.
- Đi trọn đường trên kho nến giả cỡ thật (1.341 phiên thi có đủ tật): đăng ký ~3 phút, cả lượt thi ~14 phút, chạy lại ra đúng chữ cũ.
- **Chưa làm và chưa mở gì:** chưa chấm ý nào, chưa đọc nến phòng thi, `n_trials` giữ 15. Đăng ký còn bị chặn tới khi kiểm toán chi phí lần 2 điền
  `exam.fill_cost` và `exam.stop_fill`.
- Test: `tests/test_exam_*.py`, `tests/test_fence*.py`, `tests/test_stop_depth.py`, `tests/test_import_entrade_1m.py`; cả bộ chạy được trên Python 3.11, 3.12, 3.13.
  Test phòng thi xanh với git 2.35, 2.39, 2.43, 2.56, kể cả khi máy không khai tên người dùng git hoặc có cấu hình git lạ. CI chia ba phần chạy song song
  (`test_exam_run.py` / test phòng thi khác / phần còn lại) trên Linux và Windows, giới hạn 20 phút.
- `scripts/import_entrade_1m.py` hỏi lại tháng nào file rỗng hoặc hỏng, và tháng tải khi chưa hết tháng; nguồn vẫn rỗng thì giữ nguyên file cũ.
- Ý không thi được ở đây: ý theo ngày trong tháng, theo tháng, theo tuần đáo hạn; ý cần khối lượng, basis hay chỉ số VN30. Bảy chiến lược có sẵn muốn thi phải chép
  sang một file riêng, số đặt ngay trong file (nay chúng đọc số từ `settings.yaml`).
- Rủi ro / giả định: tiến trình riêng chặn đường tắt, không phải nhà tù ⇒ người dùng vẫn phải đọc code từng ý; ý nhận ra ngày cũ bằng đúng giá của vài cây nến hay
  bằng khoảng cách giữa các kỳ nghỉ thì máy không thấy; chưa ai chạy trọn đường trên một máy Windows thật (CI Windows thì có); máy khác không thấy được nếu tag
  MỚI NHẤT bị xoá (nên đặt tag ruleset); ngày giá chạm trần/sàn không mô phỏng; phí hôm nay áp cho mọi năm; thêm chiến lược hay sửa lịch nghỉ thì ý đang chờ thi
  phải đăng ký lại.

## 2026-12-23 — Máy khớp backtest nến: bỏ quyền chọn miễn phí ở giá mở, lệnh chưa khớp hết hạn theo ngày

- Phản biện phòng thi: chốt lời LO đặt tại (hoặc kém) giá đang có, ngay sau khi lệnh vào khớp ở giá mở, bán được ở ĐỈNH nến khi đỉnh tới trước; khi đáy
  tới trước thì nằm chờ và vẫn được đúng giá LO. Ý không lợi thế "lời" thêm 0,15–0,72 điểm/lệnh, dao động càng lớn càng nhiều.
- `backtest/engine.py` `repeat_open`: lệnh vừa đặt, vừa kích hoạt hay còn trong độ trễ gặp lại GIÁ MỞ trước khi gặp cực trị, ở cả hai chế độ `stop_depth`
  (stop hay trần lỗ ngày đã bị vượt ngay ở giá mở cũng khớp quanh đó). `brokers/paper.py`: với tick giả, LO chỉ khớp ngay khi giá SAU trượt không kém giá LO,
  không thì nằm chờ và chỉ được đúng giá LO khi giá xuyên qua. Tick thật (paper live, backtest `--ticks`) giữ nguyên luật khớp.
- Sang ngày mới: `PaperBroker.expire_orders()` huỷ mọi lệnh chưa khớp như sàn; vị thế còn mở vì thủng dữ liệu vẫn cảnh báo. `validation.bar_high_first`: đỉnh
  và đáy cách giá mở bằng nhau ⇒ None dù có sai số số thực. `detect_lookahead` so mọi trường của tín hiệu (trước bỏ sót `take_profits`, dời stop về giá vốn).
- Đo trên nến gộp từ đường giá bước ±0,1 không xu hướng (dao động phút 0,6 / 1,3 / 2,6 / 4; mức đúng −0,2 điểm/lệnh trước phí): chốt lời tại giá đóng
  −0,055 / +0,056 / +0,276 / +0,524 → −0,200 ở cả bốn; chốt lời cách 0,1 / 0,3 / 1 / 3 điểm giữ −0,20. Bảy chiến lược cũ, 100 phiên giả ở dao động 1,3 và 100
  phiên ở 2,6: mỗi bên chỉ đổi 2 lệnh ORB bị risk đóng ngay sau khi vào (giờ khớp ở giá mở thay vì cực trị). 5.136 lệnh với stop / chốt lời bốc ngẫu nhiên
  (`stop_depth=0`): lệnh nào mà nến ra không chứa cả hai mức cũng khớp y như đi từng bước giá.
- Test: `tests/test_fills_at_open.py` (64), thêm vào `test_backtest_engine.py`, `test_paper_broker.py`, `test_validation.py`; `test_stop_depth.py` đổi một con
  số ở chế độ mặc định (stop đã bị vượt ở giá mở: 1341,8 → 1340,8, số cũ tốt hơn giá mở).
- Quy tắc "cực trị gần giá mở chạm trước" (CLAUDE.md mục 6) giữ nguyên: đo trên 20.000 đường giá mỗi mức, lệch sự thật dưới 0,05 điểm/lệnh, trừ khi stop chỉ
  cách 0,1–0,5 điểm trong những phút dao động rất mạnh (độ lệch chuẩn 2 / 4 / 6 điểm một phút: lời thừa tới 0,10 / 0,25 / 0,42) — vẫn nhỏ hơn phí một lượt (≥ 0,47).
  "Stop luôn thắng" thì phạt oan tới 0,94 điểm/lệnh.
- Rủi ro / giả định: Chốt nhiều phần kèm dời stop về giá vốn cũng lời thừa 0,09–0,24 điểm/HĐ (đường 4 điểm không quay lại chạm
  stop vừa dời giữa nến); nay `max_contracts: 1` chặn kiểu này, phải xử lý trước khi nâng. Kết quả nghiên cứu cũ có thể lệch vài lệnh khi chạy lại. Độ trễ
  paper ≥ 4 giây thì giá mở không đủ chỗ lặp (hiện 0,3–0,5 giây). Râu nến của `exam/fake.py` không đến từ một đường giá nên tự tặng ~0,06 điểm cho LO đặt ở
  giá mở (đo ra −0,14 thay vì −0,20).

## 2026-12-23 — Đề xuất "bộ công cụ AI tự học" (chỉ tài liệu + mô phỏng số giả, CHƯA duyệt, chưa viết module nào)

- `research/self_learning_design_2026-12.md`: trả lời câu "có xây được bot/AI tự học liên tục và tự đổi theo giai đoạn thị trường không". AI đề xuất và thử ở
  sân tập (255 phiên đã xem), máy chấm mỗi ý một lần trong "phòng thi" (nến Entrade 08/2018 → 21/07/2025, chấm từ 2020), phiên mới xác nhận, người dùng quyết
  tiền thật. Kèm bốn chỗ sửa luật cần người dùng duyệt (§8) và luật dừng (§9).
- `research/self_learning_sim.py`: mô phỏng 12 phần, chỉ số giả, ~1 phút; mọi con số mô phỏng trong tài liệu lấy từ đây.
- Dữ liệu thật chỉ đếm cấu trúc (số phiên, số nến, biên độ ngày). Không mở phòng thi, không mở OOS-A, `n_trials` giữ 15.
- Test: không thêm code vào bot nên không có test mới; chạy lại toàn bộ test cũ.
- Rủi ro / giả định: tỉ lệ ý có lợi thế thật (0,2–1 %) là giả định; nhiễu phân phối chuẩn; biểu phí hôm nay áp cho mọi năm, spread các năm cũ không đo được;
  thiếu lịch nghỉ 2018–2024 và chênh roll; mức phí 0,66 điểm chờ kiểm toán chi phí lần 2.

## 2026-12-12 — Đối chứng vào lệnh ngẫu nhiên khớp cặp (backtest/random_entry.py) — chỗ hở 3/3

- arXiv 2612.14486 §8.1 / 2612.13072: tách kỹ năng chọn thời điểm khỏi "thiên một phía + drift". Mỗi lệnh thật ⇒ lệnh
  cùng chiều, cùng số HĐ, cùng số nến giữ, cùng chi phí khứ hồi (`round_trip_cost_points`), vào ở nến ngẫu nhiên trong
  giờ được vào, ra trước `flatten_time`. `same_day` (cùng ngày, cùng HĐ ⇒ chỉ kỹ năng chọn giờ) và `any_day` (ngày
  ngẫu nhiên ⇒ chọn ngày + giờ). In TB, 5–95 %, phân vị của P&L thật và p một phía.
- `python -m backtest.pooled --bars … --random-entry`: in thêm sau kết luận, chỉ lệnh và nến trong các cửa sổ OOS.
  CHỈ MÔ TẢ: không vào luật kết luận, không cộng `n_trials` (vẫn 15).
- Test: `tests/test_random_entry.py` (8), `tests/test_pooled_oos.py` (+2).
- Rủi ro / giả định: giá vào/ra lệnh ngẫu nhiên là open của nến, còn lệnh thật khớp bid/ask + trượt và stop giữa nến ⇒
  chi phí hai bên tương đương nhưng không y hệt; lệnh qua đêm (module §5b) bị bỏ — cần bản riêng theo phiên nếu dùng
  cho chiến lược nhiều ngày; chế độ `--ticks` chưa hỗ trợ. Chưa chạy trên chiến lược thật (không mở dữ liệu OOS chỉ để
  thử công cụ).

## 2026-12-12 — Regime shadow: chẩn đoán phụ thuộc theo ngày + hiệu chỉnh lại (chỉ mô tả) — chỗ hở 2/3

- `scripts/score_regime_calls.py`: `dependence` (ρ₁ của chuỗi Brier baseline tốt hơn − tranh luận, ngưỡng 2/√n, p lật
  từng ngày và theo khối 5 ngày — dùng lại `backtest.validation`) và `recalibration` (λ·tranh luận + (1−λ)·climatology,
  λ chọn nửa đầu cửa sổ, Brier nửa sau). Vào `window_descriptive`: chỉ cửa sổ kết luận, chỉ in khi đủ 60 phiên.
- Luật kết luận 16/11/2026 KHÔNG đổi; `n_trials` giữ 15. Định nghĩa: `research/regime_shadow.md` §3; nhật ký:
  `research/log.md` 12/12.
- Test: `tests/test_score_regime_calls.py` (+6).
- Rủi ro / giả định: nửa chọn λ chỉ 30 phiên ⇒ λ nhiễu; trộn tuyến tính về climatology chỉ là một cách hiệu chỉnh (không
  thử cách khác để khỏi chọn cách đẹp nhất). Khối 5 ngày cố định theo luật 4 backtest, không dò khối.

## 2026-12-12 — Kiểm dữ liệu bị nguồn sửa ngược (scripts/audit_revisions.py) — chỗ hở 1/3

- Bài học arXiv 2612.08019 §5.2: bảng lịch sử tải lại có thể đã bị nguồn ghi đè ⇒ backtest dùng số khác cái bot thấy
  lúc đó. `scripts/audit_revisions.py` (CHỈ MÔ TẢ, không sửa file): so cùng dòng (mã, ngày) giữa các snapshot liên tiếp
  của kho `claude/ssi-bar-archive` (`ssi_daily`, `dnse_prop` — khử luỹ kế, `market_daily` chỉ số / tỷ giá / khối ngoại
  Finhay), tách riêng dòng "cùng ngày" (số còn được hoàn thiện); `--git` so mọi phiên bản parquet `ssi/**` trong git
  theo `start`.
- Chạy thật 12/12: snapshot ngày chưa có sửa ngược (178 dòng so, mới một ngày lưu trữ). Git: SSI đã sửa
  `ohlc1m/VN30F2612/2026-12-04` (58/241 nến; open 20, close 40; lệch ≤ 0,4 / 0,5 điểm — lớn hơn ước 0,1–0,3 hôm qua) và
  `ohlc1m/VN30F2701/2026-11-20` (2/96 nến, 0,1 điểm). High/low/volume không đổi.
- Thêm bước chạy vào quy trình thứ Bảy (docs/ssi_archive.md, bước 5–6).
- Test: `tests/test_audit_revisions.py` (8).
- Rủi ro / giả định: chỉ thấy sửa giữa HAI lần ta lấy — sửa trước lần lấy đầu không thấy; sửa open/close 1 phút ≤ 0,5
  điểm nhỏ so với trượt giá giả định nhưng đủ làm đổi tín hiệu biên (ví dụ chạm mức) ⇒ backtest nên dùng bản lưu sớm
  nhất khi muốn mô phỏng "cái thấy lúc đó". Snapshot không có `asOfUtc` (dnse_prop, Finhay) xếp theo tên file trong ngày.

## 2026-12-11 — Chụp OI buổi sáng làm dự phòng (scripts/record_oi.py)

- Kiểm thật 11/12: secdef cập nhật OI một lần sau phiên (~15:25) ⇒ task 15:30 chỉ dư ~5 phút. Thêm task 08:15 T2–T6
  (`scripts/record_oi.py`, "VN30F Morning OI" — docs/runner.md): chụp lại (`time` 08:00 = OI cuối phiên trước), rồi
  kiểm phiên trước đủ mọi HĐ niêm yết và hai bản không lệch; lỗi / thiếu / lệch ⇒ Telegram. Ngày nghỉ ⇒ không gọi API.
- `recorder/open_interest.py`: `session_of` (gán phiên theo `source_time` + `session.close` + lịch nghỉ), `daily_oi`
  (gộp mọi file ⇒ một dòng / (phiên, HĐ), giữ bản muộn nhất, cờ `conflict`), `check_session`.
- Test: `tests/test_open_interest.py` (+15), `tests/test_record_oi.py` (5).
- Rủi ro / giả định: ✅ bản 08:00 D+1 bằng bản 15:25 ngày D (kiểm 14/12: phiên 11/12, 3 lần chụp trùng nhau); hai task cùng ghi một file nếu
  máy tắt cả buổi rồi bật lúc 15:30 (StartWhenAvailable) ⇒ có thể mất một lần chụp (đọc-gộp-ghi không khoá), lần kia
  vẫn còn. Phiên đáo hạn: nếu lỡ lần 15:30 ngày đáo hạn thì OI cuối HĐ đó không bù được (sáng hôm sau HĐ đã hết niêm yết).
- Việc người dùng: `git pull`, rồi đăng ký task bằng lệnh trong docs/runner.md (PowerShell Run as administrator).

## 2026-12-11 — Lưu trữ mọi dữ liệu phân tích (docs/data_inventory.md)

- Người dùng yêu cầu: mọi dữ liệu dùng để phân tích phải có bản lưu dùng lại được. Kiểm kê + chỗ lưu: `docs/data_inventory.md`.
- `utils/backup.py` + `download_today.py`: sao lưu một chiều `data/` → `paths.backup_dir` mỗi chiều (không bao giờ xoá
  ở bản sao; bỏ file tạm; tmp-rồi-tráo; một file lỗi không chặn file khác). `backup_dir: null` ⇒ Telegram nhắc mỗi ngày.
  Test: `tests/test_backup.py` (18 trường hợp, gồm chốt dung lượng trống ≥ 5 GB), `tests/test_download_today.py` (+2).
- Nhánh `claude/ssi-bar-archive`: thêm `dnse_prop/` (tự doanh), `ssi_daily/` (dữ liệu ngày + khối ngoại từng HĐ, đã tải
  bù mọi HĐ đáo hạn từ 12/2024), `market_daily/` (chỉ số, tỷ giá, khối ngoại rổ VN30, danh sách HĐ, tin Finhay) — tác
  vụ hẹn giờ 15:47 T2–T6.
- Việc người dùng: đặt `paths.backup_dir` trên laptop; `git pull` trước 15:30.

## 2026-12-11 — Ghi OI hằng ngày (recorder/open_interest.py)

- Không connector nào có OI; DNSE secdef có `openInterestQuantity`. `recorder/open_interest.py`: hỏi secdef mọi HĐ
  niêm yết (F1M/F2M/F1Q/F2Q), khuôn lạ ⇒ lỗi (không đoán), ghi `data/open_interest/YYYY-MM-DD.parquet` tmp-rồi-tráo,
  nối thêm + khử trùng (symbol, fetched_at). Gắn vào `scripts/download_today.py` (task 15:30 sẵn có): lỗi ⇒ Telegram.
- Mục đích: có lịch sử OI cho thí nghiệm SAU kết luận 60 phiên regime shadow; KHÔNG thêm vào gói đang chốt.
- Test: `tests/test_open_interest.py` (17), `tests/test_download_today.py` (+4).
- Rủi ro / giả định: ❓ OI lúc 15:30 là của phiên nào — cần đối chiếu vài ngày với số HNX công bố; chưa gọi thật từ
  container (openapi.dnse.com.vn không nằm trong allowlist) ⇒ lần chạy đầu trên laptop là lần kiểm thật.
- Tự doanh phái sinh: Open API không có; DNSE MCP có (cần `investorId` production), chỉ 20 phiên gần nhất ⇒ chưa
  lưu định kỳ. `foreign_block` của DNSE MCP toàn 0 ⇒ không dùng (docs/broker_notes.md).

## 2026-12-03 — Mở rộng nghiên cứu: phái sinh ngoài intraday, vàng, dầu, tiền tệ (chỉ đọc)

- `research/other_markets_2026-12.md`: kênh hợp pháp + 977 tóm tắt ⇒ 127 bài có nhãn (`research/papers_other_markets_2026-12.csv`).
  Nguồn pháp lý ở `research/legal_channels_2026-12.md` (snippet, cần kiểm lại ❓).
- Vàng và forex: không có kênh hợp pháp ⇒ chỉ đọc. Dầu qua MXV hợp pháp, chưa thấy API cho khách lẻ.
- VN30F nhiều ngày: hợp pháp, có API. Nhưng một thị trường cần Sharpe ≥ 0,8–1,1 mới kiểm được với 9 năm dữ liệu.
  Ứng viên duy nhất: carry / basis theo ngày.
- Giữ qua đêm mâu thuẫn CLAUDE.md §1 ⇒ chờ người dùng quyết. `n_trials` giữ 12.

## 2026-12-03 — Tổng quan tài liệu vòng 2 (OpenAlex, chỉ đọc)

- Mở OpenAlex và các kho bài mở cho môi trường. 5.517 bài ⇒ 1.067 tóm tắt intraday được đọc hết ⇒ 168 bài có nhãn ⇒ 14 bài đọc sâu.
- Danh mục: `research/papers_intraday_2026-12.csv`. Tổng hợp: `research/literature_review_2026-12.md`, mục "Vòng 2".
- Không có giả thuyết đủ điều kiện; `n_trials` giữ 12. Hai mục theo dõi ưu tiên thấp: độ rộng đầu phiên; S&P đêm trước → 30 phút cuối.

## 2026-12-03 — Áp 5 luật phương pháp (người dùng duyệt)

- `backtest/validation.py`:
  - `mc_sims` mặc định 20.000;
  - thêm `still_valid` (luật 1), `lag1_autocorr`, `block_sign_flip_pvalue`, `daily_pvalue` (luật 4), `haircut_edge` (luật 5);
  - `validate_trades` tính p trên P&L theo ngày, báo thêm `n_days`, `rho1_daily`, `p_block`.
- `backtest/signal_study.py`:
  - p theo luật 4, báo ρ₁ / p khối;
  - dòng luật 1 theo `n_trials` hiện tại;
  - cờ `--legacy-rules` cho #12.
- `backtest/signal_calibration.py`: `CALIBRATION_RULES` (2.000 lần lật).
- `backtest/pooled.py`: p trên P&L theo ngày, kèm dòng luật 1.
- Test:
  - mới: `tests/test_methodology_rules.py`, 2 test luật mới trong `tests/test_pooled_oos.py`;
  - sửa: test cũ gắn cấu hình rõ ràng.
- Luật ghi tại `research/log.md`, mục "Luật phương pháp 03/12/2026 — CÓ HIỆU LỰC". `n_trials` giữ 12.
- `pytest`: 1981 test, tất cả qua.

**Rủi ro / giả định còn lại:**
- `power_gate` với 20.000 lần lật chậm hơn ~20 lần. Chấp nhận được, vì cổng lực phải mô phỏng đúng kiểm định thật.
- Khối 5 ngày là lựa chọn cố định, không tối ưu. Với chuỗi ngắn (< 10 ngày), p khối thô vì chỉ có 2^(n/5) cách lật.
- Luật 2 và luật 5 (kiểm định xác nhận trước live) là luật quy trình. Code không tự chặn được; kiểm khi duyệt đăng ký.

## 2026-12-03 — Tổng quan tài liệu sâu (5 hướng, chỉ đọc)

- `research/literature_review_2026-12.md`: VN/hợp đồng nhiều nhà đầu tư cá nhân; hợp đồng ↔ chỉ số; khớp lệnh; 40 năm quant;
  phương pháp. Không có giả thuyết đủ điều kiện; `n_trials` giữ 12. Đề xuất 5 luật phương pháp ghi `research/log.md` (đã duyệt, xem mục trên).

## 2026-12-03 — Dừng nhánh vàng (người dùng đồng ý)

- Kiểm toán IS vàng 2016–2020 (laptop): chi phí / ADR in ra 11–26 % là do phí cố định theo USD áp lên giá cũ (lỗi thiết kế,
  ghi trong `research/log.md`); quy về giá 2026 ~2,7 % nhưng chi phí / RMS ở 30–60 phút vẫn ~2 lần VN30F. Không kênh hợp
  pháp từ VN ⇒ dừng, `n_trials` giữ 12. Cùng BTC ⇒ nghiên cứu thị trường khác tạm đóng.

## 2026-12-03 — P2: đảo chiều sau phút cực mạnh — hiệu chuẩn trượt tiêu chí lực ⇒ KHÔNG đăng ký

- Phần A (định nghĩa + tiêu chí đủ lực) ghi `research/log.md` TRƯỚC khi hiệu chuẩn; `strategy/signals.py:extreme_move`
  (test viết trước, +4).
- `backtest.signal_calibration` 1.000 bộ × 103 ngày, kỳ 15, chiều −1, ngưỡng 0,12, × 13: không lệch ✅, báo động giả
  0,70 % ✅, lợi thế nhỏ nhất bắt được 2,01 điểm > 2,0 ❌ ⇒ không đăng ký, `n_trials` giữ 12, không chạy dữ liệu thật.
- Cả bộ: 1.969 test đạt.

## 2026-12-03 — P1: lệnh thị trường / giới hạn theo mất cân bằng hàng chờ (`backtest/queue_policy.py`)

- Luật chốt trước trong `research/log.md` (phép đo chi phí, `n_trials` giữ 12). Chính sách cố định: s·I ≥ 1/3 ⇒ lệnh thị
  trường, còn lại ⇒ giới hạn 30 s rồi đuổi; so với luôn giới hạn 30 s, sign-flip theo ngày, ≥ 20 phiên, chỉ dữ liệu từ
  28/11/2026, bỏ ngày đáo hạn. Mô phỏng khớp dùng lại `backtest.cost_audit`. Bảng mô tả theo 5 nhóm s·I (thiếu hụt, tỉ lệ
  khớp, mid đi sau 10/30 s).
- Test viết trước (+11), 7/7 đột biến bị bắt. Cả bộ: 1.965 test đạt.
- Kết luận sớm nhất khi đủ 20 phiên sạch (~cuối 12/2026 – đầu 01/2027); hiện mới ~4 phiên (01/12 có hai đoạn treo
  QuickEdit). CLI: `python -m backtest.queue_policy` (mặc định từ 28/11 tới hôm nay).

## 2026-12-03 — P3: dự báo biên độ ngày (`backtest/range_forecast.py`)

- Luật chốt trước trong `research/log.md` (bài toán dự báo, `n_trials` giữ 12). So ADR10 với EWMA10 và HAR mức (OLS
  cửa sổ mở rộng, ≥ 60 cặp) bằng QLIKE + Diebold–Mariano một phía (HAC trễ 5); kèm bảng tercile chi phí/biên độ và Brier
  lớp biên độ low/normal/high (chỉ mô tả). CLI: `python -m backtest.range_forecast --bars <thư mục nến 1 phút>…`.
- Test viết trước (+14). Phát hiện khi test: với chuỗi iid HAR VẪN thắng ADR10 vì hồi quy dài hạn ước lượng mức trung
  bình ổn hơn TB 10 phiên ⇒ "HAR thắng" chưa chắc nhờ độ bền biên độ; báo cáo in hệ số R(t)/TB5/TB22 để phân biệt.
  Luật kết luận không đổi. Cả bộ: 1.954 test đạt.
- Kết quả laptop 03/12/2026 (nến SSI, 237 ngày đánh giá): QLIKE ADR10 0,0917 · EWMA 0,0922 · HAR 0,0966 (p 0,82) ⇒
  **GIỮ ADR10**. Chi tiết `research/log.md`.

## 2026-12-03 — Quét arXiv tuần + chẩn đoán tương quan agent cho regime shadow

- Tác vụ hẹn giờ mới "Quét arXiv q-fin hằng tuần" (thứ Bảy 08:47 VN, trả kết quả vào phiên này; chỉ đọc + tóm tắt).
  Môi trường cloud cho phép `arxiv.org` (WebFetch vẫn không tới được — dùng `curl`).
- Lượt quét tay tuần 26/11–02/12: không có tín hiệu đáng đăng ký; xem `research/log.md`.
- `scripts/score_regime_calls.py`: `diagnostics()` + mục "Chẩn đoán (chỉ mô tả)" trong báo cáo — ρ sai số single–debate,
  người dự báo hiệu dụng, khoảng cách tới single/climatology, thiên lệch TB (arXiv 2611.38503). Không đổi kết luận.
- Test viết trước (+5). Cả bộ: 1.940 test đạt.

## 2026-12-02 — Runner khởi động giữa phiên nạp lại nến hôm nay (`live/warmup.py`)

- Lý do: reset 12:50 → bot paper khởi động lại 13:07 không còn nến sáng ⇒ #3 lỡ quyết định duy nhất trong ngày.
- `live/warmup.py` (thuần): lọc nến đã đóng trong phiên liên tục, tìm đoạn thiếu ≥ 3 phút, dựng nến từ recorder hoặc
  khớp lệnh lịch sử DNSE, chọn nguồn đủ nhất. `Runner._warmup` cuối `startup`: chạy lại nến qua chiến lược, tín hiệu
  quá khứ chỉ log, lỡ ENTER ⇒ ⚠️ "không vào bù"; `BarBuilder.mark_closed` chặn nến trùng từ tick trễ.
- Test viết trước (+18), 4/4 đột biến bị bắt (gồm "đặt lệnh cho tín hiệu quá khứ"). Cả bộ: 1.935 test đạt.
- Rủi ro còn lại ❓: nguồn DNSE lịch sử cho ngày đang giao dịch chưa thử trên dây; nến phút đầu sau khởi động có thể
  thiếu đầu phút; chiến lược cần `history_days` vẫn dùng history_loader như trước.

## 2026-12-02 — Ghi file bền khi mất điện (`fsync`) + runner không chết im lặng

- Sự cố: laptop bị reset cứng ~12:50 khi recorder, bot paper và bộ tải vàng đang chạy. `state/daily_state.json` còn
  đúng 257 byte nhưng toàn byte 0 (tráo tên đã ghi nhận, dữ liệu chưa xuống đĩa) ⇒ bot paper khởi động lại thoát mã 1
  mà không log, không Telegram (task chạy bằng `pythonw`). Các parquet ghi sau 12:00 (data/raw, vàng) kiểm `PAR1` đều ổn.
- `utils/atomic_io`: `fsync` file tạm TRƯỚC khi tráo tên (+ fsync thư mục trên POSIX) cho mọi hàm ghi;
  `live/instance_lock`: fsync khi tạo khoá.
- `live/runner`: file trạng thái hỏng ⇒ 🚨 Telegram + log + thoát 2 (vẫn KHÔNG tự bỏ qua — chạy với bộ đếm về 0 là xoá
  ngầm giới hạn lỗ ngày); lỗi không xử lý trong `main` ⇒ log traceback + cố gửi Telegram, thoát 1.
- Test viết trước (+5), 3/3 đột biến bị bắt. Cả bộ: 1.919 test đạt.
- Xử lý tay hôm nay: đổi tên thành `state/daily_state.json.corrupt-20261202`, bot paper chạy lại với bộ đếm về 0.
- Paper #3 ngày 02/12/2026 = **LỠ VÌ SỰ CỐ KỸ THUẬT** (không phải "không có tín hiệu"): reset 12:50, khởi động lại
  13:07 — đã qua khung quyết định 13:00–13:05 và mất nến buổi sáng trong bộ nhớ. Khi so paper với backtest: loại
  ngày này hoặc ghi riêng.

## 2026-12-01 — Vàng: bộ tải nến 1 phút BID/ASK theo ngày (`scripts/import_dukascopy_candles.py`)

- Máy chủ Dukascopy ~14 s/yêu cầu (đo trên laptop) ⇒ tải tick theo giờ cho IS mất ~6 ngày. Nến theo ngày: 2 file/ngày,
  tải song song 4 luồng ⇒ IS ~2.600 yêu cầu (vài giờ). Giá giữa từ BID/ASK, spread lúc đóng phút, `lp_volume`.
- Bộ tải tick: thử lại kiên nhẫn hơn, bỏ qua giờ lỗi rồi tải bù, dừng khi máy chủ chết hẳn. `ext_audit` dùng
  `lp_volume` cho vàng; báo rõ khi chưa nhập dữ liệu.
- Test viết trước (+16). Cả bộ đạt. Giả định ❓: thứ tự trường file nến (có kiểm), hệ số chia 1000, mốc UTC.

**Người dùng cần làm (laptop)**: `git pull`, rồi
`& $PY scripts\import_dukascopy_candles.py --symbol XAUUSD --from 2016-01-01 --to 2020-12-31 --workers 4`.

## 2026-12-01 — Nghiên cứu BTC + vàng, module 3: kiểm toán chi phí + biên độ (`backtest/ext_audit.py`)

- Luật chốt trước trong `research/log.md`: chỉ chạy IS (OOS cần `--allow-oos`), chỉ mô tả, không chọn tín hiệu/tham số.
- Báo cáo: theo năm (ADR bps, chi phí bps, chi phí / biên độ — so VN30F 2,3–3,0 %), theo kỳ 15/30/60/240 phút (RMS
  bps, chi phí / RMS), theo giờ phiên (|1 phút|, khối lượng % hoặc tick %, spread). Lợi suất chỉ giữa phút liền nhau
  cùng ngày phiên. `WINDOWS` (IS/OOS) chuyển vào `backtest/ext_markets.py`.
- Test viết trước (+13). Cả bộ đạt. Dữ liệu giả cỡ thật (2,1 triệu nến) tính ~1 s.

**Người dùng cần làm (laptop)**: `git pull`, rồi
`& $PY -m backtest.ext_audit --symbol BTCUSDT --bars data\ext\binance\spot\ohlc1m\BTCUSDT` — dán kết quả.
Vàng: chạy lệnh tương tự với `--symbol XAUUSD --bars data\ext\dukascopy\ohlc1m\XAUUSD` khi tải xong.

## 2026-12-01 — Gắn phát hiện TREO vào live runner + luật risk mới

- Lỗ hổng: luật `flatten_on_feed_silence_seconds` KHÔNG bắt được tiến trình treo — chạy lại thì tick đọng trong bộ đệm
  làm `market_data_at` trông như tươi; vị thế có thể đã không có stop suốt thời gian treo.
- `risk_manager.note_stall(state, giây)` + luật trong `check`: có vị thế và phần khoảng treo rơi vào phiên liên tục
  > `flatten_on_feed_silence_seconds` (30 s) ⇒ FLATTEN_ALL ("Tiến trình bị treo … stop đã mù"), đòi đóng tới khi phẳng;
  không vị thế / treo trong nghỉ trưa ⇒ chỉ xoá dấu. `AccountState.stall_window`.
- `live/runner.py`: `StallDetector` đầu mỗi vòng (`monitoring.stall_alert_seconds`), cảnh báo Telegram (🚨 khi có vị
  thế), `reset()` sau khởi động (chờ OTP không tính là treo).
- Test viết trước (+14: 7 risk, 3 runner, 2 detector…), 6/6 đột biến bị bắt. Cả bộ: 1.884 test đạt.
- Đề xuất (chưa sửa, cần người dùng đồng ý): thêm một dòng luật này vào CLAUDE.md mục 5.

## 2026-12-01 — Cảnh báo tiến trình bị TREO (`monitoring/stall.py`)

- Xác nhận cuối ngày: TREO HAI LẦN — 10:05 → 11:15:53 và 11:18 → 12:11:27, cả hai trùng lúc người dùng bôi đen log
  trong cửa sổ recorder ⇒ QuickEdit ✅. Mất trong phiên ~82 phút (kiểm định: 2 khoảng trống 4.973 s, hụt 75.425 HĐ).
- Sự cố: recorder laptop đứng yên 10:05 → 11:15 (không có dòng thống kê phút nào; dòng 10:05 in lúc 11:15:53), rồi
  chỉ báo "mất kết nối". Event Log không có sự kiện ngủ ⇒ gần như chắc do console bị chọn chữ (QuickEdit). Mất tick +
  sổ lệnh F2612 khoảng đó (nến 1 phút vẫn bù được bằng bộ tải lịch sử 15:30).
- `StallDetector`: đo khoảng giữa hai vòng bằng cả đồng hồ đơn điệu lẫn hệ thống (lấy lớn hơn; lùi giờ bỏ qua); vượt
  `monitoring.stall_alert_seconds` (30) ⇒ `record_session` log cảnh báo + Telegram trong luồng riêng.
- `docs/recorder_windows.md`: lệnh tắt QuickEdit. Test viết trước (+12), 5/5 đột biến bị bắt. Cả bộ: 1.872 test đạt.
- Rủi ro còn lại: chỉ báo SAU khi chạy lại (lúc treo không gì chạy được); `live/runner.py` chưa gắn bộ này — nên gắn
  trước khi chạy paper/live (khi treo đang có vị thế thì cần quy trình khẩn cấp).

**Người dùng cần làm (laptop, sau 14:45)**: `Set-ItemProperty -Path HKCU:\Console -Name QuickEdit -Value 0`, rồi
`git pull` để recorder sáng mai có cảnh báo treo.

## 2026-12-01 — Nghiên cứu BTC + vàng, module 2: đặc tả công cụ + đồng hồ phiên (`backtest/ext_markets.py`)

- Không dùng `BacktestEngine` (gắn lịch HOSE/hợp đồng/roll VN30F); lớp mỏng đưa nến vào cùng thống kê của
  `signal_study` (`forward_observations`, `study`). Không broker, không live.
- `SPECS`: BTCUSDT (chỉ mua, 32 bps khứ hồi) và XAUUSD (phí $1,35/oz/lượt + trượt $0,10 + spread đo được) — khớp chi phí
  chốt trước trong `research/log.md`. `round_trip_cost_bps(spec, price, spread)`.
- Đồng hồ phiên: BTC = ngày UTC; vàng = giờ New York + 7 h ⇒ phiên CME 18:00→17:00 ET thành 01:00→24:00 một ngày,
  tự theo giờ mùa hè/đông, tối Chủ nhật thuộc thứ Hai.
- Nến nghiên cứu theo giá log (1e4·ln giá) ⇒ lợi suất bps so được giữa các năm. `collect_ext(fn, bars, horizon, …)`
  gọi `fn(bars_today, history)` (khung nhìn không chép; 30 ngày BTC 1 phút ≈ 0,15 s).
- Test viết trước (+16, gồm giả dược trên bước ngẫu nhiên ⇒ không ra tín hiệu). Cả bộ đạt.
- **Tiếp theo**: module 3 — kiểm toán chi phí/spread/biên độ trên dữ liệu thật (cần dữ liệu laptop đang tải).

## 2026-12-01 — Nghiên cứu BTC + vàng, module 1: nhập dữ liệu

- Người dùng quyết nghiên cứu BTC và vàng (chỉ nghiên cứu). Cửa sổ IS/OOS + chi phí bảo thủ đã chốt trước trong
  `research/log.md`; `n_trials` vẫn 12.
- `scripts/import_binance_klines.py`: tải tháng + kiểm sha256, nhập nến 1 phút BTCUSDT theo ngày UTC (mốc ms/µs).
- `scripts/import_dukascopy_ticks.py`: tải tick bid/ask theo giờ (LZMA `.bi5`), dựng nến 1 phút giá giữa + spread.
- `utils/atomic_io.write_bytes_atomic`. Ghi chú nguồn: `docs/ext_markets.md`.
- Test viết trước (+29). Cả bộ: 1.844 test đạt. Đầu ra đọc được bằng `backtest.engine.load_bars_parquet`.
- Giả định còn lại ❓: hệ số chia XAUUSD = 1000 (có chặn khoảng giá); mốc Dukascopy là UTC; spot Binance đổi sang µs
  từ 2025. Kiểm khi chạy thật lần đầu.

**Người dùng cần làm (desktop `E:\Future-trading`, mạng cloud chặn hai nguồn này)**
- [ ] `git pull`, rồi BTC: `& $PY scripts\import_binance_klines.py --symbol BTCUSDT --from 2018-01 --to 2026-11`
- [ ] Vàng (vài giờ, dừng/chạy lại được): `& $PY scripts\import_dukascopy_ticks.py --symbol XAUUSD --from 2016-01-01 --to 2026-11-30`
- [ ] Dán dòng tóm tắt cuối của mỗi lệnh cho Claude.

**Tiếp theo**: module 2 — đặc tả công cụ + lịch phiên (BTC 24/7; vàng theo giờ CME, ranh giới ngày 22:00 UTC).

## 2026-12-01 — Kiểm toán khả thi vàng / dầu / coin (`research/feasibility_other_markets.md`)

- Chỉ tài liệu, không code, không đổi mục tiêu `CLAUDE.md`, không tính vào `n_trials`.
- Kết luận: tại 01/12/2026 không thị trường nào có đường giao dịch vừa hợp pháp vừa tự động được từ Việt Nam — MXV
  không có vàng, đã ngừng WTI/Brent từ 05/2024; coin chưa có sàn được cấp phép (NQ 05/2025), sàn nước ngoài rủi ro
  theo NĐ 284/2026; CFD nước ngoài không được cấp phép. Chi phí khứ hồi / biên độ ngày cũng không rẻ hơn VN30F (2,3–3,0 %).
- Nguồn chủ yếu là đoạn trích tìm kiếm (mạng cloud chặn mxv.com.vn, cmegroup.com, thuvienphapluat.vn) ⇒ các mục ❓ cần
  xác minh. Mục 5 liệt kê điều kiện mở lại; mục 6 là câu hỏi gửi MXV/công ty thành viên.

## 2026-12-01 — Bật ghi F1M + F2M mỗi ngày (`recorder.also_record`)

- Probe trên dây (laptop, 09:46–09:48): DNSE nhận hai mã trong một kết nối ✅ — VN30F2612 14.099 tick, VN30F2701 1.382
  tick, 0 ngắt, 0 frame lỗi. Ghi vào `docs/broker_notes.md` §1.4.
- `config/settings.yaml`: `recorder.also_record: ["VN30F1M", "VN30F2M"]`; test repo-settings đổi theo.
- Log recorder 09:36–09:55 không ngắt trong lúc probe ⇒ DNSE cho ≥ 2 kết nối đồng thời cùng khoá ✅ (giới hạn trên ❓).
- Rủi ro còn lại:
  HĐ tháng xa thưa lệnh ⇒ file F2M nhỏ, kiểm định cuối ngày vẫn chỉ soi HĐ giao dịch.

**Người dùng cần làm**
- [ ] Laptop: `git pull` nhánh này trong `D:\Future-trading` trước phiên sáng mai; recorder dùng cấu hình mới từ lần khởi động sau.

## 2026-11-30 — Recorder: tuỳ chọn ghi thêm F1M + F2M mỗi ngày (`recorder.also_record`)

- Trước đây recorder chỉ ghi MỘT HĐ mỗi ngày (HĐ bot giao dịch: F1M; ngày đáo hạn là F2M); cờ ghi HĐ kế tiếp ngày trước
  roll có sẵn nhưng tắt.
- `scripts/record_today.py`: `recorder.also_record` (danh sách kỳ hạn VN30F1M/F2M/F1Q/F2Q) ghi thêm mỗi ngày trên CÙNG kết
  nối, gộp với cờ ngày trước roll, không trùng HĐ chính. Kiểm định chất lượng vẫn chỉ trên HĐ giao dịch; HĐ thêm được đếm
  và dựng bar. Test viết trước (+5). Cả bộ: 1.815 test đạt.
- Mặc định `also_record: []` — CHƯA bật, chờ probe xác nhận DNSE nhận nhiều mã trên một kết nối.

**Người dùng cần làm (laptop, trong giờ giao dịch, KHÔNG trùng giờ recorder đang chạy nếu DNSE giới hạn số kết nối ❓)**
- [x] `git pull` nhánh này trong `D:\Future-trading`, rồi:
  `& $PY scripts\dnse_feed_probe.py --krx 41I1GC000 41I1H1000 --extra-contract VN30F2701 --seconds 120`
- [x] Thấy `✅ nhận tick của mọi mã đã đăng ký` (01/12/2026) ⇒ đã đặt `recorder.also_record: ["VN30F1M", "VN30F2M"]`.

## 2026-11-30 — Recorder: bớt báo động giả trong kiểm định cuối ngày

- Hai cảnh báo ⚠️ là báo động giả: 30/11 hụt 3 HĐ / ~262 nghìn HĐ (feed rơi một hai message nhỏ); 19/11 khoảng trống
  5–9 s trên VN30F2612 ngày đáo hạn (HĐ tháng xa, 16.162 lần khớp; KL luỹ kế khớp đủ 34.517 = 34.517).
- `recorder/validate.py`: hụt KL chỉ là vấn đề khi > max(`recorder.volume_gap_alert_contracts` 50, `volume_gap_alert_frac`
  0,01% × KL cả phiên); dưới ngưỡng ghi vào notes. `scripts/validate_day.py`: `gap_seconds_for` — ngày đáo hạn dùng
  `recorder.expiry_gap_seconds` 20 s (vẫn < `risk.flatten_on_feed_silence_seconds` 30 s), ngày thường `recorder.gap_seconds` 5 s.
- Test viết trước (+7 test, 5/5 đột biến bị bắt). Cả bộ: 1.810 test đạt. Chỉ đổi cách BÁO, không đổi dữ liệu ghi.
- Laptop cần `git pull` nhánh này trên `D:\Future-trading` để recorder dùng ngưỡng mới.

## 2026-11-30 — Chuẩn bị công cụ cho #12 (basis) + hiệu chuẩn trên dữ liệu ngẫu nhiên

- `strategy/signals.py:basis_deviation` (#12); `backtest.signal_study` nhận chuỗi chỉ số (`--ref-bars`, báo ngày thiếu
  chỉ số); `backtest/signal_calibration.py` (hiệu chuẩn chính hàm tín hiệu trên bước ngẫu nhiên). Test viết trước
  (+21 test); thử phá 14 dòng ⇒ đều có test đỏ sau khi bổ sung. Cả bộ: 1.803 test đạt.
- Hiệu chuẩn #12 (1.000 bộ): báo động giả sau × 12 = 0,80% (danh nghĩa 0,83%) — đúng mức; không lệch. Lợi thế thô nhỏ nhất
  bắt được ~1,3–5,2 điểm/lượt tuỳ basis dao động nhanh hay chậm.
- Nến chỉ số VN30 có từ 09:15 ⇒ tín hiệu #12 sớm nhất 09:45.
- Đo IS sau 31/12/2026 (lệnh ở research/log.md); cần nến HĐ trước 15/10 làm lịch sử ADR.

## 2026-11-30 — Kết quả kiểm toán chi phí (12 phiên recorder)

- Lệnh thị trường 1 HĐ: 0,095 ± 0,008 điểm/chiều (giả định backtest 0,20) ⇒ mỗi lượt 0,66 điểm thay vì 0,87. Lệnh giới hạn
  chờ 10–60 s rồi đuổi: 0,059–0,069 điểm/chiều (khớp 69–86%) ⇒ 0,58–0,60 điểm/lượt (cận dưới cho tín hiệu theo đà).
- Spread 1 bước chỉ 43,6% thời gian (2 bước 31,3%, ≥ 3 bước 25,1%); độ sâu trung vị 3 HĐ ở giá tốt nhất.
- Theo luật chốt trước: cận trên 0,103 làm tròn lên bước giá = 0,2 ⇒ GIỮ NGUYÊN giả định chi phí của backtest; 12 lần thử
  cũ giữ kết luận. Phí + thuế 0,467 chiếm ~70% chi phí thật.

**Người dùng cần làm**
- [ ] Xoá thư mục phụ khi không cần: `git worktree remove ..\ft-research` (laptop: trong `D:\Future-trading`; desktop:
  trong `E:\Future-trading`).

## 2026-11-28 — Kiểm toán chi phí khớp lệnh (`backtest/cost_audit.py`)

**Đã xong**
- `backtest/cost_audit.py` + `tests/test_cost_audit.py` (27 test, viết trước; 28/28 đột biến bị bắt sau khi thêm 5 test
  ca biên): đọc dữ liệu recorder một ngày (gộp + part, khử trùng, một HĐ, một nguồn), spread/độ sâu theo thời gian và khung
  giờ, lệnh thị trường và lệnh giới hạn-rồi-đuổi tại mỗi đầu phút hai chiều, nửa spread hiệu dụng của giao dịch thật, gộp
  nhiều ngày với sai số chuẩn theo ngày, so với giả định backtest; CLI.
- `research/log.md`: luật dùng kết quả chốt TRƯỚC khi có số thật (không "cứu" lần thử cũ; chỉ hạ giả định khi cận trên
  vẫn thấp hơn, trên ≥ 10 phiên).
- Thử trên dữ liệu recorder giả cỡ phiên thật: ~1 giây cho 2 phiên.

**Người dùng cần làm**
- [ ] Trên LAPTOP (máy chạy recorder), trong `D:\ft-research` (thư mục phụ ở commit mới nhất):
  `& $PY -m backtest.cost_audit --raw D:\Future-trading\data\raw --from 2026-11-10 --to 2026-11-27` rồi gửi kết quả.

## 2026-11-28 — Kết quả đo tín hiệu #10, #11 (IS): KHÔNG CÓ TÍN HIỆU

- Người dùng chạy trên desktop (`E:\Future-trading`, thư mục phụ `E:\ft-research`). Kiểm tra dữ liệu ✅ cả bốn cửa sổ.
- #11 xu hướng trong ngày: 89 ngày, tương quan −0,021 (t −0,32), lợi thế thô 0,27 điểm < chi phí 0,87 ⇒ dừng.
- #10 dòng tiền khối lượng: 75 ngày, tương quan +0,005 (t 0,09), lợi thế thô 0,10 điểm ⇒ dừng. Không mở OOS cho cả hai.
- Độ phân tán thật P&L/lệnh (ORB, nến DNSE): 9,49 điểm ⇒ 60 lệnh chỉ bắt được lợi thế ≥ 4,0 điểm/lệnh.
- `n_trials` = 12; #12 (basis) chờ dữ liệu chỉ số tới hết 31/12/2026 + công cụ nhận chuỗi thứ hai.

**Người dùng cần làm**
- [ ] Xoá thư mục phụ trên desktop khi không cần: `git worktree remove ..\ft-research` (chạy trong `E:\Future-trading`).

## 2026-11-27 — Đăng ký #10–#12; sửa lệch phương pháp đo tín hiệu; lực thật của giai đoạn đo

**Đã xong**
- `research/log.md`: đăng ký trước ba phép đo tín hiệu (#10 dòng tiền theo khối lượng, #11 xu hướng trong ngày, #12 basis
  lệch khỏi mức quen), commit 94b28b3 TRƯỚC khi viết code tín hiệu; `n_trials` = 12.
- `strategy/signals.py` (`volume_flow`, `intraday_trend`) + `tests/test_signals.py` (13 test, viết trước; 9/9 đột biến bị bắt).
- `backtest/signal_study.py`: `--threshold-quantile` (ngưỡng = phân vị của |tín hiệu|, không dùng lợi suất); `--n-trials`
  mặc định = số dòng bảng.
- **Sửa lỗi phương pháp (phát hiện khi thử trên nến giả bước ngẫu nhiên, trước mọi lần chạy tín hiệu thật trên dữ liệu
  thật):** IC Spearman từng ngày + trừ trôi giá trong ngày + trung bình của trung bình ngày đều dùng tương lai của
  chính ngày đó ⇒ "đảo chiều" giả với tín hiệu chậm (IC −0,16 và −0,50 trên bước ngẫu nhiên). Thay bằng "điểm ngày"
  không định tâm trong ngày, trôi giá của các ngày khác, lợi thế thô gộp trên mọi nến vượt ngưỡng; thêm test chặn lỗi.
- Hiệu chuẩn 300 bộ bước ngẫu nhiên: báo động giả gần mức danh nghĩa (chi tiết ở research/log.md).

**Kết luận quan trọng**
- Lực thật của ba phép đo thấp: chỉ bắt được lợi thế thô ≥ ~3,7 điểm/lượt (#11), 3,3 (#10), 2,1 (#12), trong khi hoà vốn
  là 0,87 điểm. Với ~50–115 ngày dữ liệu và kỳ giữ 30–60 nến, chỉ lợi thế gấp 2,5–4 lần chi phí mới kiểm chứng được.
- Bảng "tương quan nhỏ nhất đo được" Claude đưa trước đó là quá lạc quan với tín hiệu chậm (lỗi của Claude).

**Giả định / rủi ro còn mở**
- Kiểm định hơi rộng tay ở chiều nghịch (chiều của #12): cần hiệu chuẩn lại với nhiều bộ hơn trước khi đo #12.
- Kịch bản hiệu chuẩn chưa nằm trong repo. #12 còn cần mở rộng công cụ để nhận chuỗi chỉ số.
- Tín hiệu #11 cần lịch sử 10 phiên: thiếu nến HĐ kế tiếp ngày trước roll ⇒ mất ~10 phiên sau mỗi roll.

**Người dùng cần làm**
- [ ] Quyết định: chạy #10 và #11 như đã đăng ký (biết trước lực thấp) hay rút. Lệnh chạy ở cuối mục đăng ký trong câu
  trả lời của Claude ngày 27/11.

**Bước tiếp theo:** theo quyết định của người dùng; kiểm toán chi phí từ dữ liệu recorder đầu tháng 12.

## 2026-11-27 — Nghiên cứu: đo tín hiệu trên toàn bộ nến (`backtest/signal_study.py`)

**Đã xong**
- `backtest/signal_study.py` + `tests/test_signal_study.py` (42 test, viết trước; thử phá 23 dòng ⇒ đều có test đỏ sau
  khi bổ sung 2 test): `SignalProbe` (chiến lược không ra lệnh, chạy trong engine ⇒ tín hiệu nhận đúng `bars_today` +
  `history` của chiến lược thật), `forward_observations` (vào mở nến kế, ra đóng nến thứ h, trong cửa sổ luật rủi ro),
  IC Spearman theo ngày, kiểm định sign-flip một phía × `n_trials`, walk-forward, độ lớn so với chi phí một lượt (đã
  trừ trôi giá trong ngày), `placebo_signal`, CLI `python -m backtest.signal_study`.
- `research/log.md`: luật "Giai đoạn đo tín hiệu" (không phải lần thử, `n_trials` giữ 9).
- Giả dược trên nến SSI tới 31/12/2025 (cloud): 74 ngày, IC −0,0019, p 0,616 ⇒ KHÔNG CÓ TÍN HIỆU (đúng kỳ vọng).
  Độ lệch chuẩn IC ngày 0,0495 ở kỳ 5 nến ⇒ với 74 ngày, `n_trials` 10, bắt được IC trung bình ≥ ~0,018.
  **(ĐÍNH CHÍNH — xem mục "Đăng ký #10–#12; sửa lệch phương pháp" phía trên: con số này chỉ đúng cho tín hiệu đổi độc
  lập từng nến, và cách tính theo ngày ban đầu bị lệch với tín hiệu chậm.)**

**Giả định / rủi ro còn mở**
- Độ lớn là ước lượng sàng lọc (bỏ qua một vị thế, stop, số lệnh/ngày) — tín hiệu qua được vẫn phải qua cổng lực và
  kiểm định chiến lược.
- Kỳ `h` tính theo số nến: phút thiếu (~0,4% nến) và nghỉ trưa không được bù.
- Chưa có tín hiệu thật nào được đo; "chung một sổ `n_trials` với chiến lược" là đề xuất của Claude, người dùng chưa xem lại.
- Kho SSI trên cloud thiếu ngày ⇒ số của giả dược chỉ để thử đường ống.

**Người dùng cần làm**
- [ ] Trên laptop, thử đường ống với kho DNSE (không tính lần thử):
  `python -m backtest.signal_study --bars data/history/ohlc1m --signal backtest.signal_study:placebo_signal --horizon 5 --expected-sign 1 --until 2026-08-31 --n-trials 1`
- [ ] Chọn tín hiệu đầu tiên để đăng ký (công thức, kỳ, chiều, ngưỡng, cửa sổ IS/OOS).

**Bước tiếp theo:** đăng ký trước và đo tín hiệu đầu tiên (#10).

## 2026-11-27 — Nghiên cứu: cổng lực thống kê trước khi đăng ký ý tưởng (`backtest/power.py`)

**Đã xong**
- `backtest/power.py` + `tests/test_power.py` (43 test, viết trước; thử phá 10 dòng ⇒ đều có test đỏ): lực của kiểm định
  quyết định (p sign-flip × `n_trials` < 0,1) theo lợi thế giả định, số lệnh, độ phân tán; lợi thế nhỏ nhất bắt được;
  số lệnh cần; mô phỏng bằng đúng `monte_carlo_pvalue` trên P&L tham chiếu đã trừ trung bình; `power_gate` + CLI
  `python -m backtest.power`.
- `research/log.md`: luật "Cổng lực thống kê" áp dụng từ ý tưởng #10 (không phải lần thử, `n_trials` giữ 9).
- Cả bộ: 1.697 test đạt.
- Con số chính (công thức, `n_trials` = 10, lực 80%, sd 10 điểm/lệnh): 60 lệnh chỉ bắt được lợi thế ≥ 4,09 điểm/lệnh;
  100 lệnh ≥ 3,17; 1.000 lệnh ≥ 1,00. Chi phí ~0,9 điểm/lượt ⇒ kiểu thử "vài chục lệnh OOS" không thể kết luận về lợi
  thế cỡ 1–2 điểm.

**Giả định / rủi ro còn mở**
- Lực là cận trên của xác suất qua OOS gộp (còn điều kiện mọi cửa sổ lãi, trượt giá căng).
- Độ phân tán 12,28 điểm/lệnh mới đo trên kho SSI thiếu ngày của cloud (ORB, nến tới 31/12/2025) — chưa phải số chính thức.
- Ngưỡng lực 80% là mức quy ước Claude đề xuất; người dùng chưa xem lại.
- `mc_sims` = 1.000 ⇒ từ `n_trials` = 101 kiểm định không bao giờ đạt.

**Người dùng cần làm**
- [ ] Trên laptop (kho DNSE đầy đủ), lấy độ phân tán thật, vd:
  `python -m backtest.power --edge 1.5 --n-trades 60 --bars data/history/ohlc1m --strategy strategy.baseline_orb:OpeningRangeBreakout --until 2026-11-06`
- [ ] Xem lại ngưỡng lực 80% trước khi xét ý tưởng #10.

**Bước tiếp theo:** việc 2 — tách "tín hiệu có dự báo được không" (đo trên toàn bộ nến, nhiều quan sát) khỏi "chiến lược có lãi không".

## 2026-11-19 — Gói sáng: thêm vị thế ròng khối ngoại phái sinh

- `scripts/foreign_futures_position.py` + 7 test: vị thế ròng ước tính khối ngoại mỗi HĐ đang lưu hành (Σ mua − bán từ phiên niêm yết, SSI theo mã KRX, cách của vnstock-dashboard), bỏ phiên từ D0, đánh dấu HĐ đáo hạn, cảnh báo thiếu trang. Đối chiếu VN30F2612 = +1.642 khớp dashboard.
- Quy trình sáng Bước 1 mục 5b; `research.regime_shadow.verdict_from` dời sang 2026-11-20 (đổi nguồn dữ liệu = thí nghiệm mới). Người dùng CHỐT gói dữ liệu (19/11): không đổi nguồn tới khi có kết luận 60 phiên từ 20/11.

## 2026-11-18 — Nhật ký regime shadow: thêm thế giới qua đêm + tin tới sáng

- Nguyên nhân thiếu dữ liệu: mạng môi trường cloud chỉ mở 2 host DNSE/TCBS; connector Finhay đóng băng số quốc tế từ 24/10/2026. Không phải lỗi vnstock-dashboard.
- Mở 4 host (Yahoo chart, cafef, vnexpress, MarketWatch RSS); `scripts/overnight_pack.py` + 7 test (không ra mạng); quy trình sáng bắt buộc chạy script; bộ chấm có `verdict_from` (2 test) ⇒ cửa sổ 60 phiên tính từ 19/11/2026.
- Lưu ý cho người dùng: `vnstock_assets_mcp.py` của dashboard cũng lấy vàng/dầu/USD-VND qua Finhay ⇒ có thể đang hiện số cũ từ 24/10 trên máy bạn.

## 2026-11-16 — Lưu trữ nến 1 phút SSI hằng tuần (người dùng đồng ý)

- Nhánh dữ liệu `claude/ssi-bar-archive` (orphan, chỉ dữ liệu): nến 1 phút VN30 + VN30F2611/2612 từ 15/10/2026 (66 file, ~0,9 MB/tháng).
- `scripts/ssi_archive_plan.py` (danh sách lệnh tải tuần: VN30 + mọi HĐ F1M/F2M trong tuần; test viết trước, gồm tuần đáo hạn), quy trình `docs/ssi_archive.md`.
- Tác vụ hẹn giờ sáng thứ Bảy 09:13 (giờ VN), bắn vào phiên Claude đã dựng nó (cùng lý do như regime shadow: tác vụ tạo phiên mới không mang connector).
- Rủi ro: phiên đó bị lưu trữ/xoá ⇒ cả hai tác vụ dừng; SSI đổi chính sách giữ dữ liệu ⇒ tuần bị rỗng (tác vụ báo).

## 2026-11-16 — Gói 2: đăng ký trước #7, #8, #9; code #7, #9; kiểm tra dữ liệu

- `research/log.md`: đăng ký trước #7 đảo chiều qua ngày, #8 basis quá đà, #9 đà cuối phiên (`n_trials` = 9), commit TRƯỚC khi tải dữ liệu. Settings `strategy.prev_day_reversal`, `strategy.basis_reversion`, `strategy.late_momentum`.
- `strategy/prev_day_reversal.py` (#7), `strategy/late_momentum.py` (#9), `strategy.indicators.session_bars`; test viết trước (27 + 23), đột biến 9/10 bị bắt (1 đột biến tương đương).
- `scripts/import_ssi_intraday.py` (kết quả thô SSI → Parquet), `scripts/check_bar_store.py` (ngày thiếu theo cửa sổ), `backtest.pooled --bars`, `backtest.robustness --until`.
- Kiểm tra dữ liệu: bản tải lại SSI trên cloud thiếu 40/115 phiên IS ⇒ dừng theo luật; cần kho SSI 11/11 trên laptop. #8 KHÔNG KIỂM ĐƯỢC (nến chỉ số SSI chỉ có từ 15/10/2026).

- Kết quả (laptop, kho SSI 11/11, `scripts/is_gate.py`): bước 1 ✅ cả ba cửa sổ. **#7 trượt cổng IS** (41 lệnh, −15,36tr, 0/6 biến thể lãi); **#9 trượt cổng IS** (40 lệnh, −2,17tr, 3/6 biến thể lãi, 1/4 đoạn) ⇒ dừng cả hai, KHÔNG mở OOS. Tổng: 9 cấu hình, chưa có edge (research/log.md).

**Người dùng cần làm**
- [ ] Xoá thư mục phụ trên laptop khi không cần: `git worktree remove ..\ft-research` (chạy trong `D:\Future-trading`).
- [ ] Quyết định có lưu nến chỉ số VN30 mỗi ngày để kiểm #8 về sau không.

## 2026-11-16 — Nghiên cứu: nhật ký regime "shadow" của nhóm AI (gói 1)

- Bối cảnh: ý tưởng "nhiều bot theo giai đoạn thị trường + nhóm AI tranh luận chọn bot". Kết luận sau khi đọc tài liệu: chưa có bot nào có edge để mà chọn, và LLM chọn bot là phần yếu bằng chứng nhất ⇒ trước hết ĐO xem nhóm AI có dự báo được kiểu phiên không, không nối vào bot. CLAUDE.md mục 8 giữ nguyên.
- `scripts/regime_call.py`: ghi một file `research/regime_calls/YYYY-MM-DD.json` mỗi ngày giao dịch; script đóng dấu giờ/ngày/hợp đồng, từ chối từ `session.ato_start`, ngày nghỉ, ghi đè, payload sai; `--check`, `--dry-run`.
- `scripts/score_regime_calls.py`: nhãn thực tế từ nến 1 phút, Brier, baseline `climatology` + `markov`, kết luận trên đúng 60 phiên đầu.
- `tests/test_regime_call.py`, `tests/test_score_regime_calls.py` (viết trước), `tests/test_regime_shadow_isolation.py` (bot không được chạm vào nhật ký này).
- `config/settings.yaml` mục `research.regime_shadow`; `research/regime_shadow.md` (quy trình hằng sáng + công thức gom dữ liệu đã gọi thử); `research/log.md` (đăng ký trước luật kết luận, `n_trials` giữ 6).
- Chạy bằng tác vụ Claude hẹn giờ trên cloud, 07:50 thứ Hai–thứ Sáu (giờ VN), ghi vào nhánh `claude/regime-shadow-calls` qua worktree `../regime-calls`. Tác vụ bắn vào CHÍNH phiên Claude đã dựng nó: tác vụ tạo phiên mới mỗi sáng không mang theo connector SSI/DNSE/Finhay (tham số connector không dùng được cho tài khoản này).
- Chạy thử cả đường ống ngày 16/11 (dry-run trong phiên, file ở `research/regime_calls/dryrun/` trên nhánh nhận định, không chấm): gom dữ liệu → agent đơn → 2 vòng tranh luận → trọng tài → ghi → push hết khoảng 8 phút. `debate` và `single` lệch nhau ≤ 0,02 ở mọi lớp. Lần chạy theo lịch đầu tiên: 07:50 ngày 17/11 — việc tác vụ tự đánh thức phiên CHƯA được kiểm.

**Giả định / rủi ro còn mở**
- Không có dữ liệu thế giới qua đêm (connector Finhay đóng băng từ 24/10/2026, SSI chỉ có số tuần). Muốn có phải mở mạng của môi trường cloud cho một nguồn giá.
- Công thức gom dữ liệu mới kiểm trong phiên; hành vi lúc ~07:50 (dòng "hôm nay", giá tham chiếu DNSE đã sang ngày chưa) chưa kiểm.
- Tác vụ lỡ giờ ⇒ mất phiên đó (không bù). Bộ chấm liệt kê các ngày lỡ.
- Tác vụ sống nhờ một phiên Claude: phiên đó bị lưu trữ/xoá ⇒ nhật ký dừng. Bền hơn: tạo routine trong giao diện claude.ai có gắn repo + 3 connector, dùng lại lời nhắc ở `research/regime_shadow.md`.
- Bộ chấm cần nến 1 phút ⇒ chạy trên máy người dùng, không chạy được trên cloud.
- 60 phiên chỉ phát hiện được lợi thế lớn.

**Người dùng cần làm**
- [ ] Sau ~1 tuần: xem nhánh `claude/regime-shadow-calls` có đủ file mỗi ngày giao dịch không.
- [ ] Sau ≥ 11 phiên có nến: chạy `scripts/score_regime_calls.py` (cách chạy ở `research/regime_shadow.md` mục 3).

**Bước tiếp theo:** gói 2 — chọn giả thuyết cho bot #7 và đăng ký trước.

## 2026-11-12 — Hạ tầng C: lịch nghỉ — thêm 24/11/2026, Tết 2027 dự kiến

- Tìm kiếm phát hiện ngày nghỉ MỚI năm nay: **24/11/2026 Ngày Văn hóa Việt Nam** — HNX (10/11) và HOSE (11/11) thông báo nghỉ giao dịch, giao dịch lại 25/11. Chưa có trong `config/holidays.yaml` ⇒ đã thêm (thiếu ⇒ recorder/runner chạy ngày sàn đóng, task canh báo nhầm, và 25/11 runner đòi dữ liệu 24/11 ⇒ từ chối chạy).
- 2027: thêm Tết Đinh Mùi DỰ KIẾN 04/02–10/02 (lịch nghỉ công chức, TB 11483/TB-BNV) — sở chưa công bố; Giỗ Tổ, Quốc khánh, 24/11/2027, ngày nghỉ bù chưa thêm. `check_calendar.py` vẫn cảnh báo 2027 (7 < 9 ngày) để nhắc. Đáo hạn VN30F2702 (18/02/2027) không bị ảnh hưởng.
- Việc cần làm: `git pull` trên laptop TRƯỚC 24/11; khi HNX/HOSE công bố lịch 2027 ⇒ đối chiếu, bỏ chữ "dự kiến".

## 2026-11-12 — Hạ tầng B: recorder gửi báo cáo cuối ngày lên Telegram

- `scripts/record_today.py`: `eod_message` (✅/⚠️ + mỗi nguồn: tick, giờ đầu→cuối, khoảng trống, hụt KL, bar; ≤ 5 vấn đề) và `finish` (kiểm định không văng, gửi tin theo `recorder.notify_end_of_day`, lỗi Telegram chỉ log, giữ nguyên mã thoát recorder).
- `tests/test_record_eod_message.py` (9 test, viết trước); đột biến 4/4 bị bắt. `docs/recorder_windows.md` cập nhật.

## 2026-11-12 — Hạ tầng A: tải lịch sử tự động mỗi chiều (`scripts/download_today.py`)

- Phiên tải cuối = hôm nay (ngày giao dịch, sau 14:50) hoặc phiên trước (chạy bù sáng / ngày nghỉ); tải `catchup_days` (5) phiên tới đó qua `download_history` (ngày trước roll thêm HĐ kế tiếp); kiểm lịch sử `history_days` (10) cho phiên kế tiếp bằng `live.history.load_live_history` (đúng hàm runner). Lỗi tải / hết hạn mức (thoát 3) / thiếu ⇒ Telegram; ổn ⇒ im lặng (`--notify-ok` để thử).
- `config/settings.yaml` `history_download.*`; `docs/runner.md`: task "VN30F Download History" T2–T6 15:30.
- `tests/test_download_today.py` (15 test, viết trước, gồm lắp ghép `main`); đột biến 10/10 bị bắt.
- Rủi ro: `history_days` = 10 phải theo chiến lược paper đang chạy (đổi chiến lược cần ADR dài hơn ⇒ sửa); hạn mức DNSE 10.000 request/24h (5 phiên đã có file ⇒ hầu như không tốn request).

## 2026-11-12 — Sandbox DNSE: đặt lệnh thử chạy được

- `--sandbox` chỉ đọc ✅ (ký HMAC + header version được nhận; secdef 404 trên Sandbox). `--order-test --price 1900` ✅: token OTP 666666, đặt lệnh `POST /accounts/{acc}/orders` 200, trạng thái `Pending → New → Filled`, vị thế đọc đúng, lệnh đối ứng về phẳng.
- Phát hiện: item sổ lệnh REST (Sandbox) không có `averagePrice` ⇒ giá khớp đang tạm lấy giá lệnh / giá feed (có cảnh báo). Cần kiểm REST production hoặc lấy giá từ vị thế / WebSocket lệnh trước khi live.
- Còn ❓: sửa/huỷ lệnh (Sandbox khớp ngay nên chưa thử được), MTL không `price`, `quantity` khi sửa lệnh khớp một phần.

## 2026-11-12 — DNSE: Sandbox + sửa adapter theo SDK chính thức 2.4.1 / tài liệu

- DNSE trả lời: không có UAT cho khách hàng, dùng Sandbox (`sb-openapi.dnse.com.vn`, key riêng, OTP 666666, token 8 giờ, lệnh tự khớp). Đọc trang Sandbox, Xác thực, place-order và mã nguồn `dnse-sdk-openapi` 2.4.1 (thêm `developers.dnse.com.vn` vào mạng của môi trường cloud).
- **Sửa lỗi adapter** `brokers/dnse.py`: đặt lệnh `POST /accounts/{accountNo}/orders` (trước: `/accounts/orders` theo SDK cũ — lệnh thật sẽ hỏng); body bỏ `accountNo`, MTL bỏ `price`; gửi header `version` (`brokers.dnse.api_version`, mặc định 2026-07-23); nhận token cả `tradingToken` lẫn `trading-token`; `BASE_URL_SANDBOX` được coi là môi trường thử (như UAT). `live/wiring.py` truyền `api_version`.
- `config/settings.yaml`: `trading_token_ttl_seconds: 28800` (✅✅ tài liệu + SDK), `api_version`. `.env.example`: `DNSE_SANDBOX_API_KEY/SECRET/ACCOUNT_NO`.
- `scripts/dnse_trading_probe.py --sandbox`: key `DNSE_SANDBOX_*` (không bao giờ lấy key/tài khoản production), OTP 666666 tự điền, gói vay lấy từ `/loan-packages` Sandbox, `--order-test` cho Sandbox/UAT (production vẫn bị từ chối), Sandbox tự khớp ⇒ đặt lệnh đối ứng để phẳng.
- Test viết trước (adapter: Sandbox, header version, token có gạch nối, body; probe: key/tài khoản Sandbox, OTP, đối ứng); đột biến 9/9 bị bắt (một đột biến sống lúc đầu ⇒ thêm test tài khoản).
- Rủi ro/giả định: MTL không có `price` và `quantity` khi sửa lệnh khớp một phần còn ❓ (kiểm trên Sandbox); Sandbox là mô phỏng — không chứng minh hành vi khớp thật. Lệnh STOP/OCO phía sàn có cho phái sinh ⇒ cân nhắc module riêng.

## 2026-11-12 — UAT DNSE: không kết nối được; probe báo lỗi gọn

- `dnse_trading_probe.py --uat` trên laptop: `openapi-uat.dnse.com.vn:443` ConnectTimeout ⇒ chưa thử đặt lệnh được; chờ DNSE trả lời (broker_notes §1.2).
- Probe: lỗi kết nối (`DnseTransportError`) ⇒ in "❌ Không kết nối được <host>" + lệnh kiểm `Test-NetConnection`/`Resolve-DnsName`, thoát 2, vẫn ghi `summary.json` (trước: traceback dài). Test `test_unreachable_host_exits_2_with_clear_message` viết trước.

## 2026-11-12 — Hạ tầng: tự khởi động paper runner 08:40 (Task Scheduler)

- Không cần code mới: runner đã thoát 0 ngày nghỉ, chờ trước giờ mở (feed chỉ bị coi im lặng trong phiên liên tục), tự thoát sau 14:45 kèm báo cáo; lịch sử thiếu ⇒ 🚨 Telegram + thoát 2.
- `docs/runner.md` mục "Tự khởi động hằng ngày": PowerShell tạo task "VN30F Paper Runner" (T2–T6 08:40, `pythonw.exe`, chạy pin được, chạy bù khi lỡ, tối đa 7 giờ), cách kiểm, dừng, đổi chiến lược. Chỉ cho paper.
- Rủi ro/giả định: chưa từng chạy runner từ trước 09:00 trên máy thật (test có từ 08:59:30); lỗi trước khi Telegram sẵn sàng (vd thiếu khoá) chỉ vào log; pythonw nuốt traceback chưa bắt ⇒ xem LastTaskResult + log.

## 2026-11-12 — Hạ tầng: canh recorder từ bên ngoài (`scripts/check_recorder.py`)

- Người dùng chọn tạm dừng tìm chiến lược, chuyển sang hạ tầng. Việc đầu: sự cố sáng nay (task recorder bị chặn khi laptop chạy pin, không ai biết tới 09:10).
- `scripts/check_recorder.py`: trong phiên LIÊN TỤC, `data/raw/<hôm nay>` không có parquet hoặc file mới nhất cũ hơn `recorder.watch_max_age_seconds` (180 s; sát 09:00/13:00 tính từ giờ mở phiên) ⇒ Telegram `trading` + thoát 1; ngày nghỉ / ngoài phiên ⇒ im lặng, thoát 0; `--notify-ok` để thử kênh. Lỗi Telegram ⇒ log, vẫn thoát 1.
- `tests/test_check_recorder.py` (18 test, viết trước); đột biến 6/6 bị bắt. `docs/recorder_windows.md` §2b: lệnh PowerShell tạo task "VN30F Recorder Watch" (09:10→14:10 mỗi 30′, `pythonw.exe`).
- Rủi ro/giả định: dựa vào mtime file (đồng hồ máy đúng); laptop ngủ/tắt thì task canh cũng không chạy (StartWhenAvailable chạy bù khi bật lại); mất mạng ⇒ không gửi được Telegram.

## 2026-11-12 — Chiến lược #6 lấp gap mở cửa: KHÔNG CÓ EDGE ở cổng IS (dừng, không mở OOS)

- Đăng ký trước trong `research/log.md` (n_trials = 6), `config/settings.yaml` `strategy.gap_fade`.
- `strategy/gap_fade.py` (`GapFade`): C₋₁ = nến cuối của đúng phiên liền trước theo lịch nghỉ (thiếu ⇒ không giao dịch); quyết định ở nến 09:15; |g| ≥ 0,30·ADR10 ⇒ vào ngược gap, TP = C₋₁, stop 0,30·ADR; EXIT 11:25. Lịch nghỉ đọc lúc dựng (`TradingCalendar.default()`), `on_bar` thuần.
- `tests/test_strategy_gap_fade.py` (30 test, viết trước): cấu hình, ngưỡng, mốc = nến cuối phiên trước, thiếu phiên trước, ngày nghỉ, thiếu nến 09:15, một lần/ngày, thoát 11:24, engine chốt lời/thoát giờ, CLI robustness. Đột biến 7/7 bị bắt.
- IS (nến SSI 22/07→31/12/2025, dữ liệu cắt): 8 lệnh, −2,76tr, 0/6 độ nhạy, 0/4 walk-forward ⇒ dừng. OOS-A SSI 2026 vẫn chưa nhìn.
- Rủi ro/giả định: IS chỉ 8 lệnh (nhiễu lớn); chế độ nến bi quan; lịch nghỉ 2025 chưa kiểm chéo (17/10/2025 không có dữ liệu).

## 2026-11-12 — #4 kiểm định gộp DNSE: CHƯA ĐỦ (20 lệnh) nhưng dừng #4

- 25/03→08/05: 4 lệnh, −2,44tr; 01/09→nay: 16 lệnh, +3,06tr; gộp 20 lệnh +0,63tr, p 0,464, trượt 2 tick +0,23tr.
- Cửa sổ 25/03→08/05 đã lỗ (dữ liệu cố định) ⇒ điều kiện "lãi mọi cửa sổ" trượt vĩnh viễn ⇒ không thể ra CÓ EDGE ⇒ dừng #4, KHÔNG làm phần nến SSI cho `backtest.pooled`.
- Cả 5 cấu hình đều không có edge. Nến SSI 07/2025→03/2026 còn sạch cho chiến lược mới (đăng ký trước).

## 2026-11-12 — Đăng ký trước giai đoạn kiểm tra THỨ BA (nến SSI) cho #4

- `research/log.md`: luật cho W0 = nến SSI 23/07/2025→24/03/2026 (chế độ nến), chỉ cho #4, tham số chốt 10/11, `n_trials` giữ 5. Ghi TRƯỚC khi chạy pooled #4 trên DNSE.
- Thứ tự: pooled DNSE trước; KHÔNG CÓ EDGE ⇒ dừng, không chạy SSI; CHƯA ĐỦ/CÓ EDGE ⇒ kiểm tra dữ liệu (≥ 80% lệnh DNSE có lệnh SSI cùng ngày/chiều ở W1/W2) rồi kết luận 3 cửa sổ (≥ 30 lệnh, lãi cả 3 cửa sổ, p×5 < 0,1, trượt 2 tick > 0).
- Việc còn: mở rộng `backtest.pooled` nhận thêm nguồn nến cho cửa sổ riêng (test trước).
- Rủi ro/giả định: chế độ nến bi quan ~0,2 điểm/lệnh (thiên về KHÔNG CÓ EDGE); lịch nghỉ 2025 chưa kiểm chéo; ~8 ngày SSI thiếu quanh roll.

## 2026-11-11 — Đối chiếu nến SSI với DNSE (Desktop): dùng được cho nghiên cứu

- `compare_bars.py data/ssi data/history`: 132 ngày trùng, 31.811 phút chung; giá đóng lệch TB 0,079 điểm (< 1 bước), max 2,9; volume khớp hệt 98,5% phút (tổng 24,99tr / 24,97tr); OHLC khớp hệt 56,7% (lệch ở mở/cao/thấp — gán khớp lệnh ở biên phút khác nhau).
- ⇒ SSI `volume_reliable=true` (zip mới; Desktop đổi tại chỗ bằng lệnh một dòng). Dùng chung: `--bars data/history/ohlc1m data/ssi/ohlc1m` — trùng thì bản đọc TRƯỚC (DNSE) thắng.
- `compare_bars.py`: dùng `merge(suffixes=…)` thay `join(lsuffix/rsuffix)` (pandas mới báo deprecated).

## 2026-11-11 — Nến 1 phút VN30F từ SSI (kết nối Claude, nghiên cứu): 23/07/2025 → 11/11/2026 + `scripts/compare_bars.py`

- Tải qua `marketdata_list_intraday_stock_infor` (25 lần × 30 ngày): 365 (HĐ, ngày), 90.516 nến, 326 ngày giao dịch, thiếu 8 ngày (đầu HĐ mới sau roll) + HĐ kế tiếp ở 5 ngày trước roll. Ghi `ssi/ohlc1m/<HĐ>/<ngày>.parquet` (cùng schema kho DNSE, `source=ssi`, `volume_reliable=false`) + `_manifest.json`; gửi người dùng dạng zip (2,3 MB) ⇒ giải nén vào `data/` (⇒ `data/ssi/ohlc1m`).
- `scripts/compare_bars.py <kho1> <kho2>`: so (HĐ, ngày) trùng — khớp OHLC, lệch giá đóng, khớp volume, ngày lệch nhiều nhất. Test `tests/test_compare_bars.py` (5). Chạy `python scripts/compare_bars.py data/ssi data/history` trước khi dùng SSI.
- Dùng chung với DNSE: `--bars data/history/ohlc1m data/ssi/ohlc1m` ⇒ trùng thì giữ bản DNSE (volume tin được). Backtest trên SSI là chế độ NẾN (bi quan hơn tick). Kho SSI KHÔNG dùng lại để kết luận #1–#5.

## 2026-11-11 — #3 kiểm định OOS gộp: KHÔNG CÓ EDGE

- `backtest.pooled` #3: 25/03→08/05 12 lệnh −4,26tr; 01/09→11/11 28 lệnh +2,07tr; gộp 40 lệnh −2,19tr, p 0,656, trượt 2 tick −2,99tr ⇒ KHÔNG CÓ EDGE (research/log.md). #4 đang chạy.

## 2026-11-11 — Tải thêm 25/03→08/05/2026; `backtest/pooled.py` (kiểm định OOS gộp theo luật đăng ký trước)

- `download_history.py --start 2026-03-16 --end 2026-05-10` (laptop): 29 ngày, 0 lỗi, 3.169 request; 17/03–24/03 rỗng ⇒ DNSE lưu tới ~25/03 (≈ 7,5 tháng cuộn). Kho: 25/03 → 10/11/2026.
- `backtest/pooled.py`: lệnh OOS = ngày vào thuộc các `--window`; CÓ EDGE ⇔ ≥ 30 lệnh gộp, P&L > 0 ở MỌI cửa sổ, p sign-flip gộp × n_trials < 0,1, P&L gộp trượt 2 tick > 0 (đúng luật research/log.md 11/11). Chạy engine tick trên toàn kho 2 lần (trượt thường / căng). Test `tests/test_pooled_oos.py` (8).
- Recorder ngày đầu: 865.246 tick (70.981 khớp) 09:42→14:45; cảnh báo "khoảng trống 2.562 s" = trước khi bật recorder, "hụt 429 HĐ" ≈ 75 s chạy lại 09:56→09:58 — không phải lỗi feed; kiểm lại ngày chạy liền.

## 2026-11-11 — Paper #3 ngày đầu: kết thúc phiên đúng, báo cáo Telegram OK

- Runner chạy 10:06 → 14:45 không lỗi; `/status`, `/pnl` trả lời; 14:45:01 tự thoát + báo cáo ("hết phiên", 0 lệnh — khởi động sau 09:00 nên #3 không xét vào, đúng thiết kế). Feed runner nhận ~756 nghìn tick cả phiên, song song recorder.

## 2026-11-11 — Chốt lời từng phần (scale-out) trong đường đặt lệnh — CHƯA bật cho chiến lược nào

- `Signal.take_profits = ((giá, KL), …)` (tổng KL ≤ qty, phần dư = runner chạy tới stop/EXIT/flatten) + `breakeven_after_first_tp`; kiểm hợp lệ trong `Signal.__post_init__`; không dùng chung với `take_profit` (giữ nguyên hành vi một mức).
- `core/execution.py`: mỗi mức một LO `take_profit`; stop luôn MỘT lệnh KL = |net|; tổng KL TP đang chờ ≤ |net| (phân bổ mức gần trước, cắt cả trong một mức) ⇒ vào lệnh khớp một phần / stop khớp một phần không bao giờ làm đảo chiều; mức đã khớp không đặt lại, lệnh mức không đổi thì giữ; mức đầu khớp ⇒ dời stop về giá vốn (nếu bật). Mức chốt lời sai phía so với stop ⇒ bỏ tín hiệu.
- `risk/risk_manager.py`: nhiều lệnh `take_profit` cùng chiều được nếu tổng KL chờ ≤ |net| (1 HĐ ⇒ TP thứ hai vẫn bị chặn như cũ); stop và lệnh đóng vẫn chỉ một.
- Test `tests/test_scale_out.py` (22, gồm backtest: vào 3, chốt 1360 + 1370, dời hoà vốn, runner thoát 14:20); mutation 4 chốt (trần tổng TP, ghi KL mức, hoà vốn, risk) ⇒ đỏ.
- Chưa bật: `risk.max_contracts` vẫn 1; chiến lược #3 vẫn 1 HĐ. Dùng cho cấu hình #3b (đăng ký trước, kiểm định) sau khi #3 qua kiểm định trên dữ liệu thêm.
- Dữ liệu: DNSE lưu khớp lệnh ~7 tháng cuộn (15/04/2026 có, 16/03/2026 trống) ⇒ tải được thêm ~16/03→08/05/2026, phải tải SỚM (ngày cũ bị xoá dần).

## 2026-11-11 — Paper #3 chạy lần đầu trên laptop (kiểm vận hành)

- 10:06 `live.runner --strategy strategy.morning_momentum:MorningMomentum` (paper): nạp lịch sử 10 phiên OK, Telegram báo khởi động kèm tên chiến lược, `/status` trả lời (phẳng, feed khoẻ, ping DNSE 1s). Khởi động sau 09:00 ⇒ hôm nay không vào lệnh (thiếu nến 09:00). Đang kiểm recorder + runner cùng mở feed.

## 2026-11-11 — Recorder chạy thật trên laptop ✅

- `record_today.py --assume-computed-contract` 09:42–09:56: 69.282 dòng, 169 part (5 s/part), 0 lỗi ghi, Ctrl+C ⇒ gộp `ticks.parquet` OK; 3.000–7.400 message/phút. Tiếp: hẹn giờ Task Scheduler.

## 2026-11-11 — Feed DNSE chạy thật ✅ (probe lần 2): 4.450 tick/120 s, board G1

- Sau khi chuyển theo SDK 2.4.1: xác thực qua, 1 kết nối, 0 ngắt; 200 message đầu: 153 sổ lệnh + 28 khớp lệnh, mọi message `boardId: G1` ⇒ chỉ đăng ký G1. `time` = `{Seconds, Nanos}`. Bản ghi thật vào fixture + `test_real_messages_end_to_end`.
- Tiếp: chạy tay recorder 10–15′, rồi hẹn giờ.

## 2026-11-11 — Feed DNSE: chuyển giao thức theo SDK chính thức 2.4.1 (probe thật: 0 tick, AUTH_FAILED)

- Probe laptop 09:24: 5 kết nối, 0 tick; message thô: `{"action":"error","code":"AUTH_FAILED","message":"authentication failed: nonce is required"}` mỗi lần. Hai lỗi: nonce gửi dạng số; feed chỉ nhận `auth_error` là lỗi ⇒ coi `error` là thành công ⇒ đăng ký ⇒ server đóng ⇒ lặp.
- SDK `dnse` 0.5.0 (nguồn cũ của feed) có cùng lỗi; SDK chính thức `dnse-sdk-openapi` 2.4.1: nonce chuỗi, `auth_success`, đăng ký `{"action":"subscribe","channels":[…]}` mỗi kênh, khớp lệnh `tick.<board>.json` (`matchPrice`/`matchQtty`/`totalVolumeTraded`/`time`), giá tốt nhất `top_price.<board>.json` (`bid`/`offer` danh sách `{price,qtty}`).
- `feeds/data_feed_dnse.py`: theo 2.4.1; phản hồi xác thực ≠ `auth_success` ⇒ `FeedAuthError` (dừng, không lặp); `error` giữa phiên ⇒ đếm `server_errors` + log; `time` chuỗi không múi giờ ⇒ chọn VN/UTC gần lúc nhận (≤ 10′); backoff chặn tràn số. Giữ đọc dạng cũ để tương thích.
- Test: fixture thêm bản ghi THẬT (`real_welcome`, `real_auth_failed`) + mẫu 2.4.1; `tests/test_feed_dnse.py`, `tests/test_recorder_roll_eve.py` cập nhật.
- ❓ còn chờ probe lần 2: xác thực có qua không, board của VN30F, tên trường/định dạng `time` thật.

## 2026-11-10 — Runner paper chạy chiến lược chọn bằng `--strategy` (#3)

- Runner đã có `--strategy module:Class` + nạp lịch sử nhiều phiên cho chiến lược `history_days > 0`. Thêm: sai module/class ⇒ log rõ + thoát 2 (trước đây văng traceback); cấu hình chiến lược sai (`ValueError`) ⇒ thoát 2; tin khởi động ghi tên chiến lược (`TITLE` / tên class).
- Test `tests/test_runner_strategy_choice.py`: #3 chạy cả ngày qua runner + PaperBroker thật (tick → nến → Long sau 13:01, stop 0,30·ADR, EXIT sau 14:20), tin khởi động, `--strategy` sai.
- `docs/runner.md`: lệnh paper #3 + điều kiện lịch sử (đủ tới phiên hôm qua; ngày trước roll cần HĐ kế tiếp — 18/11/2026 ⇒ tải VN30F2612 ngày 18/11 trước phiên 19/11).

## 2026-11-10 — Tải bù 09–10/11 (Desktop); chốt ❓ tham số phân trang DNSE

- `download_history.py --start 2026-11-07 --end 2026-11-10`: 09/11 103.726 dòng, 10/11 109.197 dòng, 0 lỗi, 230 request. Phân trang chạy bằng `nextPageToken` ⇒ chốt ❓ trong broker_notes. Dữ liệu này hiện chỉ ở Desktop (laptop còn tới 06/11).

## 2026-11-10 — Robustness tick #3/#4/#5: CHƯA ĐỦ (mẫu nhỏ); #5 rõ ràng không có edge

- #3 IS +8,80tr (33 lệnh) / OOS +1,49tr (25 lệnh, p 0,389), độ nhạy 6/6, walk-forward 2/4. #4 IS +2,57tr (11) / OOS +1,99tr (13, p 0,373), độ nhạy 4/6. #5 IS −10,79tr / OOS −5,16tr ⇒ dừng.
- Kế hoạch (research/log.md): kéo dài OOS bằng dữ liệu mới, không đổi tham số; kết luận khi OOS ≥ 30 lệnh.
- Nhận xét phụ: báo cáo robustness để trống "Max drawdown %" và "Lợi nhuận / vốn" (không truyền `initial_capital_vnd` như `backtest.engine`).

## 2026-11-10 — Chiến lược #5 đảo chiều về VWAP (`strategy/vwap_reversion.py`)

- Theo đăng ký trước: VWAP ngày = Σ(TP × KL)/ΣKL nến từ 09:00 (bỏ KL 0); xét nến giờ mở 09:29…13:59, BỎ nến đóng đúng 11:30 (risk chặn mở — làm rõ thực thi, ghi log); |đóng − VWAP| ≥ 0,40·ADR10 và phẳng ⇒ vào ngược chiều, TP = VWAP, stop 0,25·ADR10 xa thêm; ≤ 2 tín hiệu vào/ngày; EXIT khi nến ≥ 14:19 đóng. `settings.strategy.vwap_reversion`.
- Test `tests/test_strategy_vwap_reversion.py` (29, gồm tích hợp engine: Short chốt lời ở VWAP; CLI robustness); mutation (đảo chiều, bỏ chặn nến 11:30, bỏ giới hạn lượt) ⇒ đỏ.
- **Chạy thật (người dùng):** `python -m backtest.robustness --ticks data/history/trades --split 2026-09-01 --strategy strategy.vwap_reversion:VwapReversion --out reports/s5_robust_ticks.html`.

## 2026-11-10 — Chiến lược #4 ngày xu hướng (`strategy/trend_day.py`)

- Theo đăng ký trước: m = đóng nến quyết định (đầu tiên trong [09:59, 10:04)) − mở nến đầu [09:00, 09:05); |m| ≥ 0,35·ADR10 và phẳng ⇒ theo m lúc 10:00, stop 0,30·ADR10, không TP; quyết định MỘT lần (giờ đầu yếu ⇒ cả ngày không vào); EXIT khi nến ≥ 14:19 đóng. `settings.strategy.trend_day`; `TITLE`/`ROBUSTNESS_PARAMS` cho robustness.
- Test `tests/test_strategy_trend_day.py` (25, gồm tích hợp engine vào 10:00/thoát 14:20, CLI robustness); mutation (đảo hướng, bỏ chốt một-lần) ⇒ đỏ.
- **Chạy thật (người dùng):** `python -m backtest.robustness --ticks data/history/trades --split 2026-09-01 --strategy strategy.trend_day:TrendDay --out reports/s4_robust_ticks.html`.
- Làm #4 trước khi có kết quả #3 — không ảnh hưởng: tham số #4 đã chốt trong đăng ký trước.

## 2026-11-10 — Chiến lược #3 đà sáng → chiều (`strategy/morning_momentum.py`) + robustness `--strategy`

- Đăng ký trước #3/#4/#5 trong `research/log.md` (tham số chốt trước khi viết code; `n_trials` = 5).
- `strategy/indicators.py::adr_before` (ADR N phiên trước, bỏ bar hôm nay, thiếu ⇒ None) — dùng chung cho #3–#5.
- `MorningMomentum`: m = đóng nến cuối [11:25,11:30) − mở nến đầu [09:00,09:05); quyết định MỘT lần ở nến đầu phiên chiều [13:00,13:05) (11:30 risk chặn mở); |m| ≥ 0,25·ADR10 ⇒ theo m, stop 0,30·ADR10 từ đóng nến quyết định, không TP; EXIT khi nến ≥ 14:19 đóng. Thiếu nến mốc / thiếu lịch sử ⇒ không giao dịch. `settings.strategy.morning_momentum`.
- `backtest.robustness --strategy module:Class` (mặc định ORB); class có `ROBUSTNESS_PARAMS` ⇒ độ nhạy trên đúng các khoá đó, `TITLE` ⇒ tiêu đề báo cáo.
- Test: `tests/test_strategy_morning_momentum.py` (30, gồm tích hợp engine: vào 13:01, thoát 14:20). Chạy thử robustness tick trên dữ liệu giả: OK.
- **Chạy thật (người dùng):** `python -m backtest.robustness --ticks data/history/trades --split 2026-09-01 --strategy strategy.morning_momentum:MorningMomentum --out reports/s3_robust_ticks.html`.
- Chưa: runner live/paper chọn chiến lược theo cấu hình (hiện chỉ ORB) — chỉ làm nếu một chiến lược CÓ EDGE.

## 2026-11-10 — Telegram kênh trading đã cài (laptop)

- Bot `@binh_vn30f_bot`; `TELEGRAM_TRADING_BOT_TOKEN/_CHAT_ID` trong `.env` laptop (không commit); `monitoring.telegram.send_message` gửi thử thành công. `/kill`, `/status`, `/pnl`, `/otp` chỉ nhận từ chat id này.

## 2026-11-10 — ORB #1/#2 kiểm định theo tick thật: vẫn KHÔNG CÓ EDGE

- `backtest.robustness --ticks` (laptop, 10,99 triệu tick): #1 OOS −1.302.700đ (p 0,553, trượt 2 tick −2.772.700đ); #2 OOS −669.300đ (p 0,551, trượt 2 tick −1.829.300đ). Độ nhạy và walk-forward đạt ngưỡng nhưng OOS lỗ + p không đạt ⇒ KHÔNG CÓ EDGE.
- 4/4 lần xem OOS (nến + tick, #1 + #2) đều lỗ ⇒ dừng ORB; OOS hiện tại đã "bẩn", cần dữ liệu recorder mới. Ghi `research/log.md`.

## 2026-11-10 — Sửa: đóng vị thế lúc nghỉ trưa (stop bị huỷ + gửi MTL mỗi vòng)

- **Lỗi** (phát hiện khi đo RAM `TickStore`): chạm lỗ ngày/khoá ngay trước 11:30 ⇒ `_close` huỷ stop/TP và xoá kế hoạch RỒI gửi MTL ⇒ MTL bị từ chối (ngoài phiên liên tục) ⇒ vị thế không stop suốt giờ trưa; vòng sau "không có kế hoạch ⇒ đóng" ⇒ MTL mới mỗi vòng (live mỗi giây ⇒ ~5.400 lệnh bị từ chối gửi lên DNSE). `/kill` lúc trưa ⇒ runner thoát sau `kill_flat_timeout_s` ⇒ mất luôn stop do bot giữ.
- **Sửa** `core/execution.py`: ngoài phiên liên tục `_close` hoãn (không huỷ, không gửi, giữ kế hoạch), sự kiện `deferred` MỘT lần (nói giờ sẽ đóng); `maintain()` đứng yên; hành động risk lặp lại chỉ ghi ≤ 1 lần/phút.
- **Sửa** `live/runner.py`: chuyển `deferred` lên Telegram (⚠️); bộ đếm chờ đóng sau `/kill` tạm dừng ngoài phiên liên tục, đếm lại từ lúc vào phiên.
- Test: `tests/test_execution.py::TestOutsideContinuous` (6), `tests/test_runner.py::test_kill_at_lunch_waits_for_pm_open_instead_of_timing_out`; mutation (bỏ chốt) ⇒ đỏ. Kịch bản giả cũ: 27.331 lệnh bị từ chối ⇒ 0.
- Còn ❓: sở có nhận LO/huỷ trong giờ trưa không (broker_notes §3.8) — hiện không dựa vào. Sau 14:30 (ATC) mà còn vị thế ⇒ báo "KHÔNG còn phiên liên tục — xử lý tay" (flatten_time 14:25 vốn để tránh tình huống này).

## 2026-11-10 — `TickStore`: backtest/robustness `--ticks` đọc dần theo ngày (RAM ~1 ngày thay cho cả kho)

- Đo thực tế ~570 B/tick ⇒ kho 6 tháng (~14,5 triệu tick) ≈ 8 GB nếu nạp hết; laptop 15 GB không đủ an toàn.
- `backtest.ticks.TickStore(paths, source, tick_size=, spread_ticks=)`: lúc tạo chỉ liệt kê file theo tên `YYYY-MM-DD` + kiểm nguồn (đọc riêng cột `source`); mỗi lượt `iter(date_from, date_to)` đọc lại TỪNG NGÀY, sắp theo thời gian, gắn báo giá giả. Tên không phải ngày ⇒ lỗi; dòng khác ngày tên file ⇒ lỗi.
- `run_robustness` nhận `TickStore` (IS = `iter(date_to=split−1)`), kết quả y hệt khi đưa list (test). CLI `backtest.engine --ticks` và `backtest.robustness --ticks` dùng `TickStore`.
- Thêm: `fill_missing_quotes_inplace`; `Tick` dùng `slots=True`.
- Đo (10 ngày giả cỡ thật, đúng lịch phiên): robustness đỉnh RAM 274 MB, 174 s (bản cũ ~2 GB). Ước tính kho thật 127 ngày: < 1 GB, ~40–90 phút/cấu hình.
- **Phát hiện khi đo (CHƯA sửa — module khác):** chạm lỗ ngày ngay trước 11:30 ⇒ huỷ stop, MTL đóng bị từ chối trong giờ nghỉ trưa, rồi mỗi vòng `risk.check` lại gửi MTL mới ⇒ vị thế KHÔNG có stop suốt giờ trưa + bắn lệnh liên tục lên broker (live: mỗi giây). Backtest dữ liệu thật không gặp (không có tick giờ trưa). Cần xử lý trong `core/execution.py`/`risk` trước khi chạy paper.

## 2026-11-10 — Laptop setup; `live.allowed_machine = CFA-BINHLD-LT`

- Laptop: repo ở `D:\Future-trading`, `.venv`, pytest qua hết. Chỉ laptop được chạy runner paper/live; Desktop chỉ backtest / tải dữ liệu / probe.
- Còn null: `paths.dashboard_warehouse` (không cần), `brokers.dnse.trading_token_ttl_seconds` (sau UAT), `brokers.ssi.*` (khi có khoá SSI).

## 2026-11-09 — ORB #1 IS theo tick thật: +3,21tr (nến: −3,78tr) — kiểm mô hình khớp

- Người dùng chạy `backtest.engine --ticks data/history/trades --to 2026-08-31`: 142 lệnh, +3.208.600đ sau phí.
- Random walk (4 seed × 125 ngày): mô hình tick không tạo lãi giả; mô hình nến bi quan hơn 0,20–0,23 điểm/lệnh.
  Ghi `research/log.md` mục "Mô hình khớp lệnh"; quyết định đánh giá lại #1/#2 bằng `robustness --ticks` (n_trials giữ 2).

## 2026-11-09 — Backtest tick: bỏ qua file ngoài khoảng ngày trước khi đọc

- `backtest.ticks.load_tick_files(..., date_from, date_to)`: file/thư mục tên `YYYY-MM-DD` ngoài khoảng ⇒ không đọc; các dòng còn lại vẫn lọc theo ngày; lọc hết ⇒ danh sách rỗng (không lỗi). `backtest.engine --ticks --from/--to` dùng nó — trước đây đọc cả 6 tháng (~14 triệu dòng, vài GB RAM) rồi mới lọc.
- Ước lượng RAM: ~240 B/tick ⇒ ~26 MB/ngày khớp lệnh, IS (~77 ngày) ≈ 2 GB, đỉnh ~4 GB lúc gắn báo giá giả. `backtest.robustness --ticks` vẫn đọc toàn bộ (cần cả OOS) — chưa đổi.

## 2026-11-09 — ORB #2 (lọc độ rộng biên / ADR) trên dữ liệu thật: KHÔNG CÓ EDGE

- `backtest.robustness --set strategy.orb.range_filter.enabled=true` (OOS từ 01/09, n_trials 2): OOS −1.459.300đ, p = 0,588, trượt 2 tick −2.779.300đ, 0% biến thể ±20% lãi, 25% đoạn walk-forward lãi ⇒ **KHÔNG CÓ EDGE**. Ghi `research/log.md` dòng #2.
- Cả hai cấu hình ORB đã đăng ký đều thất bại; nguyên nhân chính: chi phí ~0,47 điểm/lượt (phí + thuế) + trượt/nửa spread lớn hơn lợi thế thô. Không paper/live.

## 2026-11-09 — `--set` cho backtest/robustness (bật ORB #2 không cần sửa settings)

- `backtest.engine` và `backtest.robustness` nhận `--set khoá.chấm=giá_trị` (lặp được; giá trị đọc như YAML; khoá phải tồn tại, sai ⇒ thoát 2). Đổi cấu hình CHỈ cho lần chạy — không bật `range_filter` trong `settings.yaml` (bật ở đó thì runner live/paper cũng đòi lịch sử). Tiêu đề báo cáo robustness ghi ORB #1/#2 theo cấu hình.
- Test viết trước `tests/test_cli_set_override.py` (7). 1267 test.

## 2026-11-09 — ORB #1 trên dữ liệu thật: KHÔNG CÓ EDGE

- In-sample (11/05–31/08): 141 lệnh, −3.784.700đ sau phí. `backtest.robustness` (OOS từ 01/09, n_trials 2): **KHÔNG CÓ EDGE** — OOS −2.292.700đ, p = 0,609, trượt 2 tick −3.652.700đ, 0% biến thể ±20% lãi, 25% đoạn walk-forward lãi. Ghi vào `research/log.md` dòng #1.
- Ước tính: phí ~46.700đ/lượt (≈ 0,47 điểm) ⇒ IS trước phí ≈ +2,8tr (≈ +0,2 điểm/lượt, đã gồm trượt + nửa spread giả) — chi phí ăn hết.
- ⇒ ORB #1 KHÔNG được paper/live. Phần OOS 01/09–06/11 đã dùng cho #1.

## 2026-11-09 — Chốt mốc chia IS/OOS + luật dữ liệu ≤ 1% (người dùng chọn, trước khi xem kết quả)

- `scripts/check_history.py` trên kho thật: 133/133 mục, 127 ngày, 32.053 nến, không ngày đáng ngờ; 53 ngày có vài phút thiếu lệnh (chủ yếu 09:00/14:45/13:00); 09/06 thiếu 452 HĐ lúc 09:39–09:43 (giữa phiên, thuộc IS).
- Người dùng chọn: **OOS từ 2026-09-01**; luật "dữ liệu tin được" = **≤ 1% nến** volume không tin được. Ghi vào `research/log.md` (mục riêng, không thêm dòng ⇒ `n_trials` vẫn 2).
- `backtest/robustness.py`: `VerdictRules.max_unreliable_volume_frac = 0.01`, `data_reliable()`; HTML ghi tỉ lệ. `backtest/report.py`: cảnh báo mạnh chỉ khi > 1%, dưới ngưỡng thì ghi chú. 10 test mới; thử phá 4 cơ chế ⇒ 0 sống. 1260 test.

## 2026-11-09 — Tải xong 6 tháng; `scripts/check_history.py`

- Lượt 2: 24 mục còn lại tải xong, 0 lỗi ⇒ đủ 133 mục kế hoạch 11/05–06/11/2026 (≈127 ngày giao dịch + HĐ kế tiếp các ngày trước roll), tổng ~12.300 request qua 2 ngày hạn mức.
- `scripts/check_history.py --start … --end …`: đối chiếu kho với `plan_days` — mục ok / rỗng / lỗi / thiếu, ngày thiếu lệnh hoặc có phút volume không tin được (chỉ báo), ngày đáng ngờ (< 150 nến, nến đầu sau 09:05, nến cuối trước 14:25; không kiểm độ phủ HĐ kế tiếp ngày trước roll). Mã thoát 0/1.
- Test viết trước `tests/test_check_history.py` (9). Thử phá 9 cơ chế ⇒ 2 sống ⇒ thêm 2 test ⇒ hết. 1250 test.

## 2026-11-09 — Tải cả dải lần 1: 108 ngày; sửa nhận diện hết hạn mức (429 không header)

- Lượt tải 11/05–06/11: 108 ngày ghi xong (≈ 93 request/ngày nhờ phân trang), 10.024 request; 24 ngày lỗi `429 [OA-400] Rate Limit Exceeded` vì 429 thật KHÔNG kèm `X-Ratelimit-Remaining` ⇒ downloader cũ ghi lỗi từng ngày (ngày lỗi không bị đánh dấu xong ⇒ lần sau tải lại, không mất gì).
- Sửa `HistoryClient`: nhớ `X-Ratelimit-Remaining/Reset` từ mọi response thành công; còn 0 ⇒ `QuotaExhausted` TRƯỚC khi gửi (qua mốc reset thì quên); 429 lặp lại sau các lần chờ ngắn ⇒ `QuotaExhausted` (dừng cả lượt) thay vì lỗi từng ngày.
- 4 test mới (server giả gửi Remaining trên 200 và 429 không header như thật; đồng hồ tường cố định trong test). Thử phá 6 cơ chế ⇒ 0 sống. 1241 test.

## 2026-11-09 — Dữ liệu 1 ngày ĐẦY ĐỦ; phân trang mọi cửa sổ; dừng gọn khi hết hạn mức

- Tải lại 06/11 với phân trang: **110.501 lệnh, `volume_gap` 0, không phút nào bị đánh dấu, 369 request** ⇒ không cần đổi luật "dữ liệu tin được" của robustness.
- Hạn mức DNSE nhóm /price = 10.000 request / 24 giờ (reset đúng 24h sau) ⇒ ~27 ngày dữ liệu / ngày đêm nếu chia đôi cửa sổ.
- Downloader: phân trang cho MỌI cửa sổ đầy (không chỉ giây ATO/ATC; ước ~3× ít request hơn), không được ⇒ chia đôi (thử phân trang đúng 1 lần mỗi tên); log tên tham số trang chạy được. Hết hạn mức (`Remaining 0` không `Retry-After`, hoặc `Retry-After` > 5 phút) ⇒ `QuotaExhausted`: dừng cả lượt, KHÔNG đánh dấu ngày dở, báo mốc reset, mã thoát 3; chạy lại để tải tiếp.
- 7 test mới; thử phá 7 cơ chế ⇒ 2 sống ⇒ thêm 2 test ⇒ hết. 1237 test.

## 2026-11-09 — `limit` tối đa 1000; phân trang tự kiểm cho giây ATO/ATC

- Tải lại 06/11: server từ chối `limit` 2000 ("limit must be between 1 and 1000"); manifest đánh dấu đúng 3 phút 09:00, 14:29, 14:45 (thiếu 2.986 HĐ).
- Downloader: `limit` mặc định = 1000 (giảm ~½ số request). Giây vẫn đầy ⇒ phân trang bằng `nextPageToken`: thử tên tham số `nextPageToken` rồi `pageToken`, chỉ nhận trang sau khi nó CŨ hơn + không trùng (`_older_and_disjoint`), nhớ tên đã chạy; server lờ / 400 ⇒ giữ phần đã có, phút đó bị đánh dấu. Tối đa 100 trang/giây.
- 10 test mới (server giả có tham số trang cấu hình được, trả token cả trang cuối, từ chối tham số). Thử phá 8 cơ chế ⇒ 5 sống ⇒ thêm 6 test ⇒ hết. 1231 test.

## 2026-11-09 — Tải thử 1 ngày: giây khớp định kỳ ATO/ATC bị cắt ⇒ xin lại limit lớn + đánh dấu theo phút

- Người dùng tải 06/11/2026: 108.976 lệnh / 705 request, `volume_gap` 2.986 HĐ — chỉ ở giây 09:00:00 (ATO) và 14:45:00 (ATC), mỗi giây > 500 lệnh cùng lúc.
- Hậu quả nếu để nguyên: cả ngày bị đánh dấu volume không tin được ⇒ ngày nào cũng vậy ⇒ `robustness` luôn "CHƯA ĐỦ".
- Sửa: giây đầy ⇒ thử lại `limit` 2.000 rồi 10.000 (server từ chối ⇒ giữ phần đã có); `unreliable_minutes` đánh dấu đúng phút quanh chỗ hụt KL luỹ kế (cả phút trước và sau chỗ hụt; lệnh đầu ngày phải có luỹ kế = KL của nó); không có luỹ kế ⇒ cả ngày không tin. Manifest ghi `unreliable_minutes`. Server giả trong test trả mới-nhất-trước như thật.
- 6 test mới; thử phá 8 cơ chế ⇒ 3 sống ⇒ thêm 2 test ⇒ hết. 1223 test.
- Nếu DNSE không cho limit lớn: phút 09:00 và 14:45 (± phút liền kề) vẫn bị đánh dấu mỗi ngày ⇒ cần xem lại luật "dữ liệu tin được" của robustness (hiện yêu cầu 0 bar không tin được) — chờ kết quả tải lại.

## 2026-11-09 — Probe lịch sử DNSE trên dây: sửa đọc thời gian khớp lệnh

- `dnse_history_probe.py`: trades nhận epoch giây (định dạng khác ⇒ 400); `time` là giờ VN CÓ mili-giây ⇒ downloader cũ sẽ lỗi ở MỌI cửa sổ khớp lệnh ⇒ đã sửa `parse_trade_times` (nhận có/không mili-giây), test với chuỗi thật. Lịch sử khớp lệnh: ≥ 6 tháng, < 12 tháng.
- OHLC: HĐ đã đáo hạn ⇒ 400 "invalid symbol"; HĐ hiện tại ⇒ rỗng với `nextTime = from` (downloader cũ coi là lỗi "nextTime không tăng" ⇒ đã sửa). ⇒ **Nến 1 phút giờ dựng từ khớp lệnh** (`bars_from_trades`, mặc định `--kinds trades`, `source = dnse_trades`, `volume_reliable` = KL luỹ kế khớp); thiếu nến mà có file khớp lệnh ⇒ dựng lại không gọi mạng; không ghi đè nến có sẵn trừ `--force`. 6 test mới, thử phá 10 cơ chế ⇒ 0 sống. 1218 test.
- Sửa test chập chờn `test_feed_down_is_unhealthy_immediately` (ngủ cứng 50ms ⇒ chờ điều kiện tối đa 2s). 1212 test.

## 2026-11-09 — Probe DNSE (chỉ đọc) chạy trên dây lần đầu

- `dnse_trading_probe.py` trên production: 7/7 request 200 — chữ ký HMAC path không kèm query được chấp nhận; có 1 tiểu khoản phái sinh (số đặt ở `.env`); gói vay id 1306 (initialRate 0,1848) ⇒ `brokers.dnse.loan_package_id: 1306`; secdef nhận KRX 41I1GB000 (VN30F2611).
- **Lỗi thật bắt được nhờ probe**: `/positions` trả khoá `positions` (không phải `deals` như SDK) ⇒ adapter cũ báo lỗi mỗi lần đọc vị thế (runner sẽ từ chối khởi động). Đã sửa (nhận cả hai, khuôn khác ⇒ lỗi rõ), probe cũng đọc `positions`; test với body thật `tests/test_dnse_real_responses.py` (7). Sổ lệnh `{"orders": []}` khớp; secdef xác nhận biên ±7%, đơn vị điểm. 1210 test.
- Còn ❓: chuỗi `orderStatus` thật và trường của từng vị thế (cần UAT order test), `trading_token_ttl_seconds` (cần xin OTP).

## 2026-11-09 — Vốn + giới hạn rủi ro (người dùng chọn)

- `backtest.initial_capital_vnd: 100000000`, `risk.max_daily_loss_points: 15` (1,5 triệu/HĐ ≈ 1,5% vốn), `risk.max_trades_per_day: 2`, `risk.max_consecutive_losses: 2`.
- Test "null ⇒ từ chối" của engine/risk chuyển sang bản sao settings (từng khoá); thêm test khoá giá trị người dùng chọn. 1203 test.
- Còn null: `live.allowed_machine` (người dùng), 4 khoá broker (sau khi có khoá API), `paths.dashboard_warehouse` (tuỳ chọn).

## 2026-11-09 — Phí + thuế theo biểu phí DNSE (01/05/2026)

- Người dùng gửi biểu phí DNSE áp dụng từ 01/05/2026 ⇒ `fees`: môi giới 1.000đ (< 100 HĐ/ngày), sở 2.700đ, bù trừ VSDC 2.550đ, thuế TNCN ≈ 17.100đ/HĐ/chiều (0,1% × giá × 100.000 × 18,48% / 2 ở giá ~1.850). Tổng ≈ 23.350đ ≈ 0,23 điểm/chiều.
- Thuế phụ thuộc giá (≈ 9,24đ × giá) — đang ước lượng cố định; cập nhật khi giá đi xa ~1.850 hoặc tỷ lệ ký quỹ đổi.
- Hai test cũ giả định phí trong repo còn null ⇒ đổi sang kiểm "null ⇒ từ chối" trên bản sao settings; thêm test khoá giá trị biểu phí. 1199 test.

## 2026-11-09 — `backtest.robustness` trên tick thật (`--ticks`)

- `run_robustness` nhận tick thay cho bar: mỗi lần chạy = `run_events(bars_from_ticks(…))`; chia IS/OOS, walk-forward, độ nhạy (chỉ IS) theo ngày của tick. CLI `--ticks` (loại trừ `--bars`), `--source` khi nhiều nguồn; khớp lệnh downloader được gắn bid/ask giả (`fill_missing_quotes`) trước khi chạy, có dòng ghi chú.
- Test viết trước `tests/test_robustness_ticks.py` (6). Thử phá 4 cơ chế ⇒ 1 sống (`--source` không được truyền) ⇒ thêm test ⇒ hết. 1198 test.

## 2026-11-09 — Lượt đóng khẩn cấp tính là THUA

**Quyết định của người dùng:** lượt kết thúc nhờ lệnh đối ứng khẩn cấp (broker chính mất kết nối) luôn tính là một lượt thua trong chuỗi thua.

**Đã xong** (`risk/risk_manager.py` `record_fill`)
- Lượt kết thúc bởi fill của lệnh tag `emergency`, hoặc đóng CHÉO broker (net mọi broker về 0 mà broker của fill vẫn còn vị thế) ⇒ `consecutive_losses += 1` bất kể P&L (P&L thật chưa chốt được khi hai chân còn mở). Không cộng hai lần khi vừa đối ứng vừa lỗ.
- Sửa lỗi kèm theo: gỡ hedge (`unwind`) trước đây tạo một **lượt ma** (chân gỡ đầu làm net rời 0 ⇒ `trades_today` +1, chân sau kết thúc lượt và được tính thắng/thua theo một chân). Nay fill tag `unwind` — hoặc fill khi net = 0 mà còn chân mở — không mở/kết thúc lượt ⇒ cả đợt khẩn cấp = đúng MỘT lượt thua, `trades_today` không đổi. Lãi/lỗ thực hiện của các chân vẫn vào lãi/lỗ ngày (`daily_pnl_points`).
- Sau khi `clear_emergency`, lượt khẩn cấp vẫn tính vào `max_consecutive_losses` (có test).
- Test viết trước `tests/test_emergency_streak.py` (11). Thử phá 7 cơ chế ⇒ 1 sống (tag `emergency` thừa khi đã có nhận dạng đóng chéo) ⇒ thêm test tag-trên-cùng-broker ⇒ hết. 1189 test.

~~Giả định: chân gỡ thứ hai mất tag sẽ bị coi là kết thúc lượt~~ ⇒ đã xử lý: `AccountState.unwinding` nhớ HĐ đang gỡ dở (giữ qua `new_day` chỉ khi còn chân mở), chân sau không tag vẫn không kết thúc lượt (3 test mới, thử phá 4 cơ chế ⇒ hết).

## 2026-11-08 — Phí sở + phí bù trừ VSDC (`fees.*`)

- `fees.exchange_fee_vnd_per_contract: 2700` (phí HNX HĐTL chỉ số, mỗi lượt mở/đóng — biểu phí công bố của nhiều CTCK) và `fees.clearing_fee_vnd_per_contract: 2550` (phí bù trừ VSDC sau KRX, FAQ KRX của DNSE; phí qua đêm hệ thống mới = 0). Ghi nguồn trong `settings.yaml`.
- Còn null (việc của bạn): `broker_fee_vnd_per_contract` (theo gói phí tài khoản), `tax_vnd_per_contract` (0,1% × giá trị chuyển nhượng, phụ thuộc giá + tỷ lệ ký quỹ) ⇒ backtest vẫn từ chối chạy tới khi điền.
- Không tính phí quản lý tài sản ký quỹ (0,0024%/tháng) — không theo HĐ, nhỏ với intraday.

## 2026-11-08 — Lịch nghỉ 2025–2026 (`config/holidays.yaml`)

**Đã xong**
- 2026 ĐỦ: 13 ngày thường (01–02/01, 16–20/02, 27/04, 30/04, 01/05, 31/08–02/09) theo thông báo HNX/HOSE (qua báo chí) và **kiểm chéo bằng dữ liệu ngày VN30** từ connector DNSE (10/11/2025–06/11/2026): đúng 13 ngày này không có phiên, mọi ngày thường khác có phiên. 02/01/2026: một bài báo ghi HNX vẫn giao dịch, nhưng VN30 không có phiên ⇒ ghi là nghỉ (❓, hướng an toàn).
- 2025: 12 ngày theo thông báo HNX qua báo chí (CHƯA kiểm chéo bằng dữ liệu — connector chỉ có 1 năm) ⇒ backtest dữ liệu 2025 không còn coi ngày nghỉ là "thiếu dữ liệu".
- `tests/test_holidays_config.py`: khoá danh sách 2026 theo dữ liệu đã quan sát; VN30F2602 đáo hạn 13/02.
- `check_calendar.py`: chỉ còn cảnh báo 2027.

**Việc của bạn**
- [ ] Khi HNX công bố lịch nghỉ 2027 (thường cuối năm nay): bổ sung Tết Đinh Mùi (mùng 1 = 06/02/2027), Giỗ Tổ, ngày nghỉ bù, 02/09. Bắt buộc TRƯỚC 2027 — lịch sai làm lệch ngày đáo hạn/roll.
- [ ] (tuỳ chọn) xem lại 02/01/2026 trên thông báo gốc của HNX.

## 2026-11-08 — Báo cáo backtest theo % vốn (`backtest.initial_capital_vnd`)

**Đã xong**
- `backtest/report.py`: `compute_metrics(trades, initial_capital_vnd)` thêm `return_pct` (P&L sau phí / vốn) và `max_drawdown_pct` (so với giá trị tài khoản tại đỉnh = vốn + lãi luỹ kế tới đỉnh); áp cho toàn bộ / IS / OOS; HTML có hai dòng mới + vốn ở đầu trang. Vốn null ⇒ không tính %, có cảnh báo; vốn ≤ 0 / không phải số ⇒ `ValueError` (CLI thoát 2).
- `backtest.engine` CLI đọc `backtest.initial_capital_vnd`. Sửa chú thích `synthetic_spread_ticks` trong settings cho đúng (±nửa spread từ golive #14).
- Test viết trước `tests/test_report_capital.py` (11). Thử phá 8 cơ chế ⇒ 0 sống. 1176 test.

**Việc của bạn**: điền `backtest.initial_capital_vnd` (vốn dự định cho bot).

## 2026-11-08 — Backtest trên tick thật (`backtest/ticks.py`, CLI `--ticks`)

**Đã xong**
- `load_tick_files(paths, source=None)`: đọc đệ quy; thư mục ngày recorder ⇒ `load_ticks` (gộp part, không đếm đôi khi gộp bị ngắt); file lẻ (khớp lệnh downloader) ⇒ đọc thẳng theo schema tick; file không phải tick ⇒ lỗi; nhiều nguồn mà không `--source` ⇒ lỗi (trộn nguồn ⇒ tick đôi).
- `fill_missing_quotes`: tick khớp thiếu CẢ bid lẫn ask (downloader) ⇒ bid/ask giả = last ∓ max(1, ⌈spread/2⌉) bước (`backtest.synthetic_spread_ticks`, giả định bi quan như tick giả từ bar); tick có báo giá giữ nguyên; báo cáo cảnh báo số tick bị giả báo giá.
- `python -m backtest.engine --ticks data/raw data/history/trades --source dnse …` (loại trừ với `--bars`; `--from/--to` áp cho tick) ⇒ `run_events` (bar dựng từ tick, khớp lệnh trên tick thật).
- Test viết trước `tests/test_backtest_ticks.py` (20). Thử phá 12 cơ chế ⇒ 2 sống (đọc thư mục recorder qua `load_ticks`; lọc ngày cho tick) ⇒ thêm 2 test ⇒ hết.
- 1165 test.

**Rủi ro / giả định còn lại**
- Khớp lệnh downloader không có báo giá ⇒ spread là GIẢ ĐỊNH (như bar); chỉ recorder cho bid/ask thật.
- Khối lượng sổ lệnh coi như vô hạn khi tick không có `bid_qty/ask_qty`.
- ~~`backtest.robustness` vẫn chỉ chạy trên bar~~ ⇒ có `--ticks` (09/11).

## 2026-11-08 — Chênh lệch roll = trung vị nhiều phút

**Đã xong**
- `core/continuous.py` `measure_gap(old, new, minutes=K)`: trung vị của (đóng HĐ mới − HĐ cũ) trên K phút CHUNG cuối của ngày trước roll (ít hơn K thì dùng hết số có); `RollGap.n_minutes` ghi số phút thực dùng. `minutes=1` ⇒ y hệt cách cũ. `HistoryBuilder(gap_minutes=K)`.
- Khoá `contract.roll_gap_median_minutes: 15` dùng CHUNG cho backtest (`BacktestEngine`) và live (`live/history.py`, `runner.main`) ⇒ cùng chuỗi. Chỉ bắt buộc khi chiến lược cần lịch sử; null ⇒ `MissingSetting` (backtest) / thoát 2 (runner); không phải số nguyên ≥ 1 ⇒ lỗi.
- `data_quality.roll_gaps` ghi `(trung vị N phút)`; `assumptions["history"]` ghi K.
- Test viết trước `tests/test_roll_gap_median.py` (19): phút méo bị loại, K phút CUỐI (không phải đầu), chỉ phút chung, số chẵn ⇒ trung bình hai giữa, backtest và live cho cùng chuỗi, `runner.main` truyền K. Thử phá 12 cơ chế ⇒ 0 sống.
- 1145 test.

**Ảnh hưởng nghiên cứu:** ORB #2 chỉ dùng (đỉnh − đáy) ⇒ không đổi theo chênh lệch roll ⇒ kết quả #2 không phụ thuộc thay đổi này, không tính là cấu hình mới (`n_trials` giữ 2). Chiến lược sau này dùng MỨC giá lịch sử (MA, đỉnh/đáy hôm qua…) mới chịu ảnh hưởng.

**Rủi ro / giả định còn lại**
- HĐ kế tiếp mỏng ⇒ K phút chung cuối có thể rải trên nhiều giờ (lẫn biến động trong ngày). `n_minutes` trong báo cáo cho thấy khi ít phút chung.

## 2026-11-08 — ORB cấu hình #2: lọc theo độ rộng biên / ADR (dùng lịch sử nhiều ngày)

**Quyết định của người dùng:** dùng lịch sử để lọc ngày theo độ rộng biên; biến thể MỚI, baseline giữ nguyên.

**Đã xong**
- `strategy/baseline_orb.py`: `RangeFilter` (`strategy.orb.range_filter`: `enabled`, `adr_days`, `min_ratio`, `max_ratio`). Tắt / không có khoá ⇒ y hệt baseline, `history_days = 0`. Bật ⇒ `history_days = adr_days`; ADR = trung bình (đỉnh − đáy) của đúng `adr_days` phiên gần nhất trong `ctx.history` (bỏ bar hôm nay nếu lẫn vào); chỉ giao dịch khi `min_ratio ≤ biên/ADR ≤ max_ratio`; thiếu lịch sử / ADR = 0 ⇒ không giao dịch; lý do tín hiệu ghi tỉ lệ + ADR. Cấu hình sai ⇒ `ValueError`, null ⇒ `MissingSetting`.
- `config/settings.yaml`: `range_filter.enabled: false`, `adr_days: 10`, `min_ratio: 0.10`, `max_ratio: 0.60` — chốt trước khi xem dữ liệu.
- `backtest/robustness.py`: `params_for(settings)` — khi bật, độ nhạy ±20% gồm cả ba tham số lọc; CLI dùng nó.
- `research/orb_range_filter.md` (giả thuyết + đặc tả + cách chạy), `research/log.md` dòng #2 ⇒ `n_trials = 2` (p-value của CẢ HAI cấu hình bị phạt chọn lọc).
- Test viết trước `tests/test_strategy_orb_filter.py` (26), gồm qua `BacktestEngine` (ngày chưa đủ lịch sử không vào lệnh). Thử phá 18 cơ chế ⇒ 2 sống (bỏ bar hôm nay khỏi ADR; CLI robustness dùng tham số lọc) ⇒ thêm 2 test ⇒ hết.
- 1127 test.

**Rủi ro / giả định còn lại**
- CHƯA chạy trên dữ liệu thật — không có bằng chứng edge cho cả #1 lẫn #2.
- ADR tính trên mọi bar của phiên (gồm ATO/ATC); dữ liệu recorder và downloader có thể khác nhau ở bar ATO ⇒ lệch nhỏ.
- `adr_days` phiên đầu dữ liệu không có lệnh ⇒ ít lệnh hơn baseline, dễ rơi vào "CHƯA ĐỦ BẰNG CHỨNG".
- Bật trong live/paper ⇒ runner cần đủ 10 phiên trong `live.history_bar_dirs` (và HĐ kế tiếp ngày trước roll), không thì từ chối chạy.

## 2026-11-08 — Recorder ghi thêm hợp đồng kế tiếp ngày trước roll

**Đã xong**
- `feeds/data_feed_dnse.py`: `DnseFeed(extra_contracts=[…])` đăng ký thêm trên CÙNG kết nối (một message `symbols: [chính, kế tiếp]`) — không mở kết nối thứ hai (giới hạn số kết nối/khoá ❓, kết nối thừa có thể làm rớt kết nối của runner). Độ "im lặng" chỉ tính tick HĐ chính. HĐ phụ không có trong danh sách broker ⇒ bỏ + cảnh báo, vẫn ghi HĐ chính. Không truyền ⇒ y hệt trước (runner không đổi).
- `scripts/record_today.py`: `roll_eve_extras`, `feed_kwargs`, `computed_listing`; `main` truyền HĐ kế tiếp cho feed khi bật **`recorder.record_next_contract_on_roll_eve` (mặc định `false`)**.
- Kiểm định cuối ngày tách theo HĐ (`validate_day(primary_symbol=…)`, `validate_day.run` truyền HĐ giao dịch của ngày): khoảng trống, giá nhảy, KL luỹ kế, lệch hai nguồn, so tham chiếu chỉ trên HĐ chính; HĐ phụ chỉ đếm (`extras`) + dựng bar vào cùng `data/bars/<ngày>.parquet`. Dữ liệu nhiều HĐ mà không chỉ định HĐ chính ⇒ báo lỗi (trước đây kiểm lẫn HĐ).
- `scripts/dnse_feed_probe.py --extra-contract`: in số tick theo HĐ, báo ✅/❌ đã nhận tick của mọi mã.
- Test viết trước `tests/test_recorder_roll_eve.py` (18), gồm đầu-cuối: ghi 18/11 có 2612 ⇒ `validate_day.run` ⇒ `load_live_history` ngày roll đo được chênh lệch. Thử phá 16 cơ chế ⇒ 1 sống (`main` không truyền HĐ phụ cho feed) ⇒ thêm test `main` ⇒ hết.
- 1102 test.

**Việc của bạn**
- [ ] Có khoá DNSE, trong giờ giao dịch: `python scripts/dnse_feed_probe.py --krx <mã chính> <mã kế tiếp> --extra-contract <tên HĐ kế tiếp> --seconds 120` ⇒ thấy ✅ thì đặt `recorder.record_next_contract_on_roll_eve: true`. Chưa bật ⇒ ngày trước roll chạy downloader như cũ.

**Rủi ro / giả định còn lại**
- Nếu server chỉ nhận một mã (hoặc mã cuối thay mã trước), bật cờ sẽ làm recorder mất dữ liệu HĐ chính ngày trước roll ⇒ vì vậy cờ TẮT tới khi probe xác nhận. Runner không bị ảnh hưởng (kết nối riêng, không dùng HĐ phụ).
- HĐ kế tiếp thanh khoản mỏng ⇒ phút chung cuối có thể sớm hơn giờ đóng cửa; vẫn là cùng một phút cho hai HĐ.

## 2026-11-08 — Nối lịch sử nhiều ngày vào runner live/paper

**Đã xong**
- `core/continuous.py` `HistoryBuilder` (`observe` mọi bar, `close_day` ⇒ `DayClose` có gap/ngày trước roll): logic theo ngày DÙNG CHUNG; backtest đã chuyển sang dùng (hành vi không đổi, test cũ vẫn qua).
- `live/history.py` `load_live_history(dirs, hôm nay, N, lịch, trading_contract)`: đọc bar đã lưu, chỉ phiên trước hôm nay, dựng chuỗi như backtest. **Nghiêm ngặt**: đủ đúng N phiên giao dịch gần nhất + mọi roll trong khoảng đo được chênh lệch; thiếu ⇒ `HistoryUnavailable` nêu ngày/HĐ + lệnh downloader. Test: cùng dữ liệu ⇒ `ctx.history` live GIỐNG HỆT backtest.
- `live/runner.py`: `Runner(history_loader=…)`; `startup` gọi sau kiểm ngày giao dịch, TRƯỚC khi kết nối broker; lỗi bất kỳ ⇒ báo + thoát 2. Cấp `ctx.history` (cache theo HĐ trong ngày). Chiến lược không cần lịch sử ⇒ không gọi loader. Không có loader mà cần lịch sử ⇒ vẫn từ chối.
- `main()`: chiến lược có `history_days > 0` ⇒ đọc `live.history_bar_dirs` (null ⇒ thoát 2; thư mục trong Dropbox ⇒ thoát 2) và truyền loader.
- `config/settings.yaml`: `live.history_bar_dirs: [data/history/ohlc1m, data/bars]` (downloader trước — dữ liệu sở, đủ hơn recorder).
- Test viết trước `tests/test_live_history.py` (22). Thử phá 20 cơ chế ⇒ 6 sống: 4 tương đương (điều kiện thừa ⇒ đã bỏ khỏi code) + 2 lỗ thật (thông báo thiếu ngày phải nêu HĐ; thư mục có nhưng rỗng/sai loại) ⇒ thêm test ⇒ hết.
- 1084 test.

**Rủi ro / giả định còn lại**
- ~~Recorder chỉ ghi HĐ đang giao dịch~~ ⇒ đã thêm (mục bên trên), bật sau khi probe xác nhận.
- Downloader chưa được chạy trên dây (P1.6) ⇒ đường này cũng chưa được thử với dữ liệu thật.
- Lịch sử nạp một lần lúc khởi động, cố định trong ngày (bot intraday ⇒ đủ).

## 2026-11-08 — Chuỗi back-adjust cho chiến lược nhiều ngày (`core/continuous.py` + backtest)

**Quyết định của người dùng:** làm module + backtest trước, live/paper TỪ CHỐI chiến lược cần lịch sử tới khi nối riêng; dịch giá bằng CỘNG/TRỪ điểm.

**Đã xong**
- `core/continuous.py` (thuần, dùng chung): `measure_gap` = giá đóng HĐ mới − HĐ cũ ở phút chung CUỐI CÙNG của ngày trước roll; `ContinuousHistory(max_days)` lưu bar thô theo ngày + chênh lệch; `view(hđ hiện tại)` cộng dồn chênh lệch qua các roll, quy về giá HĐ hiện tại (bar mang `symbol` HĐ hiện tại, volume giữ nguyên). Thiếu chênh lệch ⇒ lịch sử DỪNG tại roll đó (không đoán).
- **Không look-ahead:** chênh lệch đo lúc HẾT ngày trước roll, chỉ dùng từ phiên sau; lịch sử ngày X chỉ chịu các roll tới X (có test: chạy dữ liệu cắt tại X cho đúng cùng lịch sử như chạy đủ).
- `StrategyContext.history` (mặc định `()`): chiến lược khai báo `history_days = N` ⇒ engine cấp N phiên gần nhất trước hôm nay. `data_quality`: `roll_gaps` (vd `2026-11-18: VN30F2611 → VN30F2612 +50.0 điểm`), `roll_gaps_missing` + cảnh báo nói cần tải HĐ nào ngày nào; `assumptions["history"]` ghi rõ cách điều chỉnh. Cần `trading_contract_only=True`.
- `live/runner.py`: chiến lược có `history_days > 0` ⇒ `startup` thoát mã 2 trước khi kết nối broker (backtest có lịch sử còn live chưa ⇒ không cho chạy lệch).
- `scripts/download_history.py`: ngày trước roll tải thêm HĐ kế tiếp (cần để đo chênh lệch).
- ORB hiện tại không dùng lịch sử ⇒ kết quả backtest cũ không đổi.
- Test viết trước `tests/test_continuous.py` (15) + `tests/test_backtest_history.py` (13). Thử phá 22 cơ chế ⇒ 2 sống (cắt-tại-roll vs bỏ-qua-roll; dữ liệu `--all-listed` ngày trước roll làm lẫn HĐ) ⇒ thêm 2 test ⇒ hết.
- 1062 test.

**Rủi ro / giả định còn lại**
- ~~Chênh lệch đo ở MỘT phút~~ ⇒ đã đổi sang trung vị `contract.roll_gap_median_minutes` phút (mục bên trên).
- Dữ liệu đã tải trước thay đổi này thiếu HĐ kế tiếp ngày trước roll ⇒ chạy lại downloader (mục đã có bị bỏ qua, chỉ tải phần thiếu).
- ~~Live/paper chưa cấp lịch sử~~ ⇒ đã nối (mục bên trên); recorder vẫn chỉ ghi HĐ đang giao dịch.

## 2026-11-08 — Backtest nối chuỗi qua roll (`backtest/engine.py`)

**Thiết kế**: bot intraday, phẳng mỗi đêm ⇒ chuỗi liên tục = mỗi ngày đưa vào pipeline ĐÚNG hợp đồng bot giao dịch (`trading_contract`, cùng hàm live dùng, theo `roll_days_before_expiry`). **Không back-adjust** giá: P&L tính trên giá thật của từng hợp đồng, khoảng chênh giữa hai hợp đồng không bao giờ lọt vào lệnh vì không có vị thế qua roll.

**Đã xong**
- `load_bars_parquet`: đọc thư mục ĐỆ QUY (`data/history/ohlc1m/<hợp đồng>/<ngày>.parquet`) và nhiều đường dẫn một lúc; bar trùng (symbol, start) giữa các nguồn ⇒ giữ bản volume tin được (hoà ⇒ đường dẫn đưa trước); `stats` đếm file/trùng/trùng-khác-giá; file không phải bar (vd `trades/`) ⇒ lỗi nêu tên file; thư mục rỗng ⇒ lỗi; file `.tmp` đang ghi dở bị bỏ qua.
- Engine thêm vào `data_quality`: `rolls` (vd `2026-11-19: VN30F2611 → VN30F2612`), `other_contract_bars` (bar hợp đồng khác bị bỏ), `days_missing_trading_contract` (có dữ liệu nhưng thiếu đúng hợp đồng giao dịch ⇒ bỏ cả ngày + cảnh báo nêu hợp đồng cần tải), `missing_trading_days` (ngày giao dịch theo lịch không có dữ liệu nào — cuối tuần/ngày nghỉ không tính).
- CLI `backtest.engine` và `backtest.robustness`: `--bars` nhận nhiều đường dẫn; báo cáo cảnh báo bar trùng giữa các nguồn.
- Test viết trước `tests/test_backtest_roll.py` (16). Thử phá 14 cơ chế ⇒ 3 sống (hoà giữa hai nguồn tin được, đếm bar chứ không đếm tick ở chế độ tick, chế độ mọi hợp đồng nhiều ngày) ⇒ thêm 3 test ⇒ hết.
- 1035 test.

**Dùng**: `python -m backtest.engine --bars data/history/ohlc1m --strategy strategy.baseline_orb:OpeningRangeBreakout --split YYYY-MM-DD --n-trials N` (thêm `data/imported` sau nếu muốn lấp chỗ trống — bản có volume thật luôn thắng).

**Rủi ro / giả định còn lại**
- Ngày đáo hạn (`roll_days_before_expiry = 1`): bot đã ở hợp đồng tháng sau, và risk vẫn chặn mở vị thế trong ngày đáo hạn (`trade_on_expiry_day = false`) — đúng như live, nhưng nghĩa là ngày đó không có lệnh.
- Chế độ `trading_contract_only=False` với bar nhiều hợp đồng cùng phút vẫn không chạy được trên tick giả (giới hạn cũ: tick giả của hai hợp đồng không xen kẽ theo thời gian). Không dùng cho bot hiện tại.
- ~~Chuỗi back-adjust cho chiến lược nhiều ngày~~ ⇒ đã làm (mục bên trên), live/paper chưa cấp.

## 2026-11-08 — P1.6 bước 2: `scripts/download_history.py` (tải lịch sử DNSE) — code xong, CHƯA chạy trên dây

**Cơ sở**: đặc tả OpenAPI chính thức DNSE (`dnseopenapi-en.yaml`) chốt được phần lớn ❓ của bước 1 (from/to epoch giây, OHLC dạng cột + `nextTime`, khuôn trades). Phần còn ❓ trên dây được downloader **tự kiểm** thay vì đoán (broker_notes §1.3, bảng mới).

**Đã xong**
- `HistoryClient`: ký HMAC path không kèm query (như SDK), 401 ⇒ thử kèm query một lần rồi nhớ; 429 ⇒ chờ `Retry-After` rồi thử lại (tối đa N lần); giãn cách request; lỗi khác ⇒ `HistoryError` kèm mã `OA-…`; secret không lọt vào lỗi/repr.
- OHLC 1 phút mỗi ngày 08:30–15:00 VN, phân trang `nextTime` (không tăng ⇒ lỗi, vượt cửa sổ ⇒ dừng), lọc trùng/sắp xếp, bỏ giá ngoài khoảng hợp lý ⇒ `ohlc1m/<VN30FYYMM>/<ngày>.parquet` đúng schema `load_bars_parquet` (`volume_reliable=True`).
- Khớp lệnh theo cửa sổ 30 phút, cửa sổ đầy `limit` ⇒ chia đôi; lọc trùng theo `totalVolumeTraded`; kiểm múi giờ `time` (UTC rồi VN, phải nằm trong cửa sổ) ⇒ `trades/<VN30FYYMM>/<ngày>.parquet` schema tick recorder (`source=dnse_history`); `volume_gap` ghi vào manifest để biết thiếu lệnh.
- Kế hoạch theo lịch giao dịch + hợp đồng đang giao dịch (sau roll), `--all-listed` thêm F2M/F1Q/F2Q. Ghi nguyên tử, chạy lại không tải trùng (file có sẵn hoặc manifest ghi rỗng), `--force`, `--retry-empty`; lỗi một ngày không dừng các ngày khác; thư mục đích chặn nếu nằm trong Dropbox.
- Test viết trước `tests/test_download_history.py` (21). Thử phá 16 cơ chế ⇒ 4 sống, trong đó 2 tương đương (thứ tự thử múi giờ — cửa sổ 30 phút không thể khớp cả UTC lẫn VN; giữ bản đầu/cuối khi trùng — hai bản giống nhau) ⇒ thêm 2 test cho 2 lỗ thật (`nextTime == from`, `nextTime` vượt cửa sổ) ⇒ hết.
- 1019 test.

**Rủi ro / giả định còn lại**
- CHƯA gọi trên dây lần nào (môi trường này không có khoá và không tới được `openapi.dnse.com.vn`). Theo CLAUDE.md mục 8, phải chạy thử trước khi dựa vào dữ liệu: `dnse_history_probe.py`, rồi downloader 1–2 ngày, đối chiếu với tick recorder (`validate_day.py`).
- `t` của OHLC được coi là giờ MỞ nến (ví dụ đặc tả) — nếu là giờ đóng, mọi bar lệch 1 phút (lookahead nhẹ trong backtest) ⇒ phải kiểm.
- Độ sâu lịch sử của hợp đồng đã đáo hạn chưa biết: ngày rỗng ghi manifest.
- ~~`backtest.engine --bars` không đọc đệ quy~~ ⇒ đã xử lý ở mục "Backtest nối chuỗi qua roll" bên trên.

**Việc của bạn**
- [ ] Có khoá DNSE: `python scripts/dnse_history_probe.py` rồi `python scripts/download_history.py --start <hôm qua> --end <hôm qua>`; gửi `_manifest.json` + log (không chứa khoá).

## 2026-11-08 — Stop điều kiện phía TCBS (SOU/SOL) — sau cờ `brokers.tcbs.broker_side_stops` (mặc định TẮT)

**Đã xong** (tài liệu 6.5/6.7/6.9/6.11/7.3)
- `OrderType.STOP` khi bật cờ ⇒ `POST /khronos/v1/order/condition/place`: bán ⇒ SOU (giá ≤ soPrice), mua ⇒ SOL (≥), giá lệnh sinh ra = sàn/trần; `broker_order_id = cond:<pk>`. Không bật cờ ⇒ stop do bot giữ như cũ.
- Đồng bộ sổ lệnh điều kiện (0 chờ / 1 kích hoạt / 2 huỷ / 3 từ chối) + stream `DE_CONDITIONAL_ORDER` (đã thêm vào subscribe). Sổ REST không có refId lẫn số lệnh kích hoạt ⇒ liên kết lệnh thường sinh ra qua `details` của stream, hoặc lệnh MỚI cùng mã/chiều/KL; lệnh như vậy được GIỮ lại tối đa `uncertain_resolve_s` chứ không nhận ngay là lệnh tay. Kích hoạt mà chưa liên kết ⇒ stop vẫn PENDING (risk không thấy "mất stop" ⇒ không đóng hai lần).
- Huỷ: còn chờ ⇒ `condition/cancel` (pk), chỉ CANCELLED khi sổ báo đã huỷ; đã kích hoạt ⇒ huỷ lệnh thường sinh ra. Sửa giá kích hoạt ⇒ `v2/order/condition/change`, theo pk MỚI; không sửa KL. Lệnh "không rõ" ⇒ đối soát pk mới cùng nội dung trong sổ điều kiện. Lệnh điều kiện còn chờ mà bot không biết (vd bot chết) ⇒ báo là STOP đang sống (tag external) để bot xử lý.
- Test viết trước `tests/test_tcbs_condition_stop.py` (24). Test bắt được 1 lỗi thật: lệnh do stop sinh ra bị giữ lại ở lần đọc trước lại bị loại khỏi ứng viên liên kết ⇒ không bao giờ nối được. Thử phá 20 cơ chế ⇒ ban đầu 6 sống ⇒ thêm 6 test ⇒ 20/20.
- 998 test.

**❓ phải kiểm trước khi bật** (broker_notes §2b): thời hạn hiệu lực mặc định của lệnh điều kiện — nếu sống qua ngày, stop bán kích hoạt khi đang phẳng sẽ MỞ vị thế Short; mã hợp đồng KRX hay mã cũ cho lệnh điều kiện; refId lệnh điều kiện có chống trùng không.

## 2026-11-08 — Nối TCBS vào runner (chọn làm broker chính hoặc dự phòng)

**Quyết định của người dùng:** `brokers.primary` / `brokers.backup` chọn được trong {dnse, ssi, tcbs}; giữ kiến trúc một-chính-một-dự-phòng; mặc định vẫn DNSE/SSI.

**Đã xong**
- `live/wiring.py` `build_live`: dựng đúng broker theo vai (khác nhau, tên không hỗ trợ ⇒ thoát 2). TCBS chỉ dựng khi `brokers.tcbs_enabled` + `api_verified` + đủ `TCBS_*`. Feed tổng hợp LUÔN DNSE + SSI (CLAUDE.md mục 3): DNSE không làm broker ⇒ chỉ cần khoá HMAC cho feed + `/instruments`; SSI không làm broker ⇒ chỉ cần API key/secret, token feed nằm trong `auth` (runner chờ `/otp ssi`). Stream lệnh cho broker SSI/TCBS chạy nền.
- `main()` truyền `auth` vào Runner; startup chờ OTP của mọi broker + token feed (`/otp dnse|ssi|tcbs`).
- Test viết trước (10 test mới trong `tests/test_live_wiring.py`): dnse+tcbs, tcbs+ssi, trùng/không hỗ trợ, TCBS chưa bật/chưa kiểm, thiếu env, feed vẫn cần khoá SSI, chờ ba OTP, `main` truyền đúng tham số. Thử phá 8 chốt ⇒ 1 sống (`main` không truyền `auth`) ⇒ thêm test ⇒ 8/8.
- 974 test.

**Lưu ý**: risk/quy trình khẩn cấp không giả định tên broker (đã kiểm) ⇒ đối ứng khẩn cấp chạy trên broker dự phòng bất kể là ssi hay tcbs. TCBS vẫn tắt mặc định.

## 2026-11-08 — Stream DE_ORDER cho TCBS (`TcbsOrderStream`)

**Đã xong** (theo tài liệu 7.3 chính thức)
- Kết nối `wss://openapi.tcbs.com.vn/ws/nesoi` với ping RFC 6455 TẮT (`tcbs_ws_connector`); `authenticate|base64({"jwt":…})` (JSON gọn đúng như ví dụ tài liệu) → chờ `authenticate|{"success":true}` rồi mới `subscribe` DE_ORDER + DE_OPEN_POSITION (chuỗi base64 khớp nguyên văn tài liệu); heartbeat TEXT `ping|1` mỗi 2s.
- `TcbsBroker.on_stream_frame`: DE_ORDER áp ngay khối lượng khớp cộng dồn (trùng không đếm đôi, bản tin cũ đến muộn không kéo lùi trạng thái); lệnh lạ (DE_ORDER không có refId) ⇒ `resync_requested` ⇒ `ping()` đọc lại REST ngay; DE_OPEN_POSITION ⇒ `stream_net`. Frame hỏng bị bỏ, không ném lỗi.
- Mỗi lần (re)connect ⇒ đọc lại REST (stream không số thứ tự, không phát lại). Xác thực bị từ chối ⇒ huỷ token (cần iOTP mới). Backoff min(2^n, 30)s; phiên đã xác thực rồi mới rớt không tính là thất bại; 10 lần thất bại liên tiếp ⇒ cảnh báo đúng một lần.
- Test viết trước `tests/test_tcbs_stream.py` (15); test bắt được 1 lỗi khi viết (phiên đã chạy tốt rồi rớt bị tính thất bại ⇒ backoff tăng mãi). Thử phá 15 cơ chế ⇒ 1 sống (lệnh lạ bị che bởi resync lúc connect) ⇒ thêm test ⇒ 15/15.
- 964 test.

**Lưu ý**: TCBS vẫn TẮT và chưa nối vào runner; máy chạy bot phải cho phép host `openapi.tcbs.com.vn` (môi trường cloud này chỉ mở `developers.tcbs.com.vn` để đọc tài liệu).

## 2026-11-08 — Adapter TCBS (`brokers/tcbs.py`) — broker thứ 3, TẮT mặc định

**Nguồn:** tài liệu chính thức `developers.tcbs.com.vn` v1.0.0 + đặc tả `openapi-v1.0.0.json` (cần mở host này: đã tạo môi trường cloud riêng "Future-trading" chỉ thêm `developers.tcbs.com.vn`, bạn đã duyệt). Gói PyPI `tcbs` không có provenance ⇒ không dùng. Ghi vào `docs/broker_notes.md` §2b (endpoint, field, mã trạng thái, mã lỗi, bảng ❓).

**Đã xong**
- `TcbsHttp`: Bearer, không retry; lỗi = HTTP ≥ 400 hoặc `rc < 1`; mã lỗi nghiệp vụ trong bảng của TCBS (kể cả kèm HTTP 500, vd -9999) ⇒ chắc chắn chưa tiếp nhận; 5xx/timeout không mã ⇒ "không rõ".
- `TcbsTokenManager`: API Key + **iOTP người dùng đọc trong app TCInvest** (`/otp tcbs <mã>`); token hết hạn = min(8 giờ theo tài liệu, `exp` trong JWT); không refresh. Cảnh báo API Key còn < 7 ngày.
- `TcbsBroker`: `refId` suy từ client id (TCBS KHÔNG chống trùng refId ⇒ không bao giờ gửi lại); lệnh "không rõ" tra sổ lệnh đúng theo `refId` (cách tài liệu chỉ), quá 15s ⇒ REJECTED. Lệnh thị trường = LO giá trần/sàn (API không mô tả MTL ❓). Sửa: giá và KL hai request (TCBS cấm sửa đồng thời), `nvol` là tổng, refId mới mỗi lần. Huỷ: -6004/-8004 (đã huỷ/đã khớp) an toàn, chỉ báo CANCELLED khi sổ lệnh xác nhận. Vị thế từ `data.detailData` (net/side lệch ⇒ lỗi). Khớp cộng dồn (`matchVolume`/`matchPriceBQ`), lệnh ngoài bot được theo dõi, stop do bot giữ.
- Chốt trước MỌI lệnh thay đổi: TRADING_MODE=live + `--live` + `brokers.tcbs_enabled` + `brokers.tcbs.api_verified` + token.
- `scripts/tcbs_trading_probe.py`: `--payload-only` hoặc iOTP → CHỈ ĐỌC (hạn API Key, tiểu khoản, trần/sàn + định dạng mã, vị thế, sổ lệnh trang 0/1/2); không đặt lệnh (không có môi trường thử).
- Test viết trước: `tests/test_broker_tcbs.py` (70), `tests/test_tcbs_probe.py` (3). Thử phá 24 cơ chế ⇒ 1 sống (mã orderStatus 7 bị chuỗi trạng thái che) ⇒ thêm ca ⇒ 24/24.
- 949 test.

**Chưa làm / ❓**: chưa nối vào runner (CLAUDE.md: chỉ bật sau khi DNSE + SSI ổn định); stream `DE_ORDER` chưa dùng (REST đủ, tài liệu nói stream không phát lại); lệnh điều kiện SOU/SOL (stop phía broker) chưa dùng; các ❓ ở broker_notes §2b (MTL, pageNo 0/1, mã cũ trong ví dụ, rate limit).

## 2026-11-08 — Feed tổng hợp DNSE + SSI cho chế độ paper

**Đã xong**
- `live/wiring.py` `build_paper_feed`: `paper.composite_feed: true` ⇒ `CompositeFeed(DNSE, SSI)` giống live (lệch giá / một feed im ⇒ ngừng mở vị thế, cảnh báo Telegram qua `queue_alert`); false (mặc định) ⇒ chỉ feed DNSE như cũ. Thiếu SSI_API_KEY/SECRET ⇒ thoát 2; bật mà không có Telegram ⇒ thoát 2 (không nhập được OTP).
- Runner nhận `auth`: đối tượng cần OTP không phải broker (token SSI cho feed). Khởi động: connect → chờ `/otp` cho cả broker lẫn auth → mới đối soát/giao dịch. `/otp ssi <mã>` tới token manager; trùng tên với broker (live) ⇒ chỉ broker nhận, không gửi mã hai lần. "Đang chờ OTP" giờ = đã xin mã VÀ chưa có token (bền hơn khi broker báo awaiting nhầm).
- `SsiTokenManager`: `name = "ssi"`, `trading_ready`, `connect()` (xin OTP đúng một lần khi chưa có token).
- Test viết trước `tests/test_paper_composite.py` (13 test); thử phá 9 cơ chế ⇒ 9/9 bị bắt.
- 876 test.

**Lưu ý**: paper với feed tổng hợp phải nhập OTP SSI mỗi lần khởi động (token chỉ ở bộ nhớ); SSI token chỉ-dữ-liệu có cần OTP không vẫn ❓ (broker_notes §2.4).

## 2026-11-08 — Hoàn tất phần checklist go-live làm được không cần khoá

**Đã xong**
- §3b: runner từ chối khởi động khi `paths.data_dir` / `state_dir` / `log_dir` nằm trong Dropbox/OneDrive (trước đó chỉ recorder kiểm).
- §4: đối chiếu mã hợp đồng với broker lúc khởi động live — `brokers/dnse.py` `fetch_vn30_futures` (`GET /instruments?symbol=…&marketId=DVX&securityGroupId=FU`, theo đặc tả OpenAPI chính thức `docs/dnseopenapi-en.yaml` của repo SDK) + `verify_contracts`: `symbolType` DNSE báo (VN30F1M/F2M/F1Q/F2Q) phải trùng mã bot tự tính, thiếu F1M ⇒ lỗi; `live/wiring.py` dùng danh sách này cho feed và chạy `preflight` (hợp đồng đang giao dịch sau roll phải có trong danh sách). Runner chạy preflight sau khi có token, TRƯỚC khi đối soát/giao dịch; lỗi ⇒ thoát 2. Live bỏ qua `--krx`/`--assume-computed-contract`.
- #14 (backtest bớt lạc quan): tick giả có bid/ask cách giá ≥ 1 bước mỗi phía (spread lẻ trước đây cho bán ở đúng giá); cực trị giữ lâu hơn độ trễ paper + 1s (trước: độ trễ ≥ 1s ⇒ stop khớp ở cực trị KIA); lệnh còn mở cuối dữ liệu vào số liệu (giá cuối, trừ ước phí đóng) kèm cảnh báo. Ba test cũ đổi kỳ vọng đúng 1 bước giá (Long thoát chịu thêm nửa spread). Chưa có backtest nào trên dữ liệu thật ⇒ không có kết quả nào bị ảnh hưởng.
- `tests/test_execution.py`: 20 test trực tiếp cho `ExecutionManager` với broker giả điều khiển được (khớp một phần, huỷ chưa xác nhận, lỗi mạng, broker chết, đảo chiều ngoài ý muốn, lệnh đóng kẹt, KILL/FLATTEN/khẩn cấp). Thử phá 14 cơ chế ⇒ 2 sống vì risk chặn hộ ⇒ siết test để kiểm chính ExecutionManager ⇒ 14/14.
- Thử phá thêm: đối chiếu hợp đồng + chặn Dropbox 7/7 (sau khi thêm test ngày đáo hạn), #14 6/6.
- `docs/golive_checklist.md`: thêm mục 0 "Trạng thái mới nhất", cập nhật §2/§3/§6.
- 865 test.

**Còn lại là việc của bạn** (không tự làm được): lịch nghỉ 2026–2027 theo thông báo của sở; `fees.*`, `risk.*`, `live.allowed_machine`, `backtest.initial_capital_vnd`; khoá API + ba script thăm dò; dữ liệu lịch sử; paper ≥ vài tuần.
- Tuỳ chọn chưa làm: `brokers/tcbs.py` (CLAUDE.md: chỉ bật sau khi DNSE + SSI ổn định), feed tổng hợp cho paper.

## 2026-11-08 — Logger JSON có cấu trúc (`monitoring/logger.py`)

**Đã xong**
- `JsonFormatter`: một dòng JSON mỗi bản ghi — `ts` (giờ VN, ms), `level`, `logger`, `msg`, mọi field `extra=`; datetime/Enum/dataclass/Decimal/set đều ghi được, kiểu lạ ⇒ repr; lỗi ⇒ `exc_type`, `exc_msg`, `exc` (traceback).
- Bảo mật (CLAUDE.md mục 7): khoá nhạy cảm ở mọi độ sâu (apiSecret, otp, passcode, *token, *secret, password, Authorization, X-Signature…) ⇒ `***`; giá trị bí mật từ `.env` (*_KEY/*_SECRET/*_TOKEN/*_PASSWORD, ≥ 6 ký tự) ⇒ `<secret>` trong message, field VÀ traceback; mẫu URL bot Telegram / `Bearer …` / `"tradingToken": …` bị xoá kể cả khi chưa đăng ký. Console cũng được lọc.
- `DailyJsonlHandler`: `logs/<prefix>_YYYY-MM-DD.jsonl` theo ngày giờ VN (đổi file lúc 00:00), append khi khởi động lại, flush từng dòng, lỗi ghi không làm chết bot, từ chối thư mục trong Dropbox. `setup_logging` gọi lại an toàn (không nhân đôi handler). `read_events(path, event=…)` bỏ dòng hỏng.
- Nối vào: `live/runner.py` (thay basicConfig; sự kiện `signal`, `risk_action`, `notify`), `core/execution.py` (`order` mỗi lần đổi trạng thái, `fill` kèm `net_after`, `exec_rejected` kèm mã risk, các `exec_*` khác), `scripts/record_today.py` (`record_*.jsonl` thay file .log). `log_event` không làm gì khi mức log tắt ⇒ backtest không chậm. Settings `paths.log_dir: logs`.
- Test viết trước `tests/test_logger.py`; test bắt được 2 lỗi thật khi nối: `Side(str, Enum)` bị ghi `"Side.BUY"` (phải xét Enum trước str), và test gọi `runner.main()` ghi log vào `logs/` của repo (chặn trong conftest). Thử phá 17 cơ chế ⇒ 16 bị bắt, 1 là điều kiện thừa ⇒ đã bỏ.
- Golive checklist §2: logger JSON ✔. `docs/runner.md` thêm mục Log + cách dựng timeline.
- 825 test.

**Giả định**
- Log chứa số tài khoản và mã lệnh (không phải bí mật) — vẫn KHÔNG nên chia sẻ công khai.
- Bí mật ngắn < 6 ký tự không được đăng ký (để không xoá nhầm chữ số trong log); OTP vẫn bị che qua tên field (`otp`/`passcode`) và bot không bao giờ log mã.

## 2026-11-08 — Nối LIVE vào runner (`live/wiring.py`) — vẫn KHOÁ tới khi bạn mở từng chốt

**Đã xong**
- `live/wiring.py` `build_live`: DNSE chính (`DnseBroker`) + SSI dự phòng (`SsiBroker`, cho `EmergencyHandler`) + `CompositeFeed` DNSE/SSI (golive #13 — lệch giá / im lặng ⇒ ngừng mở vị thế) + `SsiOrderStream` (tác vụ nền). Feed SSI và broker SSI dùng chung một `SsiTokenManager`. Không gọi mạng; thiếu bất kỳ thứ gì (`api_verified`, giá trị null, biến .env, file khoá SSI, broker không phải dnse/ssi) ⇒ ném lỗi ⇒ runner thoát 2 trước khi kết nối.
- `live/runner.py`:
  - `main()` nhánh live: TRADING_MODE=live + `--live` ⇒ `build_live`; live bắt buộc Telegram. Paper giữ nguyên (PaperBroker + feed DNSE).
  - `startup()`: kết nối mọi broker → **chờ `/otp`** cho broker có `trading_ready=False` (tối đa `live.otp_wait_seconds` = 600s; quá ⇒ thoát 2; `/kill` ⇒ thoát 0) → rồi mới đối soát vị thế/lệnh chờ trên cả hai broker.
  - Tác vụ nền (`background`): chạy sau khởi động, dừng TRƯỚC khi đóng broker; tác vụ chết ⇒ cảnh báo đúng một lần (khớp lệnh vẫn đọc qua REST).
  - `queue_alert`: cảnh báo của feed tổng hợp (callback đồng bộ) được gửi Telegram ở vòng kế tiếp.
- `DnseBroker.trading_ready`, `SsiBroker.trading_ready`; settings `live.otp_wait_seconds: 600`.
- Test viết trước `tests/test_live_wiring.py` (24 test): dựng đủ thành phần, từng chốt từ chối (api_verified mỗi bên, giá trị null, biến .env, file khoá, tên broker, live_flag), `main` từ chối, chờ OTP → đối soát sau, hết giờ, /kill, tác vụ nền. Thử phá 12 chốt ⇒ 11 bị bắt, 1 sống (dừng tác vụ nền) ⇒ thêm test thứ tự dừng ⇒ 12/12.
- 805 test.

**Vẫn chưa chạy live — các chốt còn đóng**
- `brokers.dnse.api_verified` / `brokers.ssi.api_verified` = false; null: `fees.*`, `risk.*`, `brokers.dnse.loan_package_id`, `brokers.dnse.trading_token_ttl_seconds`, `brokers.ssi.order_symbol_format`, `brokers.ssi.market_order_type`, `live.allowed_machine`.
- Chưa có kiểm thử đầu-cuối với broker thật (không có khoá). Paper trade ≥ vài tuần, so với backtest cùng kỳ trước khi cân nhắc live (golive checklist §6).

**Rủi ro còn lại**
- Token SSI/DNSE hết hạn giữa phiên ⇒ adapter tự xin OTP và nhắn Telegram; trong lúc chờ, broker đó bị coi là mất kết nối (DNSE: có vị thế quá `broker_timeout_seconds` ⇒ đối ứng khẩn cấp trên SSI).
- Paper chưa dùng feed tổng hợp (cần OTP SSI kể cả khi paper — giữ paper đơn giản).
- Khởi động lại giữa phiên ⇒ nhập lại hai OTP; stop do bot giữ bị mất cho tới khi risk đòi stop mới / đóng vị thế.

**Người dùng cần làm**: như các mục P4.1/P4.2 (chạy hai script thăm dò, gửi kết quả), điền settings còn null; chỉ đổi `api_verified` khi mình đã chốt các ❓ cùng bạn.

## 2026-11-08 — P4.2 Adapter SSI (`brokers/ssi.py`) — broker dự phòng, live KHOÁ tới khi kiểm API

**Đã xong**
- Đọc mã nguồn SDK `ssi-sdk` 3.3.2 (trading, token_manager, portfolio, rest_client, crypto, stream TRADING) ⇒ `docs/broker_notes.md` §2.6: endpoint, field, mã trạng thái lệnh (PD/QU/PF/FF/CL/RJ…), bảng ❓ và cách xử lý. Phát hiện: SSI có lệnh điều kiện FCO (stop, trailing, OCO) — hỗ trợ phái sinh ❓; SDK không có môi trường UAT; SDK không có phát lại sự kiện theo `notifyId`.
- `brokers/ssi.py`:
  - `SsiHttp`: Bearer + ký RSA-SHA256 (thuần thư viện chuẩn, như SDK) trên đúng chuỗi body gửi đi; không retry; nhận ra lỗi nằm trong HTTP 200 (`{code, msg}`).
  - `SsiTokenManager` (dùng CHUNG cho broker và feed SSI): OTP nhập tay `/otp ssi <mã>`; refresh trước hạn 30s, một luồng (khoá); refresh token bị bỏ khỏi bộ nhớ TRƯỚC khi gửi ⇒ lỗi mạng giữa chừng không bao giờ dẫn tới gửi lại (SSI thu hồi cả phiên); 401101–401108 ⇒ xin OTP. Token chỉ ở bộ nhớ, không ghi đĩa.
  - `SsiBroker`: `clientRequestId` = client_order_id; lệnh "không rõ" (timeout/5xx/409) tìm CHÍNH XÁC theo clientRequestId trong sổ lệnh, không gửi lại; bị coi là chưa tới sàn mà sau đó vẫn hiện ⇒ theo dõi như lệnh ngoài (net position đúng). Sửa = một request cho giá, một cho khối lượng. Huỷ chỉ báo CANCELLED khi sổ lệnh báo CL. Vị thế từ `derOpenPositions` (net ≠ long − short ⇒ lỗi, không đoán). Đọc sổ lệnh theo trang tới khi hết. Stop do bot giữ như DNSE. Lệnh đặt tay được theo dõi.
  - Chốt trước MỌI lệnh thay đổi: TRADING_MODE=live + `--live` + `api_verified` + khoá ký + token; dry-run chỉ log. Hai ❓ `order_symbol_format` (KRX hay VN30FYYMM) và `market_order_type` (MTL hay MP) còn null ⇒ live từ chối chạy.
  - `SsiOrderStream`: kênh TRADING `order.<tk>` + `portfolio.<tk>`; `orderEvent` (cộng dồn) áp ngay, trùng `notifyId` bị bỏ, sự kiện cũ đến muộn không kéo lệnh đã kết thúc về "còn sống"; `orderMatchEvent` ⇒ đọc lại sổ lệnh ngay; mỗi lần (re)connect ⇒ đọc lại sổ lệnh REST (bù sự kiện lỡ — thay cho "lưu notify_id để phát lại" vì SDK không có cơ chế đó).
- Runner: `/otp [dnse|ssi] <mã>` — không ghi tên ⇒ gửi cho broker duy nhất đang chờ OTP; hai broker cùng chờ ⇒ hỏi lại. DNSE thêm `awaiting_otp`.
- `scripts/ssi_trading_probe.py`: `--payload-only` (không mạng) hoặc OTP → CHỈ ĐỌC masterdata/sổ lệnh/vị thế; ghi response thô đã xoá apiSecret/otp/token + `summary.json` (mã hợp đồng SSI trả về, chuỗi trạng thái, có bọc `data` không). Không đặt lệnh (không có UAT).
- `config/settings.yaml` thêm `brokers.ssi.*`; `.env.example` ghi chú `SSI_PRIVATE_KEY_PATH`, `/otp ssi`.
- Test viết trước: `tests/test_broker_ssi.py` (khoá RSA sinh trong test, server giả kiểm chữ ký bằng khoá công khai, mô phỏng refresh-một-lần và thu hồi phiên), `tests/test_ssi_probe.py`, runner/parser. Thử phá 32 cơ chế an toàn ⇒ ban đầu 9 sống sót ⇒ thêm test (refresh song song khi cùng bị 401, OTP sai định dạng, cửa sổ đối soát, huỷ chưa xác nhận, dry-run huỷ, 401 ⇒ lệnh sau dùng token mới, lọc tài khoản trên stream, frame trùng, sự kiện cũ đến muộn) ⇒ 32/32 bị bắt.
- 781 test.

**Rủi ro / giả định còn lại**
- Chưa gọi thử được API SSI (không có khoá, không có UAT): mã hợp đồng khi đặt lệnh, MTL/MP, response có bọc `data`, ngữ nghĩa `quantity` khi sửa, `bidAvgPrice/askAvgPrice` ứng với Long/Short — đều ❓ (broker_notes §2.6).
- Khởi động lại runner ⇒ phải OTP lại SSI (token không ghi đĩa — chủ ý, để không bao giờ gửi lại refresh token cũ).
- Một phiên mỗi apiKey: chạy thêm công cụ khác dùng cùng apiKey (vd script probe trong lúc bot chạy) sẽ làm token của bot mất hiệu lực.
- Runner chưa nối: SSI làm broker dự phòng cho `EmergencyHandler`, `SsiFeed` + `SsiOrderStream` dùng chung token, composite feed (#13).

**Người dùng cần làm**
- [ ] Đăng ký FastConnect V3, tải private key, điền `.env` (SSI_CLIENT_ID/API_KEY/API_SECRET/PRIVATE_KEY_PATH/ACCOUNT).
- [ ] Chạy `python scripts/ssi_trading_probe.py`, gửi lại `data/probe/ssi_trading_*` ⇒ chốt `order_symbol_format`, `market_order_type`. Hỏi SSI lệnh thị trường cho phái sinh qua API là MTL hay MP, và FCO stop có dùng cho phái sinh không.

**Bước tiếp theo:** nối live vào runner (DNSE chính + SSI dự phòng + composite feed, #13) sau khi có kết quả probe của cả hai bên.

## 2026-11-08 — P4.1 Adapter DNSE (`brokers/dnse.py`) — live KHOÁ tới khi kiểm API

**Quyết định của người dùng:** OTP email nhập tay qua Telegram `/otp <mã>` (không dùng Gmail API — tránh thư viện Google lớn + cho bot quyền đọc hộp thư); lớp HTTP tự viết mỏng trên `requests` (không dùng SDK `dnse`); viết đủ adapter nhưng chặn lệnh thật ở production tới khi các mục ❓ được kiểm. PROMPTS ghi "đăng nhập JWT" là bản trước KRX ⇒ làm theo V2: ký HMAC mọi request + trading token.

**Đã xong**
- Đọc mã nguồn SDK `dnse` 0.5.0 (orders, registration, accounts, deals, stream lệnh) ⇒ `docs/broker_notes.md` §1.5 (endpoint, field, bảng ❓ và cách adapter xử lý từng mục); sửa §1.1 (header `date`, ký path không kèm query theo mã SDK).
- `brokers/dnse.py`:
  - `DnseHttp`: ký HMAC như SDK, MỘT request = MỘT lần gửi (không retry 429/5xx/timeout), `trading-token` chỉ gửi kèm lệnh thay đổi, sửa lỗi `metadata` chưa escape của server, `repr` không lộ khoá.
  - `DnseBroker`: đặt LO/MTL/ATO/ATC, sửa (huỷ-đặt ⇒ orderId mới, cùng client id, gửi phần CÒN LẠI), huỷ (chỉ báo CANCELLED khi sàn xác nhận), vị thế (gộp deal, thiếu trang / chiều lạ / deal mâu thuẫn ⇒ lỗi, không đoán), lệnh chờ.
  - Không bao giờ gửi lại lệnh: timeout/lỗi mạng/408/5xx ⇒ "không rõ", đối soát sổ lệnh (chỉ lệnh MỚI xuất hiện sau lúc gửi, khớp mã/chiều/loại/KL/giá); quá `uncertain_resolve_seconds` ⇒ REJECTED. Gọi lại cùng client id chỉ trả lệnh cũ.
  - Chốt trước MỌI lệnh thay đổi: `TRADING_MODE=live` + `--live` + `api_verified` (production) + trading token còn hạn. `dry_run` chỉ log payload.
  - Khớp lệnh: đọc sổ lệnh mỗi `poll_seconds` trong `ping()`, phát Fill (trước) rồi cập nhật lệnh; trạng thái suy từ khối lượng trước, chuỗi `orderStatus` sau (chưa biết giá trị thật). Lệnh đặt tay trên app được theo dõi (`EXT<id>`) để net position đúng; lệnh có sẵn lúc khởi động không phát lại phần đã khớp.
  - Stop do bot giữ (API không có lệnh stop): chạm giá ⇒ gửi MTL đúng một lần, cùng client id.
  - Token: xin OTP lúc `connect()` / khi 401 `INVALID_TRADING_TOKEN` / trước khi hết hạn; không token ⇒ `ping()` = False (risk chặn mở vị thế; có vị thế quá `broker_timeout_seconds` ⇒ quy trình khẩn cấp).
- Runner: lệnh Telegram `/otp <mã>` (không bao giờ nhắc lại mã), chuyển tick cho MỌI broker có `on_tick` (kể cả async). `telegram.parse_commands` giữ tham số chỉ cho `/otp`. Live vẫn bị từ chối (chưa nối, chờ kiểm API + P4.2).
- `scripts/dnse_trading_probe.py`: `--payload-only` (không mạng), mặc định chỉ đọc (tài khoản, gói vay, sổ lệnh, lịch sử, vị thế, secdef), `--uat --order-test [--with-modify] --live` đặt-sửa-huỷ thử một lệnh LO giá sàn trên UAT qua chính adapter; ghi response thô đã xoá passcode/token + `summary.json` (chuỗi `orderStatus` thấy được).
- `config/settings.yaml` thêm `brokers.dnse.*` (`loan_package_id`, `trading_token_ttl_seconds` = null; `api_verified: false`); `.env.example` thêm `DNSE_ACCOUNT_NO`, bỏ `DNSE_OTP_EMAIL`.
- Test viết trước: `tests/test_broker_dnse.py` (89 test), `tests/test_trading_probe.py` (6), runner/parser (4). Thử phá 23 cơ chế an toàn của adapter ⇒ ban đầu 4 cơ chế sống sót ⇒ thêm test (lệnh có sẵn đã khớp một phần lúc khởi động, lệnh giống hệt đã khớp xong không được nhận nhầm, deal mâu thuẫn, trạng thái sau sửa lệnh) ⇒ 23/23 bị bắt.
- 680 test.

**Rủi ro / giả định còn lại**
- Chưa gọi thử được API (không có khoá, proxy chặn) ⇒ mọi mục ❓ ở broker_notes §1.5 chưa kiểm: giá trị `orderStatus`, ngữ nghĩa `quantity` khi sửa, `side`/`status` của deal, thời hạn token, rate limit, server có chấp nhận chữ ký path-không-query.
- Stop do bot giữ: MTL phần dư thành LO (quy định sàn) ⇒ stop đã kích hoạt có thể đứng chờ; `ExecutionManager` chưa đặt lại lệnh tag `stop` như với `exit/flatten`. Bot khởi động lại giữa phiên ⇒ stop cục bộ mất, risk sẽ đòi stop mới hoặc đóng.
- Thời điểm Fill = lúc đọc sổ lệnh (chậm tối đa `poll_seconds`), không phải giờ khớp ở sàn.
- Lệnh "không rõ" khớp nhầm một lệnh đặt tay giống hệt đặt đúng trong cửa sổ đối soát — rất hiếm; khi đó vẫn đúng net position.
- OTP đi qua Telegram (mã sống ~2 phút, một mình mã không đủ để giao dịch); nên xoá tin sau khi dùng.
- Runner chưa nối chế độ live; danh sách hợp đồng REST `/instruments` vẫn chưa có.

**Người dùng cần làm**
- [ ] Điền `DNSE_ACCOUNT_NO` trong `.env`; chạy `python scripts/dnse_trading_probe.py` (chỉ đọc) ⇒ điền `brokers.dnse.loan_package_id` theo gói vay in ra.
- [ ] Trên UAT: `TRADING_MODE=live` rồi `python scripts/dnse_trading_probe.py --uat --order-test --with-modify --live`; gửi lại thư mục `data/probe/dnse_trading_*` để chốt các ❓ và điền `trading_token_ttl_seconds`. Chỉ sau đó mới cân nhắc `api_verified: true`.

**Bước tiếp theo:** P4.2 adapter SSI (broker dự phòng), hoặc chốt ❓ DNSE khi có kết quả probe rồi nối live vào runner.

## 2026-11-08 — P1.6 bước 1: thăm dò REST lịch sử (downloader CHƯA viết)

**Vì sao chưa viết `scripts/download_history.py`:** P1.6 yêu cầu gọi thử bằng tay để chốt các mục ❓ TRƯỚC khi viết code. Môi trường này không có khoá DNSE và không gọi được tới `openapi.dnse.com.vn` (proxy chặn). Đọc SDK `dnse` 0.5.0: `/price/ohlc` không có trong SDK (field hoàn toàn chưa biết); `/price/{symbol}/trades` có field nhưng đơn vị `from`/`to` và định dạng `time` chưa rõ; SDK ký đường dẫn KHÔNG kèm query, trái với ghi chú cũ. Viết downloader lúc này là đoán.

**Đã xong**
- `scripts/dnse_history_probe.py`: ký HMAC đúng như SDK; với hôm qua và 1/3/6/12 tháng trước (mỗi ngày đúng hợp đồng đang giao dịch ngày đó — trả lời "lịch sử hợp đồng đã đáo hạn lùi được bao xa"), thử `from`/`to` dạng epoch giây / mili-giây / ISO / ngày cho cả trades và OHLC; ký không-query trước, 401 thì thử kèm query; tôn trọng `Retry-After` khi 429; ghi response thô (không header/chữ ký) + `summary.json` vào `data/probe/dnse_history_<thời điểm>/`; tóm tắt nhận được list / `{"data": [...]}` / dạng cột.
- `docs/broker_notes.md` §1.3: ghi kết quả đọc SDK cho REST lịch sử + mâu thuẫn về cách ký.
- `tests/test_history_probe.py` (viết trước): 12 test — chữ ký khớp thuật toán SDK, các định dạng thời gian, tóm tắt các kiểu bọc, 401 ⇒ ký kèm query, 429 ⇒ chờ `Retry-After`, đúng hợp đồng theo ngày, không lộ khoá/chữ ký trong file hay màn hình. Thử phá 3 cơ chế chính ⇒ đều có test đỏ.
- 581 test.

**Người dùng cần làm**
- [ ] Có khoá DNSE: chạy `python scripts/dnse_history_probe.py`, gửi lại thư mục `data/probe/dnse_history_*` (không chứa khoá). Có kết quả là viết được downloader (P1.6 bước 2) ngay.

## 2026-11-08 — Luật rủi ro mới: đóng vị thế khi mất dữ liệu (golive #9, theo quyết định của người dùng)

- `risk.flatten_on_feed_silence_seconds: 30` (bắt buộc, null ⇒ từ chối chạy): đang có vị thế mà không có dữ liệu thị trường > 30s trong phiên liên tục ⇒ `FLATTEN_ALL`. Mốc tính = muộn nhất của tick cuối, đầu đoạn phiên (09:00/13:00), lúc runner khởi động ⇒ nghỉ trưa / vào phiên chiều không đóng oan. Chỉ áp cho IM LẶNG; lệch giá DNSE/SSI vẫn chỉ chặn mở vị thế.
- `AccountState.market_data_at`: runner ghi mỗi tick (và lúc khởi động), engine backtest ghi mỗi tick; engine chạy thêm một vòng kiểm khi dữ liệu thủng dài hơn ngưỡng (live kiểm mỗi giây — trước đó backtest không bao giờ thấy luật này kích hoạt; test phát hiện ra).
- CLAUDE.md §5 thêm dòng mô tả luật.
- Test viết trước: 5 test risk (ranh giới 30s, không vị thế, nghỉ trưa + đầu phiên chiều, chưa từng có dữ liệu), 1 test runner, 1 test backtest; thử phá từng điều kiện ⇒ đều có test đỏ.
- Hạn chế: ở chế độ paper, lệnh đóng chỉ khớp khi có tick trở lại (paper khớp theo tick); broker thật khớp MTL độc lập với feed của bot.
- 569 test.

## 2026-11-08 — Sửa lỗi từ checklist go-live (#1–#8, #10–#12, #14)

- Mỗi lỗi một test tái hiện trước (`tests/test_golive_fixes.py`, 15 test, tất cả đỏ trước khi sửa); thử phá từng bản sửa ⇒ đều có test đỏ (siết thêm test phí trong chuỗi thua).
- Luật risk thay đổi: lệnh GIẢM vị thế không còn bị trần "kịch bản xấu nhất" (đã khiến lệnh đối ứng khẩn cấp và lệnh flatten bị chặn); thay bằng `DUPLICATE_CLOSE`. Lệnh mở giữ nguyên trần cũ. Chuỗi thua tính sau phí.
- `ExecutionManager`: `maintain()` (đặt lại lệnh đóng kẹt, giữ stop), phát hiện đảo chiều ngoài ý muốn ⇒ đóng, vị thế không kế hoạch ⇒ đóng, không gửi lệnh tới broker mất kết nối, lỗi mạng không để lại lệnh ma, không để hai lệnh bảo vệ cùng sống.
- Runner: drain sau từng tick, gọi `maintain()`, lưu bộ đếm ngay khi đổi, chịu được lỗi vòng lặp (5 lần ⇒ kill, thoát 1). Engine backtest cũng gọi `maintain()` để hành xử như live.
- Telegram: xoá token khỏi mọi lỗi. Emergency: reset bộ đếm thử lại. Backtest: bar thiếu cột độ tin cậy ⇒ không tin được.
- Còn mở: #9 (chính sách khi feed chết mà đang có vị thế — chờ bạn quyết), #13 (chờ P4.2).
- 560 test.

## 2026-11-08 — P5.2 Checklist go-live

- `docs/golive_checklist.md`: đối chiếu từng mục CLAUDE.md + review độc lập "như người muốn bot thua tiền". Kết luận: **không chạy live, không chạy cả paper** trước khi sửa 3 lỗi CRITICAL + 4 HIGH (đã tái hiện bằng script): đối ứng khẩn cấp bị risk chặn khi có TP; lệnh đóng khớp một phần để lại vị thế không stop; lỗi mạng làm chết runner; stop + TP cùng khớp gây đảo chiều; flatten + đối ứng đóng hai lần; lộ token Telegram trong log; flatten bị chặn khi xác nhận huỷ trễ.

## 2026-11-08 — P5.1 Runner + giám sát

**Đã xong**
- `live/runner.py` — `Runner` (vòng `step()` mỗi giây, `run()` = khởi động + lặp) và `main()`:
  - khởi động: ngày nghỉ ⇒ thoát; `risk.new_day`; nạp bộ đếm trong ngày đã lưu; ĐỐI SOÁT vị thế + lệnh chờ từ broker (broker là sự thật), có vị thế sẵn ⇒ cảnh báo;
  - mỗi vòng: heartbeat khoá phiên TRƯỚC mọi việc (mất khoá ⇒ dừng ngay, mọi vòng sau cũng không gửi lệnh, thoát 3); ping broker ⇒ `broker_last_seen` TRƯỚC khi ra quyết định (sửa lỗi thứ tự: vòng lặp khựng > 10s từng làm lệnh bị từ chối oan); tick ⇒ giá đánh dấu, paper khớp, bar; sức khoẻ feed ⇒ `feed_healthy`; bar đóng theo đồng hồ ⇒ strategy; lệnh Telegram; `risk.check` ⇒ hành động; gỡ hedge khi broker chính sống lại;
  - kết thúc: kill + phẳng ⇒ 0 (quá hạn chưa phẳng ⇒ 1); sau 14:45 ⇒ 0 nếu phẳng, 1 nếu còn vị thế; báo cáo cuối ngày (lệnh, P&L sau phí, lệnh bị risk từ chối + lý do, cảnh báo) gửi Telegram + `data/reports/daily_YYYY-MM-DD.txt`;
  - `main()`: live/`--live` ⇒ kiểm hai chốt rồi từ chối vì chưa có adapter thật; paper ⇒ `check_allowed_machine` + `InstanceLock` + feed DNSE + `PaperBroker` mang tên broker chính; Telegram qua thread.
- `core/bars.py` — `BarBuilder`: đóng bar theo đồng hồ (kể cả không có tick), grace 0,5s cho tick trễ, tick trễ cho bar đã phát bị bỏ và đếm.
- `live/state_store.py`: lưu/nạp bộ đếm trong ngày (lượt, chuỗi thua, lãi/lỗ, phí, khoá ngày, kill, khẩn cấp, id lệnh); sang ngày chỉ giữ khoá tay; file hỏng ⇒ từ chối chạy.
- `monitoring/telegram.py`: `parse_commands` (chỉ nhận từ đúng chat, bỏ tin sửa) + `fetch_updates`.
- `brokers/base.py`: `ping()` (mặc định True; adapter mạng phải ghi đè).
- `brokers/paper.py`: **sửa độ lạc quan** — LO đặt khi giá chưa tới giờ nằm chờ NGAY từ lúc đặt (trước đây nếu tick kế tiếp nhảy qua giá LO thì khớp ở giá tốt hơn LO ⇒ chốt lời trong backtest đẹp hơn thật). Có test tái hiện trước khi sửa.
- `docs/runner.md`: cách chạy paper, lệnh điều khiển, mã thoát.
- Test viết trước: `tests/test_runner_parts.py` (12), `tests/test_runner.py` (18), 2 test paper mới. Thử phá từng cơ chế ⇒ đều có test đỏ (siết 2 test: vòng sau khi mất khoá vẫn không giao dịch; đối soát với state trống thật).
- 546 test.

**Giả định / rủi ro còn mở**
- Chưa chạy thật: cần khoá DNSE (feed) và điền settings; live cần adapter P4.1/P4.2.
- Feed composite chưa nối vào runner (chờ token SSI — P4.2); hiện runner paper chỉ dùng feed DNSE, nên một nguồn im là `feed_healthy=False` theo `is_stale` của feed DNSE.
- Lệnh Telegram đọc mỗi 3 giây bằng getUpdates (không webhook); mất mạng ⇒ bỏ lượt, không ảnh hưởng giao dịch. Chưa có lệnh `/unlock` (mở kill/khẩn cấp) — cố ý để người mở bằng tay.
- Runner chạy trong một ngày; qua nửa đêm không được hỗ trợ (Task Scheduler khởi động lại mỗi sáng).
- Ghi file trạng thái/báo cáo đồng bộ trong vòng lặp (nhỏ, mỗi 30 giây).

**Người dùng cần làm**
- [ ] Điền `live.allowed_machine` (hostname máy desktop) và các khoá rủi ro/phí; tạo bot Telegram riêng cho kênh trading.

## 2026-11-08 — P4.3 Quy trình khẩn cấp

**Đã xong**
- `live/emergency.py` — `EmergencyHandler`, nhận `EMERGENCY_HEDGE` từ risk (qua `ExecutionManager`):
  - khoá mở vị thế mới bằng `state.emergency_reason` (risk từ chối với `RejectCode.EMERGENCY`; KHÔNG tự mở khoá, kể cả sang ngày mới — người gọi `risk.clear_emergency` sau khi đối soát);
  - đặt MTL đối ứng trên broker dự phòng để net = 0; idempotent (`cần = −net − phần đối ứng đang chờ`) vì risk phát tín hiệu mỗi lần `check()`;
  - lệnh đối ứng chờ quá `hedge_requote_s` (5s) ⇒ huỷ và đặt lại MTL — xử lý trường hợp MTL khớp một phần, phần dư thành LO và giá chạy mất (test tái hiện: vị thế lộ một phần cho tới khi đặt lại);
  - broker dự phòng lỗi / từ chối ⇒ thử lại tối đa 3 lần với id mới rồi cảnh báo XỬ LÝ TAY; cả hai broker mất kết nối ⇒ cảnh báo "CẢ HAI BROKER LỖI" (giới hạn 1 lần/60s);
  - gỡ hedge (`unwind`) khi broker chính sống lại hoặc tới giờ flatten: huỷ lệnh chờ, đóng ĐỒNG THỜI hai chân; gọi lặp khi đang gỡ dở không huỷ/gửi trùng; broker chính vẫn chết lúc flatten ⇒ GIỮ hedge (đóng chân dự phòng sẽ lộ vị thế trần) và cảnh báo;
  - `notify` nhận hàm thường hoặc async (để nối Telegram).
- `risk/risk_manager.py`: `approve_unwind` (duyệt cả bộ lệnh gỡ khi mỗi lệnh giảm vị thế trên chính broker của nó và tổng giữ nguyên net; hỏng một ⇒ từ chối tất cả), `RejectCode.EMERGENCY` / `UNWIND_INVALID`, `clear_emergency`, `broker_alive` công khai; `AccountState.emergency_reason`.
- `core/execution.py`: chuyển `EMERGENCY_HEDGE` cho handler; đóng vị thế khi net = 0 nhưng còn vị thế chéo broker ⇒ nhờ handler gỡ; lệnh `unwind` đang chờ được coi như lệnh đóng (không bị huỷ bởi FLATTEN lặp).
- `tests/test_emergency.py` (viết trước): 21 test — mất kết nối giữa chừng, khớp một phần (cả khi giá chạy mất), broker dự phòng ném lỗi / từ chối, cả hai broker lỗi, không có vị thế, gỡ hedge, FLATTEN lặp khi đang gỡ, flatten khi broker chính còn chết, luật `approve_unwind`. Thử phá từng cơ chế ⇒ đều có test đỏ (bổ sung 2 test thiếu về gỡ hedge lặp).
- 514 test.

**Giả định / rủi ro còn mở**
- Phát hiện "mất kết nối" dựa vào `state.broker_last_seen` — runner (P5.1) phải cập nhật bằng ping/thao tác thành công với từng broker; adapter thật (P4.1/P4.2) phải có `ping`.
- Khi broker chính mất kết nối, lệnh stop của nó vẫn có thể đang nằm trên sàn và khớp mà bot không biết ⇒ sau khi đối ứng, net thật có thể lệch; khi kết nối lại PHẢI đối soát vị thế từ broker (runner P5.1) trước khi gỡ hedge.
- Đối ứng dùng MTL; trong ATO/ATC không đặt được MTL ⇒ lỗi được ghi và cảnh báo, không có đường khác.
- Giữ hedge qua đêm nếu broker chính chết tới hết phiên — vi phạm "không giữ vị thế qua đêm" theo nghĩa gộp (net = 0) nhưng an toàn hơn đóng một chân; cần người xử lý.
- Giới hạn tần suất cảnh báo theo khoá; cảnh báo thường (đã đặt đối ứng…) gửi mỗi lần xảy ra.

## 2026-11-08 — P1.5 Kiểm định dữ liệu một ngày

**Đã xong**
- `recorder/validate.py` (hàm thuần) + `scripts/validate_day.py <ngày> [--ref-price] [--reference]`:
  - mỗi nguồn: số tick (khớp/báo giá), khoảng trống > 5 giây trong phiên liên tục (tính cả đầu/cuối đoạn 09:00–11:30, 13:00–14:30), báo giá bid > ask, tick ngoài biên độ ±7% (chỉ khi có `--ref-price` — không tự đoán giá tham chiếu), giá nhảy > 1% giữa hai lần khớp;
  - **đối chiếu KL luỹ kế với tổng KL từng lần khớp** ⇒ phát hiện feed rơi message (giao thức không có số thứ tự nên đây là cách duy nhất);
  - DNSE vs SSI: mỗi giây so giá (mid nếu có, không thì giá khớp, chỉ khi cả hai còn mới) ⇒ số giây lệch > `feed_divergence_ticks`;
  - dựng bar 1 phút từ giá khớp ⇒ `data/bars/<ngày>.parquet` (schema đọc được bởi `backtest.engine --bars data/bars`);
  - so OHLC với bar tham chiếu (mặc định `data/imported/<ngày>.parquet` = vnstock-dashboard), dung sai 2 bước, liệt kê sai lệch và phút thiếu ở mỗi bên;
  - báo cáo chữ + `data/validation/<ngày>.json`; mã thoát 0/1/2.
- `scripts/record_today.py` tự chạy kiểm định sau khi gộp file cuối ngày (lỗi kiểm định không ảnh hưởng dữ liệu đã lưu).
- `tests/test_validate_day.py` (viết trước): 25 test. Thử phá từng luật ⇒ đều có test đỏ (bổ sung 2 test thiếu: nguồn chính cũ không so, lệch đúng ngưỡng không tính).
- 493 test.

**Giả định / rủi ro còn mở**
- Không dùng thư viện vnstock (lớn) — "dữ liệu vnstock" lấy từ bar đã import từ vnstock-dashboard; muốn so trực tiếp với vnstock thì cần cài thêm (hỏi trước).
- Lệch hai nguồn đo theo giây ⇒ giá chạy nhanh + độ trễ khác nhau giữa hai feed có thể cho vài giây lệch "giả"; đọc cùng số liệu độ trễ khi có dữ liệu thật.
- Kiểm KL cần `total_volume` (DNSE `te`, SSI `v`); nếu feed không gửi thì báo "không kiểm được KL".
- Giá tham chiếu phải nhập tay (`--ref-price`) tới khi adapter lấy được secdef (P4.1).

## 2026-11-08 — P1.3 Feed SSI + feed ghép (composite)

**Đã xong**
- Đọc mã nguồn SDK chính thức `ssi-sdk` 3.3.2 để chốt giao thức stream trước khi viết code; ghi vào `docs/broker_notes.md` §2.4. Điểm quan trọng: stream cần **access token Bearer lúc bắt tay** (lấy qua REST `/api/v3/auth/token`), quote có nhiều bước giá, trade có KL luỹ kế `v`.
- `feeds/data_feed_ssi.py` — `SsiFeed` (cùng interface `DataFeed`):
  - đối chiếu hợp đồng với danh sách broker trước khi kết nối; đăng ký `trade.<KRX>` + `quote.<KRX>`; `ping_pong` mỗi 30 giây;
  - chuẩn hoá frame `{channel, topic, data}` về `Tick` (`SsiNormalizer`): số dạng chuỗi `"1,234.0"`, thời gian epoch / `HH:MM:SS` / ISO, giá chữ ("ATO") và giá ngoài khoảng hợp lý bị bỏ, nến `@1m/@5m` bị bỏ, quote lấy mức tốt nhất;
  - token qua `token_provider(force_refresh)` tiêm vào; 401/403 (bắt tay hoặc frame từ chối) ⇒ lấy token mới MỘT lần, lần nữa ⇒ dừng hẳn; cờ thử-lại được xoá khi kết nối đã có dữ liệu (token hết hạn giữa phiên không làm feed chết — lỗi này được test tái hiện trước rồi mới sửa); 429 ⇒ chờ max(30s, retryAfter); ack đăng ký lỗi ⇒ dừng hẳn; backoff lũy thừa có jitter, chặn 60 giây.
- `feeds/composite.py` — `CompositeFeed(DNSE chính, SSI dự phòng)`:
  - `on_tick` chỉ phát tick của nguồn đang dùng; `on_any_tick` phát mọi nguồn (recorder ghi cả hai);
  - `healthy` = cả hai nguồn có tick mới, không nguồn nào chết, không lệch giá quá `feed_divergence_ticks` (so mid nếu có, không thì giá khớp, chỉ so giá còn mới) ⇒ runner gán vào `AccountState.feed_healthy` để risk chặn mở vị thế;
  - DNSE im > `feed_stale_seconds` mà SSI sống ⇒ chuyển sang SSI; DNSE sống lại liên tục `switch_back_after_seconds` (30s) ⇒ chuyển về; SSI đang dùng mà chết ⇒ về ngay; cả hai im ⇒ không chuyển;
  - không báo động giả lúc khởi động và ngay sau nghỉ trưa (im lặng tính từ mốc muộn nhất: tick cuối / lúc bắt đầu theo dõi / 09:00 hoặc 13:00), nhưng `healthy` vẫn False tới khi cả hai có dữ liệu;
  - cảnh báo chỉ phát khi trạng thái đổi (`STALE`, `RECOVERED`, `DIVERGENCE`, `DIVERGENCE_CLEARED`, `SWITCHED`, `SWITCHED_BACK`, `FEED_DOWN`), `on_alert` để nối Telegram; một feed chết thì composite chạy tiếp với feed kia, cả hai chết ⇒ ném lỗi.
- `settings.feeds.switch_back_after_seconds: 30`; `.env.example`: biến SSI V3 (`SSI_CLIENT_ID`, `SSI_API_KEY`, `SSI_API_SECRET`).
- Test viết trước: `tests/test_feed_ssi.py` (27, gồm 1 test WebSocket thật với server cục bộ kiểm header Bearer và mã 401) và `tests/test_feed_composite.py` (24). Thử phá từng luật ⇒ đều có test đỏ (phát hiện và bổ sung 4 test thiếu: không chuyển sang nguồn đã chết, feed chết là không khoẻ ngay, nến có trường giá vẫn bị bỏ, jitter backoff).
- 472 test.

**Giả định / rủi ro còn mở**
- `token_provider` thật cho SSI chưa có — thuộc adapter SSI (P4.2), phải tuân luật refresh token CHỈ DÙNG MỘT LẦN. Chưa rõ server có cấp token chỉ-dữ-liệu không cần OTP (nếu cần OTP mỗi ngày thì feed dự phòng phụ thuộc thao tác tay buổi sáng).
- Frame mẫu SSI dựng theo SDK, chưa phải bản ghi thật: định dạng `t`, đơn vị giá phái sinh, số bước giá còn ❓.
- Khi chuyển nguồn, tick từ hai feed có thể lệch thời gian/giá một chút; strategy dựng bar từ nguồn đang dùng — bar ở phút chuyển nguồn có thể pha trộn hai nguồn.
- So lệch giá dùng mid của mức tốt nhất; khi một bên chỉ có giá khớp, bên kia có mid, so sánh khác loại có thể báo lệch giả lúc thị trường mỏng (ngưỡng 3 bước giảm rủi ro này).
- `scripts/record_today.py` vẫn chỉ dùng feed DNSE; chuyển sang composite khi có `token_provider` SSI.

**Người dùng cần làm**
- [ ] Đăng ký SSI FastConnect V3, điền các biến SSI trong `.env`; khi đăng ký hỏi rõ: lấy token stream dữ liệu có cần OTP không.

**Bước tiếp theo:** P1.5 (kiểm định dữ liệu một ngày — đã có recorder ghi cả hai nguồn để đối chiếu), hoặc P4.1/P4.2 khi có khoá (adapter + lấy danh sách hợp đồng + token SSI).

## 2026-11-08 — P1.4 Recorder

**Đã xong**
- `recorder/tick_recorder.py` — `TickRecorder`: nhận `Tick` từ bất kỳ `DataFeed` nào (hiện là DNSE; composite P1.3 cắm vào được ngay), ghi `data/raw/YYYY-MM-DD/`:
  - mỗi `recorder.flush_seconds` (5 giây) hoặc khi đệm đủ `max_buffer_rows` ⇒ ghi MỘT file `part-<phiên>-<n>.parquet` MỚI bằng tmp-rồi-tráo; không bao giờ ghi đè/nối file cũ ⇒ crash chỉ mất ≤ 5 giây trong RAM, không có file hỏng; ghi lỗi ⇒ giữ nguyên đệm, lần sau thử lại;
  - cuối ngày `compact_day` gộp part → `ticks.parquet` (ghi bản gộp xong mới xoá part; gộp lại nhiều lần không trùng; khử trùng theo id ghi `session`+`rx_seq`, không theo nội dung — hai lần khớp y hệt vẫn giữ cả hai);
  - mỗi dòng: mọi trường `Tick` (gồm bid/ask/khối lượng mức 1 = snapshot sổ lệnh) + `recv_ts` (giờ bot nhận, đo độ trễ) + id ghi;
  - `load_ticks(ngày)` đọc bản gộp + part chưa gộp, theo thời gian ⇒ dùng thẳng cho `backtest.engine.bars_from_ticks` / `run_events`;
  - từ chối thư mục dữ liệu nằm trong Dropbox/OneDrive/Google Drive/iCloud (CLAUDE.md mục 3b).
- `scripts/record_today.py`: bỏ qua ngày nghỉ; chờ tới 08:30; ghi tới 15:00, flush + gộp rồi thoát; feed chết ⇒ vẫn lưu phần đã nhận, thoát mã 1; `InstanceLock` riêng (`state/recorder.lock`) chặn hai recorder trên một máy; cảnh báo khi feed im lặng trong phiên; log ra `logs/record_YYYY-MM-DD.log`. Mã hợp đồng: `--krx` hoặc `--assume-computed-contract` (chưa có REST danh sách hợp đồng — P4.1).
- `docs/recorder_windows.md`: hướng dẫn Task Scheduler (lệnh `schtasks`, thiết lập Conditions/Settings, ý nghĩa mã thoát, kiểm tra hằng ngày).
- `settings.recorder`: `flush_seconds: 5`, `max_buffer_rows: 5000`, `start: "08:30"`, `stop: "15:00"`.
- `tests/test_recorder.py` (viết trước): 31 test — roundtrip đủ trường, mỗi flush một file, đệm đầy, ghi lỗi giữ đệm, crash chỉ mất phần chưa flush, gộp idempotent, gộp bị ngắt không nhân đôi, ghi bản gộp lỗi thì part còn nguyên, khởi động lại cùng ngày, chặn thư mục đồng bộ, lịch chạy, phiên ghi khi feed chết. Thử phá từng cơ chế ⇒ đều có test đỏ (phát hiện thiếu test "ghi bản gộp lỗi" và đã bổ sung).
- 422 test.

**Giả định / rủi ro còn mở**
- Ghi Parquet chạy đồng bộ trong event loop (file nhỏ mỗi 5 giây, ước vài ms); nếu đĩa chậm có thể trễ xử lý tick vài chục ms — đo khi chạy thật, cần thì chuyển sang thread.
- Ghi tick theo ngày của đồng hồ bot (không theo `ts` của sàn) — đủ dùng vì phiên không qua nửa đêm.
- Chỉ có sổ lệnh mức 1 (giới hạn của feed DNSE). Chưa ghi message thô — nếu cần soi lỗi chuẩn hoá thì dùng `scripts/dnse_feed_probe.py`.
- `--assume-computed-contract` chưa đối chiếu danh sách broker (chấp nhận được vì chỉ ghi dữ liệu); sai mã ⇒ feed im lặng và log cảnh báo.
- Backtest CLI (`python -m backtest.engine`) mới đọc bar; đọc tick đã ghi thì dùng `load_ticks` + `run_events` trong Python — thêm cờ `--ticks` khi cần.

**Người dùng cần làm**
- [ ] Đặt `paths.data_dir` / `paths.state_dir` ra ngoài Dropbox (ví dụ `C:/vnbot/data`).
- [ ] Khi có khoá DNSE: chạy thử tay rồi tạo task theo `docs/recorder_windows.md` — càng sớm càng có dữ liệu tick thật cho backtest.

**Bước tiếp theo:** P1.3 (feed SSI + composite: recorder ghi được cả hai nguồn để đối chiếu) hoặc P1.5 (kiểm định dữ liệu một ngày).

## 2026-11-08 — P1.2 Feed DNSE

**Đã xong**
- Đọc mã nguồn SDK chính thức `dnse` 0.5.0 (PyPI) để chốt giao thức WebSocket trước khi viết code; ghi vào `docs/broker_notes.md` §1.4 (định dạng subscribe, lời chào, không có số thứ tự, SDK chưa có `/instruments`).
- `feeds/base.py`: interface `DataFeed` (`on_tick`, `run`, `stop`, `is_stale`, `stats`, `last_message_at`).
- `feeds/data_feed_dnse.py` — `DnseFeed`:
  - khởi động: tính hợp đồng giao dịch hôm nay (F1M, có roll) → mã KRX → **bắt buộc có trong danh sách broker trả về** (`contract_lister` tiêm vào), không có ⇒ từ chối kết nối;
  - lời chào → xác thực HMAC → đăng ký `tick.G1.json`; trả pong khi server ping, tự ping mỗi 30 giây;
  - chuẩn hoá về `Tick` (`DnseNormalizer`): trade/te/quote, nhận cả camelCase lẫn snake_case, tự nhận đơn vị timestamp (s/ms/µs/ns) → giờ VN, tick khớp lệnh mang giá tốt nhất gần nhất; giá ngoài [300, 5000] điểm bị bỏ và đếm (không tự chia 1000);
  - kết nối lại vô hạn, backoff 1s → 60s, có dữ liệu thì backoff về 1s; kết nối im lặng quá `recv_timeout_s` ⇒ kết nối lại; sai khoá (`auth_error`) ⇒ dừng hẳn, không thử lại;
  - `is_stale()` theo `feeds.feed_stale_seconds`, chỉ tính trong phiên liên tục; log số message/phút; lỗi ở bộ nhận tick không làm chết feed; không log/repr khoá hay chữ ký.
- `scripts/dnse_feed_probe.py`: chạy với khoá thật, in tick, ghi message thô ra `data/probe/` để chốt các mục ❓ và thay fixture mẫu.
- `.env.example`: DNSE V2 dùng `DNSE_API_KEY` / `DNSE_API_SECRET` (bỏ username/password kiểu cũ).
- Thêm thư viện `websockets>=12.0` (nhỏ, thuần Python, chính SDK DNSE dùng) — nhập muộn, chỉ cần khi kết nối thật.
- `tests/test_feed_dnse.py` (viết trước): 33 test với message mẫu `tests/fixtures/dnse_stream.json` + transport giả; 1 test chạy qua WebSocket thật với server giả lập cục bộ. Thử phá từng cơ chế (reset backoff, đối chiếu hợp đồng, chặn giá lạ, ngưỡng im lặng, auth lỗi là cố định, pong, cô lập lỗi callback, timeout nhận, gắn báo giá vào trade) ⇒ đều có test đỏ.
- 391 test.

**Giả định / rủi ro còn mở**
- Message mẫu dựng theo model SDK, **chưa phải bản ghi server thật** — tên field, đơn vị timestamp/giá, định dạng phản hồi xác thực đều ❓ tới khi chạy `scripts/dnse_feed_probe.py`.
- Chỉ có giá tốt nhất (bid/ask 1 mức); kênh sổ lệnh nhiều bước giá không có trong SDK.
- Không có số thứ tự message ⇒ mất message lẻ trong một kết nối KHÔNG phát hiện được; chỉ phát hiện im lặng/rớt kết nối. Recorder/validate_day (P1.4/P1.5) nên đối chiếu `total_volume` của `te` để phát hiện hụt khớp lệnh.
- Hợp đồng được chọn lúc `run()`; không tự đổi hợp đồng giữa phiên (roll xảy ra theo ngày; chạy lại mỗi ngày).
- `contract_lister` thật (REST `/instruments` ký HMAC) chưa viết — thuộc adapter DNSE (P4.1); script thăm dò dùng mã KRX bạn tự xác nhận.
- Tick khớp lệnh mang giá tốt nhất GẦN NHẤT, có thể đã cũ vài trăm ms so với lúc khớp.

**Người dùng cần làm**
- [ ] Đăng ký DNSE Open API V2, điền `DNSE_API_KEY` / `DNSE_API_SECRET` vào `.env`.
- [ ] Trong giờ giao dịch chạy `python scripts/dnse_feed_probe.py --krx <mã KRX F1M> --seconds 120`, gửi lại file `data/probe/dnse_raw_*.jsonl` (không chứa khoá) để chốt các mục ❓.
- [ ] `pip install -r requirements.txt` (thêm `websockets`).

**Bước tiếp theo:** P1.3 (feed SSI + composite) hoặc P1.4 (recorder) — cả hai dùng được ngay interface `DataFeed`.

## 2026-11-08 — P3.3 Kiểm định độ bền (công cụ xong; CHƯA kết luận được)

**Kết luận về edge của ORB: CHƯA CÓ BẰNG CHỨNG — coi như KHÔNG có edge cho tới khi chứng minh được.** Lý do: không có dữ liệu bar thật trong môi trường làm việc, `fees.*`/`risk.*` còn null ⇒ engine từ chối chạy. Không có con số nào để làm bằng chứng.

**Đã xong**
- `backtest/robustness.py`: một lần chạy gồm cấu hình gốc ⇒ IS/OOS theo `--split`; walk-forward theo `folds` đoạn ngày; độ nhạy ±20% từng tham số (số nguyên lệch ≥ 1 bước) **chỉ trên in-sample**; cấu hình gốc với trượt giá 2 tick; `verdict()` theo luật cố định `VerdictRules` ⇒ CÓ / KHÔNG / CHƯA ĐỦ BẰNG CHỨNG; HTML; CLI `python -m backtest.robustness --bars … --split …` (`--n-trials` mặc định đếm từ `research/log.md`).
- Luật kết luận chốt trong code + test TRƯỚC khi có dữ liệu (xem bảng trong `research/orb_baseline.md`).
- `tests/test_robustness.py` (viết trước): 21 test — edge cài sẵn trên dữ liệu giả ⇒ CÓ; random walk ⇒ không ra CÓ; dữ liệu snapshot ⇒ CHƯA ĐỦ; từng nhánh luật; độ nhạy không chạm OOS; trượt 2 tick làm giảm lãi. Thử phá từng điều kiện ⇒ đều có test đỏ.
- `backtest/report.py`: `make_section`, `render_section` thành public để dùng lại.
- 358 test.

**Giả định / rủi ro còn mở**
- Ngưỡng luật (≥ 30 lệnh OOS, ≥ 75% biến thể lãi, ≥ 50% đoạn lãi, p × n_trials < 0,10) là lựa chọn thận trọng của tôi, chưa được bạn duyệt — nếu muốn đổi, đổi **trước** khi chạy dữ liệu thật.
- Walk-forward ở đây là đánh giá cấu hình cố định theo từng đoạn (không tối ưu lại từng đoạn) — đúng với baseline không tune; nếu sau này có bước tối ưu thì cần walk-forward optimize-rồi-test thật.
- Độ nhạy chỉ ±20% một tham số mỗi lần, không xét tương tác giữa các tham số.
- Mọi hạn chế của tick giả từ bar (P3.1) vẫn áp dụng; kết luận CÓ trên bar vẫn phải qua paper trade.

**Người dùng cần làm**
- [ ] Điền `fees.*` và `risk.*` còn null.
- [ ] Có dữ liệu thật: cấp API key DNSE/SSI để làm P1.6 (dữ liệu import từ dashboard chỉ cho ra CHƯA ĐỦ BẰNG CHỨNG theo luật).
- [ ] Chốt ngày chia OOS và ghi vào `research/log.md` trước khi chạy.
- [ ] Duyệt (hoặc sửa) ngưỡng trong `VerdictRules` trước khi chạy.

**Bước tiếp theo:** P1.6 (dữ liệu lịch sử thật) là điểm nghẽn của cả P3.2/P3.3 — cần API key. Song song có thể làm P1.2–P1.4 (feed + recorder) hoặc P4.x sau khi có key.

## 2026-11-08 — P3.2 Chiến lược baseline ORB (chưa chạy in-sample)

**Đã xong**
- `strategy/baseline_orb.py` — `OpeningRangeBreakout`: biên = đỉnh/đáy các bar mở trong 15 phút đầu phiên liên tục (đủ bar, thiếu ⇒ bỏ ngày, bỏ qua bar ATO); bar 1 phút đóng ngoài biên khi đang phẳng ⇒ vào; stop cạnh đối diện; TP 1,5R (tròn bước giá); ≤ 2 tín hiệu/ngày. Tham số ở `settings.strategy.orb`. Không I/O, không đọc giờ (có test quét mã nguồn).
- `tests/test_strategy_orb.py` (viết trước): 28 test, gồm test qua toàn pipeline engine (vào ở tick mở 09:16, chốt lời đúng 1,5R). Thử phá từng quy tắc (ngưỡng đóng ngoài biên, cạnh stop, giới hạn 2 lệnh, đủ bar, bỏ bar ATO, chỉ vào khi phẳng) ⇒ đều có test đỏ.
- CLI backtest báo lỗi một dòng khi settings còn null (thay vì traceback).
- `research/orb_baseline.md`: đặc tả, cách chạy in-sample, **5 lý do kết quả có thể đẹp hơn thực tế**. `research/log.md`: ghi cấu hình #1 (n_trials = 1).
- 337 test.

**Chưa làm được: chạy backtest in-sample** — container không có dữ liệu bar (`data/` không commit), DNSE MCP chỉ có OHLC ngày, endpoint biểu đồ công khai bị chặn mạng (và không phải API chính thức), `fees.*`/`risk.*` còn null ⇒ engine từ chối chạy đúng thiết kế. Lệnh chạy sẵn trong `research/orb_baseline.md`.

**Giả định / rủi ro còn mở**
- Đặc tả lấy theo ví dụ trong PROMPTS P3.2; chi tiết tự chọn: đóng **đúng bằng** cạnh biên không tính là phá; tín hiệu bị risk từ chối vẫn tính vào giới hạn 2 lệnh; sau khi chốt lời mà giá vẫn ngoài biên thì bar kế tiếp vào lại cùng chiều (theo đúng câu chữ "đóng ngoài biên"), sau khi dừng lỗ có thể vào ngược chiều nếu bar đóng ngoài cạnh kia.
- R tính từ giá đóng bar tín hiệu, không từ giá khớp thật ⇒ TP thực tế < 1,5R khi trượt giá.
- Chưa có lọc biên quá hẹp/quá rộng — biên hẹp ⇒ R nhỏ, phí chiếm tỷ trọng lớn.

**Người dùng cần làm**
- [ ] Điền `fees.*`, `risk.max_daily_loss_points`, `risk.max_trades_per_day`, `risk.max_consecutive_losses`.
- [ ] Có dữ liệu: chạy `scripts/import_dashboard_bars.py` (chỉ thử nhanh) hoặc cấp API key để làm P1.6.
- [ ] Chốt khoảng ngày in-sample trước khi chạy, ghi vào `research/log.md`.

**Bước tiếp theo:** chạy in-sample khi có dữ liệu; sau đó P3.3 (out-of-sample, walk-forward, độ nhạy ±20%, trượt 2 tick).

## 2026-11-08 — P3.1 Engine backtest

**Đã xong**
- `strategy/base.py`: `Strategy.on_bar(bar, ctx) -> [Signal]`, `StrategyContext(position_qty, avg_price, bars_today)`. Strategy chỉ thấy bar đã đóng.
- `core/execution.py` — `ExecutionManager`, **dùng chung cho backtest và live**: Signal → lệnh MTL qua `risk.approve` → broker; sau mỗi lần khớp tự đặt/cập nhật STOP + LO chốt lời đúng |net|, net về 0 thì huỷ; EXIT / ENTER ngược chiều ⇒ huỷ lệnh chờ rồi đóng; xử lý `FLATTEN_ALL` / `FLATTEN_SYMBOL` / `KILL` (`EMERGENCY_HEDGE` tạm thời chỉ đóng trên chính broker — P4.3).
- `backtest/engine.py`:
  - pipeline giống live: nguồn sự kiện → strategy → ExecutionManager → RiskManager → PaperBroker → `risk.check`;
  - hai nguồn: `run_bars` (bar → tick giả) và `run_events` (tick thật; `bars_from_ticks` dựng bar 1 phút);
  - chống look-ahead: sự kiện lùi thời gian ⇒ `ValueError`; bar chỉ phát lúc đóng; lệnh khớp ở tick sau; `detect_lookahead()` lật ngược dữ liệu sau một mốc rồi so tín hiệu trước mốc — chiến lược "gian lận" nhìn bar kế tiếp bị bắt, chiến lược trung thực qua;
  - tick giả bi quan: bid = giá, ask = giá + `synthetic_spread_ticks`; đường đi theo `bar_high_first`, không quyết được ⇒ về phía bất lợi cho vị thế + lệnh vào đang chờ; cực trị lặp hai tick ⇒ stop khớp tại cực trị, LO chỉ khớp khi xuyên giá;
  - chỉ đưa vào hợp đồng đang giao dịch theo ngày (`trading_contract`, có roll); cảnh báo vị thế còn mở cuối ngày;
  - `load_bars_parquet` đọc schema `data/imported/`; CLI `python -m backtest.engine --bars data/imported --strategy module:Class --split YYYY-MM-DD --n-trials N --out reports/x.html`.
- `backtest/report.py`: `TradeBook` (ghép fill thành lệnh khứ hồi, lý do thoát theo tag), `compute_metrics` (số lệnh, win rate, avg win/loss, PF, max DD, P&L sau phí VNĐ/điểm, theo giờ, theo thứ), `build_report` (toàn bộ / in-sample / out-of-sample, mỗi phần có `validate_trades` + `apply_selection_penalty(n_trials)`), HTML có cảnh báo dữ liệu snapshot ("không dùng để kết luận có edge") và "tick giả", danh sách lệnh bị risk từ chối.
- `utils/atomic_io.write_text_atomic`; `settings.backtest.synthetic_spread_ticks: 1`; `.gitignore` thêm `reports/`.
- 309 test (28 mới). Thử phá từng cơ chế (thứ tự thời gian, tick lặp ở cực trị, chiều bất lợi, lật dữ liệu, lọc hợp đồng, huỷ bảo vệ, phí, drawdown) thì đều có test đỏ. 13 ngày × 240 bar chạy ~0,25 giây.
- Kiểm chứng sơ bộ: chiến lược momentum trên random walk lỗ sau phí (p = 1.0, walk-forward 0/4 đoạn dương) — đúng kỳ vọng "dữ liệu ngẫu nhiên thì không có edge".

**Giả định / rủi ro còn mở**
- Tick giả **bi quan có chủ ý**: stop khớp tại đáy/đỉnh bar − trượt (thường tệ hơn thực tế), thanh khoản vô hạn, spread 1 bước. Kết quả trên bar chỉ là cận dưới thô; kết luận phải dựa trên dữ liệu tick thật (P1.4/P1.6).
- Dữ liệu `data/imported/` là snapshot ~2 giây, volume không tin được ⇒ báo cáo tự cảnh báo; không dùng để kết luận edge.
- `OrderType.STOP` mô phỏng stop phía sàn; nếu P4 cho thấy stop phải do bot tự giữ, cần thêm độ trễ phát hiện + gửi MTL vào mô phỏng.
- Bảo vệ sửa bằng huỷ-rồi-đặt lại ⇒ có khoảng hở ngắn (risk `stop_grace_seconds` che); live có thể cần `modify` thay vì huỷ.
- Lệnh đóng bị broker từ chối (vd MTL lúc nghỉ trưa) chỉ được ghi lại, không tự thử lại; FLATTEN của risk sẽ đặt lại ở lần `check()` sau.
- `ExecutionManager` nằm ở `core/` nhưng phụ thuộc `risk/` và `brokers/` (chấp nhận để live và backtest dùng chung một chỗ).
- `detect_lookahead` chỉ bắt rò rỉ qua dữ liệu đưa vào engine; vẫn phải đọc code chiến lược.
- ~~Chưa dùng `backtest.initial_capital_vnd`~~ ⇒ báo cáo có % vốn (08/11).
- ~~Định dạng Parquet tick chưa có loader~~ ⇒ `backtest/ticks.py` + `--ticks` (08/11).

**Người dùng cần làm**
- [ ] Điền `fees.*` và `risk.*` còn null — engine từ chối chạy khi còn thiếu.
- [ ] Chạy `scripts/import_dashboard_bars.py` nếu chưa (archive dashboard tự xoá sau 30 ngày).

**Bước tiếp theo:** P3.2 — mô tả chiến lược baseline bằng lời (khung `[...]` trong PROMPTS.md).

## 2026-11-07 (khuya, tiếp) — P2.2 Paper broker

**Đã xong**
- `brokers/base.py`: `BrokerAdapter` (async `place` / `cancel` / `modify` / `positions` / `open_orders`, callback `on_fill` / `on_order_update`, `connect` / `close`), `BrokerError`, `assert_live_trading_allowed(live_flag)` — chỉ qua khi `TRADING_MODE=live` **và** có cờ `--live`; adapter thật gọi ngay trước mỗi request lệnh.
- `brokers/paper.py` (`PaperBroker`, `PaperConfig`) — dùng chung cho backtest và paper:
  - khớp ở tick **kế tiếp** (`ts >` lúc đặt và `≥` lúc đặt + độ trễ); mua khớp ask, bán khớp bid, cộng `slippage_ticks`;
  - khối lượng giới hạn theo `ask_qty`/`bid_qty` (chia theo thứ tự đặt); MTL khớp một phần ⇒ phần dư thành LO giá khớp ± 1 bước (quy tắc sau KRX);
  - LO khớp ngay được ⇒ không bao giờ tệ hơn giá LO; LO nằm chờ chỉ khớp khi giá **xuyên qua** (chạm chưa đủ);
  - `OrderType.STOP` mô phỏng: kích hoạt bằng bid (bán) / ask (mua), khớp ở tick sau ⇒ giá nhảy cóc khớp ở giá nhảy cóc;
  - độ trễ `latency_ms` + jitter có seed; phí = số HĐ × tổng `fees.*` một chiều (null ⇒ từ chối chạy);
  - idempotent theo `client_order_id`; sửa lệnh cấp `broker_order_id` mới và tính lại độ trễ (như DNSE huỷ-đặt);
  - có `session`: từ chối đặt khi đóng cửa, MTL ngoài phiên liên tục, huỷ/sửa trong ATO/ATC; chỉ khớp trong phiên liên tục.
- `core/models.py`: `OrderType.STOP`, `Order.reject_reason`. `config/settings.yaml`: mục `paper` (latency 300 ms, jitter 200 ms, seed 0).
- Test nối paper ↔ risk manager: lệnh vào khớp → stop được xác nhận → `check()` không còn yêu cầu đóng vị thế.
- 281 test (54 mới); thử phá từng quy tắc khớp thì đều có test đỏ.

**Giả định / rủi ro còn mở**
- DNSE/SSI không có lệnh stop trong API lệnh thường (❓ đã ghi `docs/broker_notes.md` §4) ⇒ stop có thể phải do bot tự giữ; khi đó backtest với `OrderType.STOP` có thể lạc quan hơn thực tế (độ trễ bot theo dõi giá + gửi MTL). P4 phải thống nhất cách giả lập.
- Không mô phỏng: khớp định kỳ ATO/ATC, MOK/MAK, ký quỹ, biên độ ±7%, hàng chờ theo thứ tự thời gian (dùng luật "xuyên giá" thay thế), tác động giá của chính lệnh mình.
- Tick thiếu bid/ask bị bỏ qua ⇒ dữ liệu chỉ có bar/last (vd import từ dashboard) cần engine P3.1 dựng bid/ask giả định kèm spread — phải ghi rõ giả định đó trong báo cáo.
- Phí thuế đang tính cố định theo HĐ (`tax_vnd_per_contract`); nếu thuế tính theo giá trị giao dịch thì phải đổi công thức.
- Tên broker của paper mặc định `"paper"`; khi chạy paper trading, `brokers.primary` của risk manager phải trùng tên này (runner P5.1 lo).
- Độ trễ 300 ± 200 ms là giá trị tạm, chưa đo.

**Người dùng cần làm**
- [ ] Điền `fees.*` (paper/backtest từ chối chạy khi còn null) và xem lại `paper.latency_ms`.
- [ ] Khi đăng ký API: hỏi DNSE/SSI có lệnh điều kiện (stop) cho phái sinh qua API không.

**Bước tiếp theo:** P3.1 (engine backtest) — cần dữ liệu (P1.6 hoặc dữ liệu import) để chạy thật; hoặc P1.2 nếu đã có API key.

## 2026-11-07 (khuya) — P2.1 Risk manager

**Đã xong**
- `risk/risk_manager.py` (test viết trước — `tests/test_risk_manager.py`, 105 test, mỗi luật mục 5 một lớp test có ca biên; thử phá từng ngưỡng `>=`/`>` thì test bắt được):
  - `approve(order, state) -> Approved | Rejected(code, reason)` — `RejectCode` cố định để log/thống kê, `reason` tiếng Việt.
  - `check(state) -> [RiskAction]`: `KILL`, `FLATTEN_ALL` (lỗ ngày / giờ flatten), `FLATTEN_SYMBOL` (thiếu stop quá `stop_grace_seconds`), `EMERGENCY_HEDGE` (broker im > `broker_timeout_seconds` khi có vị thế). Risk manager không tự gửi lệnh.
  - `record_fill`, `on_order_update`, `new_day`, `daily_pnl_points`, `kill` / `clear_kill`, `OrderIdFactory` (id ≤ 20 ký tự).
- Luật: `max_contracts` theo net **mọi broker** + lệnh chờ cùng chiều (kịch bản xấu nhất); lỗ ngày gồm lỗ chưa chốt và phí ⇒ khoá đến hết ngày; `max_trades_per_day`; `max_consecutive_losses`; chỉ mở vị thế trong phiên liên tục, sau `no_entry_open_minutes`, trước `last_entry_time`, không vào ngày đáo hạn; flatten từ `flatten_time`; lệnh mở bắt buộc `stop_loss` đúng phía; id trùng / lệnh mở thứ hai khi lệnh đầu còn chờ bị chặn; feed không khoẻ, broker mất kết nối, broker không phải broker chính ⇒ chặn mở; file `KILL` hoặc `/kill`.
- Lệnh **giảm** vị thế (theo net, không theo tag) luôn được duyệt kể cả khi khoá/kill/ngoài giờ — chỉ kiểm id trùng và trần hợp đồng.
- `core/models.py`: `Order.stop_loss`; `AccountState` thêm `trading_day`, `working_orders`, `approved_order_ids`, `last_prices`, `broker_last_seen`, `feed_healthy`, `fees_points_today`, `kill_reason`, `round_trip_points`, `unprotected_since`.
- `config/settings.yaml`: thêm `risk.stop_grace_seconds: 5`. `RiskLimits.from_settings` từ chối chạy khi còn null và kiểm `last_entry_time < flatten_time < atc_start`.
- 227 test.

**Giả định / rủi ro còn mở**
- "Có stop" = lệnh `tag="stop"` ngược chiều mà broker **đã xác nhận** (PENDING/PARTIALLY_FILLED). Chưa biết DNSE/SSI có lệnh điều kiện (stop) cho phái sinh qua API không (❓ P4) — nếu stop do bot tự giữ thì P4 phải quyết cách biểu diễn để luật này vẫn đúng.
- ~~Chuỗi thua tính theo điểm trước phí~~ ⇒ đã đổi sang SAU phí (phí mở + phí đóng) ở golive #11, test `test_11_consecutive_losses_count_fees`; lượt hoà không đổi bộ đếm; đặt lại mỗi ngày (`new_day`). ~~Lượt bị đóng bằng lệnh đối ứng ⇒ tính như hoà~~ ⇒ nay luôn tính là THUA (09/11).
- Thiếu giá đánh dấu cho vị thế đang mở: chặn mở lệnh mới, nhưng `check()` bỏ qua luật lỗ ngày (không tính được) — runner phải cảnh báo khi feed mất giá.
- `AccountState` nằm trong bộ nhớ; P5.1 phải lưu/đối soát khi khởi động lại (mất `approved_order_ids` ⇒ hai lần chạy trong cùng một giây có thể sinh id trùng; InstanceLock giảm rủi ro này).
- Ngày đáo hạn chặn mở vị thế với **mọi** hợp đồng (kể cả F2M sau roll) — thận trọng có chủ ý.
- Chưa kiểm: ký quỹ, biên độ ±7%, bội số bước giá của giá LO (broker sẽ từ chối; có thể thêm khi làm adapter).
- `no_entry_open_minutes` chỉ áp dụng đầu phiên sáng (theo comment settings).

**Người dùng cần làm**
- [ ] Điền `risk.max_daily_loss_points`, `risk.max_trades_per_day`, `risk.max_consecutive_losses`; xem lại `risk.stop_grace_seconds`.

**Bước tiếp theo:** P2.2 (paper broker).

## 2026-11-07 (tối) — P1.1 Ghi chú tài liệu broker

**Đã xong**
- `docs/broker_notes.md`: quy định VN30F sau KRX, DNSE Open API V2 (đọc từ đặc tả OpenAPI + mã nguồn SDK `dnse-tech/dnse-py`), SSI FastConnect V3 (mã nguồn `ssi-sdk` 3.3.2). Mỗi mục ghi nguồn; chỗ chưa chắc đánh ❓.
- Xác minh bảng mã KRX bằng hai nguồn độc lập (MBS, Vietstock) ⇒ `core/contracts.py` đúng; thêm test với mã thật `41I1F6000`, `41I1G9000`, `41I1G4000` và ngày GDCC 17/09/2026.
- `Order.client_order_id` giới hạn 1–20 ký tự (khoá idempotency của SSI).
- CLAUDE.md mục 3 cập nhật cách xác thực mới của DNSE V2 (HMAC + trading-token) và quy tắc refresh token một lần của SSI.
- PROMPTS: thêm **P1.6** tải dữ liệu lịch sử thật (DNSE có API lịch sử khớp lệnh từng tick và OHLC 1 phút).
- 122 test.

**Phát hiện quan trọng**
- DNSE đã chuyển sang Open API V2; tài liệu "trước KRX" (JWT + MQTT) là bản cũ.
- Đặt lệnh DNSE **không có khoá idempotency** ⇒ adapter không được tự retry lệnh đặt.
- Không huỷ được lệnh trong ATO/ATC; MTL phần dư thành LO ở giá khớp ± 1 bước.
- Giá thanh toán cuối = trung bình VN30 30 phút cuối ngày GDCC ⇒ giữ mặc định không giao dịch ngày đáo hạn.

**Người dùng cần làm** (thêm vào danh sách bên dưới)
- [ ] Đăng ký DNSE LightSpeed V2 tại developers.dnse.com.vn (lấy `api_key`/`api_secret`, đăng ký email OTP riêng) và SSI FastConnect V3.
- [ ] Khi có key: xác nhận các mục ❓ ở `docs/broker_notes.md` §4.

**Bước tiếp theo:** P1.2 (feed DNSE) — hoặc P1.6 trước nếu đã có API key, để có dữ liệu thật cho backtest.

## 2026-11-07 — Phiên khởi tạo (P0.1, P0.2, P0.3, P1.0)

**Đã xong**
- Khung repo đúng CLAUDE.md mục 2, `config/settings.yaml` (giá trị chưa biết để `null`), `config/holidays.yaml`.
- `core/models.py`: Tick, Bar, Signal, Order, Fill, Position (frozen; `Position.apply` tính giá vốn, lãi chốt, đảo chiều), AccountState (`net_qty` cộng mọi broker).
- `core/calendar.py`, `core/clock.py`: trạng thái phiên theo settings, FakeClock cho backtest, chuyển múi giờ.
- `core/contracts.py`: mã KRX ↔ VN30FYYMM, đáo hạn lùi theo ngày nghỉ, F1M/F2M/F1Q/F2Q theo ngày, hợp đồng giao dịch sau roll.
- Port từ vnstock-dashboard: `utils/atomic_io.py`, `backtest/validation.py`, `monitoring/telegram.py`.
- `live/instance_lock.py`: `check_allowed_machine` (chặn chéo hai máy) + `InstanceLock` (chặn tiến trình thứ hai, heartbeat, phát hiện bị chiếm khoá).
- `scripts/import_dashboard_bars.py` (cứu bar VN30F), `scripts/check_calendar.py`.
- 120 test, CI GitHub Actions.

**Người dùng cần làm**
- [ ] Chạy `import_dashboard_bars.py` trên máy có `C:\vnstock\data_warehouse` (càng sớm càng tốt — archive tự xoá sau 30 ngày).
- [ ] Điền `fees.*`, `risk.*`, `backtest.initial_capital_vnd`, `live.allowed_machine` (`python -m core.settings`).
- [ ] Bổ sung `config/holidays.yaml` theo thông báo lịch nghỉ 2026–2027 của HOSE/HNX.
- [ ] Đối chiếu giờ phiên phái sinh trong `settings.session` với quy định hiện hành.

**Giả định / rủi ro còn mở**
- Mã KRX năm ≥ 2028 chưa xác minh (`krx_year_verified`); luôn đối chiếu danh sách hợp đồng từ broker lúc khởi động.
- Lịch nghỉ hiện chỉ có ngày lễ cố định + Tết 2026 suy ra từ lịch đáo hạn; ngày đáo hạn 2027 có thể sai nếu trùng ngày nghỉ chưa khai.
- Giá trong bar import: dashboard có thể ghi theo điểm hoặc nghìn-lần; script tự chia 1000 khi > 50.000 và báo số dòng đã chia — kiểm vài ngày đầu bằng mắt.

**Bước tiếp theo:** P1.1 (ghi chú tài liệu DNSE LightSpeed sau KRX + SSI FC Data vào `docs/broker_notes.md`).

## 2026-12-03 — #13 TSMOM đa thị trường: dữ liệu + engine + lịch sử mô tả

- `scripts/import_dukascopy_daily.py`: nến ngày BID/ASK Dukascopy cho 10 thị trường (2003 → 02/12/2026).
  - Năm hiện tại được ghép từ nến giờ/phút (đã kiểm khớp file năm).
  - Thử lại khi gặp 503; nến hỏng nhẹ thì nới high/low, hỏng nặng thì bỏ ngày; báo ngày nhảy > 8σ.
  - Dữ liệu ở `data/ext/dukascopy/` (gitignore).
- `backtest/tsmom.py`: quy tắc đăng ký #13 (MOP 2012), khớp ở giá mở BID/ASK phiên sau, hoa hồng, phí qua đêm, quy đổi
  USD, báo cáo mô tả, `--orders` cho paper (bảo "XEM TRƯỚC" khi chưa tới tín hiệu đầu tiên 31/12/2026).
- **Lịch sử 2004–11/2026 (chỉ mô tả):** ròng CAGR −9,2 %, Sharpe −0,33.
  - Gộp +2,6 %/năm (Sharpe gộp 0,12; sau 2013 chỉ 0,05).
  - Phí qua đêm giả định 9,6 %/năm là phần lớn chi phí.
  - Chi tiết: `research/log.md` (#13), `research/tsmom_history_2026-12.txt`.
- Rủi ro / giả định còn lại:
  - phí qua đêm thật trên TradingView/CFD khác giả định;
  - nến dầu ngày roll chưa xử lý;
  - Brent chỉ có từ 12/2010;
  - **03/12/2026: người dùng quyết DỪNG #13** (vô vọng), không chạy paper.

## 2026-12-03 — CLAUDE.md: cho phép module nhiều ngày (giữ qua đêm)

- Người dùng quyết cho phép giữ VN30F qua đêm. Lõi intraday không đổi (`flatten_time` chỉ áp cho vị thế intraday).
- Thêm mục 5b: ký quỹ thật từ broker, giới hạn lỗ khi chạm biên ±7 %, stop đặt lại mỗi phiên, roll trước đáo hạn,
  sụt giảm khoá module, đối chiếu vị thế khi khởi động lại, phí qua đêm. Mục 6: luật backtest cho tín hiệu theo ngày.
- Live cho nhiều ngày cần người dùng đồng ý riêng. Chưa có code; các khoá `multiday.*` sẽ thêm vào `settings.yaml`
  (giá trị `null`) cùng module đầu tiên.

## 2026-12-03 — Basis VN30F1M theo ngày (đo mô tả)

- `scripts/import_basis_daily.py`: VN30F1M/F2M (Entrade, từ 08/2018) + VN30 (CafeF; Entrade chỉ để đối chiếu).
  Dữ liệu ở `data/ext/basis/`.
- `backtest/basis_study.py`: basis theo năm và theo số phiên tới đáo hạn, AR(1), tỷ lệ basis dương/âm, phần basis
  thu được so với nhiễu chỉ số nếu giữ tới đáo hạn, chênh roll F2M − F1M. Không có lợi suất theo tín hiệu.
- Kết quả: basis TB −1 đến −2 điểm, nửa đời ~2 phiên; chiến lược basis không phòng hộ có Sharpe giới hạn trên ~0,26,
  thấp hơn mức cần để kiểm được (~0,92) ⇒ không đăng ký. Chi tiết: `research/basis_daily_2026-12.md`.
- Rủi ro / giả định:
  - chỉ số trước 05/2020 chỉ có một nguồn;
  - giá trị hợp lý chưa tính bằng lãi suất và cổ tức thật (❓);
  - API Entrade công khai, không có tài liệu, có thể đổi.

## 2026-12-03 — DNSE: đối chiếu tài liệu chính thức mới + thăm dò production (đặt-huỷ lệnh không khớp được, lệnh STOP qua đêm)

- Đọc lại developers.dnse.com.vn (đặc tả OpenAPI nhúng trong trang + hướng dẫn đặt lệnh + changelog tới 01/12/2026),
  ghi `docs/broker_notes.md` §1.2c. Trả lời ❓ lớn: **DNSE CÓ lệnh STOP cho phái sinh qua API, hiệu lực GTD nhiều phiên**
  (theo tài liệu); OCO chỉ DAY. Token 8 giờ ✅✅. Huỷ lúc nghỉ trưa ⇒ `PendingCancel`, gửi Sở lúc 13:00.
- **Sửa adapter `brokers/dnse.py` theo tài liệu** (test viết trước, mỗi test đều đỏ trước khi sửa):
  - danh sách hợp đồng `GET /market/instruments` (đường cũ `/instruments` sẽ 404 ⇒ live từ chối khởi động);
  - sổ lệnh đọc hết các trang `pageIndex`/`pageSize` (trước chỉ trang mặc định ⇒ lệnh mới ở trang sau bị coi nhầm
    "không tới sàn" khi đối soát lệnh không rõ — nguy cơ lệnh mồ côi); `totalRecords` > số đọc ⇒ lỗi;
  - `DoneForDay` là trạng thái kết thúc (lỗi gõ `donefordday` cũ);
  - sửa lệnh phái sinh: không gửi cả giá + KL; không sửa KL lệnh đã khớp một phần; orderId giữ nguyên ⇒ không thêm leg;
  - vị thế `PENDING_CLOSE` tính là còn rủi ro (trước báo lỗi).
- `scripts/dnse_trading_probe.py`:
  - chỉ đọc thêm: `/market/instruments`, `/market/trading-session`, sổ lệnh STOP/OCO, phân trang;
  - `--prod-order-test` (tiền thật): 1 HĐ LO mua GIÁ SÀN → [sửa +0,1] → huỷ ngay → đọc `executions`; chỉ chạy khi
    TRADING_MODE=live + `--live` + phiên liên tục còn ≥ 10 phút + gõ câu xác nhận; lỗi giữa chừng vẫn cố huỷ;
  - `--stop-test` / `--stop-check`: STOP mua kích hoạt ở GIÁ TRẦN, LO ở GIÁ SÀN (kích hoạt cũng không khớp), GTD tới
    14:30 phiên sau ⇒ sáng hôm sau đọc trạng thái (còn `New` = sống qua đêm) rồi huỷ.
  - Công cụ kiểm tay, KHÔNG qua risk_manager (1 HĐ, giá không khớp được, huỷ ngay).
- `python -m pytest -q`: 2074 passed.
- Rủi ro / giả định còn lại: chưa gọi thật ⇒ `api_verified` vẫn `false`. Chờ laptop chạy: chuỗi `orderStatus` production,
  orderId khi sửa, `averagePrice` trên dây, pageIndex 0-based, `/market/instruments` trên dây, STOP qua đêm. Đặt LO lúc
  nghỉ trưa ❓. Hạn mức rate limit theo thời gian ❓. SSI: chưa kiểm lệnh điều kiện. Chuyển stop sang phía DNSE = module
  riêng, cần người dùng đồng ý.

## 04/12/2026 — #13 importer Dukascopy: tải từ tốn

- Laptop chạy `scripts/import_dukascopy_daily.py`: cả 10 mã đều có năm lỗi (timeout lúc kết nối 60 s, `ConnectionResetError
  10054`) ⇒ máy chủ chặn khi tải dồn dập (tuần tự nhưng không nghỉ, mỗi request một kết nối mới, thử lại chỉ 3–12 s).
  Năm tải được đã cache; mã có năm lỗi không ghi parquet (đúng thiết kế).
- Sửa (test viết trước, 4 test đỏ trước khi sửa): nghỉ `--pause` (mặc định 1,5 s) trước mỗi request MẠNG (cache hit không
  nghỉ); một `requests.Session` dùng chung (keep-alive); timeout kết nối 10 s / đọc 60 s; thử lại nghỉ 5/15/30/60 s,
  không nghỉ sau lượt cuối.
- `python -m pytest -q`: 2078 passed.
- Rủi ro / giả định còn lại: chưa biết ngưỡng chặn thật của Dukascopy; nếu vẫn lỗi thì tăng `--pause` (3–5) hoặc chạy
  từng mã. Năm hiện tại tải nến phút từng ngày ⇒ lần đầu chậm (~vài trăm request).

## 04/12/2026 — Hoãn kiểm DNSE bằng tiền thật

- Người dùng chưa muốn chạy `--prod-order-test` / `--stop-test` / `--stop-check` trên tiền thật. Đã lưu đủ các bước vào
  `docs/broker_notes.md` §4 (mục "HOÃN theo người dùng"). `api_verified` giữ `false` ⇒ live DNSE vẫn bị chặn; không ảnh
  hưởng backtest/paper.

## 05/12/2026 — Regime shadow: chỉ số mô tả cho cửa sổ kết luận

- `scripts/score_regime_calls.py`: thêm `persistence` (bám phiên trước: TB xác suất gán cho lớp phiên D-1 so với tỷ lệ
  thực tế D0 = D-1) và `calibration` (4 nhóm xác suất, gộp mọi lớp mọi câu hỏi). Chỉ tính trên cửa sổ kết luận, chỉ in
  khi cửa sổ đủ `min_days` phiên. Mỗi dòng chấm có thêm `prev` (nhãn phiên giao dịch liền trước, nếu có).
- Định nghĩa chốt trước trong `research/regime_shadow.md` §3 + `research/log.md` (05/12/2026). Kết luận, baseline,
  `n_trials`, gói dữ liệu và các nhận định đã ghi không đổi.
- Test viết trước (6 test đỏ trước khi sửa). `python -m pytest -q`: 2084 passed.

## 09/12/2026 — Sàng lọc ý tưởng VN30F nhiều ngày (chỉ đọc + tính lực)

- `research/multiday_ideas_2026-12.md`: cổng lực cho lần thử #14 (z ≈ 2,45): cần Sharpe ≥ 0,85 với 8,3 năm HĐTL, 0,64 với
  VN30 từ 2012, 0,48 với VN-Index từ 2000 (giả lập HĐTL). Phí lật chiều hằng ngày ăn ~0,32 Sharpe; giữ qua đêm thuần ~12 %/năm.
- 10 ý tưởng: ứng viên 1 = dòng tiền khối ngoại → 1–5 phiên sau; ứng viên 2 = đảo chiều qua đêm sau phiên bán tháo
  (nhiễm một phần do đã xem #7); theo dõi = chu kỳ T+2 / giải chấp, quyền chọn VN30; loại 6 ý còn lại.
- Không tính lợi suất theo tín hiệu nào; không phải lần thử, `n_trials` giữ 13. Không đổi code.
- Rủi ro / giả định còn lại: tài liệu Hàn Quốc về khối ngoại không thống nhất; chưa biết lịch sử dữ liệu khối ngoại cổ phiếu
  (nguồn, năm bắt đầu, giờ công bố) ❓; năm VN chuyển sang T+2 ❓. Bước tiếp chờ người dùng chọn: kiểm dữ liệu cho ứng viên 1
  và đếm sự kiện cho ứng viên 2, rồi đăng ký tối đa một ứng viên.

## 09/12/2026 — Kiểm cấu trúc dữ liệu cho hai ứng viên nhiều ngày (chỉ đếm)

- `research/multiday_ideas_2026-12.md` §4. Không xem lợi suất theo tín hiệu; không phải lần thử, `n_trials` giữ 13; không đổi code.
- Ứng viên 1 (khối ngoại):
  - khối ngoại HĐTL chỉ có ~2 năm (SSI giới hạn 730 ngày; CafeF không có) ⇒ không kiểm được bằng lịch sử;
  - khối ngoại cổ phiếu VN30 (CafeF `VN30INDEX`) đủ 02/2012–01/2019 và 08/2021→ nay, thủng 02/2019–07/2021 (Finhay lấp
    từ 28/05/2021) ⇒ ~12,5 năm ⇒ cần Sharpe ≥ 0,69 (lực 80 %: 0,93);
  - CafeF và Finhay lệch 2–12 %, có phiên khác dấu.
- Ứng viên 2 (đảo chiều qua đêm sau bán tháo): VN30 2012–2026 có 328 phiên giảm ≥ 1 × ADR10 (~21/năm); trên F1M từ 08/2018 có
  204 ⇒ đảo chiều qua đêm cần ≥ ~16 bp/lần (lực 80 %: ~20 bp) sau phí.
- Rủi ro / giả định còn lại: dữ liệu CafeF/Finhay/Entrade là API không chính thức; dữ liệu theo mã cổ phiếu CafeF 2019–2020 lỗi
  ❓; F1M Entrade 2020 thiếu ~17 phiên; chỉ số VN30 có 2 dòng hỏng (01/02/2021, 18/12/2025). Chờ người dùng chọn ứng viên.

## 09/12/2026 — Lần thử #14 và #15 (nhiều ngày): cả hai KHÔNG CÓ TÍN HIỆU

- Đăng ký trước (commit 24e9091) ⇒ `n_trials` = 15. Một lần nhìn mỗi lần thử.
- `scripts/import_foreign_flow.py` (CafeF khối ngoại + giá VN30INDEX ⇒ `data/ext/foreign/`), `backtest/foreign_flow.py` (#14).
- `scripts/import_entrade_1m.py` (nến 1 phút VN30F1M theo tháng ⇒ `data/ext/entrade_1m/`), `backtest/selloff_overnight.py` (#15).
- #14: 3.044 khoảng, +3,74 bp/khoảng sau phí, Sharpe 0,50, p 0,039 × 15 = 0,59 ⇒ KHÔNG CÓ TÍN HIỆU (nửa sau Sharpe 0,07).
- #15: 159 sự kiện, −1,11 điểm/lần sau phí (trước phí −0,24), p 0,86 ⇒ KHÔNG CÓ TÍN HIỆU.
- Kết quả: `research/foreign_flow_2026-12.txt`, `research/selloff_overnight_2026-12.txt`, `research/log.md`, `research/multiday_ideas_2026-12.md` §5.
- Test viết trước mỗi module (32 test mới). `python -m pytest -q`: 2116 passed.
- Rủi ro / giả định còn lại:
  - CafeF/Entrade là API không chính thức;
  - #14 dùng chỉ số làm giá trước 2018 (giả lập HĐTL, bỏ basis);
  - nến 1 phút Entrade thủng 03–09/2023 (rỗng 04, 06, 07; tháng 3/5/8/9 thưa) — nằm trong 125 ngày thiếu.
  - `n_trials` 15 áp cho mọi kết luận dương sau này (luật 1); #12 vẫn `--legacy-rules --n-trials 12`.

## 11/12/2026 — Sửa kiểm định dữ liệu cuối ngày (3 lỗi từ báo cáo 01–10/12)

- **Lỗi 1 — chưa từng kiểm biên độ ±% và so OHLC**: `validate_day.run` chỉ có giá tham chiếu khi truyền tay `--ref-price`, bar
  tham chiếu chỉ tìm ở `data/imported/` (không còn). Nay `recorder/reference.py` tự tìm:
  - giá tham chiếu = secdef DNSE `basic_price` (`data/open_interest/<ngày>`, chỉ bản có `source_time` đúng ngày), không có thì
    giá đóng cửa phiên trước từ nến sở (đối chiếu: đóng cửa 10/12 = 1770,0 = `basicPrice` 11/12);
  - bar tham chiếu = `data/imported/<ngày>` nếu có, không thì `data/history/ohlc1m/<HĐ>/<ngày>`;
  - báo cáo JSON ghi thêm `ref_price`, `ref_price_source`, `reference_path`, `incomplete`, `bars_written`.
- **Lỗi 2 — 241 → 346–396 bar/ngày từ 02/12**: không trộn giá (bar gom theo (HĐ, phút)), không thêm ATO/ATC (241 = 150 + 90 +
  bar ATC 14:45 như trước). Nguyên nhân: `recorder.also_record` ghi thêm VN30F2701 và bar của nó được ghi CHUNG vào
  `data/bars/<ngày>.parquet`. Nay `data/bars/<ngày>` chỉ HĐ giao dịch; HĐ ghi thêm ⇒ `data/bars/extra/<ngày>` (bộ đọc bar đọc
  đệ quy ⇒ runner/backtest vẫn thấy). Dòng tóm tắt in tách "241 bar (+105 bar HĐ ghi thêm)".
- **Lỗi 3 — 01/12 mất ~83 phút, hụt 75.425 HĐ**: log cho thấy CẢ tiến trình recorder đứng yên 10:05→11:15:53 và 11:18→12:11
  (không có cả dòng thống kê mỗi phút) ⇒ QuickEdit console (đã ghi trong `monitoring/stall.py`, trước chỉ cảnh báo).
  - chặn nguyên nhân: `utils/win_console.py` tắt QuickEdit + `SetThreadExecutionState` chống ngủ, gọi đầu `main()` của
    `record_today.py` và `live/runner.py`;
  - sửa dữ liệu: recorder hụt (khoảng trống / hụt KL vượt ngưỡng) mà có nến sở ⇒ `data/bars/<ngày>` ghi NGUYÊN NGÀY nến sở
    (`source = history`), không ghép; vấn đề recorder vẫn được báo.
- `scripts/download_today.py` (~15:30, sau tải nến sở + chụp secdef): kiểm định lại các phiên trong cửa sổ tải có `data/raw`
  mà báo cáo còn thiếu giá/bar tham chiếu hoặc còn nến recorder bị hụt (`needs_revalidation`); chỉ sai lệch OHLC / ngoài
  biên độ mới lên Telegram (khoảng trống đã báo lúc 14:46).
- Thử trên bản sao dữ liệu thật: 01/12 ⇒ giá tham chiếu 1761,0, 0 tick ngoài biên độ, 3 sai lệch OHLC (đều ở nến 11:15 —
  phút feed vừa về), `bars/2026-12-01` = 241 nến sở; 02/12 ⇒ 241 phút khớp tham chiếu, 0 sai lệch, 241 + 105 bar tách hai file.
- Review độc lập, đã sửa:
  - secdef chụp buổi tối ngày D đã mang giá của phiên D+1 ⇒ chỉ nhận `source_time` trước giờ đóng cửa; nhiều giá ⇒ bỏ secdef;
  - một ngày lỗi không còn chặn cả vòng kiểm định lại;
  - nến sở ít nến hơn recorder (tải giữa phiên) ⇒ không thay;
  - `download_today` chạy trước `recorder.stop` + 10 phút ⇒ không kiểm định lại hôm nay (recorder còn ghi raw).
- Test viết cùng module: `tests/test_validate_references.py` (26 test). `python -m pytest -q`: 2183 passed.
- Cần chạy lại sau khi cập nhật code: `validate_day.py` cho 01/12 → 10/12 (ghi lại `data/bars`, `data/bars/extra`,
  `data/validation`); file `data/bars/<ngày>` cũ đang gộp hai HĐ.
- Rủi ro / giả định còn lại:
  - giá tham chiếu dự phòng = đóng cửa phiên trước, giả định bằng giá thanh toán của sở (đúng ở 1 ngày đối chiếu);
  - tắt QuickEdit chỉ có tác dụng khi chạy trong cửa sổ console; vẫn nên không bấm vào cửa sổ recorder;
  - ngày đáo hạn / roll: giá tham chiếu tra theo HĐ giao dịch của ngày (`contracts.trading_contract`), chưa thử trên ngày roll thật.

## 16/12/2026 — Recorder: gộp/đọc tick cả ngày hết RAM (MemoryError)
- Sự cố: 15:00 ngày 16/12, `compact_day` (lúc `recorder.close()`) và `validate_day` (`load_ticks`) đều MemoryError trên laptop
  (Python 3.13.5 64-bit, 15,4 GB RAM). Feed KHÔNG chết; 1.504.238 tick trong 3.218 part vẫn còn nguyên trên đĩa.
  - Nguyên nhân: bản cũ dựng một dict Python cho mỗi dòng (`to_pylist`), rồi tập `seen`, rồi sort Python ⇒ ≈ 1 KB/tick.
  - Tái hiện với ngày giả 1,5 triệu tick / 3.218 part: gộp +1,95 GB, nạp +1,7 GB, kiểm định +1,7 GB.
  - Lúc 15:00 máy chỉ còn < 2 GB bộ nhớ cam kết trống ⇒ ứng dụng khác (hoặc chính recorder) đang chiếm phần lớn RAM.
- Sửa `recorder/tick_recorder.py`:
  - `_read_table`: đọc mọi file thành bảng Arrow. Khử trùng (session, rx_seq), bản thấy TRƯỚC thắng, và sắp
    (ts, recv_ts, session, rx_seq) bằng numpy `lexsort`, `session` đổi thành mã nguyên cùng thứ tự.
  - Khoá có null (file lạ) ⇒ đường lui thuần Arrow (`group_by` + `sort_indices`).
  - `compact_day` ghi thẳng bảng, không qua đối tượng Python.
  - `load_ticks(day_dir, symbol=None)`: lọc HĐ trên bảng trước khi dựng Tick. Dựng theo lô 65.536 dòng; cột ít giá trị
    (symbol, source, giá, KL) dùng chung một đối tượng cho mỗi giá trị (≈ −25 % RAM/Tick).
  - Có `assert` thứ tự trường Tick khớp `_TICK_FIELDS`. Thêm `day_symbols()`.
- Đo lại cùng dữ liệu giả (peak RSS tăng thêm):

  | Bước | Trước | Sau | Thời gian |
  |---|---|---|---|
  | Gộp | 1,95 GB | 0,66 GB | 18 s → 6,5 s |
  | Nạp | 1,7 GB | 0,72 GB | |
  | Kiểm định | 1,7 GB | 0,74–0,76 GB | |

  File gộp 1,5 triệu dòng giống hệt bản cũ từng dòng.
- `monitoring/procmem.py` (mới, không thêm thư viện): RAM tiến trình + RAM/commit còn trống của máy.
  - Windows: ctypes `K32GetProcessMemoryInfo` / `GlobalMemoryStatusEx`; Linux: `resource` + `/proc`.
  - Lỗi ⇒ `{}`, không bao giờ văng.
  - `record_today.py` ghi "bộ nhớ trước khi gộp: …" và thêm bộ nhớ vào dòng `recorder: {...}` cuối ngày ⇒ biết recorder có tự
    phình trong ngày không.
- Test viết trước:
  - `tests/test_recorder_memory.py` (11): y hệt thuật toán cũ trên dữ liệu lộn xộn (bản gộp + part chồng lấn, ts trùng,
    None, khoá trùng khác nội dung); lọc HĐ; RAM Python/dòng; hai đường numpy/Arrow cho cùng kết quả; khoá null không sập.
  - `tests/test_procmem.py` (3).
  - `python -m pytest`: 2241 passed.
- Cần làm trên laptop: pull, gộp lại và kiểm định lại 16/12 (cả hai idempotent).
- Rủi ro / giả định còn lại:
  - kiểm định vẫn dựng Tick cho cả ngày (≈ 230 B/tick + bảng Arrow) — ngày 3 triệu tick ≈ 1,5 GB;
  - nếu máy vẫn cạn RAM lúc 15:00 thì phải tìm ứng dụng đang chiếm (xem dòng bộ nhớ trong log).
- Bổ sung cùng ngày: laptop có paged pool nhân **26,6 GB**, non-paged 2,5 GB, commit 44,2/46,7 GB, RAM trống ~0,9 GB
  ⇒ driver hoặc tiến trình rò rỉ handle, không phải recorder. `procmem` (Windows) thêm `kernel_paged_mb`, `kernel_nonpaged_mb`,
  `sys_commit_mb`, `sys_commit_limit_mb`, `sys_handles`, `proc_handles` vào log cuối ngày để theo dõi rò rỉ theo ngày.
  Đã chạy thật trên laptop: số liệu khớp `Win32_PerfFormattedData_PerfOS_Memory`. Gộp lại 16/12 trên laptop (commit trống
  ~2,5 GB): 1.504.238 dòng, không lỗi. Trước khi live: tìm thủ phạm (số handle theo tiến trình / poolmon) — máy cạn commit làm
  tiến trình bot khựng hoặc MemoryError giữa phiên.
- 16/12 15:30 "sao lưu lỗi: FileNotFoundError [WinError 3]": Google Drive for desktop trên laptop hỏng/không mở lại được
  (rất có thể do máy cạn commit) ⇒ ổ G: mất ⇒ `shutil.disk_usage("G:\\")` báo lỗi khó hiểu. `utils/backup.py` nay kiểm ổ đích
  trước và báo rõ "ổ đích G:\ không có — Google Drive for desktop chưa chạy…" (test `test_missing_destination_drive_is_reported_clearly`).
  Không chép gì khi ổ mất; lần chạy sau chép bù. `python -m pytest`: 2242 passed.
- Mốc sau khởi động lại laptop (16/12 tối): paged pool 856 MB, non-paged 764 MB, commit 10,5/31,6 GB, RAM trống 5,6 GB,
  135.718 handle. Trước khởi động lại (máy chạy từ 02/12, 14 ngày): paged 26,6 GB ⇒ rò rỉ ≈ 1,8 GB/ngày. Sao lưu bù sang
  Google Drive: OK. Theo dõi dòng "bộ nhớ trước khi gộp" trong log recorder mỗi ngày để đo tốc độ rò rỉ.

## 18/12/2026 — OI: HĐ mới niêm yết chưa có OI không còn báo lỗi; theo dõi bộ nhớ 17/12

- Telegram 08:15 18/12 "OI lỗi: 41I1H2000 (VN30F2702): SecdefShapeError: openInterestQuantity không hợp lệ: None":
  VN30F2702 niêm yết phiên đầu (sau đáo hạn F2612), chưa giao dịch phiên nào ⇒ secdef chưa có OI. Sẽ lặp lại mỗi tháng.
  `recorder/open_interest.snapshot`: HĐ không niêm yết ở phiên liền trước + secdef đúng khuôn, đúng mã, chỉ thiếu OI
  ⇒ bỏ qua có log, không báo lỗi. HĐ cũ thiếu OI hoặc HĐ mới sai khuôn vẫn là lỗi. Test `tests/test_open_interest.py` (+3).
  `python -m pytest`: 2246 passed.
- Cùng tin: "OI phiên 2026-12-17 thiếu 41I1GC000". Kiểm trên laptop: task 15:30 ngày 17/12 chạy OK (mã 0) nhưng secdef cả
  4 HĐ vẫn `time` 08:00 (ngày đáo hạn DNSE cập nhật muộn); gọi tay secdef F2612 sáng 18/12 ⇒ `time` 2026-12-17 16:14:08,
  `openInterestQuantity` = None (đã thanh toán) ⇒ OI cuối phiên đáo hạn của HĐ đáo hạn KHÔNG chụp được. HĐ khác có đủ nhờ
  bản 08:00 sáng 18/12 (F2701 9.495 → 19.350 do roll). `open_interest.expected_symbols(session)` = HĐ niêm yết trừ HĐ đáo
  hạn đúng phiên đó; `record_oi` dùng nó cho `check_session`. Test +2. `python -m pytest`: 2248 passed.
- Recorder 17/12 (code gộp mới): 1.293.533 dòng, 3.229 part, gộp xong 19 s, kiểm định sạch (0 khoảng trống, 241 bar
  F2701 + 241 bar F2612 ghi thêm). Bộ nhớ: tiến trình đỉnh commit 1.128 MB; paged pool 922 MB (mốc sau khởi động lại 856)
  ⇒ chưa thấy rò rỉ nhân; nhưng commit toàn máy 25,9/31,6 GB, RAM trống 1,0–1,5 GB do ứng dụng thường (không phải nhân).

## 22/12/2026 — Runner: Telegram treo làm risk tưởng broker chết ⇒ đóng vị thế paper sau 42 s (sự cố 21/12)

**Diễn biến 21/12 (log `bot_2026-12-21.jsonl` trên laptop):** máy khởi động lại ⇒ runner/recorder chạy từ 09:02.
13:01:00 chiến lược #3 vào SHORT 1 @1727,4, stop 1734,5 đặt ngay. 13:01:29→13:01:39 `getUpdates` Telegram treo 10 s
(ConnectTimeout) NGAY TRONG `step()`, giữa lần ping broker đầu vòng và `risk.check` ⇒ "Broker 'dnse' mất kết nối
(10,0 s > 10 s) khi đang có vị thế" ⇒ EMERGENCY_HEDGE (paper không có broker dự phòng ⇒ đóng hết) ⇒ huỷ stop, "broker
mất kết nối ⇒ không gửi flatten" ⇒ vòng sau "Net −1 không có stop/kế hoạch ⇒ đóng" ⇒ MTL @1728,6, lỗ −166.700 VNĐ.
Broker không hề chết: báo động giả do chính bot chậm. Không tin Telegram nào nói lý do (chỉ ghi log).

**Sửa (`live/runner.py`, mới `live/telegram_io.py`, +14 test):**
- `TelegramIO`: gửi tin và đọc lệnh Telegram ở tác vụ nền (luồng phụ); `notify()` chỉ xếp hàng, `fetch_commands()`
  trả lệnh đã đọc sẵn ⇒ vòng giao dịch không bao giờ chờ mạng Telegram. Hàng đợi có trần (bỏ tin cũ nhất). Tác vụ chạy
  suốt đời runner, kể cả lúc `startup()` chờ /otp (`_run_with_telegram`); thoát ⇒ gửi nốt hàng đợi (báo cáo cuối ngày)
  trong 20 s. Lỗi sau khi vòng sự kiện đã đóng ⇒ gửi thẳng.
- Phòng thủ thêm: vòng chạy quá `reping_after_s` (1 s) ⇒ ping broker lại ngay trước `risk.check`; ping thất bại thì
  giữ mốc cũ (broker chết thật vẫn kích hoạt khẩn cấp — có test).
- Risk ép hành động (FLATTEN_ALL / FLATTEN_SYMBOL / KILL / EMERGENCY_HEDGE) và "broker chết lúc cần đóng" ⇒ Telegram
  🚨 kèm lý do + vào báo cáo cuối ngày; cùng nội dung (bỏ số giây) chỉ báo lại sau 60 s.

**Các cảnh báo khác ngày 21/12 — không cần sửa:** "Nạp lại nến hôm nay chưa đủ" (09:02:46, recorder mới chạy từ
09:02:35 nên chưa có nến 09:00–09:01; #3 dùng mở nến 09:02 = 1743,1 thay cho 09:00 — vẫn trong cửa sổ 5 phút, m = −15,6
≫ ngưỡng 5,8 nên quyết định không đổi). Khoảng trống 155 s của recorder = 09:00:00→09:02:35 (khởi động muộn). Hai sai
lệch OHLC đều ở nến 09:02 (recorder bắt đầu giữa nến). `data/bars/2026-12-21.parquet` đã dùng nến sở (241 nến `history`).

**Rủi ro/giả định còn lại:**
- Khi broker thật sự mất kết nối mà KHÔNG có broker dự phòng, quy trình khẩn cấp huỷ stop rồi đóng khi broker sống lại
  (đúng thiết kế mục 3/5). Báo động giả kiểu 21/12 giờ đã được chặn, nhưng `broker_timeout_seconds` = 10 s vẫn chặt;
  chưa đổi (đổi = quyết định của người dùng).
- Luồng phụ đang treo ở Telegram lúc thoát có thể giữ tiến trình thêm tới thời hạn request (`asyncio.run` chờ executor).
- Lệnh /kill qua Telegram trễ tối đa ~3 s + thời gian request (trước đây cũng vậy); file `KILL` không phụ thuộc mạng.
