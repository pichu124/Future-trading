# Phòng thi: chấm mỗi ý trong ngày đúng một lần

Luật đã duyệt: CLAUDE.md mục 6b; con số đầy đủ ở `research/log.md`, mục 23/12/2026. Code: `backtest/exam/` và `backtest/fence.py`.

Ý nào thi xong cũng chỉ nhận một chữ, **ĐẠT** hoặc **KHÔNG**. ĐẠT cần đủ ba điều: lãi ròng khó có thể là may rủi (p < 0,00128) tính từ 2020 hoặc từ 2022, lãi
ròng từ 2022 dương, và có lệnh ở ít nhất 28 % số phiên. Nến phòng thi (Entrade 1 phút, tới hết 21/07/2025) chỉ được mở sau khi khoá của ý
đã nằm trên GitHub, nên không máy nào thi lại được ý đó.

## Ai làm gì

| Việc | Ai | Ở đâu |
|---|---|---|
| Nghĩ ý, thử ở sân tập (`docs/san_tap.md`), viết `strategy/<tên>.py` | AI | phiên AI |
| Đăng ký (`register`) | bạn gõ lệnh AI đưa | nên là **máy sẽ thi**: lúc thi máy đo lại sân tập, nến khác lúc đăng ký thì phải đăng ký lại |
| Đọc hồ sơ, đọc code của ý, duyệt | **bạn** | trong chat |
| Ghi lời duyệt (`approve`), commit, push | AI | phiên AI |
| Thi (`run`) | **bạn** | **chỉ trên máy của bạn**: phiên AI trên cloud không đẩy được tag |

## Chuẩn bị một lần trên máy sẽ thi

Chạy trong thư mục Future-trading, đã bật `.venv`.

1. Tải nến, một lần là đủ cho mọi ý (F1M đã có thì chỉ tải thêm tháng mới; F2M cần để đo chênh giá lúc đổi hợp đồng). Máy nào đặt `paths.data_dir`
   khác `data` thì thêm `--out <thư mục đó>/ext/entrade_1m` vào cả hai lệnh:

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

3. Nên làm trên GitHub: Settings → Rules → Rulesets → New tag ruleset, Enforcement status chọn **Active**, tên tag `exam/**` và `exam-result/**`, bật
   **Restrict deletions**, **Restrict updates**, **Block force pushes**; đừng bật Restrict creations, để trống danh sách được bỏ qua. Nhờ vậy không ai xoá hay
   ghi đè được khoá, kể cả lỡ tay. Kho riêng tư (private) cần gói trả tiền mới có mục này.

4. Bản kê nến (chỉ hash và số đếm), làm một lần duy nhất trước ý đầu tiên, rồi commit và push file `research/exam/bars_manifest.json`. Máy thi thứ hai
   thì bỏ qua bước này:

```bash
python -m backtest.exam bars manifest
```

   Kho đủ thì lệnh in đúng các số này: 1321 phiên có nến, thiếu 129 phiên, quãng thiếu dài nhất 64 phiên, 70 lần đổi hợp đồng, đo được 64 lần. 129 phiên đó
   (phần lớn 03–09/2023) nguồn không có, tải lại cũng vậy. Ra số khác thì hỏi AI trước khi commit.

   Làm xong thì chép thư mục `data/ext/entrade_1m` ra một nơi khác (ổ ngoài chẳng hạn): kho mất hay hỏng về sau thì chép lại từ đó. Tải lại từ Entrade
   chưa chắc ra đúng từng con số cũ, mà nến khác bản kê thì không thi được. Từ đây muốn tải tháng mới thì thêm `--start 2025-08-01` để script không đụng tới
   các tháng của phòng thi.

5. Đối chiếu kho nến với bản kê, trên **máy sẽ thi**. Kho có đổi thì phải chạy lại; quên thì lệnh thi tự nhắc:

```bash
python -m backtest.exam bars check
```

6. **Đã xong 25/12/2026** (`measured` và 0.05), không phải chạy lại. Hai ô `exam.fill_cost` và `exam.stop_fill` trong `config/settings.yaml` phải được điền **sau kiểm toán chi phí lần 2**, trước ý đầu tiên. Lệnh kiểm toán chạy trên
   laptop, nơi có tick recorder đã ghi. Chạy **sau 15:00** (phiên hôm nay mới được tính, và lệnh không tranh bộ nhớ với bot), mất khoảng vài phút. Lấy code mới trước:

```bash
git pull --rebase
```

```bash
python -m backtest.cost_audit
```

   Báo `không có phiên nào dùng được` là vì tick nằm ở thư mục khác. Chỉ rõ thư mục đó, ví dụ:

```bash
python -m backtest.cost_audit --raw D:\Future-trading\data\raw
```

   - Mỗi phiên từ 28/11/2026 có một dòng, kể cả phiên bị bỏ (ngày đáo hạn 17/12, recorder thiếu…). Bị bỏ vài phiên là bình thường; cần ít nhất 10 phiên dùng được.
   - Đủ thì lệnh in hai dòng phải điền và ghi nguyên văn ra file `kiem_toan_chi_phi_lan_2.txt` cạnh thư mục `raw`. **Lần đầu ra được hai dòng là lần dùng**: chạy lại thì
     lệnh chỉ in lại file đó. Chưa đủ thì nó nói thiếu gì, và lần sau chạy lại bình thường.
   - Đừng thêm cờ nào khác ngoài `--raw`: đổi khoảng ngày, nguồn, độ trễ hay số giây chờ thì lệnh coi là chạy thử, in số nhưng không cho hai dòng.
   - Gửi file đó cho AI. AI ghi vào `research/log.md` trước, rồi tự sửa `config/settings.yaml` và đẩy lên. Bạn không phải sửa gì.

   Hai ô còn trống thì `register` và `try` từ chối chạy. Điền rồi thì giữ nguyên cho mọi ý: hai ô này hoặc các con số của luật chấm mà khác lúc ý cũ được khoá thì máy từ
   chối ý mới. Đổi chỗ khác của máy chấm (code, giới hạn rủi ro trong cấu hình) thì máy không từ chối, nhưng nói rõ đã đổi gì và ghi vào hồ sơ để bạn biết trước khi duyệt.

## Một ý, từ đầu tới cuối

**Lấy file về.** AI viết xong `strategy/<tên>.py` thì đẩy lên GitHub và nói rõ tên nhánh. Trên máy sẽ thi:

```bash
git fetch
```

```bash
git switch <nhánh AI nêu>
```

```bash
git pull --rebase
```

**Đăng ký.** Máy soát code, thử xem ý có nhìn trước hay nhớ mức giá cũ không, đo lãi ròng và số lệnh ở sân tập, so với các ý khác. Mất vài phút:

```bash
python -m backtest.exam register 001 --strategy strategy.ten_file:TenLop --title "…" --kind "…" --reason "…" --source "…" --vn-data no --since-2023 no
```

Hai câu cuối phải trả lời thật, vì máy không tự biết: nguồn của ý đã dùng dữ liệu Việt Nam 2018–2025 chưa (`--vn-data`), và lý do của ý có phải chỉ đúng từ 2023
không (`--since-2023`). Trả lời `yes` ở một câu thì ý không vào phòng thi mà đi thẳng bước chạy thử trên phiên mới: chấm nó trên chính dữ liệu đã sinh ra nó thì
chữ ĐẠT không còn nghĩa gì. Ý loại này vẫn đăng ký, vẫn cần bạn duyệt và vẫn trừ một lượt trong quỹ 24 ý như mọi ý; khác ở chỗ không có lệnh `run`, và ở bước chạy thử
nó phải đạt mức chặt hơn 39 lần (`docs/chay_thu.md`).

Đưa hai file máy vừa ghi lên GitHub: `research/exam/ideas/001.json` và `research/exam/yard_log.jsonl`. Sổ sau có một dòng cho mỗi lần đo ở sân tập, nên ý bị từ chối
cũng phải commit nó; bỏ quên thì `git switch` lần sau có thể bị chặn.

```bash
git add research/exam
```

```bash
git commit -m "Đăng ký ý 001"
```

```bash
git push
```

**Duyệt.** Bạn đọc hồ sơ `001.json` và file code của ý, rồi trả lời duyệt hoặc không. Khi xin duyệt, AI phải nói đã thử bao nhiêu ý, bao nhiêu kiểu ở sân tập
(sổ `yard_log.jsonl` ghi mọi lần đo), và nhắc lại mọi dòng "Phải nói với người duyệt" mà máy in ra.

| Trong hồ sơ | Nghĩa là |
|---|---|
| `reason`, `source`, `answers` | vì sao ý có thể đúng, lấy từ đâu, hai câu trả lời ở trên |
| `yard.net_adr` | **tổng** lãi ròng cả sân tập, tính bằng số lần biên độ ngày trung bình |
| `yard.per_day` | số lệnh mỗi phiên |
| `yard.busy` | tỉ lệ phiên có lệnh; dưới 0,28 thì máy từ chối, dưới khoảng 0,35 thì ý tốt cũng dễ KHÔNG chỉ vì thiếu ngày có lệnh |
| `yard.false_alarm` | kiểu lãi lỗ này được ĐẠT oan nhiều gấp mấy lần mức định; máy nhận tới 1,5. Ý không vào phòng thi thì xem `yard.false_alarm_new`: đo theo ba lần nhìn của bước chạy thử |
| `measured` | luật này đã đo ở sân tập mấy lần, kể cả dưới tên, số ý hay tham số khác; càng nhiều lần thì con số trên càng ít giá trị |
| `tried` | tính tới lúc đăng ký, sân tập đã đo tất cả bao nhiêu lần, bao nhiêu luật, bao nhiêu kiểu. Chọn ra ý đẹp nhất trong rất nhiều ý thì số đẹp cũng chẳng nói gì |
| `off_template` | để trống là ý chạy qua khuôn vào/ra chung mà bạn đã duyệt (`docs/san_tap.md`). Có chữ thì ý tự viết cách vào, ra hoặc stop: phải đọc cả phần đó |
| `alike` | phần lệnh trùng với một ý khác |
| `ruler` | máy chấm hoặc kho nến đã đổi gì so với ý trước |

Số ở sân tập không phải bằng chứng: AI đã nhìn đoạn đó khi viết ý.

Duyệt là đã trừ một lượt trong quỹ. Đã duyệt mà thôi không thi nữa thì đăng ký ý sau bằng đúng số đó, để không mất thêm lượt. AI chép nguyên lời bạn, commit
và push:

```bash
python -m backtest.exam approve 001 --words "…"
```

**Thi.** Trên máy sẽ thi, còn trống khoảng 1,5 GB RAM, và đừng để máy ngủ. Nếu là máy đang chạy bot thì chờ ngoài giờ giao dịch, vì máy sẽ bận:

```bash
git pull --rebase
```

```bash
python -m backtest.exam run 001
```

Máy đọc lại tên ý và lời duyệt trước: không phải ý bạn vừa duyệt thì bấm Ctrl+C. Sau đó máy diễn tập trên nến giả và đo lại sân tập, khoá trên GitHub, chấm,
rồi in một chữ. Chấm xong sớm máy vẫn đợi đủ khung giờ nó báo (từ 10 phút trở lên): xong nhanh hay chậm cũng làm lộ ý trượt vì sao. Vì thế trong lúc đợi cũng
đừng xem tiến trình hay mức dùng CPU. Cả lượt thường 15–20 phút, máy chậm thì lâu hơn.

**Sau khi có chữ.**
- **ĐẠT** chưa phải là được bỏ tiền thật. Bạn mở báo cáo xem một mình và chỉ nói với AI đúng một câu "ý 001 ĐẠT". Tiếp theo là chạy thử trên phiên mới
  (`docs/chay_thu.md`, phiên AI lo mỗi thứ Bảy), rồi paper, rồi bạn quyết định. Ngay hôm đó nên gõ `python -m backtest.exam forward` để máy bắt đầu đếm phiên: đợi
  tới thứ Bảy là mất các phiên trong tuần.
- **KHÔNG** thì bỏ ý đó. Không hỏi vì sao trượt, không sửa rồi thi lại.

Xem trạng thái mọi ý và kiểm khoá còn nguyên:

```bash
python -m backtest.exam list
```

## Viết code cho ý

Ý thường chỉ gồm một hàm tín hiệu và bốn số, chạy qua khuôn vào/ra chung mà bạn duyệt một lần: xem `docs/san_tap.md`. Ý cần cách vào, ra riêng thì vẫn đăng ký được, nhưng
máy sẽ nói rõ với người duyệt. Các điều dưới đây áp dụng cho cả hai loại.

- **Ngày mà ý thấy là ngày giả:** mọi ngày bị dời đi cùng một số tuần, mã hợp đồng luôn là `VN30F`. Giờ trong ngày, thứ trong tuần và khoảng cách giữa các ngày thì
  đúng như thật. Nhờ vậy ý không thể thuộc lòng "ngày 16/11/2022 thì mua". Đổi lại, ý theo ngày trong tháng, theo tháng hay theo tuần đáo hạn không thi được ở đây
  (loại đó vốn cũng không đủ 0,56 lệnh/phiên).
- **Mỗi sáng ý được nạp lại từ đầu**, không nhớ được gì của hôm trước; gắn dữ liệu vào thư viện hay lớp dùng chung để nhớ qua đêm thì sáng sau máy báo lỗi. Cần các
  phiên trước thì khai `history_days` (tối đa 60) rồi đọc `ctx.history`. Phiên nào lịch sử chưa đủ số phiên đã khai thì ý không được hỏi: đầu mỗi đoạn sân tập, và trong
  kỳ thi là quãng sau chỗ thiếu dữ liệu 04–09/2023. Khai vừa đủ dùng thôi, vì xin 60 phiên thì mất khoảng 60 phiên thi ở quãng đó. ADR và các số khác lấy từ lịch sử
  thì tính một lần mỗi sáng: tính lại ở từng nến trên 60 phiên lịch sử thì diễn tập quá 30 phút và bị từ chối.
- **Mỗi lệnh đúng 1 hợp đồng.** Đặt 2 thì lệnh vào nào cũng bị từ chối. Khối lượng trong nến luôn là 0.
- **Mọi con số nằm trong file của ý**, không đọc từ `config/settings.yaml` và không có `from_settings`: người duyệt thấy đủ, và bot live chạy đúng những con số đã thi.
- **Tối đa 60 con số và chữ**, cộng cả các file `strategy/` mà ý import; cứ 4 chữ số hoặc 4 ký tự tính là 1, bảng viết bằng tên hay `True`/`False` thì mỗi ô là 1, và
  một lệnh gọi có hơn 9 đối số cũng tính như một dòng bảng. `strategy/indicators.py` tốn 9, `strategy/signals.py` tốn 19, khuôn `strategy/template.py` tốn 23 và kéo theo
  `indicators.py`. Các chiến lược cũ thì không import được (chúng đọc số từ `settings.yaml`): cần hàm nào thì chép hàm đó sang. Một câu lệnh không quá 100 tên và số, một lớp
  không quá 60 dòng khai báo, một hàm không quá 60 tham số.
- **Trường của mình đừng đặt tên `day`, `month`, `year`**: máy hay tưởng đó là đọc ngày của nến. Đặt `ngay`, `thang` thì không vướng.
- **Thư viện:** `math`, `bisect`, `itertools`, `strategy/`, và vài tên của `typing`, `statistics`, `enum`, `collections`, `dataclasses`, `datetime`, `core.models`. Không có
  numpy hay pandas. Import thứ khác thì lời từ chối nói rõ được lấy gì. Mọi import nằm ở đầu file.
- **Ý này không import file của ý khác**, và `strategy/__init__.py` để trống: máy coi hai ý như vậy là cùng một luật nên chỉ một ý được thi. Hàm nào cần dùng lại thì
  chép sang. Hai ý chỉ khác nhau ở tên hàm gọi từ `strategy/signals.py` cũng bị coi là cùng một luật: chép hàm đó vào file của ý.
- Ngưỡng viết theo ADR, giờ hoặc phút, không theo mức giá.

## Khi có trục trặc

Chưa thấy dòng "Đã khoá ý …" thì gần như chắc chắn chưa mất lượt. Trường hợp duy nhất khó nói là mạng đứt đúng lúc đẩy khoá; gõ lại trên chính máy đó là biết.
Tắt máy, mất điện hay Ctrl+C lúc nào cũng được: gõ lại đúng lệnh cũ, kết quả không đổi.

| Máy nói | Nghĩa là | Làm gì |
|---|---|---|
| lời từ chối khác các dòng dưới | thiếu một điều kiện | sửa đúng điều nó nêu, gõ lại |
| `chưa có strategy/….py trong commit hiện tại` | chưa lấy file AI viết về máy này | `git fetch`, `git switch <nhánh AI nêu>`, `git pull --rebase` |
| `trên GitHub có hồ sơ ý …`, `có lời duyệt của chính bản này`, `có bản mới hơn của ý …` | bản đăng ký hoặc duyệt sau cùng nằm ở nhánh nó nêu | gõ `git switch …` và `git pull --rebase` như lời báo, rồi gõ lại. Vẫn muốn thi bản ở đây thì bảo AI đăng ký lại bản này (miễn phí), rồi bạn duyệt lại |
| `có bản khác của ý …, mà bản ở đây chưa biết` | hai nơi cùng dùng một số mà chưa thấy bản của nhau, hoặc bản kia được duyệt sau lúc đăng ký bản ở đây | chọn một bản; ở nhánh của bản đó đăng ký lại (miễn phí) rồi duyệt. Hai ý khác nhau thì một ý đổi sang số chưa dùng |
| `invalid reference` khi gõ `git switch` | thư mục trên máy này chỉ theo dõi một nhánh | `git remote set-branches origin "*"`, `git fetch`, rồi gõ lại |
| `Need to specify how to reconcile divergent branches` | máy này và GitHub cùng có commit mới, mà gõ `git pull` trơn | `git pull --rebase`, rồi `git push` |
| `Please tell me who you are` khi gõ `git commit` | máy này chưa khai tên cho git | `git config user.name "pichu124"`, `git config user.email "pichu124@users.noreply.github.com"`, rồi commit lại. Đừng khai email thật: ai xem được repo cũng đọc được nó |
| `git đang rebase dở`, `git đang merge dở` | lần `git pull` trước bị xung đột, chưa làm xong | nhờ AI gỡ, hoặc gõ lệnh `--abort` nó nêu để quay về như trước khi `git pull` |
| `commit hiện tại chưa có trên GitHub` | máy này có commit chưa đẩy | gõ lệnh `git push` nó nêu; bị từ chối thì `git pull --rebase`, rồi `git push` |
| `chưa đối chiếu với bản kê trên máy này` | chưa chạy `bars check`, hoặc kho nến đổi từ lần chạy trước | `python -m backtest.exam bars check` rồi gõ lại |
| `kho nến tải dở`, `Nến khác bản kê` | file tháng nó nêu thiếu hoặc khác nến | xoá đúng các file đó, gõ đúng lệnh tải nó nêu; vẫn vậy thì chép kho từ bản lưu lúc lập bản kê |
| `kho chỉ có … phiên`, `kho nến sân tập thiếu` | tải hụt vài phiên | xoá file các tháng nó nêu rồi chạy lại lệnh tải (07/2020, 03–09/2023 và 03/2024 thì nguồn vốn thiếu, để yên). Vẫn hụt thì báo AI |
| `đã có …bars_manifest.json và nó khác kho này` | bản kê chỉ lập một lần | chạy `bars check`, làm theo lời nó |
| `không có dòng nào chứa … của ý đã khoá` | dòng lần thử của một ý đã khoá bị sửa chữ, hoặc còn nằm ở nhánh khác | làm theo lời báo (AI làm) |
| `khác bản đăng ký` | code, cấu hình, lịch nghỉ hoặc bản kê nến đã đổi sau khi đăng ký | bảo AI đăng ký lại, rồi bạn duyệt lại; không tốn lượt |
| `đã hết quỹ 24 ý` | 24 lượt đã dùng hết, kể cả lượt ở các nhánh chưa gộp về | không thi thêm ý mới. Hai nhánh cùng xin lượt cuối thì bạn chọn một ý, AI gỡ hồ sơ và dòng lần thử của ý kia ở mọi nhánh đang có nó |
| `có … dòng lần thử của ý …, mỗi dòng trừ một lượt` | hai nhánh cùng ghi lời duyệt của một ý rồi gộp lại | nhờ AI xoá dòng thừa trong `research/log.md`, commit, push |
| `chung một file luật` | ý này import file chính của một ý chưa có chữ, hoặc ngược lại, hoặc hai ý chỉ khác tên và số; ý nào có chữ trước thì ý kia mất lượt | cùng một luật thì chọn giữ một số rồi làm theo lời báo. Hai luật khác nhau thì chép hàm dùng chung vào file riêng của từng ý |
| `bị hỏng, có thể vì gộp nhánh còn dở` | file nó nêu còn dấu xung đột của git | nhờ AI sửa hoặc xoá đúng file đó, ở đúng nhánh nó nêu; riêng `bars_manifest.json` thì nhờ AI lấy lại bản lành gần nhất trong lịch sử git |
| `gõ sai ở dòng …, hoặc còn dấu gộp nhánh` | file cấu hình nó nêu viết sai, hay gặp nhất là thiếu dấu cách sau dấu hai chấm | sửa dòng đó, commit, push, gõ lại |
| `không phải một ngày viết kiểu 2027-02-08` | trong `config/holidays.yaml` có ngày gõ sai (`2027-2-8`, `08/02/2027`, 30 tháng 2) | sửa ngày đó thành năm-tháng-ngày đủ hai chữ số, commit, push, gõ lại |
| `là cùng một luật với ý …` | luật này đã thi, chỉ khác tên, số hoặc vỏ | không thi lại được; khác thật thì viết phần khác đó vào file chính của ý |
| `nến sân tập trên máy này khác lúc đăng ký`, `đo lại ở sân tập ra khác hồ sơ` | hồ sơ được đo trên nến khác | đăng ký và duyệt lại trên máy này, không tốn lượt |
| `sẽ chạy thay module cùng tên` | có file lạ ở gốc repo hoặc trong thư mục code | dời file đó đi chỗ khác |
| `diễn tập: …`, `có ít lần thử hơn lúc khoá ý …`, `không phải do phòng thi tạo` | code của ý, sổ lần thử hoặc tag có chỗ lạ; chưa mất lượt | dán nguyên câu đó vào phiên AI |
| `chưa đẩy được tag`, `không đọc được tag trên GitHub` | mạng hoặc đăng nhập | kiểm mạng, đăng nhập, gõ lại **trên chính máy đó** |
| `chưa chấm xong` | đã khoá, chưa có kết quả; không phải KHÔNG | làm theo lời báo rồi gõ lại đúng lệnh cũ |
| `đã khoá trên Python …` | máy đã đổi bản Python sau khi khoá | cài đúng bản đó rồi gõ lại |
| `đã được mở ở nơi khác`, `do máy … nhận, không phải máy này` | máy kia đã khoá | thi tiếp ở máy kia; máy kia hỏng hẳn, mất thư mục `state` hoặc đã đổi tên thì thêm `--take-over` |
| `đã khoá cho một hồ sơ KHÁC` | số này đã khoá cho bản mà lời báo nêu tên | bản đó chưa có chữ thì gõ lệnh `git checkout …` nó nêu rồi gõ lại lệnh thi để chấm nốt. Bản ở đây muốn thi thì đăng ký bằng số chưa dùng |
| `Đây không phải chữ KHÔNG` | máy chấm hỏng, hoặc tiến trình của ý lúc chết lúc không | gõ lại một lần; vẫn vậy thì dán dòng đó vào phiên AI (không có giá nào trong đó) |
| `đã bị xoá` / `đã bị ghi đè` | có người đụng vào khoá | dừng, đừng thi thêm ý nào, báo trong phiên AI |
| `GitHub không còn nhánh claude/ssi-bar-archive`, `… đã bị đẩy đè, hoặc bị xoá rồi tạo lại` | có người đụng vào nhánh giữ nến SSI và sổ của các ý đang chạy thử | dừng, đừng đẩy gì lên, đừng tạo nhánh mới, dán nguyên lời báo vào phiên AI (`docs/chay_thu.md`, bảng cuối) |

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

- Ý thuộc lòng lịch sử bằng cách tính vòng: nhận ra một ngày cũ nhờ đúng giá của vài cây nến, hoặc nhờ khoảng cách giữa các kỳ nghỉ, giữa các quãng thiếu phiên. Máy đã
  giấu ngày thật, xoá trí nhớ mỗi sáng, cấm quá 60 con số và ngưỡng theo mức giá; phần còn lại do **người duyệt đọc code**. Chạy thử trên phiên mới là chốt cuối.
- Nhánh code không bao giờ chạy ở sân tập, ví dụ chỉ vào lệnh khi biên độ ngày gấp đôi hiện nay: không phép thử nào thấy nó. Đọc code gặp nhánh như vậy thì hỏi AI nó để
  làm gì. Gặp một tên hay một câu chữ dài, trông vô nghĩa (kể cả trong `reason=`) mà code lại đem ra tính toán thì cũng hỏi.
- Code cố tình phá Python. Ý chạy trong một tiến trình riêng, không đọc được file, không lên mạng, máy chấm chỉ nhận tín hiệu của nó; nhưng đó là hàng rào chặn
  đường tắt, không phải nhà tù.
- Khoá mới nhất bị xoá, nếu nhìn từ máy khác với máy đã thi. Bộ luật tag ở bước 3 chặn việc này.
- "Khoảng một ý mỗi tháng" không do máy ép.
- Ngày giá chạm trần hoặc sàn: máy chấm vẫn cho khớp như ngày thường.
