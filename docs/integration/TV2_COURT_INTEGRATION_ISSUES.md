# Rà soát tích hợp Court Service (TV2)

Phạm vi: working tree `integration` tại commit nền `24495ec`, cùng các thay đổi Court/Booking hiện có trong working tree. Không merge nhánh TV2. Báo cáo phân biệt kiểm tra mã nguồn, unit test và kiểm thử chạy thật.

## 1. Management Court UI gọi sai API

| Nội dung | Mô tả |
|---|---|
| Vấn đề | Giao diện cũ gọi public venues với `owner_id`, gọi `/api/v1/courts?venue_id=...` và `/api/v1/time-slots?...`; các route đó không khớp Court Service. |
| Phần phụ trách | TV2 – Court Service / Management UI. |
| Service/UI | `frontend/management/assets/js/app.js`; Court routers `public.py`, `owner.py`, `admin.py`. |
| Nguyên nhân | Public `/api/v1/venues` không nhận `owner_id`. Owner list là `/api/v1/owner/venues`, trả venue kèm courts. Admin list là `/api/v1/admin/venues` và `/api/v1/admin/sports`. Slots cần `/api/v1/courts/{court_id}/slots?date=YYYY-MM-DD`. |
| Ảnh hưởng | Danh sách venues, courts và lịch có thể lỗi hoặc hiển thị không đúng quyền. |
| Cách sửa | Đổi sang route theo role; đọc courts lồng trong VenueOut; chuẩn hóa các field API `status` và `sport_category_id` cho UI; tải slots theo ngày. Owner ID không còn được gửi để lọc public API. |
| Kiểm thử | `node --check` cho `app.js` và `schedule-utils.js` PASS. Không chạy browser hoặc Gateway thật. |
| Trạng thái | Đã sửa ở source; cần browser test. |

## 2. UI cung cấp thao tác không có API tương ứng

| Nội dung | Mô tả |
|---|---|
| Vấn đề | UI cũ hiển thị thao tác xóa chung cho venue/court/slot, form ghi payload khác schema Court và dashboard gọi `/api/v1/admin/catalogue/summary`. |
| Phần phụ trách | TV2 – Management UI / Court API. |
| Service/UI | `frontend/management/assets/js/app.js`; `services/court-service/app/routers/owner.py`, `admin.py`. |
| Nguyên nhân | Court không có route xóa hay route catalogue summary. Owner tạo slot bằng POST theo court với body `slot_date` và danh sách `slots`; Admin chỉ có API quản lý sports và đổi trạng thái venue/court. |
| Ảnh hưởng | UI có thể báo lỗi khi lưu/xóa hoặc thể hiện số liệu như thể có API hỗ trợ. |
| Cách sửa | Form Owner gửi đúng schema và route create/update hiện có. Slot chỉ cho Owner tạo; không có edit/delete slot. Admin chỉ có sửa sports và đổi trạng thái qua PATCH. Dashboard tổng hợp danh sách hiện có; slot được ghi rõ là số liệu của ngày đang chọn trên venue/court đang hoạt động. Không tạo API mới. |
| Kiểm thử | JavaScript syntax check PASS. Chưa gửi request đến Court Service thật. |
| Trạng thái | Đã sửa ở source; cần browser test. |

## 3. Customer Court Discovery trước đây là placeholder

| Nội dung | Mô tả |
|---|---|
| Vấn đề | Home chỉ có liên kết tĩnh; Search Court và Court Detail báo đang chờ tích hợp, chưa gọi API và chưa chuyển slot sang Checkout. |
| Phần phụ trách | TV2 – Customer Court UI; handoff phối hợp TV3. |
| Service/UI | `frontend/customer.html`, `frontend/customer/find-courts.html`, `frontend/customer/court-detail.html`, `frontend/assets/js/tv2-court-discovery.js`. |
| Nguyên nhân | Các trang trong working tree chưa kết nối Court API, dù Court public routes và TV3 bridge đã có. |
| Ảnh hưởng | Khách chưa thể tìm venue, xem lịch hoặc chọn slot bằng dữ liệu Court thật. |
| Cách sửa | Thêm danh sách venue nổi bật, tìm theo keyword/location/sport, chi tiết venue/court và tải slots theo ngày bằng relative `/api/v1/...` paths. Chỉ court `ACTIVE` và slot `AVAILABLE` mới có thể tiếp tục. Handoff gọi `TV3Navigation.startBookingForSlot(slot.id)`; Checkout và API Booking không bị sửa. |
| Kiểm thử | `node --check frontend/assets/js/tv2-court-discovery.js` PASS. Chưa kiểm tra browser, Network hoặc Gateway thật. |
| Trạng thái | Đã triển khai ở source; tích hợp thật chưa xác minh. |

## 4. Hold slot đã bắt đầu hoặc đã qua

| Nội dung | Mô tả |
|---|---|
| Vấn đề | Hold endpoint trước đây không từ chối slot có giờ bắt đầu bằng hoặc trước thời điểm hiện tại. |
| Phần phụ trách | TV2 – Court Service. |
| Service/UI | `services/court-service/app/routers/internal.py`. |
| Nguyên nhân | Endpoint chỉ kiểm tra trạng thái và cạnh tranh cập nhật, không kiểm tra giờ bắt đầu. |
| Ảnh hưởng | Có thể giữ một slot mà khách không còn sử dụng được. |
| Cách sửa | Kiểm tra giờ bắt đầu theo giờ Việt Nam và trả `409` nếu slot đã bắt đầu. Điều kiện dùng `<= now`. |
| Kiểm thử | `services/court-service/tests/test_internal.py::test_hold_rejects_slot_that_has_already_started` PASS; test kiểm tra slot vẫn `AVAILABLE`. |
| Trạng thái | Đã sửa và có unit test. |

## 5. Múi giờ của thời gian Court và Booking không đồng nhất

| Nội dung | Mô tả |
|---|---|
| Vấn đề | Court lưu giờ lịch theo giờ Việt Nam không kèm timezone; Booking lưu timestamp UTC. Nếu dùng giờ Court như UTC, thời điểm hold và slot bị lệch 7 giờ. |
| Phần phụ trách | Tích hợp chung TV2–TV3. |
| Service/UI | `services/court-service/app/routers/internal.py`, `services/booking-service/app/integrations.py`. |
| Nguyên nhân | Timestamp naïve không thể tự cho biết đó là giờ Việt Nam hay UTC. |
| Ảnh hưởng | Thời gian hết hạn hold và giờ đặt có thể sai trong Booking. |
| Cách sửa | Court serialize `hold_expires_at` với offset `+07:00`; adapter Booking chuyển timestamp hold và giờ bắt đầu/kết thúc sang naïve UTC trước khi lưu. Tên field và thời hạn hold không đổi. |
| Kiểm thử | Court test kiểm tra offset; Booking adapter tests kiểm tra chuyển UTC+7 và timestamp có offset. Court **14 passed**, Booking **82 passed**. Đây là unit/mocked tests, không phải live test. |
| Trạng thái | Đã sửa ở source và có unit tests. |

## 6. JWT và internal token của Court

| Nội dung | Mô tả |
|---|---|
| Vấn đề | Cần xác nhận Court chỉ chấp nhận JWT cùng issuer/claim của Auth và không cho phép internal request khi thiếu shared token. |
| Phần phụ trách | Tích hợp TV1–TV2–TV3. |
| Service/UI | `services/court-service/app/config.py`, `services/court-service/app/security.py`. |
| Nguyên nhân | Court phải dùng chung cấu hình xác thực; mặc định yếu hoặc bỏ qua issuer/token sẽ mở quyền truy cập sai. |
| Ảnh hưởng | Owner/Admin authorization hoặc API nội bộ có thể bị truy cập không hợp lệ. |
| Cách sửa | JWT issuer mặc định là `sport-court-auth`; thiếu JWT secret trả `503`; token phải có issuer, `exp`, `sub`, `role`; thiếu internal token trả `503`; token sai bị từ chối và so sánh bằng `hmac.compare_digest`. Giá trị secrets lấy từ environment, không có giá trị bí mật hard-code. |
| Kiểm thử | Court security tests bao phủ issuer/claim đúng-sai, secret thiếu, internal token đúng-sai. Các test nằm trong tổng **14 passed**. |
| Trạng thái | Đã sửa và có unit tests; chưa thử JWT từ Auth đang chạy. |

## 7. Internal API không được Gateway mở cho browser

| Nội dung | Mô tả |
|---|---|
| Vấn đề | Browser không được gọi hold/confirm/release/ownership endpoints. |
| Phần phụ trách | TV2 – Gateway; TV2/TV3 – service authentication. |
| Service/UI | `gateway/nginx.conf`, Court internal router, Booking `CourtGateway`. |
| Nguyên nhân | Internal endpoints dùng `X-Internal-Token` và chỉ dành cho service-to-service. |
| Ảnh hưởng | Nếu route lộ ra browser, người dùng có thể thử thao tác độc quyền với slot hoặc ownership. |
| Cách sửa | Nginx hiện trả `403` cho `/internal/...` và `/api/v1/internal/...`; Court router yêu cầu internal token. Browser discovery chỉ gọi public `/api/v1/...` APIs. |
| Kiểm thử | Đã đối chiếu Nginx route và dependency trong source; Compose config hợp lệ. Không gửi HTTP request qua Gateway đang chạy. |
| Trạng thái | Source đã cấu hình; chưa live test. |

## 8. Hold độc quyền, confirm, release và callback lặp

| Nội dung | Mô tả |
|---|---|
| Vấn đề | Hold/confirm/release cần chống cập nhật cạnh tranh và phải khớp vòng đời Booking, bao gồm hủy booking. |
| Phần phụ trách | Tích hợp chung TV2–TV3. |
| Service/UI | Court `internal.py`; Booking `integrations.py` và `api.py`. |
| Nguyên nhân | Court dùng compare-and-update theo status/version. Booking gọi hold với `slot_id`, giữ trạng thái `CONFIRMATION_PENDING` nếu confirm thất bại, và chỉ đánh dấu `CANCELLED` sau khi release thành công. |
| Ảnh hưởng | Nếu thay đổi sai thứ tự, có thể tạo booking xác nhận giả hoặc trả slot vẫn đang được booking dùng về trạng thái trống. |
| Cách sửa | Giữ CAS theo version; confirm lặp trên `CONFIRMED` trả lại trạng thái hiện tại; release `AVAILABLE` là idempotent. Release `CONFIRMED` được giữ vì Booking dùng nó cho customer cancellation. Khi release lỗi, Booking chưa chuyển sang `CANCELLED`. |
| Kiểm thử | Court có test hold lặp tuần tự, hold đã bắt đầu và release `CONFIRMED`; Booking có test confirm lỗi rồi retry, cancellation release lỗi và expiration release retry. Chưa có test nhiều request hold chạy đồng thời trên DB. |
| Trạng thái | Luồng code và các test tuần tự đã xác nhận; test concurrency thật còn thiếu. |

## 9. Thời hạn hold 10 phút

| Nội dung | Mô tả |
|---|---|
| Vấn đề | Booking phải yêu cầu đúng hold 10 phút theo handover. |
| Phần phụ trách | Tích hợp chung TV2–TV3. |
| Service/UI | `services/booking-service/app/integrations.py`, `services/court-service/app/schemas.py`. |
| Nguyên nhân | Booking đã gửi `{"hold_minutes": 10}`, nhưng Court schema cho phép giá trị từ 1 đến 60 nên các caller khác có thể tạo thời gian giữ khác quy ước. |
| Ảnh hưởng | Thời gian giữ slot có thể không nhất quán nếu có caller nội bộ khác gửi giá trị ngoài 10 phút. |
| Cách sửa | Court schema giới hạn `hold_minutes` ở đúng 10. Endpoint và body hiện có được giữ nguyên; không đổi trạng thái slot hay luồng Booking. |
| Kiểm thử | Court test xác nhận mặc định và giá trị 10 hợp lệ, 1/9/11/60 bị từ chối; hai request hold sai thời lượng nhận HTTP 422; test hold hiện có xác nhận expiry đúng 10 phút. Booking adapter gửi đúng body `{"hold_minutes": 10}`. Court suite hiện **14 passed**. |
| Trạng thái | Đã sửa ở Court schema và có unit/API-route tests với dependency mock; chưa gửi request tới Court service hoặc Gateway đang chạy. |

## 10. Database ownership và khởi tạo schema

| Nội dung | Mô tả |
|---|---|
| Vấn đề | Court phải dùng database riêng và không được tham chiếu bảng của Booking/Auth/Payment. |
| Phần phụ trách | TV2 – Court/Compose; tích hợp chung. |
| Service/UI | `docker-compose.yml`, `database/court/soa_court_db.sql`, `services/court-service/app/main.py`. |
| Nguyên nhân | Compose tạo database `COURT_DB_NAME` riêng trong `court-db`, mount `database/court` vào MySQL entrypoint và đợi DB healthy trước khi chạy Court. SQL tạo bảng bằng `CREATE TABLE IF NOT EXISTS`; khi app khởi động, `Base.metadata.create_all()` cũng tạo bảng còn thiếu. Các khóa ngoại trong schema chỉ trỏ tới bảng Court. |
| Ảnh hưởng | Trên data directory mới, SQL init tạo bảng và seed trước khi Court khởi động; `create_all()` thấy bảng đã có và không tạo lại. Trên volume đã tồn tại, MySQL không chạy lại init scripts; `create_all()` có thể bổ sung bảng thiếu nhưng không sửa cấu trúc bảng đã tồn tại và không chạy seed. Nếu SQL/model lệch nhau, bảng cũ có thể thiếu cột mà `create_all()` không nâng cấp. Cấu hình Court dùng database riêng nên không tác động Auth, Booking hoặc Payment. |
| Cách sửa | Không chạy SQL/migration và không sửa startup behavior trong task này. Giữ nguyên hai cơ chế; cần quy trình migration riêng nếu thay đổi schema sau khi volume đã được khởi tạo. |
| Kiểm thử | Đối chiếu Compose, SQL và model; `docker compose --env-file .env.example config --no-env-resolution --quiet` PASS; `docker compose build court-service` PASS. Không khởi động container hoặc chạy MySQL initialization. |
| Trạng thái | Database ownership và thứ tự khởi tạo volume mới phù hợp theo source. Volume cũ không được chạy lại init scripts; `create_all()` không nâng cấp cấu trúc bảng đã có. Cần quy trình migration riêng khi schema thay đổi. |

## 11. Giới hạn còn lại

- `Sport_Cours_Booking_PhanCong.docx` không có trong danh sách file repository hiện tại. Đối chiếu phân công dùng `docs/integration/team-ui-ownership.md` và Proposal; cần thêm tài liệu phân công chính thức nếu nhóm muốn đối chiếu nội dung gốc.
- Venue search API không có pagination; UI hiển thị kết quả API trả về và không tự tạo dữ liệu.
- Schedules của Owner/Admin hiện tải theo ngày cho venue/court đang hoạt động. API public trả lỗi cho court bảo trì hoặc venue ngừng hoạt động; UI không gọi endpoint giả để lấy lịch các court đó.
- Upload media yêu cầu Cloudinary credentials trong môi trường; chưa test upload. Không có credential thật trong tài liệu hay code.
- Court Service gọi `Base.metadata.create_all()` khi startup. Đây là bổ sung bảng còn thiếu, không thay thế migration để sửa bảng đã tồn tại.
- Chưa chạy browser, live Gateway, live Court/Booking integration, container startup, SQL initialization, migrations hoặc E2E. Playwright/Puppeteer không có sẵn. Docker image Court đã build thành công nhưng build không chứng minh runtime readiness. Không có dữ liệu thật được dùng.

## 12. Cập nhật kiểm thử runtime Task 4 — 2026-11-29

Phần này cập nhật các kết luận “chưa live test” ở những mục trước. Kết quả ở đây là hiện trạng mới nhất; các kết luận cũ mô tả lần audit trước khi stack được khởi chạy.

### 12.1 MySQL healthcheck báo sẵn sàng trước khi TCP nhận kết nối — đã sửa

| Nội dung | Mô tả |
|---|---|
| Vấn đề | Auth và Court Service đã thử kết nối tới MySQL qua TCP khi DB chưa nhận TCP connection; log có `Connection refused`, hai container khởi động lại 3 lần rồi mới chạy được. |
| Phần phụ trách | Cấu hình Docker Compose dùng chung. |
| File | `docker-compose.yml`. |
| Nguyên nhân | Healthcheck dùng `mysqladmin ping -h localhost`, kiểm tra local socket nhưng ứng dụng kết nối TCP qua tên service. Probe có thể báo healthy trước khi TCP listener sẵn sàng. |
| Ảnh hưởng | Auth/Court có thể crash-loop ngắn trong lúc khởi động dù Compose đã thấy database healthy. |
| Cách sửa | Bốn MySQL healthcheck chuyển sang `mysqladmin --protocol=TCP ping -h 127.0.0.1`. Giữ nguyên volume và database. |
| Kiểm thử | `docker compose config --quiet` PASS; probe TCP PASS; bốn DB healthy. Tái tạo DB containers với đúng bốn volume hiện có, sau đó khởi động lại Auth và Court khi DB đã healthy; cả hai `/health` trả HTTP 200. Không xóa volume hoặc chạy lại migration. |
| Trạng thái | Đã sửa cấu hình và kiểm tra runtime. |

### 12.2 Court seed owner ID không khớp Auth demo Owner — đã xử lý trong Phase 1

| Nội dung | Mô tả |
|---|---|
| Vấn đề ban đầu | Court seed gán hai venue demo cho `owner_id=2`, là Customer; Auth demo Owner hiện có ID 3. |
| Phần phụ trách | Court seed (TV2) dùng ID do Auth (TV1) cấp; không thay đổi Auth hoặc bỏ qua kiểm tra ownership. |
| Nguyên nhân | Seed Court cũ giả định sai ID của Owner. |
| Ảnh hưởng ban đầu | Owner không thấy các venue demo; ownership gateway xác minh Owner ID 3 là false. |
| Cách sửa | Court seed dùng Owner ID 3 và sửa đúng hai dòng demo cũ khi ID, tên và owner ID trùng giá trị đã xác minh. Không cập nhật venue khác. |
| Kiểm thử | Read-only query xác nhận Auth ID 1/2/3 lần lượt là Admin/Customer/Owner. Court seed chạy hai lần trên volume hiện hữu; hai venue demo có owner ID 3, không có slot trùng. Qua Gateway: Auth `users/me` 200 với token tổng hợp ngắn hạn đã được Auth kiểm tra DB; Owner venues 200, Customer Owner/Admin routes 403, Admin venues 200; public search/detail/slot 200 với hai slot AVAILABLE cho ngày kế tiếp. Đăng nhập bằng mật khẩu demo thật chưa kiểm tra trong lượt này. |
| Trạng thái | Đã xử lý và kiểm tra trên volume hiện hữu ngày 29/11/2026; giữ lại lịch sử lỗi ban đầu. |

### 12.3 Luồng live Auth–Court–Booking–Payment

- Bốn image Auth, Court, Booking, Payment build PASS bằng `docker compose build auth-service court-service booking-service payment-service`.
- Lần `docker compose up -d --build` theo port mặc định dừng vì host port `3307` đang được `htdocs-db-1` sử dụng. Không dừng container đó. Stack được chạy với host-port override chỉ trong cấu hình Compose truyền qua stdin; repository Compose không đổi port. Gateway được kiểm thử tại host port `18080`, service ports tại `18001`–`18004`.
- Bốn MySQL database riêng healthy; table lists được truy vấn read-only qua từng service: Auth `users`; Court `court_media`, `court_reviews`, `courts`, `sports_categories`, `time_slots`, `venues`; Booking `booking_qr_tokens`, `bookings`, `checkin_logs`, `email_logs`; Payment `payment_attempts`, `payment_notifications`, `payments`. Các API CRUD xác nhận schema và dữ liệu còn nguyên sau khi DB containers được tạo lại với cùng volume.
- Các named volumes này chưa tồn tại trước lần chạy; MySQL đã chạy các initialization scripts trên data directory mới (Auth demo login và Court seed venues/sports đọc được qua API). Lần tạo lại DB containers sau đó dùng lại data directory hiện hữu; MySQL không chạy lại init scripts. Không chạy migration thủ công.
- Gateway `/api/v1/sports`, `/api/v1/venues`, tìm venue theo keyword, court slots, Auth login, Booking, Payment và Admin endpoints đã trả response live. Health trực tiếp của cả bốn service trả HTTP 200.
- Booking–Court: hai Customer đồng thời đặt cùng slot cho kết quả 201/409; booking lưu đúng `slot_id` và hold xấp xỉ 10 phút. Mock Payment thành công giữ Payment `SUCCESS`, Booking `CONFIRMED`, Court slot `CONFIRMED`; request tạo payment lặp với cùng idempotency key trả cùng payment ID. Hủy booking đã xác nhận chuyển `CANCELLED` và release slot về `AVAILABLE`.
- Hold hết hạn: booking chuyển `EXPIRED`; mock payment SUCCESS trả 409 và Payment vẫn `PENDING`; internal Booking payment-result callback SUCCESS cũng trả 409; Court slot ở `AVAILABLE`.
- Ownership/RBAC: Customer bị chặn khỏi Owner/Admin route với 403; Admin xem được Court venues/sports và Booking/check-in lists; Owner xem được booking tại venue do chính Owner tạo. Internal route qua Gateway bị chặn 403; token sai gọi trực tiếp Court bị 403, token cấu hình hợp lệ đọc ownership được 200.
- QR: QR được cấp cho booking `CONFIRMED`; check-in trước cửa sổ 30 phút trả 409 như quy tắc. Chưa kiểm thử check-in thành công hoặc scan webcam.

### 12.4 Frontend và cấu hình bên ngoài

- Gateway phục vụ `/customer.html`, `/customer/find-courts.html`, `/customer/court-detail.html`, `/management/index.html` với HTTP 200. Source dùng API relative `/api/v1/...`, lọc court `ACTIVE`, chỉ cho slot `AVAILABLE` tiếp tục và truyền numeric `slot.id` qua `TV3Navigation.startBookingForSlot`.
- Kiểm tra cú pháp 24 JavaScript files PASS. Không có browser executable, Playwright hoặc Puppeteer trong môi trường; không thực hiện browser UI, Console/Network hoặc E2E test.
- SMTP Host/User/App Password/From đều chưa cấu hình; hai lần payment thành công giữ email log `FAILED` và Payment notification `SENT` (theo quy ước notification xác nhận Booking callback, không phải email delivery). Payment/Booking vẫn thành công. Không có Gmail delivery thật và chưa kiểm tra retry email.
- Cloudinary fields chưa cấu hình; không thử upload media. VNPay sandbox credentials chưa sẵn sàng; live payment flow ở đây dùng endpoint mock, không phải VNPay.
- Test data được tạo qua API trong các volume dự án mới: một Customer test, một venue/court Owner test, ba slots, ba bookings và ba payments (hai SUCCESS, một PENDING). Các container và volume được giữ lại để kiểm tra tiếp; không có dữ liệu khách hàng thật.

### 12.5 Automated test results

| Service/check | Kết quả |
|---|---|
| Auth | `docker compose run --rm --no-deps --volume "${PWD}/services/auth-service/tests:/app/tests:ro" auth-service python -m pytest /app/tests -q` — 17 passed; SQLite tạm. |
| Court | `python -m pytest tests -q` từ `services/court-service` — 14 passed; SQLite/mock. |
| Booking | `python -m pytest tests -q` từ `services/booking-service` — 82 passed; SQLite/mock. |
| Payment | `python -m pytest tests -q` từ `services/payment-service` — 50 passed; SQLite/mock. |
| JavaScript | `node --check` trên 24 frontend JavaScript files — 24 passed. |
| Compose / whitespace | `docker compose config --quiet` PASS; `git diff --check` PASS. |

Các test Python là unit/mock tests; các kết quả API trên là live service integration với mock payment mode. Không có VNPay, Gmail delivery, browser UI hoặc toàn bộ frontend E2E được xác nhận.

## 13. Cập nhật Task 5 — ổn định và kiểm tra lại, 2026-11-29

### 13.1 Cấu hình và dữ liệu

- Bỏ publish cổng host của cả bốn MySQL database. Các service tiếp tục kết nối qua Docker service names và cổng nội bộ 3306; Gateway/API ports là điểm truy cập từ host.
- Bổ sung healthcheck HTTP cho Auth, Booking, Payment và Gateway. Payment chờ Booking healthy; Gateway chờ bốn API service healthy. DB healthcheck dùng TCP.
- `docker compose up -d --no-build` áp dụng cấu hình mới. Bốn DB containers được tạo lại trên đúng các named volumes cũ; không xóa volume, chạy SQL init, migration hay seed. Cả năm volumes thuộc project vẫn được giữ.
- Xóa `database/court/init.db`, file rỗng 0 byte không được Docker MySQL entrypoint thực thi. Giữ `database/court/soa_court_db.sql`, SQL init thực tế được Compose mount. Giữ Proposal PDF, ERD, UI reference và source Court/discovery vì chúng chứa yêu cầu, sơ đồ, tham khảo hoặc implementation đang dùng.
- Root README hiện có hướng dẫn cấu hình, startup, health/logs, bảo vệ `.env`, vòng đời data volume, test, demo identity và troubleshooting.

### 13.2 Kiểm tra

- Bốn image Auth/Court/Booking/Payment build thành công bằng `docker compose build auth-service court-service booking-service payment-service`.
- Auth: 17 passed trong test container cô lập (SQLite/mock). Court: 14 passed; Booking: 82 passed; Payment: 50 passed bằng Python test environment hiện có (SQLite/mock). Court test trong image không chạy được vì image runtime không cài pytest; không cài thêm dependency. Tổng test thành công: 163.
- Python AST parse: 29 app files PASS. `node --check`: 27 frontend JS files PASS. `node --test frontend/tests/customer-auth.test.js`: 10 passed. `docker compose --env-file .env.example config --quiet` và `git diff --check` PASS.
- Sau Compose reconciliation, Auth/Court/Booking/Payment health và Gateway page trả HTTP 200; `/api/v1/sports` và `/api/v1/venues` trả 200; Gateway trả 403 cho hai biến thể public path tới internal ownership endpoint.
- Chromium qua Gateway: Customer Home hiển thị 3 venue cards; Search và Court Detail tải dữ liệu thật; không có console error hoặc request thất bại. Không có slot `AVAILABLE` trong khoảng 8 ngày được kiểm tra nên slot handoff tới Checkout chưa được chạy.
- Management UI Preview (dữ liệu mẫu, network bị chặn) hiển thị Owner Bookings/QR Check-in/Schedule và Admin Bookings/Check-ins/Time Slots ở 1366×768, 1920×1080 và 375×812, không phát sinh lỗi JavaScript hay tràn ngang. Management thật chưa đăng nhập chỉ hiển thị trang Sign in; chưa xác minh Owner/Admin UI bằng tài khoản thật trong browser. Webcam, SMTP delivery, VNPay Sandbox và full customer E2E chưa kiểm tra.
- Cập nhật câu hướng dẫn Checkout lỗi thời: trang giờ yêu cầu chọn giờ AVAILABLE từ Court Service, không còn nói discovery API chưa kết nối.

### 13.3 Còn cần phối hợp

- TV1/TV2 cần thống nhất Owner ID cho Court demo seed; không sửa Auth/Court seed và không nới kiểm tra ownership.
- Cần có slot `AVAILABLE` theo ngày và quyền Customer hợp lệ để xác minh browser slot handoff → TV3 Checkout → Booking.
- Không có retry worker email riêng; SMTP thật chưa được xác minh. VNPay Sandbox và Cloudinary vẫn phụ thuộc credentials/cấu hình được quản lý an toàn.
