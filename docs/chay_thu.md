# Chạy thử trên phiên mới

Luật đã duyệt: CLAUDE.md mục 6b; con số ở `research/log.md`, mục 23/12/2026. Code: `backtest/exam/forward.py` (chơi lại các phiên), `backtest/exam/ledger.py` (sổ).

Ý đã ĐẠT phòng thi mới chỉ đúng trên giá cũ. Bước này kiểm nó trên những phiên mà lúc viết ra nó chưa ai biết: mỗi thứ Bảy máy phát lại các phiên vừa qua bằng đúng code
đã khoá, rồi ghi thêm vào một cuốn sổ. Không có lệnh nào được đặt, kể cả lệnh giấy.

Lãi lỗ chỉ được nhìn đúng ba lần: sau **120, 240 và 480 phiên đã chơi** (khoảng nửa năm, một năm, hai năm). Giữa các lần đó máy chỉ nói số phiên, số lệnh và lỗi dữ liệu.
Ngày nào cũng nhìn rồi dừng lúc đẹp thì mười ý vô dụng có gần bốn ý được xác nhận oan, thay vì nhiều nhất một.

## Mỗi thứ Bảy

Phiên AI làm việc này sau khi lưu nến SSI (`docs/ssi_archive.md`, bước 6):

```bash
python -m backtest.exam forward
```

Lệnh đọc code, nến và sổ thẳng từ GitHub rồi tự ghi các dòng mới lên đó: không phải commit hay push gì, đứng ở nhánh nào cũng được, trên cloud hay trên máy của bạn cũng ra
cùng kết quả. Chỉ lịch nghỉ (`config/holidays.yaml`) là lấy ở thư mục đang đứng, nên `git pull` trước. Quên vài tuần không sao: lần sau máy ghi bù đủ các phiên. Hai máy gõ
cùng lúc cũng không ghi trùng.

## Ý vào bước này thế nào

- Ý có chữ **ĐẠT** ở phòng thi thì tự vào. Mỗi lần nhìn cần p < 0,033.
- Ý trả lời `yes` ở một trong hai câu lúc đăng ký (`docs/phong_thi.md`) thì không vào phòng thi. Bạn duyệt và lời duyệt đã lên GitHub, ở nhánh nào cũng được, thì nó vào thẳng
  đây. Nhưng mỗi lần nhìn cần p < 0,00085: chặt hơn 39 lần, vì nó chưa qua lần lọc nào.

Lần chạy đầu tiên máy chỉ ghi một dòng: đếm từ phiên nào, code nào, mức nào. Phiên đó luôn nằm sau hôm ghi và sau phiên mới nhất đã lưu. Từ lúc đó số, luật và lượt trong quỹ
của ý coi như đã dùng, y như ý đã thi. Sửa hay xoá hồ sơ, gộp hay xoá nhánh code sau đó đều không đụng được vào ý đang chạy, vì sổ chỉ tới đúng bản code đã duyệt.

**Các phiên từ 15/10/2026 tới hết 31/03/2027 đang để dành** cho #12, P1 và kiểm toán chi phí. Có ý vào bước này trước ngày đó thì máy chưa ghi gì mà bảo AI hỏi bạn: có cho chạy
thử trên các phiên ấy không? Bạn không cho, hoặc chưa trả lời, thì lần chạy đầu tiên từ tối 31/03/2027 tự bắt đầu đếm từ 01/04/2027. Bạn cho thì phải sửa luật trong
`research/log.md` và `backtest/fence.py` trước.

## Sổ nằm ở đâu

Mỗi ý một file `forward/<số>.jsonl` trên nhánh `claude/ssi-bar-archive`, cạnh kho nến. Nhánh đó chỉ có dữ liệu, không gộp vào đâu, nên sổ không mất theo nhánh code. Nó chỉ
được dài thêm:

- **Đừng xoá nhánh đó, đừng force-push, đừng sửa sổ bằng tay.** Bản nào lên GitHub trước là bản đúng; ai sửa, xoá hay chèn dòng thì lần chạy sau máy thấy, dừng ý đó lại và nêu
  cách trả bản đúng về.
- Tuần nào máy cũng chơi lại từ dòng đầu rồi so với sổ. Khác một dòng là dừng và báo, không ghi thêm gì.
- SSI thỉnh thoảng sửa ngược nến cũ, nên máy luôn dùng bản đầu tiên được lưu sau khi phiên đó xong.

Mỗi phiên một dòng, có dấu của code và của đúng những file nến đã dùng:

| Chữ trong sổ | Nghĩa là | Có đếm vào 120 / 240 / 480 không |
|---|---|---|
| `nạp trước` | phiên trước ngày bắt đầu, chỉ để ý có lịch sử mà tính | không |
| `đã chơi` | ý đã được hỏi; có số lệnh, không có giá hay lãi lỗ | **có**, kể cả phiên 0 lệnh |
| `chưa đủ lịch sử` | chưa đủ số phiên trước mà ý khai là cần, hoặc vừa thiếu nến nhiều phiên liền nên chưa tính được ADR10 | không |
| `thiếu dữ liệu` | thiếu nến hoặc nến đứt quãng (cột `why` nói vì sao) | không |
| `CHƯA` | lần nhìn thứ nhất hoặc thứ hai chưa đạt mức | chạy tiếp |
| `XÁC NHẬN` | một lần nhìn đạt mức | đóng sổ |
| `KHÔNG XÁC NHẬN` | cả ba lần đều không đạt | đóng sổ, bỏ ý |
| `CODE HỎNG` | code của ý báo lỗi khi gặp giá thật | đóng sổ; bản sửa là một ý mới, đăng ký bằng số mới |

`python -m backtest.exam list` cho biết mỗi ý đang ở đâu và còn bao nhiêu phiên tới lần nhìn sau.

## Khi tới một lần nhìn

Máy in số lệnh, tổng lãi ròng (tính bằng số lần biên độ ngày trung bình), p và một chữ, đồng thời ghi báo cáo chi tiết vào thư mục `phong-thi` trong thư mục người dùng
của máy đang chạy. Chạy trên cloud thì AI gửi file cho bạn mà không mở. **Chỉ bạn mở báo cáo**, và đừng dán nó vào phiên AI trước khi sổ đóng.

Mất báo cáo thì làm lại được từ sổ, kể cả khi sổ đã đóng. Lệnh này không thêm phiên nào:

```bash
python -m backtest.exam forward --report 001
```

**XÁC NHẬN** chưa phải là được bỏ tiền thật: tiếp theo là paper, rồi bạn quyết định.

## Khi có trục trặc

Ý này trục trặc thì các ý khác vẫn chạy. Mã thoát 1 nghĩa là còn việc phải làm. Lệnh dừng giữa chừng thì chưa ghi gì, gõ lại là được.

| Máy nói | Làm gì |
|---|---|
| `nhánh … thiếu … file` | tải lại đúng tuần đó theo `docs/ssi_archive.md` rồi gõ lại. SSI vẫn không có thì dừng lại hỏi người dùng hôm đó sàn có nghỉ không. Có nghỉ: AI thêm ngày đó vào `config/holidays.yaml`, commit, gõ lại. Không nghỉ và người dùng đồng ý bỏ phiên đó: gõ lại kèm `--gone`, sổ ghi `thiếu dữ liệu` và từ đó không đổi được nữa |
| `kho có nến ngày … mà … hôm đó không có phiên` | lịch nghỉ sai thì sửa lịch; file đặt sai ngày thì xoá nó khỏi nhánh lưu nến |
| `chưa khai đủ ngày nghỉ năm …` | điền `config/holidays.yaml` theo thông báo của sở, commit, gõ lại |
| `đang để dành cho #12, P1 …: hỏi người dùng` | xem mục trên |
| `forward/… khác bản đã lên đó trước`, `đã bị xoá`, `không đọc được` | có người đụng vào sổ: gõ đúng các lệnh máy nêu để trả bản đúng về, rồi báo người dùng |
| `tính lại … ra khác sổ`, `… bị viết lại lịch sử?`, `Báo người dùng` | sổ bị sửa tay, hoặc máy chấm không ra lại đúng kết quả cũ. **Đừng sửa sổ cho khớp**, báo người dùng |
| `ngày nghỉ vừa sửa đã dời ngày đáo hạn` | hợp đồng của một phiên đã ghi đổi theo. Đừng trả lịch về bản sai cho khớp sổ, báo người dùng |
| `nơi khác vừa ghi`, `chưa ghi được`, `chưa chơi xong` | chưa ghi gì vào sổ: gõ lại |
| `lời duyệt chưa có trên GitHub`, `hồ sơ bị sửa sau khi duyệt`, `khác bản đã đo ở sân tập` | làm đúng như lời báo. Chưa có dòng đầu nên chưa mất gì |

## Điều cần nhớ

- Khớp lệnh, phí, stop và giới hạn rủi ro y như phòng thi, theo cấu hình của commit đã khoá. Chỉ lịch nghỉ là lấy bản mới nhất, và chỉ cho những phiên chưa ghi.
- Lịch nghỉ năm 2027 trong `config/holidays.yaml` còn thiếu nhiều ngày; chưa điền xong thì máy không ghi dòng nào của năm đó.
- Ý vô dụng vẫn có tối đa khoảng 10 % khả năng được xác nhận oan sau cả ba lần nhìn. Vì vậy còn bước paper.
- Ý tốt cũng có thể mất hai năm mới đủ bằng chứng (bảng ở `research/self_learning_design_2026-12.md`, mục 5).
