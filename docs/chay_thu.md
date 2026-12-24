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

Lệnh đọc code, nến và sổ thẳng từ GitHub rồi tự ghi các dòng mới lên đó: không phải commit hay push gì, trên cloud hay trên máy của bạn cũng ra cùng kết quả. Chỉ hai thứ lấy ở
thư mục đang đứng là lịch nghỉ (`config/holidays.yaml`) và các ngày để dành (`backtest/fence.py`), nên hãy đứng ở nhánh code mới nhất và `git pull --rebase` trước. Hai máy gõ
cùng lúc cũng không ghi trùng.

**Ý vừa ĐẠT, hoặc vừa duyệt xong mà không phải thi, thì gõ lệnh này ngay hôm đó, đừng đợi thứ Bảy.** Máy chỉ đếm các phiên sau dòng đầu của sổ, nên mỗi tuần chưa có dòng đầu là
mất hẳn khoảng năm phiên. Có dòng đầu rồi thì quên gõ vài tuần không sao, miễn là nến các tuần đó đã lưu: lần sau máy ghi bù đủ. Còn nếu việc lưu nến cũng bị bỏ thì tải bù
ngay (`docs/ssi_archive.md`), vì SSI không giữ nến lâu.

## Ý vào bước này thế nào

- Ý có chữ **ĐẠT** ở phòng thi thì tự vào. Mỗi lần nhìn cần p < 0,033.
- Ý trả lời `yes` ở một trong hai câu lúc đăng ký (`docs/phong_thi.md`) thì không vào phòng thi. Bạn duyệt và lời duyệt đã lên GitHub, ở nhánh nào cũng được, thì nó vào thẳng
  đây. Nhưng mỗi lần nhìn cần p < 0,00085: chặt hơn 39 lần, vì nó chưa qua lần lọc nào. Trước khi ghi dòng đầu cho ý loại này, máy hỏi lại hai điều: luật đó đã khoá để thi
  hay đã chạy thử dưới số khác chưa, và quỹ 24 lượt có còn chỗ không. Vướng một điều thì nó chưa ghi gì.

Lần chạy đầu tiên máy chỉ ghi một dòng: đếm từ phiên nào, code nào, mức nào. Phiên đó luôn nằm sau hôm ghi và sau phiên mới nhất đã lưu. Từ lúc đó số, luật và lượt trong quỹ
của ý coi như đã dùng, y như ý đã thi. Sửa hay xoá hồ sơ, gộp hay xoá nhánh code sau đó đều không đụng được vào ý đang chạy, vì sổ chỉ tới đúng bản code đã duyệt.

**Các phiên từ 15/10/2026 tới hết 31/03/2027 đang để dành** cho #12, P1 và kiểm toán chi phí. Có ý vào bước này trước ngày đó thì máy chưa ghi gì mà bảo AI hỏi bạn: có cho chạy
thử trên các phiên ấy không? Bạn cho thì AI phải sửa luật trước, ở cả ba chỗ: CLAUDE.md mục 6b, `research/log.md` và `backtest/fence.py`. Sửa xong thì commit và push; từ đó
lệnh này phải gõ ở nhánh có chỗ sửa. Bạn không cho, hoặc chưa trả lời, thì từ tối 31/03/2027 máy mới bắt đầu, và đếm từ phiên kế tiếp sau hôm gõ lệnh. Gõ đúng tối 31/03 thì
được từ 01/04/2027, đợi tới thứ Bảy 03/04 thì chỉ được từ 05/04/2027.

## Sổ nằm ở đâu

Mỗi ý một file `forward/<số>.jsonl` trên nhánh `claude/ssi-bar-archive`, cạnh kho nến. Nhánh đó chỉ có dữ liệu, nên sổ không mất theo nhánh code. Sổ chỉ được dài thêm:

- **Đừng xoá nhánh đó, đừng force-push, đừng gộp nó vào nhánh code, đừng sửa sổ bằng tay.** Chỉ những gì máy tự ghi mới tính. Ai sửa, xoá hay thêm dòng thì lần chạy sau máy
  thấy, dừng ý đó lại và nêu cách trả bản đúng về.
- Có ai đẩy đè một bản cũ lên nhánh đó, hay xoá nó rồi tạo lại, thì máy nào từng gõ một lệnh của phòng thi trước đó sẽ nhận ra và dừng. Máy mới tinh thì không biết được, nên
  vẫn cần nhờ GitHub giữ hộ (đoạn dưới).
- Tuần nào máy cũng chơi lại từ dòng đầu rồi so với sổ. Khác một dòng là dừng và báo, không ghi thêm gì.
- SSI thỉnh thoảng sửa ngược nến cũ, nên máy luôn dùng bản đầu tiên được lưu sau khi phiên đó xong.

Nên nhờ GitHub giữ giúp nhánh này, làm một lần: Settings → Rules → Rulesets → New branch ruleset, Enforcement status chọn **Active**, mục Target branches thêm mẫu tên
`claude/ssi-bar-archive`, bật **Restrict deletions** và **Block force pushes**, để trống danh sách được bỏ qua. Đừng bật các ô khác, nhất là Require linear history: máy không ghi
được sổ nữa. Kho riêng tư (private) cần gói trả tiền mới có mục này.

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

`python -m backtest.exam list` cho biết mỗi ý đang ở đâu, còn bao nhiêu phiên tới lần nhìn sau, và có đang kẹt không.

## Khi tới một lần nhìn

Máy in số lệnh, tổng lãi ròng (tính bằng số lần biên độ ngày trung bình), p và một chữ, đồng thời ghi báo cáo chi tiết vào thư mục `phong-thi` trong thư mục người dùng
của máy đang chạy. Chạy trên cloud thì AI gửi file cho bạn mà không mở. **Chỉ bạn mở báo cáo**, và đừng dán nó vào phiên AI trước khi sổ đóng.

Mất báo cáo thì làm lại được từ sổ, kể cả khi sổ đã đóng. Lệnh này không thêm phiên nào:

```bash
python -m backtest.exam forward --report 001
```

**XÁC NHẬN** chưa phải là được bỏ tiền thật: tiếp theo là paper, rồi bạn quyết định.

## Lượt thứ hai, khi bạn muốn mở lại một chiến lược bị khoá

Ý đã XÁC NHẬN rồi chạy trong bot, tới khi tổng lãi tụt 200 điểm thì bot khoá nó (`docs/runner.md`, mục "Luật tự tắt"). Muốn mở lại, ý đó phải qua một lượt chạy thử nữa trên
những phiên sau lúc bị khoá. Mỗi ý được một lần.

- **Chỉ người dùng bắt đầu được lượt này**, bằng lệnh `scripts/strategy_switch.py reopen` trên máy chạy bot. Lệnh `forward` hằng tuần không tự bắt đầu, nhưng đã có dòng đầu rồi
  thì nó ghi tiếp như mọi sổ khác.
- Sổ riêng, tên có thêm `-2`: `forward/001-2.jsonl`. Cùng code đã khoá, cùng mức p, cùng ba mốc 120 / 240 / 480 như lượt đầu. Làm lại báo cáo: `--report 001-2`.
- Không mất thêm số hay lượt trong quỹ, và kết quả không thay chữ của lượt đầu.
- Ra XÁC NHẬN thì máy in sẵn lệnh để người dùng bỏ khoá: phiên AI thứ Bảy nhắn lại câu đó. Ra KHÔNG XÁC NHẬN hay CODE HỎNG thì chiến lược bị khoá hẳn.

## Khi có trục trặc

Ý này trục trặc thì các ý khác vẫn chạy. Mã thoát 1 nghĩa là còn việc phải làm. Lệnh dừng giữa chừng, kể cả mất mạng hay tắt máy, thì cứ gõ lại đúng lệnh đó: chưa ghi thì máy ghi,
ghi rồi thì máy không ghi trùng.

| Máy nói | Làm gì |
|---|---|
| `nhánh … thiếu … file` | tải lại đúng tuần đó theo `docs/ssi_archive.md` rồi gõ lại. SSI vẫn không có thì dừng lại hỏi người dùng hôm đó sàn có nghỉ không. Có nghỉ: AI thêm ngày đó vào `config/holidays.yaml`, commit, push, gõ lại. Không nghỉ: cho người dùng biết cái giá máy nêu. Thường là mất đúng phiên đó; riêng phiên cuối trước khi đổi hợp đồng thì ít nhất mười phiên sau nó cũng không được đếm. Người dùng đồng ý bỏ thì gõ lại kèm `--gone` và đúng ngày đó, ví dụ `--gone 2027-04-27`. Ghi vào sổ rồi là không đổi được nữa; ngày khác còn thiếu thì máy vẫn dừng lại hỏi |
| `Kho nến mới lưu tới …; các phiên tới … chưa lưu` | gõ giữa tuần thì câu này bình thường, không phải làm gì. Gõ sau khi lưu nến thứ Bảy mà vẫn thấy nó thì nến tuần đó chưa lên GitHub, dù mã thoát là 0: làm lại bước 2–5 của `docs/ssi_archive.md` rồi gõ lại |
| `kho có nến ngày … mà … hôm đó không có phiên` | lịch nghỉ sai thì sửa lịch; file đặt sai ngày thì xoá nó khỏi nhánh lưu nến |
| `chưa khai đủ ngày nghỉ năm …` | điền `config/holidays.yaml` theo thông báo của sở, commit, push, gõ lại. Không push thì thứ Bảy sau phiên AI mới lại kẹt đúng chỗ này |
| `đang để dành cho #12, P1 …: hỏi người dùng` | xem mục trên |
| `ở nhánh đang đứng các phiên đó vẫn đang để dành` | người dùng đã cho dùng các phiên ấy, nhưng chỗ sửa `backtest/fence.py` nằm ở nhánh khác: gộp nhánh đó về rồi gõ lại |
| `là cùng một luật với ý …` | luật này đã khoá để thi hay đã chạy thử dưới số khác, và mỗi luật chỉ được một lần. Làm theo lời báo (xoá hồ sơ thì xoá ở mọi nhánh đang có nó), nói cho người dùng biết |
| `đã hết quỹ 24 ý` | hai nhánh cùng xin lượt cuối; máy nêu các lượt đang nằm ở nhánh khác. Hỏi người dùng giữ ý nào; ý kia thì gỡ hồ sơ và dòng lần thử của nó ở mọi nhánh đang có nó, commit, push. Lượt nằm ở một nhánh chưa đẩy lên của máy này thì đẩy nhánh đó, hoặc xoá nó nếu bỏ hẳn |
| `có 2 dòng lần thử của ý …` | gộp nhánh nên một ý bị đếm hai lần: xoá dòng thừa trong `research/log.md`, commit, push, gõ lại |
| `forward/… khác bản máy đã ghi`, `forward/… đã bị xoá`, `forward/… không đọc được` | có người đụng vào sổ: gõ đúng các lệnh máy nêu để trả bản đúng về, rồi báo người dùng |
| `exam/… đã bị xoá`, `exam/… đã bị ghi đè` | có người đụng vào khoá của phòng thi, không phải sổ. **Dừng, đừng tạo lại tag**, báo người dùng. Chưa gỡ xong thì không ý nào được ghi thêm phiên |
| `forward/… không phải do máy ghi, hoặc nhánh đó đã bị viết lại lịch sử` | báo người dùng trước. Ai đó chép nhầm một file vào thì xoá file đó đi. Lịch sử nhánh bị viết lại thì **đừng xoá**: đó có thể là bản duy nhất còn lại |
| `GitHub không còn nhánh claude/ssi-bar-archive`, `… đã bị đẩy đè, hoặc bị xoá rồi tạo lại` | **dừng, đừng đẩy gì lên, đừng tạo nhánh mới**, dán nguyên lời báo cho người dùng. Tìm xem máy nào giữ bản mới nhất (thư mục `ssi-archive`). Người dùng đồng ý rồi mới gõ lệnh máy nêu, ở đúng máy đó. (Người dùng cố ý viết lại nhánh và chịu mất phần cũ thì mới gõ `git update-ref -d refs/phong-thi/nhanh-nen`, trên từng máy, sau khi máy đó đã báo) |
| `tính lại … ra khác sổ`, `… bị viết lại lịch sử?`, `Báo người dùng` | sổ bị sửa tay, hoặc máy chấm không ra lại đúng kết quả cũ. **Đừng sửa sổ cho khớp**, báo người dùng |
| `ngày nghỉ vừa sửa đã dời ngày đáo hạn` | hợp đồng của một phiên đã ghi đổi theo. Đừng trả lịch về bản sai cho khớp sổ, báo người dùng |
| `nơi khác vừa ghi`, `chưa ghi được`, `chưa chơi xong` | chưa ghi gì vào sổ: gõ lại |
| `git … lỗi: …`, hoặc gõ lại mấy lần vẫn `chưa ghi được` | mạng, hoặc đăng nhập GitHub (hay gặp: `could not read Username`, `403`), hoặc đồng hồ của máy sai xa quá (`certificate`). Trên máy của bạn thì gõ lệnh thử đăng nhập ở `docs/phong_thi.md`, mục "Chuẩn bị", bước 2, đăng nhập xong rồi gõ lại lệnh cũ. Trên cloud thì đợi vài phút rồi gõ lại |
| `chưa commit: …` | thư mục đang đứng có file sửa dở: commit chúng, hoặc bỏ chỗ sửa, rồi gõ lại |
| `chỉ ý đã được XÁC NHẬN mới mở lại được`, `không có sổ chạy thử nào` | lệnh `reopen` từ chối: ý chưa qua xong lượt đầu, hoặc chưa bao giờ chạy thử. Không có đường vòng nào khác |
| `… ở đây khác bản đã được XÁC NHẬN` | code chiến lược đã sửa sau khi được xác nhận. Trả file đó về bản cũ (nhờ AI), hoặc đăng ký bản mới như một ý mới trong file mang tên khác |
| `theo đồng hồ của máy này thì chỉ đếm được từ phiên …`, `… theo đồng hồ của máy này hôm nay đã là …` | ngày giờ của máy sai (hay gặp khi máy hết pin), hoặc nhiều tuần chưa lưu nến. Chưa ghi gì và chưa mất lượt: sửa ngày giờ, hoặc lưu nến, rồi gõ lại |
| `… bắt đầu từ …, trước lúc chiến lược bị khoá` | ý đã dùng mất lượt thứ hai cho một lần khoá trước: không mở lại được nữa |
| `chưa biết đã ghi được chưa` | mất mạng ngay sau khi đẩy: gõ lại. Đã ghi xong mà lần nhìn chưa kịp in ra thì máy chỉ lệnh xem lại (`--report`) |
| `lời duyệt chưa có trên GitHub`, `hồ sơ bị sửa sau khi duyệt`, `khác bản đã đo ở sân tập` | làm đúng như lời báo rồi gõ lại **ngay hôm đó**. Sổ chưa có dòng đầu nên chưa hỏng gì, nhưng mỗi ngày chậm là mất hẳn một phiên |

## Điều cần nhớ

- Khớp lệnh, phí, stop và giới hạn rủi ro y như phòng thi, theo cấu hình của commit đã khoá. Chỉ lịch nghỉ là lấy bản mới nhất, và chỉ cho những phiên chưa ghi.
- Lịch nghỉ năm 2027 trong `config/holidays.yaml` còn thiếu nhiều ngày; chưa điền xong thì máy không ghi dòng nào của năm đó.
- Ý vô dụng vẫn có tối đa khoảng 10 % khả năng được xác nhận oan sau cả ba lần nhìn. Vì vậy còn bước paper.
- Ý tốt cũng có thể mất hai năm mới đủ bằng chứng (bảng ở `research/self_learning_design_2026-12.md`, mục 5).
