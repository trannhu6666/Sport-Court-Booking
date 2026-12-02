-- Visible demo reviews tied to completed demo bookings; safe to re-run.
USE soa_court_db;
INSERT INTO court_reviews (booking_id,court_id,customer_id,customer_name,rating,comment,status,created_at,updated_at) VALUES
(@booking_one,@court_one,@customer_one,'Nguyễn Minh Anh',5,'Sân sạch sẽ, mặt sân tốt và nhân viên hỗ trợ nhiệt tình. Mình sẽ quay lại.','VISIBLE','2026-11-15 11:00:00','2026-11-15 11:00:00'),
(@booking_two,@court_two,@customer_two,'Trần Quốc Bảo',4,'Sân khá rộng, ánh sáng ổn. Khung giờ buổi sáng phù hợp để chơi cùng bạn bè.','VISIBLE','2026-11-15 11:15:00','2026-11-15 11:15:00'),
(@booking_three,@court_three,@customer_three,'Lê Thu Hà',5,'Sân đẹp, khu vực xung quanh được giữ gìn tốt. Trải nghiệm rất hài lòng.','VISIBLE','2026-11-15 11:30:00','2026-11-15 11:30:00'),
(@booking_four,@court_four,@customer_one,'Nguyễn Minh Anh',4,'Mặt sân ổn định, không gian thoáng. Đặt sân và nhận sân thuận tiện.','VISIBLE','2026-11-15 11:45:00','2026-11-15 11:45:00')
ON DUPLICATE KEY UPDATE court_id=VALUES(court_id),customer_id=VALUES(customer_id),
 customer_name=VALUES(customer_name),rating=VALUES(rating),comment=VALUES(comment),
 status='VISIBLE',updated_at=VALUES(updated_at);
