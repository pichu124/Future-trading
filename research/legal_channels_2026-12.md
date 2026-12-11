# Kênh giao dịch hợp pháp và khả năng tự động hoá cho cá nhân ở Việt Nam (ngoài VN30F intraday)

*Ngày nghiên cứu: 03/12/2026. Chỉ đọc web công khai, không đăng nhập, không gọi tool tài khoản hay đặt lệnh.*

## 0. Phương pháp và giới hạn (đọc trước)

- **Môi trường bị chặn mạng:** WebFetch và curl tới `vsd.vn`, `vsdc.vn`, `hnx.vn`, `mxv.com.vn`, `sbv.gov.vn`, `thuvienphapluat.vn`, `luatvietnam.vn`, `dms.gov.vn`, `chinhphu.vn`, `vietstock.vn`, `vneconomy.vn` đều lỗi DNS/proxy. **Mọi khẳng định dưới đây lấy từ đoạn trích (snippet) và tóm tắt của WebSearch**, không phải từ việc đọc toàn văn. Phần tóm tắt của công cụ tìm kiếm có thể diễn giải sai. Trước khi dựa vào bất kỳ con số nào để code hoặc để quyết định pháp lý, phải mở văn bản gốc.
- Ký hiệu: ✅ = nhiều nguồn khớp nhau, hoặc nguồn chính thức xuất hiện trong snippet; ⚠️ = một nguồn, hoặc nguồn thương mại; ❓ = không xác minh được hoặc các nguồn mâu thuẫn.
- "Ngày" ghi theo ngày bài viết hoặc văn bản khi snippet cho biết. URL dẫn đúng như kết quả tìm kiếm trả về.
- Đây không phải tư vấn pháp lý. Các chỗ xám về pháp lý (đặc biệt là forex) nên hỏi luật sư.

---

## 1. VN30F giữ qua đêm hoặc nhiều ngày

### 1.1 Hạ tầng và mã hợp đồng sau KRX
- ✅ Hệ thống KRX vận hành chính thức từ **05/05/2025**, dùng chung cho HOSE, HNX và VSDC, có cả phái sinh. KRX đổi cách gọi tên hợp đồng tương lai, quy định rõ hơn về ký quỹ tại VSDC và cách thu phí quản lý vị thế.
  - https://www.sggp.org.vn/hose-chinh-thuc-van-hanh-he-thong-krx-tu-hom-nay-5-5-2025-post793766.html (05/05/2025)
  - https://tuoitre.vn/nld/krx-system-officially-goes-live-19625050517142482.htm (05/05/2025)
  - https://vietnamnews.vn/Economy/1717047/krx-system-officially-goes-live.html
- ✅ Mã mới có dạng `41I1` + năm + tháng + `000`. Ví dụ: `41I1F6000` là tháng 6/2025 (MBS), `41I1FC000` là tháng 12/2025, `41I1G3000` là tháng 3/2026 (TradingView), `41I1G9000` là tháng 9/2026 (Vietstock). Các ví dụ này **khớp với quy tắc trong CLAUDE.md** (F=2025, G=2026; C=tháng 12).
  - https://mbs.com.vn/files/uploads/2025/05/1.-Quy-dinh-giao-dich-hdtl-csvn30.pdf
  - https://www.tradingview.com/symbols/HNX-VN301!/contracts
  - https://finance.vietstock.vn/chung-khoan-phai-sinh/41I1G9000/hdtl-tong-quan.htm
- ✅ Hệ số nhân 100.000 đ/điểm, biên độ ±7% (MBS và các CTCK). Tháng niêm yết: tháng hiện tại, tháng kế tiếp và hai tháng cuối của hai quý tiếp theo.

### 1.2 Ký quỹ ban đầu (IM) của VSDC
- ✅ **17%** là mức VSDC áp dụng từ **15/12/2022** (tăng từ 13%). Nhiều trang CTCK cập nhật năm 2026 vẫn ghi 17%: VPBankS, DSC (bài cập nhật khoảng 10/2026), thuvienchungkhoan.
  - https://thoibaotaichinhvietnam.vn/dieu-chinh-ty-le-ky-quy-ban-dau-hop-dong-tuong-lai-chi-so-vn30-118525.html
  - https://vsd.vn/en/ad/154564 (IM hiệu lực 18/11/2022), https://vsd.vn/en/ad/159490 (IM hiệu lực 16/06/2023)
  - https://hdsd.vpbanks.com.vn/phai-sinh/quy-dinh-giao-dich-phai-sinh/quy-dinh-ve-hdtl-chi-so-vn30
  - https://www.dsc.com.vn/kien-thuc/1-hop-dong-phai-sinh-bao-nhieu-tien
- ⚠️ VSDC ra thông báo IM **hằng tháng** cho từng hợp đồng VN30 và VN100. Các tiêu đề thấy được có hiệu lực từ 22/05/2026, 17/07/2026, 21/08/2026, 18/09/2026 và **16/10/2026**. Snippet không hiện bảng số, nên ❓ **chưa xác minh được IM đang áp dụng cho từng mã 41I1 tháng 12/2026**. Mục cần đọc: https://vsdc.vn/vi/tin-thi-truong-phai-sinh (ví dụ https://vsdc.vn/vi/ad/195941).
- ⚠️ CTCK thường đặt IM cao hơn VSDC, từ khoảng 18% đến 24% (KBSV ghi 18%, VNDIRECT 17,5%, một số nơi 20–24%). → Bot phải đọc IM thực tế từ broker, không dùng hằng số.
- Hệ quả khi giữ qua đêm (tự tính): một phiên chạm biên ±7% làm lỗ 7/17 ≈ **41% IM** ở mức VSDC (khoảng 29–39% nếu broker áp IM 18–24%). Gap qua đêm không có stop nào chặn được, nên size vị thế qua đêm phải tính theo kịch bản chạm biên.

### 1.3 Phí giữ qua đêm
- ✅⚠️ **Phí quản lý vị thế (phí bù trừ theo vị thế qua đêm): 2.550 đ/hợp đồng/tài khoản/ngày.** Nguồn: tin go-live KRX (Tuổi Trẻ/NLĐ) và DSC.
- ⚠️ **Phí quản lý tài sản ký quỹ: 0,0024%/tháng trên giá trị luỹ kế số dư ký quỹ**, tối thiểu 100.000 đ và tối đa 1,6 triệu đ/tháng (DSC và một nguồn khác). ❓ Chưa thấy biểu phí gốc của VSDC.
- Thuế và phí giao dịch của CTCK: không thuộc phạm vi tra cứu ở đây (xem `settings.yaml`).

### 1.4 Gọi ký quỹ
- ✅ Ngưỡng gọi ký quỹ do **từng CTCK** đặt dựa trên "tỷ lệ sử dụng tài sản ký quỹ (Rtt)", không thấy một quy định thống nhất nào của VSDC.
  - FPTS: Rtt ≥ 80% thì không được mở vị thế mới; 90% là ngưỡng cảnh báo; 100% là ngưỡng xử lý (đóng bắt buộc). https://fpts.com.vn/customer-service/securities-trading/derivatives-trading-guide/margin-requirements/
  - DSC: cảnh báo khi 80% ≤ Rtt < 85%, có tối đa 3 ngày để bổ sung. https://www.dsc.com.vn/dich-vu/trang-thai-va-cac-nguong-kiem-soat-khi-giao-dich-ky-quy
  - Quy chế bù trừ và thanh toán phái sinh của VSDC: Quyết định 26/QĐ-HĐTV/2025. https://luatvietnam.vn/chung-khoan/quyet-dinh-26-qd-hdtv-2025-quy-che-bu-tru-va-thanh-toan-giao-dich-chung-khoan-phai-sinh-tai-tong-cong-ty-luu-ky-va-bu-tru-chung-khoan-viet-nam-397950-d1.html (❓ chưa đọc toàn văn)
- → Nếu bot giữ qua đêm, `risk_manager` cần theo dõi Rtt do broker trả về và chặn mở vị thế trước ngưỡng của broker đó.

### 1.5 Giới hạn vị thế
- ✅ **Cá nhân: 5.000 hợp đồng/tài khoản; tổ chức: 10.000; nhà đầu tư chuyên nghiệp: 20.000.** Thông báo của VSDC ngày 10/01/2025 cho VN100F, căn cứ công văn 123/UBCK-PTTT ngày 08/01/2025. Với VN30F, KBSV, SSI và HSC cũng ghi 5.000 cho cá nhân.
  - https://www.vsd.vn/en/ad/178512
  - https://www.ssi.com.vn/en/individual-customer/key-information-to-manage-derivatives-trading-account
- Giới hạn lệnh: VN100F tối đa 500 hợp đồng/lệnh (HSC). Giới hạn lệnh của VN30F không thấy trong snippet ❓.

### 1.6 Tự động hoá
- Các kênh API đã ghi trong CLAUDE.md (DNSE LightSpeed V2, SSI FastConnect V3, TCBS) phục vụ VN30F, nên giữ qua đêm không đòi hỏi kênh mới. Thay đổi chính là **logic rủi ro** (gap, phí qua đêm, Rtt, roll). ❓ Chưa kiểm adapter hiện có có hỗ trợ mã VN100 hay không.

---

## 2. Hợp đồng tương lai trái phiếu Chính phủ (HNX)

- ✅ **Về mặt pháp lý vẫn còn niêm yết nhưng gần như chết thanh khoản.**
  - Tháng 12/2024: kỳ hạn 5 năm và 10 năm không có giao dịch. https://vneconomy.vn/thang-12-hop-dong-tuong-lai-trai-phieu-chinh-phu-ky-han-05-nam-va-10-nam-khong-co-giao-dich.htm
  - Tháng 1/2025: tiếp tục không có giao dịch. https://vneconomy.vn/thang-1-2025-hop-dong-tuong-lai-trai-phieu-chinh-phu-tiep-tuc-khong-co-giao-dich.htm
  - Tháng 2/2026: không có giao dịch, **OI cuối tháng = 0**. https://baodautu.vn/giao-dich-hop-dong-tuong-lai-vn30-giam-gan-20-trong-thang-22026-d538917.html
  - Trang Vietstock của GB10F2512 hiện trạng thái ngừng giao dịch. https://finance.vietstock.vn/chung-khoan-phai-sinh/GB10F2512/hop-dong-tuong-lai.htm
- ❓ Chưa thấy số liệu từ tháng 3 đến tháng 11/2026. Chưa thấy thông báo hủy niêm yết.
- Mẫu hợp đồng vẫn có trên trang CTCK (MBS 2025: https://mbs.com.vn/files/uploads/2025/05/2.-Quy-dinh-giao-dich-hdtl-tpcp.pdf). Giới hạn vị thế VGB10 xem https://vsd.vn/en/ad/77550.
- **Kết luận cho bot:** KL/ngày ≈ 0, nên không thể giao dịch thuật toán.

---

## 3. Sở Giao dịch Hàng hoá Việt Nam (MXV)

### 3.1 Pháp lý — có văn bản mới năm 2026
- ✅ **Nghị định 302/2026/NĐ-CP** ký ngày **01/08/2026**, hiệu lực **15/09/2026**, gồm 5 chương 42 điều. Nghị định **thay thế NĐ 158/2006 và NĐ 51/2018** (theo Điều 40, như snippet trích).
  - https://dms.gov.vn/tin-chi-tiet/-/chi-tiet/ban-hanh-nghi-dinh-quy-dinh-chi-tiet-hoat-dong-mua-ban-hang-hoa-qua-so-giao-dich-hang-hoa-17850-1.html (Bộ Công Thương)
  - https://luatvietnam.vn/tin-van-ban-moi/tu-15-9-2026-lan-dau-tien-so-giao-dich-hang-hoa-phai-co-von-dieu-le-toi-thieu-1500-ty-dong-186-111173-article.html
  - https://anninhthudo.vn/quy-dinh-moi-ve-mua-ban-qua-so-giao-dich-hang-hoa-post662428.antd
  - Điểm chính: vốn điều lệ tối thiểu của Sở tăng lên 1.500 tỷ đ; giám sát dữ liệu theo thời gian thực về Bộ Công Thương (ký quỹ, giới hạn vị thế, biên độ). **"Khách hàng" được định nghĩa là tổ chức hoặc cá nhân giao dịch thông qua thành viên**, nên cá nhân được tham gia. Liên thông với sở nước ngoài chỉ được đi qua một sở trong nước đã đăng ký liên thông; thanh toán ra nước ngoài phải qua TCTD được phép kinh doanh ngoại hối.
  - ⚠️ Một trang (rvpadvertisingnetwork.com) nói NĐ 302 "cấm tuyệt đối" giao dịch qua Sở. Điều này **mâu thuẫn với mọi nguồn chính thống**, nên coi là không đáng tin.
- ✅ **Thông tư 47/2026/TT-BCT** (ngày 03/09/2026, hiệu lực 15/09/2026) quy định hồ sơ, chế độ báo cáo và kết nối dữ liệu; thay thế TT 38/2013/TT-BCT. https://baotintuc.vn/kinh-te/bo-cong-thuong-ban-hanh-quy-dinh-moi-ve-so-giao-dich-hang-hoa-20260903185622926.htm
- ✅ **NĐ 330/2025/NĐ-CP** (hiệu lực 18/12/2025) quy định riêng về Sở GDHH **trong Trung tâm tài chính quốc tế**, không thay thế NĐ 158. https://luatvietnam.vn/tai-chinh/nghi-dinh-330-2025-nd-cp-ve-so-giao-dich-hang-hoa-tai-trung-tam-tai-chinh-quoc-te-421933-d1.html
- ⚠️ Dự án **Luật Giao dịch hàng hoá phái sinh** đang lấy ý kiến và có trong chương trình lập pháp 2026. Bộ Công Thương cũng có đề án phát triển thị trường hàng hoá phái sinh giai đoạn 2026–2030.
  - https://moit.gov.vn/du-thao-van-ban/lay-y-kien-doi-voi-ho-so-chinh-sach-luat-giao-dich-hang-hoa-phai-sinh.html
  - https://moit.gov.vn/van-ban-phap-luat/van-ban-phap-quy/quyet-dinh-phe-duyet-de-an-phat-trien-thi-truong-giao-dich-hang-hoa-phai-sinh-tai-viet-nam-giai-doan-2026-2030-dinh-huon2.html (❓ số quyết định)
- ⚠️ Quy mô: khoảng 50.000 tài khoản khách hàng tính đến 6/2026, trong đó cá nhân chiếm khoảng 99,9% (daibieunhandan / tapchicongthuong, theo snippet). Năm 2025, giá trị giao dịch bình quân khoảng 7.500 tỷ đ/phiên và bạch kim dẫn đầu thanh khoản. https://nhandan.vn/ocop/nam-2025-thanh-khoan-lap-dinh-thi-truong-giao-dich-hang-hoa-buoc-vao-giai-doan-truong-thanh-post936316.html

### 3.2 Danh mục sản phẩm
- ✅ Hơn 40 sản phẩm liên thông với CME, CBOT, NYMEX, COMEX, ICE (US/EU/SG), cùng các sở khác. Có 4 nhóm: nông sản, nguyên liệu công nghiệp, kim loại, năng lượng. https://www.finhay.com.vn/mat-hang-giao-dich-phai-sinh
- ✅ **Năng lượng:** WTI tiêu chuẩn (CLE), **WTI micro (MCL)**, WTI mini, Brent (ICE EU), **Brent mini (ICE Singapore)**, khí tự nhiên mini. https://nhandan.vn/mxv-trien-khai-giao-dich-hop-dong-nang-luong-mini-va-micro-post675072.html. ⚠️ Finhay và Nhân Dân ghi sàn gốc của Brent khác nhau.
- ✅ **Kim loại:** bạc (tiêu chuẩn, mini, micro SIL), đồng (tiêu chuẩn, mini, micro), bạch kim (PLE), quặng sắt, nhôm COMEX. Ngoài ra có **ACM Nano** (bạc SI5CO, bạch kim PL1NY, đồng CP2CO) theo các quyết định 373 (29/04/2025) và 383 (06/05/2025) của MXV. https://en.mxv.com.vn/trading/margin.html
- ❌ **VÀNG: không có.** APEX (một thành viên của MXV) viết rằng MXV không niêm yết và không được phép giao dịch HĐTL vàng; Finhay cũng ghi MXV không giao dịch vàng cho cá nhân. Danh sách ACM Nano không có vàng.
  - https://apex.vn/bai-viet/hop-dong-tuong-lai-vang/
  - ⚠️ Một nguồn yếu liệt kê vàng trong danh mục MXV, nhưng không có chi tiết nào để kiểm tra.
  - Đáng chú ý: NHNN (8/2026) đang xem xét ba phương án sàn vàng, trong đó có phương án **"cho phép đưa vàng vào giao dịch trên Sở giao dịch hàng hoá"**, nhưng chưa chốt (xem mục 4).
- **Nông sản:** ngô (kể cả ngô micro MZC), đậu tương, lúa mì, cà phê, đường, ca cao, bông… (Finhay). Danh sách đầy đủ ❓ cần đọc trên mxv.com.vn.

### 3.3 Ký quỹ, giờ giao dịch, phí
- ⚠️ MXV điều chỉnh mức ký quỹ ban đầu thường xuyên (có các quyết định ngày 10/08, 11/08, 24/08, 26/08, 27/08, 03/09 và 17/09/2026), tính bằng USD rồi quy đổi theo tỷ giá do MXV công bố.
  - https://fintex.net.vn/mxv-cap-nhat-muc-ky-quy-giao-dich-hang-hoa-17-09-2026/
  - https://sps360.vn/cap-nhat-muc-ky-quy-giao-dich-hang-hoa-ngay-26-08-2026
- ⚠️ **Khách cá nhân phải ký quỹ 120% mức ký quỹ cơ sở; ký quỹ duy trì là 100%.** Ví dụ: bạc Nano có ký quỹ cơ sở 300 USD (≈7,7 triệu đ); ngô micro 125 USD (cá nhân ≈150 USD). https://www.finhay.com.vn/ty-le-ky-quy-bac-nano-la-bao-nhieu (các con số VND trong bài không khớp nhau ❓)
- ⚠️ NĐ 302 có mức "ký quỹ tối thiểu 5%" theo tiêu đề của vnen.vn, nhưng chưa rõ áp dụng thế nào ❓.
- ⚠️ Giờ giao dịch theo giờ của sở gốc, gần 23–24 giờ/ngày từ thứ Hai đến thứ Sáu đối với năng lượng micro/mini (Nhân Dân). Khung giờ cụ thể theo giờ VN cho năm 2026 ❓.
- Phí giao dịch: có bảng phí của AnfinX (https://hanghoa.anfin.vn/blog/phi-giao-dich-hang-hoa-phai-sinh/) nhưng chưa đọc được con số ❓. Có thêm phí sử dụng dữ liệu (mẫu hợp đồng thành viên khoảng năm 2022).

### 3.4 Thành viên kinh doanh, API, giao dịch thuật toán
- ✅ Cá nhân **không** mở tài khoản trực tiếp tại MXV hay CQG mà phải qua **thành viên kinh doanh hoặc môi giới**. Ví dụ: FireAnt (thành viên số 048), AnfinX (số 068), VMEX, APEX, Gia Cát Lợi, HCT, SPS, Amber (AXC)…
  - https://commodities.fireant.vn/, https://hanghoa.anfin.vn/
- ⚠️ **Nền tảng: CQG** được cho là "phần mềm giao dịch duy nhất" dùng cho giao dịch liên thông tại VN; một số thành viên có app riêng (AnfinX, NewTrading của Newgen).
  - https://giacatloi.vn/phan-mem-cqg/
  - https://newgen.com.vn/products/newtrading
- ❓ **API cho khách cá nhân: KHÔNG tìm thấy bằng chứng.** Không thấy thành viên nào công bố Open API hay API Python cho khách lẻ. Thông tin duy nhất liên quan là Newgen (nhà bán phần mềm) cho rằng năm 2025, khi liên thông với ACM, MXV "lần đầu cho phép **thành viên** đặt lệnh qua API". CQG có API thương mại riêng (kiến thức chung, chưa kiểm ở đây), nhưng thành viên VN có cấp quyền cho khách lẻ dùng hay không thì ❓, phải hỏi trực tiếp từng thành viên.
- ⚠️ **Thuật toán:** chưa thấy văn bản nào cấm riêng giao dịch thuật toán. MXV có "Hướng dẫn tuân thủ các quy định về hành vi trong giao dịch", **cấm mọi hành vi lạm dụng thị trường** (có nêu front running và money pass), áp dụng cho cả thành viên lẫn khách hàng. Vi phạm có thể bị xử lý **kể cả khi do thiếu kiểm soát**, với các mức phạt tiền, đình chỉ, chấm dứt dịch vụ. https://mxv.com.vn/van-ban/f2917/huong-dan-vv-tuan-thu-cac-quy-dinh-ve-hanh-vi-trong-giao-dich.pdf. → Bot đặt và huỷ lệnh dày đặc có rủi ro bị xếp vào spoofing hoặc wash trade.

---

## 4. Vàng

- ✅ **"Sàn vàng" và kinh doanh vàng tài khoản bị cấm từ 30/03/2010.** Căn cứ là Thông báo 369/TB-VPCP ngày 30/12/2009; tài khoản vàng ở nước ngoài phải tất toán trước 30/06/2010 (TT 10/2010/TT-NHNN).
  - https://vneconomy.vn/cham-dut-hoat-dong-cac-san-giao-dich-vang-tren-toan-quoc.htm
  - https://www.mayerbrown.com/pt/insights/publications/2010/01/vietnam-orders-goldtrading-floors-to-be-shut-by-en
  - https://vneconomy.vn/them-3-thang-de-dong-tai-khoan-kinh-doanh-vang-o-nuoc-ngoai.htm
- ✅ **NĐ 24/2012/NĐ-CP** có phạm vi điều chỉnh gồm cả "kinh doanh vàng trên tài khoản" và "phái sinh về vàng". ❓ Chưa đọc được nguyên văn Điều 19 (hành vi bị cấm).
- ✅ **NĐ 232/2025/NĐ-CP** (hiệu lực 10/10/2025) bỏ độc quyền nhà nước về sản xuất vàng miếng; DN và NHTM được cấp phép có điều kiện. Phái sinh vàng của NHTM thực hiện theo Điều 112 Luật các TCTD (snippet), nghĩa là chỉ ngân hàng được làm, không có kênh sàn cho cá nhân ❓.
  - https://en.baochinhphu.vn/viet-nam-ends-state-monopoly-on-gold-bar-production-111250827103547476.htm
  - https://www.vietnam-briefing.com/news/ending-monopoly-vietnams-gold-market-opens-to-private-players.html/
- ✅ **NĐ 390/2026/NĐ-CP** (ngày và hiệu lực 16/10/2026, theo snippet) tiếp tục sửa NĐ 24. Ngưỡng giao dịch vàng/ngày phải thanh toán không dùng tiền mặt giảm từ 20 triệu xuống **5 triệu đ**; vàng trang sức, mỹ nghệ không còn là ngành nghề kinh doanh có điều kiện.
  - https://xaydungchinhsach.chinhphu.vn/nghi-dinh-so-390-2026-nd-cp-sua-doi-bo-sung-quy-dinh-quan-ly-hoat-dong-kinh-doanh-vang-119261017180443142.htm
  - https://thuvienphapluat.vn/chinh-sach-phap-luat-moi/vn/ho-tro-phap-luat/chinh-sach-moi/104156/02-chinh-sach-moi-ve-vang-co-hieu-luc-tu-thang-02-nam-2026
- ⚠️ Xử phạt hành chính: **NĐ 340/2025/NĐ-CP** (hiệu lực 09/02/2026, thay NĐ 88/2019 và NĐ 143/2021). Mức phạt tối đa trong lĩnh vực vàng là 400 triệu đ; cá nhân mua bán vàng miếng với tổ chức không có giấy phép bị phạt tới 20 triệu đ.
  - https://plo.vn/ca-nhan-mua-ban-vang-mieng-voi-to-chuc-khong-co-giay-phep-se-bi-phat-toi-20-trieu-dong-post889073.html
  - https://vneconomy.vn/nam-nhom-che-tai-xu-phat-kinh-doanh-vang-sai-quy-dinh.htm
- ⚠️ **Sàn hoặc Sở giao dịch vàng quốc gia: CHƯA thành lập.** Thủ tướng giao NHNN nghiên cứu (công điện tháng 1/2026). NHNN từng đề xuất "chưa thành lập trong giai đoạn hiện nay" (vietnambiz, khoảng 8/2026). Có ba phương án: (1) sàn vàng quốc gia, (2) đưa vàng lên Sở GDHH, (3) phương án khác. Giai đoạn đầu dự kiến chỉ giao dịch vàng vật chất trong nước và chưa có lịch thí điểm.
  - https://vietnambiz.vn/nhnn-de-xuat-thu-tuong-chua-thanh-lap-san-giao-dich-vang-trong-giai-doan-hien-nay-2026813111154855.htm
  - https://doanhnghiephoinhap.vn/ngan-hang-nha-nuoc-nghien-cuu-lo-trinh-thanh-lap-san-giao-dich-vang-115601.html
  - https://thuvienphapluat.vn/chinh-sach-phap-luat-moi/vn/ho-tro-phap-luat/chinh-sach-moi/104049/khan-truong-de-xuat-thanh-lap-san-giao-dich-vang-quoc-gia-trong-thang-1-2026
- ❓ **Chứng chỉ quỹ hay ETF vàng:** không tìm thấy quỹ nào được cấp phép tại VN.
- **Kênh hợp pháp còn lại cho cá nhân:** mua bán vàng miếng hoặc nhẫn vật chất tại tổ chức có giấy phép (thanh toán không dùng tiền mặt nếu ≥ 5 triệu đ/ngày). **Không có API, không có đòn bẩy, chênh lệch mua–bán lớn ⇒ không phù hợp để bot giao dịch.**

---

## 5. Ngoại hối

- ✅ **NHNN (báo cáo Quốc hội, khoảng 5/2025): "hoạt động sàn Forex không thuộc phạm vi hoạt động ngoại hối được phép"**, NHNN không cấp phép cho sàn nào, và **việc thanh toán hay chuyển tiền ra nước ngoài cho giao dịch sàn Forex là giao dịch không được phép**. NHNN chỉ đạo TCTD chặn thanh toán và phối hợp với Bộ Công an.
  - https://vnexpress.net/ngan-hang-nha-nuoc-khong-cap-phep-bat-ky-san-forex-nao-tai-viet-nam-4882559.html
  - https://plo.vn/ngan-hang-nha-nuoc-canh-bao-ve-san-giao-dich-ngoai-hoi-chui-post848852.html
  - https://vcci.com.vn/news/nhnn-chua-cap-phep-cho-bat-ky-san-forex-nao-tai-viet-nam
- ✅ Pháp lệnh Ngoại hối 2005 (sửa đổi 2013) chỉ cho phép ngân hàng, TCTD phi ngân hàng và chi nhánh ngân hàng nước ngoài kinh doanh ngoại hối. https://thuvienphapluat.vn/hoi-dap-phap-luat/forex-la-gi-co-nen-dau-tu-forex-khong-kinh-doanh-forex-trai-phep-bi-phat-bao-nhieu-tien-138013997.html
- ⚠️ Chế tài:
  - Hành chính: trước đây NĐ 88/2019 Điều 23 khoản 8 phạt 200–250 triệu đ với hành vi kinh doanh hoặc môi giới ngoại hối không phép; nay là **NĐ 340/2025**, trong đó cá nhân nạp/rút tiền vi phạm quy định mua bán hoặc chuyển ngoại tệ có thể bị xử phạt theo Điều 27 (❓ mức phạt).
  - Hình sự: **Điều 206 BLHS 2015** (có hành vi "kinh doanh ngoại hối trái phép", "kinh doanh vàng trái phép"), **Điều 174/290** (lừa đảo). Các vụ bị xử lý chủ yếu là người tổ chức hoặc môi giới sàn.
  - https://lsvn.vn/mot-so-van-de-phap-ly-xung-quanh-hoat-dong-cua-cac-san-ngoai-hoi-trai-phep1625194262-a105776.html
  - https://thitruongtaichinhtiente.vn/cong-an-ha-noi-canh-bao-choi-forex-vua-rui-ro-vua-vi-pham-phap-luat-35956.html
- **Đánh giá:** Cá nhân giao dịch forex hay CFD ký quỹ qua MT4/MT5 với broker nước ngoài **không có kênh hợp pháp**. Bản thân việc chuyển tiền đi nạp đã là "giao dịch không được phép"; nhà đầu tư không được pháp luật bảo vệ; rủi ro bị phạt hành chính, phong toả tài khoản và lừa đảo. Một số trang môi giới gọi đây là "vùng xám" nhưng các trang này có lợi ích thương mại. ❓ Chưa thấy án hình sự nào xử người chơi thuần tuý.
- ✅ **Kênh hợp pháp để phòng ngừa tỷ giá:** giao ngay, kỳ hạn, hoán đổi, quyền chọn ngoại tệ **giữa TCTD và khách hàng** theo **TT 02/2021/TT-NHNN** (hiệu lực 17/05/2021, sửa bởi TT 20/2022). Các giao dịch này đòi hỏi nhu cầu ngoại tệ hợp pháp. ❓ Snippet không xác nhận chứng từ cụ thể cá nhân phải nộp. Đây là sản phẩm OTC qua ngân hàng, không phải đầu cơ và **không có API cho cá nhân**.
  - https://vneconomy.vn/ngan-hang-nha-nuoc-ban-hanh-huong-dan-moi-ve-giao-dich-ngoai-te.htm
- ❓ **HĐTL tiền tệ trên MXV hoặc HNX: không tìm thấy.** Không có nguồn nào cho thấy có HĐTL USD/VND hay cặp ngoại tệ niêm yết tại VN. Danh mục MXV đã thấy cũng không có FX futures.

---

## 6. Phái sinh chứng khoán khác: đang có và sắp có

| Sản phẩm | Trạng thái | Nguồn |
|---|---|---|
| **HĐTL VN100** | ✅ Đang giao dịch từ **10/10/2025**. Đặc tính giống VN30F (100.000 đ × điểm, thanh toán bằng tiền, tối đa 500 HĐ/lệnh). Tháng 10/2025 bình quân 353 HĐ/phiên, khoảng 66 tỷ đ/phiên, thanh khoản thấp hơn VN30F nhiều | https://news.laodong.vn/kinh-doanh/vnx-chinh-thuc-khai-truong-giao-dich-hop-dong-tuong-lai-chi-so-vn100-1589425.ldo ; https://www.hsc.com.vn/en/vn100-index-futures-contract |
| **HĐTL TPCP 5N/10N** | Còn niêm yết, KL ≈ 0, OI = 0 (2/2026) | mục 2 |
| **Chứng quyền có bảo đảm (CW) trên HOSE** | ✅ Đang hoạt động; năm 2026 có nhiều đợt phát hành (SSI, Vietcap, KBSV, ACBS, HSC…). Từ 06/02/2026 có hạn mức phát hành theo vốn khả dụng của tổ chức phát hành. Tài sản cơ sở là cổ phiếu (HOSE công bố danh sách). Giao dịch trên tài khoản **cơ sở** như cổ phiếu, nên các API cổ phiếu (DNSE/SSI) dùng được ❓ cần kiểm từng broker | https://thoibaotaichinhvietnam.vn/hose-dieu-chinh-danh-sach-chung-khoan-co-so-cua-chung-quyen-co-bao-dam-tu-ngay-6-11-206548.html ; https://thuvienphapluat.vn/hoi-dap-phap-luat/han-muc-gia-tri-chung-quyen-dang-ky-chao-ban-tu-06022026-nhu-the-nao-138075231.html |
| **Quyền chọn chỉ số VN30** | ⚠️ **Chưa giao dịch.** Bộ Tài chính đang lấy ý kiến dự thảo sửa TT 58/2021/TT-BTC (đã sửa bởi TT 14/2025/TT-BTC). Dự thảo: kiểu châu Âu (chỉ thực hiện vào ngày đáo hạn), thanh toán bằng tiền, bên mua trả đủ phí quyền chọn, bên bán ký quỹ. Phân hệ KRX đã có sẵn chức năng quyền chọn và HNX/VSDC đã kiểm thử nội bộ. Lộ trình báo chí đưa: trình Thông tư khoảng 11/2026, thử nghiệm 11–12/2026, **chính thức đầu 2027**. ❓ Đến 03/12/2026 chưa thấy Thông tư được ban hành | https://hnx.vn/vi-vn/chi-tiet-tin-60023638-0.html ; https://thoibaotaichinhvietnam.vn/bo-tai-chinh-hoan-thien-quy-dinh-ve-giao-dich-quyen-chon-chi-so-205928.html ; https://www.tinnhanhchungkhoan.vn/thi-truong-chung-khoan-phai-sinh-chuan-bi-don-san-pham-hop-dong-quyen-chon-chi-so-post399622.html ; https://vfin.vn/index-option/ |
| HĐTL cổ phiếu đơn lẻ, sản phẩm khác | ❓ Báo chí có nhắc "sau VN100 sẽ có thêm sản phẩm mới" nhưng chưa có lịch cụ thể | https://vneconomy.vn/sau-hop-dong-tuong-lai-vn100-se-tiep-tuc-co-them-cac-san-pham-moi-don-dong-von-quoc-te-lon.htm |

---

## 7. Bảng tổng hợp

| Thị trường | Hợp pháp cho cá nhân VN? | Kênh | API cho cá nhân? | Ghi chú cho bot |
|---|---|---|---|---|
| VN30F qua đêm | ✅ | CTCK thành viên phái sinh HNX/VSDC | ✅ DNSE, SSI, TCBS (theo CLAUDE.md) | IM VSDC 17% (CTCK 18–24%); phí 2.550 đ/HĐ/đêm + 0,0024%/tháng; Rtt 80/90/100% (FPTS); 5.000 HĐ/cá nhân; gap ±7% ≈ 41% IM |
| VN100F | ✅ (từ 10/10/2025) | Như trên | ✅ có thể dùng cùng kênh (❓ kiểm mã và adapter) | Thanh khoản thấp (~350 HĐ/phiên, 10/2025) |
| HĐTL TPCP | ✅ (vẫn niêm yết) | Như trên | Về lý thuyết có | KL ≈ 0, OI = 0, không giao dịch được |
| MXV hàng hoá (dầu, kim loại, nông sản) | ✅ NĐ 302/2026 (hiệu lực 15/09/2026) | Thành viên kinh doanh MXV, nền tảng CQG hoặc app riêng | ❓ Chưa thấy thành viên nào mở API cho khách lẻ | Ký quỹ cá nhân 120%; giờ gần 24h; MXV cấm lạm dụng thị trường (rủi ro spoofing) |
| Vàng phái sinh hoặc vàng tài khoản | ❌ Cấm từ 30/03/2010; MXV không có vàng | Chỉ có vàng vật chất (SJC, nhẫn) tại tổ chức có phép | ❌ | Sàn vàng quốc gia chưa lập; NĐ 232/2025, NĐ 390/2026 |
| Forex hoặc CFD sàn nước ngoài | ❌ NHNN: không được phép; chuyển tiền đi không hợp pháp | Không có | (MT4/MT5 có API nhưng kênh bất hợp pháp) | NĐ 340/2025; BLHS Điều 206/174/290 |
| Phòng ngừa tỷ giá | ✅ chỉ khi có nhu cầu ngoại tệ hợp pháp | Ngân hàng (kỳ hạn, hoán đổi, quyền chọn, TT 02/2021) | ❌ | Không dùng để đầu cơ; không có FX futures niêm yết |
| CW (HOSE) | ✅ | CTCK, tài khoản cơ sở | ✅ có thể qua API cổ phiếu (❓) | Tài sản cơ sở là cổ phiếu; chênh lệch giá do nhà tạo lập |
| Quyền chọn VN30 | ⏳ chưa có | Dự kiến HNX/VSDC | — | Dự kiến đầu 2027 (❓) |

## 8. Việc cần kiểm tiếp (khi được mở mạng hoặc kiểm tay)
1. Bảng IM trong thông báo VSDC hiệu lực 16/10/2026 và thông báo tháng 11–12/2026 (vsdc.vn → Tin thị trường phái sinh).
2. Biểu phí VSDC gốc (2.550 đ và 0,0024%, mức sàn và trần).
3. Toàn văn NĐ 302/2026 (điều khoản về khách hàng cá nhân, ký quỹ tối thiểu, giới hạn vị thế, giao dịch điện tử).
4. Hỏi trực tiếp 2–3 thành viên MXV (FireAnt, AnfinX, VMEX…): có cấp quyền API (CQG API hoặc API riêng) cho khách lẻ không, và quy định gì về bot.
5. Văn bản NĐ 24/2012 hợp nhất (VBHN 117/VBHN-NHNN 2026), Điều 19.
6. Trạng thái Thông tư sửa TT 58/2021 (quyền chọn chỉ số) sau tháng 11/2026.
