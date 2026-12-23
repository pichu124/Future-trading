# Phòng thi: chấm mỗi ý trong ngày đúng một lần

Luật đã duyệt: CLAUDE.md mục 6b; con số đầy đủ ở `research/log.md`, mục 23/12/2026. Code: `backtest/exam/` và `backtest/fence.py`.

Ý nào thi xong cũng chỉ nhận một chữ, **ĐẠT** hoặc **KHÔNG**. Nến phòng thi (Entrade 1 phút, tới hết 21/07/2025) chỉ được mở sau khi khoá của ý
đã nằm trên GitHub, nên không máy nào thi lại được ý đó.

## Ai làm gì

| Việc | Ai | Ở đâu |
|---|---|---|
| Nghĩ ý, thử ở sân tập, viết `strategy/<tên>.py` | AI | phiên AI |
| Đăng ký (`register`) | bạn gõ lệnh AI đưa | nên là **máy sẽ thi**: lúc thi máy đo lại sân tập, nến khác lúc đăng ký thì phải đăng ký lại |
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

   Làm xong thì chép thư mục `data/ext/entrade_1m` ra một nơi khác (ổ ngoài chẳng hạn): kho mất hay hỏng về sau thì chép lại từ đó. Tải lại từ Entrade
   chưa chắc ra đúng từng con số cũ, mà nến khác bản kê thì không thi được.

5. Đối chiếu kho nến với bản kê, trên **máy sẽ thi**. Kho có đổi thì phải chạy lại; quên thì lệnh thi tự nhắc:

```bash
python -m backtest.exam bars check
```

6. Hai ô `exam.fill_cost` và `exam.stop_fill` trong `config/settings.yaml` phải được điền **sau kiểm toán chi phí lần 2**, trước ý đầu tiên. Còn trống thì
   `register` từ chối chạy. Điền rồi thì giữ nguyên cho mọi ý: hai ô này hoặc các con số của luật chấm mà khác lúc ý cũ được khoá thì máy từ chối ý mới. Đổi chỗ
   khác của máy chấm (code, giới hạn rủi ro trong cấu hình) thì máy không từ chối, nhưng nói rõ đã đổi gì và ghi vào hồ sơ để bạn biết trước khi duyệt.

## Một ý, từ đầu tới cuối

**Đăng ký.** Máy soát code, thử xem ý có nhìn trước hay nhớ mức giá cũ không, đo lãi ròng và số lệnh ở sân tập, so với các ý khác. Mất vài phút:

```bash
python -m backtest.exam register 001 --strategy strategy.ten_file:TenLop --title "…" --kind "…" --reason "…" --source "…" --vn-data no --since-2023 no
```

Hai câu cuối phải trả lời thật, vì máy không tự biết: nguồn của ý đã dùng dữ liệu Việt Nam 2018–2025 chưa (`--vn-data`), và lý do của ý có phải chỉ đúng từ 2023
không (`--since-2023`). Trả lời `yes` ở một câu thì ý không vào phòng thi mà đi thẳng bước chạy thử trên phiên mới: chấm nó trên chính dữ liệu đã sinh ra nó thì
chữ ĐẠT không còn nghĩa gì.

Đưa hai file máy vừa ghi lên GitHub: `research/exam/ideas/001.json` và `research/exam/yard_log.jsonl` (mỗi lần `register` đo là một dòng, kể cả lần bị từ chối).

```bash
git add research/exam
```

```bash
git commit -m "Đăng ký ý 001"
```

```bash
git push
```

**Duyệt.** Bạn đọc hồ sơ `001.json` và file code của ý, rồi trả lời duyệt hoặc không. Khi xin duyệt, AI phải nói đã thử bao nhiêu kiểu ở sân tập (sổ chỉ ghi các
lần `register`), và nhắc lại mọi dòng "Phải nói với người duyệt" mà máy in ra. AI chép nguyên lời bạn, commit và push:

```bash
python -m backtest.exam approve 001 --words "…"
```

**Thi.** Trên máy sẽ thi (nếu là máy đang chạy bot thì chờ ngoài giờ giao dịch, vì máy sẽ bận), và đừng để máy ngủ:

```bash
git pull
```

```bash
python -m backtest.exam run 001
```

Máy diễn tập trên nến giả và đo lại sân tập, khoá trên GitHub, chấm, rồi in một chữ. Chấm xong sớm máy vẫn đợi đủ khung giờ nó báo (từ 10 phút trở lên): xong
nhanh hay chậm cũng làm lộ ý trượt vì sao. Vì thế trong lúc đợi cũng đừng xem tiến trình hay mức dùng CPU. Cả lượt thường 15–20 phút, máy chậm thì lâu hơn.

Xem trạng thái mọi ý và kiểm khoá còn nguyên:

```bash
python -m backtest.exam list
```

## Viết code cho ý

- **Ngày mà ý thấy là ngày giả:** mọi ngày bị dời đi cùng một số tuần, mã hợp đồng luôn là `VN30F`. Giờ trong ngày, thứ trong tuần và khoảng cách giữa các ngày thì
  đúng như thật. Nhờ vậy ý không thể thuộc lòng "ngày 16/11/2022 thì mua". Đổi lại, ý theo ngày trong tháng, theo tháng hay theo tuần đáo hạn không thi được ở đây
  (loại đó vốn cũng không đủ 0,56 lệnh/phiên).
- **Mọi con số nằm trong file của ý**, không đọc từ `config/settings.yaml` và không có `from_settings`: người duyệt thấy đủ, và bot live chạy đúng những con số đã thi.
- **Tối đa 60 con số và chữ**, cộng cả các file `strategy/` mà ý import. `strategy/indicators.py` tốn 5, `strategy/signals.py` tốn 19. Các chiến lược cũ thì không
  import được (chúng đọc số từ `settings.yaml`): cần hàm nào thì chép hàm đó sang.
- Ngưỡng viết theo ADR, giờ hoặc phút, không theo mức giá.

## Khi có trục trặc

Chưa thấy dòng "Đã khoá ý …" thì gần như chắc chắn chưa mất lượt. Trường hợp duy nhất khó nói là mạng đứt đúng lúc đẩy khoá; gõ lại trên chính máy đó là biết.
Tắt máy, mất điện hay Ctrl+C lúc nào cũng được: gõ lại đúng lệnh cũ, kết quả không đổi.

| Máy nói | Nghĩa là | Làm gì |
|---|---|---|
| lời từ chối khác các dòng dưới | thiếu một điều kiện | sửa đúng điều nó nêu, gõ lại |
| `trên GitHub có hồ sơ ý … mới hơn bản ở đây` | hồ sơ mới nằm ở nhánh nó nêu | gõ `git switch …` và `git pull` như lời báo, rồi gõ lại |
| `commit hiện tại chưa có trên GitHub` | máy này có commit chưa đẩy | `git push`; bị từ chối thì `git pull --rebase`, rồi `git push` |
| `chưa đối chiếu với bản kê trên máy này` | chưa chạy `bars check`, hoặc kho nến đổi từ lần chạy trước | `python -m backtest.exam bars check` rồi gõ lại |
| `kho nến tải dở`, `Nến khác bản kê` | file tháng nó nêu thiếu hoặc khác nến | xoá đúng các file đó, chạy lại lệnh tải; vẫn vậy thì chép kho từ bản lưu lúc lập bản kê |
| `thiếu dòng lần thử của ý … đã khoá` | nhánh này chưa có dòng đó trong `research/log.md` | gộp nhánh có dòng đó vào (AI làm) |
| `là cùng một luật với ý …` | luật này đã thi, chỉ khác tên, số hoặc vỏ | không thi lại được; khác thật thì viết phần khác đó vào file chính của ý |
| `nến sân tập trên máy này khác lúc đăng ký`, `đo lại ở sân tập ra khác hồ sơ` | hồ sơ được đo trên nến khác | đăng ký và duyệt lại trên máy này, không tốn lượt |
| `sẽ chạy thay module cùng tên` | có file lạ ở gốc repo hoặc trong thư mục code | dời file đó đi chỗ khác |
| `chưa đẩy được tag`, `không đọc được tag trên GitHub` | mạng hoặc đăng nhập | kiểm mạng, đăng nhập, gõ lại **trên chính máy đó** |
| `chưa chấm xong` | đã khoá, chưa có kết quả; không phải KHÔNG | làm theo lời báo rồi gõ lại đúng lệnh cũ |
| `đã khoá trên Python …` | máy đã đổi bản Python sau khi khoá | cài đúng bản đó rồi gõ lại |
| `đã được mở ở nơi khác`, `do máy … nhận, không phải máy này` | máy kia đã khoá | thi tiếp ở máy kia; máy kia hỏng hẳn, mất thư mục `state` hoặc đã đổi tên thì thêm `--take-over` |
| `đã khoá cho một hồ sơ KHÁC` | số ý này đã dùng cho một bản khác | `git pull`; vẫn vậy thì đăng ký bằng số chưa dùng |
| `Đây không phải chữ KHÔNG` | máy chấm hỏng, hoặc tiến trình của ý lúc chết lúc không | gõ lại một lần; vẫn vậy thì dán dòng đó vào phiên AI (không có giá nào trong đó) |
| `đã bị xoá` / `đã bị ghi đè` | có người đụng vào khoá | dừng, đừng thi thêm ý nào, báo trong phiên AI |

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

- Ý thuộc lòng lịch sử bằng cách tính vòng: nhận ra một ngày cũ nhờ đúng giá của vài cây nến, hoặc nhờ khoảng cách giữa các kỳ nghỉ. Máy đã giấu ngày thật, cấm quá 60
  con số, ngưỡng theo mức giá và nhớ quá 60 phiên; phần còn lại do **người duyệt đọc code**. Chạy thử trên phiên mới là chốt cuối.
- Code cố tình phá Python. Ý chạy trong một tiến trình riêng, không đọc được file, không lên mạng, máy chấm chỉ nhận tín hiệu của nó; nhưng đó là hàng rào chặn
  đường tắt, không phải nhà tù.
- Khoá mới nhất bị xoá, nếu nhìn từ máy khác với máy đã thi. Bộ luật tag ở bước 3 chặn việc này.
- "Khoảng một ý mỗi tháng" không do máy ép.
- Ngày giá chạm trần hoặc sàn: máy chấm vẫn cho khớp như ngày thường.
