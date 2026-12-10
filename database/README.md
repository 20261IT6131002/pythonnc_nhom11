# GrandStay – bộ dữ liệu mẫu dùng chung V24

Ảnh chụp dữ liệu ngày 10/12/2026, đã thay thế thông tin nhận dạng và loại bỏ dữ liệu phát sinh khi kiểm thử cá nhân. Chỉ sử dụng cho đồ án/demo trên MySQL cục bộ, không dùng trong môi trường thật.

- 51 bảng, 24 phòng, 3 hạng phòng, 12 dịch vụ, 24 ảnh dịch vụ trong MySQL, 24 hồ sơ khách, 66 đơn đặt phòng và 46 hóa đơn.
- 6 ảnh phòng dùng đường dẫn tương đối `assets/rooms/grandstay-demo/` đã có trong Git; cần giữ thư mục này.
- Các bảng OTP, email queue, chatbot, nhật ký, mã giao dịch gateway thực tế, khuyến mãi và hoàn tiền không có bản ghi trong bộ mẫu. Cấu trúc vẫn giữ để tương thích V24.
- Mọi tài khoản demo có mật khẩu `GrandStay@2026` (hash PBKDF2 riêng); gồm `demo_admin`, `demo_letan`, `demo_letan2`, `demo_khach`, `demo_khach02` đến `demo_khach08`. Email dùng miền không nhận thư `example.invalid`. Không sử dụng mật khẩu demo ở nơi khác.
- Ngày lưu trú cố định theo snapshot, không tự dịch chuyển theo ngày nhập. Các đơn chờ thanh toán có thể hết hạn khi chạy app; không tự làm mới ngày.
- Dữ liệu tài chính chỉ là minh họa, không phải giao dịch thật. Các đơn dịch vụ hoàn thành cũ giữ lịch sử thanh toán của bộ seed, không tạo thêm giao dịch tiền.

## Cài đặt trên máy thành viên

Từ thư mục dự án, dùng PowerShell. Cần MySQL 8.0, Python và PyMySQL (đã dùng trong GrandStay), tài khoản MySQL có quyền tạo database/bảng. Không cần sửa database cũ.

```powershell
.\.venv\Scripts\python.exe database/import_demo.py --verify-bundle
.\.venv\Scripts\python.exe database/import_demo.py --check --user root
.\.venv\Scripts\python.exe database/import_demo.py --apply --user root
```

Nhập mật khẩu MySQL khi được hỏi; gõ `IMPORT grandstay_demo_v24` để xác nhận nhập. Script chỉ cho phép database mới/rỗng tên `grandstay_demo_*`, không xóa, không gộp, không thay thế bảng có sẵn. `--check` chỉ đọc. Nếu cần tên riêng, truyền `--database grandstay_demo_v24_test` ở cả hai lệnh. Nếu MySQL ở cổng khác, dùng `--port`.

Nếu bản SQL cũ báo `Duplicate entry '' for key 'users.ix_users_phone'`, cập nhật bộ SQL và `manifest.json` đã sửa: số điện thoại chưa khai báo của ba tài khoản nhân viên được lưu là `NULL` thay cho chuỗi rỗng để giữ ràng buộc duy nhất. Database nhập dở có thể còn bảng; hãy chọn tên mới khi chạy lại, ví dụ:

```powershell
.\.venv\Scripts\python.exe database/import_demo.py --check --user root --database grandstay_demo_v24_fix
.\.venv\Scripts\python.exe database/import_demo.py --apply --user root --database grandstay_demo_v24_fix
```

Gõ `IMPORT grandstay_demo_v24_fix` khi được hỏi. Chỉ sau khi thấy `SUCCESS`, đổi `.env` sang `MYSQL_DATABASE=grandstay_demo_v24_fix` (hoặc đổi tên database trong `DATABASE_URL` nếu chỉ dùng biến này).

Sau khi `SUCCESS`, sửa riêng file `.env` của từng máy: `MYSQL_DATABASE=grandstay_demo_v24` (hoặc tên đã chọn). Giữ nguyên host, port, user, password và các API key của mình. Nếu ứng dụng dùng `grandstay_app` thay vì root, chạy trong MySQL bằng tài khoản quản trị (chỉ chạy GRANT cho tài khoản/host thật sự tồn tại):

```sql
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES
ON grandstay_demo_v24.* TO 'grandstay_app'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES
ON grandstay_demo_v24.* TO 'grandstay_app'@'127.0.0.1';
```

Nếu `.env` chỉ dùng `DATABASE_URL` cũ, đổi phần tên database trong URL thay cho `MYSQL_DATABASE`; không công khai URL hoặc mật khẩu. Sau đó chạy `python main.py`. Bộ SQL này là nguồn dữ liệu mẫu chính thức duy nhất. Không cần khởi tạo thêm tài khoản, phòng hoặc hình ảnh. Các script khởi tạo dữ liệu cũ đã được loại khỏi cấu trúc V25. Giữ thư mục ảnh phòng `assets/rooms/grandstay-demo/`.

Nếu đã có MySQL và `.env` đang chạy ổn định, bạn có thể giữ nguyên database cũ; chỉ chuyển sang bộ demo nếu muốn. Để tạo tài khoản MySQL riêng, xem các câu lệnh mẫu trong `scripts/mysql_create.sql` và thay mật khẩu trước khi thực thi.

## Lưu ý an toàn

Không commit dump thô, `.env` hoặc dữ liệu khách thật. Git pull không tự nhập SQL. Chỉ nhập thủ công theo hướng dẫn. Import vào schema riêng giúp giữ nguyên database cũ; nếu import gián đoạn, có thể còn bảng đã tạo trong schema demo (MySQL DDL không hoàn toàn rollback được). Hãy chọn schema demo mới hoặc tự xử lý bản nhập dở sau khi kiểm tra. Script không tự cấp quyền, không đổi `.env`, không tự xóa schema. Chưa kiểm thử live trên MySQL Windows; đã kiểm tra cấu trúc, số lượng, 64 quan hệ khóa ngoại, hash đăng nhập và checksum offline.
