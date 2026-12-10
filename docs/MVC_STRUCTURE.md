# Kiến trúc MVC — GrandStay V25

V25 giữ nguyên package `hotel` và mã nguồn nghiệp vụ V24. Ứng dụng desktop có cửa sổ chính và các frame/hộp thoại theo vai trò. Các lớp Mixin giúp chia màn hình và controller thành module nhỏ.

## 1. Luồng kiến trúc

```mermaid
flowchart TD
    A[View: Tkinter / CustomTkinter] --> B[DesktopController]
    B --> C[Controller theo nghiệp vụ]
    C --> D[Service]
    C --> E[Repository]
    D --> F[SQLAlchemy Model / Session]
    E --> F
    F --> G[(MySQL)]
    D --> H[Gemini / SMTP / VNPay]
```

View hiển thị và nhận sự kiện; Controller điều phối và kiểm tra quyền; Service xử lý quy tắc nghiệp vụ; Repository tập trung truy vấn; Model định nghĩa bảng và quan hệ. Kết quả được trả về View. Không đặt khóa API, mật khẩu hoặc logic xác nhận giao dịch vào giao diện.

## 2. View — `hotel/views/`

| Module | Trách nhiệm |
|---|---|
| `desktop.py`, `staff.py`, `pages.py` | Cửa sổ, khung nhân viên, điều hướng |
| `auth/login_view.py` | Đăng nhập, đăng ký, OTP/khôi phục mật khẩu |
| `customer/` | Trang chủ, phòng, đặt phòng, dịch vụ, tài khoản, hóa đơn, chatbot |
| `admin/` | Dashboard, workspace quản trị, cài đặt, thông báo |
| `receptionist/task_workspace.py` | Hàng đợi nhận/trả phòng, dịch vụ và tác nghiệp |
| `receptionist/walkin_wizard.py`, `room_board.py` | Đặt tại quầy, sơ đồ phòng |
| `screens/` | Các màn hình nghiệp vụ dùng trong khung nhân viên |
| `components/` | Thành phần giao diện tái sử dụng, thanh toán, hình ảnh, bảng |
| `theme.py`, `widgets.py`, `guest.py` | Import tương thích; giữ để không phá mã cũ |

## 3. Controller — `hotel/controllers/`

| Module | Trách nhiệm |
|---|---|
| `desktop_controller.py`, `base.py` | Facade, session, kiểm tra quyền |
| `auth_controller.py`, `admin_controller.py` | Tài khoản và quản trị |
| `rooms_controller.py`, `room_presentation.py` | Phòng, ảnh, dữ liệu trình bày |
| `bookings_controller.py`, `customers_controller.py` | Đơn phòng, lưu trú và hồ sơ khách |
| `services_controller.py` | Danh mục, yêu cầu, giỏ dịch vụ và thanh toán |
| `billing_controller.py`, `catalog_controller.py` | Hóa đơn, báo cáo, danh sách dữ liệu |
| `chat_controller.py`, `notifications_controller.py` | Trợ lý AI và thông báo |

## 4. Service, Repository và Model

| Nhóm module | Trách nhiệm |
|---|---|
| `services/business.py`, `booking_payment.py`, `frontdesk.py`, `stays.py` | Lịch phòng, tiền phòng, nhận/trả phòng |
| `services/service_orders.py`, `service_payment.py`, `service_presentation.py` | Yêu cầu, thanh toán, album dịch vụ |
| `services/operations_p1.py` | Dọn phòng, hạn thanh toán dịch vụ |
| `services/finance.py`, `finance_mailer.py`, `pdf_service.py`, `report_excel.py` | Dòng tiền, chứng từ, báo cáo |
| `services/auth.py`, `security.py`, `email_otp.py`, `mailer.py` | Xác thực, hash mật khẩu, OTP, email |
| `services/chatbot_engine.py`, `gemini_client.py`, `admin_intents.py`, `admin_reports.py` | Xử lý ngôn ngữ và dữ liệu nghiệp vụ |
| `services/vnpay.py`, `notifications.py` | Xác minh callback và thông báo |
| `repositories/` | Truy vấn danh mục, khách hàng, dịch vụ |
| `models/` | ORM theo nhóm tài khoản, phòng, đặt phòng, lưu trú, dịch vụ, tài chính, chatbot, thông báo |
| `models/database.py`, `models/entities.py` | Engine/Session, tập hợp model tương thích |

Ví dụ: Khách bấm thanh toán → View thanh toán → Controller → `booking_payment.py` và `vnpay.py` → kiểm tra giao dịch → cập nhật booking và tiền phòng trong MySQL. Không chuyển trạng thái thành công chỉ dựa trên thao tác bấm nút.

## 5. Khởi động và dữ liệu

`main.py` kiểm tra kết nối, chạy migration bổ sung hiện có, tạo bảng thiếu, khởi tạo dữ liệu nền và worker thông báo. Công cụ `database/import_demo.py` là bước riêng, chỉ nhập vào schema demo mới/rỗng. `.env` trên từng máy xác định database thật sự sử dụng; không lưu thông tin kết nối thật trong Git.

Không xóa bảng lịch sử chỉ vì không còn màn hình tương ứng. Ví dụ `refunds`, `promotions`, `booking_promotions` và `booking_deposits` vẫn thuộc schema tương thích.

## 6. Làm việc nhóm

Thay đổi View trong module đúng vai trò; thay đổi nghiệp vụ ở Service/Controller; thêm migration khi đổi schema. Chạy pytest và kiểm thử Windows/MySQL riêng trước khi merge. Không dùng database thật cho test. Xem [luồng nghiệp vụ](BUSINESS_WORKFLOWS.md) và [tài chính](FINANCE_REPORTS.md).
