# Sports Court Booking System (SOA Microservices)

Hệ thống đặt sân thể thao trực tuyến xây dựng theo kiến trúc **Service-Oriented Architecture (SOA)** với 4 microservices độc lập (Python FastAPI), 4 cơ sở dữ liệu MySQL 8.0 riêng biệt, định tuyến tập trung qua **Nginx API Gateway** và triển khai bằng **Docker Compose**.

---

## 1. Phân công thành viên & Kiến trúc hệ thống

| Thành viên | Vai trò | Service & Hạ tầng phụ trách | Database | Giao diện Web phụ trách |
| :--- | :--- | :--- | :--- | :--- |
| **Vy (TV1)** | Auth & User | `auth-service` (JWT, Google OAuth 2.0, RBAC) | `auth_db` | Login, Register, Profile, Admin quản lý User/Owner |
| **Như (TV2)** | Court & Gateway | `court-service`, `nginx-gateway`, `docker-compose.yml` | `soa_court_db` | Customer tìm/xem/đánh giá sân, Owner quản lý cơ sở/sân/lịch/QR scan, Admin quản lý sân/môn thể thao/duyệt review |
| **Trân (TV3)** | Booking & Payment | `booking-service`, `payment-service` (Mock Payment, QR, Gmail SMTP) | `soa_court_booking_db`, `soa_court_payment_db` | Customer đặt sân/thanh toán/lịch sử/QR, Owner quản lý booking/doanh thu, Admin theo dõi booking/payment |

### Cấu trúc thư mục chuẩn (Monorepo)

```text
sports-court-booking/
├── frontend/                   # Giao diện Web dùng chung (HTML/CSS/JS/Bootstrap)
│   ├── index.html              # Trang điều hướng / Landing
│   ├── login.html              # Trang đăng nhập dùng chung 3 vai trò
│   ├── customer/               # Màn hình cho Khách hàng (CUSTOMER)
│   ├── owner/                  # Màn hình cho Chủ sân (OWNER)
│   ├── admin/                  # Màn hình cho Quản trị viên (ADMIN)
│   └── assets/                 # CSS, JS gọi API & xử lý JWT dùng chung
├── services/
│   ├── auth-service/           # TV1 (Port 8001)
│   ├── court-service/          # TV2 (Port 8002)
│   ├── booking-service/        # TV3 (Port 8003)
│   └── payment-service/        # TV3 (Port 8004)
├── gateway/
│   └── nginx.conf              # Cấu hình Reverse Proxy & API Gateway (Port 8080)
├── database/
│   ├── auth/                   # Script SQL khởi tạo auth_db
│   ├── court/                  # Script SQL khởi tạo soa_court_db
│   ├── booking/                # Script SQL khởi tạo soa_court_booking_db
│   └── payment/                # Script SQL khởi tạo soa_court_payment_db
├── docs/                       # Sơ đồ kiến trúc, ERD, API contract, Test cases
├── docker-compose.yml          # Điều phối toàn bộ 9 containers
├── .env.example                # Biến môi trường mẫu
└── README.md
```

---

## 2. Quy hoạch Port & Địa chỉ kết nối

### 2.1. Bảng Port toàn hệ thống

| Tên Container | Thành phần | Host Port (Truy cập từ máy) | Container Port (Nội bộ Docker) | URL / Swagger UI |
| :--- | :--- | :---: | :---: | :--- |
| `soa-nginx-gateway` | **Nginx API Gateway & Web UI** | **`8080`** | `8080` | `http://localhost:8080` |
| `soa-auth-service` | Auth/User Service (TV1) | **`8001`** | `8001` | `http://localhost:8001/docs` |
| `soa-court-service` | Court Service (TV2) | **`8002`** | `8002` | `http://localhost:8002/docs` |
| `soa-booking-service` | Booking Service (TV3) | **`8003`** | `8003` | `http://localhost:8003/docs` |
| `soa-payment-service` | Payment Service (TV3) | **`8004`** | `8004` | `http://localhost:8004/docs` |
| `soa-auth-db` | MySQL 8.0 (`auth_db`) | **`3307`** | `3306` | `127.0.0.1:3307` |
| `soa-court-db` | MySQL 8.0 (`soa_court_db`) | **`3308`** | `3306` | `127.0.0.1:3308` |
| `soa-booking-db` | MySQL 8.0 (`soa_court_booking_db`) | **`3309`** | `3306` | `127.0.0.1:3309` |
| `soa-payment-db` | MySQL 8.0 (`soa_court_payment_db`) | **`3310`** | `3306` | `127.0.0.1:3310` |

### 2.2. Quy tắc gọi URL giữa các tầng

1. **Từ Frontend (Trình duyệt) gọi xuống Backend:**
   * **Luôn dùng đường dẫn tương đối** bắt đầu bằng `/api/v1/...` (ví dụ: `fetch('/api/v1/venues')`) khi chạy qua Nginx cổng `8080`.
   * **Không hardcode** `http://localhost:8001` hay `http://localhost:8003` trong code JavaScript để tránh lỗi CORS và sai lệch môi trường.
2. **Giao tiếp nội bộ giữa các Backend Service (trong mạng Docker):**
   * Sử dụng tên service trong `docker-compose.yml` và cổng nội bộ:
     * `http://auth-service:8001`
     * `http://court-service:8002`
     * `http://booking-service:8003`
     * `http://payment-service:8004`
   * Mọi request nội bộ (`/internal/api/v1/...`) bắt buộc đính kèm header:
     ```http
     X-Internal-Token: shared-internal-service-token-2026
     ```

---

## 3. Hướng dẫn cài đặt & Chạy hệ thống

### 3.1. Yêu cầu môi trường
* **Docker Engine** & **Docker Compose v2** (`docker compose version`).
* Đảm bảo các cổng `8080`, `8001–8004`, `3307–3310` trên máy không bị ứng dụng khác chiếm dụng.

### 3.2. Thiết lập biến môi trường (`.env`)

Tại thư mục gốc `sports-court-booking/`, tạo file `.env` từ file mẫu:

```bash
cp .env.example .env
```

Nội dung chuẩn trong `.env` (cả 4 service đều đọc từ file này):

```env
MYSQL_ROOT_PASSWORD=rootpassword
AUTH_DB_NAME=auth_db
COURT_DB_NAME=soa_court_db
BOOKING_DB_NAME=soa_court_booking_db
PAYMENT_DB_NAME=soa_court_payment_db

JWT_SECRET_KEY=super-secret-jwt-key-change-in-production
JWT_ALGORITHM=HS256
INTERNAL_TOKEN=shared-internal-service-token-2026

AUTH_SERVICE_URL=http://auth-service:8001
COURT_SERVICE_URL=http://court-service:8002
BOOKING_SERVICE_URL=http://booking-service:8003
PAYMENT_SERVICE_URL=http://payment-service:8004
```

### 3.3. Các kịch bản chạy bằng Docker Compose

#### Kịch bản A: Chạy toàn bộ hệ thống (Khi cả nhóm đã merge đủ 4 services)
```bash
docker compose up -d --build
```

#### Kịch bản B: Chạy độc lập từng cụm service (Khi chưa có đủ code của thành viên khác)
* **Chỉ chạy cụm Court Service + Nginx Gateway (TV2):**
  ```bash
  docker compose up -d --build court-db court-service nginx-gateway
  ```
* **Chỉ chạy cụm Auth Service + Nginx Gateway (TV1):**
  ```bash
  docker compose up -d --build auth-db auth-service nginx-gateway
  ```
* **Chỉ chạy cụm Booking + Payment + Court + Gateway (TV3 test luồng đặt sân):**
  ```bash
  docker compose up -d --build court-db court-service booking-db booking-service payment-db payment-service nginx-gateway
  ```

#### Kịch bản C: Các lệnh quản trị Docker hay dùng
```bash
# Kiểm tra trạng thái và healthcheck các container
docker compose ps

# Xem log realtime của một service cụ thể
docker compose logs -f court-service
docker compose logs -f nginx-gateway

# Khởi động lại riêng Nginx sau khi sửa gateway/nginx.conf
docker compose restart nginx-gateway

# Dừng toàn bộ container (giữ lại dữ liệu database)
docker compose down

# Dừng và XÓA SẠCH volume database (dùng khi cập nhật lại file database/*/init.sql)
docker compose down -v
```

---

## 4. Kiến trúc & Cách hoạt động của Nginx API Gateway

File cấu hình nằm tại `gateway/nginx.conf`, lắng nghe tại cổng **`8080`** với các cơ chế sau:

1. **Dynamic Docker DNS (`resolver 127.0.0.11 valid=10s ipv6=off`):**
   * Nginx phân giải tên miền service theo từng request thay vì kiểm tra cứng lúc khởi động. Nhờ đó, **Nginx vẫn khởi động và chạy bình thường** kể cả khi một hoặc nhiều service của thành viên khác chưa được bật.
   * Khi gọi tới một service đang tắt, Gateway tự động chặn lỗi và trả về JSON chuẩn mã **`502 Bad Gateway`**:
     ```json
     {"detail": "Upstream microservice is currently unavailable"}
     ```
2. **Bảo vệ API nội bộ (`403 Forbidden`):**
   * Mọi truy cập từ bên ngoài vào đường dẫn `/internal/*` hoặc `/api/v1/internal/*` đều bị Nginx từ chối ngay tại lớp biên với mã **`403 Forbidden`**. Các API nội bộ chỉ được gọi trong mạng nội bộ Docker.
3. **Bảng định tuyến (Routing Table):**

| Tiền tố đường dẫn (Path Prefix) | Service đích | Ghi chú |
| :--- | :--- | :--- |
| `/api/v1/auth/*`, `/api/v1/users/*`, `/api/v1/admin/users/*`, `/api/v1/admin/owners/*` | `http://auth-service:8001` | Xác thực, hồ sơ, quản lý tài khoản |
| `/api/v1/sports/*`, `/api/v1/venues/*`, `/api/v1/courts/*`, `/api/v1/reviews/*` | `http://court-service:8002` | Tìm sân, lịch trống, đánh giá |
| `/api/v1/owner/venues/*`, `/api/v1/owner/courts/*`, `/api/v1/owner/reviews/*` | `http://court-service:8002` | Quản lý cơ sở, sân, slot, phản hồi review |
| `/api/v1/admin/venues/*`, `/api/v1/admin/courts/*`, `/api/v1/admin/reviews/*`, `/api/v1/admin/sports/*` | `http://court-service:8002` | Quản trị sân, môn thể thao, kiểm duyệt review |
| `/uploads/*` | `http://court-service:8002` | Phục vụ file ảnh/video sân đã upload (tối đa 25MB) |
| `/api/v1/bookings/*`, `/api/v1/owner/bookings/*`, `/api/v1/owner/check-ins/*`, `/api/v1/owner/revenue/*`, `/api/v1/admin/bookings/*`, `/api/v1/admin/check-ins/*` | `http://booking-service:8003` | Đặt sân, lịch sử, QR check-in, doanh thu |
| `/api/v1/payments/*`, `/api/v1/admin/payments/*` | `http://payment-service:8004` | Thanh toán mock, đối soát giao dịch |
| `/*` (Các route còn lại) | `/usr/share/nginx/html` | Phục vụ giao diện tĩnh từ thư mục `frontend/` |

---

## 5. Quy tắc Merge & Tích hợp cho các thành viên (TV1 & TV3)

Để khi merge nhánh cá nhân vào `develop`/`main` hệ thống chạy thông suốt ngay lập tức, **Vy (TV1)** và **Trân (TV3)** cần tuân thủ 5 quy ước sau:

### 5.1. Yêu cầu cấu trúc mỗi thư mục Service
Trong mỗi thư mục `services/auth-service/`, `services/booking-service/`, `services/payment-service/` bắt buộc phải có:
1. **`Dockerfile`** hợp lệ, chạy Uvicorn lắng nghe trên `0.0.0.0` và đúng cổng quy định (`8001` cho Auth, `8003` cho Booking, `8004` cho Payment).
2. **`requirements.txt`** liệt kê đầy đủ thư viện Python (bao gồm `pymysql`, `cryptography`, `python-jose[cryptography]`, `httpx`).
3. **Database Init (`database/<service>/*.sql`):** Đặt file `.sql` khởi tạo bảng vào đúng thư mục `database/auth/`, `database/booking/` hoặc `database/payment/` để MySQL tự động import khi container tạo mới lần đầu.
4. **CORS Middleware:** Bật `CORSMiddleware` trong FastAPI (`allow_origins=["*"]`). *(Lưu ý: `gateway/nginx.conf` đã không gắn trùng header `Access-Control-Allow-Origin` cho request thường nên không xảy ra lỗi duplicate header).*

### 5.2. Chuẩn Payload của JWT Token (Auth Service - TV1)
`court-service` và `booking-service` giải mã JWT bằng `JWT_SECRET_KEY` và `JWT_ALGORITHM=HS256`. Token do `auth-service` phát hành cần chứa các trường tối thiểu sau trong payload:

```json
{
  "sub": "2",
  "role": "OWNER",
  "full_name": "Nguyen Van A",
  "email": "owner@courtbook.vn",
  "exp": 1795000000
}
```
* `sub`: ID người dùng (số nguyên hoặc chuỗi số nguyên ép kiểu được sang `int`).
* `role`: Một trong ba giá trị viết hoa: `"CUSTOMER"`, `"OWNER"`, `"ADMIN"`.
* `full_name` (hoặc `name`): Họ tên hiển thị (dùng tự động gắn tên người đánh giá trong `court_reviews`).

### 5.3. Quy ước lưu trữ Token ở Frontend
Sau khi đăng nhập thành công tại `frontend/login.html`, lưu thông tin phiên vào `localStorage` theo thống nhất chung:
* `localStorage.setItem("access_token", data.access_token)`
* `localStorage.setItem("user_role", data.role)` (`CUSTOMER` / `OWNER` / `ADMIN`)
* `localStorage.setItem("user_info", JSON.stringify(data.user))`

### 5.4. Tạo JWT Token test nhanh (Khi chưa ghép `auth-service`)
Thành viên có thể chạy lệnh sau để sinh ngay 3 token mẫu (`OWNER` id=2, `ADMIN` id=1, `CUSTOMER` id=3) phục vụ test Swagger hoặc dán vào `localStorage`:

```bash
docker compose exec court-service python -c "from jose import jwt; from app.config import settings; print('OWNER:', jwt.encode({'sub':'2','role':'OWNER','full_name':'Nguyen Van A'}, settings.JWT_SECRET_KEY, settings.JWT_ALGORITHM)); print('ADMIN:', jwt.encode({'sub':'1','role':'ADMIN','full_name':'Admin User'}, settings.JWT_SECRET_KEY, settings.JWT_ALGORITHM)); print('CUSTOMER:', jwt.encode({'sub':'3','role':'CUSTOMER','full_name':'Le Thi Phuong'}, settings.JWT_SECRET_KEY, settings.JWT_ALGORITHM))"
```

---

## 6. Đặc tả API chi tiết của Court Service (`port 8002`)

* **Base URL qua Gateway:** `http://localhost:8080`
* **Base URL trực tiếp:** `http://localhost:8002`
* **Swagger UI:** `http://localhost:8002/docs`
* **Dữ liệu seed mặc định trong `soa_court_db`:**
  * 5 môn thể thao (`1: Badminton`, `2: Football`, `3: Tennis`, `4: Pickleball`, `5: Basketball`).
  * 2 địa điểm (`1: Saigon Sports Arena`, `2: Greenfield Sports Complex`) thuộc `owner_id = 2`.
  * 4 sân (`1: Badminton Court 1`, `2: Badminton Court 2`, `3: Pickleball Court 1`, `4: Football Pitch 5v5`).

### 6.1. Nhóm Public API (Không yêu cầu đăng nhập)

| Method | Endpoint | Tham số / Query | Mô tả chức năng |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | — | Kiểm tra trạng thái hoạt động của `court-service` |
| `GET` | `/api/v1/sports` | — | Lấy danh sách các môn thể thao đang `ACTIVE` |
| `GET` | `/api/v1/venues` | `?keyword=&location=&sport_id=` | Tìm kiếm & lọc danh sách địa điểm `ACTIVE` kèm các sân trực thuộc |
| `GET` | `/api/v1/venues/{venue_id}/courts` | `venue_id` (path) | Xem thông tin chi tiết địa điểm và danh sách các sân bên trong |
| `GET` | `/api/v1/courts/{court_id}/slots` | `court_id` (path), `?date=YYYY-MM-DD` (bắt buộc) | Lấy danh sách khung giờ theo ngày của sân; tự động giải phóng slot `HOLD` quá hạn 10 phút về `AVAILABLE` |

### 6.2. Nhóm Review API (Xem công khai & Đánh giá của Customer)

| Method | Endpoint | Quyền | Request Body / Mô tả |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/courts/{court_id}/reviews` | Public | Trả về `average_rating`, `total_reviews` và danh sách đánh giá hiển thị của sân |
| `POST` | `/api/v1/courts/{court_id}/reviews` | `CUSTOMER` | Body: `{"rating": 5, "comment": "Sân đẹp"}`. Service tự gọi sang `Booking Service` (`GET /api/v1/bookings/me`) để xác minh khách có ít nhất 1 đơn `CONFIRMED`, `CHECKED_IN` hoặc `COMPLETED` của sân này |
| `PUT` | `/api/v1/reviews/{review_id}` | `CUSTOMER` | Body: `{"rating": 4, "comment": "..."}`. Chỉ chính chủ đánh giá (`customer_id`) mới được sửa |
| `DELETE` | `/api/v1/reviews/{review_id}` | `CUSTOMER` | Chỉ chính chủ đánh giá (`customer_id`) mới được xóa (`204 No Content`) |

### 6.3. Nhóm Owner API (Yêu cầu Bearer Token role `OWNER`)

| Method | Endpoint | Request Body / Form Data | Mô tả & Quy tắc nghiệp vụ |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/owner/venues` | — | Lấy danh sách tất cả cơ sở và sân thuộc quyền sở hữu của Owner hiện tại |
| `POST` | `/api/v1/owner/venues` | `{"name": "...", "address": "...", "status": "ACTIVE"}` | Tạo mới cơ sở thể thao (`201 Created`) |
| `PUT` | `/api/v1/owner/venues/{venue_id}` | `{"name": "...", "address": "...", "status": "ACTIVE\|INACTIVE"}` | Cập nhật thông tin cơ sở (trả `403` nếu không thuộc Owner) |
| `POST` | `/api/v1/owner/venues/{venue_id}/courts` | `{"name": "...", "sport_category_id": 1, "price_per_hour": 120000, "status": "ACTIVE"}` | Thêm sân mới vào cơ sở thuộc sở hữu |
| `PUT` | `/api/v1/owner/courts/{court_id}` | `{"name": "...", "sport_category_id": 1, "price_per_hour": 150000, "status": "ACTIVE\|MAINTENANCE"}` | Cập nhật thông tin, giá thuê hoặc trạng thái bảo trì sân |
| `POST` | `/api/v1/owner/courts/{court_id}/media` | `multipart/form-data`: `file` (JPEG/PNG/WEBP/GIF/MP4/WEBM, ≤ 20MB), `is_primary` (`bool`) | Upload hình ảnh/video sân, lưu tại `/uploads/` |
| `POST` | `/api/v1/owner/courts/{court_id}/slots` | `{"slot_date": "2026-11-25", "slots": [{"start_time": "08:00:00", "end_time": "09:00:00"}]}` | Tạo hàng loạt khung giờ cho sân; chặn ngày quá khứ (`400`) và trùng/giao khung giờ (`409 Conflict`) |
| `POST` | `/api/v1/owner/reviews/{review_id}/reply` | `{"owner_reply": "Cảm ơn bạn đã ủng hộ sân!"}` | Chủ sân phản hồi đánh giá của khách tại cơ sở mình |
| `POST` | `/api/v1/owner/reviews/{review_id}/report` | `{"report_reason": "Nội dung spam / không đúng sự thật"}` | Chủ sân báo cáo đánh giá vi phạm lên Admin (chuyển status sang `REPORTED`) |

### 6.4. Nhóm Admin API (Yêu cầu Bearer Token role `ADMIN`)

| Method | Endpoint | Request Body / Query | Mô tả chức năng |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/admin/venues` | — | Lấy toàn bộ danh sách cơ sở và sân trên hệ thống |
| `PATCH` | `/api/v1/admin/venues/{venue_id}/status` | `{"status": "ACTIVE\|INACTIVE"}` | Kích hoạt hoặc đình chỉ hoạt động một cơ sở |
| `PATCH` | `/api/v1/admin/courts/{court_id}/status` | `{"status": "ACTIVE\|MAINTENANCE"}` | Thay đổi trạng thái hoạt động của một sân |
| `GET` | `/api/v1/admin/reviews` | `?status=VISIBLE\|REPORTED\|HIDDEN` | Liệt kê đánh giá để kiểm duyệt (lọc theo trạng thái bị báo cáo) |
| `PATCH` | `/api/v1/admin/reviews/{review_id}/moderate` | `{"status": "VISIBLE\|HIDDEN"}` | Duyệt hiển thị lại hoặc ẩn vĩnh viễn đánh giá vi phạm |
| `GET` | `/api/v1/admin/sports` | — | Lấy tất cả danh mục môn thể thao (kể cả `INACTIVE`) |
| `POST` | `/api/v1/admin/sports` | `{"name": "Volleyball", "status": "ACTIVE"}` | Thêm môn thể thao mới (`409` nếu trùng tên) |
| `PUT` | `/api/v1/admin/sports/{sport_id}` | `{"name": "...", "status": "ACTIVE\|INACTIVE"}` | Cập nhật tên hoặc ẩn/hiện danh mục môn thể thao |

### 6.5. Nhóm Internal API (Giao tiếp nội bộ giữa các Microservices)

> **Lưu ý:** Tất cả endpoint dưới đây đều bị Nginx chặn từ bên ngoài (`403 Forbidden`). Chỉ gọi nội bộ qua `http://court-service:8002` kèm header `X-Internal-Token`.

| Method | Endpoint | Request Body / Query | Mô tả chức năng & Cơ chế đồng thời |
| :--- | :--- | :--- | :--- |
| `POST` | `/internal/api/v1/slots/{slot_id}/hold` | `{"hold_minutes": 10}` | Giữ chỗ tạm thời bằng **Optimistic Locking** (`WHERE version = current_version`). Trả `200 OK` kèm giá tiền `total_amount` và `owner_id`, hoặc `409 Conflict` nếu đã có người khác giữ/đặt |
| `POST` | `/internal/api/v1/slots/{slot_id}/confirm` | — | Chuyển trạng thái slot từ `HOLD` sang `CONFIRMED` sau khi Payment Service xác nhận thanh toán thành công |
| `POST` | `/internal/api/v1/slots/{slot_id}/release` | — | Giải phóng slot từ `HOLD` hoặc `CONFIRMED` về lại `AVAILABLE` khi khách hủy đơn hoặc hết hạn giữ chỗ 10 phút |
| `GET` | `/internal/api/v1/venues/{venue_id}/ownership` | `?owner_id=2` | Xác minh `owner_id` có phải chủ sở hữu hợp pháp của `venue_id` không (dùng cho Booking Service kiểm tra quyền trước khi quét QR check-in) |

---

## 7. Xử lý các lỗi thường gặp khi chạy nhóm

* **Lỗi `port is already allocated` (3307–3310 hoặc 8001–8004):** Kiểm tra xem máy có đang chạy tiến trình Uvicorn/MySQL ngoài Docker ở cổng tương ứng không và tắt trước khi `docker compose up`.
* **Thay đổi file `.env` nhưng container không nhận giá trị mới:** Chạy lại `docker compose up -d --force-recreate` để Docker nạp lại biến môi trường mới vào container.
* **Cập nhật file `.sql` trong `database/` nhưng bảng chưa đổi:** Docker chỉ chạy script trong `/docker-entrypoint-initdb.d` khi volume database chưa tồn tại. Cần chạy `docker compose down -v` rồi `docker compose up -d --build` để khởi tạo lại từ đầu.