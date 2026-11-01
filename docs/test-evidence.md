# TV3 Test Evidence

Ngày thu thập: 2026-11-01
Branch: `feature/tv3-backend`
Phạm vi: Booking/Payment TV3, frontend Customer và Management UI Preview. Không tạo giao dịch VNPay, không gửi email thật, không chạy migration, không thay đổi database.

## Môi trường

- Windows Service `MySQL80`: Running, Automatic. MySQL Server `8.0.46`.
- Python `3.13`; pytest/FastAPI TestClient; Playwright Chromium headless.
- Frontend chạy local bằng `python -m http.server 5503 --directory frontend`. Browser chặn request ra ngoài local; không có Auth/Court/Booking/Payment live API response trong screenshot.
- Booking và Payment pytest dùng database fixture SQLite; adapters Auth/Court/Booking được thay bằng fixtures/mock trong test liên quan. Đây là unit/API isolation, không phải service E2E hoặc MySQL concurrency.
- Screenshot PNG ở `docs/test-evidence/screenshots/`. Management screenshot có nhãn **UI Preview — Sample Data**. Customer screenshot chỉ có giao diện/empty/auth state, không chứa dữ liệu người dùng hay payment thật.

## Booking MySQL configuration

| Kiểm tra | Kết quả |
|---|---|
| `services/booking-service/.env` tồn tại | **PASS** |
| Có key `BOOKING_DATABASE_URL` trong file | **PASS** |
| Password trong giá trị file là placeholder | **BLOCKED** — password là `change-me`; không dùng để thử kết nối. |
| Process có override `BOOKING_DATABASE_URL` | **PASS** — không có override trong lần kiểm tra. |
| Nạp cấu hình từ repository root và service directory | **PASS** — cả hai dùng cùng service-local absolute path từ `config.py`. |
| Kết nối/schema Booking MySQL | **BLOCKED** — cần credential MySQL Booking hợp lệ. |

`SettingsConfigDict.env_file` được resolve từ vị trí `app/config.py`, với prefix `BOOKING_`. Ưu tiên cấu hình là process environment, rồi `.env`, rồi default. Lỗi không do thiếu `.env` hay working directory: key có trong file, không có process override, nhưng giá trị hiệu lực vẫn là placeholder. Cách khắc phục: chủ dự án tự cập nhật `BOOKING_DATABASE_URL` trong `.env` local với credential được cấp cho Booking DB, hoặc đặt biến môi trường cho process chạy service. Không chia sẻ credential qua report/chat; không dùng tài khoản hoặc database service khác. Không sửa `.env` trong lần thu thập evidence.

## Kết quả kiểm thử

| Test case ID | Scenario | Expected result | Actual result | Status | Evidence file path | Dependencies / giới hạn |
|---|---|---|---|---|---|---|
| CFG-01 | Nạp Booking config từ root và service directory | Cùng service-local `.env`, không phụ thuộc working directory | Cùng absolute env path; file/key hiện diện; process override absent; password placeholder | **PASS** config load / **BLOCKED** DB auth | `services/booking-service/app/config.py`; `docs/test-evidence/test-run-summary.txt` | Cần credential Booking hợp lệ để thử DB. |
| DB-PAY-01 | Đọc MySQL Payment schema và constraints | Có 3 bảng, keys hợp lệ, không cross-service FK | MySQL 8.0.46: `payments`, `payment_attempts`, `payment_notifications`; PK/FK/UNIQUE và `(payment_id, attempt_no)` hiện diện; 0 cross-database FK | **PASS** | `docs/test-evidence/test-run-summary.txt` | `information_schema` SELECT-only. |
| DB-BOOK-01 | Đọc Booking schema trên MySQL | Xác nhận 4 bảng Booking | Không kết nối vì password placeholder; không chạy SQL | **BLOCKED** | `services/booking-service/app/config.py`; `docs/test-evidence/test-run-summary.txt` | Chờ chủ dự án cấu hình credential. Không migration. |
| BK-UNIT-01 | Booking pytest đầy đủ | Test suite xanh | **31 passed, 40 warnings** | **PASS** | `services/booking-service/tests/`; `docs/test-evidence/test-run-summary.txt` | SQLite fixture, fake integrations. |
| PAY-UNIT-01 | Payment pytest đầy đủ | Test suite xanh | **29 passed, 2 warnings** | **PASS** | `services/payment-service/tests/`; `docs/test-evidence/test-run-summary.txt` | SQLite fixture, Booking adapter fake. |
| CONC-PAY-01 | Hai initiation cùng booking/key; cùng key nhưng khác method | Một payment; payload khác trả conflict | Duplicate initiation và race regression PASS; kết quả khác method `[201, 409]` | **PASS (isolated)** | `services/payment-service/tests/test_payment_api.py` | SQLite fixture, chưa chứng minh MySQL locking. |
| CONC-IPN-01 | VNPay IPN gửi lại | Không tạo success/outbox trùng | Duplicate IPN test xử lý một lần | **PASS (simulated)** | `services/payment-service/tests/test_vnpay.py` | Signed simulated callback, SQLite. |
| QR-01 | QR chỉ phát hành cho CONFIRMED; chỉ lưu hash; rotate unused token | Sai status bị từ chối; token cũ bị thu hồi | Issuance/hash/reissue tests PASS | **PASS (isolated)** | `services/booking-service/tests/test_qr_email.py` | SQLite fixture. |
| QR-02 | QR check-in, replay, invalid token, window, venue/role | Hợp lệ check-in một lần; điều kiện sai bị từ chối/logged | Relevant tests PASS | **PASS (isolated)** | `services/booking-service/tests/test_qr_email.py` | Ownership/role fixtures; không phải TV2 E2E. |
| QR-03 | Hai QR scan đồng thời | Tối đa một lần thành công | At-most-one-success test PASS | **PASS (SQLite only)** | `services/booking-service/tests/test_qr_email.py` | MySQL row-lock concurrency NOT RUN. |
| MAIL-01 | Email sau CONFIRMED, duplicate callback không gửi trùng | Một email xác nhận sau Court confirmation | Confirmation/deduplication tests PASS | **PASS (mock SMTP)** | `services/booking-service/tests/test_qr_email.py`; `services/booking-service/tests/test_notifications.py` | Gmail thật không gửi. |
| MAIL-02 | SMTP failure | Không rollback Booking; log failure | Mock failure/non-rollback tests PASS | **PASS (mock SMTP)** | `services/booking-service/tests/test_qr_email.py`; `services/booking-service/tests/test_notifications.py` | Gmail thật không gửi. |
| VNP-01 | Payment URL, amount, HMAC-SHA512 | Hợp lệ; sửa parameter làm chữ ký sai | Signature/amount tests PASS | **PASS (unit)** | `services/payment-service/tests/test_vnpay.py` | Credentials test fixtures, không dùng credential thật. |
| VNP-02 | Signed simulated IPN success/duplicate/failure/retry | Verify signature/amount/txn; idempotent/outbox durable | Callback tests PASS | **PASS (simulated)** | `services/payment-service/tests/test_vnpay.py` | Không phải giao dịch Sandbox thật. |
| VNP-03 | VNPay Sandbox E2E public HTTPS | Thật sự nhận Return/IPN và đọc lại trạng thái | Không giao dịch; frontend return URL/internal token thiếu, tunnel không chạy | **BLOCKED** | `docs/tv3-external-integration-report.md` | Không tạo giao dịch hoặc giả lập E2E. |
| FE-CUST-01 | Customer pages desktop/mobile | Trang tải; không có JS exception/horizontal overflow | 5 route mở ở 1365×900 và 390×844; ảnh lưu. History yêu cầu đăng nhập; payment không có slot/booking; QR/detail/check-in success thiếu booking ID | **PASS (UI smoke)** / **BLOCKED (authenticated flow)** | Các screenshot `screenshots/customer-*.png` | API thật bị chặn; không có response giả. |
| FE-PREV-01 | Owner/Admin Management Preview | Layout/role switch có indicator sample data | Owner/Admin schedule được chụp ở desktop/mobile; banner có trên ảnh | **PASS (UI Preview only)** | `screenshots/owner-ui-preview-schedule-*`; `screenshots/admin-ui-preview-schedule-*` | Không chứng minh production auth/API. |
| FE-QR-01 | Customer QR ticket screen | Chỉ render QR từ response thật cho booking CONFIRMED | Chụp empty placeholder và missing booking ID; không phát hành token giả | **PASS (empty-state UI)** / **BLOCKED (real QR)** | `screenshots/customer-qr-desktop.png`; `screenshots/customer-qr-mobile.png` | Cần Auth, booking thật và Booking API. |

## Screenshot evidence

Tất cả ảnh là browser capture local; desktop = 1365×900, mobile = 390×844.

| Màn hình | Desktop | Mobile |
|---|---|---|
| Customer history + Browse Courts placeholders | `screenshots/customer-history-desktop.png` | `screenshots/customer-history-mobile.png` |
| Customer Booking Details, không có booking ID | `screenshots/customer-booking-detail-desktop.png` | `screenshots/customer-booking-detail-mobile.png` |
| Customer Payment, Court/time unavailable | `screenshots/customer-payment-desktop.png` | `screenshots/customer-payment-mobile.png` |
| Customer QR ticket, empty state | `screenshots/customer-qr-desktop.png` | `screenshots/customer-qr-mobile.png` |
| Customer Check-in confirmation, không có booking ID | `screenshots/customer-checkin-success-desktop.png` | `screenshots/customer-checkin-success-mobile.png` |
| Owner schedule — UI Preview sample data | `screenshots/owner-ui-preview-schedule-desktop.png` | `screenshots/owner-ui-preview-schedule-mobile.png` |
| Admin schedule — UI Preview sample data | `screenshots/admin-ui-preview-schedule-desktop.png` | `screenshots/admin-ui-preview-schedule-mobile.png` |

Có **14 screenshot**. Customer images không chứa account/session/booking thật; Owner/Admin images là sample data, có Preview banner. Không có screenshot camera scan thành công, QR ticket thật, payment thật hoặc API response thật.

## Customer booking flow classification

| Bước | Phân loại | Repository evidence | Phụ thuộc |
|---|---|---|---|
| Browse Courts | **PARTIAL** | Discovery panel và thông báo Court listings/availability chưa được kết nối; không có court data thật. | TV2 Court listing/availability API và Auth. |
| Court Details | **BLOCKED** | Tile “Not available yet”; chưa có detail route/data thật. | TV2 court/venue detail contract. |
| Date/Time Selection | **BLOCKED** | Schedule tile chưa kết nối; chưa có slot picker. | TV2 schedule/availability contract. |
| Booking | **PARTIAL** | Nhận `slot_id` qua continuation ẩn và gọi `POST /api/v1/bookings`; thiếu UI chọn slot, runtime cần JWT và Court hold. | TV1 JWT; TV2 atomic hold contract. |
| Payment | **IMPLEMENTED** | Client wired với Booking/Payment APIs, MOCK/VNPay, idempotency/status return; E2E chưa kiểm chứng. | JWT, Booking/Payment services; public Sandbox callback cho VNPay thật. |
| Booking History | **IMPLEMENTED** | `/api/v1/bookings/me`, search/filter/pagination/ownership handling; runtime cần JWT. | TV1 JWT và Booking service thật. |
| QR Ticket | **IMPLEMENTED** | Chỉ gọi issue QR cho CONFIRMED; render backend payload, token trong page memory. Ảnh hiện tại là empty state. | JWT, confirmed booking thật, Booking API. |

## Test execution record

```text
services/booking-service> python -m pytest -q
31 passed, 40 warnings

services/payment-service> python -m pytest -q
29 passed, 2 warnings

services/booking-service> python -m pytest -q tests/test_qr_email.py tests/test_notifications.py
12 passed, 11 warnings

services/payment-service> python -m pytest -q tests/test_vnpay.py tests/test_payment_api.py
22 passed, 1 warning
```

Targeted counts là subset của full suites, không cộng vào tổng. Warnings chủ yếu datetime/Starlette deprecations; không làm test fail.
