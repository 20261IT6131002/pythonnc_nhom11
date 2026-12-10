# GrandStay Hotel — Hệ thống quản lý khách sạn

Ứng dụng desktop quản lý khách sạn của Nhóm 11, xây dựng theo mô hình MVC với Python, CustomTkinter/Tkinter và MySQL. Hệ thống hỗ trợ ba vai trò: khách hàng, lễ tân và quản trị viên (Admin). Bản V25 chuẩn hóa cấu trúc dự án và hướng dẫn cài đặt; nghiệp vụ và dữ liệu mẫu giữ theo V24.

## 1. Công nghệ

| Thành phần | Công nghệ |
|---|---|
| Giao diện | CustomTkinter, Tkinter/ttk, Pillow |
| Nghiệp vụ | Python, MVC, Service và Repository |
| Cơ sở dữ liệu | MySQL 8.0, SQLAlchemy, PyMySQL |
| Trợ lý AI | Gemini API kết hợp quy tắc nghiệp vụ và dữ liệu MySQL |
| Thanh toán online | VNPay Sandbox, xác minh callback |
| Email | SMTP, OTP, hàng đợi email |
| Chứng từ và báo cáo | ReportLab (PDF), openpyxl (Excel) |
| Kiểm thử | pytest; SQLite cô lập cho unit test, MySQL riêng cho integration test |

## 2. Cấu trúc thư mục

```text
pythonnc_nhom11/
├── assets/                     # Ảnh giao diện và ảnh phòng
├── database/                   # Bộ dữ liệu mẫu chính thức V24
│   ├── grandstay_demo_v24.sql
│   ├── import_demo.py
│   ├── manifest.json
│   └── README.md
├── docs/
│   ├── MVC_STRUCTURE.md
│   ├── BUSINESS_WORKFLOWS.md
│   └── FINANCE_REPORTS.md
├── hotel/
│   ├── controllers/            # Điều phối nghiệp vụ, phân quyền
│   ├── models/                 # ORM và kết nối MySQL
│   ├── repositories/           # Truy vấn dữ liệu
│   ├── services/               # Quy tắc nghiệp vụ và tích hợp
│   ├── views/                  # Giao diện theo vai trò
│   └── config.py
├── scripts/                    # Công cụ quản trị và kiểm tra
├── tests/                      # Kiểm thử tự động
├── .env.example
├── .gitignore
├── CHAY_WINDOWS.bat
├── main.py
├── requirements.txt
└── requirements-dev.txt
```

Luồng xử lý: View → Controller → Service/Repository → Model/SQLAlchemy → MySQL. Chi tiết tại [Kiến trúc MVC](docs/MVC_STRUCTURE.md).

## 3. Chức năng theo vai trò

| Vai trò | Chức năng chính |
|---|---|
| Khách hàng | Xem/tìm phòng, đặt phòng, thanh toán VNPay, tra cứu lịch sử, hủy theo chính sách, yêu cầu dịch vụ khi lưu trú, xem hóa đơn/thông báo, tư vấn AI, quản lý tài khoản |
| Lễ tân | Đặt phòng tại quầy, tìm mã đặt phòng, nhận/trả phòng, kiểm tra tình trạng phòng, tạo và xử lý yêu cầu dịch vụ, thu tiền tại quầy, hóa đơn và thông báo |
| Admin | Dashboard, quản lý phòng/hạng phòng/dịch vụ/hình ảnh, hồ sơ và tài khoản, cấu hình khách sạn, báo cáo tài chính và trợ lý AI |

## 4. Quy tắc nghiệp vụ

- Khách online thanh toán đủ 100% tiền phòng qua VNPay. Chỉ xác nhận sau kết quả thanh toán hợp lệ; không có màn hình đối soát thủ công.
- Khách tại quầy thanh toán đủ tiền phòng trước khi nhận phòng. Hệ thống kiểm tra ngày, giờ nhận phòng, lịch phòng, sức chứa và tình trạng phòng.
- Không áp dụng khuyến mãi mới; không có nghiệp vụ hoàn tiền mới. Hủy phòng, không đến hoặc trả sớm không phát sinh hoàn tiền theo chính sách hiện hành.
- Dịch vụ mới yêu cầu thanh toán đầy đủ trước khi phục vụ. Khách online gửi yêu cầu, lễ tân xác nhận khả năng phục vụ rồi khách thanh toán; tại quầy có thể chọn nhiều dịch vụ và thu tiền một lần.
- Hóa đơn tổng hợp các khoản đã thu và phát sinh hợp lệ, tránh tính hai lần; kiểm tra khoản còn thiếu trước khi trả phòng.
- Sau trả phòng hoặc đổi phòng, phòng cần được xác nhận đã dọn trước khi nhận khách tiếp theo. Trạng thái này không ngăn đặt phòng cho ngày tương lai nếu lịch còn trống.
- VNPay xác minh chữ ký, mã tham chiếu, số tiền, mã đơn vị và trạng thái; giao dịch chưa rõ kết quả không được coi là đã thanh toán.

Xem [Luồng nghiệp vụ](docs/BUSINESS_WORKFLOWS.md) và [Tài chính – báo cáo](docs/FINANCE_REPORTS.md).

## 5. Cài đặt lần đầu trên Windows

Yêu cầu: Python 3.11 trở lên có Tkinter, MySQL Community Server 8.0 đang chạy, Git. Mỗi thành viên dùng MySQL cục bộ riêng.

```powershell
git clone https://github.com/20261IT6131002/pythonnc_nhom11.git
cd pythonnc_nhom11
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

### 5.1. Nạp dữ liệu mẫu chính thức

```powershell
.\.venv\Scripts\python.exe database/import_demo.py --verify-bundle
.\.venv\Scripts\python.exe database/import_demo.py --check --user root
.\.venv\Scripts\python.exe database/import_demo.py --apply --user root
```

Nhập mật khẩu MySQL tại prompt và xác nhận `IMPORT grandstay_demo_v24`. Công cụ chỉ nhập vào database demo mới/rỗng; không ghi đè bảng cũ. Nếu database đích đã có bảng, chọn tên mới với `--database grandstay_demo_v24_test` cho cả hai lệnh kiểm tra/nạp. Dùng `--port` nếu MySQL chạy cổng khác. Không chạy import lại trên database đang dùng. Xem [hướng dẫn database](database/README.md).

### 5.2. Cấu hình kết nối

Mở `.env` bằng `notepad .env`. Điền tài khoản MySQL của máy mình, không dùng thông tin đăng nhập ứng dụng làm mật khẩu MySQL. Ví dụ sử dụng tài khoản ứng dụng đã được tạo và cấp quyền:

```dotenv
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=grandstay_app
MYSQL_PASSWORD=mat_khau_mysql_cua_ban
MYSQL_DATABASE=grandstay_demo_v24
HOTEL_NAME=GrandStay
```

Tạo/cấp quyền tài khoản ứng dụng bằng MySQL Workbench theo `scripts/mysql_create.sql` (đọc và thay mật khẩu mẫu trước khi thực thi các câu lệnh được chú thích). Có thể dùng tài khoản MySQL hiện có nếu có đủ quyền. Không bắt buộc đổi tên database cũ: với máy đã chạy ổn, giữ nguyên `.env` và chỉ cập nhật code.

### 5.3. Khởi chạy

```powershell
.\.venv\Scripts\python.exe main.py
```

Hoặc mở `CHAY_WINDOWS.bat`. File BAT không tự nạp/xóa database. Khi cập nhật mã nguồn, dùng `git pull origin main`; không cần chạy lại import nếu đang dùng database phù hợp.

## 6. Dữ liệu và tài khoản demo

Snapshot ngày 10/12/2026: 51 bảng, 24 phòng, 3 hạng phòng, 12 dịch vụ, 24 ảnh dịch vụ, 24 hồ sơ khách, 66 đơn đặt phòng, 46 hóa đơn. Ngày lưu trú không tự dịch chuyển khi nhập; dữ liệu chỉ để minh họa. Giữ `assets/rooms/grandstay-demo/` để hiển thị ảnh phòng.

| Vai trò | Username | Mật khẩu demo |
|---|---|---|
| Admin | `demo_admin` | `GrandStay@2026` |
| Lễ tân | `demo_letan` | `GrandStay@2026` |
| Lễ tân | `demo_letan2` | `GrandStay@2026` |
| Khách hàng | `demo_khach` | `GrandStay@2026` |

Các khách mẫu khác: `demo_khach02`–`demo_khach08`. Email demo dùng miền `example.invalid`, không nhận OTP thật. Dùng username để đăng nhập. Không dùng mật khẩu demo cho hệ thống thật. Không cần tạo Admin thêm khi đã nhập bộ demo. Với database rỗng không sử dụng demo, có thể dùng `python -m scripts.create_admin` theo yêu cầu xác minh email của công cụ.

## 7. Tích hợp bên ngoài (tùy cấu hình máy)

Điền biến trong `.env` riêng; không commit file `.env`.

| Tích hợp | Biến cấu hình |
|---|---|
| Gemini | `GEMINI_API_KEY`, `GEMINI_MODEL` |
| SMTP | `EMAIL_SMTP_HOST`, `EMAIL_SMTP_PORT`, `EMAIL_SMTP_SECURITY`, `EMAIL_SMTP_USER`, `EMAIL_SMTP_PASSWORD`, `EMAIL_FROM`, `EMAIL_OTP_SECRET` |
| VNPay Sandbox | `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET`, `VNPAY_PAYMENT_URL`, `VNPAY_RETURN_PORT` |

Với Gmail, dùng App Password nếu tài khoản hỗ trợ; tạo bí mật OTP bằng `py -c "import secrets; print(secrets.token_hex(32))"` và giữ riêng. Kiểm tra SMTP bằng `python -m scripts.check_smtp`. Không có OTP giả khi thiếu SMTP. VNPay Sandbox cần thông số merchant thử nghiệm hợp lệ và trình duyệt trả callback; không chuyển tiền thật để thử bộ demo. Không chia sẻ API key, mã OTP, mật khẩu hoặc dump MySQL thô.

## 8. Kiểm thử và chẩn đoán

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Unit test dùng môi trường cô lập; các test tích hợp MySQL cần cấu hình riêng và phải dùng schema thử nghiệm có thể bỏ đi. Kiểm tra giao diện trên Windows. Gemini, SMTP và VNPay cần kiểm thử với thông số hợp lệ; không coi kết quả unit test là bằng chứng đã kiểm thử giao dịch ngoài thực tế.

| Công cụ | Lệnh (dùng Python trong venv) |
|---|---|
| Kiểm tra tài khoản/schema đang kết nối | `python -m scripts.verify_mysql_accounts` |
| Kiểm tra ảnh phòng | `python -m scripts.check_room_photos` |
| Kiểm tra SMTP | `python -m scripts.check_smtp` |
| Khôi phục mật khẩu quản trị | `python -m scripts.reset_password` |

Trước khi chạy công cụ quản trị, kiểm tra đúng `.env` và database. Không tự reset dữ liệu khi pull code. Sao lưu trước khi nâng cấp schema hoặc thay đổi dữ liệu.
