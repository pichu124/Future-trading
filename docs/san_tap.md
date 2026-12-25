# Sân tập: thử ý trong ngày trước khi xin thi

Luật: CLAUDE.md mục 6b. Code: `strategy/template.py` (khuôn vào/ra), `backtest/exam/practice.py` (chạy hàng loạt).

Sân tập là các phiên 22/07 → 31/12/2025 và 25/03 → 14/10/2026. Các phiên này đã bị nhìn nhiều lần, nên **số đẹp ở đây không bao giờ là bằng chứng**.
Nó chỉ dùng để loại ý hỏng: không ra lệnh, ra quá ít lệnh, hoặc lỗ. Thử ở đây không trừ vào quỹ 24 ý, nhưng lần nào cũng ghi vào sổ riêng
`research/exam/yard_log.jsonl`, và người duyệt được báo ý đã đo bao nhiêu lần trong tổng số bao nhiêu lần.

**Dùng được từ 25/12/2026.** Hai ô `exam.fill_cost` (`measured`) và `exam.stop_fill` (0.05) trong `config/settings.yaml` đã điền theo kiểm toán chi phí mà người dùng chạy trên
laptop (`research/log.md`, "Kết quả kiểm toán chi phí lần 2"). Hai số này đứng yên cho mọi ý, AI không tự đổi.

## Khuôn vào/ra chung

Mọi ý ở sân tập dùng chung một cách vào và ra lệnh, người dùng duyệt 24/12/2026. Ý chỉ khác nhau ở một hàm tín hiệu và bốn số: chiều, ngưỡng, số nến giữ, khoảng cách tới stop.

1. **Hỏi.** Cuối mỗi nến 1 phút, từ 09:16, khuôn hỏi ý một con số. Dấu dương nghĩa là giá đang mạnh lên, độ lớn thì so với ngưỡng `threshold`.
2. **Vào.** Đang không giữ gì mà tín hiệu vừa tới ngưỡng thì vào 1 hợp đồng: `side` là 1 thì mua khi dấu dương và bán khi dấu âm, `side` là −1 thì ngược lại. Lần hỏi đầu tiên
   trong ngày mà đã ở trên ngưỡng cũng tính là vừa tới. Còn ở trên ngưỡng thì vẫn là lần đó, không vào thêm; phải tụt xuống dưới hoặc đổi chiều rồi vượt lại mới là lần khác.
   Vượt ngưỡng khi đang giữ lệnh hoặc khi bot không cho vào thì bỏ qua lần đó.
3. **Stop.** Đặt cách giá đóng của nến tín hiệu `stop_adr` × ADR10 (biên độ ngày trung bình 10 phiên trước). Không có chốt lời, nên không có chuyện ăn nhiều lần nhỏ rồi
   mất một lần lớn.
4. **Ra.** Khi chạm stop; khi đã giữ `hold` nến; khi lỗ trong ngày chạm giới hạn của bot (bot thật: 15 điểm; máy chấm: 0,6 × ADR10; chạm rồi thì khoá tới hết ngày); hoặc khi
   bot đóng hết lúc 14:25. Đang giữ thì không đảo chiều.

Các giới hạn còn lại như bot thật: nhiều nhất 2 lệnh mỗi ngày, thua 2 lệnh liền thì nghỉ, không vào trước 09:15 và sau 14:15, không vào trong ngày đáo hạn.

Hai hệ quả dễ quên:
- Ở máy chấm, `stop_adr` từ 0,6 trở lên coi như không có stop riêng: giới hạn lỗ ngày đóng lệnh trước. Và sau một lệnh lỗ 0,4 ADR thì lệnh sau chỉ còn được lỗ khoảng 0,2.
- Giờ nghỉ trưa không tính là nến. Hết giờ giữ đúng 11:30 thì 13:01 mới ra được, nên muốn ra trước giờ nghỉ thì chọn `hold` hết hạn muộn nhất lúc 11:29.

## Viết một ý

Mỗi ý một file `research/exam/yard/<YYYY-MM>/<tên>.py`. Bốn dòng đầu bắt buộc có: tên ý, `Kiểu:`, `Lý do:` (lý do kinh tế), `Nguồn:`.

```python
"""Đà của giờ đầu.

Kiểu: đà trong ngày
Lý do: tổ chức chia lệnh lớn ra cả ngày, nên chiều của giờ đầu còn kéo tiếp.
Nguồn: Gao, Han, Li, Zhou (2018), Market Intraday Momentum
"""
from dataclasses import dataclass
from datetime import time

from strategy.template import Template


@dataclass
class FirstHour(Template):
    side: int = 1
    threshold: float = 0.1
    hold: int = 120
    stop_adr: float = 0.4

    def signal(self, today, history, adr):
        if today[-1].start.time() != time(9, 59):          # chỉ quyết một lần, lúc 10:00
            return None
        return (today[-1].close - today[0].open) / adr
```

**Dữ liệu.** `today` là các nến đã đóng của hôm nay, `history` là nến các phiên trước, `adr` là ADR10. Cần nhiều hơn 10 phiên thì đặt `history_days`, tối đa 60. Việc nặng chỉ
phụ thuộc các phiên trước thì tính trong `morning(history, adr)`, mỗi ngày một lần. Ý cần khối lượng, basis hoặc VN30 thì không thử được: dữ liệu không có các thứ đó.

**Tín hiệu.**
- Trả về `None` nghĩa là không có ý kiến, và tính như đang ở dưới ngưỡng. Tín hiệu có một lúc rồi `None` rồi có lại thì lần sau là một lần vượt ngưỡng mới. Tín hiệu cập nhật
  chậm, ví dụ mỗi 5 phút, thì giữa hai lần phải trả lại số cũ.
- Hỏi giờ bằng `today[-1].start`, đừng đếm số nến: phút không có khớp lệnh thì không có nến, nên nến thứ 60 có thể không phải nến 09:59.
- Ngưỡng viết theo ADR, không viết theo điểm hay mức giá.
- Ý chỉ quyết một lần mỗi ngày thì phải vượt ngưỡng ở ít nhất 56 % số phiên mới đủ số lệnh (87 % nếu kiểm toán chi phí ra `assumed`). Trên nến giả,
  ý mẫu ở trên với ngưỡng 0,1 thì đủ, với ngưỡng 0,3 thì chỉ được khoảng một nửa.

**Bốn số.** Viết thẳng ra trong lớp, kèm kiểu, như ý mẫu; `history_days: int = 20` cũng vậy. Giữ tới hết ngày thì viết `hold: int = 240`. Ý không được đụng vào phần vào
và ra của khuôn: không viết lại `on_bar`, không đổi `self.hold` hay các số kia giữa chừng. Lệnh đo từ chối ý như vậy. Chọn số theo lý do rồi thử, đừng rải lưới: thử càng
nhiều thì số đẹp càng dễ là may.

**Bộ soát.** Mỗi ý được 60 hằng số, tính cả các file nó dùng. Khuôn đã dùng 32 nên ý còn 28; dùng thêm `strategy/signals.py` thì còn 9. Số từ 300 trở lên, bảng dài và mọi
cách biết đang ở phiên nào đều bị từ chối. Hai ý chỉ khác nhau ở chỗ gọi hàm nào của `strategy/signals.py` thì máy coi là một luật: phần khác nhau phải viết trong file của ý.

**Khuôn không diễn tả được** ý phải ra ở một mức giá (ví dụ về lại giá mở cửa), stop ở đầu bên kia của vùng giá, dời stop theo lãi, đảo chiều khi có tín hiệu ngược, hoặc
vào lúc nào cũng ra đúng một giờ. Đừng thêm các thứ đó vào khuôn: người dùng duyệt khuôn một lần, đổi là phải hỏi lại. Ý thật sự cần cách ra riêng thì viết thẳng một chiến
lược trong `strategy/` rồi `register`; máy vẫn nhận, nhưng sẽ báo cho người duyệt biết ý đó không theo khuôn chung.

## Chạy

Tải nến. Phiên AI trên đám mây mở mới thì tải lại một lần. Lệnh này chỉ tải các ngày của sân tập, nên phiên AI không bao giờ cầm nến phòng thi; **đừng bỏ `--yard`**:

```bash
python scripts/import_entrade_1m.py --yard
```

Commit các file ý, rồi đo cả thư mục một lượt:

```bash
python -m backtest.exam try research/exam/yard/2027-01
```

File nào còn lỗi thì lệnh nêu hết lỗi và chưa đo ý nào. Sửa một ý thì đo riêng file đó cũng được; đo lại một file y nguyên trên đúng nến cũ thì không tính là một lần thử
nữa. Đo xong thì mỗi ý một dòng:

| Cột | Nghĩa | Để xin thi được |
|---|---|---|
| lệnh/phiên | số lệnh trung bình một phiên | ít nhất 0,56; là 0,87 nếu kiểm toán chi phí ra `assumed` |
| phiên có lệnh | phần trăm số phiên có lệnh | ít nhất 28 %; nên từ 35 % vì kỳ thi cũng đòi 28 % |
| lãi ròng (ADR) | tổng lãi lỗ sau phí, tính bằng số lần ADR10 | dương |
| báo động giả | kiểu lãi lỗ của ý làm phép chấm dễ dãi hơn mấy lần | không quá 1,5; ý không vào phòng thi thì đo theo ba lần nhìn của bước chạy thử, dòng của ý nói riêng khi vướng số đó |

Bảng xếp theo thứ tự đưa vào, không xếp theo lãi. Xong thì commit sổ `yard_log.jsonl` rồi đẩy lên, kể cả khi ý nào cũng hỏng: mỗi lần đo, máy tự gom vào sổ các dòng nằm ở
mọi nhánh khác mà nó thấy, nên nhánh không gộp thì số lần thử vẫn đủ, miễn là nhánh đó còn trên GitHub tới lần đo sau.

**Đã thử máy đo bằng tín hiệu ngẫu nhiên** (24/12/2026): 108 ý tung xúc xắc qua đúng khuôn này, trên 27 kho nến giả dài bằng sân tập, 30.665 lệnh. Lãi ròng trung bình
−0,042 ADR mỗi lệnh, 103 ý lỗ. Tách riêng 3.648 lệnh thì ngoài phí và trượt giá chỉ còn −0,002 ± 0,005 ADR mỗi lệnh, tức là máy không tặng lãi cho ý vô ích. Ý bắt đúng cái
đà cài sẵn trong kho giả thì đủ điều kiện đăng ký.

## Xin thi

Chọn ý theo lý do kinh tế, không theo lãi ở sân tập. Chuyển file sang `strategy/` rồi commit:

```bash
git mv research/exam/yard/2027-01/gio_dau.py strategy/gio_dau.py
```

Từ đây theo `docs/phong_thi.md`. `register` đo lại từ đầu và thêm hai phép soi mà bước thử bỏ qua cho nhanh: ý có nhìn trước tương lai không, và có nhớ một mức giá cũ
không.

Thêm file vào `strategy/` thì ý nào đã đăng ký mà chưa thi phải đăng ký và duyệt lại (miễn phí).
