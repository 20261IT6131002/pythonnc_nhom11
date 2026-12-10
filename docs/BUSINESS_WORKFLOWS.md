# Luồng nghiệp vụ GrandStay — V24/V25

Tài liệu mô tả chính sách hiện hành; V25 không thay đổi mã nghiệp vụ. Các tình huống tích hợp thật cần kiểm thử riêng.

## 1. Khách hàng

| Luồng | Các bước |
|---|---|
| Đăng ký/khôi phục | Nhập thông tin → xác minh email qua OTP → hoàn tất theo form. Đăng nhập demo bằng username; email demo không nhận OTP. |
| Đặt phòng online | Chọn ngày/số khách → tìm phòng trống → xác nhận thông tin và giá → tạo đơn chờ thanh toán → thanh toán đủ qua VNPay → xác minh callback → xác nhận đơn, mã đặt phòng và phòng được gán. |
| Tra cứu | Xem đơn, trạng thái thanh toán, lịch sử, chứng từ; đối chiếu quyền sở hữu trước khi hiển thị thông tin riêng. |
| Hủy phòng | Chọn đơn đủ điều kiện → xác nhận chính sách không hoàn tiền → ghi nhận hủy và lịch sử. Không tự động hoàn tiền. |
| Dịch vụ | Khách đang lưu trú gửi yêu cầu → lễ tân xác nhận → khách thanh toán đủ → phục vụ → hoàn thành. |
| Trợ lý AI | Hỏi phòng, giá, dịch vụ hoặc hỗ trợ đặt phòng; hệ thống kiểm tra dữ liệu nghiệp vụ và yêu cầu xác nhận trước khi tạo giao dịch. |

## 2. Lễ tân

### Nhận khách đặt online

Tìm bằng mã đặt phòng → kiểm tra đơn đã xác nhận, thanh toán đủ, ngày/giờ, danh tính, phòng đã sẵn sàng → nhận phòng. Không thu lại tiền phòng đã thanh toán.

### Đặt phòng tại quầy

Chọn ngày, số khách và phòng khả dụng → tìm hoặc tạo hồ sơ khách → tạo đơn → thu đủ tiền phòng bằng phương thức tại quầy → xác nhận → nhận phòng nếu đủ điều kiện. Khách tại quầy không bắt buộc có tài khoản ứng dụng.

### Dịch vụ tại quầy

Chọn phòng đang lưu trú → thêm một hoặc nhiều dịch vụ, số lượng, thời gian hẹn và ghi chú → kiểm tra khả dụng và tổng tiền → thu đủ một lần cho giỏ → theo dõi trạng thái riêng từng yêu cầu → hoàn thành. Giỏ phải được kiểm tra lại trước khi ghi nhận; không tự tạo yêu cầu từng phần khi dữ liệu không hợp lệ.

### Trả phòng và dọn phòng

Tìm mã đặt phòng → đối chiếu lưu trú, dịch vụ, hóa đơn và tiền còn thiếu → xử lý phần phát sinh hợp lệ → trả phòng → đánh dấu cần dọn → xác nhận sẵn sàng sau khi dọn. Phòng cần dọn không được nhận khách mới trước khi sẵn sàng; lịch đặt trong tương lai vẫn được kiểm tra theo ngày.

## 3. Admin

Quản lý phòng, hạng phòng, giá, tiện nghi, ảnh; dịch vụ và album; tài khoản nhân viên/khách, cấu hình khách sạn, thông báo. Theo dõi dashboard và báo cáo theo khoảng ngày, xuất chứng từ và khai thác trợ lý AI. Không tạo khuyến mãi mới hoặc xử lý hoàn tiền mới. Không tự thay đổi thông số merchant VNPay trong giao diện; cấu hình tích hợp nằm trong `.env` riêng.

## 4. Trạng thái và ngoại lệ

| Đối tượng | Luồng thông thường |
|---|---|
| Đặt phòng | `pending` → `confirmed` → `checked_in` → `checked_out`; nhánh hủy/không đến hoặc hết hiệu lực theo chính sách |
| Dịch vụ | Chờ xác nhận → đã xác nhận/chờ thanh toán → đã thanh toán → đang phục vụ → hoàn thành; hủy theo điều kiện nghiệp vụ |
| Phòng | Kiểm tra lịch, trạng thái vận hành và dọn phòng trước khi nhận khách |
| VNPay | Đang chờ → callback hợp lệ → ghi nhận; lỗi xác định cho phép thử lại trong điều kiện phù hợp; kết quả chưa rõ không tự chuyển thành công |

Yêu cầu dịch vụ online mới có thời hạn thanh toán 15 phút tính từ xác nhận. Giao dịch đang chờ kết quả không được tự mở khóa chỉ vì hết thời hạn. Không có quy trình đối soát thủ công hoặc hoàn tiền tự động. Chi tiết kỹ thuật xem [tài chính](FINANCE_REPORTS.md).

## 5. Các tình huống kiểm thử quan trọng

Kiểm tra trùng lịch, ngày quá khứ, sức chứa, nhận phòng chưa thanh toán/chưa dọn, callback sai số tiền hoặc lặp lại, hết hạn dịch vụ, giỏ nhiều dịch vụ, kiểm tra quyền truy cập và hóa đơn không thu hai lần. Dữ liệu demo có ngày cố định; tạo đơn thử theo ngày hiện hành để trình diễn các luồng mới.
