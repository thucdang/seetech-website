# SEETECH WordPress + MySQL — Hướng dẫn Cài đặt lên Shared Hosting Giá Rẻ (P.A. Việt Nam Business 1)

Phiên bản **WordPress + MySQL/MariaDB** giữ nguyên giao diện showroom Broadcast (tối + vàng hổ phách), **64 sản phẩm**, **313 ảnh**, **bảng thông số kỹ thuật**, **Giỏ báo giá RFQ**, **7 tin tức**, **11 trang tĩnh**, và **110 link 301 SEO** — chạy mượt trên gói **Business Hosting 1 (~27.000đ/tháng)** mà **không cần VPS**, **không cần Docker trên hosting**, và **0 đồng tiền mua plugin trả phí**.

---

## 1. Các file sẵn sàng cài đặt (đã đóng gói trọn bộ)

Sau khi chạy `scripts\build_wp_cpanel_kit.ps1`, trong `wordpress/dist/` có sẵn 2 file ZIP tự chứa toàn bộ dữ liệu:
1. **`seetech-theme.zip`**: Giao diện SEETECH (trang chủ sidebar danh mục, lưới 64 sản phẩm không cắt ảnh, trang chi tiết 3 tab Thông số / Mô tả / Datasheet, ngăn kéo Giỏ báo giá RFQ).
2. **`seetech-core.zip`**: Plugin lõi chứa CPT Sản phẩm/Tin tức, Giỏ RFQ lưu MySQL + gửi email, 110 quy tắc 301 Redirect, SEO JSON-LD, chống brute-force đăng nhập, và bộ cài 1-click toàn bộ **64 sản phẩm + 313 ảnh** đóng gói sẵn bên trong (~15 MB).

---

## 2. 5 Bước đưa Website lên P.A. Việt Nam WordPress #2 (tốn ~5 phút)

1. **Cài WordPress trống qua cPanel / WordPress Toolkit (trên gói WordPress #2 — 8 GB SSD):**
   - Trong cPanel của P.A. Việt Nam → **WordPress Toolkit** (hoặc Softaculous) → **Install** cho `seetech.com.vn`.
   - Bật **SSL Let's Encrypt miễn phí** trong cPanel (`SSL/TLS Status` → AutoSSL).
   - **Mẹo tránh lỗi giới hạn upload file > 2MB/8MB trên Shared Hosting:** Vào cPanel → **MultiPHP INI Editor** (hoặc *Select PHP Version → Options*) chỉnh `upload_max_filesize = 64M`, `post_max_size = 64M`, `max_execution_time = 300` trước khi upload plugin `seetech-core.zip` (`~14 MB`). *(Hoặc giải nén thẳng `seetech-core.zip` vào `public_html/wp-content/plugins/` qua File Manager).*
2. **Tải Theme & Plugin SEETECH lên WordPress:**
   - Vào **WP Admin → Giao diện (Appearance) → Giao diện (Themes) → Thêm mới → Tải giao diện lên** → chọn `seetech-theme.zip` → **Kích hoạt (Activate)**.
   - Vào **WP Admin → Plugin → Cài mới → Tải plugin lên** → chọn `seetech-core.zip` → **Kích hoạt (Activate)**.
3. **Nạp 64 Sản phẩm + 313 Ảnh + 110 Link 301 chỉ bằng 1 click (tự chia đợt an toàn):**
   - Vào menu **Báo giá (RFQ) → Nạp Dữ liệu & 301** → bấm **Nạp Toàn bộ Dữ liệu** (chạy chia 6 sản phẩm/đợt có thanh tiến trình, không bao giờ bị timeout 60s trên Shared Hosting).
   - Vào **Cài đặt (Settings) → Đường dẫn tĩnh (Permalinks)** → chọn **Tiêu đề bài viết (Post name)** → bấm **Lưu thay đổi**.
4. **Cấu hình Email gửi báo giá (miễn phí):**
   - Vào **Báo giá (RFQ) → Cấu hình & AI** → điền email nhận báo giá (VD: `support@seetech.com.vn`).
   - Gói **WordPress #2** tặng sẵn tài khoản Email không giới hạn theo tên miền — anh có thể tạo `no-reply@seetech.com.vn` trong cPanel và điền vào plugin miễn phí **WP Mail SMTP** để mail báo giá vào Inbox 100%.
5. **Tối ưu tốc độ & Giấu link đăng nhập (miễn phí):**
   - Cài thêm plugin **LiteSpeed Cache (Miễn phí)** để tận dụng tối đa LiteSpeed Web Server của gói WordPress #2.
   - Cài **WPS Hide Login (Miễn phí)** để đổi `/wp-admin` + kết hợp sẵn tính năng khóa IP 15 phút khi sai mật khẩu tích hợp trong `seetech-core`.
