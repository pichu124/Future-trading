# Vòng tháng: AI đề xuất, bạn duyệt, máy chấm

Luật: CLAUDE.md mục 6b. Vì sao làm thế này: `research/self_learning_design_2026-12.md`, mục 5.

Mỗi tháng một phiên AI nghĩ khoảng 10 ý, thử ở sân tập, rồi xin thi **nhiều nhất một ý**. Bạn duyệt, máy của bạn chấm, cuối vòng có một tin tổng kết. Tháng nào không có ý
đáng xin thì không xin: cả chương trình chỉ có 24 lượt.

**Chưa chạy được ngay.** Còn chờ ba việc của bạn:

1. Chạy kiểm toán chi phí trên laptop (`docs/phong_thi.md`, bước 6).
2. Duyệt khuôn vào/ra chung (bốn điều ở đầu `docs/san_tap.md`).
3. Chuẩn bị máy sẽ thi và bản kê nến (`docs/phong_thi.md`, bước 1–5). Chưa xong việc này thì vẫn thử được ở sân tập, chỉ chưa đăng ký ý được.

| Bước | Ai làm |
|---|---|
| 1. Xem còn được làm không | AI |
| 2. Nghĩ và thử khoảng 10 ý ở sân tập | AI |
| 3. Chọn nhiều nhất một ý, xin duyệt | AI hỏi, **bạn trả lời** |
| 4. Thi | **bạn**, trên máy của bạn |
| 5. Tin tháng | AI in ra trong chat; muốn có trên Telegram thì bạn gõ một lệnh |

Vòng này nằm ở một phiên AI riêng. Đừng làm trong phiên gom gói regime buổi sáng: phiên đó sáng nào cũng đọc giá mới, nghĩ ý ở đó thì dễ nhặt đúng cái vừa thấy.

## 1. Xem còn được làm không

Phiên AI mới đứng ở một nhánh mới, chưa có gì của tháng trước. Gộp nhánh của tháng trước vào đây trước, không thì quỹ và sổ sân tập đếm thiếu. Còn làm tiếp ở đúng nhánh cũ thì
chỉ cần `git pull --rebase` rồi gõ lệnh cuối cùng (`list`).

```bash
git fetch --unshallow origin '+refs/heads/*:refs/remotes/origin/*' || git fetch origin '+refs/heads/*:refs/remotes/origin/*'
```

(Phiên cloud chỉ tải vài chục commit gần nhất của một nhánh, thiếu lịch sử thì không gộp được. Kho đã đủ thì vế đầu báo lỗi và vế sau chạy thay, vậy là đúng.)

Lệnh dưới đây in ra nhánh có lần sửa mới nhất ở phần phòng thi, kể cả khi tháng trước chỉ thử ở sân tập: đó là nhánh của tháng trước. Ra nhiều tên thì chọn nhánh nào cũng
được, không chắc thì hỏi người dùng:

```bash
git branch -r --contains $(git log --exclude=origin/claude/ssi-bar-archive --remotes -1 --format=%h -- research/exam backtest/exam)
```

```bash
git merge <tên vừa in ra>
```

```bash
python -m backtest.exam list
```

- Quỹ đã 24/24, hoặc có dòng `Dừng:` thì không thử gì nữa, báo người dùng là chương trình tìm ý đã hết lượt (CLAUDE.md mục 6b).
- Còn ý `chờ duyệt` hay `đã duyệt, chưa thi` từ tháng trước thì nhắc người dùng làm nốt ý đó. Xin thêm ý mới lúc này thì ý cũ phải đăng ký và duyệt lại, vì `strategy/` đã đổi.
- Dòng `Quỹ:` còn nói "chưa kể ý … ở nhánh khác" hay "chưa kể … lần thử ở nhánh …" thì gộp nốt nhánh đó. Nhánh không còn thì máy nêu lệnh để chép lại dòng lần thử của ý.
- `No module named backtest.exam` là nhánh đang đứng chưa có phòng thi: chưa gộp, hoặc gộp nhầm nhánh. Tới 24/12/2026 `main` chưa có phòng thi, nó mới chỉ ở nhánh
  `claude/affectionate-meitner-axxu4b`.
- Mã thoát 1 là có chỗ hỏng: sửa theo lời máy nói rồi mới đi tiếp. Riêng khoá trên GitHub bị xoá hay ghi đè thì **dừng, báo người dùng**, đừng tạo lại tag.

## 2. Nghĩ và thử

Đọc trước: `research/log.md` (đã thử gì, vì sao trượt), `research/literature_review_2026-12.md`, sổ `research/exam/yard_log.jsonl`. Tìm thêm tài liệu thì arXiv và OpenAlex vào được từ
phiên cloud.

- **Mỗi ý phải nói được ai đang trả tiền cho mình, và vì sao họ vẫn làm vậy.** Không nói được thì bỏ, số đẹp cũng bỏ.
- Mười ý là mười lý do khác nhau, không phải một ý với mười bộ số.
- Bốn số của khuôn chọn theo lý do, trước khi đo. Đo ra lỗ thì thôi, đừng sửa số tới khi hết lỗ. Lỗi code thì sửa rồi đo lại bình thường.
- Không sửa lại ý đã trượt phòng thi, hay ý đã KHÔNG XÁC NHẬN ở bước chạy thử.
- Nguồn có dùng dữ liệu Việt Nam 2018–2025 thì ghi ngay vào dòng `Nguồn:`. Lúc đăng ký phải khai, và ý đó đi đường khác.

Cách viết và đo: `docs/san_tap.md`. Đo xong thì commit sổ `yard_log.jsonl` rồi đẩy lên, kể cả khi ý nào cũng hỏng.

## 3. Chọn một ý, xin duyệt

Trong các ý đủ điều kiện, chọn ý có lý do vững nhất, không chọn ý lãi nhất. Rồi làm theo `docs/phong_thi.md`, phần "Một ý, từ đầu tới cuối". Lệnh `register` nên gõ trên máy
sẽ thi, nên AI đưa sẵn cả câu lệnh cho người dùng chép. Gõ xong, người dùng dán lại vào chat mọi thứ máy in ra: AI cần nó cho tin xin duyệt.

Tin xin duyệt ngắn gọn, đủ năm điều:

1. Ý làm gì, bằng một câu người không biết code cũng hiểu.
2. Vì sao có thể đúng, và lấy từ đâu.
3. Bốn số, và file code để người dùng mở đọc.
4. Tới giờ đã thử bao nhiêu ý, bao nhiêu kiểu ở sân tập. Nói rõ lãi ở sân tập không phải bằng chứng.
5. Mọi dòng "Phải nói với người duyệt" mà máy in ra, nguyên văn.

Không ý nào đáng xin thì nói thẳng là tháng này không xin.

Người dùng không duyệt thì không mất lượt nào. Có ý khác thay thì đăng ký ý đó bằng đúng số ấy. Không có thì xoá `research/exam/ideas/<số>.json` ở mọi nhánh đang có nó rồi đẩy lên,
không thì tháng nào nó cũng hiện `chờ duyệt`.

## 4. Thi

Người dùng duyệt thì AI ghi lời duyệt (`approve`), commit, đẩy lên. Sau đó người dùng gõ `run` trên máy của mình. Ý trượt chỉ để lại một chữ KHÔNG, AI không hỏi thêm con số nào.

Ý ĐẠT thì vào bước chạy thử trên phiên mới. Gõ `python -m backtest.exam forward` ngay hôm đó để máy bắt đầu đếm; từ đó nó chạy mỗi thứ Bảy (`docs/chay_thu.md`). Ý mà máy ghi là
`không phải thi` thì bỏ qua `run`, duyệt xong là gõ `forward` luôn.

## 5. Tin tháng

```bash
python scripts/exam_month.py
```

AI dán nguyên tin vào chat. Muốn có nó trên điện thoại thì gõ trên laptop, nơi có token Telegram:

```bash
python scripts/exam_month.py --telegram
```

Tin trông như sau (số bịa):

```
🧪 Tìm chiến lược, tháng 04/2027
Sân tập: trong tháng 9 ý, 6 kiểu, 11 lần đo; từ đầu tới nay 27 ý, 13 kiểu, 34 lần đo.
001  Đà của giờ đầu: ĐẠT; chạy thử từ 01/04/2027, đã chơi 9 phiên, 11 lệnh; thiếu dữ liệu 1 phiên; chưa đủ lịch sử 10 phiên; còn 111 phiên tới lần nhìn sau 120 phiên, 231 tới lần sau 240, 471 tới lần sau 480; sổ ghi tới phiên 29/04/2027
002  Đảo chiều sau giờ nghỉ trưa: KHÔNG
003  Bứt khỏi vùng 30 phút đầu: chờ duyệt
Quỹ: đã dùng 2/24 lượt.
Khoá trên GitHub: còn nguyên.
Chi phí khớp: 0,1 điểm mỗi chiều, như đã đo.
```

- Tin **không bao giờ có lãi lỗ**. Phần chạy thử chỉ được xem ở ba lần nhìn, còn ý trượt thì không ai được xem.
- Việc đang đợi bạn: `chờ duyệt` (đợi bạn trả lời) và `đã duyệt, chưa thi` (đợi bạn gõ `run`). `đã khoá, chưa có kết quả` là lần thi bị ngắt giữa chừng: gõ lại đúng lệnh
  `run` đó, **trên chính máy đã thi**. Riêng ý đã đăng ký lại bằng số mới vì máy chấm hỏng thì số cũ nằm ở chữ này mãi, không phải làm gì.
- Việc của phiên AI: `chưa bắt đầu chạy thử` (chậm một tuần là mất năm phiên) và `chạy thử đang kẹt, chưa ghi phiên …`. Cả hai đều gõ `python -m backtest.exam forward` rồi làm theo
  lời máy.
- `trong tháng` tính theo ngày đo. Muốn xem tháng khác thì thêm `--month 2027-03`. Các dòng còn lại luôn là tình trạng lúc gõ lệnh.
- Bản ở máy cũ hơn GitHub thì lệnh không in gì mà nhắc `git pull --rebase`, vì đếm trên bản cũ sẽ ra số sai.
