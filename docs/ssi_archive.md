# Lưu trữ nến 1 phút SSI hằng tuần

**Vì sao:** SSI chỉ giữ nến 1 phút của chỉ số VN30 khoảng 1 tháng (có từ 15/10/2026 khi kiểm ngày 16/11), và đã làm mất
dữ liệu một số HĐ cũ (VN30F2509, VN30F2512 trả rỗng dù ngày 11/11 còn tải được). Kho riêng giữ dữ liệu lại để kiểm #8
(basis quá đà), để chạy thử các ý đã qua phòng thi (`docs/chay_thu.md`) và các ý tưởng sau trên dữ liệu MỚI. Bot không đọc kho này.

**Ở đâu:** nhánh dữ liệu `claude/ssi-bar-archive` (không có code), thư mục `ssi/ohlc1m/<HĐ>/<ngày>.parquet` và
`ssi/index1m/VN30/<ngày>.parquet`. Bắt đầu từ 15/10/2026.

## Quy trình (tác vụ hẹn giờ sáng thứ Bảy làm đúng thứ tự này)

Giới hạn: chỉ ĐỌC dữ liệu thị trường qua `mcp__SSI_MCP__marketdata_list_intraday_stock_infor`; chỉ thêm / thay file
trong `ssi/` của nhánh `claude/ssi-bar-archive`; không sửa code, không đụng nhánh code hay `main`, không mở pull request. Riêng khi bước 6 báo
thiếu nến thì theo đúng chỗ dặn ở bước đó. Thư mục `forward/` của nhánh lưu trữ là sổ chạy thử do máy tự ghi: không sửa, không xoá. Không
force-push và không xoá nhánh lưu trữ: sổ và bản đầu tiên của mỗi file nến nằm trong lịch sử của nó. Không gộp nhánh này vào nhánh code (merge,
pull, pull request): ở đây không có file code nào. Lệnh nào báo GitHub không còn nhánh này, hay nó đã bị đẩy đè ⇒ dừng, báo người dùng, đừng đẩy
gì lên và đừng tạo nhánh mới (bảng cuối `docs/chay_thu.md`).

1. Thư mục làm việc: repo code (có `scripts/`). Mở worktree nhánh lưu trữ cạnh đó:

```bash
git fetch origin '+refs/heads/claude/ssi-bar-archive:refs/remotes/origin/claude/ssi-bar-archive'
git worktree prune
[ -e ../ssi-archive/.git ] || git worktree add --force -B claude/ssi-bar-archive ../ssi-archive origin/claude/ssi-bar-archive
git -C ../ssi-archive merge --ff-only origin/claude/ssi-bar-archive
```

   Lệnh cuối bị từ chối là ở đây còn commit chưa đẩy lên: `git -C ../ssi-archive pull --rebase origin claude/ssi-bar-archive` rồi làm tiếp. Phải ghi
   đủ tên nhánh: phiên cloud chỉ tải một nhánh code, gõ trơn thì git dời nến lên đầu nhánh code.

2. Danh sách lệnh tải cho tuần vừa xong (`--to` = thứ Sáu vừa qua, YYYY-MM-DD):

```bash
python scripts/ssi_archive_plan.py --to <thứ Sáu>
```

   Mỗi dòng `<mã> <range> <toDate>` là một lệnh gọi tool với `{"symbol": mã, "range": range, "toDate": toDate}`. Có dòng ⚠️ (chữ cái của năm
   chưa xác minh, sớm nhất là cuối tháng 11/2027) mà mã đó trả về rỗng ⇒ báo người dùng ngay, đừng coi là thiếu nến.

3. Lưu kết quả thô của MỖI lệnh vào một thư mục tạm NGOÀI hai repo, tên `<mã>_<YYYYMMDD>.json`: kết quả lớn bị harness
   lưu ra file ⇒ `cp` nguyên file đó; kết quả nhỏ (rỗng) ⇒ ghi nguyên văn JSON. Lỗi `RATE_LIMITED` ⇒ chờ ~1 phút, gọi
   lại một lần. Không đọc nội dung nến vào ngữ cảnh; chỉ in số tick và ngày đầu/cuối bằng python ngắn.

4. Chuyển sang Parquet vào kho lưu trữ:

```bash
python scripts/import_ssi_intraday.py <thư mục tạm> --out ../ssi-archive/ssi
```

5. Commit và push đúng các file `ssi/` mới:

```bash
git -C ../ssi-archive add ssi
git -C ../ssi-archive commit -m "lưu trữ SSI: tuần tới <thứ Sáu>"
git -C ../ssi-archive push -u origin claude/ssi-bar-archive
```

   Không có gì mới (cả tuần nghỉ) ⇒ không commit. Push bị từ chối vì nhánh trên GitHub đã đi trước ⇒
   `git -C ../ssi-archive pull --rebase origin claude/ssi-bar-archive` rồi push lại, không bao giờ thêm `--force`.

   Sau commit, kiểm dữ liệu bị nguồn sửa ngược (chỉ đọc, thêm 12/12/2026):

```bash
python scripts/audit_revisions.py --archive ../ssi-archive --git
```

6. Có ý ở bước chạy thử thì chạy thử các phiên vừa lưu, ở repo code (thêm 24/12/2026; `docs/chay_thu.md`). Lệnh tự ghi sổ lên nhánh lưu trữ,
   không phải commit hay push gì:

```bash
python -m backtest.exam forward
```

   `Chưa có ý nào ở bước chạy thử.` ⇒ xong bước này. Có báo cáo ⇒ gửi file cho người dùng mà không mở, và nhắn nguyên các dòng máy in về
   lần nhìn đó, kể cả câu `Người dùng mở lại được chiến lược: …` kèm lệnh phải gõ. Mã thoát 1, hoặc thấy
   `Kho nến mới lưu tới …; các phiên tới … chưa lưu` ⇒ tra lời báo ở bảng cuối `docs/chay_thu.md`. Hay gặp nhất là thiếu file nến:
   tải lại đúng tuần đó (bước 2–5 với `--to` = thứ Sáu của tuần đó) rồi gõ lại; vẫn thiếu thì **dừng và hỏi người dùng** hôm đó sàn có
   nghỉ không. Chỉ sau khi người dùng trả lời mới thêm ngày nghỉ vào `config/holidays.yaml` (commit và push nhánh code đang làm việc) hoặc gõ
   lại kèm `--gone <ngày đó>`. Máy bảo hỏi người dùng về các phiên 15/10/2026 → 31/03/2027 ⇒ hỏi, chưa trả lời thì cứ để vậy.

7. Báo 3–5 dòng: mỗi mã bao nhiêu tick / ngày; ngày giao dịch trong tuần thiếu nến chỉ số hoặc thiếu HĐ F1M; push có
   thành công không; `audit_revisions` có lần sửa MỚI nào (file, số nến, lệch lớn nhất) — chỉ báo, không sửa
   file. Mã chỉ số trả rỗng cả tuần trong khi có ngày giao dịch ⇒ nói rõ (có thể SSI đổi chính sách).
