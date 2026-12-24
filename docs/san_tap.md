# Sân tập: thử ý trong ngày trước khi xin thi

Luật: CLAUDE.md mục 6b. Code: `strategy/template.py` (khuôn vào/ra), `backtest/exam/practice.py` (chạy hàng loạt).

Sân tập là các phiên 22/07 → 31/12/2025 và 25/03 → 14/10/2026. Các phiên này đã bị nhìn nhiều lần, nên **số đẹp ở đây không bao giờ là bằng chứng**.
Nó chỉ dùng để loại ý hỏng: không ra lệnh, ra quá ít lệnh, hoặc lỗ. Thử ở đây không trừ vào quỹ 24 ý, nhưng lần nào cũng ghi vào sổ riêng
`research/exam/yard_log.jsonl`, và người duyệt được báo ý đã đo bao nhiêu lần trong tổng số bao nhiêu lần.

## Khuôn vào/ra chung

Mọi ý ở sân tập dùng chung một cách vào và ra lệnh. Ý chỉ khác nhau ở một hàm tín hiệu và bốn số.

1. Cuối mỗi nến 1 phút, từ 09:15, khuôn hỏi ý một con số. Dấu của nó là chiều (dương = giá đang mạnh lên), độ lớn so với `threshold`.
2. Tín hiệu vừa tới ngưỡng và đang không giữ gì thì vào 1 hợp đồng: theo dấu của tín hiệu nếu `side` là 1, ngược dấu nếu `side` là −1. Còn ở trên ngưỡng thì vẫn là
   lần đó, không vào thêm. Phải tụt xuống dưới ngưỡng hoặc đổi chiều rồi vượt lại mới tính là lần khác.
3. Stop đặt cách giá đóng của nến tín hiệu `stop_adr` × ADR10 (biên độ ngày trung bình 10 phiên trước). Không có chốt lời, nên không có chuyện chốt lời ngắn
   hơn stop để ăn nhiều lần nhỏ rồi mất một lần lớn.
4. Thoát khi chạm stop, khi đã giữ `hold` nến, hoặc khi bot đóng hết trước ATC. Đang giữ thì không đảo chiều.

Phí, trượt giá, giờ cấm vào, số lệnh mỗi ngày: như bot thật.

## Viết một ý

Mỗi ý một file `research/exam/yard/<YYYY-MM>/<tên>.py`. Bốn dòng đầu bắt buộc có: tên ý, `Kiểu:`, `Lý do:` (lý do kinh tế), `Nguồn:`.

```python
"""Đà của giờ đầu.

Kiểu: đà trong ngày
Lý do: tổ chức chia lệnh lớn ra cả ngày, nên chiều của giờ đầu còn kéo tiếp.
Nguồn: Gao, Han, Li, Zhou (2018), Market Intraday Momentum
"""
from dataclasses import dataclass

from strategy.template import Template


@dataclass
class FirstHour(Template):
    side: int = 1
    threshold: float = 0.3
    hold: int = 120
    stop_adr: float = 0.4

    def signal(self, today, history, adr):
        if len(today) != 60:
            return None
        return (today[-1].close - today[0].open) / adr
```

- `today` là các nến đã đóng của hôm nay, `history` là nến các phiên trước (nhiều hơn 10 phiên thì đặt `history_days`, tối đa 60), `adr` là ADR10.
- Việc nặng chỉ phụ thuộc các phiên trước thì tính trong `morning(history, adr)`, mỗi ngày một lần.
- Ý cần khối lượng, basis hoặc VN30 thì không thử được: dữ liệu không có các thứ đó.
- Ngưỡng viết theo ADR, không viết theo điểm hay mức giá. Bộ soát từ chối số từ 300 trở lên, bảng dài và mọi cách biết đang ở phiên nào.
- Một chỗ chọn số thì chọn theo lý do rồi thử, đừng rải lưới. Mỗi lần thử là một dòng trong sổ, và thử càng nhiều thì số đẹp càng dễ là may.

## Chạy

Tải nến, một lần là đủ. Lệnh này chỉ tải các ngày của sân tập, nên phiên AI không bao giờ cầm nến phòng thi:

```bash
python scripts/import_entrade_1m.py --yard
```

Commit các file ý, rồi đo cả thư mục một lượt:

```bash
python -m backtest.exam try research/exam/yard/2027-01
```

File nào còn lỗi thì lệnh nêu hết lỗi và chưa đo ý nào. Đo xong thì mỗi ý một dòng:

| Cột | Nghĩa | Để xin thi được |
|---|---|---|
| lệnh/phiên | số lệnh trung bình một phiên | ít nhất 0,56; là 0,87 nếu kiểm toán chi phí ra `assumed` |
| phiên có lệnh | phần trăm số phiên có lệnh | ít nhất 28 %; nên từ 35 % vì kỳ thi cũng đòi 28 % |
| lãi ròng (ADR) | tổng lãi lỗ sau phí, tính bằng số lần ADR10 | dương |
| báo động giả | kiểu lãi lỗ của ý làm phép chấm dễ dãi hơn mấy lần | không quá 1,5 |

Bảng xếp theo thứ tự đưa vào, không xếp theo lãi. Xong thì commit sổ `yard_log.jsonl`, kể cả khi ý nào cũng hỏng.

**Đã thử máy đo bằng tín hiệu ngẫu nhiên** (24/12/2026): 107 ý tung xúc xắc qua đúng khuôn này, trên 27 kho nến giả dài bằng sân tập, 30.360 lệnh. Lãi ròng trung bình
−0,042 ADR mỗi lệnh, 105 ý lỗ. Tách riêng 2.305 lệnh thì ngoài phí và trượt giá chỉ còn −0,003 ± 0,012 ADR mỗi lệnh, tức là máy không tặng lãi cho ý vô ích. Ý bắt đúng cái
đà cài sẵn trong kho giả thì đủ điều kiện đăng ký.

## Xin thi

Chọn ý theo lý do kinh tế, không theo lãi ở sân tập. Chuyển file sang `strategy/` rồi commit:

```bash
git mv research/exam/yard/2027-01/gio_dau.py strategy/gio_dau.py
```

Từ đây theo `docs/phong_thi.md`. `register` đo lại từ đầu và thêm hai phép soi mà bước thử bỏ qua cho nhanh: ý có nhìn trước tương lai không, và có nhớ một mức giá cũ
không.

Thêm file vào `strategy/` thì ý nào đã đăng ký mà chưa thi phải đăng ký và duyệt lại (miễn phí). Vì vậy nên chuyển các ý cùng một tháng sang một lượt.
