# Báo cáo kiểm toán cuối TV3

Ngày kiểm tra: 2026-10-31
Branch: `feature/tv3-backend`
Phạm vi: Booking, Payment, QR, email, VNPay và frontend TV3. Không sửa Auth/Court, không chạy migration, không ghi dữ liệu hoặc reset database.

## Tóm tắt

| Hạng mục | Kết quả | Bằng chứng / giới hạn |
|---|---|---|
| Booking pytest | **PASS** | 31 passed, 40 warnings; fixture SQLite và adapters giả, không phải E2E MySQL/Auth/Court. |
| Payment pytest | **PASS** | 29 passed, 2 warnings; fixture SQLite và Booking adapter giả. |
| Python compileall | **PASS** | Hai service biên dịch thành công. |
| JavaScript syntax | **PASS** | `node --check` thành công cho 21 file `.js`. |
| Browser smoke | **PASS** | Chromium, 8 URL × desktop 1365×900 và mobile 390×844; HTTP 200, Bootstrap CSS local được tải, không có lỗi JS hoặc tràn ngang ở các trang đã mở. Không lưu screenshot. |
| Payment MySQL | **PASS** | MySQL 8.0.46, truy vấn chỉ đọc; xác nhận 3 bảng, constraints/indexes và không có cross-database FK. |
| Booking MySQL | **BLOCKED** | Service `MySQL80` đang chạy nhưng cấu hình DB Booking còn mật khẩu placeholder; không thử kết nối bằng placeholder. |
| Auth/Court E2E | **BLOCKED** | TV1/TV2 chưa có service/contract tích hợp khả dụng; tests dùng principal/gateway fixtures. |
| Gmail thật | **NOT RUN** | SMTP settings hiện diện; không gửi thư vì chưa có xác nhận người nhận test. |
| VNPay Sandbox E2E | **BLOCKED** | Callback HTTPS được cấu hình nhưng ngrok không chạy; `VNPAY_FRONTEND_RETURN_URL` và internal token còn thiếu. Không tạo giao dịch. |
| MySQL concurrency | **NOT RUN** | Regression race chạy trên fixture SQLite; không dùng để kết luận concurrency MySQL. |

## Sửa lỗi đã xác nhận

1. `CourtGateway.hold()` gọi `datetime.fromisoformat()` nhưng thiếu import. Đã thêm import và test regression kiểm tra parse thời gian hết hạn cùng amount.
2. Nhánh phục hồi sau race ở Payment creation so idempotency key, booking và customer nhưng bỏ qua payment method. Hai request đồng thời cùng key nhưng khác method đều từng nhận 201. Đã ràng buộc method và thêm test race; kết quả hiện tại là một request 201, request còn lại 409.

Hai lỗi được xác minh bằng test tự động; chưa có tích hợp thật với Court hoặc MySQL concurrency.

## Database và cấu hình

- Windows Service `MySQL80`: **PASS**, trạng thái Running, khởi động Automatic.
- Payment: kết nối thật tới `soa_court_payment_db` thành công. MySQL xác nhận các bảng `payments`, `payment_attempts`, `payment_notifications`; PK, FK nội bộ, UNIQUE `payments.booking_id`, UNIQUE idempotency/payment code, UNIQUE `(payment_id, attempt_no)` và UNIQUE gateway transaction reference hiện diện. Không có FK sang database khác.
- Booking: script/model TV3 định nghĩa `bookings`, `booking_qr_tokens`, `checkin_logs`, `email_logs`; trạng thái các bảng thực tế **BLOCKED** do DB password đang là placeholder. Không thể tuyên bố đủ 7 bảng đã được xác minh thực tế.
- Không chạy SQL initialization hoặc migration nào. Không thay đổi database.
- `.env` local của hai service tồn tại; không in hoặc đưa secret vào báo cáo. `PAYMENT_DATABASE_URL` không bị process environment override trong lần kiểm tra.

## Backend và tích hợp

| Luồng | Trạng thái | Ghi chú |
|---|---|---|
| Booking status, hold, cancellation, QR/check-in, email log | **PASS (isolated tests)** | Pytest kiểm tra nghiệp vụ trên SQLite và fake adapters; khóa/atomicity MySQL chưa được xác minh. |
| Payment idempotency, attempt, outbox, lookup | **PASS (isolated tests)** | Booking được giả lập trong tests; không phải service-to-service E2E. |
| Payment → Booking nội bộ | **BLOCKED** | Payment Booking URL đã cấu hình nhưng internal token thiếu; Booking callback phải tiếp tục fail-closed. |
| Booking → Court hold/confirm/release | **BLOCKED** | Court URL/token thiếu và path/payload adapter còn là giả định chờ TV2 xác nhận. |
| Owner ownership/revenue/check-in | **BLOCKED** | `VenueOwnershipGateway` trả 503 fail-closed khi chưa có contract xác minh Owner–Venue của TV2. |
| JWT/Auth | **BLOCKED** | Không có Auth service/contract; JWT secret thiếu. Không bypass auth trong production. |
| Gmail SMTP | **PASS (mock tests), NOT RUN (real SMTP)** | Host, username, App Password và sender đã được cấu hình; tests mock SMTP. Không gửi email thật. |
| VNPay | **PASS (signed/simulated tests), BLOCKED (Sandbox E2E)** | TMN/secret có cấu hình; Payment URL đúng Sandbox; Return/IPN dùng HTTPS và khớp route. IPN/outbox được kiểm thử trong suite, nhưng không thực hiện giao dịch Sandbox. Frontend return URL chưa cấu hình. |

Payment migrations trong repository gồm schema nền, payment notification outbox và các cột VNPay; không chạy migration trong audit. Payment DB hiện có `payment_notifications`, phù hợp với schema đang được kiểm tra. Không kiểm tra toàn bộ Booking migration trên MySQL vì credentials chưa hợp lệ.

## Frontend smoke

Chromium headless mở các trang dưới đây ở cả hai kích thước 1365×900 và 390×844. Tất cả trả HTTP 200, stylesheet Bootstrap local hiện diện trong document, không có uncaught page error và không có horizontal overflow.

| Trang | Desktop | Mobile |
|---|---|---|
| `customer.html` | **PASS** | **PASS** |
| `customer/booking-payment.html` | **PASS** | **PASS** |
| `customer/booking-detail.html` | **PASS** | **PASS** |
| `customer/booking-qr.html` | **PASS** | **PASS** |
| `customer/checkin-success.html` | **PASS** | **PASS** |
| `owner.html` | **PASS (page load only)** | **PASS (page load only)** |
| `admin.html` | **PASS (page load only)** | **PASS (page load only)** |
| `management/preview.html` | **PASS** | **PASS** |

Management preview hiển thị indicator mẫu và role switch Owner/Admin hoạt động ở cả hai kích thước. Preview độc lập, không phải bằng chứng xác thực/ủy quyền production. Kiểm tra này không xác nhận API hoặc dữ liệu backend thật; webcam/QR scan, modal và toàn bộ từng menu management không được xác minh trong lượt smoke này.

## Việc còn cần hoàn tất

1. Cập nhật Booking DB credentials cục bộ hợp lệ, sau đó kiểm tra schema Booking bằng truy vấn chỉ đọc; không dùng `change-me`.
2. TV1 cung cấp JWT issuer, signing/verification, role claim và principal contract; xác nhận JWT secret qua kênh cấu hình an toàn.
3. TV2 cung cấp API hold/confirm/release và endpoint xác minh Owner–Venue, gồm auth header, request/response, semantics idempotency và lỗi.
4. Cấu hình `PAYMENT_INTERNAL_SERVICE_TOKEN` thống nhất an toàn ở Booking/Payment trước khi kiểm thử callback thật.
5. Cấu hình frontend return URL và chạy Payment sau HTTPS tunnel công khai; kiểm thử Sandbox với tài khoản Sandbox khi được phép. Chỉ gọi đây là E2E sau khi browser return và IPN thật được nhận, chữ ký/số tiền/transaction được xác minh và trạng thái được đọc lại từ API.
6. Chạy concurrency trên MySQL test schema/database riêng sau khi có credentials hợp lệ; không dùng dữ liệu production.
7. Gửi email thật chỉ sau khi người dùng chỉ định địa chỉ test được phép.

## Thay đổi trong lượt audit

- `services/booking-service/app/integrations.py` — thêm import bị thiếu.
- `services/booking-service/tests/test_integrations.py` — regression test cho hold response.
- `services/payment-service/app/api.py` — kiểm tra method trong idempotency race recovery.
- `services/payment-service/tests/test_payment_api.py` — regression test request đồng thời khác method.
- `docs/archive/tv3-final-audit.md` — báo cáo audit đã lưu trữ.

`git diff --check`: **PASS** (có cảnh báo chuẩn hóa LF/CRLF của Git, không có whitespace error). Các file untracked có trước audit (`SOA Project - 2026.md`, hai ERD PNG và `docs/ui-reference/`) được giữ nguyên; không commit/push/PR.
