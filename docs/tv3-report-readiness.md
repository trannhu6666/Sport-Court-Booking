# TV3 Report Readiness

Ngày rà soát: 2026-11-01
Branch: `feature/tv3-backend`

## Đánh giá

Có bằng chứng đủ để viết phần mô tả implementation và test isolation của TV3. Booking MySQL, MySQL concurrency và tích hợp Auth/Court/VNPay/Gmail thật chưa đủ bằng chứng để trình bày là E2E. Không suy rộng pytest SQLite thành PASS trên MySQL.

## Implementation đã có

- Booking API: hold/booking lifecycle, history/detail/cancel, payment context/callback, QR issuance, Owner check-in/audit, Owner revenue fail-closed.
- Payment API: payment initiation/attempts, idempotency, MOCK simulation, VNPay URL/Return/IPN, payment lookup và durable notification outbox.
- Booking side effects: hashed one-time QR, check-in log, confirmation email log, SMTP adapter.
- Customer Web: history/details/payment/QR/check-in pages; Court browse/details/date-time còn placeholder chờ TV2.
- Management Web: Owner/Admin UI và isolated UI Preview có sample-data label, API/mutations bị vô hiệu hóa.
- Regression fixes: Court adapter datetime import; Payment concurrent idempotency method mismatch.

## Diagrams và tài liệu hiện có

- Booking ERD v2: `docs/diagrams/Booking_ERD_v2.png`, source `docs/diagrams/Booking_ERD_v2.dot`.
- Payment ERD v2: `docs/diagrams/Payment_ERD_v2.png`, source `docs/diagrams/Payment_ERD_v2.dot`.
- API contract: `docs/api-endpoints.md`.
- Backend foundation: `docs/tv3-backend-foundation.md`.
- External integration report: `docs/tv3-external-integration-report.md`.
- MySQL report: `docs/tv3-mysql-test-report.md`.
- UI reference `docs/ui-reference/management-web/` được giữ nguyên; đó là reference source, không phải sản phẩm TV3 hay runtime evidence.

## Screenshots

Có 14 PNG trong `docs/test-evidence/screenshots/`:

- Customer history, details, payment, QR empty state và check-in success state, mỗi màn hình desktop/mobile.
- Owner/Admin schedule desktop/mobile. Tất cả ảnh management có banner **UI Preview — Sample Data**.

Customer screenshots không dùng booking/person/payment data thật. QR screenshot chỉ là empty state, không phải QR ticket đã phát hành. Owner/Admin screenshot chỉ chứng minh layout preview, không chứng minh quyền/API.

## Kết quả đã xác minh

- Booking pytest: **31 passed, 40 warnings**.
- Payment pytest: **29 passed, 2 warnings**.
- QR/email targeted: **12 passed, 11 warnings**, subset của Booking suite.
- VNPay/Payment API targeted: **22 passed, 1 warning**, subset của Payment suite.
- Payment MySQL 8.0.46 schema: SELECT-only PASS, 3 bảng, expected PK/FK/UNIQUE; 0 cross-database FK.
- Booking MySQL: BLOCKED; `.env` chứa key nhưng URL dùng password placeholder. Không kết nối hoặc thay đổi DB.
- Idempotency/concurrency tests PASS trên SQLite fixture; MySQL concurrency NOT RUN.
- Chromium UI screenshots: 14 captures ở 1365×900 và 390×844.
- Gmail thật, VNPay Sandbox thật và Auth/Court E2E: NOT RUN/BLOCKED.

Danh sách Test Case ID, expected/actual/status và evidence path ở `docs/test-evidence.md`.

## Evidence còn thiếu và TV1/TV2 dependencies

1. Booking DB credentials hợp lệ để xác minh 4 bảng/constraints trên MySQL. Không đưa credential vào report.
2. TV1: Auth issuer/JWT signing and verification, role claims, customer identity/email claims, service auth contract.
3. TV2: Court listing/detail/schedule/slot API; atomic hold/confirm/release; Owner–Venue ownership endpoint; headers, request/response, idempotency và error semantics.
4. Internal token thống nhất cho Payment → Booking và Booking internal routes; hiện thiếu, endpoints phải giữ fail-closed.
5. VNPay frontend return URL/public HTTPS tunnel, sau đó Sandbox transaction bằng test account được phép; xác minh browser Return, signed IPN, duplicate callback và status readback.
6. MySQL concurrency test trên disposable test schema/database sau khi có DB access; không reset dữ liệu hiện có.
7. Gmail SMTP thật chỉ sau khi người dùng chỉ định test recipient được phép.
8. Customer authenticated E2E: chọn Court/slot thật → Booking hold → payment → confirmation → QR/check-in.

## Thứ tự đề xuất viết Chapters 2–5

| Chương | Nội dung có thể viết | Giới hạn cần nêu |
|---|---|---|
| Chapter 2 — Requirements & Analysis | Actors/roles, FR/BR của Booking/Payment, TV3 scope, API boundaries và dependency map từ contracts hiện có. | Court discovery/slot và ownership phụ thuộc TV2; JWT phụ thuộc TV1. |
| Chapter 3 — Architecture & Design | SOA service boundaries, data ownership, Booking/Payment flows, API contract, ERD v2, status transitions, QR/email/outbox design. | Booking schema chưa xác minh thực tế trên MySQL; không vẽ cross-service FK. |
| Chapter 4 — Implementation | Booking/Payment, idempotency, VNPay callback code, QR/email, Customer UI và isolated Management UI Preview; dùng screenshots có nhãn. | Phân biệt code/adapters với tích hợp thật; không gọi sample data là production data. |
| Chapter 5 — Testing & Evaluation | Pytest counts, Payment MySQL read-only schema, browser screenshot evidence, pass/blocked matrix. | Booking MySQL, MySQL concurrency, Auth/Court E2E, Gmail thật và VNPay Sandbox thật là BLOCKED/NOT RUN. |

## Mức sẵn sàng

- **Có thể soạn ngay:** Chapter 2 TV3 scope/requirements; Chapter 3 service/data design; Chapter 4 implementation logic và local UI.
- **Có thể viết kèm giới hạn:** Chapter 5 unit/isolation tests, Payment MySQL schema, browser screenshots.
- **Chưa thể kết luận hoàn chỉnh:** integration liên service, Customer end-to-end booking, Owner permission, real VNPay/Gmail và Booking MySQL schema.
