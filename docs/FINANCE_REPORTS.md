# Tài chính, thanh toán và báo cáo — GrandStay V24/V25

Tài liệu này thay thế tài liệu tài chính N4 trước đây. Chính sách mới: thu đủ tiền phòng trước nhận phòng; thu đủ tiền dịch vụ trước phục vụ; không áp dụng khuyến mãi hoặc hoàn tiền mới.

## 1. Tiền phòng

- Online: VNPay Sandbox trả callback; backend kiểm tra chữ ký, merchant, mã tham chiếu, số tiền và trạng thái giao dịch trước khi ghi nhận.
- Tại quầy: lễ tân xác nhận đã thu đủ tiền theo phương thức được hỗ trợ tại quầy; chỉ nhận phòng khi điều kiện thanh toán và các điều kiện lưu trú đều đạt.
- Bảng `booking_deposits` được giữ vì tương thích schema, ghi nhận khoản thu trước tiền phòng; tên bảng cũ không đồng nghĩa chính sách chỉ thu một phần tiền cọc.
- Hủy phòng, no-show hoặc trả sớm áp dụng chính sách không hoàn tiền. Lịch sử tài chính trước đây vẫn được giữ, không xóa hoặc làm sai báo cáo.

## 2. Thanh toán dịch vụ

Khách đang lưu trú được gửi yêu cầu; sau xác nhận, khách thanh toán đủ trước phục vụ. Tại quầy hỗ trợ giỏ nhiều dịch vụ; thu tiền một lần cho giỏ nhưng vẫn lưu yêu cầu riêng. `service_payments`, `service_orders`, `service_usages` và các bảng liên quan lưu vết theo nghiệp vụ. Dịch vụ đã thu không được thu lại ở bước checkout.

## 3. Kiểm soát VNPay

Một lần thử thanh toán đang hiệu lực cho mỗi đơn theo quy tắc backend. `gateway_receipts` giúp ngăn ghi nhận trùng mã giao dịch mới giữa tiền phòng và dịch vụ. Không có QUERYDR/màn hình đối soát thủ công trong quy trình hiện tại. Callback không hợp lệ hoặc chưa rõ kết quả không phải bằng chứng đã thu tiền. Giao dịch thất bại xác định có thể thử lại nếu còn đủ điều kiện; trường hợp chưa rõ kết quả giữ khóa, không tự mở khóa hay hoàn tiền. Dữ liệu mẫu không phải giao dịch ngân hàng thật.

## 4. Hóa đơn và chứng từ

Hóa đơn tổng hợp tiền phòng, dịch vụ hợp lệ và khoản phát sinh theo đơn. Số còn phải thu phải xét các khoản đã thanh toán, không cộng lại tiền đã thu như một giao dịch mới. Xuất PDF, biên nhận và gửi email theo chức năng/cấu hình hiện có. Email và thông tin giao dịch thật không có trong bộ demo.

## 5. Báo cáo

| Chỉ số | Ý nghĩa |
|---|---|
| Giá trị hóa đơn | Tổng giá trị hóa đơn phát hành theo kỳ báo cáo, không mặc định bằng dòng tiền thực nhận |
| Thu trước tiền phòng | Các khoản thu trước được ghi nhận trong kỳ |
| Thu dịch vụ và thanh toán | Các khoản thu hợp lệ, tránh đếm trùng khoản đã hạch toán vào hóa đơn |
| Thực thu thuần | Tổng dòng tiền thu hợp lệ sau điều chỉnh các khoản hoàn tiền lịch sử nếu có; không có hoàn tiền mới |
| Còn phải thu | Khoản còn thiếu sau khi xét các khoản thanh toán hợp lệ |

Admin xem báo cáo theo khoảng ngày, mặc định 30 ngày tại workspace hiện hành; thống kê theo phương thức và hạng phòng, xuất báo cáo theo kỳ. Đối chiếu số liệu từ MySQL, phân biệt ngày phát sinh hóa đơn với ngày thu tiền. Các ngày hiển thị theo quy ước Việt Nam ở giao diện; dữ liệu demo có mốc cố định 10/12/2026.

## 6. Module và dữ liệu

`hotel/controllers/billing_controller.py`, `hotel/services/finance.py`, `booking_payment.py`, `service_payment.py`, `vnpay.py`, `pdf_service.py`, `report_excel.py`, `finance_mailer.py`; các model tài chính, thanh toán dịch vụ, hóa đơn và gateway. Các bảng `refunds`, `promotions`, `booking_promotions` được giữ vì lịch sử và tương thích; không khôi phục thao tác tạo mới.

Kiểm thử các trường hợp thanh toán đủ/thiếu, giao dịch lặp hoặc sai chữ ký, đơn hủy, giỏ dịch vụ, hóa đơn cuối kỳ và báo cáo theo khoảng ngày. Test cô lập không thay thế kiểm thử VNPay/SMTP/MySQL thật.
