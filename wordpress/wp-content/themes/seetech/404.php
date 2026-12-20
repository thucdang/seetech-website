<?php
get_header();
?>
<main class="site-main">
	<div class="container">
		<div style="background:#fff;border:1px solid var(--border);border-radius:4px;padding:48px;text-align:center;max-width:680px;margin:0 auto;">
			<div style="font-size:48px;font-weight:800;color:var(--orange);">404</div>
			<h1 style="margin:8px 0;font-size:22px;font-weight:800;color:var(--ink);">Không tìm thấy trang yêu cầu</h1>
			<p style="color:var(--muted);font-size:14px;">Đường dẫn có thể đã được chuyển sang hệ thống sản phẩm mới của SEETECH.</p>
			<div style="margin-top:20px;display:flex;justify-content:center;gap:12px;flex-wrap:wrap;">
				<a class="btn btn-primary" href="<?php echo esc_url( home_url( '/' ) ); ?>">Về Trang chủ</a>
				<a class="btn btn-outline" style="color:var(--ink);" href="<?php echo esc_url( get_post_type_archive_link( 'seetech_product' ) ); ?>">Xem Danh mục 64 Thiết bị</a>
			</div>
		</div>
	</div>
</main>
<?php get_footer(); ?>
