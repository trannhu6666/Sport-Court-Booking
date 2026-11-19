# Thông báo Bàn giao Hạ tầng & Hướng dẫn Tích hợp Nhóm (TV2 → TV1, TV3)

Phần hạ tầng chung của hệ thống và toàn bộ backend **Court Service** đã được hoàn thiện và đẩy lên nhánh **`feature/tv2-backend`**, bao gồm:
- `docker-compose.yml` & `.env.example` (điều phối 4 microservices + 4 databases MySQL 8.0 + Nginx Gateway).
- `gateway/nginx.conf` (Reverse Proxy cổng `8080`, hỗ trợ DNS động để chạy độc lập từng cụm service và chặn truy cập ngoài vào API nội bộ).
- `services/court-service/` (29 REST API endpoints chạy tại cổng `8002`, Swagger UI: `http://localhost:8002/docs`).
- `database/court/soa_court_db.sql` (cấu trúc bảng và dữ liệu mẫu ban đầu).
- `README.md` (tài liệu đặc tả đầy đủ port, routing và danh sách API của Court Service).

Hai bạn kéo code về và làm theo checklist bên dưới để ghép phần của mình vào chạy chung nhé.

---

## 1. Checklist dành cho Vy (TV1 — Auth & User Service)

- [ ] **Vị trí code:** Đặt mã nguồn vào `services/auth-service/` (lắng nghe cổng **`8001`**) kèm `Dockerfile` và `requirements.txt`.
- [ ] **Database init:** Đặt file `.sql` khởi tạo bảng cho `auth_db` vào `database/auth/`.
- [ ] **Chuẩn JWT Token:** Ký token bằng `JWT_SECRET_KEY` và `JWT_ALGORITHM=HS256` (đọc từ `.env`). Payload bắt buộc có các trường:
  ```json
  {
    "sub": "2",
    "role": "OWNER",
    "full_name": "Nguyen Van A",
    "email": "owner@courtbook.vn"
  }
  ```
  *(Giá trị `role` viết hoa: `CUSTOMER`, `OWNER`, hoặc `ADMIN`)*.
- [ ] **Chạy thử cụm Auth + Gateway:**
  ```bash
  cp .env.example .env
  docker compose up -d --build auth-db auth-service nginx-gateway
  ```

---

## 2. Checklist dành cho Trân (TV3 — Booking & Payment Services)

- [ ] **Vị trí code:**
  - `services/booking-service/` (cổng **`8003`**) kèm `Dockerfile` và `requirements.txt`.
  - `services/payment-service/` (cổng **`8004`**) kèm `Dockerfile` và `requirements.txt`.
- [ ] **Database init:** Đặt script `.sql` vào `database/booking/` (`soa_court_booking_db`) và `database/payment/` (`soa_court_payment_db`).
- [ ] **Gọi API nội bộ sang Court Service (`http://court-service:8002`):**
  Đính kèm header `X-Internal-Token: shared-internal-service-token-2026` cho mọi request nội bộ:
  - Giữ chỗ slot 10 phút: `POST /internal/api/v1/slots/{slot_id}/hold` (Body: `{"hold_minutes": 10}`) → nhận về `total_amount`, `owner_id`, thông tin sân hoặc lỗi `409 Conflict` nếu slot đã có người giữ/đặt.
  - Chốt slot sau thanh toán: `POST /internal/api/v1/slots/{slot_id}/confirm`.
  - Nhả slot khi hủy hoặc hết hạn: `POST /internal/api/v1/slots/{slot_id}/release`.
  - Kiểm tra quyền sở hữu sân trước khi check-in QR: `GET /internal/api/v1/venues/{venue_id}/ownership?owner_id={owner_id}`.
- [ ] **API phục vụ Court Service kiểm tra điều kiện đánh giá:**
  - `Court Service` sẽ gọi `GET http://booking-service:8003/api/v1/bookings/me` (chuyển tiếp `Authorization: Bearer <token>` của khách) để xác minh khách có booking ở trạng thái `CONFIRMED`, `CHECKED_IN` hoặc `COMPLETED` của sân đó.
- [ ] **Chạy thử cụm Booking + Payment + Court + Gateway:**
  ```bash
  cp .env.example .env
  docker compose up -d --build court-db court-service booking-db booking-service payment-db payment-service nginx-gateway
  ```

---

## 3. Quy ước chung khi ghép Frontend (`frontend/`)

1. **Không hardcode port backend (`8001`–`8004`) trong code JS:** Mọi lời gọi API từ trình duyệt đều dùng đường dẫn tương đối **`/api/v1/...`** để đi qua Nginx Gateway (`http://localhost:8080`).
2. **Quy ước lưu phiên đăng nhập trong `localStorage`:**
   - `access_token`: Chuỗi JWT nhận từ `auth-service`.
   - `user_role`: `CUSTOMER` | `OWNER` | `ADMIN`.
   - `user_info`: Chuỗi JSON thông tin user hiện tại.
3. **Bật CORS ở Backend:** Các service FastAPI bật `CORSMiddleware(allow_origins=["*"])`. Nginx đã cấu hình tránh trùng lặp header CORS.

---

## 4. Tiến độ tiếp theo của TV2 (Như)

- Sau khi cả hai bạn ghép backend xong, cả nhóm sẽ chạy `docker compose up -d --build` để kiểm thử tích hợp toàn bộ luồng End-to-End.