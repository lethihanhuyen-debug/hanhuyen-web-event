-- Kiểm tra CHỈ ĐỌC: migration m006, m007, m008, m009 đã THẬT SỰ chạy trên database này chưa.
-- Chỉ có SELECT (đọc information_schema và đếm dòng); không ghi, không sửa gì. Không dựa vào commit hay phiên bản code.
-- Cách chạy khuyên dùng (PowerShell, không lộ mật khẩu): python scripts\kiem_tra_migration.py --thu-muc <thư mục dự án>
-- Hoặc trong client MySQL/MariaDB đã chọn đúng database: source <đường dẫn file này>   (PowerShell không hỗ trợ `< file.sql`).
-- Kết quả: mỗi dòng một mục, cột ket_qua = DAT hoặc CHUA. Mọi dòng DAT thì migration đó đã chạy đủ.
-- Lưu ý: "cấu trúc có đủ" nghĩa là cột/bảng/chỉ mục đã tồn tại; các dòng bắt đầu bằng "du_lieu" kiểm thêm phần dữ liệu
-- mà migration phải điền (role hợp lệ, token, kích thước ảnh).

SELECT migration, muc_kiem_tra, ket_qua FROM (

  -- ===== m006: phân quyền =====
  SELECT 'm006' AS migration, CONCAT('cot ', t.tb, '.', t.cot) AS muc_kiem_tra,
         IF(EXISTS (SELECT 1 FROM information_schema.COLUMNS c
                    WHERE c.TABLE_SCHEMA = DATABASE() AND c.TABLE_NAME = t.tb AND c.COLUMN_NAME = t.cot), 'DAT', 'CHUA') AS ket_qua,
         1 AS thu_tu
  FROM (SELECT 'admins' tb, 'email' cot UNION ALL SELECT 'admins', 'must_change_password' UNION ALL SELECT 'admins', 'session_version'
        UNION ALL SELECT 'admins', 'last_login_at' UNION ALL SELECT 'events', 'updated_by'
        UNION ALL SELECT 'checkin_records', 'checked_in_by') t
  UNION ALL
  SELECT 'm006', CONCAT('bang ', t.tb),
         IF(EXISTS (SELECT 1 FROM information_schema.TABLES x WHERE x.TABLE_SCHEMA = DATABASE() AND x.TABLE_NAME = t.tb), 'DAT', 'CHUA'), 2
  FROM (SELECT 'audit_logs' tb UNION ALL SELECT 'password_resets') t
  UNION ALL
  SELECT 'm006', 'chi muc UNIQUE admins.email',
         IF(EXISTS (SELECT 1 FROM information_schema.STATISTICS s
                    WHERE s.TABLE_SCHEMA = DATABASE() AND s.TABLE_NAME = 'admins' AND s.COLUMN_NAME = 'email' AND s.NON_UNIQUE = 0), 'DAT', 'CHUA'), 3
  UNION ALL
  SELECT 'm006', 'du_lieu: moi tai khoan co role hop le (super_admin/admin/staff)',
         IF((SELECT COUNT(*) FROM admins WHERE role IS NULL OR role NOT IN ('super_admin', 'admin', 'staff')) = 0, 'DAT', 'CHUA'), 4
  UNION ALL
  SELECT 'm006', 'du_lieu: co it nhat 1 super_admin dang hoat dong',
         IF((SELECT COUNT(*) FROM admins WHERE role = 'super_admin' AND is_active = 1) >= 1, 'DAT', 'CHUA'), 5

  -- ===== m007: token chứng chỉ =====
  UNION ALL
  SELECT 'm007', 'cot certificates.token',
         IF(EXISTS (SELECT 1 FROM information_schema.COLUMNS c WHERE c.TABLE_SCHEMA = DATABASE()
                    AND c.TABLE_NAME = 'certificates' AND c.COLUMN_NAME = 'token'), 'DAT', 'CHUA'), 6
  UNION ALL
  SELECT 'm007', 'chi muc UNIQUE certificates.token',
         IF(EXISTS (SELECT 1 FROM information_schema.STATISTICS s WHERE s.TABLE_SCHEMA = DATABASE()
                    AND s.TABLE_NAME = 'certificates' AND s.COLUMN_NAME = 'token' AND s.NON_UNIQUE = 0), 'DAT', 'CHUA'), 7
  UNION ALL
  SELECT 'm007', 'du_lieu: khong chung chi nao thieu token',
         IF((SELECT COUNT(*) FROM information_schema.COLUMNS c WHERE c.TABLE_SCHEMA = DATABASE()
             AND c.TABLE_NAME = 'certificates' AND c.COLUMN_NAME = 'token') = 0, 'CHUA',
            IF((SELECT COUNT(*) FROM certificates WHERE token IS NULL OR token = '') = 0, 'DAT', 'CHUA')), 8
  UNION ALL
  SELECT 'm007', 'du_lieu: khong chung chi nao con tro toi file trong static/certificates/generated',
         IF((SELECT COUNT(*) FROM certificates WHERE file_url LIKE '/static/certificates/generated/%') = 0, 'DAT', 'CHUA'), 9

  -- ===== m008: kích thước ảnh sự kiện =====
  UNION ALL
  SELECT 'm008', CONCAT('cot events.', t.cot),
         IF(EXISTS (SELECT 1 FROM information_schema.COLUMNS c WHERE c.TABLE_SCHEMA = DATABASE()
                    AND c.TABLE_NAME = 'events' AND c.COLUMN_NAME = t.cot), 'DAT', 'CHUA'), 10
  FROM (SELECT 'hinh_width' cot UNION ALL SELECT 'hinh_height') t

  -- ===== m009: hủy đăng ký mềm =====
  UNION ALL
  SELECT 'm009', CONCAT('cot registrations.', t.cot),
         IF(EXISTS (SELECT 1 FROM information_schema.COLUMNS c WHERE c.TABLE_SCHEMA = DATABASE()
                    AND c.TABLE_NAME = 'registrations' AND c.COLUMN_NAME = t.cot), 'DAT', 'CHUA'), 11
  FROM (SELECT 'trang_thai' cot UNION ALL SELECT 'huy_luc' UNION ALL SELECT 'huy_boi'
        UNION ALL SELECT 'ly_do_huy' UNION ALL SELECT 'chan_dang_ky_lai') t
  UNION ALL
  SELECT 'm009', 'chi muc ix_registrations_event_status (event_id, trang_thai)',
         IF(EXISTS (SELECT 1 FROM information_schema.STATISTICS s WHERE s.TABLE_SCHEMA = DATABASE()
                    AND s.TABLE_NAME = 'registrations' AND s.INDEX_NAME = 'ix_registrations_event_status'), 'DAT', 'CHUA'), 12

) kiem_tra
ORDER BY thu_tu, muc_kiem_tra;

-- Tóm tắt theo migration (CHUA > 0 nghĩa là migration đó CHƯA chạy đủ). Chạy riêng câu này nếu muốn gọn:
--   SELECT migration, SUM(ket_qua = 'DAT') AS dat, SUM(ket_qua = 'CHUA') AS chua FROM ( <câu SELECT ở trên, bỏ ORDER BY> ) x GROUP BY migration;
