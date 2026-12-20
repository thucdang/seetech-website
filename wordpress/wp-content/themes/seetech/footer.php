<?php defined( 'ABSPATH' ) || exit; ?>
<footer class="site-footer">
	<div class="container">
		<div>
			<h3>Thông tin Liên hệ</h3>
			<p style="font-weight:700;color:#1f2937;">CÔNG TY TNHH CÔNG NGHỆ ĐIỆN - ĐIỆN TỬ SÀI GÒN (SEETECH)</p>
			<p>84 Huỳnh Văn Bánh, Phường Cầu Kiệu, TP. Hồ Chí Minh, Việt Nam</p>
			<p>Email: <a href="mailto:support@seetech.com.vn" style="color:#8a5200;">support@seetech.com.vn</a></p>
			<p>Hotline: <?php echo esc_html( get_option( 'seetech_hotline', '0937 668 993 - 0938 637 063' ) ); ?></p>
		</div>
		<div>
			<h3>Danh mục &amp; Chính sách</h3>
			<ul>
				<li><a href="<?php echo esc_url( get_post_type_archive_link( 'seetech_product' ) ); ?>">Danh mục Thiết bị Broadcast (64 SP)</a></li>
				<li><a href="<?php echo esc_url( get_post_type_archive_link( 'seetech_article' ) ); ?>">Tin tức &amp; Giải pháp Kỹ thuật</a></li>
				<li><a href="<?php echo esc_url( home_url( '/gioi-thieu-1512611949-8441230/' ) ); ?>">Giới thiệu Công ty SEETECH</a></li>
				<li><a href="<?php echo esc_url( home_url( '/chinh-sach-bao-hanh/' ) ); ?>">Chính sách Bảo hành &amp; Đổi trả</a></li>
				<li><a href="<?php echo esc_url( home_url( '/chinh-sach-rieng-tu-1512611949-4911322/' ) ); ?>">Chính sách Bảo mật thông tin</a></li>
			</ul>
		</div>
		<div>
			<h3>Báo giá Dự án B2B</h3>
			<p>Quý đài truyền hình, đơn vị truyền thông cần tư vấn giải pháp 12G-SDI, NDI hoặc SMPTE ST 2110 vui lòng thêm thiết bị vào Giỏ báo giá hoặc liên hệ trực tiếp.</p>
			<button type="button" class="btn btn-primary js-open-rfq-drawer" style="margin-top:8px;">Mở Giỏ Báo Giá (RFQ)</button>
		</div>
	</div>
</footer>

<div class="copyright">
	<div class="container">
		<span>&copy; <?php echo esc_html( gmdate( 'Y' ) ); ?> SEETECH CO., LTD. All rights reserved.</span>
		<span>www.seetech.com.vn</span>
	</div>
</div>

<!-- Slide-over Client RFQ Basket Drawer -->
<div id="seetechRfqBackdrop" class="rfq-backdrop" role="dialog" aria-modal="true" aria-label="Giỏ yêu cầu báo giá">
	<div class="rfq-drawer">
		<div class="rfq-drawer-head">
			<h3>Giỏ Yêu Cầu Báo Giá (RFQ)</h3>
			<button type="button" class="js-close-rfq-drawer" style="background:none;border:0;color:#fff;font-size:20px;cursor:pointer;">&times;</button>
		</div>
		<div class="rfq-drawer-body">
			<div id="seetechRfqItems"></div>
			<div id="seetechRfqStatus" style="display:none;margin-bottom:12px;padding:10px 12px;border:1px solid #ffaa00;background:#fffbeb;border-radius:4px;font-size:12px;font-weight:700;"></div>
			<form id="seetechRfqForm" class="rfq-form-drawer">
				<input type="text" name="website_hp" value="" style="display:none !important;" tabindex="-1" autocomplete="off">
				<label>Tên Công ty / Đài Truyền hình *<input type="text" name="company_name" required></label>
				<label>Người liên hệ *<input type="text" name="contact_person" required></label>
				<label>Email công việc *<input type="email" name="email" required></label>
				<label>Số điện thoại *<input type="tel" name="phone" required></label>
				<label>Ghi chú tiến độ / Dự án<textarea name="customer_notes" rows="2"></textarea></label>
				<button type="submit" class="btn btn-primary" style="width:100%;margin-top:14px;">GỬI YÊU CẦU BÁO GIÁ NGAY</button>
			</form>
		</div>
	</div>
</div>

<?php wp_footer(); ?>
</body>
</html>
